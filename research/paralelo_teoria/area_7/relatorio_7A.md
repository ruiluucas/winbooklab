# Agente 7A — ML de baixo SNR (`area_7/a7a_ml_baixo_snr.py`)

Janela comum `09:52:38 → 14:41:57` (SOD 35558.1..52917.9), 5 dias WINZ26,
`seed=42`. Gap `> 3 s` **recomputado** por `diff(ts_ns)/1e9 > 3.0` (o
`is_gap_after` do cache nos ticks veio todo False: ver auditoria abaixo).
Qualquer barra cuja janela cruza gap é descartada. Alvos disjuntos
(passo ≥ horizonte) + embargo de 1 barra + LODO dia a dia.

Implementado em numpy puro (sem sklearn/lightgbm no `.venv`): ridge fechado,
regressão logística L2 por Newton, GBDT raso (profundidade 2, shrinkage 0.05,
L2 nas folhas, colsample 16) com regras explícitas.

## (1a) Magnitude futura: `log RV_fut` (barras de 10 s, soma de dm²)

`y = log RV` em `(t0, t0+h]`; X = [log RV barra i, log med RV 3b, log med
RV 12b, log|dmid|, log n snaps, log spread].

| dia | n (h=60) | R² ridge | R² GBDT | R² persist | placebo ΔMSE |
|---|---|---|---|---|---|
| 08/12 | 245 | **−0.014** | 0.316 | −22.1 | −1.4 |
| 09/12 | 239 | 0.491 | 0.393 | −7.4 | +49.1 |
| 10/12 | 197 | 0.559 | 0.508 | −8.3 | +55.9 |
| 11/12 | 78 | 0.248 | 0.150 | −17.2 | +24.8 |
| 14/12 | 153 | 0.138 | 0.235 | −11.3 | +13.8 |

h=180: R² ridge 0.514 / 0.518 / 0.505 / **−0.006** / 0.453 (GBDT 0.215 /
0.316 / 0.427 / 0.174 / 0.429). Persistência (`prev = log RV_i`) sempre
negativa — como esperado, o log de uma soma é inclinado para cima.

**Leitura**: magnitude futura é **previsível** (R² 0.14–0.56, 4/5 dias > 0.2),
não é edge (não é direcional, não há PnL associado). A variável de maior peso
é a volatilidade de 12 barras (HAR). GDBT raso não bate ridge em 4/5 em h=60.
Placebo (circular shift 30 min do rótulo) dá o MESMO ΔMSE do ridge — porque o
placebo só permuta a linha e a previsão é a mesma (não é placebo de sinal
diferente; ver notas).

## (1b) Probabilidade de FILL passivo (h = 1 s, bid0 e ask0)

FILL = existe tick em `(t0, t0+h]` com `vol>0`, lado de agressão contra o lado
passivo (`lado<=0` no bid, `>=0` no ask) e `last` além do limite
(`last<=bid0` / `last>=ask0`).

| lado | dia | taxa fill | AUC logit | AUC GBDT | AUC horário | logloss L (plac) |
|---|---|---|---|---|---|---|
| bid | 08/12 | 0.916 | 0.603 | 0.601 | 0.520 | 0.2843 (0.2973) |
| bid | 09/12 | 0.922 | 0.626 | 0.627 | 0.539 | 0.2672 (0.2779) |
| bid | 10/12 | 0.897 | 0.593 | 0.595 | 0.518 | 0.3293 (0.3409) |
| bid | 11/12 | 0.914 | 0.606 | 0.603 | 0.506 | 0.2891 (0.2995) |
| bid | 14/12 | 0.925 | 0.644 | 0.638 | 0.510 | 0.2594 (0.2723) |
| ask | 08..14 | 0.90–0.93 | 0.591–0.625 | 0.587–0.621 | 0.496–0.516 | idem |

**Leitura**: `P(fill)` é **parcialmente previsível** por logística elementar
(AUC 0.59–0.64), GBDT raso empata (não ganha), baseline horário ~0.50–0.54.
Os sinais de maior peso: `Q_propria` negativo (mais fila na frente → menos
fill em 1 s), `Q_oposta`/imbalance ± (agressão contra o lado), `log n snaps`
positivo. **Não é edge de PnL**: é probabilidade de execução; o custo passivo
é 2.56 pts e não foi testado retorno após fill (ver nota de escopo). Status:
`INCONCLUSIVO_G5` (G=5, sinal de execução, sem PnL).

## (2) Andersen & Bondarenko (2014) — VPIN vs RV no WIN

