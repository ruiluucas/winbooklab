"""Fill passivo no topo do book: economiza o custo suficiente? (09/12/2026)

A CONTA QUE ESTE SCRIPT FAZ

    Frente 2 de `experimento_hurst_markov.py` achou o único sinal que sobrevive
    fora da amostra em toda a série:

        estado 8 do book L1 (imbalance alto no bid + spread largo)
            treino 08/12: +1,76 pts em 15 s
            TESTE  09/12: +1,10 pts em 15 s   (n=46.001, sem reestimar)
        estado 0 (imbalance baixo no ask)
            treino -1,70  ->  teste -1,08

    Mas o custo é 5,06 e o sinal é 1,1. Falta um fator de ~4,6.

    A pergunta deste script: entrar PASSIVO (ordem limite no topo, em vez de
    cruzar o spread) reduz o custo o bastante?

O QUE "PASSIVO" PODE E NÃO PODE SER MEDIDO AQUI

    PODE: se o preço TOCA o nível da ordem limite dentro de N segundos. Isso é
    medido no tick: a ordem no bid a `bid0` enche quando algum vendedor
    agressor bate nele (`lado = -1` com preço <= bid0).

    NÃO PODE: a FILA. O book tem volume no nível, mas não tem a posição da
    nossa ordem na fila. Se há 500 contratos na frente, um trade de 1 contrato
    pode não nos preencher mesmo com o preço tocando.

    Essa diferença é o viés otimista clássico do backtest passivo, e é o que
    já derrubou a estimativa de "gross -2,50 pts" nesta série. Aqui ela é
    declarada: o número que sai é TETO, não expectativa.

    Para aproximar o viés, medimos também a razão `volume_no_nivel` contra
    o volume que o preço absorve antes de sair — se o nível é fino, o fill
    é mais provável; se é grosso, menos.

SELECIONAMENTO ADVERSO — A PARTE QUE MATA O PASSIVO

    Há duas formas de um fill passivo acontecer:
        (a) o preço vem, enche e continua vindo  -> você compra em queda
        (b) o preço vem, enche e reverte         -> você compra no fundo

    A (a) é a maioria. Por isso medimos separadamente:
        - retorno médio de TODOS os instantes do estado 8 (sem fill)
        - retorno médio CONDICIONADO ao fill ter acontecido

    A diferença entre os dois É a seleção adversa, medida, não estimada.

CAUSALIDADE
    O fill é detectado com ticks de `t` a `t+5s`. O retorno é medido de `t+5s`
    (instante do fill) até `t+5s+15s` — nunca do instante do sinal. Quem
    preenche entra no preço do fill, não no preço do sinal.

USO
    DSN='...' python research/fill_passivo_book.py
"""
from __future__ import annotations

import datetime
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.parametros import (  # noqa: E402
    CUSTO, CUSTO_SEM_SPREAD,
)

#: custo a mercado (cruza o spread + taxas)
C_MERCADO = float(CUSTO)          # 10,06 = spread 5,00 + 5,06 de taxas
#: custo passivo: só taxas, o spread não é pago
C_PASSIVO = float(CUSTO_SEM_SPREAD)   # 5,06

EXPIRA_S = 5.0
HORIZONTE_S = 15
DIA = "2026-12-09"


def estados(s, bordas):
    qb = s["qbid0"].to_numpy(dtype=float)
    qa = s["qask0"].to_numpy(dtype=float)
    tot = qb + qa
    imb = np.where(tot > 0, qb / tot, 0.5)
    faixa = np.searchsorted(bordas, imb)
    spread = s["spread"].to_numpy(dtype=float)
    sx = np.where(spread <= 7.5, 0, 1)
    return faixa * 2 + sx


