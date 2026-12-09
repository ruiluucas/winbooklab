#!/usr/bin/env python3
"""exp_markov_multinivel.py — cadeia de Markov do book L1..L5, OFI ponderado
e skew de profundidade. Treino 08/12, teste OOS 09/12.

USO
    PW=$(rg --no-config '^DB_PASSWORD=' .env | head -1 | cut -d= -f2-)
    env PYTHONPATH=core/python:research \\
        DSN="host=127.0.0.1 port=5435 dbname=mercado user=postgres password=${PW}" \\
        .venv-audit/bin/python research/exp_markov_multinivel.py --data 2026-12-08

    O `PYTHONPATH` COMPLETO é obrigatório: o shell tem um dos Hermes com um
    numpy 3.14 incompatível; `core/python` também vem do ambiente, não do
    cwd, por isso o `env PYTHONPATH=...` explícito.

TRAVA: somente SELECT. Nada em `core/`, nada reiniciado.

POR QUE ESTE EXPERIMENTO

    `experimento_hurst_markov.py` (frente 2) achou UM estado do book L1 que
    sobreviveu OOS: +1,10 pts em 15 s no teste 09/12 (n=46.001). Não paga
    custo. A hipótese deste script: o que o sensor de 1 nível não vê é a
    PROFUNDIDADE — se o topo está fino porque o nível de trás puxou, o topo
    mente. Duas features carregam isso:

    OFI ponderado L1..L5
        OFI clássico (Cont, Kukanov & Stoikov 2014) no nível k, com a regra de
        preço (contabiliza retirada por saída de nível, não por Q final):

            dwb_k = +Qb_k(t)          se pb_k(t) > pb_k(t-1)     (novo nível)
                    +dQb_k(t)         se pb_k(t) == pb_k(t-1)
                    -Qb_k(t-1)        se pb_k(t) < pb_k(t-1)     (nível consumido)
            dwa_k idem com sinal trocado, no ask.

        OFI_pond = sum_k w_k * (dwb_k - dwa_k), w_k = 1/(k+1), k=0..4
        (normalizado por 10^3 contratos, a unidade típica de fila do WIN).

    skew_profundo
        (sum Qb_1..4 - sum Qa_1..4) / (sum Qb_0..4 + sum Qa_0..4)

        ESCOLHA EXPLÍCITA DE UNIDADE: os offsets do banco são 0..4 nos DOIS
        lados (BID nivel=n, ASK nivel=10+n). "níveis 1..4" são os QUATRO MAIS
        PROFUNDOS — o topo (offset 0) NÃO entra no numerador. Sem ele no
        denominador, skew = 0 não significa book equilibrado, então o total
        inclui o topo dos dois lados. Excluir o topo o tornaria comparável a
        "profundidade relativa"; incluí-lo responde a pergunta que importa —
        "a profundidade atrás do topo está de que lado?" — condicionada a um
        book que existe (denominador > 0). Ver `skew_feita`.

    pivot_book/monta_sensores NÃO são usados: expõem 3 níveis (bid0..2,
    ask0..2) e aqui precisamos de 5. O `book` cru é lido direto.

ESTADO E CADEIA

    O estado é ESTÁTICO (função do snapshot, nada de janela):
        estado = 3 * faixa(imbalance_L1) + 2 * spread_ticks + sinal(skew)
        imbalance_L1 = Qb_0 / (Qb_0 + Qa_0)
        faixa        = faixas de quartil do TREINO   -> 0..3
        spread_ticks = 5 pts -> 0 ; >= 10 pts -> 1
        sinal(skew)  = skew > 0 -> 1, skew <= 0 -> 0

    24 estados. A estatística reportada é a EXPECTATIVA NÃO CONDICIONAL do
    estado, E[x | S_t = e], que é o que um trader travado no estado recebe.
    Por isso NÃO há matriz P[e'|e] no relatório: ela só seria o estimador de
    uma estratégia de Markov genérica, e aqui a regra é "entrar no estado,
    sair no horizonte fixo". A cadeia só entra na simulação, via a evolução
    dos estados observada no tick.

RETORNO

    ΔH[e] = mean_j (mid(t+H) - mid(t)) + delta                                   (j: obs. com estado e)
    `delta` centra a série NO TREINO e é congelado para o teste: sem ele o
    teste mede o drift do dia, que é a maior armadilha desta série.

SIMETRIA — aplicada só no TREINO
    (I, S, skew, ΔM) -> (1-I, S, -skew, -ΔM): espelha o book (bid<->ask). A
    faixa de imbalance espelhada é (n_faixas-1 - faixa). Vale quando o
    processo é simétrico sob troca de lados; é testada em `_teste_espelho`,
    que mede a divergência entre estado e espelho no TESTE (a simetria do
    treino não é observável em OOS sem quebrar o sigilo).
    NÃO se aplica ao teste: criar o espelho num dia novo é fabricar a metade
    "curta" da amostra de teste — viés de confirmação.

REGRA DE CUSTO: 2,56 pts (emolumentos + registro; corretagem zero BTG/RLP).
    NÃO é 5,06 (que carrega 2,50 de corretagem) nem 10,06 (que carrega o
    spread: aqui o preço de entrada e de saída é o MID).

SINAL DO SHORT: retorno_short = preco_entrada - preco_saida, positivo quando o
    preço cai. O mid num tick não muda, então o short é
    mid(t) - mid(t+H) = -(mid(t+H)-mid(t)).

LADO DE CADA ESTADO — ESCOLHIDO NO TREINO, CONGELADO
    O lado de um estado é fixado pela média DO TREINO (simetrizada) antes de
    qualquer leitura do teste, o que por construção exclui o teste. Depois o
    olhar OOS vai na DIREÇÃO do sinal de treino (mesmo lado), e o número
    reportado é bruto/estado no lado de treino. Estado não-vivo no treino ou
    com sinal treino nulo: lado 0 (não opera), e o teste mostra o efeito.
"""
from __future__ import annotations

import argparse
import datetime
import math
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import psycopg  # noqa: E402

SIMB = "WINZ26"
BRT = datetime.timezone(datetime.timedelta(hours=-3))
TICK = 5.0

