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
#   `CUSTO` continua existindo como SOMA, para não quebrar quem já importa —
#   mas quem quiser separar (pesquisa vs execução vs observado) tem as partes.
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
#
# O custo otimista (sem slippage, com as três parcelas) é 10,06. Com
# slippage de meio tick por lado, 15,06. Ver docs/HISTORICO-DE-RESULTADOS.md §2.
SPREAD_PTS = 5.00
EMOL_PTS = 2.56
CORRETAGEM_PTS = 2.50
SLIPPAGE_PTS = 0.00
CUSTO = SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS + SLIPPAGE_PTS   # 10,06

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