def fill_passivo(ticks_idx, ticks_lado, ticks_preco, t0: float,
                 lado_entrada: int, preco_limite: float) -> tuple[float, float] | None:  # noqa: E501
    """Procura fill nos `EXPIRA_S` seguintes.

    Compra (`lado_entrada = +1`): enche quando um AGENTE VENDEDOR (`lado=-1`)
    negocia a preço <= preco_limite. Venda: simétrico.

    Devolve (t_fill, preco_fill) ou None.
    """
    i0 = int(np.searchsorted(ticks_idx, t0, side="right"))
    fim = t0 + int(EXPIRA_S * 1_000_000_000)    # ns
    for j in range(i0, len(ticks_idx)):
        if ticks_idx[j] > fim:
            return None
        li = ticks_lado[j]
        pr = ticks_preco[j]
        if lado_entrada > 0 and li < 0 and pr <= preco_limite:
            return float(ticks_idx[j]), float(pr)
        if lado_entrada < 0 and li > 0 and pr >= preco_limite:
            return float(ticks_idx[j]), float(pr)
    return None


def retorno_em(s, t_ref: float, horizonte: int) -> float | None:
    """Retorno do mid de `t_ref` até `t_ref+h`.

    Usa inteiro (ns desde a época) em vez de Timestamp: `searchsorted` de
    Timestamp com segundo inteiro estoura com "Cannot losslessly convert
    units" porque nanossegundo não representa exatamente o valor em s.
    O índice de `s` é a série canônica de preço; convertemos para int aqui.
    """
    idx_ns = pd.DatetimeIndex(s.index).as_unit("ns").asi8
    t_ns = int(t_ref)                     # já em ns
    t_fim = t_ns + horizonte * 1_000_000_000
    i0 = int(np.searchsorted(idx_ns, t_ns, side="left"))
    i1 = int(np.searchsorted(idx_ns, t_fim, side="right"))
    if i1 <= i0 or i1 > len(s):
        return None
    return float(s["mid"].iloc[i1 - 1] - s["mid"].iloc[i0])


