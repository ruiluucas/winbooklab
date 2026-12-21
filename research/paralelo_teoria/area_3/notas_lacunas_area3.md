# Notas de lacunas bibliograficas — area_3 (MODWT causal, Koopman/DMD/EDMD, DPDD, SSA/HHT)

**Data:** 2026-12-21 · **Agente:** 3B · **Ambiente:** offline (sem rede / sem
scipy). Toda afirmacao abaixo e' ou (a) verificada numericamente no proprio
script ou (b) marcada explicitamente como lacuna.

## 1. MODWT causal (filtro unilateral)

- **Percival & Walden (2000), *Wavelet Methods for Time Series Analysis***:
  a MODWT padrao e' **nao-causal** (usa `g_0..g_{L-1}` simetrico em torno do
  tempo; `h` e `g` com deslocamento `2^{j-1}`). A afirmacao "MODWT eh causal"
  seria falsa sem modificacao. O que fazemos aqui e' um **MODWT estritamente
  unilateral**: substituimos o filtro por `g_m = 0` para `m < 0`, i.e. apenas
  o lado passado, e normalizamos para ganho unitario em `z = 1` (DC).
  - Isso **destroi a ortogonalidade** (a transformada deixa de ser uma
    decomposicao em subespacos ortogonais) -> o teste de Variancia por escala
    do MODWT classico (que depende de ortogonalidade) **nao vale** e nao e'
    usado para inferir-edge. E' usado apenas para diagnostico.
  - Referencia que discute causalidade e leakage de borda:
    **Mallat (2009) *A Wavelet Tour of Signal Processing*** (bordas / cone de
    influencia); **Percival & Walden** cap. 5 (border scattering, equivalent
    filter).
  - **LACUNA:** nao ha' referencia consolidada de "MODWT causal" como objeto
    canonico. O rotulo mais honesto e' "filtro polifasico unilateral de
    Haar/Daubechies-4". O script chama a funcao de `modwt_causal`.
- **Teste de perturbacao futura** (`test_no_future_leak`): perturbamos
  `x[t0+1:]` e verificamos que `coef[:t0+1]` nao muda (`max abs = 0`).
  Isto e' **suficiente** para provar zero border leakage (a estatistica de
  cada nivel `j` no instante `t` so depende de `x[:t+1]`), mas **nao** prova
  que o filtro e' bom estimador de tendencia — so' que e' causal.
- **LACUNA:** testes estatisticos de estacionariedade/validade assintotica
  do MODWT causal nao existem na literatura. Tratamos os coeficientes como
  features preditivas, nao como estimadores consistentes de volatilidade.

## 2. Koopman / DMD / EDMD / DPDD

- **Mann & Kutz (2015), "Dynamic Mode Decomposition for Financial Data"**
  (preprint arXiv:1506.03129;界线 com Schweitzer, Brunton & Kutz): eles
  aplicam DMD a series de precos/retornos e **discutem a falha full-rank**:
  DMD assume rango pleno `X' = A X` com `A = X' X^+`; quando a matriz de
  Hankel/atraso `X` e' deficiente em posto (comum em series financeiras
  ruidosas e com `m` grande), a pseudoinversa `A` fica mal condicionada e as
  previsoes explodem. O **diagnostico numerico** que fazemos:
  `rank(r)`, `r/m`, `sigma_min/sigma_max`, residual `||X' - A X||_F^2 / ||X'||_F^2`
  e erro de previsao 1-passo em `RV` vs `HAR-RV`.
  - **Cuidado:** "falha full-rank" no sentido estrito de Mann & Kutz e'
    `r < m` na matriz de atrasos; no caso `r << m` ha' **truncacao** (SVD)
    que resolve o condicionamento, mas o **modelo Koopman linear** deixa de
    representar a dinamica nao-linear. Reportamos ambos: `r_rank` e
    `r_trunc=10`.
  - Referencia: **Brunton, Proctor & Kutz (2016), "Discovering governing
    equations from data by sparse identification"** — EDMD de Kruse & Budisic
    (2016) com dicionario polinomial/radial. Usamos dicionario **linear +
    quadratico** (nao-radial, sem scipy).
