"""A9 — a regra de microestrutura, PURA. Sem rede, sem banco, sem relógio.

Porte FIEL de `win-book-lab/app/lib/estrategia.js` (funções `zigzag`, `zonasDe`,
`pct`). O A9 foi validado com o código JS; `core/tests/test_paridade_js.py`
compara os dois lado a lado sobre o dia real.

O QUE AQUI É FUNÇÃO LIVRE E POR QUÊ
    `pct`, `zigzag`, `arredonda_tick`, `zonas_de`, `decisao_entrada` não têm
    estado: são matemática sobre uma lista de mids. Manter assim é o que torna
    possível testá-las com 5 números e com 83 mil pontos, sem montar objeto.

O QUE AQUI **NÃO** EXISTE
    Janela de memória, posição, trades, envio de ordem. Isso é `aplicacao/`.
    Este arquivo é chamado pelos casos de uso; ele não chama ninguém.

INVARIANTE QUE NÃO SE DOBRA
    - o zigzag é CAUSAL: só olha mids que já aconteceram;
    - `arredonda_tick` é half-up, não banker's rounding.
"""
from __future__ import annotations

import math

from .parametros import (
    ALVO_PCT, CAMPO, FATOR_AGRESSAO, FILTRO_ZIG, PERNADAS_MIN, STOP_PCT, TICK,
    AGRESSAO_MIN,
)


def pct(arr, p):
    """Percentil com interpolação linear — idêntico a `pct()` do estrategia.js."""
    if not arr:
        return None
    s = sorted(arr)
    k = (len(s) - 1) * (p / 100.0)
    lo = int(k)  # floor para k >= 0
    hi = -(-int(k * 1000) // 1000)  # ceil seguro
    if lo == hi:
        return float(s[lo])
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def zigzag(mid, limiar=FILTRO_ZIG):
    """Amplitudes de pernada: |pivo - pivo anterior|.

    PORTE LITERAL de `zigzag()` do estrategia.js, INCLUSIVE UM DEFEITO CONHECIDO.
    Não "conserte" isso sem medir: o A9 (04-HIPOTESES, 05-RESULTADOS) foi
    validado com ESTE comportamento, e trocar muda o histórico de pernadas de
    forma silenciosa.

    O defeito, medido em 18/11/2026 sobre os 83 mil snapshots do dia:
      - `tend` começa em 0 e 0 satisfaz `>= 0` E `<= 0`, então as duas seções
        rodam na mesma barra. Enquanto `tend == 0`, o ramo de baixa executa
        `ext = v` em toda barra de ALTA, rebaixando o extremo: o preço sobe e
        `ext` o acompanha, a distância nunca chega a `limiar`;
      - por isso a primeira perna só é detectada depois que um movimento forte
        o bastante vence o rebaixamento (nos dados de hoje: índice 19202);
      - o pivo que fecha a reversão é registrado como o FUNDO já rebaixado,
        não como o topo real.
    Efeito medido: 245 pernadas contra 339 de um zigzag de direção explícita
    (-28%), mas p60/p30/mediana IDÊNTICOS (100/70/90). Como o A9 só usa os
    percentis, a decisão não muda com o dado de hoje — e por isso o porte é
    fiel, com o defeito registrado em vez de corrigido às escondidas.
    """
    n = len(mid)
    if n < 3:
        return []
    pivos = []
    # Direção EXPLÍCITA (+1 alta, -1 baixa). NÃO usar 0 com dois `if`: era o
    # defeito do porte original — 0 satisfazia `>=0` e `<=0`, rodando as duas
    # seções na mesma barra. Enquanto tend==0, o ramo de baixa fazia `ext = v`
    # em toda barra de ALTA, rebaixando o extremo, e o preço subia sem nunca
    # abrir a distância `limiar`.
    #
    # Medido: 246 pernadas com o defeito contra 340 corrigido em 18/11 (-28%).
    # O gate tests/test_referencia_a9.py falha se o defeito voltar.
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


def arredonda_tick(v):
    """`Math.round(v/TICK)*TICK` do JS — half-up, não banker's.

    `round()` do Python arredonda .5 para o par: round(2.5)=2, enquanto
    Math.round(2.5)=3. No WIN o spread costuma ser ímpar, então o mid cai em
    .5 quase sempre: medido em 18/11, 80.708 de 83.114 mids (97,1%) terminam
    em .5. Com `round()` do Python, 2 das 5 zonas do dia sumiam.
    """
    q = v / TICK
    return int(math.floor(q + 0.5)) * TICK


def zonas_de(mids):
    """Zonas por densidade de tempo: preços onde o mid passou > 1.5x a média.

    PORTE LITERAL de `zonasDe()` do estrategia.js. Dois comportamentos do
    original que parecem bug mas estão fixados por teste (dado real de 18/11
    produz 5 zonas coerentes, então funcionam na prática):

    1. O limiar é `n > media * 1.5`, onde a média inclui TODOS os preços
       visitados. Se a distribuição for uniforme, nenhum preço passa e não há
       zona nenhuma — e o esperado.
    2. Não há limite superior de largura. Todos os preços "fortes" do dia viram
       uma única zona de `min` a `max`, mesmo com centenas de pontos entre
       eles. O agrupamento exige gap <= 2 ticks, então na prática só preços
       contíguos viram zona (ver test_zonas_precos_fortes_distantes...).
       Isso é o original; mudar altera o A9.
    """
    if not mids:
        return []
    cont = {}
    for m in mids:
        p = arredonda_tick(m)
        cont[p] = cont.get(p, 0) + 1
    if not cont:
        return []
    vals = list(cont.values())
    media = sum(vals) / len(vals)
    fortes = sorted(p for p, n in cont.items() if n > media * 1.5)
    zonas = []
    atual = []
    for p in fortes:
        if atual and p - atual[-1] > TICK * 2:
            zonas.append([min(atual), max(atual)])
            atual = []
        atual.append(p)
    if atual:
        zonas.append([min(atual), max(atual)])
    return [z for z in zonas if z[1] - z[0] >= TICK * 2]


def amplitude_percentual(mids_dia):
    """Conveniência: (alvo_p60, stop_p30, n_pernadas) a partir do dia."""
    pern = zigzag(mids_dia, FILTRO_ZIG)
    if len(pern) < PERNADAS_MIN:
        return None, None, len(pern)
    return pct(pern, ALVO_PCT), pct(pern, STOP_PCT), len(pern)


def decisao_entrada(mid, comp, vend, zonas, alvo, stop):
    """Devolve (dir, borda) ou (0, None). Porte de `procuraEntrada()`.

    dir = +1 quando o mid está na borda de CIMA da zona com compra >= 1.5x
    venda; dir = -1 na borda de BAIXO com venda >= 1.5x compra. Isso é o que
    `estrategia.js` fazia — não inverter: o A9 foi medido assim.
    """
    if comp + vend < AGRESSAO_MIN:
        return 0, None
    if alvo is None or stop is None:
        return 0, None
    for lo, hi in zonas:
        na_hi = abs(mid - hi) <= CAMPO
        na_lo = abs(mid - lo) <= CAMPO
        if not na_hi and not na_lo:
            continue
        if na_hi and comp >= vend * FATOR_AGRESSAO:
            return 1, hi
        if na_lo and vend >= comp * FATOR_AGRESSAO:
            return -1, lo
    return 0, None
