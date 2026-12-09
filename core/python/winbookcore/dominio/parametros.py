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
#: Folga mínima sobre o custo para o alvo fazer sentido. Um alvo que só cobre
#: o custo fecha em zero e não paga o risco do stop — 5 pts de folga é o
#: menor valor com que a operação ainda tem por que existir.
MARGEM_ALVO_PTS = 5.0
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

# --- travas de entrada (auditoria visual de 08/12: trades #10, #19, #30, #42)
#
# O PROBLEMA MEDIDO
#   #30 e #42: o robô VENDIA no exato momento em que o preço já repicava para
#   cima. A janela de agressão de 30 s ainda carregava o saldo vendedor da
#   pernada que já tinha acabado — memória velha decidindo no presente.
#
#   #10 e #19: entraram em regiões "sem nível", bordas criadas só por tempo
#   parado em `zonas_de()`. E contra o movimento vigente, porque nada no A9
#   olhava para a direção do preço.
#
# AS TRAVAS FORAM MEDIDAS E NÃO PAGAM — LIGADAS SÃO DESLIGADAS AQUI
#
#   Ablação de 08/12 (research/ablacao_travas_a9.py), custo 5,06, latência
#   100 ms, 1 posição por vez. Líquido total, baseline = −866,4 pts:
#
#       (nenhuma)                  −866,4   (n=65)
#       direcional                 −906,2   (−39,8)
#       instant.                 −1.076,2   (−209,8)
#       nivelVP                    −866,4   ( 0,0 ← nunca dispara)
#       direcional+instant.      −1.021,0   (−154,6)
#       direcional+nivelVP         −906,2   (−39,8)
#       instant.+nivelVP         −1.076,2   (−209,8)
#       todas                    −1.021,0   (−154,6)
#
#   ZERO de 7 combinações melhoraram. O mecanismo: com 1 posição por vez há
#   EFEITO CASCATA. As travas cortaram 16 trades que somavam −181 líquido
#   (funcionaram), mas 9 trades novos ocuparam as vagas e perderam −335,6.
#   A sequência inteira muda; não é a soma dos barrados.
#
#   Por isso as flags ficam FALSE. O código existe, está testado e pode ser
#   ligado quando houver mais de um dia para medir — mas ativá-las hoje seria
#   escolher o pior dos dois cenários.
#
#   A trava 3 (nível VP) também é CÓDIGO MORTO hoje: nada popula
#   `SessaoA9.niveis_vp`, então ela recebe `()` e devolve False sempre.
#   Consta aqui como pendência — não como correção entregue.

# 1) Filtro direcional causal: EMA do mid + inclinação.
FILTRO_DIRECIONAL = False
EMA_MEIA_VIDA_S = 25.0        # ~20-30 s de meia-vida; 25 fica no centro
#: janela do cálculo de inclinação (ema_atual - ema_ha_n_segundos)
EMA_INCLINACAO_JANELA_S = 20.0

# 2) Alinhamento de fluxo e preço INSTANTÂNEOS (2 s), além dos 30 s.
FILTRO_INSTANTANEO = False
JANELA_INSTANTANEA_S = 2.0
#: exige também que o mid não tenha recuado contra a entrada nesses 2 s
EXIGIR_MID_INSTANTANEO = True

# 3) Filtro de nível real: exige POC/VAH/VAL da sessão, não borda efêmera.
#    SEM EFEITO hoje: `niveis_vp` nunca é populado (ver nota acima).
EXIGIR_NIVEL_VP = False
#: distância máxima ao nível real de Volume Profile
TOLERANCIA_NIVEL_VP = 25.0

# --- janelas de memória --------------------------------------------------
JAN_MEMORIA = 6_000           # snaps na janela curta (zonas) ~10 min
JAN_DIA = 120_000             # snaps do dia (pernadas)
JAN_DIA_MAX = 200_000         # teto absoluto (igual estrategia.js)

# --- segurança de ordem ---------------------------------------------------
CONFIRMACAO_REAL = "CONFIRMO"

# Risco por operação: 1 contrato, uma posição por vez (A9).
VOLUME_POR_TRADE = 1
