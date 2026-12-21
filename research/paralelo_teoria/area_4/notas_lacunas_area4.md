# Notas de lacunas — Agente 4B (area_4): RMT/RIE, TDA e coordenadas SPD

Data: 21/12/2026. Fonte: `research/paralelo_teoria/cache_202612/` (5 dias,
somente WINZ26: 08, 09, 10, 11, 14/12/2026). Janela comum `09:52:38 →
14:41:57` (`SOD_LO=35558.1`, `SOD_HI=52917.9`), sem cruzar lacuna > 3 s
(`is_gap_after`). Script: `a4b_tda_rmt_spd_lacunas.py`; saida:
`a4b_resultado.json`; manifesto: `manifest_4B.jsonl` (5 linhas).

## 1. O que foi feito (resumo)

### 1.1 RMT/RIE no vetor L2 20D
- Vetor por snapshot (diferenciado): `dlog(mid)` (1) + proxy OFI L1
  (sinal do mid, 1) + `dlog(Q)` dos 18 niveis 0..8 BID/ASK = 20 colunas.
  Linhas nao-zera (T ~ 16k–48k por dia, q = p/T ~ 4e-4).
- Marchenko-Pastur (bordas `(1±√q)^2 * σ²`), λmax/MP = **4.89–5.67** nos 5
  dias (4–6 eigenvalues acima da borda); IPR do autovetor de topo ~0.069–0.078
  (concentrado em poucos niveis); `split_cos` min entre 4 quartos de tempo
  **0.950–0.995** (rotacao pequena mas nao nula: dia 09 tem 0.950).
- Autocorrelacao temporal: block bootstrap (blocos ~60 s, 100 reamostras)
  do λmax: sd 0.096–0.151 (~2–3% de λmax), p95 abaixo de 1.18; ou seja,
  o desvio de MP nao e' atribuivel a autocorrelacao.
- Encolhimento nao-linear BBP (mapa de limiar, ponto fixo
  `s² = ξ(1 + q/(s²-1))` resolvido por bisseccao): atenuacao λmax ~1.000
  (o topo esta essencialmente na borda/abaixo do mapa; verificado em
  Monte Carlo p=20: sample med vs mapa concordam a ~1%).
- Cross-covariancia Benaych-Georges (2023): S = X_t^T X_{t+1}/T; energia
  antisimetrica `||S-S^T||_F / ||S||_F` = 0.189–0.251; λmax da parte
  simetrica 0.06–0.10. Ha assimetria temporal (origem-destino) nao trivial.

Leitura: existe estrutura low-rank forte (λmax >> MP, 4–6 outliers), o
autovetor de topo e' estavel nos quartos (cos >= 0.95) e o maior loading
e' em mid/OFI (indices 0,1) seguido de niveis de Q — coerente com um modo
"direcional + profundidade" persistente. Nao e' edge: e' descricao; o
teste direcional morreu na lista (P2/P3/P4/P5).

### 1.2 TDA / homologia persistente
- `ripser`, `gudhi`, `giotto-tda`, `persim` **NAO estao instalados** no
  venv (verificado por import). Implementacao propria:
  - H0 por union-find;
  - H1 por reducao Z2 esparsa de complexos de Vietoris-Rips (dicionario
    `low -> coluna`), com raio `quantil 0.6` das distancias.
  - Validada em **circulo unitario ruidoso (30 pts, seed 42)**: barra H1
    de comprimento 1.394 em r=1.8 (1 barra), H0 conecta em 2.081; em
    gaussiana 3D nao aparece barra longa (so ruido). Logo a implementacao
    distingue topologia real.
- Persistence landscapes L1/L2 (Bubenik 2015) por ponto na grade (sem
  lib): `L_k(t) = k-esimo maior tent`. Normas L2 por k=1..3.
- Nuvem R^3 por dia: `(dlog mid, dlog Q_b0, dlog Q_a0)` agregada em 60
  pontos na janela comum. H1 bars: 13–20 (raw) e 13–18 (detrend), H0 bars
  10–20. Nulo = permutacao de colunas (preserva marginais), 20 surrogates:
  `sum_z_raw` = +1.68 (08), −2.66 (09), −4.39 (10), −3.67 (11), −1.55 (14);
  `sum_z_det` = −0.08, −0.74, −4.06, −1.53, +3.83.