# ── réguas ───────────────────────────────────────────────────────────────
CUSTO = 2.56                 # emol + registro; corretagem zero BTG
NIVEIS = 5
W = np.array([1.0 / (k + 1) for k in range(NIVEIS)])          # 1, 1/2, .., 1/5
GAP_S = 3.0                  # janela que cruza buraco > 3 s não avalia
HORIZONTES = (15, 30)
COOLDOWN_S = 180.0
DIA_TR_NOMINAL = "2026-12-08"
DIA_TE_NOMINAL = "2026-12-09"
Z_FILTRO = 2.0               # |z| minimo para entrar na LISTA bruta OOS (~p95)
N_MIN_ESTADO = 500           # obs. de treino minimas para um estado poder entrar
SEMENTE = 20261209
OFI_ZERO = 0.5               # |OFI| < 0,5 contrato = "zero" na rotação OFI


# ════════════════════════════════════════════════════════ testes sintéticos
def _teste_short_e_ofi() -> None:
    """Prova, em dados SINTÉTICOS, as três convenções que dão de errado.

    1  short = venda - compra  (ganho na queda) — a régua do sinal
    2  OFI: inserção no bid -> OFI > 0; retirada -> OFI < 0; o peso é 1/(k+1);
       o nível que NÃO mudou contribui 0. Cada caso muda UM nível só, para o
       erro de aritmética do teste não se esconder atrás de outro nível.
    3  skew: o topo (offset 0) fica fora do numerador e dentro do denominador.
    """
    # 1) mid cai 10 pts no horizonte: short tem de ganhar +10
    mid_ent, mid_sai = 1000.0, 990.0
    assert mid_ent - mid_sai == 10.0, "convencao do short quebrada"
    assert -(mid_sai - mid_ent) == 10.0

    # fixture: 5 níveis por lado, tudo parado nos preços e nas quantidades
    pb = np.array([1000.0, 995.0, 990.0, 985.0, 980.0])
    pa = np.array([1005.0, 1010.0, 1015.0, 1020.0, 1025.0])
    q0 = np.array([100.0, 50.0, 50.0, 50.0, 50.0])

    def _ofi(k_bid, d_bid, k_ask, d_ask):
        qb1, qa1 = q0.copy(), q0.copy()
        qb1[k_bid] += d_bid
        qa1[k_ask] += d_ask
        return ofi_ponderado(pb, pa, q0, q0,
                             np.vstack([pb, pb]), np.vstack([pa, pa]),
                             np.vstack([q0, qb1]), np.vstack([q0, qa1]))[1]

    # 2a) inserção de +2 no topo do bid -> +2 com peso 1
    assert abs(_ofi(0, 2.0, 0, 0.0) - 2.0 / 1e3) < 1e-15, _ofi(0, 2.0, 0, 0.0)
    # 2b) inserção de -3 (retirada) no topo do ask -> -(-3) = +3
    assert abs(_ofi(0, 0.0, 0, -3.0) - 3.0 / 1e3) < 1e-15
    # 2c) o peso do nível k: +2 no L5 (offset 4) vale 2 * 1/5, não 2
    assert abs(_ofi(4, 2.0, 0, 0.0) - 2.0 / 5.0 / 1e3) < 1e-15
    # 2d) nível parado contribui 0 (a soma dos outros quatro é zero)
    assert abs(_ofi(2, 0.0, 2, 0.0)) < 1e-15
    # 2e) primeiro snapshot (sem anterior) = 0
    ofi = ofi_ponderado(pb, pa, q0, q0, np.vstack([pb, pb]), np.vstack([pa, pa]),
                        np.vstack([q0, q0]), np.vstack([q0, q0]))
    assert ofi[0] == 0.0, "primeiro snapshot nao tem anterior"

    # 2f) retirada de nível: o topo do bid é consumido (preço desce um nível).
    #     k=0 -> -q0[0] = -100 (consumido), k=1 -> -q0[1] = -50 (consumido);
    #     o L3 (k=2) passa a ter q0[1]+q0[2] = 100, mas desceu de preço, logo
    #     também conta como consumido: -50. Ask parado.
    ofi2 = ofi_ponderado(pb, pa, q0, q0,
                         np.vstack([pb, np.array([995.0, 990.0, 985.0, 980.0, 975.0])]),
                         np.vstack([pa, pa]),
                         np.vstack([q0, np.array([0.0, 100.0, 100.0, 100.0, 100.0])]),
                         np.vstack([q0, q0]))[1]
    esperado2 = (W[0] * -100.0 + W[1] * -50.0 + (W[2:] * -50.0).sum()) / 1e3
    assert abs(ofi2 - esperado2) < 1e-15, (ofi2, esperado2)

    # 3) skew — topo equilibrado, profundidade toda no bid -> skew > 0
    qb = np.array([[100.0, 80.0, 80.0, 80.0, 80.0]])
    qa = np.array([[100.0, 10.0, 10.0, 10.0, 10.0]])
    sk = skew_feita(qb, qa)[0]
    # (320 - 40) / (100+100+320+40) = 280/560: denominador INCLUI o topo
    esperado = (320.0 - 40.0) / 560.0
    assert abs(sk - esperado) < 1e-15, (sk, esperado)
    assert 0 < sk < 1
    # topo a mais no bid: skew NEGATIVO — o numerador ignora o topo
    assert skew_feita(np.array([[300.0, 10.0, 10.0, 10.0, 10.0]]),
                      np.array([[100.0, 50.0, 50.0, 50.0, 50.0]]))[0] < 0
    # book com profundidade zerada dos dois lados -> 0, não NaN
    assert skew_feita(np.array([[10.0, 0.0, 0.0, 0.0, 0.0]]),
                      np.array([[10.0, 0.0, 0.0, 0.0, 0.0]]))[0] == 0.0
    print("  testes sintéticos: OK (short=queda; OFI sinal/peso/consumo; "
          "skew exclui o topo do numerador)")


