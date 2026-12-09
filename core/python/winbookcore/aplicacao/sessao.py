"""SessaoA9 — a máquina de estados da estratégia, sem I/O.

Este é o objeto que antes era `MotorA9` (239 linhas misturando cálculo,
posição e envio de ordem). Aqui ele:
  - tem DONO ÚNICO do estado da sessão (janelas, posição, trades, modo);
  - NÃO envia ordem: quando decide entrar/sair, devolve o evento e quem
    chama (o caso de uso) aplica o efeito pela porta `ExecutorDeOrdem`;
  - não sabe o que é WebSocket, banco, RPyC ou asyncio.

JANELAS DE MEMÓRIA (responsabilidade desta classe, não do domínio)
    mids     -> janela curta, base das zonas            (JAN_MEMORIA)
    mids_dia -> janela do dia, base do zigzag/pernadas  (JAN_DIA_MAX)
    _ticks   -> fita da janela de agressão              (JANELA_AGRESSAO)

REGRAS QUE NÃO SE DOBRAM (A9 medido — não são "boas práticas", são o modelo)
    - uma posição por vez;
    - alvo/stop vêm dos percentis das pernadas do dia;
    - modo padrão `paper`, e `real` exige confirmação;
    - `paper` NUNCA produz ordem, em nenhum caminho.
"""
from __future__ import annotations

import threading
from collections import deque

from ..dominio import a9
from ..dominio.a9_incremental import (
    DesvioIncremental, ZigZagIncremental, ZonasIncrementais,
)
from ..dominio.parametros import (
    ALVO_PCT, CONFIRMACAO_REAL, CUSTO_SEM_SPREAD, EMA_INCLINACAO_JANELA_S,
    MARGEM_ALVO_PTS,
    EMA_MEIA_VIDA_S, FILTRO_ZIG, JANELA_AGRESSAO, JANELA_INSTANTANEA_S,
    JAN_DIA, JAN_DIA_MAX, JAN_MEMORIA, PERNADAS_MIN, STOP_PCT,
)


