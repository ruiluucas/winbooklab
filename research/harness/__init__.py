from __future__ import annotations

"""Harness unico de avaliacao (regua unica dos agentes A-D, Fase 1).

Pacote `research/harness/`:

- `util`     : constantes (custos 2.5/7.5, horizontes unicos), LODO 5 folds,
               purga/embargo de 300 s, Spearman, inferencia por cluster de
               dia (t com G-1 g.l.) e Wild Cluster Bootstrap (G <= 20).
- `avaliar`  : funcao unica `avaliar(sinal, alvo, horizonte, custo)` +
               `avaliar_ic` (P1) + ledger append-only.
- `baselines`: B0 (1.000 repeticoes), B1 (media por hora do bloco de
               treino), B2 (controle pareado hora+drift+dia).
- `deflacao`: DSR, MinBTL e PBO/CSCV (S=16, 12.870 particoes).
- `validacao_ruido`: prova sintetica de que o harness nao acusa edge em
               ruido puro.

Custos da missao (NAO 2.56/7.56): C_PASSO = 2.5, C_ATIVO = 7.5.
Horizontes unicos: h in {5, 15, 30, 60} s.
"""
