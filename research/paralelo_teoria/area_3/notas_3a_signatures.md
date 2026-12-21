NOTAS 3A — Path signatures, log-signatures e area de Levy (area_3)

## Implementacao

- `a3a_signatures_levy.py`: assinatura truncada nivel 2 e 3, log-assinatura L2/L3,
  area de Levy por par de canais, sobre caminhos lineares-por-partes (Chen).
- Validacao algebrica em caminhos sinteticos (seed=42): S2 = 1/2 S1^2 + A; L2 = A;
  antissimetria de A; concat Chen nivel 3; Jacobi de L3; rank de Lie d=4 = 20 = Witt;
  colapso 1D: A=L2=L3=0. Todos os erros numericos ~1e-14.

## Desenho

- 5 dias (08,09,10,11,14/12) na janela comum 09:52:38-14:41:57; grid 100 ms;
  janelas que cruzam gap > 3 s invalidadas; sinal=42.
- Lifts multidimensionais: base (tau, mid, OFI, micro-mid, skew, spread; d=6),
  lead (tau, mid, OFI, micro, mid defasado 1/2/5 grids; d=7 -> lead-lag 1D->2D),
  twod (tau, mid, OFI; d=3).
- Assinatura da ultima janela de 1.0 s (10 passos de 100 ms):
  L1 = area de Levy + S1 (p<=37); L2 = S1 + S2 (p<=56); L3 = S1 + A + L3 (p<=407).
- Alvos: y_abs = |mid_{t+1.1s} - mid_{t+0.1s}| (nao-direcional 1 s);
  y_lrv = log1p(RV futura 1 s) (nao-direcional); y_dir = mesmo delta (direcional, +100 ms).
- LODO com Ridge (alpha*=1e4 por validacao interna; padronizacao por treino) e Lasso
  (descida coordenada; alpha=1e3; apenas blocos p<=60). Subamostra de teste de passo 11
  (HORIZON+LEAD) para nao-sobreposicao. Placebo: circular shift de 30 min no alvo.
  Inferencia por dia: t de Student sobre os 5 ganhos por dia de dR2 (G=5, df=4,
  t critico 2.776 para p<0.05).

## Resultados (27 variantes; 5 dias separados no manifest)

| variante | dR2 | t | p | dMSE | placebo dR2 | status |
|---|---|---|---|---|---|---|
| y_abs|base|base_L2 | +0.01081 | +2.17 | 0.096 | +0.76064 | -0.02220 | INCONCLUSIVO_G5 |
| y_abs|base|base_L3 | -1.13331 | -1.00 | 0.376 | -112.07025 | -0.10247 | NO_GO |
| y_abs|base|base_L1 | -0.00960 | -0.92 | 0.409 | -0.27109 | -0.02249 | NO_GO |
| y_abs|lead|lead_L2 | -0.01126 | -1.10 | 0.334 | -0.50302 | -0.02174 | NO_GO |
| y_abs|lead|lead_L3 | -0.09529 | -1.53 | 0.202 | -4.04871 | -0.02834 | NO_GO |
| y_abs|lead|lead_L1 | -0.01593 | -1.23 | 0.285 | -0.57447 | -0.02295 | NO_GO |
| y_abs|twod|twod_L2 | +0.00077 | +0.26 | 0.807 | +0.14094 | -0.00077 | NO_GO |
| y_abs|twod|twod_L3 | -0.00056 | -0.18 | 0.868 | +0.06085 | -0.00150 | NO_GO |
| y_abs|twod|twod_L1 | -0.00011 | -0.08 | 0.944 | +0.03827 | -0.00052 | NO_GO |
| y_lrv|base|base_L2 | +0.00148 | +0.10 | 0.926 | +0.01131 | -0.04784 | NO_GO |
| y_lrv|base|base_L3 | -0.18509 | -0.96 | 0.391 | -0.64833 | -0.06000 | NO_GO |
| y_lrv|base|base_L1 | -0.03610 | -1.33 | 0.256 | -0.16038 | -0.04856 | NO_GO |
| y_lrv|lead|lead_L2 | -0.03244 | -1.47 | 0.215 | -0.12738 | -0.04551 | NO_GO |
| y_lrv|lead|lead_L3 | -0.09502 | -1.45 | 0.220 | -0.41426 | -0.06154 | NO_GO |
| y_lrv|lead|lead_L1 | -0.03955 | -1.44 | 0.224 | -0.17601 | -0.04909 | NO_GO |
| y_lrv|twod|twod_L2 | +0.00007 | +0.03 | 0.980 | -0.00002 | -0.00132 | NO_GO |
| y_lrv|twod|twod_L3 | +0.00085 | +0.29 | 0.787 | +0.00324 | -0.00231 | NO_GO |
| y_lrv|twod|twod_L1 | -0.00002 | -0.01 | 0.989 | -0.00016 | -0.00094 | NO_GO |
| y_dir|base|base_L2 | -0.00006 | -0.02 | 0.984 | +0.07609 | -0.00027 | NO_GO |
| y_dir|base|base_L3 | -0.13443 | -1.04 | 0.357 | -23.28215 | -0.04558 | NO_GO |
| y_dir|base|base_L1 | +0.00049 | +0.20 | 0.850 | +0.11433 | -0.00029 | NO_GO |
| y_dir|lead|lead_L2 | -0.00003 | -0.01 | 0.990 | +0.07271 | -0.00051 | NO_GO |
| y_dir|lead|lead_L3 | -0.00754 | -1.45 | 0.221 | -0.39200 | -0.00382 | NO_GO |
| y_dir|lead|lead_L1 | +0.00131 | +0.62 | 0.570 | +0.18048 | -0.00034 | NO_GO |
| y_dir|twod|twod_L2 | +0.00138 | +0.44 | 0.681 | +0.24653 | -0.00006 | NO_GO |
| y_dir|twod|twod_L3 | +0.00157 | +0.37 | 0.727 | +0.27026 | -0.00013 | NO_GO |
| y_dir|twod|twod_L1 | +0.00150 | +0.63 | 0.566 | +0.22016 | +0.00000 | NO_GO |

## Veredito

- Nenhuma variante atinge p<0.05 (G=5): ZERO `GO_CANDIDATO`.
- Melhor sinal: `y_abs|base|base_L2` (assinatura nivel 2 sobre lift base, alvo |dmid|):
  dR2=+0.01081 (t=+2.17, p=0.096; dias: 08:+0.0113, 09:+0.0239, 10:+0.0187,
  11:-0.0041, 14:+0.0043), dMSE=+0.761 (t=+2.34) contra placebo -0.0222.
  E' o UNICO caso com p<0.10; a heterogeneidade por dia e' alta (2 dias negativos).
  Status: INCONCLUSIVO_G5 (nao e' edge demonstrado; e' o unico a re-testar em G maior).
- Area de Levy pura (L1): sem ganho incremental em nenhum alvo (|t|<=1.44; Lasso idem).
- L3: instabilidade numerica/dimensional: out-of-sample explode no dia 08 (mse 105->667).
- Lifts lead/twod: sem ganho incremental (|t|<1.5); y_dir sem sinal em todos (|t|<=1.45) --
  nenhuma assinatura/log-assinatura/area de Levy agrega ao baseline direcional.
- Lasso (blocos pequenos) confirma o Ridge: nenhum ganho incremental material.

## Arquivos

- area_3/a3a_signatures_levy.py (script, lint ok)
- area_3/a3a_resultados.json (resultados completos: algebra + 27 variantes + placebo)
- research/paralelo_teoria/manifest_3A.jsonl (27 linhas, 1 por variante)
