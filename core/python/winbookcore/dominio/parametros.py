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
CUSTO = 7.5                   # pts por round trip (spread + corretagem)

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
