"""Backtest do A9 pós-correção do zigzag — 16/11 e 18/11.

CABEÇALHO
    fonte    : postgres 127.0.0.1:5435, db `mercado`, tabelas `book` e `tick`
    janela   : 09:00–12:15 America/Sao_Paulo (mesma janela de db.py / audita_a9_core.py)
    gerado   : 18/11/2026, medição pós-correção do zigzag (direção explícita em
               core/python/winbookcore/dominio/a9.py)
    custo    : 7,5 pts por round trip (spread 5 + corretagem 2,5)
    regra    : mid a <= 10 pts da borda de uma zona E agressão dos últimos 30 s
               >= 1,5x o lado oposto; uma posição por vez.

O QUE ESTE SCRIPT *NÃO* FAZ
    Não reimplementa o A9. Importa `SessaoA9` (aplicacao/sessao.py) e as funções
    puras do domínio. Se o domínio mudar, o backtest muda junto — é o ponto.

DOIS MODOS, PORQUE A REFERÊNCIA NÃO É O MESMO MODELO QUE O PRODUÇÃO RODA
    --motor  : SessaoA9 completo, recálculo a CADA snapshot (o que o WS faz).
               Agressão = 1 unidade por tick, como coletor/main.py.
    --ref    : replica a contabilidade de grade_frequencia.py (win-estrategia),
               que é de onde saíram +1.595 / +914: alvo/stop congelados a partir
               do zigzag causal com recálculo a cada N snapshots, agressão por
               VOLUME na janela, sem AGRESSAO_MIN, saída por fim de dia.
               Usa o MESMO `a9.zigzag` / `a9.zonas_de` / `a9.arredonda_tick`
               corrigidos — só a contabilidade difere.

USO
    ~/Projetos/quant-lab/.venv/bin/python scripts/auditoria/backtest_a9.py 2026-11-16 --motor
    ~/Projetos/quant-lab/.venv/bin/python scripts/auditoria/backtest_a9.py 2026-11-16 --ref
    ... --ref --filtro 48      (param do repo de pesquisa; core usa 50)
    ... --sem-custo            (comparação com a referência, que desconta 7,5)
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg2

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent.parent
sys.path.insert(0, str(RAIZ / "core" / "python"))

from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio.lado import Lado  # noqa: E402
from winbookcore.dominio.parametros import (  # noqa: E402
    ALVO_PCT, CAMPO, CUSTO, FATOR_AGRESSAO, FILTRO_ZIG, JANELA_AGRESSAO,
    PERNADAS_MIN, STOP_PCT, TICK,
)

INI, FIM = "09:00", "17:00"


def _senha() -> str:
    env = RAIZ / ".env"
    if env.exists():
        for linha in env.read_text().splitlines():
            if linha.startswith("DB_PASSWORD="):
                return linha.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("DB_PASSWORD nao encontrado em .env")


def conexao():
    cn = psycopg2.connect(host="127.0.0.1", port=5435, user="postgres",
                          dbname="mercado", password=_senha())
    cn.set_session(readonly=True, autocommit=True)
    return cn


def carrega_mids(dia: str):
    """Uma linha por snapshot: (ts, mid, bid, ask).

    POR QUE DEVOLVE BID E ASK (07/12/2026)
        Antes devolvia só o mid, e o backtest alimentava a sessão com
        `empurra(mid)` — que preenche a ordem NO MID. Mid não é preço tocável:
        numa venda o book oferece o bid, ~2,5 pts abaixo.

        Guardar bid e ask permite alimentar `empurra_snapshot`, que com
        `latencia_execucao_ms > 0` preenche no lado certo do livro, como o
        core ao vivo faz.
    """
    q = """
      SELECT ts,
             max(CASE WHEN lado = 2 THEN preco END) AS bid,
             min(CASE WHEN lado = 1 THEN preco END) AS ask
      FROM book
      WHERE ts >= %s::date AND ts < %s::date + interval '1 day'
        AND (ts AT TIME ZONE 'America/Sao_Paulo')::time BETWEEN %s AND %s
      GROUP BY ts ORDER BY ts"""
    with conexao() as cn, cn.cursor() as cur:
        cur.execute(q, (dia, dia, INI, FIM))
        rows = cur.fetchall()
    return [(r[0], (float(r[1]) + float(r[2])) / 2.0, float(r[1]), float(r[2]))
            for r in rows if r[1] is not None and r[2] is not None]


def carrega_ticks(dia: str):
    q = """
      SELECT ts, volume, lado_inferido
      FROM tick
      WHERE ts >= %s::date AND ts < %s::date + interval '1 day'
        AND (ts AT TIME ZONE 'America/Sao_Paulo')::time BETWEEN %s AND %s
      ORDER BY ts"""
    with conexao() as cn, cn.cursor() as cur:
        cur.execute(q, (dia, dia, INI, FIM))
        rows = cur.fetchall()
    return [(r[0], float(r[1] or 0), int(r[2] or 0)) for r in rows]


# ---------------------------------------------------------------- resumo
def resumo(trades, motivo_fim="fim"):
    pnls = [t["pnl"] for t in trades]
    n = len(pnls)
    if not n:
        return dict(n=0, total=0.0, mediana=None, acerto=None,
                    alvo=sum(1 for t in trades if t["motivo"] == "alvo"),
                    stop=sum(1 for t in trades if t["motivo"] == "stop"))
    acertos = sum(1 for x in pnls if x > 0)
    return dict(
        n=n,
        total=sum(pnls),
        mediana=a9.pct(pnls, 50),
        acerto=acertos / n * 100.0,
        alvo=sum(1 for t in trades if t["motivo"] == "alvo"),
        stop=sum(1 for t in trades if t["motivo"] == "stop"),
        fim=sum(1 for t in trades if t["motivo"] == motivo_fim),
    )


def por_hora(trades, campo="hora"):
    out = {}
    for t in trades:
        out.setdefault(t[campo], []).append(t)
    return {h: resumo(v) for h, v in sorted(out.items())}


def fmt(r):
    if not r["n"]:
        return "n=0"
    return (f"n={r['n']:>3d} total {r['total']:+8.1f} mediana {r['mediana']:+6.1f} "
            f"acerto {r['acerto']:4.1f}% | alvo {r['alvo']:>2d} stop {r['stop']:>2d} "
            f"fim {r.get('fim', 0):>2d}")


# ------------------------------------------------------- modo MOTOR
def roda_motor(dia, snaps, ticks, filtro=FILTRO_ZIG, custo=CUSTO):
    """SessaoA9 real; relógio = ts do snapshot (o motor é causal).

    LATÊNCIA DE EXECUÇÃO (07/12/2026 — medido)
        Antes esta função fazia `ses.empurra(mid, t)`, que alimenta só o mid e
        preenche a ordem NO MID. Mid não é preço tocável.

        Agora recebe o Snapshot completo (bid/ask) por `empurra_snapshot`, com
        `latencia_execucao_ms=100`: a ordem sai e só é preenchida no ask
        (compra) ou bid (venda) do instante de execução — o mesmo caminho do
        core ao vivo (`infra/wiring.py`).

        Medido em 08/12: mid -> 68 trades / -578,3 pts; bid -> 65 / -1194,0.
    """
    from winbookcore.dominio.mercado import Snapshot

    hora0 = snaps[0][0].hour
    estado = {"t": snaps[0][0].timestamp()}

    def relogio():
        return estado["t"]

    ses = SessaoA9(simbolo="WINZ26", modo="paper", relogio=relogio,
                   latencia_execucao_ms=100)
    ses.ligar("paper")

    # o custo nunca é parametrizável no domínio (CUSTO constante, de propósito).
    # Para a linha de comparação `--sem-custo` aplicamos o ajuste na contabilidade
    # final, não no motor: assim o motor roda exatamente como em produção.
    j = 0
    for ts, mid, bid, ask in snaps:
        t = ts.timestamp()
        estado["t"] = t
        while j < len(ticks) and ticks[j][0].timestamp() <= t:
            t_tick, _vol, lado = ticks[j]
            if lado:
                ses.empurra_tick(t_tick.timestamp(), lado)
            j += 1
        snap = Snapshot(ts=ts, t_recv_ns=int(t * 1e9), bid=bid, ask=ask,
                        ladder=((Lado.BID, int(bid), 0), (Lado.ASK, int(ask), 0)))
        ses.empurra_snapshot(snap, t)
        ses.passo()

    trades = []
    for tr in ses.trades:
        tr = dict(tr)
        tr["hora"] = _hora_de(tr)
        tr["pnl"] = tr["pnl"] + (CUSTO - custo)
        trades.append(tr)

    aberta = ses.posicao
    aberta_pnl = None
    if aberta is not None:
        bruto = (ses.ultimo_mid - aberta["entrada"]) * aberta["direcao"]
        aberta_pnl = bruto - custo

    meta = dict(
        pernadas=len(ses.pernadas),
        alvo=ses.alvo, stop=ses.stop,
        zonas=len(ses.zonas) if ses.zonas else 0,
        p60=a9.pct(ses.pernadas, ALVO_PCT) if ses.pernadas else None,
        p30=a9.pct(ses.pernadas, STOP_PCT) if ses.pernadas else None,
        med=a9.pct(ses.pernadas, 50) if ses.pernadas else None,
    )
    return trades, aberta_pnl, meta


_MAPA_TS = {}


def _hora_de(tr):
    """Hora local da entrada a partir do timestamp epoch do trade."""
    from datetime import datetime, timezone, timedelta
    tz = timezone(timedelta(hours=-3))
    return datetime.fromtimestamp(tr["abre"], tz).strftime("%Hh")


# --------------------------------------------------------- modo REF
def zonas_tempo(mids, ts_list, densidade=1.5, minimo=3):
    """`db.zonas_de` do repo de pesquisa: densidade por TEMPO, não por contagem.

    Diferente de `a9.zonas_de` (contagem de mids, limiar 1.5x a média, largura
    mínima 2 ticks). Este é o que gerou as zonas usadas na referência +1.595/+914,
    então a replicação PRECISA dele para comparar maçã com maçã.
    """
    preco = [a9.arredonda_tick(m) for m in mids]
    acum = {}
    prev = None
    for p, t in zip(preco, ts_list):
        dt = 0.0 if prev is None else min(max((t - prev).total_seconds(), 0.0), 1.0)
        acum[p] = acum.get(p, 0.0) + dt
        prev = t
    if not acum:
        return []
    esperado = len(mids) * 0.1 / len(acum)
    forte = sorted(p for p, tempo in acum.items() if tempo > esperado * densidade)
    zonas, atual = [], []
    for p in forte:
        if atual and p - atual[-1] > TICK * 2:
            zonas.append(atual)
            atual = []
        atual.append(p)
    if atual:
        zonas.append(atual)
    return [z for z in zonas if len(z) >= minimo]


def roda_ref_origem(dia, snaps, ticks, passo=60, filtro=FILTRO_ZIG, custo=CUSTO, zz=None):  # noqa: PLR0915, PLR0912
    # DÍVIDA PRÉ-EXISTENTE, NÃO INTRODUZIDA AQUI (07/12/2026 — medido no HEAD
    # de c3d6e6f): 90 statements / 25 branches contra 60/12 do pyproject.
    # É réplica FIEL de `grade_frequencia.py` de outro repositório. Quebrar em
    # funções menores aqui deixaria de ser réplica — e a réplica é o controle
    # que autoriza comparar. Fica a dívida, com `noqa` por linha (não
    # `per-file-ignores`, que daria permissão permanente ao arquivo inteiro).
    """Réplica fiel de `grade_frequencia.py` (win-estrategia), zigzag CORRIGIDO.

    Modelo de entrada: EPISÓDIO de borda, não `decisao_entrada`.
      1. zonas por densidade de TEMPO (db.zonas_de), recalculadas a cada 60 s
         sobre o passado — janela expansiva, nunca futura;
      2. episódio = série de >=8 snapshots com mid a <=CAMPO de uma borda, com
         gap <=45 s entre eles, duração entre 20 e 120 s;
      3. agressão = volume por lado na FITA durante o episódio; exige
         comp+vend >= 50; direção = lado com mais volume;
      4. entrada no mid do fim do episódio; alvo/stop = p60/p30 das pernadas
         CAUSAIS (recalculadas a cada `passo` snapshots).
    Sai por alvo, stop, ou fim do dia (grade_frequencia conta 'fim').
    """
    import bisect
    from datetime import datetime, timezone, timedelta
    tz = timezone(timedelta(hours=-3))

    mids = [s[1] for s in snaps]
    amps = amplitudes_causais(mids, passo, filtro, zz)
    tick_ts = [t.timestamp() for t, _, _ in ticks]

    # volume na fita por (índice inicial, final) -> soma por lado
    def agressao_intervalo(t0, t1):
        lo = bisect.bisect_left(tick_ts, t0)
        hi = bisect.bisect_right(tick_ts, t1)
        c = v = 0.0
        for _, vol, lado in ticks[lo:hi]:
            if lado > 0:
                c += vol
            elif lado < 0:
                v += vol
        return c, v

    # zonas expansivas recalculadas a cada 60 s (janela expansiva, nunca futura).
    # O prospeco só usa o passado; ainda assim o custo é O(n) por recálculo, então
    # recalculamos a cada 60 s como o original.
    ts_list_all = [s[0] for s in snaps]
    zonas_ref = []  # (t_ref, [(lo, hi), ...])
    prox = 0.0
    for i, (ts, _m, _b, _a) in enumerate(snaps):
        if ts.timestamp() < prox:
            continue
        prox = ts.timestamp() + 60.0
        if i < 100:
            continue
        zs = [(min(z), max(z)) for z in zonas_tempo(mids[:i + 1],
                                                    ts_list_all[:i + 1])]
        zonas_ref.append((ts.timestamp(), zs))

    # busca binária no t_ref em vez de varrer a lista
    zr_t = [t for t, _ in zonas_ref]

    def zona_vigente(t):
        k = bisect.bisect_right(zr_t, t)
        return zonas_ref[k - 1][1] if k > 0 else []

    # episódios
    ts_list = [s[0] for s in snaps]
    episodios = []
    alvo_anterior = None
    for i, (ts, _m, _b, _a) in enumerate(snaps):
        if i < 200:
            continue
        t = ts.timestamp()
        zs = zona_vigente(t)
        if not zs:
            continue
        for lo, hi in zs:
            episodios.append((i, t, lo, hi))

    # agrupa episódios contíguos por borda
    cand = []
    for i, t, lo, hi in episodios:
        cand.append((i, t, lo, hi))

    # Detecta sequências (>=8 snaps, gap <=45 s, dur 20..120 s)
    agrup = {}
    for i, t, lo, hi in cand:
        for nome, borda in (("hi", hi), ("lo", lo)):
            if abs(mids[i] - borda) <= CAMPO:
                agrup.setdefault((nome, borda), []).append((i, t))

    eps = []
    for (nome, borda), serie in agrup.items():
        serie.sort()
        bloco = []
        for i, t in serie:
            if bloco and (t - bloco[-1][1] > 45 or i - bloco[-1][2] > 400):
                eps.append((nome, borda, bloco))
                bloco = []
            bloco.append((i, t, i))
        if bloco:
            eps.append((nome, borda, bloco))
    eps = [(n, b, bl) for n, b, bl in eps
           if len(bl) >= 8 and 20 <= (bl[-1][1] - bl[0][1]) <= 120]
    eps.sort(key=lambda x: x[2][0][1])

    trades = []
    livre_ate = None
    for nome, borda, bl in eps:
        i_fim = bl[-1][0]
        t_ini, t_fim = bl[0][1], bl[-1][1]
        if livre_ate is not None and t_fim < livre_ate:
            continue
        comp, vend = agressao_intervalo(t_ini, t_fim)
        if comp + vend < 50:
            continue
        dirn = 1 if comp > vend else -1

        am = amps[i_fim]
        if am is None or len(am) < PERNADAS_MIN:
            continue
        dist = a9.pct(am, ALVO_PCT)
        stop = a9.pct(am, STOP_PCT)
        if dist <= stop or dist < 15 or stop < 8:
            continue

        ent = mids[i_fim]
        pnl = None
        t_sai = None
        for k in range(i_fim + 1, len(mids)):
            d = (mids[k] - ent) * dirn
            if d >= dist:
                pnl, saida = dist, "alvo"
                break
            if d <= -stop:
                pnl, saida = -stop, "stop"
                break
        if pnl is None:
            pnl, saida = (mids[-1] - ent) * dirn, "fim"
            t_sai = ts_list[-1].timestamp()
        else:
            t_sai = ts_list[k].timestamp()

        trades.append(dict(entrada=ent, direcao=dirn, bruto=pnl,
                           pnl=pnl - custo, motivo=saida, abre=t_fim,
                           hora=datetime.fromtimestamp(t_fim, tz).strftime("%Hh"),
                           alvo=dist, stop=stop))
        livre_ate = t_sai

    pern = (zz or a9.zigzag)(mids, filtro)
    meta = dict(pernadas=len(pern), p60=a9.pct(pern, ALVO_PCT),
                p30=a9.pct(pern, STOP_PCT), med=a9.pct(pern, 50),
                alvo=None, stop=None, zonas=len(zonas_ref))
    return trades, None, meta



# --------------------------------------------------- variante do zigzag
def zigzag_defeituoso(mid, limiar=FILTRO_ZIG):
    """O porte LITERAL do estrategia.js — com o defeito original.

    `tend` começa em 0 e DOIS `if` independentes rodam na mesma barra
    (`tend >= 0` e `tend <= 0`), então o ramo de baixa rebaixa o extremo
    durante toda a fase de alta até a primeira perna ser detectada.
    É a versão que gerou +1.595 / +914 na referência.
    """
    n = len(mid)
    if n < 3:
        return []
    pivos = []
    tend = 0
    ext = mid[0]
    for i in range(1, n):
        v = mid[i]
        if tend >= 0:
            if v > ext:
                ext = v
            elif ext - v >= limiar:
                pivos.append(ext)
                tend = -1
                ext = v
        if tend <= 0:
            if v < ext:
                ext = v
            elif v - ext >= limiar:
                pivos.append(ext)
                tend = 1
                ext = v
    amps = []
    for i in range(1, len(pivos)):
        d = abs(pivos[i] - pivos[i - 1])
        if d > 0:
            amps.append(d)
    return amps


def zigzag_corrigido(mid, limiar=FILTRO_ZIG):
    """Direção explícita (+1/-1) e seções exclusivas — a correção proposta."""
    n = len(mid)
    if n < 3:
        return []
    pivos = []
    tend = 1
    ext = mid[0]
    for i in range(1, n):
        v = mid[i]
        if tend > 0:
            if v > ext:
                ext = v
            elif ext - v >= limiar:
                pivos.append(ext)
                tend = -1
                ext = v
        else:
            if v < ext:
                ext = v
            elif v - ext >= limiar:
                pivos.append(ext)
                tend = 1
                ext = v
    amps = []
    for i in range(1, len(pivos)):
        d = abs(pivos[i] - pivos[i - 1])
        if d > 0:
            amps.append(d)
    return amps


def escolhe_zigzag(nome):
    if nome == "corrigido":
        return zigzag_corrigido
    if nome == "defeito":
        return zigzag_defeituoso
    if nome == "core":
        return a9.zigzag
    raise SystemExit("zigzag invalido")


def amplitudes_causais(mids, passo, filtro, zz=None):
    """Amplitudes disponíveis em cada índice, recalculando a cada `passo`."""
    n = len(mids)
    out = [None] * n
    cache = []
    ultimo = -passo
    for i in range(n):
        if i - ultimo >= passo and i > 200:
            cache = (zz or a9.zigzag)(mids[:i], filtro)
            ultimo = i
        out[i] = cache
    return out


def roda_ref(dia, snaps, ticks, passo=60, filtro=FILTRO_ZIG, custo=CUSTO,  # noqa: PLR0915, PLR0912
             forcar_fim=True):
    # DÍVIDA PRÉ-EXISTENTE (07/12/2026 — medida no HEAD de c3d6e6f): 68
    # statements / 14 branches. Mesma razão do `roda_ref_origem`: réplica fiel,
    # não se refatora sem perder a fidelidade que a torna útil como controle.
    """Contabilidade de grade_frequencia.py, com o zigzag CORRIGIDO do core.

    Diferenças assumidas em relação ao original (documentadas, não escondidas):
      - `zonas_de` é o do core (TICK*2 de gap, largura mínima TICK*2) em vez do
        `db.zonas_de` do repo de pesquisa. O core é a fonte de verdade agora.
      - agressão: volume acumulado por lado nos 30 s anteriores, sem AGRESSAO_MIN
        (o original também não tinha).
    """
    from datetime import datetime, timezone, timedelta
    tz = timezone(timedelta(hours=-3))

    mids = [s[1] for s in snaps]
    ts_list = [s[0] for s in snaps]
    amps = amplitudes_causais(mids, passo, filtro)

    # agressão por volume, janela rolante de 30 s, alinhada por tick
    cum_c = []
    cum_v = []
    ac = av = 0
    for _, vol, lado in ticks:
        if lado > 0:
            ac += int(vol)
        elif lado < 0:
            av += int(vol)
        cum_c.append(ac)
        cum_v.append(av)
    tick_ts = [t.timestamp() for t, _, _ in ticks]

    import bisect

    def agressao_janela(t):
        hi = bisect.bisect_right(tick_ts, t)
        lo = bisect.bisect_right(tick_ts, t - JANELA_AGRESSAO)
        if hi <= 0:
            return 0, 0
        c0 = cum_c[lo - 1] if lo > 0 else 0
        v0 = cum_v[lo - 1] if lo > 0 else 0
        return cum_c[hi - 1] - c0, cum_v[hi - 1] - v0

    trades = []
    livre_ate = None
    posicao = None
    # zonas recalculadas a cada 10 s (o SessaoA9 recalcula toda hora; aqui é
    # cache de desempenho, verificado depois contra recálculo a cada passo)
    _cache_z = {}
    PASSO_ZONA = 10.0

    for i in range(200, len(snaps)):
        ts, mid = ts_list[i], mids[i]
        t = ts.timestamp()

        if posicao is not None:
            d = (mid - posicao["entrada"]) * posicao["direcao"]
            motivo = None
            if d >= posicao["alvo"]:
                bruto, motivo = posicao["alvo"], "alvo"
            elif d <= -posicao["stop"]:
                bruto, motivo = -posicao["stop"], "stop"
            if motivo:
                trades.append(dict(entrada=posicao["entrada"], saida=mid,
                                   direcao=posicao["direcao"], bruto=bruto,
                                   pnl=bruto - custo, motivo=motivo,
                                   abre=posicao["abre"], hora=posicao["hora"]))
                posicao = None
                livre_ate = t
            continue

        am = amps[i]
        if am is None or len(am) < PERNADAS_MIN:
            continue
        alvo = a9.pct(am, ALVO_PCT)
        stop = a9.pct(am, STOP_PCT)
        if alvo is None or stop is None or alvo <= stop or stop < 8 or alvo < 15:
            continue

        comp, vend = agressao_janela(t)
        chave_z = int(t // PASSO_ZONA)
        zonas = _cache_z.get(chave_z)
        if zonas is None:
            zonas = a9.zonas_de(mids[max(0, i - 6000):i + 1])
            _cache_z[chave_z] = zonas
        d, borda = a9.decisao_entrada(mid, comp, vend, zonas, alvo, stop)
        if not d:
            continue

        posicao = dict(abre=t, entrada=mid, direcao=d, alvo=alvo, stop=stop,
                       hora=datetime.fromtimestamp(t, tz).strftime("%Hh"))

    aberta_pnl = None
    if posicao is not None:
        bruto = (mids[-1] - posicao["entrada"]) * posicao["direcao"]
        aberta_pnl = bruto - custo
        if forcar_fim:
            trades.append(dict(entrada=posicao["entrada"], saida=mids[-1],
                               direcao=posicao["direcao"], bruto=bruto,
                               pnl=bruto - custo, motivo="fim",
                               abre=posicao["abre"], hora=posicao["hora"]))
            posicao = None

    pern = a9.zigzag(mids, filtro)
    meta = dict(pernadas=len(pern),
                p60=a9.pct(pern, ALVO_PCT), p30=a9.pct(pern, STOP_PCT),
                med=a9.pct(pern, 50), alvo=None, stop=None, zonas=None)
    return trades, aberta_pnl, meta


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dia")
    ap.add_argument("--motor", action="store_true")
    ap.add_argument("--ref", action="store_true")
    ap.add_argument("--ref-origem", action="store_true",
                    help="réplica de grade_frequencia.py (episódios) com zigzag corrigido")
    ap.add_argument("--passo", type=int, default=60)
    ap.add_argument("--filtro", type=int, default=FILTRO_ZIG)
    ap.add_argument("--zz", default="core",
                    choices=["core", "corrigido", "defeito"],
                    help="variante do zigzag: core (arquivo), corrigido, defeito")
    ap.add_argument("--custo", type=float, default=CUSTO)
    ap.add_argument("--sem-custo", action="store_true")
    a = ap.parse_args()
    custo = 0.0 if a.sem_custo else a.custo
    zz = escolhe_zigzag(a.zz)

    snaps = carrega_mids(a.dia)
    ticks = carrega_ticks(a.dia)
    if not snaps:
        raise SystemExit(f"sem snapshots para {a.dia}")
    print(f"== {a.dia} == {len(snaps)} snapshots | {len(ticks)} ticks | "
          f"filtro zig {a.filtro} | zz {a.zz} | custo {custo} | passo {a.passo}")

    if a.motor or not a.ref:
        trades, aberta, meta = roda_motor(a.dia, snaps, ticks, a.filtro, custo)
        print("\n-- MOTOR (SessaoA9, recálculo a cada snapshot) --")
        print(f"   pernadas finais {meta['pernadas']} | p60 {meta['p60']} | "
              f"p30 {meta['p30']} | mediana {meta['med']}")
        print("   GERAL  " + fmt(resumo(trades)))
        for h, r in por_hora(trades).items():
            print(f"   {h:<4s} " + fmt(r))
        if aberta is not None:
            print(f"   posicao aberta no fim: pnl se fechasse {aberta:+.1f}")

    if a.ref:
        trades, aberta, meta = roda_ref(a.dia, snaps, ticks, a.passo,
                                        a.filtro, custo)
        print(f"\n-- REF (contabilidade grade_frequencia, zigzag corrigido, "
              f"passo {a.passo}) --")
        print(f"   pernadas dia {meta['pernadas']} | p60 {meta['p60']:.1f} | "
              f"p30 {meta['p30']:.1f} | mediana {meta['med']:.1f}")
        print("   GERAL  " + fmt(resumo(trades)))
        for h, r in por_hora(trades).items():
            print(f"   {h:<4s} " + fmt(r))

    if a.ref_origem:
        trades, aberta, meta = roda_ref_origem(a.dia, snaps, ticks, a.passo,
                                               a.filtro, custo, zz)
        print(f"\n-- REF-ORIGEM (episódios de grade_frequencia.py, "
              f"zigzag {a.zz}, passo {a.passo}) --")
        print(f"   pernadas dia {meta['pernadas']} | p60 {meta['p60']:.1f} | "
              f"p30 {meta['p30']:.1f} | mediana {meta['med']:.1f}")
        print("   GERAL  " + fmt(resumo(trades)))
        for h, r in por_hora(trades).items():
            print(f"   {h:<4s} " + fmt(r))
        alvos = [t["alvo"] for t in trades]
        stops = [t["stop"] for t in trades]
        if alvos:
            print(f"   alvo mediano {a9.pct(alvos,50):.0f} | stop mediano "
                  f"{a9.pct(stops,50):.0f} | R:R "
                  f"{a9.pct(alvos,50)/a9.pct(stops,50):.2f}")


if __name__ == "__main__":
    main()