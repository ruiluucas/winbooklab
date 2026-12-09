"""Parâmetros do A9 — ponto único de verdade.

Valores vindos de `docs/04-HIPOTESES.md` (repo de pesquisa): "não tocar por 5
sessões". Mudar qualquer um deles invalida o histórico medido, então eles
moram em um só lugar justamente para quem for mexer ver o que está mexendo.

NOTA DE HIGIENE: estes números NÃO são configuráveis por ambiente. Uma
estratégia cujo alvo muda com uma variável de ambiente deixa de ser a
estratégia que foi medida.
"""
from __future__ import annotations

# --- microestrutura -------------------------------------------------------
TICK = 5                      # tamanho do tick do WIN, em pontos
CAMPO = 2 * TICK              # 10 pts: distância da borda para "no nível"
FILTRO_ZIG = 50               # amplitude mínima para contar pernada

# --- alvo/stop (percentis das pernadas) -----------------------------------
ALVO_PCT = 60                 # alvo = percentil 60 das pernadas
STOP_PCT = 30                 # stop = percentil 30 das pernadas
PERNADAS_MIN = 8              # sem histórico de pernada não se arrisca (usado pelo caso de uso)

# --- custo de execução ---------------------------------------------------
#
# SEPARADO EM PARCELAS (auditoria 02/12/2026, achado #6)
#   Era `CUSTO = 7.5` com o comentário "(spread + corretagem)" — tratando
#   emolumentos e corretagem como se fossem a mesma coisa. **São duas**, e o
#   P&L do motor vinha superestimado em pelo menos 2,56 pts por operação.
#
# STATUS DE CADA PARCELA
#   SPREAD_PTS   5,00  MEDIDO no book, duas séries independentes
#                      (336.915 snapshots de 23-26/11 e 1.134 de 01/12:
#                       p50 = 5,0 em 93,6% do tempo)
#   EMOL_PTS     2,56  tabela B3 (emolumentos + registro), NÃO verificado
#                      contra nota recente
#   CORRETAGEM_PTS 2,50 R$0,50 / R$0,20 por ponto (RLP BTG). Derivado de nota
#                      de OUT/2026, de outra série — reapurar.
#   SLIPPAGE_PTS 0,00  NÃO MEDIDO. Meio tick por lado acrescentaria 5,0.
SPREAD_PTS = 5.00
EMOL_PTS = 2.56
CORRETAGEM_PTS = 2.50
SLIPPAGE_PTS = 0.00

# ─── ONDE O SPREAD ENTRA (08/12/2026 — medido, corrige a leitura anterior) ──
#
#   Sondei o core para saber se ele cobrava o spread duas vezes. NÃO cobra
#   duas vezes — cobra MEIO spread A MAIS. A conta exata:
#
#       entrada : `_executa_pendente` preenche no ask (compra) ou bid (venda)
#                 -> paga MEIO spread (2,50 pts), porque o mid está no meio
#       saída   : `_gerencia` compara o mid corrente contra `entrada ± alvo`
#                 -> NÃO cruza o book, então NÃO paga o outro meio
#
#   Logo o custo efetivo do core, hoje, é 2,50 (meio spread na entrada) +
#   `CUSTO` (10,06, que já inclui os 5,00 inteiros) = **12,56 por round-trip**.
#   O correto para uma conta que cruza nas duas pontas é:
#
#       meio spread na entrada (2,50) + meio na saída (2,50)
#       + emolumentos e corretagem (5,06)                          = 10,06
#
#   Ou seja: o core cobra 2,50 a mais por operação. Medido no dia 08/12
#   (65 trades): -1.353,9 pts cobrados contra -1.191,4 corretos — **+162 pts**
#   de diferença, e o erro é CONTRA a estratégia (custo maior parece pior).
#
#   DUAS CONSTANTES, PARA NÃO DEPENDER DE QUEM LÊ O CÓDIGO
#       CUSTO           : spread na entrada + spread na saída + taxas = 10,06
#                         E o número a usar quando o preço de saída é o MID
#                         (a saída não cruza o book).
#       CUSTO_SEM_SPREAD: só emolumentos + corretagem = 5,06
#                         Para quando o PREÇO DE SAÍDA JÁ É o do book (o
#                         simulador de pesquisa, que faz `executa_mercado` nas
#                         duas pontas e por isso cruza duas vezes).
#
#   `CUSTO` continua 10,06 de propósito: é o número medido e ancorado por
#   `test_e1_custo_real.py`. Mudá-lo em silêncio invalidaria todo experimento
#   anterior. A correção do excesso de 2,50 é feita em `_gerencia` (ver
#   `sessao.py`), não afrouxando a constante.
CUSTO = SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS + SLIPPAGE_PTS   # 10,06
CUSTO_SEM_SPREAD = EMOL_PTS + CORRETAGEM_PTS + SLIPPAGE_PTS     # 5,06

# --- agressão ------------------------------------------------------------
JANELA_AGRESSAO = 30.0        # segundos da janela de agressão
AGRESSAO_MIN = 50             # contratos mínimos para tentar entrada
FATOR_AGRESSAO = 1.5          # agressão dominante precisa ser >= 1.5x o oposto

# --- janelas de memória --------------------------------------------------
JAN_MEMORIA = 6_000           # snaps na janela curta (zonas) ~10 min
JAN_DIA = 120_000             # snaps do dia (pernadas)
JAN_DIA_MAX = 200_000         # teto absoluto (igual estrategia.js)

# --- segurança de ordem ---------------------------------------------------
CONFIRMACAO_REAL = "CONFIRMO"

# Risco por operação: 1 contrato, uma posição por vez (A9).
VOLUME_POR_TRADE = 1