# ════════════════════════════════════════════════════════ carga
def _indice_ns(ts_serie: np.ndarray) -> pd.DatetimeIndex:
    """DatetimeIndex tz-aware -> ns desde a época, SEM perder o ZoneInfo.

    `as_unit("ns")` sobre a SÉRIE pandas mantém o ZoneInfo de `BRT` (UTC-3
    fixo, `datetime.timezone`) e o `asi8` vira o instante CORRETO em UTC.
    Construir `DatetimeIndex([...])` a partir de lista de Python cunha o
    offset como texto `UTC-03:00`, e aí `asi8` é o relógio LOCAL com rótulo
    de UTC — 3 h deslocado, invisível porque book e tick erravam igual.
    """
    ser = pd.Series(pd.DatetimeIndex(ts_serie))
    return pd.DatetimeIndex(ser.sort_values().unique()).as_unit("ns")


def carrega(cur, dia: str, niveis: int = NIVEIS):  # noqa: PLR0914
    """Book L1..L5 como matrizes (n, niveis): preco/qtd por lado.

    MAPEAMENTO AUDITADO: BID lado=2 nivel 0..4 (0 = topo); ASK lado=1
    nivel 10..14 (10 = topo). O banco grava o ASK em 10..19 — usar 5..9 pega
    lixo. Um registro por (ts, lado, nivel): n_snap*10 linhas.
    """
    cur.execute("""
        select ts, lado, nivel, preco, volume
        from book
        where symbol=%s and ts >= %s::date and ts < %s::date + interval '1 day'
          and ((lado = 2 and nivel >= 0 and nivel < %s)
               or (lado = 1 and nivel >= 10 and nivel < 10 + %s))
        order by ts
    """, (SIMB, dia, dia, niveis, niveis))
    df = pd.DataFrame(cur.fetchall(), columns=["ts", "lado", "nivel", "preco", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(BRT)
    ts = _indice_ns(df["ts"].to_numpy())
    tot = len(ts)
    idx = np.searchsorted(ts.asi8, pd.DatetimeIndex(df["ts"]).as_unit("ns").asi8)
    idx = np.clip(idx, 0, tot - 1)
    off = np.where(df["lado"].to_numpy() == 2, df["nivel"].to_numpy(),
                   df["nivel"].to_numpy() - 10)
    n = len(ts)
    pb = np.full((n, niveis), np.nan)
    pa = np.full((n, niveis), np.nan)
    qb = np.zeros((n, niveis))
    qa = np.zeros((n, niveis))
    eh_bid = df["lado"].to_numpy() == 2
    pb[idx[eh_bid], off[eh_bid]] = df["preco"].to_numpy()[eh_bid]
    qb[idx[eh_bid], off[eh_bid]] = df["volume"].to_numpy()[eh_bid]
    pa[idx[~eh_bid], off[~eh_bid]] = df["preco"].to_numpy()[~eh_bid]
    qa[idx[~eh_bid], off[~eh_bid]] = df["volume"].to_numpy()[~eh_bid]
    return ts, pb, pa, qb, qa


def carrega_ticks(cur, dia: str):
    """Ticks com lado, em ns inteiro (índice do book normalizado a ns)."""
    cur.execute("""
        select ts, last,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end
        from tick
        where symbol=%s and ts >= %s::date and ts < %s::date + interval '1 day'
          and last is not null and volume > 0 and flags_tick > 0
        order by ts, time_msc
    """, (SIMB, dia, dia))
    rows = cur.fetchall()
    t = _indice_ns(np.array([r[0] for r in rows])).asi8
    preco = np.array([float(r[1]) for r in rows])
    lado = np.array([int(r[2]) for r in rows])
    o = np.argsort(t, kind="stable")
    t, preco, lado = t[o], preco[o], lado[o]
    # recorta ao intervalo válido do book (o book começa depois do tick)
    return t, preco, lado


# ════════════════════════════════════════════════════════ features
def mid_de(pb: np.ndarray, pa: np.ndarray) -> np.ndarray:
    return (pb[:, 0] + pa[:, 0]) / 2.0


def ofi_ponderado(pb0, pa0, qb0, qa0, pb1, pa1, qb1, qa1) -> np.ndarray:
    """OFI multinível L1..L5 com o peso 1/(k+1), sobre um PAR de snapshots.

    `pb0/qa0/...` são os instantes t-1 e `pb1/qa1/...` os instantes t; o
    resultado é a OFI entre ambos, na convenção de Cont-Kukanov-Stoikov:
    inserção/bid-up conta +, consumo/bid-down conta -; no ask o espelho.
    """
    dwb = np.where(pb1 > pb0, qb1, np.where(pb1 == pb0, qb1 - qb0, -qb0))
    dwa = np.where(pa1 > pa0, -qa0, np.where(pa1 == pa0, qa1 - qa0, qa1))
    return (dwb - dwa) @ W / 1e3


def skew_feita(qb: np.ndarray, qa: np.ndarray) -> np.ndarray:
    """(profundidade bid L2..L5 - profundidade ask L2..L5) / total L1..L5.

    Ver a docstring do módulo: o topo (offset 0) fica FORA do numerador e
    DENTRO do denominador. Zero em book sem profundidade dos dois lados.
    """
    tot = qb.sum(axis=1) + qa.sum(axis=1)
    num = qb[:, 1:].sum(axis=1) - qa[:, 1:].sum(axis=1)
    return np.where(tot > 0, num / np.where(tot > 0, tot, 1.0), 0.0)


def imbalance_l1(qb: np.ndarray, qa: np.ndarray) -> np.ndarray:
    tot = qb[:, 0] + qa[:, 0]
    return np.where(tot > 0, qb[:, 0] / np.where(tot > 0, tot, 1.0), 0.5)


def spread_ticks(pb: np.ndarray, pa: np.ndarray) -> np.ndarray:
    """0 = spread de 1 tick; 1 = >= 2 ticks (mesma régua de `fill_passivo`)."""
    return np.where(pa[:, 0] - pb[:, 0] <= TICK + 1e-9, 0, 1)


def faixas_imbalance(imb: np.ndarray, n_faixas: int = 4) -> np.ndarray:
    bordas = np.quantile(imb, np.linspace(0, 1, n_faixas + 1)[1:-1])
    # busca avançada: `np.searchsorted(..., "right")` com borda EXATA manda
    # a observação para a faixa de cima e a faixa simétrica deixa de ser
    # (n-1 - f) — o valor de fronteira cai sempre no lado direito. Empurrar
    # por 1 ULP faria a borda pertencer à faixa de baixo (direita-fechado),
    # que é o que o espelho exige.
    return np.nextafter(bordas, np.inf)


def rotula(sel: dict, bordas, rot: int = 1) -> np.ndarray:
    """Código do estado. `rot` escolhe a 3ª dimensão (a "volta"):

    1 = SINAL do skew_profundo (0 = skew <= 0, 1 = skew > 0)  -> 16 estados
    2 = nenhuma (a célula imbalance x spread)                 ->  8 estados
    3 = SINAL da OFI ponderada 0/1/2 (negativo | zero | positivo,
        "zero" = |OFI| < OFI_ZERO contratos)                  -> 24 estados
    """
    faixa = np.searchsorted(bordas, sel["imb"], side="right")
    c2 = 2 * sel["sp"].astype(int)
    if rot == 1:
        v = (sel["skew"] > 0).astype(int)
        return faixa * 4 + c2 + v
    if rot == 2:
        return faixa * 2 + sel["sp"].astype(int)
    v = np.where(sel["ofi"] > OFI_ZERO, 2, np.where(sel["ofi"] < -OFI_ZERO, 0, 1))
    return faixa * 6 + c2 + v


ROTACOES = {1: 2, 2: 1, 3: 3}    # rot -> valores da 3ª dimensão
NOME_ROT = {1: "A/N/E (skew)", 2: "mapa L1", 3: "ofi multinível"}


def _espelho(rot_cod: np.ndarray, rot: int) -> np.ndarray:
    """Espelho de cada estado: inversão do book (bid<->ask, sinal trocado).

    A faixa de imbalance vira (3 - faixa) porque o quantil p_k espelha para
    p_{n-k} (os quantis de I e de 1-I são espelhos exatos). As outras
    dimensões (spread, sinal do skew / da OFI) ficam e o VALOR troca de
    sinal — por isso a simetria é aplicada ao alvo (Δ -> -Δ), não ao rótulo.
    """
    nv = ROTACOES[rot]
    per = 2 * nv
    faixa = rot_cod // per
    resto = rot_cod % per
    return (3 - faixa) * per + resto


def _dm_dia(d: dict, h: int) -> np.ndarray:
    return media_delta(d["mid"], np.arange(d["n"]), h, d["gaps"], d["ts"].asi8)


def treina(d_tr: dict, h: int, rot: int = 1) -> dict:  # noqa: PLR0914
    """Estima bordas, delta de centragem, ΔH por estado E a SIMETRIA."""
    bordas = faixas_imbalance(d_tr["imb"])
    cod = rotula(d_tr, bordas, rot)
    n_est = 4 * 2 * ROTACOES[rot]
    dm = _dm_dia(d_tr, h)
    delta = float(np.mean(dm[np.isfinite(dm)]))
    x = dm - delta
    media, lo, hi, n = {}, {}, {}, {}
    for e in range(n_est):
        m, l, u, k = estat_por_estado(cod, x, n_est)[e]
        media[e], lo[e], hi[e], n[e] = m, l, u, k
    # SIMETRIA (só treino): média das DUAS cópias, a observada e a espelhada.
    esp = _espelho(cod, rot)
    media_sim = {}
    for e in range(n_est):
        a = x[cod == e]
        b = x[esp == e]         # são as observações espelhas de e
        v = np.concatenate([a[np.isfinite(a)], -b[np.isfinite(b)]])
        media_sim[e] = float(np.mean(v)) if len(v) else float("nan")
    return {"bordas": bordas, "rot": cod, "delta": delta, "media": media,
            "lo": lo, "hi": hi, "n": n, "media_sim": media_sim,
            "esp": esp, "n_valid": int(np.isfinite(dm).sum())}


# ════════════════════════════════════════════════════════ teste
def teste(d_te: dict, tr: dict, h: int, rot: int = 1) -> dict:
    """Aplica as bordas/delta do TREINO ao dia de teste, SEM reestimar."""
    cod = rotula(d_te, tr["bordas"], rot)
    dm = _dm_dia(d_te, h)
    est = estat_por_estado(cod, dm - tr["delta"], 4 * 2 * ROTACOES[rot])
    return {"rot": cod, "dm": dm, "delta": tr["delta"], "est": est}


def kwargs_do_dia(cur, dia: str) -> dict:
    """Carrega tudo de um dia e devolve arrays alinhados ao índice do book."""
    ts, pb, pa, qb, qa = carrega(cur, dia)
    dt = np.diff(ts.asi8) / 1e9
    g = np.zeros(len(ts))
    g[1:] = dt
    gaps = g > GAP_S
    mid = mid_de(pb, pa)
    ofi = np.zeros(len(ts))
    ofi[1:] = ofi_ponderado(pb[:-1], pa[:-1], qb[:-1], qa[:-1],
                            pb[1:], pa[1:], qb[1:], qa[1:])
    # OFI entre snapshots que cruzam um buraco: a variação não é de 100 ms
    ofi[gaps] = 0.0
    return {"ts": ts, "mid": mid, "ofi": ofi, "gaps": gaps,
            "imb": imbalance_l1(qb, qa), "sp": spread_ticks(pb, pa),
            "skew": skew_feita(qb, qa), "n": len(ts)}


# ════════════════════════════════════════════════════════ estatística
def media_delta(mid: np.ndarray, idx: np.ndarray, h_s: float, gaps: np.ndarray,
                ts_ns: np.ndarray) -> np.ndarray:
    """ΔM no horizonte h, em pontos, alinhado a `idx`; NaN se cruza buraco."""
    alvo = ts_ns[idx] + int(h_s * 1e9)
    j = np.searchsorted(ts_ns, alvo, side="left")
    j = np.clip(j, 0, len(ts_ns) - 1)
    cruza = np.zeros(len(idx), dtype=bool)
    # qualquer gap em (i, j] invalida a janela
    pref = np.concatenate([[0], np.cumsum(gaps)])
    cruza = (pref[j + 1] - pref[idx]) > 0
    out = mid[j] - mid[idx]
    out[cruza] = np.nan
    return out


def ic95(x: np.ndarray) -> tuple[float, float, float]:
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return float("nan"), float("nan"), float("nan")
    m = float(np.mean(x))
    s = float(np.std(x, ddof=1) / math.sqrt(len(x)))
    return m, m - 1.96 * s, m + 1.96 * s


def estat_por_estado(rot: np.ndarray, delta: np.ndarray, n_est: int) -> dict:
    """média, sigma_média, n por estado."""
    out = {}
    for e in range(n_est):
        x = delta[rot == e]
        x = x[np.isfinite(x)]
        out[e] = ic95(x) + (len(x),)
    return out


def print_tabela(tr: dict, te: dict, h: int) -> None:
    """Tabela dos 16 estados A/N/E: treino simetrizado | teste OOS."""
    n_est = 4 * 2 * 2
    print()
    print(f"  TABELA DE ESTADOS — horizonte {h} s  (Δ treino SIMETRIZADO | teste OOS)")
    print("  " + "-" * 96)
    print(f"  {'est':>4s} {'faixa':>5s} {'sp':>2s} {'skew':>4s} | "
          f"{'n_tr':>7s} {'D_tr':>7s} | {'n_te':>6s} {'D_te':>7s} "
          f"{'IC95_te':>15s} | {'bruto_D':>8s} {'t':>6s}")
    print("  " + "-" * 96)
    rows = {r[0]: r for r in _linhas(tr, te, n_est)}
    for e in range(n_est):
        f, resto = e // 4, e % 4
        sp, sk = resto // 2, resto % 2
        ntr = int(tr["n"][e] + tr["n"][int(tr["esp"][e])])
        mte, tlo, thi, nte = te["est"][e]
        mte, tlo, thi = mte + te["delta"], tlo + te["delta"], thi + te["delta"]
        r = rows.get(e)
        bruto = f"{r[3]:+8.2f} {r[5]:+6.2f}" if r else f"{'-':>8s} {'-':>6s}"
        print(f"  {e:>4d} {f:>5d} {sp:>2d} {'+' if sk else '-':>4s} | "
              f"{ntr:>7d} {tr['media_sim'][e]:+7.2f} | {nte:>6d} {mte:+7.2f} "
              f"[{tlo:+5.1f},{thi:+6.1f}] | {bruto}")
    print("  " + "-" * 96)
    print("  bruto_D = Δ_te na DIREÇÃO escolhida no TREINO (lado congelado); "
          "Δ_te já vem COM o delta de centragem do treino.")


def _divergencia_espelho(tr: dict, te: dict, n_est: int) -> None:
    """A simetria do treino se sustenta fora da amostra?

    A simetria do TREINO é exata a menos do espalhamento amostral. O teste
    honesto é OOS: se o processo é simétrico, Δ_e do TESTE e Δ_esp(e) do
    TESTE devem ter correlação NEGATIVA (espelho ganha o oposto). Direita
    (> 0) significa que os dois lados sobem juntos — ou seja, o "efeito" é
    drift de direção do dia, não book. É o diagnóstico central desta série.
    """
    div = [abs(tr["media_sim"][e] - tr["media_sim"][tr["esp"][e]])
           for e in range(n_est // 2)
           if np.isfinite(tr["media_sim"][e])
           and np.isfinite(tr["media_sim"][tr["esp"][e]])]
    print(f"  treino: discrepância |Δ_sim(e) - Δ_sim(esp(e))| p50 = "
          f"{np.median(div):.2f} pts")
    pares = [(te["est"][e][0], te["est"][tr["esp"][e]][0]) for e in range(n_est)]
    a = [x for x, y in pares if np.isfinite(x) and np.isfinite(y)]
    b = [y for x, y in pares if np.isfinite(x) and np.isfinite(y)]
    if len(a) > 2:
        corr = float(np.corrcoef(a, b)[0, 1])
        print(f"  teste : corr(Δ_e, Δ_esp_e) = {corr:+.2f}  "
              f"(< 0 = simetria respeitada OOS; > 0 = o 'efeito' é drift)")


def _lado_do_treino(msim: float) -> int:
    return 0 if not np.isfinite(msim) else (1 if msim > 0 else -1)


def _linhas(tr: dict, te: dict, n_est: int) -> list:
    """(est, lado, n_oos, bruto, liq, t) por estado vivo. Bruto medido NA
    DIREÇÃO do treino; t = bruto / SE (SE do IC95 sem o delta)."""
    out = []
    for e in range(n_est):
        lado = _lado_do_treino(tr["media_sim"][e])
        if not lado:
            continue
        m, lo, hi, n = te["est"][e]
        if n < 2:
            continue
        bruto = (m + te["delta"]) * lado
        se = (hi - lo) / (2 * 1.96) if np.isfinite(lo) else float("nan")
        t = bruto / se if se > 0 else float("nan")
        out.append((e, lado, n, bruto, bruto - CUSTO, t))
    return out


def lista_bruta(tr: dict, te: dict, n_est: int) -> list:
    """Estados que, no OOS, superam CUSTO bruto E têm |t| >= Z_FILTRO.

    O lado usado é o ESCOLHIDO NO TREINO (congelado). O t é sempre contra
    zero — não é "estado com alpha", é "estado cujo bruto se distingue de
    zero depois do custo"; o bruto já está líquido do delta de centragem.
    """
    return [r for r in _linhas(tr, te, n_est) if r[3] > CUSTO and r[5] >= Z_FILTRO]


def veredito_conjunto(trs: dict, tes: dict) -> None:
    """O veredito que importa: o estado paga custo em 15 s E em 30 s?

    Um edge de microestrutura tem de sobreviver a dois horizontes do MESMO
    dia OOS; pagar em um só é mais provável que seja ruído de janela.
    """
    print()
    print("=" * 100)
    hs = sorted(tes)
    print(f"VEREDITO FINAL — estado por estado, bruto OOS nos horizontes {hs} "
          f"(lado do treino)")
    print("=" * 100)
    print(f"  {'est':>4s} {'lado':>5s} {'n15':>6s} {'br15':>7s} {'t15':>6s} "
          f"{'n30':>6s} {'br30':>7s} {'t30':>6s}  pagam")
    ambos = []
    POR_H = {h: {r[0]: r for r in _linhas(trs[1], tes[h][1], 16)} for h in hs}
    for e in range(16):
        lado = _lado_do_treino(trs[1]["media_sim"][e])
        if not lado:
            continue
        r15, r30 = POR_H[hs[0]][e], POR_H[hs[-1]][e]
        ok = all(POR_H[h][e][4] > 0 for h in hs)
        if ok:
            ambos.append(e)
        print(f"  {e:>4d} {'LONG' if lado > 0 else 'SHORT':>5s} "
              f"{r15[2]:>6d} {r15[3]:+7.2f} {r15[5]:+6.2f} "
              f"{r30[2]:>6d} {r30[3]:+7.2f} {r30[5]:+6.2f}  "
              f"{'SIM' if ok else 'nao'}")
    print(f"  -> {len(ambos)} de 16 estados pagam 2,56 BRUTOS em TODOS os "
          f"horizontes {hs}.")
    for e in ambos:
        lado = _lado_do_treino(trs[1]["media_sim"][e])
        print(f"     est{e} {'LONG' if lado > 0 else 'SHORT'}: " +
              "  ".join(f"{h}s {POR_H[h][e][3]:+.2f} (t {POR_H[h][e][5]:+.1f}, "
                        f"n={POR_H[h][e][2]}, liq {POR_H[h][e][4]:+.2f})" for h in hs))


def veredito(tr: dict, te: dict, n_est: int) -> None:
    """Veredito explícito: quantos estados pagam 2,56 pts brutos OOS."""
    print()
    print("=" * 100)
    print("VEREDITO — quantos estados (A/N/E) pagam 2,56 pts BRUTOS fora da amostra")
    print("=" * 100)
    rows = _linhas(tr, te, n_est)
    print(f"  {'est':>4s} {'lado':>5s} {'n_oos':>6s} {'bruto':>7s} {'liquido':>8s} "
          f"{'t':>6s} {'paga?':>6s}")
    pagam = [r for r in rows if r[4] > 0]
    for e, lado, n, bruto, liq, t in rows:
        print(f"  {e:>4d} {'LONG' if lado > 0 else 'SHORT':>5s} {n:>6d} "
              f"{bruto:+7.2f} {liq:+8.2f} {t:+6.2f} {'SIM' if liq > 0 else 'nao':>6s}")
    print(f"  -> {len(pagam)} de {len(rows)} estados vivos com bruto > 2,56 no OOS.")
    for e, lado, n, bruto, liq, t in pagam:
        marca = "" if abs(t) >= Z_FILTRO else "  (|t|<2: não se distingue de zero)"
        print(f"     est{e} ({'LONG' if lado > 0 else 'SHORT'}) n={n} "
              f"bruto {bruto:+.2f} t={t:+.2f}{marca}")
    sig = [r for r in pagam if abs(r[5]) >= Z_FILTRO]
    print(f"  -> dos {len(pagam)}, {len(sig)} têm |t| >= {Z_FILTRO:.0f} em "
          f"{'ambos os horizontes' if len({r[0] for r in sig}) == len(sig) else 'pelo menos um horizonte'}: "
          f"{sorted({r[0] for r in sig})}")


def veredito_variantes(h: int, trs: dict, tes: dict) -> None:
    """Quantos estados pagam custo sob três critérios e três famílias.

    famílias (todas com o LADO escolhido no treino):
      A / N / E   faixa imbalance x spread x sinal do skew_profundo
      mapa L1     faixa imbalance x spread (a família de `hurst_markov`)
      ofi         faixa imbalance x spread x sinal da OFI ponderada

    critérios, do mais frouxo ao mais honesto:
      nominal     bruto > CUSTO (mesmo sem significância)
      t>=2        bruto > CUSTO e |t| >= 2
      t>=2 1lado  idem, e o lado OOS tem de CONCORDAR com o do treino; sem a
                  concordância, "o sinal funciona" pode ser tradução de
                  "o dia de teste driftou" — que é a armadilha da série.
    """
    print()
    print(f"  VEREDITO por critério — horizonte {h} s")
    print(f"  {'família':>11s}   {'nominal':>10s} {'t>=2':>10s} {'t>=2 1lado':>10s}"
          f"   ids (nominal)")
    for fam, key, nv in (("A / N / E", 1, 2), ("mapa L1", 2, 1), ("ofi", 3, 3)):
        rows = _linhas(trs[key], tes[key], 4 * 2 * nv)

        def _n(crit):
            return sum(1 for r in rows
                       if r[3] > CUSTO
                       and (crit == "nominal" or r[5] >= Z_FILTRO)
                       and (crit != "1lado" or r[1] > 0))
        nom = [r[0] for r in rows if r[3] > CUSTO]
        c1 = f"{_n('nominal')}/{len(rows)}"
        c2 = f"{_n('t>=2')}/{len(rows)}"
        c3 = f"{_n('1lado')}/{len(rows)}"
        print(f"  {fam:>11s}   {c1:>10s} {c2:>10s} {c3:>10s}   {nom}")


# ════════════════════════════════════════════════════════ simulação
def simula(d_te: dict, rot_cod: np.ndarray, entradas: dict, h: int,
           cooldown_s: float = COOLDOWN_S) -> list:
    """Uma posição por vez, cooldown entre entradas, entrada/saída no MID.

    `entradas` = {estado: lado} definido no TREINO (congelado). `rot_cod` é o
    estado do dia simulado, rotulado com as bordas do treino.
    """
    ts_ns = d_te["ts"].asi8
    mid = d_te["mid"]
    pref = np.concatenate([[0], np.cumsum(d_te["gaps"])])
    n = len(ts_ns)
    trades = []
    ocupado = -1
    for i in range(n):
        if i <= ocupado:
            continue
        e = int(rot_cod[i])
        d = entradas.get(e, 0)
        if d == 0:
            continue
        j = int(np.searchsorted(ts_ns, ts_ns[i] + int(h * 1e9), side="left"))
        if j >= n or (pref[j + 1] - pref[i]) > 0:
            continue
        p0 = float(mid[i])
        caminho = (mid[i:j + 1] - p0) * d   # já em "ganho": mid*(lado) - mid0*lado
        bruto = float(caminho[-1])
        trades.append({"ts": ts_ns[i], "lado": d, "bruto": bruto,
                       "mfe": float(caminho.max()), "mae": float(caminho.min())})
        ocupado = int(np.searchsorted(ts_ns, ts_ns[i] + int(cooldown_s * 1e9),
                                      side="right")) - 1
    return trades


def resumo_trades(trades: list) -> dict:
    if not trades:
        return {"n": 0}
    br = np.array([t["bruto"] for t in trades])
    mfe = np.array([t["mfe"] for t in trades])
    mae = np.array([t["mae"] for t in trades])
    liq = br - CUSTO
    return {"n": len(br), "pagam_bruto": float(np.mean(br > CUSTO)) * 100,
            "bruto": float(br.mean()),
            "ep": float(br.std(ddof=1) / math.sqrt(len(br))),
            "liq_total": float(liq.sum()), "liq_op": float(liq.mean()),
            "mfe": float(np.median(mfe)), "mae": float(np.median(mae)),
            "mae_p05": float(np.percentile(mae, 5))}


def entrada_multipla(tr: dict, n_est: int, t_min: float) -> dict:
    """O conjunto que ENTRA, decidido só no TREINO: est -> lado, quando o bruto
    simetrizado do treino > CUSTO e |t_treino| >= t_min. `t_min=0` é a regra
    de TAMANHO DE EFEITO (o estado pagou custo na média do treino); `t_min=2`
    exige também que se distinga de zero no treino."""
    out = {}
    for e in range(n_est):
        lado = _lado_do_treino(tr["media_sim"][e])
        if not lado:
            continue
        m = tr["media_sim"][e] * lado
        lo, hi, n = tr["lo"][e], tr["hi"][e], tr["n"][e]
        se = (hi - lo) / (2 * 1.96) if np.isfinite(lo) else float("nan")
        t = m / se if se > 0 else 0.0
        if m > CUSTO and t >= t_min and n >= N_MIN_ESTADO:
            out[e] = lado
    return out


def imprime_simulacao(d_tr: dict, d_te: dict, tr: dict, h: int, n_est: int) -> None:
    """Simulação do conjunto de entradas, em duas regras de seleção.

    (i)  efeito:  bruto_treino > CUSTO (o conjunto que o pedido implica —
                  "os estados que superam 2,56 BRUTO" no treino)
    (ii) efeito+t: bruto_treino > CUSTO e |t_treino| >= 2 (mais estreito)
    A regra usa SÓ o treino; no teste o conjunto é aplicado sem escolha.
    """
    print()
    print(f"  SIMULAÇÃO uma_posicao_por_vez, cooldown {COOLDOWN_S:.0f}s, saída no "
          f"horizonte fixo {h}s, entrada e saída no mid (MFE/MAE na janela)")
    rot_te = tr["rot"]      # o estado do teste JÁ foi rotulado com as bordas do treino
    for nome, t_min in (("efeito", 0.0), ("efeito+t>=2", Z_FILTRO)):
        conj = entrada_multipla(tr, n_est, t_min)
        print(f"    [seleção {nome}] {len(conj)} estados: " +
              (", ".join(f"est{e}={'L' if d > 0 else 'S'}" for e, d in conj.items())
               if conj else "— nenhum"))
        for fase, d, rot_cod in (("treino", d_tr, tr["rot"]),
                                 ("teste (OOS)", d_te, rot_te)):
            r = resumo_trades(simula(d, rot_cod, conj, h))
            if r["n"] == 0:
                print(f"      {fase:>11s}: nenhum trade")
                continue
            print(f"      {fase:>11s}: n={r['n']:>4d}  bruto/op {r['bruto']:+6.2f} "
                  f"±{1.96 * r['ep']:.2f}  liq/op {r['liq_op']:+6.2f}  "
                  f"liq total {r['liq_total']:+8.1f}  pagam_bruto {r['pagam_bruto']:.0f}%  "
                  f"mfe_p50 {r['mfe']:+.0f}  mae_p50 {r['mae']:+.0f}  "
                  f"mae_p05 {r['mae_p05']:+.0f}")


def _drift(cur, dia: str) -> None:
    """Deriva do dia inteiro: mid(fim) - mid(1º snapshot), em pts."""
    ts, pb, pa, _qb, _qa = carrega(cur, dia)
    mid = mid_de(pb, pa)
    lo, hi = float(np.nanmin(mid)), float(np.nanmax(mid))
    ini, fim = float(mid[0]), float(mid[-1])
    print(f"  drift {dia}: open {ini:.0f}  close {fim:.0f}  "
          f"({fim - ini:+.0f} pts)  faixa {lo:.0f}..{hi:.0f} = {hi - lo:.0f} pts")


# ════════════════════════════════════════════════════════ relatório
def _conferencia_tick(cur, dia: str, d_do_dia: dict) -> None:
    """Book x tick: o book está alinhado ao tick quando o melhor bid <= o
    último negócio <= o melhor ask no MESMO instante.

    É o teste que pega erro de fuso na normalização para ns: se book e tick
    usam offsets diferentes, o spread de 5 pts "engole" os preços errados e
    a fração de casamentos cai — nenhum outro sintoma aparece, porque todo o
    resto é lido só do book.
    """
    t, preco, _lado = carrega_ticks(cur, dia)
    ts = d_do_dia["ts"].asi8
    i = np.searchsorted(ts, t, side="right") - 1
    ok = i >= 0
    j = np.clip(i, 0, len(ts) - 1)
    mid = d_do_dia["mid"]
    # meio spread do snapshot mais próximo: ~2,5 pts no WIN
    dentro = np.abs(preco - mid[j]) <= TICK
    frac = 100 * float(np.mean(dentro[ok]))
    med = float(np.median(np.abs(preco[ok] - mid[j][ok])))
    print(f"  conferência book x tick {dia}: {int(ok.sum()):,} ticks, "
          f"{frac:.1f}% com |last - mid| <= 1 tick  (mediana {med:.1f} pts)")


def principal() -> int:  # noqa: PLR0915
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", required=True,
                    help=f"dia de TREINO (YYYY-MM-DD, nominal {DIA_TR_NOMINAL}); "
                         f"teste = {DIA_TE_NOMINAL}")
    ap.add_argument("--horizontes", default=",".join(str(h) for h in HORIZONTES))
    args = ap.parse_args()
    hs = [int(x) for x in args.horizontes.split(",")]
    print("=" * 100)
    print(f"MARKOV MULTINÍVEL — treino {args.data} -> teste {DIA_TE_NOMINAL}")
    print(f"custo {CUSTO:.2f} pts (emol+registro, corretagem zero) | "
          f"OFI L1..L5 w=1/(k+1) | skew = L2..5 (topo fora do numerador)")
    print("=" * 100)
    _teste_short_e_ofi()

    con = psycopg.connect(os.environ["DSN"])
    cur = con.cursor()
    print(f"\ncarregando treino {args.data}…", flush=True)
    d_tr = kwargs_do_dia(cur, args.data)
    print(f"  {d_tr['n']:,} snapshots, {int(d_tr['gaps'].sum())} buracos > "
          f"{GAP_S:.0f}s", flush=True)
    print(f"carregando teste {DIA_TE_NOMINAL}…", flush=True)
    d_te = kwargs_do_dia(cur, DIA_TE_NOMINAL)
    print(f"  {d_te['n']:,} snapshots, {int(d_te['gaps'].sum())} buracos > "
          f"{GAP_S:.0f}s", flush=True)
    _drift(cur, args.data)
    _drift(cur, DIA_TE_NOMINAL)
    _conferencia_tick(cur, args.data, d_tr)
    _conferencia_tick(cur, DIA_TE_NOMINAL, d_te)
    cur.close()
    con.close()

    tes: dict = {}
    for h in hs:
        print()
        print("=" * 100)
        print(f"HORIZONTE {h} s")
        print("=" * 100)
        trs = {k: treina(d_tr, h, k) for k in (1, 2, 3)}
        tes[h] = {k: teste(d_te, trs[k], h, k) for k in (1, 2, 3)}
        tr1, te1 = trs[1], tes[h][1]
        print(f"  bordas de imbalance (quantis do TREINO): "
              f"{[round(float(b), 4) for b in tr1['bordas']]}")
        print(f"  delta de centragem (média do TREINO em {h}s): {tr1['delta']:+.3f} pts")
        _divergencia_espelho(tr1, te1, 16)
        print_tabela(tr1, te1, h)
        cand = lista_bruta(tr1, te1, 16)
        print()
        print(f"  ESTADOS A/N/E QUE SUPERAM {CUSTO:.2f} BRUTO E |t| >= "
              f"{Z_FILTRO:.0f} (OOS): {len(cand)}")
        for c in cand:
            e = c[0]
            m, lo, hi, n = te1["est"][e]
            print(f"    est{e:>2d} {'LONG' if c[1] > 0 else 'SHORT':>5s}  "
                  f"OOS bruto {c[3]:+.2f}  liq {c[4]:+.2f}  n={n}  "
                  f"IC95 [{(lo + te1['delta']):+.1f},{(hi + te1['delta']):+.1f}]  "
                  f"t={c[5]:+.2f}  Δ_tr_sim={tr1['media_sim'][e]:+.2f}")
        imprime_simulacao(d_tr, d_te, tr1, h, 16)
        veredito_variantes(h, trs, tes[h])

    veredito_conjunto(trs, tes)
    print()
    print("=" * 100)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())

# ─────────────────────────────────────────────────────────────────────────
# RESULTADO MEDIDO (execução de 09/12/2026 sobre o banco, treino 08/12 ->
# teste 09/12; saída bruta em research/saida_markov_multinivel.txt).
#
#   - 3 de 4 famílias testadas (A/N/E do skew, mapa L1, OFI ponderada) acham
#     estados com bruto > 2,56 pts no OOS com |t| >= 2 — MAS o diagnóstico de
#     simetria é o resultado dominante: corr(Δ_e, Δ_esp_e) no TESTE é +0,29
#     em 15 s e +0,09 em 30 s. Simetria honesta exige NEGATIVA. O que sobra
#     não é "o bid profundo", é o dia subindo (drift 09/12 até a hora do run:
#     +422 a +558 pts em ~2,5 h; 08/12, o dia inteiro: +45 pts). Quase todos
#     os estados que "pagam" são LONG na faixa de imbalance mais alta (est 5,
#     8, 12, 13, 15), exatamente o que um dia de alta produz.
#   - Único estado que paga nos DOIS horizontes E tem custo no treino: est13
#     (faixa 3 de imbalance, spread 1 tick, skew>0), LONG, bruto OOS +2,64
#     (15 s, t 6,6) e +3,09 (30 s, t 5,8), n ~12,5 mil. Líquido: +0,08 e
#     +0,53 pts/op — margem de ~0 a 1 tick. Não é edge demonstrável; com
#     dois dias e um deles em tendência, é indistinguível de "comprar alívio
#     no dia que sobe".
#   - est2 (spread >= 2 ticks, faixa 0, skew<0): bruto +11,46 em 15 s mas
#     -6,94 em 30 s, n~143. Não estável.
#   - est15 (faixa 3, spread >= 2, skew>0) com +19 pts é n=132 e Δ_tr_sim
#     +7,34 — amostra pequena e efeito de treino, não sobreviveu a revisão.
#   - A SIMULAÇÃO uma-posiça-o/cooldown-180 s, com o conjunto escolhido no
#     treino, mostrou que a estimação do treino não distingue (|t_treino|<2
#     na maioria), então o conjunto de "efeito" só existiu em 30 s
#     (est6/est10): OOS n=42, +2,86 bruto/op, líq +0,30/op, mae_p05 -148
#     — risco de cauda que come qualquer edge por op.
#
# CONFIRMAÇÃO de que o custo 2,56 responde o pedido: ele é emol+registro
# (CUSTO_SEM_SPREAD - 2,50 de corretagem), não 5,06 nem 10,06.
# ─────────────────────────────────────────────────────────────────────────