- Ablacao de detrending movel (Guttal et al., janela 10): L2 aumenta em
  4/5 dias (08: 0.1165→0.1195; 09: 0.0881→0.1186; 10: 0.0674→0.0716;
  11: 0.0735→0.1015; 14: 0.1022→0.1771). O detrending altera a assinatura
  H1 de forma relevante (efeito ~+20–70% no L2); o nulo mostra que a
  estrutura H1 da nuvem **nao excede** sistematicamente a permutacao
  (z nao e' consistentemente > 2). Sem alvo direcional — so diagnostico.

### 1.3 Diffusion maps sobre SPD (OAS)
- Covariancia OAS (Chen et al. 2010) em janelas de 120 s contiguas sem
  lacuna, na janela comum, com 21 features (`dlog q20` + `dlog mid`).
  n_janelas = 144, 138, 113, 45, 90 (08..14).
- Metricas: Log-Euclidean (Arsigny 2007) e Affine-Invariant
  (Pennec-Fillard-Ayache 2006). Afinidade gaussiana com sigma = mediana
  das distancias, alpha=1; diffusion maps por espectro de
  `P = D^-1 W_alpha`.
- Separacao hi-RV vs lo-RV (quartis de RV) no primeiro eigenspace nao
  trivial: Log-Euclid 1.68–2.25 (mediana 2.20), Affine-Invariant
  1.67–2.25 (quase identicos); **placebo circular shift 30 min**: 0.15–1.14.
  Ou seja, a separacao por regime RV e' maior que o placebo em 5/5 dias.
- **Nao repete P4** (OAS 120 s discreto / CUSUM): a variante usa diffusion
  maps (espectro/afinidade), nao CUSUM. Ainda assim e' **INCONCLUSIVO_G5**
  (sem alvo direcional, 5 dias, G=5, nao se promove regime sem edge).

### 1.4 BLOQUEADO_DADO — cointegracao/ECM/Johansen cross-asset
- `cache_202612/` so tem **WINZ26** (5 dias). IND, WDO, BOVA11 nao
  existem no cache; nenhum SQL (Onda 1). **Nao inventado.** Cointegracao /
  ECM / Johansen WIN+IND+WDO+BOVA11 = `BLOQUEADO_DADO`.
- Para destravar: exportar ticks/book de IND, WDO e BOVA11 (ou precos de
  fechamento) dos mesmos 5 dias no cache 202612 — a janela comum e' a
  mesma; sem cross-asset nao ha teste.

### 1.5 LACUNA_TEORICA — RQA (recurrence quantification analysis)
- RQA (Zbilut & Webber 1992; Marwan et al. 2007) **nao implementado**
  nesta area. O conceito: matriz de recorrencia `R_ij = 1{d(x_i,x_j) <= ε}`
  (recurrence rate, laminaria, determinismo, tempo de trapping). A falta
  de lib (`pyts`, `rqa`) e a escolha de escopo (3 blocos acima) deixam
  RQA como lacuna teorica. Candidato: aplicar no vetor 20D ou na
  distancia SPD (Affine-Invariant) sobre janelas de 120 s; exige escolha
  do raio ε (quantil) e de `l_min`; nao testado aqui.
- Limitacoes adicionais da area:
  - TDA com n=60 pontos (Rips completo seria O(n^3) em triangulos; n>120
    fica caro em Python puro). Sem lib, H2 nao implementado.
  - nulo TDA por permutacao de colunas e' fraco (destroi so a associacao);
    surrogate por phase-randomization (IAAFT) exigiria scipy (ausente).
  - λmax/MP>1 com `q = p/T ~ 0.0004` (T grande) => a borda MP e' ~1;
    qualquer correlacao real gera outlier — nao e' surpresa; o valor do
    diagnostico esta no loading estavel e no skew lag-1.
  - `scipy`, `sklearn`, `statsmodels`, `matplotlib` ausentes no venv;
    tudo feito com numpy/polars.
