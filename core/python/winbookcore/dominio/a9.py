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
    EMA_INCLINACAO_JANELA_S, EMA_MEIA_VIDA_S, EXIGIR_MID_INSTANTANEO,
    EXIGIR_NIVEL_VP, FILTRO_DIRECIONAL, FILTRO_INSTANTANEO,
    JANELA_INSTANTANEA_S, TOLERANCIA_NIVEL_VP,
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

    O DEFEITO DO JS NÃO ESTÁ MAIS AQUI (corrigido 04/12/2026 — auditoria).

        O QUE A DOCUMENTAÇÃO DIZIA (e estava errada)
            "PORTE LITERAL de `zigzag()` do estrategia.js, INCLUSIVE UM
            DEFEITO CONHECIDO. Não conserte isso sem medir."

            O texto descrevia o defeito (`tend` começando em 0, que satisfaz
            `>= 0` E `<= 0`, rodando as duas seções na mesma barra) e pedia
            para preservá-lo.

        O QUE O CÓDIGO FAZIA (e está certo)
            `tend = 1` com direção explícita e um único ramo por barra —
            ou seja, o defeito JÁ tinha sido corrigido, e o comentário
            logo abaixo da docstring explicava a correção.

            A auditoria de 04/12 apontou a contradição: documentação dizendo
            "mantém o defeito", código fazendo o certo, e `AGENTS.md:103`
            repetindo a versão errada.

        O NÚMERO QUE DECIDE
            Medido em 18/11/2026 sobre os 83 mil snapshots do dia:

                com o defeito (`tend = 0`)   : 245 pernadas
                com direção explícita        : 340 pernadas  (+39%)

            Mas p60/p30/mediana ficaram IDÊNTICOS (100/70/90). Como o A9 só
            consome os percentis, a DECISÃO não muda — o que mudou foi a
            contagem de pernadas, que é diagnóstico e não sinal.

            É por isso que a correção pôde ser adotada sem invalidar o A9:
            ela muda um número que a regra não usa.

    `test_referencia_a9.py` trava 340 pernadas e os percentis 100/70/90. Se
    alguém reintroduzir `tend = 0`, o teste falha — e agora a docstring não
    manda mais fazer isso.

    NÃO "conserte" mudando `limiar` ou a indexação: esses sim mudam o A9
    medido, e o histórico de pernadas é comparável justamente porque são os
    mesmos do porte.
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


# ═══════════════════════════════════════════════ travas de entrada (08/12)
#
# As três funções abaixo são PURAS: recebem o estado já calculado e devolvem
# True quando a entrada deve ser BLOQUEADA. Ficam no domínio — e não na
# sessão — porque a regra precisa ser a mesma no ao vivo e no replay, e
# testável sem rede nem relógio.
#
# Todas respeitam a flag correspondente em `parametros.py`: com a flag
# desligada, devolvem sempre False e o A9 volta ao comportamento medido.


def ema(anterior: float | None, valor: float, alpha: float) -> float:
    """EMA causal: um passo só, sem olhar adiante."""
    if anterior is None:
        return valor
    return alpha * valor + (1.0 - alpha) * anterior


def alpha_de_meia_vida(meia_vida_s: float, dt_s: float) -> float:
    """Alpha da EMA para uma meia-vida em segundos e um passo `dt_s`.

    POR QUE POR MEIA-VIDA E NÃO POR Nº DE AMOSTRAS
        O coletor roda ~10/s mas o `passo()` só é chamado quando o mid muda,
        então o intervalo entre atualizações NÃO é constante. Amarrar alpha
        em "N amostras" faria a EMA depender do regime de ticks: em mercado
        parado ela ficaria lenta, em mercado ativo ficaria rápida. Meia-vida
        em SEGUNDOS mantém a constante de tempo a mesma em qualquer regime.

    Derivação: após `meia_vida_s`, o peso do valor antigo cai à metade:
        (1 - alpha)^(meia_vida_s / dt_s) = 0,5
        => alpha = 1 - 0,5^(dt_s / meia_vida_s)
    """
    if dt_s <= 0:
        return 1.0
    return 1.0 - 0.5 ** (dt_s / meia_vida_s)


