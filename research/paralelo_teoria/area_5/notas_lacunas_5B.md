# Agente 5B — RFSV, funcoes de estrutura, invariancia e caudas

Todos os numeros: `area_5/resultado_5B.json`; manifest: `manifest_5B.jsonl` (18 linhas).
Cache: `cache_202612/`, 5 dias, barras de 10 s na janela comum `09:52:38–14:41:57`
(792/939/458/434/470 barras). Gaps recomputados por `diff(ts_ns)/1e9 > 3.0`.

## 1. Funcao de estrutura m(Delta,q) = E|log sigma_{t+Delta} - log sigma_t|^q

- Regressao log-log por q em Delta = 10..320 s (6 escalas), pooled 5 dias.
- H(q): 0.057 (q=0.5) · 0.054 (q=1) · 0.050 (q=1.5) · 0.047 (q=2) · 0.039 (q=3).
- H(q) **decresce** com q (slope −0.0072, r2 da linearidade 0.994):
  nao-e' monofractal estrito e nao e' multifractal classico (que exigiria H
  crescendo com q). Assinatura compativel com RFSV H<1/2 com cauda multifractal
  leve; H(1)=0.054 dentro da faixa H_logrv ja vista (0.025–0.099).
- OOS (walk-forward 60/40 temporal, sem sobreposicao de alvo, 5 dias):
  MSE(RFSV)/MSE(HAR) = **1.045** (1.04–1.06 dia a dia) — RFSV **nao** melhora
  HAR; QLIKE tambem pior (0.420 vs 0.393). Placebo shift circular 30 min nao
  inverte o ranking. Status: NO_GO para o preditor RFSV parsimonioso.

## 2. Sazonalidade calendar-time vs trade-time e Kyle-Obizhaeva

- Calendar-time (dia inteiro, 16 buckets): amplitude U-shape do nivel de
  volatilidade = 1.04 media (0.84–1.23 por dia) — **sem U-shape forte**;
  o perfil e' predominantemente **decaimento** (sqrt(mean rv) mais alto na
  abertura, caindo ao longo do dia) em 4/5 dias.
- Trade-time (barras de volume V=200): CV da variancia = 2.25 (1.30–4.52 por
  dia), ou seja, **mais heterogeneo** que calendar-time — a invariancia de
  tempo de negocio NAO se sustenta nesta amostra. Status: INCONCLUSIVO_G5.
- Kyle-Obizhaeva: slope log-log de Var(B_t) contra K = **+1.26** (1.07–1.65),
  longe do −2/3 esperado; o sinal positivo indica que barras de maior volume
  tambem tem maior variancia de B_t (confusao volume~volatilidade), i.e.,
  **falha de invariancia KO** com betas fixos. Status: INCONCLUSIVO_G5
  (direcao oposta ao previsto).

## 3. Caudas pesadas do desequilibrio de sinais

X_T = soma de `lado_valido * vol` em T ticks (T=10..2000, sem sobreposicao).

- Var(X_T) ~ T^(3-mu): **mu_var = 1.56** (1.55–1.57, muito estavel nos 5 dias).
- Curtose(X_T) ~ T^(mu-1): **mu_kurt = 0.49** (0.04–0.66) — bem abaixo do esperado
  (mu_var e mu_kurt deveriam coincidir; discrepancia = vies de estimador em T
  finito, ver calibracao).
- Calibracao por simulacao (seed 42, 200 reps): Levy truncado alpha=1.5 da
  mu_var=1.99, mu_kurt=0.85; gaussiano da mu_var=1.99, mu_kurt=1.01. O mu_kurt
  observado (~0.49) esta **abaixo** da referencia Levy; o mu_var (1.56) esta
  **abaixo** de 2 em 5/5 dias -> evidencia direcional de caudas pesadas
  (Levy truncado), mas sem concordancia entre os dois estimadores.
- Status: INCONCLUSIVO_G5.

## Lacunas e bugs

- **LACUNA_TEORICA (Mittag-Leffler)**: o RFSV pleno usa funcao de Mittag-Leffler;
  o estimador de H(q) em amostra finita nao tem forma fechada. Usei kernel fBm
  power-law j^(H-1/2) como aproximacao; calibracao por simulacao seria
  necessaria (fora do escopo).
- **BUG_AUDITADO (is_gap_after ticks)**: no cache a coluna tem 224 True
  (47/108/38/9/22 por dia), mas esta **desalinhada em 1 tick** (flag no ultimo
  tick ANTES do gap; `col[i] = REC[i+1]`), nao "todo False". Recomputei por
  `diff(ts_ns)/1e9 > 3.0` e mascarei as barras adjacentes nas duas pontas.
  A auditoria de contagem fecha: col=224 == rec=224; 92 mismatches de posicao.

## Ferramentas/arquivos

- Script: `research/paralelo_teoria/area_5/a5b_rfsv_invariancia_caudas.py`
- Resultado: `research/paralelo_teoria/area_5/resultado_5B.json`
- Manifest: `research/paralelo_teoria/manifest_5B.jsonl` (18 linhas, status
  BUG_AUDITADO / INCONCLUSIVO_G5 / LACUNA_TEORICA / NO_GO)
