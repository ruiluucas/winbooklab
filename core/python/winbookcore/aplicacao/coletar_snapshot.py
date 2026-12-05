"""Caso de uso: coletar snapshots/ticks e manter o estado da sessão vivo.

DONO ÚNICO DO ESTADO (corrige a violação V3)
    Antes o `Estado` do coletor e o `MotorA9` mantinham `mids`, `mids_dia` e
    `ticks` em paralelo, e o `main` copiava de um para o outro. Agora:
      - `EstadoDeMercado` guarda o que o app precisa (último snapshot, ladder,
        contadores, agregado por segundo para o arquivo);
      - `SessaoA9` guarda as janelas que a REGRA precisa;
      - este caso de uso é o único lugar que escreve nos dois, num passo só.
    Não existe mais cópia manual de janela entre camadas.

O QUE ELE NÃO FAZ
    Não cria thread, não dorme, não reconecta. Quem dita o ritmo é o
    orquestrador (infra). Aqui é `aplicar_snapshot(...)`/`aplicar_tick(...)`.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from datetime import date

from ..dominio.lado import LADO_ASK, LADO_BID, lado_inferido
from ..dominio.mercado import AgregadoSegundo, Snapshot, Tick
from ..dominio.parametros import JANELA_AGRESSAO, JAN_MEMORIA
from .sessao import SessaoA9

#: Teto da fita que o `EstadoDeMercado` guarda para o bookmap/gravação.
#: Mesmo valor do default de `ColetarSnapshot.max_ticks` — declarado aqui
#: porque o `EstadoDeMercado` é construído antes e precisa do teto no `deque`.
TICKS_MAX_PADRAO = 20_000

#: Quantos segundos de volume agressivo o bookmap recebe no frame.
#: 300 s = 5 min de histórico. Cobre a janela padrão do Bookmap (15 min é
#: configurável, mas o app pede de novo a cada frame — o buffer só precisa
#: cobrir o que pode aparecer numa tela). Cada segundo custa 2 floats.
VOL_SEGUNDOS = 300

#: Teto da fila de snapshots para o gravador. 600 = 1 min a 10 Hz.
#: `arquiva()` roda a 5 Hz; a fila absorve o descompasso sem perder dado no
#: caso normal e sem crescer sem limite se o banco travar.
FILA_SNAP_MAX = 600

#: Idade máxima (segundos) para considerar um fluxo vivo.
#: 5 s = 50 snapshots do book ou 100 ticks perdidos. Rápido o bastante para
#: avisar antes do operador perder uma entrada, folgado o bastante para não
#: piscar em mercado calmo.
LIMITE_S = 5.0


class EstadoDeMercado:
    """Memória compartilhada: o que o app desenha e o gravador arquiva.

    Lock curto e sem I/O dentro; escritas são troca de referência e `append`.
    """

    def __init__(self, simbolo: str, janela_dia: int = 200_000):
        self.simbolo = simbolo
        self.lock = threading.RLock()
        self.snapshot: Snapshot | None = None
        # `deque` com teto, não `list` com `del [0]`: remover o primeiro item
        # de uma lista de 20 mil custa 20 mil movimentos de memória a CADA
        # tick. `deque(maxlen=...)` descarta o mais antigo em O(1).
        # `list(...)` continua funcionando em todas as leituras (slicing,
        # iteração, `len`) — o contrato público não muda.
        #: Onde a captura parou, persistível (05/12/2026). `None` = só memória.
        #: Vive aqui (e não no `Coletor`) porque é o `ThreadTick` que recebe
        #: este objeto e sabe o relógio do SERVIDOR.
        self.cobertura = None
        #: Teto do furo recuperável sozinho no boot.
        self.janela_cobertura_s = 3600
        self.mids: deque[float] = deque(maxlen=JAN_MEMORIA)   # espelho p/ diagnóstico
        self.ticks: deque[Tick] = deque(maxlen=TICKS_MAX_PADRAO)
        self.agregado: dict[int, AgregadoSegundo] = {}
        # Volume agressivo DISCRETO por segundo: {epoch_s: [compra, venda]}.
        # Separado de `agregado` (que acumula o dia para o Volume Profile)
        # porque o bookmap precisa do valor DAQUELE segundo, não do acumulado.
        self.vol_por_segundo: dict[int, list[float]] = {}
        self.n_snap = 0
        self.n_tick = 0
        self.n_reconexao = 0
        self.latencias_ms: deque[float] = deque(maxlen=500)
        self.erros: list[str] = []
        self.ultimo_tick_ts = 0.0
        # Leilão (book cruzado/travado). Contado e marcado para que a
        # abertura/fechamento fique auditável em vez de invisível.
        self.n_leilao = 0
        self.ultimo_leilao_ts = 0.0
        # Data do pregão corrente (BRT). `None` até o primeiro evento: não se
        # inventa dia antes de ver o dado.
        self.data_pregao_atual: date | None = None
        # Fechamento do último pregão encerrado — o que sobra para D-1.
        self.fechamento_d_anterior: float | None = None
        # Períodos em que só um dos fluxos estava chegando. Registrar aqui é
        # o que permite, depois, dizer "este trecho não tem book" sem
        # adivinhar pelo buraco na tabela: o dado faltante é DECLARADO na
        # hora, não inferido no fim.
        self.degradados: list[dict] = []
        self.janela_dia = janela_dia
        self.inicio = time.time()
        # Motor de microestrutura: Volume Profile (sessão + janela móvel),
        # Delta, OFI e detectores. Atualizado em O(1) por tick/snapshot.
        # Ver `dominio/rastreador.py`.
        from ..dominio.rastreador import RastreadorMicroestrutura
        self.micro = RastreadorMicroestrutura()

    def vira_o_dia(self, data_evento: date) -> bool:
        """Detecta virada de pregão e limpa os acumuladores intradiários.

        POR QUE EXISTE
            Até 21/11/2026 não havia NENHUMA detecção de virada de dia: o
            `mids_dia` é `deque(maxlen=200_000)` e atravessava a noite. Zonas e
            pernadas do pregão seguinte eram calculadas com preço do dia
            anterior — corrupção silenciosa no início de todo pregão.

        O QUE FAZ
            Quando a data BRT do evento difere da `data_pregao_atual`, guarda o
            último mid como fechamento de D-1 e LIMPA `mids`/`ticks`/`agregado`
            antes de o novo evento ser processado.

        O QUE NÃO FAZ
            Não toca no `SessaoA9` — quem zera a sessão é `ColetarSnapshot`,
            que é o dono único dos dois estados (ver docstring do módulo).

        Devolve True se houve virada. Thread-safe.
        """
        with self.lock:
            if self.data_pregao_atual is None:
                self.data_pregao_atual = data_evento
                return False
            if data_evento == self.data_pregao_atual:
                return False
            if self.mids:
                self.fechamento_d_anterior = self.mids[-1]
            self.mids.clear()
            self.ticks.clear()
            self.agregado.clear()
            self.data_pregao_atual = data_evento
            # O motor de microestrutura tem virada própria: arquiva o perfil
            # da sessão encerrada em `perfil_d1` ANTES de zerar.
            self.micro.zera_dia()
            return True

    def registra_degradado(self, qual: str) -> None:
        """Anota que `qual` ('book' ou 'tick') parou e o outro continua.

        Não abre um período novo a cada checagem: se o último registro é do
        mesmo fluxo e tem menos de 60 s, é o MESMO período degradado.
        """
        with self.lock:
            agora = time.time()
            if (self.degradados
                    and self.degradados[-1]["qual"] == qual
                    and agora - self.degradados[-1]["fim"] < 60):
                self.degradados[-1]["fim"] = agora
                self.degradados[-1]["n"] += 1
                return
            self.degradados.append({"qual": qual, "inicio": agora,
                                    "fim": agora, "n": 1})

    @property
    def ultimo_book_ts(self) -> float:
        snap = self.snapshot
        return snap.ts.timestamp() if snap is not None else 0.0

    def stats(self) -> dict:
        with self.lock:
            lat = sorted(self.latencias_ms)
            agora = time.time()
            # SAÚDE POR FLUXO (23/11/2026)
            # `n_tick` e `n_snap` são acumuladores: crescem desde o boot e
            # nunca diminuem. Se um fluxo morre, o número CONGELA — e congelar
            # é indistinguível de "está tudo bem" num painel que só mostra
            # total. Foi exatamente o que aconteceu hoje: 130.520 ticks
            # parados desde 10:04 e a tela parecendo saudável.
            #
            # Aqui publicamos a IDADE do último dado de cada fluxo, que é o
            # número que responde "está chegando agora?".
            idade_tick = (round(agora - self.ultimo_tick_ts, 1)
                          if self.ultimo_tick_ts else None)
            ult_book = self.ultimo_book_ts or 0.0
            idade_book = round(agora - ult_book, 1) if ult_book else None
            return {
                "n_snap": self.n_snap,
                "n_tick": self.n_tick,
                "n_reconexao": self.n_reconexao,
                "lat_med": round(lat[len(lat) // 2], 1) if lat else None,
                "lat_p95": round(lat[int(len(lat) * 0.95)], 1) if lat else None,
                "uptime": round(agora - self.inicio, 1),
                # `*_ok` = chegou algo nos últimos LIMITE_S. Um fluxo morto
                # vira False em segundos, sem esperar o fim do dia.
                "tick_ok": idade_tick is not None and idade_tick < LIMITE_S,
                "book_ok": idade_book is not None and idade_book < LIMITE_S,
                "idade_tick_s": idade_tick,
                "idade_book_s": idade_book,
                # Últimos erros (o `_trata_falha` mantém no máximo 20).
                "erros": list(self.erros[-5:]),
            }


class ColetarSnapshot:
    """Aplica leituras da fonte ao estado e à sessão."""

    def __init__(self, estado: EstadoDeMercado, sessao: SessaoA9,
                 max_ticks: int = 20_000):
        self.estado = estado
        self.sessao = sessao
        #: Fila de snapshots ainda não gravados. Ver `aplicar_snapshot`.
        self._fila_snap: deque = deque(maxlen=FILA_SNAP_MAX)
        self.max_ticks = max_ticks

    # ----------------------------------------------------------- escritas
    def _vira_se_preciso(self, ts) -> bool:
        """Chama a virada de dia do estado e, se virou, zera a sessão.

        A limpeza do `EstadoDeMercado` e do `SessaoA9` acontece AQUI porque
        este caso de uso é o dono único dos dois estados (ver docstring do
        módulo). Sem isto a sessão continuaria com `mids_dia` da véspera e o
        primeiro `passo()` do dia seguinte calcularia zonas sobre o preço de
        ontem.
        """
        data_ev = ts.date() if hasattr(ts, "date") else ts
        if not self.estado.vira_o_dia(data_ev):
            return False
        self.sessao.zera_dia()
        return True

    def aplicar_snapshot(self, snap: Snapshot) -> bool:
        """Grava o snapshot e alimenta a sessão.

        Devolve False quando o snapshot NÃO alimentou a sessão. Dois motivos,
        e a diferença importa para gravar:

          - book inválido/cruzado (leilão): registra em `estado` para o
            histórico ficar completo e a `em_leilao` ser observável, mas NÃO
            empurra o mid para a sessão — durante leilão não se decide entrada;
          - é o caminho normal num pregão comum: True.

        Antes de 21/11/2026 o adaptador DESCARTava o book de leilão antes de
        chegar aqui, e o dia perdia justamente a abertura e o fechamento.
        """
        em_leilao = not snap.valido
        self._vira_se_preciso(snap.ts)
        with self.estado.lock:
            self.estado.snapshot = snap
            # Fila para o gravador: `arquiva()` roda a 5 Hz e o book chega a
            # 10 Hz — sem fila, metade dos snapshots era sobrescrita antes de
            # ser gravada (medido: 7.482 em memória, 345 no banco).
            self._fila_snap.append(snap)
            if len(self._fila_snap) > FILA_SNAP_MAX:
                # Gravador parado há muito: descarta o mais antigo em vez de
                # crescer sem limite. Mesma política do buffer do banco.
                self._fila_snap.popleft()
            # `estado.ladder` FOI REMOVIDO (auditoria 02/12/2026, arquitetura)
            #   Era uma segunda cópia do book, derivada de `snap` a cada
            #   snapshot, para o "formato do Estado". Ninguém a lia: o contrato
            #   do WS monta a escada por `snap.por_lado()` e o gravador, a
            #   microestrutura e o rastreador usam `snap.ladder`. Só os testes
            #   a liam — cópia morta que ainda precisava ser mantida coerente.
            #
            #   O custo não era CPU (0,88 µs/snapshot, 206 ms por dia de
            #   pregão). Era ter DUAS verdades do mesmo book que podiam
            #   divergir sem ninguém notar. Uma fonte, agora: o snapshot.
            self.estado.n_snap += 1
            if em_leilao:
                self.estado.n_leilao += 1
                self.estado.ultimo_leilao_ts = snap.ts.timestamp()
            else:
                self.estado.mids.append(snap.mid)      # deque: teto é implícito
                self.estado.agregado[int(snap.ts.timestamp())] = _agrega_snapshot(
                    self.estado.agregado.get(int(snap.ts.timestamp())), snap)
            # Microestrutura: OFI e detectores dependem do book. Roda também
            # em leilão — o `empurra_snapshot` recusa book cruzado, então o OFI
            # não é contaminado, mas as filas ficam atualizadas.
            self.estado.micro.empurra_snapshot(snap)
        if em_leilao:
            return False
        # Caminho ÚNICO de execução com latência (auditoria 01/12/2026)
        #   `empurra_snapshot` é o único método que preenche `_pendente`:
        #   precisa do BID/ASK do instante (comprar no ask, vender no bid),
        #   e só o mid não diz qual usar. Este laço chamava só `empurra()`,
        #   então com `latencia_execucao_ms > 0` a ordem pendente nunca
        #   preenchia — o A9 ficava mudo e o teste que cobria o caminho
        #   exercitava um método que a produção não usava.
        #   `empurra_snapshot` já faz `empurra()` + preenchimento.
        self.sessao.empurra_snapshot(snap, snap.ts.timestamp())
        return True

    def aplicar_tick(self, tick: Tick) -> None:
        self._vira_se_preciso(tick.ts)
        with self.estado.lock:
            self.estado.ticks.append(tick)             # deque: teto é implícito
            self.estado.n_tick += 1
            self.estado.ultimo_tick_ts = tick.ts.timestamp()
            seg = int(tick.ts.timestamp())
            self.estado.agregado[seg] = _agrega_tick(
                self.estado.agregado.get(seg), tick)
            # Volume agressivo DISCRETO por segundo — o que o bookmap desenha.
            # O(1): soma num dict e poda o segundo que saiu da janela.
            self._soma_vol_segundo(seg, tick.lado, tick.volume)
            # Volume Profile / Delta / janela de fluxo. O(1) por tick.
            self.estado.micro.empurra_tick(tick)
        self.sessao.empurra_tick(tick.ts.timestamp(), tick.lado, tick.volume)

    def _soma_vol_segundo(self, seg: int, lado: int, volume: float) -> None:
        """Acumula volume agressivo no balde do SEGUNDO — chamado sob o lock.

        POR QUE POR SEGUNDO E NÃO JANELA MÓVEL (23/11/2026)
            O bookmap desenha uma coluna por snapshot. Se cada coluna recebe a
            soma acumulada dos últimos 30 s, as colunas formam uma RAMPA: os
            segundos antigos vão expirando e o valor cai sozinho, sem que o
            mercado tenha mudado. Pior: as colunas mais à direita zeram quando
            a janela ainda não encheu, deixando um vazio no presente.

            Aqui cada segundo tem seu próprio balde. A coluna mostra o que foi
            NEGOCIADO naquele segundo — nem rampa de expiração, nem vazio à
            direita.

        Limite de memória: `VOL_SEGUNDOS` baldes. Só o bookmap usa.
        """
        if not lado:
            return      # neutro (leilão/cross) não é agressão de nenhum lado
        balde = self.estado.vol_por_segundo.get(seg)
        if balde is None:
            balde = [0.0, 0.0]
            self.estado.vol_por_segundo[seg] = balde
            # Poda preguiçosa: o custo amortiza porque cada segundo é criado
            # uma vez só. Remove o que ficou fora da janela do bookmap.
            if len(self.estado.vol_por_segundo) > VOL_SEGUNDOS * 2:
                corte = seg - VOL_SEGUNDOS
                for k in [k for k in self.estado.vol_por_segundo if k < corte]:
                    del self.estado.vol_por_segundo[k]
        if lado > 0:
            balde[0] += float(volume or 0.0)
        else:
            balde[1] += float(volume or 0.0)

    def vol_agressivo_recente(self, agora: float | None = None) -> list[tuple[int, float, float]]:
        """Últimos segundos como `[(epoch_s, compra, venda)]`, do mais antigo.

        O app usa isto para pintar cada coluna com o volume do SEU segundo.
        Segundos sem negócio ficam de fora: ausência de dado não é zero, e
        preencher com zero desenharia barra vazia num segundo que só não teve
        agressão.
        """
        t = agora if agora is not None else (
            self.estado.snapshot.ts.timestamp() if self.estado.snapshot else 0.0)
        if not t:
            return []
        corte = int(t) - VOL_SEGUNDOS
        with self.estado.lock:
            itens = [(s, v[0], v[1]) for s, v in self.estado.vol_por_segundo.items()
                     if s >= corte]
        return sorted(itens)

    def repoe_agressao(self) -> None:
        """Repassa à sessão os ticks dentro da janela de agressão.

        Substitui o acesso direto a `motor._ticks` que existia no `main`.
        """
        agora = self.estado.snapshot.ts.timestamp() if self.estado.snapshot else 0.0
        if not agora:
            return
        corte = agora - JANELA_AGRESSAO
        # FILTRO POR EPOCH, NÃO POR `.timestamp()` (medido 02/12/2026)
        #   Antes: `[(t.ts.timestamp(), ...) for t in ticks
        #            if t.ts.timestamp() >= agora - 30 and t.lado]`
        #
        #   Dois custos somados, ambos invisíveis no resultado (os números
        #   saíam certos) e caros no relógio:
        #
        #   1. `t.ts.timestamp()` era chamado DUAS vezes por tick. Com o deque
        #      cheio (20.000 ticks) dão 40.000 conversões de fuso por ciclo,
        #      a 10 Hz = 400.000 por segundo. Medido: 8,31 ms por ciclo.
        #   2. O laço percorria o deque INTEIRO para ficar com 30 s. Dos
        #      20.000 ticks, só ~6.000 passavam.
        #
        #   CUIDADO COM A BORDA (o primeiro corte que tentei errou aqui):
        #   `time_msc` é um int TRUNCADO pelo MT5, enquanto `ts.timestamp()`
        #   é float. Comparar `time_msc >= int(corte*1000)` deixa entrar um
        #   tick que o filtro antigo recusava — o conjunto mudou de 6.000
        #   para 6.001. Como a janela de agressão é uma CONTA, mudar o
        #   conjunto muda o número.
        #
        #   Por isso `time_msc` serve só para PARAR CEDO (ele é ≤ o instante
        #   real, então parar nele é conservador), e a decisão da borda usa o
        #   mesmo float do filtro antigo — chamado uma vez, só para os
        #   candidatos, em vez de duas vezes para todos.
        limite_msc = int(corte * 1000) - 1   # -1: margem do truncamento
        recentes = []
        with self.estado.lock:
            for t in reversed(self.estado.ticks):
                if t.time_msc < limite_msc:
                    break
                ts = t.ts.timestamp()        # uma vez, só nos candidatos
                if ts >= corte and t.lado:
                    recentes.append((ts, t.lado, t.volume))
        # `reversed` inverteu; restaurar a ordem temporal (invariante do
        # consumidor: a fita chega na sequência causal).
        recentes.reverse()
        self.sessao.repoe_agressao(recentes)

    # ------------------------------------------------------------ leituras
    def retrato(self) -> dict:
        with self.estado.lock:
            return {
                "snapshot": self.estado.snapshot,
                "ladder": tuple(self.estado.snapshot.por_lado()) if self.estado.snapshot else (),
                "ticks": list(self.estado.ticks),
                "n_snap": self.estado.n_snap,
                "n_tick": self.estado.n_tick,
                "n_reconexao": self.estado.n_reconexao,
            }

    def saudavel(self, limite_s: float = 5.0) -> bool:
        import time
        return (time.time() - self.estado.ultimo_book_ts) < limite_s

    def drenar_snapshots(self) -> list[Snapshot]:
        """Saca todos os snapshots pendentes para o gravador.

        Existe porque o leitor de book roda a ~10 Hz e `arquiva()` a 5 Hz.
        Sem a fila, o snapshot anterior era sobrescrito em `estado.snapshot`
        antes de ser gravado — o heatmap recebia ~2 s por linha e desenhava
        degraus planos onde havia book andando.
        """
        with self.estado.lock:
            pendentes = list(self._fila_snap)
            self._fila_snap.clear()
        return pendentes

    def drenar_agregados(self, antes_de_seg: int) -> list[AgregadoSegundo]:
        """Saca os segundos já fechados para o arquivo. Sem isso o dict cresce."""
        with self.estado.lock:
            prontos = [a for s, a in self.estado.agregado.items() if s < antes_de_seg]
            for a in prontos:
                self.estado.agregado.pop(a.ts, None)
        return prontos


def _agrega_snapshot(atual: AgregadoSegundo | None, snap: Snapshot) -> AgregadoSegundo:
    """Acumula um snapshot no agregado do segundo (médias ponderadas)."""
    base = atual or AgregadoSegundo(ts=int(snap.ts.timestamp()), bid=snap.bid,
                                    ask=snap.ask, mid=snap.mid)
    vb = va = 0
    pb = pa = 0.0
    for lado, preco, vol in snap.por_lado():
        if lado == LADO_BID:
            vb += vol
            pb += preco * vol
        else:
            va += vol
            pa += preco * vol
    return AgregadoSegundo(
        ts=base.ts, bid=snap.bid, ask=snap.ask, mid=snap.mid,
        nivel_bid=(pb / vb) if vb else 0.0,
        nivel_ask=(pa / va) if va else 0.0,
        vol_bid=base.vol_bid, vol_ask=base.vol_ask,
        n_snap=base.n_snap + 1,
    )


def _agrega_tick(atual: AgregadoSegundo | None, tick: Tick) -> AgregadoSegundo:
    seg = int(tick.ts.timestamp())
    base = atual or AgregadoSegundo(ts=seg, bid=tick.bid, ask=tick.ask,
                                    mid=(tick.bid + tick.ask) / 2)
    vol_bid = base.vol_bid + (int(tick.volume) if tick.lado > 0 else 0)
    vol_ask = base.vol_ask + (int(tick.volume) if tick.lado < 0 else 0)
    return AgregadoSegundo(
        ts=base.ts, bid=base.bid, ask=base.ask, mid=base.mid,
        nivel_bid=base.nivel_bid, nivel_ask=base.nivel_ask,
        vol_bid=vol_bid, vol_ask=vol_ask, n_snap=base.n_snap,
    )


__all__ = ["EstadoDeMercado", "ColetarSnapshot", "lado_inferido", "LADO_BID", "LADO_ASK"]