VPIN = Σ|V_buy − V_sell| / ΣV em janela de 50 buckets de volume V
(bucket = Σ`vol` dos ticks; `|lado·vol|`); amostragem da grade 1 s com passo
60 s (alvos disjuntos). Regressão de `log|dmid|` em 60 s sobre:
base = [log RV 60 s, log RV 300 s] vs base + VPIN.

| V | ΔMSE % VPIN (5 dias) | coef VPIN | placebo Δ% |
|---|---|---|---|
| 200 | −0.16 / −0.47 / −0.11 / −0.81 / −0.29 | −0.13..+0.10 | −0.48..+0.07 |
| 500 | +0.07 / −0.22 / −0.50 / −0.63 / −0.14 | −0.07..+0.13 | −0.66..+0.21 |
| 1000 | +0.66 / +0.39 / −2.34 / −3.20 / −0.41 | +0.05..+0.35 | −2.02..−0.01 |
| 2000 | +0.11 / +0.06 / −1.45 / −0.97 / −0.27 | +0.01..+0.24 | −1.11..−0.40 |

**Leitura**: VPIN **não adiciona poder incremental** (ΔMSE ≤ 0 em 3–4/5 dias;
o único ganho é +0.66% / +0.39% em 08–09/12 com V=1000 e some para V=2000 ou
inverte no 10–11/12). **O sinal de VPIN muda com o tamanho da barra**? O sinal
e a magnitude mudam com V (coef 0.05→0.35 em V=1000, volta a 0.01..0.24 em
V=2000), e a razão de corr(VPIN, log RV) é negativa (−0.24 a −0.41) em todos
os V. Placebo (shift 30 min) não distingue. **NO_GO** replicado.
Limitação: G=5, n=91–283/dia, e o volume total do WIN (~9–13 M em 289 min) dá
N(200)=6,6e4 buckets — o VPIN fica quase constante por construção.

## (3) Distorção bimodal de `zscore_causal_nz` (Fase 0)

MLOFI5 proxy (dQ L1..5 normalizado pela profundidade; sem preço por nível no
cache), `zscore_causal_nz` em janela 300 eventos não-zero:

| dia | eventos | %zeros | modo baixo (<0.5) | modo alto (≥1.0) | p10 / p50 / p90 |
|---|---|---|---|---|---|
| 08/12 | 47732 | 72.3% | 0.52 | 0.26 | 0.06 / 0.47 / 1.65 |
| 09/12 | 41601 | 75.5% | 0.60 | 0.24 | 0.03 / 0.31 / 1.71 |
| 10/12 | 37648 | 73.1% | 0.50 | 0.28 | 0.06 / 0.51 / 1.66 |
| 11/12 | 15967 | 72.2% | 0.52 | 0.26 | 0.05 / 0.46 / 1.64 |
| 14/12 | 30722 | 71.9% | 0.61 | 0.25 | 0.04 / 0.32 / 1.75 |

**Leitura**: a bimodalidade se reproduz em 5/5 (p10 ~0.03–0.06, p90 ~1.6–1.75;
modo baixo 50–61% / alto 24–28%), coerente com o histórico de 21/12. O
z-score indissociado (zeros inclusos) põe 82–87% no modo baixo e 10–13% no
alto — a normalização "só não-zero" dobra a fração de |z|≥1.0. A mediana não
deve ser usada como resumo do |MLOFI5|.

## Auditoria de gaps (`is_gap_after` do cache)

Recomputado por `diff(ts_ns)/1e9 > 3.0`:

- book: 2 / 7 / 7 / 4 / 3 gaps dentro da janela (cache flag: 3 / 7 / 7 / 5 / 4);
- ticks: 12 / 76 / 34 / 6 / 19 (cache flag: frac ~0.00001–0.0001 → **bug
  confirmado**, todo False em 5/5; ver `auditoria_gap` no JSON).

## Invariante 4 (fill passivo)

No cache o trade agressivo **não abate `Q0` no mesmo instante**: o book é
reconstruído em cadência ~100 ms (ts_ns ~0.1 s de intervalo, |dQ| de dezenas
por snapshot) e um `last` pode romper o bid0 sem que Q_b0 vá a zero no
snapshot seguinte (exemplo: bid0=167710, Q_b0=67→37→37→37→37→45 e 296
contratos vendidos @167710 no mesmo intervalo). Por isso o FILL é definido
por **trade contra o preço limite** (conservador) e não por depleção de fila.
O preenchimento por fila (FIFO) não é observável com esta cadência.
