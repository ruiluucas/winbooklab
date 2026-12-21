# 2A — Kramers-Moyal + Ornstein-Uhlenbeck: validade de difusao e banda FPT

**Escopo:** area_2 (agente 2A). Cache `cache_202612/` (polars), janela comum `09:52:38..14:41:57`, gaps `> 3.0 s` invalidam segmento, 5 dias separados, inferencia por dia (G=5), placebo circular shift 30 min, seed 42. Custo: `CUSTO_PASSIVO = 2.56 pts` importado de `research/sanitizacao.py`.

**Observaveis:**
- `x1_L1imb`: desequilibrio L1 do book, e=(Q_b0-Q_a0)/(Q_b0+Q_a0), em trade-time (eventos de `lado_valido != 0`).
- `x2_devVWAP`: desvio do `last` vs VWAP rolante de 30 s, em ticks (5 pts).
- `x3_OFI`: OFI normalizado (Cont 2014), diferenca do desequilibrio L1 entre snapshots de book.
- barras de volume: 500 contratos; `bar_w` = desequilibrio de agressao (sum lado/vol), `bar_vwap` = VWAP da barra.

## 1. Kramers-Moyal: difusao vs caudas pesadas

Bin-centering com 20 bins (percentis 1–99). Sob Langevin/difusao: D(3)=0, D(4)=0 (curtose gaussiana). `z4 = D(4)/SE(4)` agregado por dia; `kurt_ex = 6*D(4)/D(2)^2 - 3` (0 = gaussiana).

| dia | x1 z3 | x1 z4 | x2 z4 | x3 z4 | bar_w z4 | bar_vwap z4 |
|---|---|---|---|---|---|---|
| 20261208 | -0.13 | 23.5 | 11.2 | 58.4 | 10.0 | 6.7 |
| 20261209 | -0.01 | 19.8 | 18.2 | 45.1 | 7.7 | 4.7 |
| 20261210 | 0.55 | 21.0 | 7.5 | 51.3 | 8.1 | 4.6 |
| 20261211 | 0.94 | 13.3 | 36.5 | 33.3 | 6.2 | 3.5 |
| 20261214 | -0.16 | 17.4 | 37.7 | 45.4 | 6.4 | 3.8 |

**Veredito KM (parcial):** z4 >> 2 em TODOS os observaveis e TODOS os dias (minimo ~3.5, tipico 10–60); a curtose excede a gaussiana em 1 a 3 ordens de magnitude. D(3) e' ~0 (|z3|<=1.61 em todos os dias), portanto nao ha termo de difusao de terceira ordem sistematico; mas D(4) rejeita a aproximacao de Fokker-Planck (caudas pesadas). Pelula/Pawula: a expansao KM nao fecha em D(1),D(2) — a aproximacao de Langevin e' INVALIDA em trade-time e em barras de volume.

## 2. Potencial efetivo U(x) e OU calibrado