class SessaoA9:
    """Estado + decisão do A9. Sem rede, sem banco, sem relógio real."""

    def __init__(self, simbolo: str = "WINZ26", modo: str = "paper",
                 relogio=None, latencia_execucao_ms: int = 0,
                 filtro_confluencia: bool = False):
        """`latencia_execucao_ms` e `filtro_confluencia` são OPT-IN.

        Ambos desligados por padrão de propósito: os números congelados em
        `test_referencia_a9.py` foram medidos sem eles, e ligá-los por padrão
        faria a "estratégia de referência" deixar de ser a que foi medida.
        """
        self.simbolo = simbolo
        self.modo = self._normaliza_modo(modo)
        self.ativo = False
        self._relogio = relogio or _relogio_padrao
        # Ver `_procura_entrada` / `_executa_pendente`.
        self.latencia_execucao_ms = int(latencia_execucao_ms or 0)
        self._pendente: dict | None = None
        # Exige zona + fluxo a favor antes de entrar (ver `_conflui`).
        self.filtro_confluencia = bool(filtro_confluencia)
        # Contexto de microestrutura. Quem alimenta é o caso de uso; a sessão
        # só LÊ. `None` = não disponível, e o filtro recusa entrar.
        self.micro: dict | None = None

        self.mids = deque(maxlen=JAN_MEMORIA)      # janela curta (zonas)
        self.mids_dia = deque(maxlen=JAN_DIA_MAX)  # dia (pernadas)
        # Acumuladores O(1): o dia so cresce, entao zigzag/zonas/desvio sao
        # atualizaveis por mid novo em vez de re-varridos. Ver `_recalcula`.
        self._zig = ZigZagIncremental(FILTRO_ZIG)
        self._zonas = ZonasIncrementais()
        self._desvio = DesvioIncremental()
        self._mid_inseridos = 0    # quantos entraram na janela do dia
        self._ticks = deque()                      # (t_seg, lado) p/ agressão (CONTAGEM)
        self._ticks_vol = deque()                  # (t_seg, lado, volume) p/ o bookmap

        # LOCK DA FITA — os dois deques acima são escritos pelo laço de coleta
        # e lidos pelo laço do WebSocket, em threads diferentes.
        #
        # MEDIDO: sem este lock, `RuntimeError: deque mutated during iteration`
        # apareceu 7 vezes num pregão e derrubou o core; no log de 27/11 o
        # traceback saiu tanto em `agressao()` (linha 285) quanto em
        # `volume_agressao()` (300), sempre com a escrita concorrente em
        # `_alimenta_incremental`/`empurra_tick`.
        #
        # `deque` é thread-safe para append/popleft ISOLADOS, mas iterar
        # enquanto outra thread faz `clear()` ou `popleft()` não é. O lock
        # cobre a iteração inteira e os blocos que mexem e percorrem.
        self._lock_fita = threading.Lock()

        self.zonas: list[list[float]] = []
        self.pernadas: list[float] = []
        self.alvo: float | None = None
        self.stop: float | None = None
        self.sigma: float | None = None

        # ── travas de entrada (08/12/2026) ────────────────────────────────
        # EMA causal do mid, atualizada por TEMPO (nao por amostra): o
        # `passo()` so roda quando o mid muda, entao o dt varia. Guardamos a
        # serie (ts, ema) numa deque pequena para achar a EMA de ~20 s atras
        # sem varrer o dia inteiro.
        self._ema: float | None = None
        self._ema_ts: float | None = None
        self._ema_hist: deque = deque(maxlen=256)   # (ts, ema)
        self._mid_hist: deque = deque(maxlen=2048)  # (ts, mid) p/ mid_ha
        # niveis de Volume Profile da sessao (POC/VAH/VAL). Vazio ate o VP
        # existir — ver `bloqueia_sem_nivel`.
        self.niveis_vp: tuple = ()
        self.posicao: dict | None = None
        self.trades: list[dict] = []
        #: Perdas SEGUIDAS no dia (02/12/2026). Alimenta a pausa obrigatória
        #: do `LimitesRisco.perdas_consecutivas_max`, que até aqui tinha o
        #: campo e ninguém preenchia — a regra nunca disparava.
        self.perdas_consecutivas: int = 0
        #: CAPACIDADE REAL DE TRANSMITIR ORDEM (03/12/2026 — achado K3).
        #:
        #:   `None`  = não sei (sessão sem adaptador: `research/`, testes).
        #:   `True`  = o adaptador consegue enviar (`MT5_ALLOW_TRADING=1`).
        #:   `False` = o adaptador recusa tudo.
        #:
        #:   DIFERENTE DE `modo`: `modo == "real"` diz "a regra está
        #:   autorizada"; este campo diz "e as ordens conseguiriam sair".
        #:   `ligar("real")` recusa quando é `False`, e o painel mostra os
        #:   dois — antes ele exibia `real` com toda entrada recusada.
        #:
        #:   Quem preenche é o composition root (`wiring.montar`), que é o
        #:   único que tem o `ExecutorMT5` em mãos.
        self.capacidade_execucao: bool | None = None
        self.ultimo_mid: float | None = None
        self.ultimo_erro: str | None = None
        #: ORDEM CUJO RESULTADO É DESCONHECIDO (02/12/2026).
        #:
        #: `None` = estado determinado. Um dict quando o envio falhou de um
        #: jeito que não permite saber se a corretora executou (exceção na
        #: ponte, consulta de posições indisponível). Nesse caso o estado
        #: virtual NÃO é alterado — fica explicitamente indefinido até que
        #: alguém reconcilie. Presumir qualquer lado seria inventar; e presumir
        #: "não executou" com a corretora posicionada é o pior dos dois.
        #: Publicado no contrato para o operador ver na tela.
        self.estado_indeterminado: dict | None = None
        # ultimo mid para o qual zonas/pernadas foram recalculadas — ver `passo()`
        self._ultimo_mid_calculado: float | None = None
        # ligar/parar abre e fecha a PONTA (fonte + coletor). Registrado aqui,
        # na fronteira de comando, porque quem liga a ponta é outro caso de uso
        # (`LigarPonta`) — o `estado()` sai de um lugar só e o app não depende
        # de ler `na_fonte` de duas camadas diferentes.
        self.ponte = "desligada"                   # desligada | ligando | ligada
        self.ponte_erro: str | None = None
        self._ultimo_mid_push: float | None = None
        self._ts = 0.0

    # ------------------------------------------------------------ ciclo
    def ligar(self, modo: str = "paper", confirmacao: str | None = None) -> dict:
        """Liga a sessão. `real` exige `confirmacao == CONFIRMO` E capacidade.

        A validação de modo também acontece na fronteira (servidor WS). Repetir
        aqui é barato e garante que um chamador direto não fure a regra.

        SEGUNDO CADEADO AQUI TAMBÉM (03/12/2026 — achado K3)
            Antes: `modo="real"` virava sem consultar `MT5_ALLOW_TRADING`. O
            adaptador recusava toda ordem e a aplicação mostrava `real` — o
            painel dizia "operando" enquanto nada saía, o P&L virtual corria
            e `perdas_consecutivas` acumulava perda que não existiu.

            Foram levantados 7 caminhos que entram em modo real; seis não
            consultavam a capacidade (este é o mais usado).

            `is False` e não `if not`: `None` significa "não sei" — sessão
            sem adaptador (`research/`, testes de regra em replay). Sem
            adaptador NÃO existe ordem possível, então bloquear `None` não
            protege nada e quebraria a medição da regra.
        """
        modo = self._normaliza_modo(modo)
        if modo == "real" and confirmacao != CONFIRMACAO_REAL:
            return {"ok": False, "msg": "modo real exige confirmacao"}
        if modo == "real" and self.capacidade_execucao is False:
            msg = ("modo real exige MT5_ALLOW_TRADING=1 "
                   "(capacidade desligada: nenhuma ordem sairia)")
            self.ultimo_erro = msg
            return {"ok": False, "msg": msg}
        if self.ativo:
            return {"ok": True, "msg": f"ja rodando em {self.modo}"}
        self.modo = modo
        self.ativo = True
        return {"ok": True, "msg": f"rodando em {self.modo}"}

    def parar(self) -> dict:
        self.ativo = False
        return {"ok": True, "msg": "parado"}

    def zera_dia(self) -> None:
        """Limpa as janelas intradiárias na virada de pregão.

        QUEM CHAMA
            `ColetarSnapshot._vira_se_preciso()` quando a data BRT do evento
            muda. O `EstadoDeMercado` limpa o que é dele; esta classe limpa o
            que é dela — as duas partes, no mesmo passo, senão o dia seguinte
            começaria com zonas calculadas sobre o preço de ontem.

        O QUE NÃO É LIMPO (de propósito)
            `trades` — é o histórico da sessão, não do dia. Apagar perderia o
            placar que o app mostra.
            `modo`, `ativo` — o operador não pediu para parar.
            `_relogio`, `simbolo` — não são estado de mercado.
        """
        self.mids.clear()
        self.mids_dia.clear()
        # Acumuladores do dia: zerar junto, senão o preço de ontem continua
        # no zigzag e nas zonas do pregão novo.
        self._zig = ZigZagIncremental(FILTRO_ZIG)
        self._zonas = ZonasIncrementais()
        self._desvio = DesvioIncremental()
        self._mid_inseridos = 0
        with self._lock_fita:
            self._ticks.clear()
            self._ticks_vol.clear()
        self.zonas = []
        self.pernadas = []
        self.alvo = None
        self.stop = None
        self.sigma = None
        self.ultimo_mid = None
        self._ultimo_mid_push = None
        self._ultimo_mid_calculado = None
        # Perdas seguidas são um travamento do DIA (02/12/2026): pregão novo
        # começa com zero, senão a pausa de ontem bloquearia a abertura.
        self.perdas_consecutivas = 0
        # Posição aberta atravessa a virada: fechar no meio seria inventar uma
        # saída que o mercado não deu. Ela fica e será resolvida pelo primeiro
        # `passo()` do dia seguinte, com alvo/stop já recalculados.

    def ja_tem_dia(self) -> bool:
        """A janela do dia está semeada (histórico carregado ou dado chegando).

        Decide se o `ligar` precisa ler o histórico do banco de novo: religar
        com a ponta já no ar não pode duplicar o dia que já chegou pela fita.
        """
        return bool(self.mids_dia)

    # ------------------------------------------------------- entrada de dado
    def aquecer(self, mids_hist) -> int:
        """Alimenta o dia com histórico (leitura única no start).

        O histórico vai ANTES do que já está na memória: metade do dia real
        colada depois dos mids de agora viraria um salto de preço no zigzag.
        """
        if not mids_hist:
            return 0
        mids = list(mids_hist)[-JAN_DIA:]
        janela = mids + list(self.mids_dia)
        self.mids_dia.clear()
        self.mids_dia.extend(janela[-JAN_DIA_MAX:])
        self.mids.clear()
        self.mids.extend(janela[-JAN_MEMORIA:])
        self.ultimo_mid = janela[-1]
        # Reconstroi os acumuladores sobre a janela final. Aquecer é uma vez
        # por start: varrer aqui custa o preço de um `_recalcula` antigo, o
        # que é aceitável — o que não pode é pagar isso 10×/s.
        self._zig = ZigZagIncremental(FILTRO_ZIG)
        self._zonas = ZonasIncrementais()
        self._desvio = DesvioIncremental()
        self._mid_inseridos = 0
        for m in self.mids_dia:
            self._alimenta_incremental(m)

        self._ultimo_mid_push = janela[-1]
        self._recalcula()
        # `_recalcula()` acabou de rodar para este mid; sem isto o primeiro
        # `passo()` com o mesmo mid recalcularia de novo (custo dobrado na
        # abertura, que é justamente quando a janela está maior).
        self._ultimo_mid_calculado = janela[-1]
        return len(mids)

    def empurra(self, mid: float | None, ts: float | None = None,
                lateral=None) -> None:
        """Novo mid. `lateral` é ignorado: a agressão entra por `empurra_tick`."""
        if mid is None:
            return
        ts = self._relogio() if ts is None else ts
        self._ts = ts
        self.ultimo_mid = mid
        if mid != self._ultimo_mid_push:
            self.mids.append(mid)
            self.mids_dia.append(mid)
            self._alimenta_incremental(mid)
            self._ultimo_mid_push = mid
        self._atualiza_ema(mid, ts)
        self._poda_agressao(ts)

    def _atualiza_ema(self, mid: float, ts: float) -> None:
        """EMA causal do mid, com constante de tempo em SEGUNDOS.

        POR QUE DT E NAO Nº DE AMOSTRAS
            `empurra` so e chamado quando o mid muda, entao o intervalo entre
            atualizacoes varia com o regime. Ver `alpha_de_meia_vida`.

        Primeira chamada: a EMA nasce igual ao mid (sem historico, a media e
        o proprio preco). Antes disso `_ema` e None e as travas direcionais
        deixam passar — nao se bloqueia entrada por falta de dado.
        """
        if self._ema is None or self._ema_ts is None:
            self._ema = mid
        else:
            dt = ts - self._ema_ts
            alpha = a9.alpha_de_meia_vida(EMA_MEIA_VIDA_S, dt)
            self._ema = a9.ema(self._ema, mid, alpha)
        self._ema_ts = ts
        self._ema_hist.append((ts, self._ema))
        self._mid_hist.append((ts, mid))

    def ema_ha(self, segundos: float) -> float | None:
        """EMA do instante mais recente que esteja pelo menos `segundos` atras.

        Causal por construcao: so olha o historico ja gravado.
        """
        if not self._ema_hist:
            return None
        alvo = self._ema_hist[-1][0] - segundos
        escolhido = None
        for t, v in reversed(self._ema_hist):
            if t <= alvo:
                escolhido = v
                break
        return escolhido

    def agressao_janela(self, janela_s: float) -> tuple[int, int]:
        """Contagem de compra/venda nos ultimos `janela_s` segundos.

        Mesma unidade de `agressao()` (CONTAGEM de negocios, nao volume) —
        usar volume aqui mudaria a regra medida (ADR-0003). So a janela muda.
        """
        corte = (self._ts or 0.0) - janela_s
        comp = vend = 0
        with self._lock_fita:
            for t, lado in reversed(self._ticks):
                if t < corte:
                    break
                if lado > 0:
                    comp += 1
                elif lado < 0:
                    vend += 1
        return comp, vend

    def mid_ha(self, segundos: float) -> float | None:
        """Mid de ~`segundos` atras.

        Usa a serie `(ts, mid)` — e NAO a da EMA: a trava instantanea compara
        `mid_atual` contra `mid` de 2 s atras, e comparar contra a EMA seria
        comparar com uma media ja suavizada, que empurra o resultado na
        direcao desejada (viés).
        """
        if not self._ts or not self._mid_hist:
            return None
        alvo = self._ts - segundos
        for t, v in reversed(self._mid_hist):
            if t <= alvo:
                return v
        return None

    def empurra_snapshot(self, snap, ts: float | None = None) -> dict | None:
        """Snapshot completo: atualiza mid E preenche ordem pendente.

        POR QUE SEPARADO DE `empurra`
            `empurra` recebe só o mid. Para executar uma ordem com latência
            é preciso o BID e o ASK do instante — comprar preenche no ask,
            vender no bid. Só o mid não diz qual dos dois usar.

            Quando `latencia_execucao_ms == 0` não há pendente e este método é
            só `empurra` + nada. O caminho de referência não muda.

        Devolve o evento de entrada se a ordem pendente foi preenchida agora.
        """
        if snap is None:
            return None
        self.empurra(snap.mid, ts if ts is not None else snap.ts.timestamp())
        p = self._pendente
        # A condição é `p is None`, não `p is None or not self.ativo`
        # (auditoria 01/12/2026): `parar()` desliga `ativo`, mas o pendente
        # ficava em pé para sempre — nenhum caminho o limpava, e a próxima
        # sessão herdava uma ordem órfã. Se a regra foi desligada, a ordem
        # pendente morre junto: descartada, não executada.
        if p is None:
            return None
        if not self.ativo:
            self._pendente = None
            return None
        agora = self._relogio()
        if agora < p["t_executa"]:
            return None
        # Só executa com book utilizável: não se preenche ordem em leilão.
        if getattr(snap, "em_leilao", False):
            return None
        preco = float(snap.ask) if p["direcao"] > 0 else float(snap.bid)
        if preco <= 0:
            return None
        # ORDEM IMPORTA: `_executa_pendente` lê `self._pendente`. Limpar
        # antes devolvia None sempre — o bug só apareceu no teste.
        ev = self._executa_pendente(preco)
        self._pendente = None
        return ev

    def empurra_tick(self, ts: float, lado: int, volume: float = 0.0) -> None:
        """Tick da fita. lado: +1 compra, -1 venda, 0 indefinido (descartado).

        `volume` NÃO entra na decisão (o A9 medido usa contagem de negócios —
        ver `agressao()`); ele alimenta só `volume_agressao()`, que é o que o
        bookmap desenha.
        """
        if lado:
            with self._lock_fita:
                self._ticks.append((ts, lado))
                self._ticks_vol.append((ts, lado, float(volume or 0.0)))
        self._poda_agressao(ts)

    def repoe_agressao(self, ticks) -> None:
        """Repõe a janela de agressão a partir de `(ts, lado)` recentes.

        Existe porque o coletor mantém a fita e a sessão precisa enxergá-la.
        Antes isso era feito escrevendo em `motor._ticks` de fora — o
        orquestrador furava o encapsulamento. Esta é a porta de entrada.
        """
        with self._lock_fita:
            self._ticks.clear()
            self._ticks_vol.clear()
        for item in ticks:
            ts, lado = item[0], item[1]
            vol = item[2] if len(item) > 2 else 0.0
            if lado:
                self._ticks.append((ts, lado))
                self._ticks_vol.append((ts, lado, float(vol or 0.0)))
        if self._ts:
            self._poda_agressao(self._ts)

    def _poda_agressao(self, agora: float) -> None:
        corte = agora - JANELA_AGRESSAO
        with self._lock_fita:
            while self._ticks and self._ticks[0][0] < corte:
                self._ticks.popleft()
            while self._ticks_vol and self._ticks_vol[0][0] < corte:
                self._ticks_vol.popleft()

    def agressao(self) -> tuple[int, int]:
        """Agressão que a REGRA usa: CONTAGEM de negócios na janela.

        É assim que o A9 foi medido (o v5 também contava ticks), e
        `AGRESSAO_MIN = 50` está em contratos — a unidade é misturada de
        origem. NÃO troque por volume aqui: muda a entrada medida (ADR-0003).
        Para o volume (bookmap), use `volume_agressao()`.
        """
        comp = vend = 0
        with self._lock_fita:
            for _, lado in self._ticks:
                if lado > 0:
                    comp += 1
                elif lado < 0:
                    vend += 1
        return comp, vend

    def volume_agressao(self) -> tuple[float, float]:
        """Volume REAL negociado por lado na janela — o que o bookmap desenha.

        Também não é "agressão" no sentido estrito: `lado_inferido` compara o
        preço do negócio com o book do instante, e um tick dentro do spread
        não é contado em nenhum dos dois (o v5 fazia igual).
        """
        comp = vend = 0.0
        with self._lock_fita:
            for _, lado, vol in self._ticks_vol:
                if lado > 0:
                    comp += vol
                elif lado < 0:
                    vend += vol
        return comp, vend

    # ------------------------------------------------------------ recálculo
    def _recalcula(self) -> None:
        # Zonas no DIA, nao na janela curta. Medido (custo_filtro_core.py):
        # com janela curta de 6000 snaps a mediana dos trades vira -70 pts e o
        # total cai pela metade; com o dia inteiro a mediana e +74,5. A janela
        # curta reflete so a ultima meia hora, entao no fim do pregao as zonas
        # ficam para tras enquanto o preco ja saiu delas.
        #
        # INCREMENTAL DESDE 23/11/2026
        #   Antes: tres varreduras sobre `mids_dia` a cada mudanca de mid.
        #   Medido com os 150.379 mids do dia:
        #       zonas_de  89 ms   (arredonda_tick chamado 150 mil vezes: 159 ms
        #                          dentro do laco, o gargalo REAL)
        #       zigzag    29 ms
        #       _desvio   38 ms
        #   Total ~156 ms por chamada a 10 Hz = ciclo_ms de 56-229 ms (o laco
        #   tem 100 ms de orcamento). O motor gastava 100% de um nucleo.
        #
        #   Agora o mesmo estado e alimentado por mid NOVO (0,48 us no zigzag,
        #   1,0 us nas zonas) e aqui so se LE o resultado:
        #       zigzag  + pct ~ 0,56 ms
        #       zonas()        ~ 0,13 ms
        #   Resultado identico: 741 pernadas, 4 zonas, p60=96 / p30=70.
        #   Ver tests/test_a9_incremental.py e test_referencia_a9.py.
        if self._incremental_valido():
            self.pernadas = self._zig.pernadas()
            self.zonas = self._zonas.zonas()
            self.sigma = self._desvio.sigma()
        else:
            # Janela deslizante: `mids_dia` expulsou o mid mais antigo e o
            # acumulador ainda o conta. A varredura e a unica fiel aqui.
            mids = list(self.mids_dia)
            self.zonas = a9.zonas_de(mids)
            self.pernadas = a9.zigzag(mids, FILTRO_ZIG)
            self.sigma = _desvio(mids)
        if len(self.pernadas) >= PERNADAS_MIN:
            alvo = a9.pct(self.pernadas, ALVO_PCT)
            # PISO DO ALVO (09/12/2026 — achado de QA)
            #
            #   Alvo de 5,0 pts com custo de 5,06 fecha em −0,1: a operação
            #   ATINGE o alvo e ainda perde. O percentil pode cair abaixo do
            #   custo em dia de pernada curta, e nada impedia.
            #
            #   Usa `CUSTO_SEM_SPREAD`, não `CUSTO`: a entrada já cruza o
            #   spread (preenchida no ask/bid), então o que precisa ser
            #   superado é só a taxa. O teste que trava está em
            #   test_alvo_minimo_cobre_custo.py.
            piso = CUSTO_SEM_SPREAD + MARGEM_ALVO_PTS
            if alvo is not None and alvo < piso:
                alvo = piso
            self.alvo = alvo
            self.stop = a9.pct(self.pernadas, STOP_PCT)
        else:
            self.alvo = self.stop = None

    def _incremental_valido(self) -> bool:
        """O acumulador cobre exatamente o que esta em `mids_dia`?

        Falso quando a janela encheu e passou a deslizar: nesse ponto o
        acumulador conta mids que sairam, e o resultado divergiria da
        varredura em silencio. O teto e JAN_DIA_MAX (200 mil); num pregao
        de ~150 mil mids, cabe. Quando estourar, volta para a varredura —
        mais lenta, mas correta.
        """
        return self._mid_inseridos < JAN_DIA_MAX

    def _alimenta_incremental(self, mid: float) -> None:
        """Um mid novo entra nos tres acumuladores. O(1) cada."""
        self._zig.add(mid)
        self._zonas.add(mid)
        self._desvio.add(mid)
        self._mid_inseridos += 1

    def passo(self) -> dict | None:
        """Avalia o snapshot corrente. Devolve evento criado ou None.

        Deve ser chamado no mesmo ritmo do coletor (~10/s).

        RECALCULO SO QUANDO O MID MUDA
            `_recalcula()` custa ~11 ms no fim do dia (zonas + zigzag + desvio
            sobre ~21 mil mids). Roda-la em todo `passo()` faz o replay de um
            dia custar 240 mil × 11 ms = 44 min. E `empurra_tick()` nao toca em
            `mids_dia`, entao chamar `passo()` depois de um tick seria
            recalcular os MESMOS dados — trabalho perdido.

            Medido em 16/11: 21.118 mids (1.290 valores distintos) + 219.863
            ticks. Filtrar por mid distinto economiza so 8% dos passos, porque
            os ticks dominam — por isso o corte e aqui, e nao no laco: o tick
            atualiza a agressao e sai, sem regenerar zonas.

            O `runner` do projeto ja fazia essa poda (`so_mid_distinto`) e
            documenta que da o MESMO resultado. Aqui ela vira regra do
            dominio, para o replay e o ao-vivo nao divergirem.
        """
        mid = self.ultimo_mid
        if mid is None:
            return None
        if mid != self._ultimo_mid_calculado:
            self._recalcula()
            self._ultimo_mid_calculado = mid
        if not self.ativo:
            return None
        if self.posicao is not None:
            return self._gerencia(mid)
        if len(self.pernadas) >= PERNADAS_MIN:
            comp, vend = self.agressao()
            return self._procura_entrada(mid, comp, vend)
        return None

    def _conflui(self) -> bool:
        """Filtro opcional: zona estrutural + fluxo a favor.

        REGRA (todas precisam valer)
            - `dist_zona <= TOLERANCIA_ZONA`: o preço está numa zona que
              alguém negociou (POC/VAH/VAL/D-1/HVN), não no meio do nada;
            - fluxo a favor: OU `ofi_1s` com o sinal, OU absorção alinhada
              com a direção pretendida.

        O que NÃO entra: exaustão. Exaustão indica fluxo que morreu, e o A9 é
        estratégia de REVERSÃO na borda da zona — exigir exaustão junto seria
        pedir dois sinais que raramente coincidem (medido: 11 disparos em 3
        dias). Quando houver dado que sustente combinar, muda aqui.

        Sem `self.micro` (contexto não alimentado), RECUSA: um filtro que
        aprova quando não consegue avaliar não filtra nada.
        """
        from ..dominio.microestrutura import TOLERANCIA_ZONA
        m = self.micro
        if not m:
            return False
        d = m.get("dist_zona")
        if d is None or d > TOLERANCIA_ZONA:
            return False
        ofi = m.get("ofi_1s") or 0.0
        absorcao = m.get("absorcao")
        # A direção vem da decisão do A9, que é chamada depois; aqui só se
        # verifica se HÁ confluência para algum lado.
        if abs(ofi) >= 1.0:
            return True
        return absorcao in ("compra", "venda")

    def _bloqueado_por_travas(self, mid: float, direcao: int,
                              comp: int, vend: int) -> bool:
        """Aplica as tres travas. True = entrada barrada.

        ORDEM E POR QUE IMPORTA
            1 (direcional) e 3 (nivel) sao filtros de CONTEXTO: custam pouco e
            descartam a maioria. 2 (instantaneo) e o mais especifico e roda por
            ultimo. A ordem nao muda o RESULTADO (sao conjuncao de bloqueios),
            mas muda o custo quando todas estao ligadas.

        Cada trava respeita a sua flag; com todas desligadas esta funcao
        devolve False sempre e o A9 fica identico ao medido.
        """
        # 1) contra o movimento vigente
        if a9.FILTRO_DIRECIONAL:
            ema_atual = self._ema
            ema_passado = self.ema_ha(EMA_INCLINACAO_JANELA_S)
            if direcao > 0 and a9.bloqueia_direcional_baixa(
                    mid, ema_atual, ema_passado):
                return True
            if direcao < 0 and a9.bloqueia_direcional(
                    mid, ema_atual, ema_passado):
                return True

        # 3) nivel real de Volume Profile
        if a9.EXIGIR_NIVEL_VP and a9.bloqueia_sem_nivel(mid, self.niveis_vp):
            return True

        # 2) agressao e preco dos ultimos 2 s
        if a9.FILTRO_INSTANTANEO:
            comp_2s, vend_2s = self.agressao_janela(JANELA_INSTANTANEA_S)
            if a9.bloqueia_instantaneo(direcao, comp_2s, vend_2s, mid,
                                       self.mid_ha(JANELA_INSTANTANEA_S)):
                return True
        return False

    def _procura_entrada(self, mid: float, comp: int, vend: int) -> dict | None:
        """Decide a entrada. Se `latencia_execucao_ms > 0`, deixa PENDENTE.

        LOOKAHEAD BIAS
            Sem latência, a decisão tomada no instante t0 era preenchida no
            preço de t0. No mercado real a ordem sai depois, e o preço andou.
            Medir o resultado assim superestima qualquer estratégia — por
            construção, não por sorte.

            Com `latencia_execucao_ms = 100`, a ordem fica em `self._pendente`
            e só é preenchida no primeiro evento com `ts >= t0 + 100 ms`, no
            `ask` (compra) ou `bid` (venda) DAQUELE instante.

            `latencia_execucao_ms = 0` (padrão) mantém o comportamento antigo,
            byte a byte — é o que preserva os testes de referência congelados.
        """
        if self.filtro_confluencia and not self._conflui():
            return None
        direcao, borda = a9.decisao_entrada(
            mid, comp, vend, self.zonas, self.alvo, self.stop)
        if not direcao:
            return None

        # ── travas de entrada (08/12/2026) ────────────────────────────────
        # Roda DEPOIS de `decisao_entrada` de proposito: as travas filtram
        # uma decisao que ja existiria, nao criam entrada. Assim, com as
        # flags desligadas, o caminho e identico ao A9 medido.
        if self._bloqueado_por_travas(mid, direcao, comp, vend):
            return None

        alvo, stop = self.alvo, self.stop
        if alvo is None or stop is None:      # decisao_entrada ja recusa, guarda p/ tipo
            return None
        agora = self._relogio()
        if self.latencia_execucao_ms > 0:
            # Sinal gerado, ordem na fila. NÃO cria posição ainda.
            self._pendente = {
                "t_sinal": agora,
                "t_executa": agora + self.latencia_execucao_ms / 1000.0,
                "preco_sinal": mid,
                "direcao": direcao,
                "borda": borda,
            }
            return None
        return self._abre(mid, direcao, borda, agora, alvo, stop, comp, vend)

    def _executa_pendente(self, preco_exec: float) -> dict | None:
        """Preenche a ordem pendente no preço REAL do instante de execução.

        `preco_exec` é o `ask` para compra e o `bid` para venda — quem chama
        (o caso de uso) passa o lado correto, porque só ele vê o Snapshot.
        """
        p = self._pendente
        if p is None:
            return None
        alvo, stop = self.alvo, self.stop
        if alvo is None or stop is None:
            self._pendente = None
            return None
        return self._abre(preco_exec, p["direcao"], p["borda"], self._relogio(),
                          alvo, stop, 0, 0, sinal_em=p["t_sinal"],
                          preco_sinal=p["preco_sinal"])

    def _abre(self, preco, direcao, borda, agora, alvo, stop, comp, vend,
              sinal_em=None, preco_sinal=None) -> dict:
        self.posicao = {
            "abre": agora,
            "entrada": preco,
            "direcao": direcao,
            "borda": borda,
            "alvo": alvo,
            "stop": stop,
            "alvoPreco": preco + direcao * alvo,
            "stopPreco": preco - direcao * stop,
        }
        ev = {
            "evento": "entrada",
            "ts": agora,
            "direcao": direcao,
            "entrada": preco,
            "borda": borda,
            "alvo": round(alvo, 1),
            "stop": round(stop, 1),
            "comp": comp,
            "vend": vend,
            "modo": self.modo,
        }
        if sinal_em is not None:
            # Rastreabilidade: quando o sinal apareceu e quanto a latência custou.
            ev["sinal_em"] = sinal_em
            ev["preco_sinal"] = preco_sinal
            ev["slippage"] = round((preco - preco_sinal) * direcao, 1)
        return ev

    def _gerencia(self, mid: float) -> dict | None:
        p = self.posicao
        if p is None:
            return None
        av = (mid - p["entrada"]) * p["direcao"]
        bruto = motivo = None
        if av >= p["alvo"]:
            bruto, motivo = p["alvo"], "alvo"
        elif av <= -p["stop"]:
            bruto, motivo = -p["stop"], "stop"
        if bruto is None:
            return None
        # SPREAD COBRADO UMA VEZ SÓ (08/12/2026 — medido)
        #
        #   `bruto` é o deslocamento medido A PARTIR DA ENTRADA, e a entrada
        #   foi preenchida no ask (compra) ou bid (venda) — ou seja, o meio
        #   spread de cruzamento JÁ está embutido no preço de entrada.
        #
        #   `CUSTO` (10,06) conta o spread INTEIRO (2,50 + 2,50), assumindo
        #   que a saída também cruza o book. Mas `_gerencia` compara contra o
        #   MID e fecha ao preço do alvo/stop — a saída NÃO cruza.
        #
        #   Cobrar os 5,00 inteiros depois de já ter pago 2,50 na entrada
        #   superfatura em 2,50/op. Medido no dia 08/12 (65 trades):
        #       cobrado hoje : -1.353,9 pts
        #       correto      : -1.191,4 pts
        #       diferença    : +162 pts — e o erro é CONTRA a estratégia
        #                      (custo maior faz parecer pior do que é).
        #
        #   A correção NÃO mexe em `CUSTO` (ancorado em 10,06 por
        #   `test_e1_custo_real.py` e pelo histórico medido): mexe na conta de
        #   quem aplica — aqui, onde a saída comprovadamente não cruza.
        pnl = bruto - CUSTO_SEM_SPREAD
        agora = self._relogio()
        trade = {
            "entrada": p["entrada"],
            "saida": mid,
            "direcao": p["direcao"],
            "bruto": bruto,
            "pnl": round(pnl, 1),
            "motivo": motivo,
            "abre": p["abre"],
            "fecha": agora,
            "dur": int(round(agora - p["abre"])),
        }
        self.trades.append(trade)
        self.posicao = None
        # ─── PERDAS CONSECUTIVAS (02/12/2026) ─────────────────────────────
        #   Contadas AQUI porque é o único ponto em que um resultado fica
        #   conhecido: operação fechada, P&L realizado.
        #
        #   A sequência ZERA em qualquer ganho e em `zera_dia()`. Não usa
        #   P&L flutuante de propósito: uma posição aberta oscila e faria a
        #   contagem desfazer a cada tick, tornando a pausa inútil.
        if pnl < 0:
            self.perdas_consecutivas += 1
        else:
            self.perdas_consecutivas = 0
        return {"evento": "saida", **trade, "modo": self.modo}

    # -------------------------------------------------------------- saída
    def estado(self) -> dict:
        """Retrato para o contrato do WS. Campos estáveis — o app depende deles."""
        pnls = [t["pnl"] for t in self.trades]
        acertos = sum(1 for x in pnls if x > 0)
        p = self.posicao
        return {
            "ativo": self.ativo,
            "modo": self.modo,
            # A tela precisa distinguir "real operando" de "real sem
            # capacidade". Sem este campo o operador via `real` com toda
            # ordem recusada pelo adaptador (achado K3).
            "capacidade_execucao": self.capacidade_execucao,
            "mid": self.ultimo_mid,
            "zonas": [list(z) for z in self.zonas],
            "pernadas": len(self.pernadas),
            "pernada_mediana": round(a9.pct(self.pernadas, 50)) if self.pernadas else None,
            "alvo": round(self.alvo) if self.alvo is not None else None,
            "stop": round(self.stop) if self.stop is not None else None,
            "posicao": None if p is None else {
                "entrada": p["entrada"],
                "direcao": p["direcao"],
                "alvoPreco": p["alvoPreco"],
                "stopPreco": p["stopPreco"],
            },
            "trades": self.trades[-30:],
            "stats": {
                "n": len(pnls),
                "total": round(sum(pnls), 1),
                "mediana": round(a9.pct(pnls, 50), 1) if pnls else None,
                "acerto": round(acertos / len(pnls) * 100, 1) if pnls else None,
            },
            "sigma": self.sigma,
            "ponte": self.ponte,
            "ponte_erro": self.ponte_erro,
            "erro": self.ultimo_erro,
        }

    @staticmethod
    def _normaliza_modo(modo: str) -> str:
        return "real" if modo == "real" else "paper"


def _desvio(mids) -> float | None:
    """Desvio-padrão do mid na janela — descritor de volatilidade, não sinal."""
    n = len(mids)
    if n < 2:
        return None
    s = 0.0
    for m in mids:
        s += m
    media = s / n
    var = 0.0
    for m in mids:
        d = m - media
        var += d * d
    return round((var / (n - 1)) ** 0.5, 1)


def _relogio_padrao() -> float:
    import time
    return time.time()