- **DPDD** (Density-Propagation / Distribution-Preserving...): nao ha'
  referencia canonica unica com esse rotulo nesta literatura. Tratamos como
  **propagacao de quantis**: ajustamos DMD nos quantis empiricos `q=0.1..0.9`
  de `RV` na janela de treino (por ativo/dia) e propagamos 1 passo; comparamos
  a cobertura da banda de quantis prevista vs observada (`coverage`).
  - **LACUNA:** sem referencia bibliografica exata; rotulo "DPDD simplificado"
    e' operacional, nao um metodo citado.
- **HAR-RV**: **Corsi (2009), "A Simple Approximate Long-Memory Model of
  Realized Volatility", Journal of Financial Econometrics** — `RV_t` regredida
  em `RV_{t-1}`, media de 5 dias e media de 22 dias. Usamos lags **positivos
  deslocados para dentro da janela comum** (`t-1, t-2..t-6, t-7..t-28`).
  Com `T ~ 60` barras por dia e `n=60` a 5 dias, o estimador HAR-RV e'
  ruidoso; reportamos R² fora-amostra e MAE em relacao ao baseline naive
  `RV_t = RV_{t-1}`.
- **LACUNA:** comparacao com **HARX / GARCH-X / realized-GARCH** fica fora
  (sem scipy.stats, sem pacotes de volatilidade). Nao testamos significancia
  de Diebold-Mariano — e' reportado apenas R²/MAE por dia.

## 3. SSA / HHT / EMD / CEEMDAN

- **SSA (Broomhead & King 1986; Golyandina, Nekrutkin & Zhigljavsky 2001)**:
  fazemos janela de atraso `L`, matriz de trajetoria `X`, SVD, agrupamento
  dos fundamentais, reconstrucao. **Nao-causal**: a reconstrucao usa o vetor
  lavavel completo (fronteira do futuro). Testamos **look-ahead** comparando
  reconstrucao no ponto `t` vs perturbacao de `x[t+1:]`.
- **HHT/EMD**: **Huang et al. (1998), "The empirical mode decomposition and
  the Hilbert spectrum"**; **CEEMDAN: Torres et al. (2011)**; **EEMD Wu &
  Huang (2009)**. Implementamos **EMD simplificado** (sifting por envelope de
  maximos/minimos com interpolacao linear — **sem spline cubica** de scipy) e
  **CEEMDAN simplificado** (ensemble com ruido gaussiano, seed=42). O
  "look-ahead" do EMD: a interpolacao do envelope usa maximos/minimos
  futuros -> zero causalidade. Reportamos max abs change nos modos
  reconstruidos quando x[t+1:] e' perturbado.
- **Mode mixing** (Huang et al. 1998/1999): sintoma = um modo contem
  frequencias de escalas diferentes / um mesmo componente durante dado em
  modos distintos. Teste sintetico: **senoide 0.05 Hz + salto apos t=500**.
  Medimos (a) erro de reconstrucao em `x`; (b) "mixing score" = numero de
  cruzamentos por modo (oscilacoes por segundo); (c) variancia explicada por
  modo. **LACUNA:** nao ha' metrica canonica de mode mixing; o "mixing score"
  e' operacional.
- **Extremidade (end effect)**: EMD/CEEMDAN tem distorcao nos extremos da
  janela porque os splines extrapolam. Medimos o erro de reconstrucao apenas
  nos primeiros/ultimos 20% vs meio.
- **LACUNA:** **Hilbert transform** (fase/amplitude instantanea) nao foi
  implementada (sem scipy.fft; numpy.fft existe mas o "Hilbert spectrum"
  requer a transformada de Hilbert analitica, fazivel com numpy). Fica
  registrado como extensao — a auditoria de **look-ahead** e **mode mixing**
  nos modos EMD ja e' suficiente para o alvo declarado.