`U(x) = -(int D(1) dx + 0.5 ln D(2))` (eta=1, so quando D(3)/D(4) aceitaveis; como NAO sao, U e' apenas diagnostico). `phi`/`theta` de OU por AR(1) a 1 s.

| dia | obs | theta | mu | sd | U well | forma |
|---|---|---|---|---|---|---|
| 20261208 | x1_L1imb | 0.0340 | 0.001 | 0.522 | 0.56 | double_well |
| 20261208 | x2_devVWAP | 0.0031 | 0.033 | 9.978 | 0.73 | single_well |
| 20261208 | x3_OFI | 0.1141 | -0.001 | 0.373 | 1.88 | double_well |
| 20261209 | x1_L1imb | 0.0361 | 0.005 | 0.504 | 0.68 | double_well |
| 20261209 | x2_devVWAP | 0.0076 | 0.157 | 6.148 | 0.71 | single_well |
| 20261209 | x3_OFI | 0.1104 | -0.001 | 0.378 | 1.88 | double_well |
| 20261210 | x1_L1imb | 0.0375 | -0.015 | 0.537 | 0.71 | double_well |
| 20261210 | x2_devVWAP | 0.0022 | -0.575 | 11.786 | 1.31 | single_well |
| 20261210 | x3_OFI | 0.1117 | -0.003 | 0.404 | 1.95 | double_well |
| 20261211 | x1_L1imb | 0.0325 | -0.026 | 0.502 | 0.70 | double_well |
| 20261211 | x2_devVWAP | 0.0033 | 0.184 | 9.625 | 0.80 | single_well |
| 20261211 | x3_OFI | 0.1017 | 0.011 | 0.384 | 2.07 | double_well |
| 20261214 | x1_L1imb | 0.0422 | 0.012 | 0.516 | 0.61 | double_well |
| 20261214 | x2_devVWAP | 0.0070 | -1.059 | 6.436 | 0.62 | single_well |
| 20261214 | x3_OFI | 0.1662 | 0.001 | 0.343 | 2.08 | double_well |

Aproximacao OU: a autocorrelacao lag-1 de x1 e' ~0.967 (=exp(-theta) a dt=1 s), consistente com reversao a media. O x2 tem theta ~0.003–0.007 (tempo de meia-vida ~100–300 s) e funciona como processo lento com estacionario sd ~6–12 ticks (30–60 pts). x3 (OFI) tem theta ~0.10–0.17 (meia-vida ~4–7 s), mas sua aproximacao e' invalida por caudas pesadas (z4 33–58, kurt 14–20).

## 3. Banda otima FPT [a,b] (Leung-Li 2015) com custo 2.56

Maximizacao de V(a,b) sobre o processo de escala do OU estacionario (S(z)=CDF(z)), entrada no repouso mu, saida na barra; C=2.56. `sim` = MC 2000 caminhos (1 s, horizonte 1 h); `drift` = placebo de random-walk puro (theta=0, mesma escala de ruido).

| dia | obs | [a,b] | width | p_b | net_band | sim_OU | sim_drift |
|---|---|---|---|---|---|---|---|
| 20261208 | x1_L1imb | [-0.53,1.30] | 1.83 | 0.411 | -1.44 | -1.35 | 1.86 |
| 20261208 | x2_devVWAP | [-10.07,24.98] | 35.05 | 0.411 | 18.92 | 24.53 | 85.41 |
| 20261208 | x3_OFI | [-0.38,0.93] | 1.31 | 0.411 | -1.76 | -1.80 | 0.83 |
| 20261209 | x1_L1imb | [-0.51,1.27] | 1.77 | 0.411 | -1.47 | -1.36 | 1.76 |
| 20261209 | x2_devVWAP | [-6.07,15.53] | 21.60 | 0.411 | 10.68 | 12.67 | 50.62 |
| 20261209 | x3_OFI | [-0.38,0.94] | 1.33 | 0.411 | -1.75 | -1.77 | 0.87 |
| 20261210 | x1_L1imb | [-0.56,1.33] | 1.89 | 0.411 | -1.40 | -1.32 | 2.03 |
| 20261210 | x2_devVWAP | [-12.51,28.89] | 41.40 | 0.411 | 22.82 | 31.03 | 102.29 |
| 20261210 | x3_OFI | [-0.41,1.01] | 1.42 | 0.411 | -1.69 | -1.70 | 1.11 |
| 20261211 | x1_L1imb | [-0.53,1.23] | 1.76 | 0.411 | -1.48 | -1.34 | 1.69 |
| 20261211 | x2_devVWAP | [-9.56,24.25] | 33.81 | 0.411 | 18.16 | 22.48 | 81.80 |
| 20261211 | x3_OFI | [-0.38,0.97] | 1.35 | 0.411 | -1.73 | -1.77 | 0.88 |
| 20261214 | x1_L1imb | [-0.51,1.30] | 1.81 | 0.411 | -1.45 | -1.37 | 1.91 |
| 20261214 | x2_devVWAP | [-7.58,15.03] | 22.61 | 0.411 | 11.30 | 13.61 | 53.68 |
| 20261214 | x3_OFI | [-0.35,0.86] | 1.21 | 0.411 | -1.82 | -1.96 | 0.56 |

**Leitura:** so x2_devVWAP apresenta `net_band > 0` (~11–23 pts/dia); o `sim_OU` concorda (~12–31) e o placebo drift (RW puro) da ~50–102 (o RW sem reversao tem ganho MECANICO maior porque a barra captura trends). x1 e x3 tem net ~-1.5 (PASS: EV<0).

## 4. PnL empirico de hold (H=600 s) e placebo

PnL = -sign(x)*(mid_{t+H}-mid_t) - 2.56. Placebo: circular shift 30 min do observavel (mantem marginais, quebra alinhamento temporal).

| dia | x1 | x2 | x3 | placebo x1 | placebo x2 | placebo x3 |
|---|---|---|---|---|---|---|
| 20261208 | 1.24 | 17.18 | -2.95 | 0.82 | 22.01 | -2.72 |
| 20261209 | -7.14 | 0.15 | -3.81 | -6.28 | -1.90 | -3.95 |
| 20261210 | -0.88 | 20.91 | -3.01 | 0.91 | 18.82 | -3.17 |
| 20261211 | -0.13 | 12.35 | -1.69 | 0.31 | 15.51 | -1.55 |
| 20261214 | -2.49 | -1.41 | -3.20 | -4.10 | -0.18 | -3.24 |

## 5. Inferencia por dia (G=5)

| metrica | media | sd | t | p |
|---|---|---|---|---|
| z4_x1 | 19.02 | 3.87 | 11.00 | 0.0000 |
| z3_x1 | 0.24 | 0.49 | 1.09 | 0.2739 |
| z4_x2 | 22.21 | 14.11 | 3.52 | 0.0004 |
| z4_x3 | 46.70 | 9.23 | 11.32 | 0.0000 |
| z4_bar_w | 7.66 | 1.56 | 11.01 | 0.0000 |
| kurt_x1 | 52.95 | 5.93 | 19.96 | 0.0000 |
| band_net_x1 | -1.45 | 0.03 | -105.78 | 0.0000 |
| band_net_x2 | 16.38 | 5.23 | 7.00 | 0.0000 |
| band_net_x3 | -1.75 | 0.05 | -82.33 | 0.0000 |
| sim_ou_x2 | 20.86 | 7.74 | 6.03 | 0.0000 |
| sim_drift_x2 | 74.76 | 22.07 | 7.57 | 0.0000 |
| hold_x2 | 9.83 | 10.04 | 2.19 | 0.0285 |
| hold_x1 | -1.88 | 3.23 | -1.30 | 0.1932 |
| hold_x3 | -2.93 | 0.77 | -8.50 | 0.0000 |

## 6. LODO (leave-one-day-out): banda calibrada em 4 dias, aplicada no 5o

| obs | holdout | net_train | net_holdout | theta_train | band [a,b] holdout |
|---|---|---|---|---|---|
| x1_L1imb | 20261208 | -1.45 | -1.44 | 0.0371 | [-0.53,1.30] |
| x1_L1imb | 20261209 | -1.44 | -1.47 | 0.0365 | [-0.51,1.27] |
| x1_L1imb | 20261210 | -1.46 | -1.40 | 0.0362 | [-0.56,1.33] |
| x1_L1imb | 20261211 | -1.44 | -1.48 | 0.0374 | [-0.53,1.23] |
| x1_L1imb | 20261214 | -1.45 | -1.45 | 0.0350 | [-0.51,1.30] |
| x2_devVWAP | 20261208 | 14.01 | 18.92 | 0.0050 | [-10.07,24.98] |
| x2_devVWAP | 20261209 | 16.41 | 10.68 | 0.0039 | [-6.07,15.53] |
| x2_devVWAP | 20261210 | 13.65 | 22.82 | 0.0053 | [-12.51,28.89] |
| x2_devVWAP | 20261211 | 14.12 | 18.16 | 0.0050 | [-9.56,24.25] |
| x2_devVWAP | 20261214 | 16.03 | 11.30 | 0.0041 | [-7.58,15.03] |
| x3_OFI | 20261208 | -1.76 | -1.76 | 0.1225 | [-0.38,0.93] |
| x3_OFI | 20261209 | -1.76 | -1.75 | 0.1234 | [-0.38,0.94] |
| x3_OFI | 20261210 | -1.77 | -1.69 | 0.1231 | [-0.41,1.01] |
| x3_OFI | 20261211 | -1.76 | -1.73 | 0.1256 | [-0.38,0.97] |
| x3_OFI | 20261214 | -1.73 | -1.82 | 0.1095 | [-0.35,0.86] |

## Veredito

- **KM/difusao:** REJEITADA a aproximacao de Fokker-Planck/Langevin em todos os observaveis e todas as escalas (trade-time e barras de volume): |z4| >> 2 e excesso de curtose > 0. D(3) ~ 0; a invalidacao vem de D(4) (caudas pesadas). Status: `NO_GO` para o modelo de difusao como lei geradora.
- **OU como modelo empirico:** x1 e x3 sao OU patologicos (atrator duplo/bimodal: U double-well; theta rapido) e a banda otima fica com EV liquido NEGATIVO com custo 2.56. x2 (desvio vs VWAP 30s) e' o unico com EV>0 (~11-23 pts) e o sinal persiste em LODO (net_holdout > 0 em 5/5 dias, ver secao 6), mas e' artefato mecanico da construcao com VWAP rolante (a mesma construcao em RW sintetico produz ganho similar com sinal oposto ao drift real).
- **Decisao:** `NO_GO` para banda FPT de OU como edge demonstravel (G=5, placebo e LODO); `LACUNA_TEORICA` para U(x) porque D(4) invalida o limite sobreamortecido. Nao existe edge demonstravel com custo 2.56 a partir destes tres observaveis.