def bloqueia_direcional(mid: float, ema_atual: float | None,
                        ema_passado: float | None) -> bool:
    """Trava 1: proíbe entrada contra o movimento vigente.

    Regra pedida na auditoria:
        VENDA proibida quando `mid > ema` E inclinação > 0 (mercado em alta)
        COMPRA proibida quando `mid < ema` E inclinação < 0 (mercado em baixa)

    Por que as DUAS condições: `mid > ema` sozinho só diz que o preço está
    acima da média; sem a inclinação positiva, pode ser o preço voltando de
    uma queda. A conjunção é que caracteriza "em alta agora".

    Empate exato (`mid == ema` ou inclinação == 0) NÃO bloqueia: a regra é
    assimétrica por construção, e tratar o empate como tendência mataria
    entradas em mercado parado, que é justamente onde a reversão tem chance.
    """
    if not FILTRO_DIRECIONAL or ema_atual is None or ema_passado is None:
        return False
    inclinacao = ema_atual - ema_passado
    return inclinacao > 0 and mid > ema_atual


def bloqueia_direcional_baixa(mid: float, ema_atual: float | None,
                              ema_passado: float | None) -> bool:
    """Trava 1, o espelho: proíbe COMPRA contra a baixa."""
    if not FILTRO_DIRECIONAL or ema_atual is None or ema_passado is None:
        return False
    inclinacao = ema_atual - ema_passado
    return inclinacao < 0 and mid < ema_atual


def bloqueia_instantaneo(direcao: int, comp_2s: int, vend_2s: int,
                         mid_atual: float, mid_passado: float | None) -> bool:
    """Trava 2: a agressão e o preço dos ÚLTIMOS 2 s têm de apontar para lá.

    O PROBLEMA QUE RESOLVE (medido: #30 e #42)
        A janela de 30 s ainda carrega o saldo vendedor da pernada que acabou.
        Quando o preço já virou para cima, a regra de 30 s continua vendo
        "venda dominante" e manda VENDER — no pior momento possível.

        Exigir `vend_2s > comp_2s` para vender força a memória curta a
        confirmar. Se o preço virou, a venda de 2 s já não domina e a entrada
        é bloqueada.

    `mid_atual >= mid_2s_atras` para COMPRA: o preço não pode estar caindo
    enquanto se tenta comprar. Só é exigida com `EXIGIR_MID_INSTANTANEO`.
    """
    if not FILTRO_INSTANTANEO:
        return False
    if direcao > 0:
        if comp_2s <= vend_2s:
            return True
        if EXIGIR_MID_INSTANTANEO and mid_passado is not None \
                and mid_atual < mid_passado:
            return True
        return False
    if direcao < 0:
        if vend_2s <= comp_2s:
            return True
        if EXIGIR_MID_INSTANTANEO and mid_passado is not None \
                and mid_atual > mid_passado:
            return True
        return False
    return True          # direcao inválida: nada a permitir


def bloqueia_sem_nivel(mid: float, niveis_vp: tuple | list) -> bool:
    """Trava 3: exige distância <= TOLERANCIA_NIVEL_VP de um nível REAL.

    O PROBLEMA QUE RESOLVE (medido: #10 e #19)
        `zonas_de()` cria bordas por DENSIDADE DE TEMPO: um preço onde o mid
        ficou parado vira zona. Uma borda assim pode não corresponder a nada
        que alguém negociou — é artefato de o mercado ter parado ali. Operar
        essa borda é operar "sem nível".

    `niveis_vp` são os níveis de Volume Profile da sessão (POC, VAH, VAL).
    Lista vazia = o VP ainda não existe (início do dia): nesse caso a trava
    NÃO bloqueia, senão a estratégia ficaria muda até o primeiro VP se formar
    — e o A9 não tem nenhuma outra exigência de acumulação.
    """
    if not EXIGIR_NIVEL_VP or not niveis_vp:
        return False
    return min(abs(mid - n) for n in niveis_vp) > TOLERANCIA_NIVEL_VP
