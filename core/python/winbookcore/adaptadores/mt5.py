"""Adaptador MT5: transporte RPyC por trás de `FonteDeMercado`/`ExecutorDeOrdem`.

O QUE MUDOU NA REFATORAÇÃO (e o que NÃO mudou)
    O `mt5_cliente.py` original continua sendo o transporte — reconexão com
    backoff, `market_book_add`, normalização do book e trava de
    `MT5_ALLOW_TRADING` são comportamento provado em produção e não foram
    reescritos. O que muda é a FORMA de expor:

      FonteMT5(fonte=ClienteMT5(...))  implementa `FonteDeMercado`
      ExecutorMT5(cliente=...)         implementa `ExecutorDeOrdem`

    A regra de domínio "book válido tem bid < ask" subiu para
    `dominio/mercado.Snapshot.valido`; este adaptador só converte o formato
    cru do MT5 (que vem com o PIOR preço primeiro) para a entidade.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from ..dominio.lado import LADO_ASK, LADO_BID, lado_das_flags, lado_inferido
from ..dominio.mercado import ResultadoOrdem, Snapshot, Tick
from ..portas.fonte_mercado import ErroDeFonte

BRT = timezone(timedelta(hours=-3))

#: Flags do MT5 para `copy_ticks_from` (mesmos valores da ponte).
COPY_TICKS_ALL = -1
COPY_TICKS_TRADE = 2

#: Quantos negócios pedir por poll.
#:
#: MEDIDO 03/12/2026 (WINZ26, feed BTG, mercado aberto) — e DEPOIS CORRIGIDO
#: duas vezes, porque a primeira correção derrubou a captura:
#:
#:   1ª medição (taxa por segundo, 60 s de fita):
#:        p50 = 544/s | p95 = 1.827/s | máx = 2.318/s
#:        segundos acima de 150: 24 de 26 (92%)
#:
#:   1ª correção — subi para 2.000. FALHOU, e foi grave:
#:        o coletor faz poll a 20 Hz (`INTERVALO_TICK_S = 0.05`) e pede a
#:        JANELA INTEIRA a cada poll. 2.000 linhas × 20 Hz = 40.000
#:        linhas/s atravessando RPyC. Medido: ciclo de 60.048 ms, watchdog
#:        disparando, ponte travada e captura parada.
#:
#:   2ª correção — 600, e a conta que faltava:
#:        o lote TÍPICO não é a taxa/s, é taxa × intervalo do poll:
#:            p50 544/s × 0,05 s = 27 ticks por poll
#:            p95 1.827/s × 0,05 s = 91
#:            máx 2.318/s × 0,05 s = 116
#:        600 cobre o pior caso com 5× de folga e cabe no orçamento de 50 ms.
#:
#: ⚠ MEDIÇÃO, NÃO ARQUITETURA (05/12/2026)
#:     Os 544/s acima sao do feed BTG. O feed mudou para Clear (conta demo,
#:     server ClearInvestimentos-DEMO) e a ordem de grandeza mudou junto:
#:
#:         janela 09:30-16:00 de 04/12, medido no MT5 da Clear:
#:             ticks TRADE ..... 1.250.606
#:             media ........... ~53/s
#:             pior hora ....... 87/s (10h, o payroll)
#:             picos de rajada . acima de 600/s
#:
#:     Com teto de 600 e janela de 1 s, a rajada faz o MT5 devolver os 600
#:     MAIS ANTIGOS e os novos ficam no fim da lista — nunca chegam. Medido
#:     no banco: 227.980 de 1.250.606 linhas = 18,2%.
#:
#:     A resposta NAO e aumentar a constante: 2.000 ja derrubou a ponte. A
#:     resposta e PAGINAR — pedir o resto quando o lote volta cheio. Ver
#:     `_pagina_o_resto` abaixo. O teto fica em 600 (orcamento de serializacao
#:     por poll continua valendo); o que muda e que lote cheio deixa de ser
#:     perda silenciosa.
#:
#:     RE-VERIFICAR sempre que o feed mudar de corretora.
COUNT_TICKS = 600

#: Teto de lote que dispara paginacao. Igual a `COUNT_TICKS`:
#: lote cheio = "pode haver mais negocio neste intervalo".
SATURACAO_LOTE = COUNT_TICKS

#: Quantos lotes extras, no maximo, para esvaziar uma rajada.
#:
#: POR QUE UM TETO (05/12/2026)
#:     Paginar sem limite troca "perda silenciosa" por "laco infinito" quando
#:     a fonte continua devolvendo o mesmo lote cheio (ponte muda, cursor
#:     parado). 10 lotes x 600 = 6.000 ticks num poll — cobre uma rajada de
#:     120 ms a 50.000/s, muito acima de qualquer pico real do WIN.
#:     Se ainda assim estourar, `lotes_saturados` conta e o log avisa: perda
#:     continua sendo OBSERVAVEL, que e o que nao era antes.
PAGINAS_MAX = 10

#: Quantos ticks pedir em cada pagina de recuperacao.
#:
#: MEDIDO 05/12/2026 (MT5 da Clear, segundo de 10:30:00, o payroll):
#:     copy_ticks_from(count=600)  ->    600   <- teto corta
#:     copy_ticks_from(count=5000) ->  5.000
#:     copy_ticks_range(1 s)       ->    643   <- o feed TEM mais que 600
#:
#: Ou seja: o teto de COUNT_TICKS (600) e o que corta, nao a ponte. Numa
#: rajada real o feed entrega milhares por segundo.
#:
#: So e usado DEPOIS de o primeiro lote voltar cheio — nunca no poll normal.
#: E o que evita a regressao de 2000 x 20 Hz (40.000 linhas/s, ponte travada):
#: o custo alto existe apenas onde ha negocio que hoje se perde.
PAGINA_COUNT = 5_000

#: Quantos ticks NOVOS numa página já fazem a paginação PARAR (07/12/2026).
#:
#: O PROBLEMA
#:     Parar só quando a página vem "curta" nunca acontece no poll normal:
#:     `copy_ticks_from(segundo)` devolve o segundo INTEIRO, sempre com os
#:     mesmos milhares de linhas. O laço faz as `PAGINAS_MAX` páginas em todo
#:     poll saturado, pagando 15.000 linhas por poll a 20 Hz.
#:
#: MEDIDO, 07/12 — O PREÇO DE CADA PÁGINA
#:     `insert into tick select * from tick where false` → 12.937 linhas/s
#:     no banco de PRODUÇÃO. Uma página de 5.000 cobre ~0,39 s de coleta. Em
#:     dois minutos fora do pregão (10:13 e 10:29) entraram 61.400 ticks
#:     enquanto nenhum era produzido: 30.250/s, ~2,3× a capacidade real.
#:     O minuto 10:13 ficou com 51.293 linhas contra 4.300 típicos.
#:
#: A REGRA
#:     Uma batida de `TICKS_BATIDA` novidade comprova que o lote daquele
#:     segundo está represado além do teto. Paginar até esvaziar é contra o
#:     presente; a próxima leitura (50 ms depois) pega o resto. Saturação de
#:     verdade continua DECLARADA em `lotes_saturados`.
TICKS_BATIDA = 2_000


def segundo_do(time_msc: int) -> int:
    """Segundo epoch de um `time_msc` (o parametro que `copy_ticks_from` usa)."""
    return int(time_msc) // 1000


def _normaliza_linha(x) -> tuple:
    """Aceita a tupla da ponte (8 campos) e devolve a MESMA ordem canônica.

    Ordem canônica, definida em `bridge/server.py::_converte_ticks` e replicada
    em `mt5_cliente._CONV_FONTE`:
        (time, bid, ask, last, volume, time_msc, flags, volume_real)

    BUG QUE ISSO CORRIGE (23/11/2026)
        Esta função REORDENAVA para `(time, bid, ask, last, volume,
        volume_real, time_msc, flags)` — trocava `time_msc` de lugar. Mas o
        `CursorFita` lê `I_MS = 5`, a ordem canônica. Resultado: o cursor
        guardava `volume_real` (24.0) como se fosse `time_msc`.

        Efeito observável: `desde()` nunca avançava (ficava pedindo a mesma
        janela), a thread do tick capturava os primeiros ~200 negócios e
        PARAVA — sem erro, sem log, sem morrer. O `n_tick` congelava enquanto
        o book seguia. Custou 3 dias de coleta.

    Não reordenar é o contrato: uma ordem só, em todo o caminho.
    """
    if len(x) == 8:
        t_time, bid, ask, last, vol, msc, flags, vol_real = x
        return (int(t_time), float(bid), float(ask), float(last), float(vol),
                int(msc), int(flags), float(vol_real))
    raise ValueError(f"linha de tick com {len(x)} campos; esperado 8")


def _cliente_base():
    """Importado tarde: `rpyc` só é exigido por quem usa o adaptador."""
    from ..mt5_cliente import ClienteMT5
    return ClienteMT5


def _aceita_timeout(cliente) -> bool:
    """O cliente aceita `timeout=`? Cliente real sim; dublê de teste não."""
    import inspect  # noqa: PLC0415

    try:
        params = inspect.signature(cliente.copy_ticks_from).parameters
    except (TypeError, ValueError):
        return False
    return "timeout" in params


class FonteMT5:
    """`FonteDeMercado` sobre a ponte RPyC do MT5.

    NÃO é thread-safe de propósito: o coletor usa uma instância por thread
    (book e tick), como o v5 fazia. RPyC clássico serializa request/response
    por conexão; compartilhar entre threads transforma polling de 100 ms em fila.
    """

    def __init__(self, host: str | None = None, port: int | None = None,
                 simbolo: str = "WINZ26", com_book: bool = False,
                 cliente=None):
        base = _cliente_base()
        self._c = cliente or base(host, port, simbolo, com_book=com_book,
                                  tentativas_conexao=0)
        self.simbolo = simbolo
        self.com_book = com_book
        #: SATURAÇÃO DA FITA (03/12/2026). `lotes_saturados` conta polls em
        #: que o lote voltou cheio em `COUNT_TICKS` — sinal de que pode haver
        #: negócio além do teto. `ultimo_lote` é o tamanho do último lote.
        #:
        #: Por que contar em vez de só paginar: paginar custa ida-extra à
        #: ponte em TODO poll saturado, e a taxa medida (p50 544/s) já
        #: obrigou a subir o teto para 2.000. Primeiro torna a perda
        #: observável; se o contador mostrar saturação persistente, aí sim
        #: paginação se paga.
        self.lotes_saturados = 0
        self.ultimo_lote = 0

    # ------------------------------------------------------------ vida
    def abrir(self) -> None:
        try:
            self._c.conectar()
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e

    def fechar(self) -> None:
        try:
            self._c.fechar()
        except Exception:  # noqa: BLE001
            pass

    def reconectar(self, parar=None) -> bool:
        """Reconecta com backoff exponencial e teto.

        O `conectar()` abaixo já chama `_fecha_quieto()`, que encerra a sessão
        do MT5 e fecha o socket — a reconexão não deixa fd órfão.
        """
        try:
            return self._c.reconectar(parar=parar, teto=30.0, base=2.0)
        except Exception:  # noqa: BLE001
            return False

    def vivo(self) -> bool:
        return bool(self._c.vivo())

    # ----------------------------------------------------------- leitura
    def ler_book(self) -> Snapshot | None:
        """Lê o book e MEDE quanto tempo a ponte RPyC levou.

        INSTRUMENTAÇÃO (21/11/2026)
            `t_recv_ns` e `rtt_ponte_ns` gravavam 0 desde sempre: o
            `Snapshot` tinha os campos mas ninguém os preenchia. Sem eles não
            há como dizer se um buraco de dados foi a ponte travando ou o
            mercado parado — foi exatamente o que faltou para diagnosticar
            19/11.

            `time.perf_counter_ns()` (monotônico) e não `time.time_ns()`
            (relógio de parede): RTT é uma DURAÇÃO, e duração medida com
            relógio que pode saltar (NTP) não vale. O DDL já avisa: "relógios
            diferentes NUNCA se subtraem".

        LEILÃO NÃO É DESCARTADO (21/11/2026)
            Antes havia `if bid >= ask: return None`, que apagava o snapshot
            durante leilão de abertura, de fechamento e volatility call —
            justamente os instantes de maior informação sobre o dia.

            Agora o snapshot passa e o estado carrega a marca. Quem decide o
            que fazer com leilão é a ESTRATÉGIA (`Snapshot.valido` continua
            False, então `aplicar_snapshot` não alimenta a sessão), não o
            adaptador: o registro histórico do livro fica completo.
        """
        t0 = time.perf_counter_ns()
        try:
            r = self._c.book()
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        t1 = time.perf_counter_ns()
        if not r:
            return None
        bid, ask, ladder = r
        if not ladder:
            return None
        # Book sem preço nenhum não é leilão: é leitura quebrada. Um dos dois
        # lados com preço > 0 já é dado utilizável (leilão pode ter só um).
        if not (bid > 0 or ask > 0):
            return None
        norm = tuple((LADO_BID if int(l) == 2 else LADO_ASK, int(p), int(v))
                     for l, p, v in ladder)
        return Snapshot(ts=datetime.now(BRT), t_recv_ns=t1,
                        bid=float(bid), ask=float(ask), ladder=norm,
                        t_ponte_ns=t1, t_commit_ns=t1, rtt_ponte_ns=t1 - t0)

    def ler_ticks_janela(self, desde_s: int, ultimo_msc: int = 0, *,
                         count: int | None = None) -> list:
        """Janela de negócios desde `desde_s`, como TUPLAS cruas.

        Devolve a lista no formato da ponte (ver `_normaliza_linha`) — NÃO
        `Tick` de domínio. O `CursorFita` precisa desambiguar por
        `(time_msc, last, volume_real, flags)`, que são campos da tupla; e a
        conversão para `Tick` é feita só para os ACEITOS, no `ThreadTick`.
        Converter antes obrigaria o cursor a carregar objetos do domínio e a
        deduplicar por atributo em vez de por identidade do negócio.
        """
        t0 = time.perf_counter_ns()
        saturou = False
        try:
            # `self._c` é o CLIENTE da ponte: assinatura
            # `copy_ticks_from(from_epoch_s, count, flags)` — o símbolo é do
            # cliente (ver `ClienteMT5.copy_ticks_from`). NÃO é a assinatura
            # da API do MT5, que levaria `symbol` primeiro.
            # `count` explícito é para RECUPERAÇÃO de buraco (03/12/2026):
            # o poll normal cabe no orçamento de COUNT_TICKS, mas preencher
            # uma queda precisa de muito mais linhas de uma vez. Medido: 60 s
            # de histórico = 20.256 ticks em 151 ms — não caberia em 600.
            #
            # TIMEOUT CURTO NA RECUPERAÇÃO (03/12/2026 — três quedas medidas)
            #   A recuperação roda logo após reconectar, quando a ponte ainda
            #   está aceitando conexões. Com o timeout de 60 s do cliente, a
            #   chamada travava o laço por 60.000 ms (`ciclo=60000.64ms`),
            #   watchdog disparava e a captura PARAVA — o remédio virava a
            #   doença. 8 s dá folga para 10.000 ticks (76 ms medido) e
            #   aborta antes de rotular o processo como travado.
            # `timeout` só quando é RECUPERAÇÃO. O poll normal não passa o
            # kwarg: dublês de teste e clientes antigos não o aceitam, e o
            # caminho quente não precisa dele.
            # TETO NO POLL NORMAL TAMBÉM (03/12/2026 — medido)
            #   O poll de produção não passava `timeout`, então usava o
            #   `sync_request_timeout` de 20 s do cliente. Quando a ponte
            #   ficava muda, a thread do tick parava 20.000 ms
            #   (`ciclo=20001.03ms`), o `parar()` esperava 5 s e desistia
            #   ("thread tick nao terminou em 5.0s"), e a ponta era fechada
            #   com a thread viva.
            #
            #   Medido em regime: o poll real responde em 5-14 ms (582 ticks
            #   em 5 ms). 5 s é 350× a mediana — inalcançável sem que a ponte
            #   esteja morta. Passar o teto em TODO caminho custa nada e
            #   impede o laço de parar por 20 s numa queda.
            kwargs = {"count": count if count else COUNT_TICKS,
                      "flags": COPY_TICKS_TRADE}
            # `timeout` só se o cliente o suportar: dublês de teste não têm o
            # kwarg, e o teto é proteção de produção, não requisito do
            # contrato da porta.
            if _aceita_timeout(self._c):
                kwargs["timeout"] = 8 if count else 5
            linhas = self._c.copy_ticks_from(desde_s, **kwargs)
            n_bruto = len(linhas or [])      # antes da paginação (07/12/2026)

            # ─── PAGINACAO (05/12/2026) ────────────────────────────────
            #   Ate aqui, lote cheio so ERA CONTADO (`lotes_saturados`). O
            #   comentario admitia: "deteccao sem paginacao ainda nao
            #   recupera o excedente". Com o feed BTG caindo em 600 com
            #   folga, isso nao doia. Com a Clear, 82% da fita ficava de
            #   fora — medido: 227.980 de 1.250.606 linhas.
            #
            #   `copy_ticks_from` devolve os negocio MAIS ANTIGOS a partir de
            #   `desde_s`. Se vier lotado, pede de novo a partir do ULTIMO
            #   `time_msc` recebido — o resto da rajada esta depois dele.
            #
            #   NAO usar `count` maior no primeiro pedido: 2.000 ja derrubou
            #   a ponte (ver o comentario da constante). Paginar mantem o
            #   orcamento POR POLL e so gasta mais quando ha mais negocio.
            if len(linhas or []) >= SATURACAO_LOTE:
                linhas, paginas, sobrou = self._pagina_o_resto(
                    linhas, desde_s, kwargs)
                if sobrou:
                    # Ainda cheio depois de PAGINAS_MAX: a perda continua
                    # possivel, mas agora e DECLARADA no log em vez de sumir.
                    saturou = True
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        finally:
            self.ultimo_rtt_ns = time.perf_counter_ns() - t0

        # ─── SATURAÇÃO DETECTADA (03/12/2026) ─────────────────────────────
        #   Lote cheio significa "pode haver mais negócio além deste". Antes
        #   esse fato era INVISÍVEL: o cursor recebia 150 linhas, deduplicava
        #   as repetidas, e não tinha como saber que existia um 151º.
        #
        #   MEDIDO: com COUNT_TICKS=150, 150 linhas continham apenas 5 msc
        #   únicos (145 repetidos) enquanto o segundo tinha 177 negócios —
        #   15,3% de perda, sem erro nenhum.
        #
        #   O contador fica no adaptador (é a fonte que sabe o teto), e o
        #   coletor lê para publicar.
        #
        # UM CONTADOR, UM EVENTO (07/12/2026)
        #   Havia DUAS contagens: a de `sobrou` (acima) e esta, sobre o total
        #   `n` — e o total PÓS-paginação é sempre >= 600 quando houve
        #   saturação. Todo lote cheio contava 2 (medido em
        #   `test_saturacao_fita`). Agora só `sobrou` conta: o lote "cheio,
        #   mas esvaziado pela paginação" NÃO é perda — dizer que é inflaria o
        #   alarme e esconderia a saturação real (o que passou de PAGINAS_MAX).
        if saturou:
            self.lotes_saturados += 1
        self.ultimo_lote = len(linhas) if linhas else 0

        if not linhas:
            return []
        return [_normaliza_linha(x) for x in linhas]

    def _pagina_o_resto(self, primeira: list, desde_s: int,
                        kwargs: dict) -> tuple[list, int, bool]:
        """Continua pedindo ate o lote vir curto.

        POR QUE AQUI E NAO NO CURSOR (05/12/2026)
            O cursor (`cursor_fita.py`) deduplica por assinatura e sabe o que
            ja consumiu — mas ele recebe o lote JA TRUNCADO. Ele nunca soube
            que existia um 601º. A fonte e a unica que pode pedir de novo, e
            e ela que conhece o `count` e o `desde_s`.

        POR QUE AUMENTAR O `count` E NAO SO AVANCAR O SEGUNDO
            `copy_ticks_from` recebe `desde` em SEGUNDOS. Medido no MT5 da
            Clear em 05/12/2026, no segundo de 10:30:00:

                copy_ticks_from(count=600)  ->    600 ticks
                copy_ticks_from(count=5000) ->  5.000 ticks
                copy_ticks_range(1 s)       ->    643 ticks

            Ou seja: o feed TEM mais de 600 no MESMO segundo, e o teto de 600
            e o que corta. Avancar para `ultimo_msc // 1000` nao ajuda quando
            a rajada cabe toda no mesmo segundo — volta o mesmo lote.

            Entao cada pagina pede `PAGINA_COUNT` de uma vez, e so quando a
            fonte para de crescer (mesmo ultimo `time_msc`) e que se recorre
            ao segundo seguinte.

        O CUSTO DE PEDIR MAIS — e por que nao voltar a COUNT_TICKS = 2000
            O comentario da constante registra a medicao: 2.000 x 20 Hz =
            40.000 linhas/s atravessando RPyC, ciclo de 60.048 ms, ponte
            travada. Mas isso era pedir 2.000 em TODO poll, inclusive nos
            ociosos (a maioria). Aqui o `PAGINA_COUNT` so e usado quando o
            PRIMEIRO lote ja voltou cheio — rajada real. No caso comum o custo
            e identico ao de hoje.

        DEVOLVE (linhas, paginas, sobrou)
            `sobrou=True` quando ainda vinha cheio depois de `PAGINAS_MAX`.
        """
        total = list(primeira)
        paginas = 0
        ultimo_msc = max(int(x[5]) for x in total)  # I_MS na tupla canonica
        #: Assinatura do que ja entrou, para nao duplicar entre paginas.
        #:
        #: POR QUE ISSO E OBRIGATORIO AQUI (05/12/2026)
        #:   `copy_ticks_from` recebe `desde` em SEGUNDOS. Pedir de novo a
        #:   partir de `ultimo_msc // 1000` repete o segundo inteiro — com
        #:   1.800 ticks no mesmo segundo, a pagina devolve os MESMOS 1.800 e
        #:   o total vira 3.600. Medido no teste antes desta correcao:
        #:   "chegaram 2400 de 1800".
        #:
        #:   O cursor deduplica depois, mas contar duas vezes aqui ja teria
        #:   custado serializacao e — pior — mascarado o tamanho real da
        #:   recuperacao. Deduplicar na fonte e o que torna `PAGINA_COUNT`
        #:   uma medida honesta do que existe.
        vistos: set[tuple] = {
            (int(x[5]), float(x[3]), float(x[7]), int(x[6])) for x in total
        }
        segundo = desde_s

        while paginas < PAGINAS_MAX:
            pedido = dict(kwargs)
            pedido["count"] = PAGINA_COUNT
            linhas = self._c.copy_ticks_from(segundo, **pedido)
            paginas += 1
            if linhas is None:
                # `None` = a ponte NÃO respondeu o intervalo (04/12: "result
                # expired"). NÃO é "esvaziou": o troço abaixo devolveria
                # `sobrou=False` e o excedente sumia em silêncio.
                return total, paginas, True
            if not linhas:
                return total, paginas, False

            novas, gatilho = [], None
            for idx, x in enumerate(linhas):
                assinatura = (int(x[5]), float(x[3]), float(x[7]), int(x[6]))
                if assinatura in vistos:
                    continue
                vistos.add(assinatura)
                novas.append(x)
                if len(novas) == TICKS_BATIDA and gatilho is None:
                    gatilho = int(x[5])

            novo_ultimo = max(int(x[5]) for x in linhas)
            progresso = novo_ultimo > ultimo_msc
            total.extend(novas)
            if progresso:
                ultimo_msc = novo_ultimo

            if gatilho is not None:
                # BATIDA: `TICKS_BATIDA` novidades provam lote represado além
                # do teto. O próximo poll (50 ms) pega o resto; insistir até
                # esvaziar custava PAGINAS_MAX × PAGINA_COUNT por poll — ver
                # o comentário de `TICKS_BATIDA` (10:13 com 51.293 linhas).
                #
                # EXCEÇÃO: recuperação PEDIDA com `count` (03/12: um buraco
                # de 60 s tem que sair INTEIRO de uma vez — não há "próximo
                # poll" para ele). Só o poll normal para na batida.
                if not kwargs.get("count"):
                    return total, paginas, False

            if not progresso:
                # A fonte devolveu o mesmo conjunto cheio. Dentro do MESMO
                # segundo isso e esperado (o `desde` nao muda) — o proximo
                # movimento e tentar o segundo seguinte. Se ja estamos no
                # segundo seguinte e ainda nao ha progresso, a fonte esta
                # muda: parar e contar.
                if segundo > segundo_do(ultimo_msc):
                    return total, paginas, True
                segundo = segundo_do(ultimo_msc) + 1
                continue

            # Houve progresso de time_msc: continua do segundo do novo ultimo.
            segundo = segundo_do(ultimo_msc)

        return total, paginas, True

    def ler_ticks_range(self, de_s: int, ate_s: int) -> list:
        """Negócios em [de_s, ate_s) SEM teto de `count` (07/12/2026).

        POR QUE A RECUPERAÇÃO USA ESTE CAMINHO
            `copy_ticks_from` recebe `count` e TRUNCA nele. Na auditoria do
            minuto de 07/12 ficou medido:

                copy_ticks_from(09:43) -> 1.000 registros (TETO)
                banco em 09:43         -> 2.659 registros

            A recuperação pedia 4 s com `count=10.000`: numa rajada de
            450 ticks/s dá 1.800 e cabe, mas uma rajada real passa de 10.000
            num segundo — e o excedente sumia sem erro. `copy_ticks_range`
            varre o intervalo e não tem teto de contagem.

            Custou caro quando ninguém limitava: a varredura de 30 min
            TRAVOU a ponte e o coletor perdeu 16 min de pregão (10:13-10:29).
            O cliente agora pica em `JANELA_RANGE_S` e o custo por chamada
            fica no de 1 s — ver `ClienteMT5.copy_ticks_range`.

        Ponte/teste sem `copy_ticks_range` devolve `[]`: sem invenção e sem
        exceção — quem chama vê lista vazia e declara a lacuna.
        """
        f = getattr(self._c, "copy_ticks_range", None)
        if not callable(f):
            return []
        try:
            linhas = f(int(de_s), int(ate_s), flags=COPY_TICKS_TRADE)
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        # "MT5 OCUPADO" É RESPOSTA VÁLIDA DA PONTE (07/12/2026 — medido)
        #   O gate da ponte devolve `{"erro": "MT5 ocupado: ... não pegou o
        #   lock em 15.0s", "servidor_ocupado": True}` quando outra chamada
        #   segura o MT5. Sem este teste, o `_normaliza_linha` recebia o dict,
        #   iterava as CHAVES e estourava:
        #
        #       recuperacao [...] falhou apos 15.0s: string index out of range
        #
        #   O erro era do consumidor, não do gate: o gate estava fazendo o
        #   trabalho dele (não empilhar). Transformar em lista vazia esconderia
        #   a lacuna; levantar `ErroDeFonte` mantém o buraco vivo para a
        #   próxima tentativa, que é o comportamento certo.
        if isinstance(linhas, dict):
            motivo = str(linhas.get("erro") or linhas)[:160]
            raise ErroDeFonte(f"MT5 ocupado na recuperacao: {motivo}")
        if not linhas:
            return []
        return [_normaliza_linha(x) for x in linhas]

    def tick_de_linha(self, linha, seq: int = 0) -> Tick:
        """Tupla da ponte -> `Tick` de domínio.

        Chamado SÓ para os negócios que o cursor aceitou. Mede a latência no
        instante da conversão (o dado acabou de sair da ponte).

        FUSO DO `ts` (bug de 23/11/2026 — volume agressivo zerado)
            O `time` da tupla vem do servidor MT5, que nesta instalação roda
            3 h atrás do host. `fromtimestamp(t_time, BRT)` interpreta esse
            epoch como UTC e subtrai 3 h — resultando num `ts` 3 h no PASSADO
            do relógio local.

            Consequência: `repoe_agressao()` compara `tick.ts >= book.ts - 30`
            e NUNCA casava (tick 06:42 vs book 09:51). `_ticks_vol` ficava
            vazio, `volume_agressao()` devolvia (0.0, 0.0) e o bookmap exibia
            "volume agressivo: o core ainda não manda" — apesar de os ticks
            estarem chegando com flags corretas.

            Correção: o `ts` é ancorado no relógio LOCAL no instante da
            leitura. O que importa para a sessão é "quando este negócio
            aconteceu da minha perspectiva", e todas as outras marcas de
            tempo do estado (book, ciclo, sessão) já são locais.
        """
        (t_time, bid, ask, last, vol, msc, flags, vol_real) = linha
        agora_ns = time.perf_counter_ns()
        # `seq` NA CHAVE DE RECEPÇÃO (07/12/2026 — medido)
        #   Dois negócios IDÊNTICOS no mesmo ms (mesmo preço, mesmo lote) são
        #   legítimos e o cursor os aceita. Só que `t_recv_ns` era
        #   `perf_counter_ns()` da conversão: em rajada as duas conversões
        #   cabem no MESMO ns, e a UNIQUE `(symbol,time_msc,t_recv_ns,ts)` do
        #   banco colapsava uma na outra — -2 a -173 linhas por minuto limpo,
        #   exatamente o que a auditoria de 07/12 viu. Somar a ORDEM DE EMISSÃO
        #   torna a chave identidade do NEGÓCIO, não do relógio do host.
        recv = agora_ns + (int(seq) if seq else 0)
        return Tick(ts=datetime.now(BRT),
                    symbol=self.simbolo, time_msc=msc,
                    bid=bid, ask=ask, last=last,
                    volume=vol_real or vol,
                    lado=lado_das_flags(flags, last, bid, ask),
                    t_recv_ns=recv, t_ponte_ns=agora_ns,
                    t_commit_ns=recv, rtt_ponte_ns=self.ultimo_rtt_ns,
                    flags_tick=flags)

    def agora_servidor(self) -> int:
        """Segundo epoch em UTC — a base que `copy_ticks_from` espera.

        MEDIDO 03/12/2026 — o código anterior lia `tick()["time"]` direto,
        que é o timestamp do ÚLTIMO NEGÓCIO em UTC. Dois defeitos:

          1. Âncora velha: sem negócio, o valor é de minutos/horas atrás, e a
             janela `agora - 1 s` cai onde não há mais tick -> 0 negócios,
             sem erro. Foi o que deixou a fita vazia com o mercado aberto.
          2. `t.time` é UTC e o resto do sistema é local: confundir os dois
             dá exatamente 10.800 s (3 h) de deslocamento nesta instalação.

        A ponte já resolve os dois em `exposed_agora_servidor` (relógio UTC,
        tick usado só para corrigir deriva dentro de ±5 min). Aqui só se
        consome — uma fonte, não duas versões da mesma regra.

        Devolve 0 se a ponte não responder: quem chama decide o fallback.
        """
        try:
            agora = self._c.agora_servidor()
        except Exception:  # noqa: BLE001
            return 0
        try:
            return int(agora or 0)
        except (TypeError, ValueError):
            return 0

    def posicoes(self, symbol: str | None = None) -> list[dict] | None:
        """Posições ABERTAS na corretora. `None` = não sei (ponte falhou).

        RECONCILIAÇÃO REAL (02/12/2026)
            O cenário perigoso: o core manda a ordem, a corretora executa, a
            resposta se perde e o cliente recebe exceção. Sem consulta, a
            única saída era desfazer a posição virtual — e a corretora podia
            estar comprada enquanto o sistema se achava zerado.

            `None` vs `[]` importa: lista vazia é "não há posição" (resposta
            válida); `None` é "não consegui perguntar". Tratar
            indisponibilidade como zero é o mesmo erro que inventar um fill.
        """
        try:
            r = self._c.posicoes(symbol)
        except Exception:  # noqa: BLE001
            return None
        if isinstance(r, dict):          # a ponte devolveu {"erro": ...}
            return None
        if not isinstance(r, list):
            return None
        return [p for p in r if isinstance(p, dict)]

    def negocios(self, de_epoch_s: int, ate_epoch_s: int,
                 symbol: str | None = None) -> list[dict] | None:
        """Negócios FECHADOS no intervalo. `None` = não sei.

        Complementa `posicoes()`: uma posição que abriu e fechou entre o
        envio e a consulta não aparece mais como aberta.
        """
        try:
            r = self._c.negocios(de_epoch_s, ate_epoch_s, symbol)
        except Exception:  # noqa: BLE001
            return None
        if isinstance(r, dict):
            return None
        if not isinstance(r, list):
            return None
        return [d for d in r if isinstance(d, dict)]

    # `ler_tick()` REMOVIDO em 05/12/2026.
    #
    #   Era o polling de `symbol_info_tick`: lê o último tick conhecido, sem
    #   buffer, então tudo que veio entre duas chamadas some. Substituído pelo
    #   caminho de janela (`ler_ticks_janela` + `CursorFita`) em 23/11/2026.
    #
    #   Por que apagar de vez: três testes o exercitavam, mas o que eles
    #   provavam (`lado_das_flags` com flag de servidor, cross neutro,
    #   inferência por preço) é regra de DOMÍNIO, não I/O. Foram reescritos
    #   contra `lado_das_flags()` direto — a cobertura continua, sem manter
    #   código morto vivo para justificar teste.
    #
    #   O registro do que o modelo de polling fazia está no ADR-0013.


class ExecutorMT5:
    """`ExecutorDeOrdem` sobre `order_send`. Capacidade decidida no adaptador.

    `MT5_ALLOW_TRADING != 1` recusa aqui — este é o SEGUNDO cadeado. O
    primeiro (modo real + CONFIRMO) é autorização e fica na aplicação.
    """

    def __init__(self, cliente_fonte: FonteMT5):
        self._fonte = cliente_fonte

    def capacidade(self) -> bool:
        """O adaptador consegue TRANSMITIR ordem agora? (achado K3)

        Lê `MT5_ALLOW_TRADING` pelo cliente. A aplicação não tem esse
        acesso, então precisa perguntar — senão `modo="real"` vira um
        estado que o painel mostra e o adaptador nega.

        Devolve `bool`, nunca `None`: se o cliente não souber responder,
        `ordem_habilitada` já responde `False` (o padrão seguro).
        """
        return bool(self._fonte._c.ordem_habilitada())

    def posicoes(self, symbol: str | None = None):
        """Posições abertas — DELEGA à fonte.

        O guardião de risco recebe o EXECUTOR, não a fonte. Os métodos de
        consulta estavam só em `FonteMT5`, então `getattr(executor, "posicoes")`
        falhava e o risco concluía "P&L indisponível" — bloqueando entrada com
        a ponte perfeitamente saudável. Medido em 03/12: `risco.permitido`
        ficava `false` com `fonte=indisponivel` mesmo com `last_error=Success`.
        """
        return self._fonte.posicoes(symbol)

    def negocios(self, de_epoch_s: int, ate_epoch_s: int,
                 symbol: str | None = None):
        """Negócios fechados — DELEGA à fonte (ver `posicoes`)."""
        return self._fonte.negocios(de_epoch_s, ate_epoch_s, symbol)

    def enviar_dict(self, request: dict) -> dict:
        """`order_send` com payload PRONTO — usado pelo ZERAMENTO de emergência.

        POR QUE NÃO REUSAR `enviar` (03/12/2026 — achado K1)
            `enviar` recebe (etapa, direcao, volume, preco) e MONTA um
            `TRADE_ACTION_DEAL` novo. O fechamento de emergência precisa do
            oposto: um payload que já traz `position=ticket`, porque é esse
            campo que faz o MT5 FECHAR em vez de abrir a posição contrária.

            Antes, `guardiao_risco.py` chamava `executor.enviar_dict(req)` e o
            método NÃO EXISTIA — o limit de perda estourava, o log gritava
            "EMERGENCIA ATIVA" e ZERO ordens saíam. Nenhum teste pegava porque
            os dublês definiam `enviar_dict` e o real não.

        Capacidade: `MT5_ALLOW_TRADING != 1` recusa aqui também. O fechamento
        de emergência não é exceção — e o guardião registra o fracasso.
        """
        if not self._fonte._c.ordem_habilitada():
            return {"retcode": None,
                    "comment": "MT5_ALLOW_TRADING != 1"}
        try:
            r = self._fonte._c.envia_ordem_crua(request)
        except Exception as e:  # noqa: BLE001 — emergência não levanta
            return {"retcode": None, "comment": str(e)[:200]}
        if isinstance(r, dict):
            return r
        return {"retcode": getattr(r, "retcode", None),
                "comment": getattr(r, "comment", "") or "",
                "price": getattr(r, "price", None),
                "volume": getattr(r, "volume", None)}

    def enviar(self, etapa: str, direcao: int, volume: float, preco: float,
               symbol: str, ident: str | None = None) -> ResultadoOrdem:
        """Envia a ordem. `ident` vai no `comment` para reconciliação.

        O identificador permite reencontrar ESTA ordem no histórico da
        corretora depois. `magic` não serve: é o mesmo para toda a
        estratégia.
        """
        if not self._fonte._c.ordem_habilitada():
            return ResultadoOrdem(etapa, False, "MT5_ALLOW_TRADING != 1")
        try:
            r = self._fonte._c.envia_ordem(etapa, direcao, volume, preco,
                                           simbolo=symbol, ident=ident)
            # DICT (ponte restrita) ou objeto (ponte antiga): mesmo campo.
            if isinstance(r, dict):
                retcode = r.get("retcode")
                comentario = r.get("comment") or ""
                preco_exec = r.get("price")
                volume_exec = r.get("volume")
            else:
                retcode = getattr(r, "retcode", None)
                comentario = getattr(r, "comment", "") or ""
                preco_exec = getattr(r, "price", None)
                volume_exec = getattr(r, "volume", None)
            # FALHA FECHADA (auditoria 01/12/2026)
            #   Antes era `retcode is None or retcode == 10009` — ou seja,
            #   resposta SEM retcode era tratada como ordEM EXECUTADA. Se a
            #   ponte devolvesse None, dict vazio ou objeto inesperado, o
            #   sistema registrava sucesso e seguia como se tivesse posição.
            #   Só 10009 (TRADE_RETCODE_DONE) é execução.
            ok = retcode == 10009
            if ok:
                # PREENCHIMENTO REAL (auditoria 02/12/2026, achado #3)
                #   O preço que a corretora devolveu, não o que pedimos. Pode
                #   vir None se a ponte não repassar `price` — nesse caso
                #   `confirmada` é False e a reconciliação recusa, em vez de
                #   assumir o preço planejado. Assumir seria inventar fill.
                #
                #   ARMADILHA: a ponte devolve `0.0` (não `None`) quando o
                #   campo falta — `float(getattr(r, "price", 0.0) or 0.0)`.
                #   `0.0` é falsy, então o teste é `> 0`, não só `if preco`.
                preco_exec = _numero_positivo(preco_exec)
                volume_exec = _numero_positivo(volume_exec)
                return ResultadoOrdem(etapa, True, None,
                                      preco_exec=preco_exec,
                                      volume_exec=volume_exec)
            motivo = f"retcode={retcode} {comentario}".strip()
            return ResultadoOrdem(etapa, False, motivo[:200])
        except Exception as e:  # noqa: BLE001
            return ResultadoOrdem(etapa, False, str(e)[:200])


def _numero_positivo(v) -> float | None:
    """Converte para float só se for um número > 0; senão devolve None.

    A ponte restrita manda `0.0` quando o campo não veio (não `None`), e `0.0`
    é falsy — por isso a checagem é `> 0`. Devolver `None` para "não veio"
    mantém a distinção que a reconciliação precisa: "não sei" != "preço zero".
    """
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def _agora_ns() -> int:
    import time
    return time.time_ns()


__all__ = ["FonteMT5", "ExecutorMT5", "BRT"]