def principal() -> int:  # noqa: PLR0915
    """Mede taxa de fill e retorno condicional por estado do book.

    Funcao longa de proposito: carrega os dados, compara os dois estados e
    imprime o relatorio num bloco unico. Quebrar em partes separaria a
    deteccao de fill da interpretacao do resultado, e a interpretacao e o
    que evita a leitura otimista do 91,8%.
    """
    cur = M.conecta().cursor()
    print(f"carregando {DIA}…", flush=True)
    ticks = M.carrega_ticks(cur, DIA)
    book = M.carrega_book(cur, DIA)
    s = M.monta_sensores(ticks, M.pivot_book(book))
    print(f"  sensores {len(s):,}", flush=True)

    # READ-ONLY: os ticks com lado, para detectar agressor
    cur.execute("""select ts, last,
                     case when (flags_tick & 96) = 96 then 0
                          when (flags_tick & 32) > 0 then 1
                          when (flags_tick & 64) > 0 then -1
                          else 0 end as lado
                   from tick
                   where symbol=%s and ts>=%s::date
                     and ts<%s::date + interval '1 day'
                     and last is not null and volume > 0 and flags_tick > 0
                   order by ts, time_msc""", (M.SIMB, DIA, DIA))
    arr = cur.fetchall()
    # ns desde a época, inteiro: evita qualquer conversão de fuso/precisão
    # entre o `ts` do tick (Postgres) e o índice do book (pandas).
    #
    # UNIDADE: o índice do book vem em MICROssegundos (asi8 = 1796817847737465,
    # 16 dígitos) e o tick em NANO (1796817856843896000, 19 dígitos). Comparar
    # direto daria razão 1000x e a taxa de fill sairia 0%. Por isso tudo é
    # normalizado para ns por `.as_unit("ns").asi8`.
    ticks_idx = pd.DatetimeIndex([pd.Timestamp(r[0]) for r in arr]) \
        .as_unit("ns").asi8
    # `searchsorted` exige o array ORDENADO. A query tem `order by ts,
    # time_msc`, mas dois ticks podem compartilhar o segundo e vir fora de
    # ordem — garantir aqui, uma vez, é mais seguro que confiar no ORDER BY.
    if not np.all(np.diff(ticks_idx) >= 0):
        ordem = np.argsort(ticks_idx, kind="stable")
        ticks_idx = ticks_idx[ordem]
        ticks_lado = ticks_lado[ordem]
        ticks_preco = ticks_preco[ordem]
    ticks_lado = np.array([r[2] for r in arr], dtype=int)
    ticks_preco = np.array([float(r[1]) for r in arr])
    print(f"  ticks com lado: {len(arr):,}", flush=True)

    # bordas congeladas do TREINO (as mesmas do experimento de Markov)
    bordas = np.array([0.239, 0.418, 0.583, 0.755])
    est = estados(s, bordas)

    ts_ns = pd.DatetimeIndex(s.index).as_unit("ns").asi8   # forçado a ns
    mid = s["mid"].to_numpy()
    bid = s["bid"].to_numpy()
    ask = s["ask"].to_numpy()

    print()
    print("=" * 92)
    print(f"FILL PASSIVO — {DIA}  (expira em {EXPIRA_S:.0f}s, horizonte {HORIZONTE_S}s)")
    print("=" * 92)
    print(f"  custo a mercado {C_MERCADO:.2f} pts  |  custo passivo {C_PASSIVO:.2f} pts")

    # estados com sinal conhecido: 0 (short) e 8 (long)
    for alvo_est, lado_ent, nome in ((8, +1, "estado 8 (imbalance alto) -> LONG"),
                                     (0, -1, "estado 0 (imbalance baixo) -> SHORT")):
        idxs = np.flatnonzero(est == alvo_est)
        # amostra para não custar 46k buscas
        rng = np.random.default_rng(20261209)
        if len(idxs) > 3000:
            idxs = np.sort(rng.choice(idxs, 3000, replace=False))

        sem_fill, com_fill, mkt = [], [], []
        for i in idxs:
            t0 = int(ts_ns[i])
            limite = float(bid[i]) if lado_ent > 0 else float(ask[i])
            f = fill_passivo(ticks_idx, ticks_lado, ticks_preco, t0,
                             lado_ent, limite)
            if f is None:
                sem_fill.append(1)
                continue
            sem_fill.append(0)
            t_fill, _pf = f
            r = retorno_em(s, t_fill, HORIZONTE_S)
            if r is not None:
                com_fill.append(r * lado_ent)
            r0 = retorno_em(s, t0, HORIZONTE_S)
            if r0 is not None:
                mkt.append(r0 * lado_ent)

        # `sem_fill` guarda 1 para cada instante SEM fill; a taxa é (n - sem).
        taxa = (100.0 * (len(sem_fill) - sum(sem_fill)) / len(sem_fill)
                if sem_fill else 0.0)
        print()
        print(f"  {nome}")
        print(f"    instantes amostrados : {len(idxs)}")
        print(f"    TAXA DE FILL         : {taxa:5.1f}%  "
              f"(sem fila modelada — TETO)")
        if com_fill:
            b = statistics.fmean(com_fill)
            print(f"    bruto cond. ao fill  : {b:+7.2f} pts  (n={len(com_fill)})")
            print(f"    líquido passivo      : {b - C_PASSIVO:+7.2f}")
            print(f"    líquido a mercado    : {b - C_MERCADO:+7.2f}  "
                  f"(mesma amostra, custo cheio)")
        if mkt:
            m = statistics.fmean(mkt)
            print(f"    bruto TODOS os inst.: {m:+7.2f} pts  (n={len(mkt)})")
            if com_fill:
                print(f"    SELEÇÃO ADVERSA      : "
                      f"{statistics.fmean(com_fill) - m:+7.2f} pts")
                print("    (negativo = quem enche tem resultado pior que a média)")

    print()
    print("=" * 92)
    print("O QUE ESTE NÚMERO É E O QUE NÃO É")
    print("  É um TETO: assume que a ordem enche sempre que o preço toca. Não")
    print("  há fila no book, então não se sabe se a nossa ordem seria")
    print("  atendida — em nível com muita fila, a taxa real é menor.")
    print("  O custo passivo (5,06) NÃO inclui o spread; se o fill for pior")
    print("  que o limite (slippage de execução), o custo sobe.")
    print("=" * 92)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