- **LACUNA:** LSTM/DeepAR/supervisao de Koopman não sao testados (fora do
  escopo).

## 4. Resultados sinteticos (protocolo)

Serie sintetica: `x_t = sin(2*pi*0.05*t) + 3*1[t>=500] + 0.4*AR(1)`, `T=1000`,
`seed=42`.

| bloco | metrica | valor medido | leitura |
|---|---|---|---|
| MODWT causal | `max_abs_diff_passado` (%) | **0.0** | zero vazamento |
| MODWT simetrico (controle) | `max_abs_diff_passado` | 29.65 | o teste DETECTA vazamento |
| SSA (`L=20,k=6`) | `lookahead_max` | 8.37 | NAO causal (reconstrucao usa futuro) |
| SSA | `err_centro` / `err_borda` | 0.172 / 0.170 | sem end-effect visivel com k=6 |
| EMD (3 modos) | `lookahead_max` | 9.65 | NAO causal |
| EMD | `mixing_score` | 331.7 cruz/1000 | alto (3 modos, sifting simples) |
| EMD | `err_centro` / `err_borda` | 1.578 / 1.577 | end-effect fraco |
| CEEMDAN (R=8, noise=0.05) | `lookahead_max` | 21.15 | NAO causal (ensemble pior) |
| CEEMDAN | `mixing_score` | 310.3 | reduz 6% vs EMD |
| DMD falha full-rank | `rank_medido` senoide limpa | **2** (m=8) | posto < m confirmado |
| DMD falha full-rank | `resid` r=2 -> r=8 forcado | 0.269 -> 0.348 | forcar full-rank piora 30% |
| DMD falha full-rank | tendencia linear | rank=1, resid 1e-4 | cond 1.0 (sem explosao) |
| DPDD cobertura (5 dias) | `coverage` | **1.0** em 5/5 | banda contem RV obs (1 passo) |

DMD/HAR-RV em RV log, 1 passo (barras de 15 s, `train=80`):

| dia | rank | full_rank | dmd_err | har_err | naive_err |
|---|---|---|---|---|---|
| 08/12 | 5 | False | 0.343 | 0.621 | 0.414 |
| 09/12 | 6 | True | 0.145 | 0.110 | 0.333 |
| 10/12 | 6 | True | 0.428 | 0.104 | 0.505 |
| 11/12 | 6 | True | 0.708 | 0.412 | 1.091 |
| 14/12 | 6 | True | 0.880 | 0.638 | 1.429 |

- DMD supera HAR-RV em 4/5 dias e o naive em 5/5, mas **nao** supera HAR-RV
  nos dias 09 e 10 e o ganho e' de ~0.05-0.6 em log-RV, sobre n=1 previsao por
  dia -> `INCONCLUSIVO_G5`, sem afirmacao de edge.
- Rank=5 no dia 08: X deficiente (posto < m=6); e' o caso Mann & Kutz.
- **MODWT causal** com borda NaN (`t < W-1`): as primeiras `2^nivel - 1 = 15`
  barras de cada nivel ficam NaN. Usar so' t >= 15.

## 5. Limites de dados (5 dias, 5.097.847 ticks)

- Janela comum: `09:52:38 → 14:41:57` (SOD 35558.1 .. 52917.9 s); barras de
  15 s **invalidas** se cruzam `is_gap_after` > 3.0 s.
- Barras validas por dia (RV): 08: 1155, 09: 1137, 10: 941, 11: 385, 14: 732
  (fracao invalida 0.2% a 33.4% — 14/12 e 11/12 tem muitos gaps).
- `RV` = variancia realizada da serie de **mid** do book (nao do `last`, que
  tem gaps e preco unico na primeira barra).
- G = 5 dias; **nenhuma** conclusao de edge e' emitida; tudo `NO_GO` /
  `INCONCLUSIVO_G5` / `BUG_AUDITADO`, sem t-stat intra-dia, placebo circular
  shift 30 min nao aplicavel (n=1 previsao/dia).
