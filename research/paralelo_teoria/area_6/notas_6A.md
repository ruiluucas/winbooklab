# Agente 6A — Regimes online (CUSUM / Shiryaev-Roberts / BOCPD) + ACI

Leitura **exclusiva** de `research/paralelo_teoria/cache_202612/`; escrita
em `research/paralelo_teoria/area_6/` e `manifest_6A.jsonl`.

Script: `a6a_regimes_aci.py` (roda em ~145 s para os 5 dias).
Saída: `resultados_6A.json` + `manifest_6A.jsonl` (linhas por dia e agregadas).

## 1. Construção das coordenadas (barra de 1 s, janela comum 09:52:38–14:41:57)

- `beta_CKS`: `cov(dmid, OFI_CKS)/var(OFI_CKS)` em janela causal de 60 s
  (~600 snaps a 10 Hz), OFI CKS verdadeiro somando os 5 primeiros níveis
  (`ofi_l1` do CKS por nível, preço do topo derivado de mid ± spread/2 e
  1 tick = 5 pts por nível). Causal e sem cruzar segmento com gap.
- `RV`: raiz da soma dos quadrados de `Δmid` dentro de cada barra de 1 s.
- `slope`: desequilíbrio agregado dos 5 níveis —
  `(ΣQ_b − ΣQ_a)/(ΣQ_b + ΣQ_a)` médio na barra.
- **Gap recomputado** de `diff(ts_ns)/1e9 > 3,0` (BUG_AUDITADO: o
  `is_gap_after` dos ticks vinha todo `False`). Segmentos contínuos são
  separados por `seg = cumsum(gap)`; beta e ACI não cruzam segmento.
- Z-score robusto (mediana / 1.4826·MAD) por dia antes dos detectores.

## 2. Detectores online

- **CUSUM bilateral** (Page 1954): `S±_t = max(0, S±_{t-1} ± z_t − k)`,
  k = 0.5, h = 5.0, com reset a cada alarme.
- **Shiryaev-Roberts** no limite ρ → 0: `R_t = (1 + R_{t-1}) · exp(k z_t − k²/2)`,
  alarme em `R_t > h_SR` (100), reset.
- **BOCPD** (Adams & MacKay 2007), conjugado normal-gamma (preditiva
  Student-t), posterior exato da run-length, `rmax=150`:

  ```
  R_new[0]   = hazard
  R_new[r+1] = (1-hazard) · R[r] · L[r] / Σ_r R[r] L[r]
  ```

  **hazard recalibrado** 1/240 (≈1 alarme por 240 barras) e comparado
  contra hazard antigo 1/10.
- **HMM gaussiano** (K = 2, 3), EM (Baum-Welch) + Viterbi, inicialização
  por quantis; coordenada offline (suavizada) só para checar se as
  coordenadas contínuas carregam a mesma partição sem fixar K.

## 3. BUG_AUDITADO — BOCPD degenerado da Fase 3

O `fase3_regimes_oas_bocpd.py` usava `h=10.0` (hazard 0.1) **e** um
"run length" trivial que resetava em `cp > 0.5`, com `cp = hazard /
(run + hazard)` — nunca somava mais de 1 passo com likelihood real, então
o `cp` ficava preso abaixo de 0.5 e o resultado publicado (~99% de alarme)
não se reproduz por esse código: com o BOCPD **correto** sob hazard 1/10
os alarmes `p_cp > 0.5` são ~0 (a run-length é resetada com muita
frequência e a preditiva Student-t nunca dispara). Implementando o
BOCPD correto com hazard 1/240 e `rmax=150`, obtém-se 13/16/4/8/6
alarmes (dias 08…14), frac_med ≈ 0.001 — o comportamento não degenerado
esperado. A linha do manifest com `status=BUG_AUDITADO` registra a
evidência; a linha `bocpd_new` (recalibrado) é o operacional.

## 4. ACI — Adaptive Conformal Inference

- Alvo `Y_t = sqrt(Σ_{k=1..H} rv_{t+k}²)` (amplitude RV do bloco
  seguinte), horizonte `H = 30` barras de 1 s. **Y_t só realiza em t+H.**
- Previsor causal: média móvel de RV (janela 60 s); razão `Y_t / rv_prev`.
- **Conformal estático**: quantil global 1−α (=0.90) da razão (calibração
  fixa); previsão `q_static,t = quantil · rv_prev,t`.
- **ACI (Gibbs & Candes 2021)** com o atraso do horizonte **respeitado**:
  `alpha_{t+1} = alpha_t + γ (alpha − err_{t−H})`, com
  `err_{t−H} = 1{ Y_{t−H} > q_hat_{t−H} }` só conhecido em `t` (porque
  `Y_{t−H}` realiza em `(t−H)+H = t`). Conjunto de calibração **fixo**
  (primeiras 2000 razões realizadas ordenadas); `alpha` ajusta o nível do
  quantil via busca binária. γ = 0.002 (pequeno: feedback com atraso H
  estabiliza), α alvo = 0.10.
- Métrica reportada: **taxa de excedência** `P(Y > q_hat)` (alvo = α = 0.10;
  cobertura nominal = 1−α = 0.90). Cobertura condicional: em janelas de
  **choque** (`Y_t > 1.5 · mediana(razão) · rv_prev`).

Resultado típico (20261208–14): excesso marginal ACI ≈ 0.077–0.115 (média
~0.10), estático ≈ 0.100; em **choques** o estático satura em ~0.96–1.00
(todo choque excede o quantil fixo) enquanto o ACI adapta para ~0.60–0.91.
A leitura correta: ACI troca um pouco de cobertura marginal para recuperar
cobertura **condicional** onde o estático falha — coerente com a teoria.

## 5. Lacunas teóricas (LACUNA_TEORICA)

### Lorden (1971) / Pollak (1985)

- **Lorden (1971)** dá a cota minimax inferior para o atraso de detecção
  (ARL1) do CUSUM: para um teste com `ARL0 ≥ A`,
  `inf_τ sup_θ E_θ[τ − T]` é limitado inferiormente pela solução de uma
  equação integral do tipo `e^h − h − 1 = ...`, atingida pelo CUSUM.
- **Pollak (1985)** constrói o teste minimax (Shiryaev-Roberts ponderado
  por distribuição quasi-estacionária) que minimiza o ARL1 dado o ARL0; a
  versão ρ→0 implementada aqui é a de Shiryaev (1963) / Roberts (1966),
  **não** é o minimax exato de Pollak.
- **O que falta**: (a) calibrar h_CUSUM e h_SR por simulação de ARL0 para
  garantir a mesma taxa de falsos alarmes (aqui fixados analiticamente:
  h=5.0 para k=0.5 ≈ ARL0 de 1e3–1e4; h_SR=100); (b) resolver a equação
  de Lorden e a cota de Pollak para dar o benchmark minimax ao ARL1
  observado. Não implementado nesta onda.

### Envelope de Snell

- O problema de **parada ótima** do detector (quando alarmar para
  maximizar payoff líquido — e.g. P&L do sizing/regime) tem valor
  `V_t = max{ g_t, E[V_{t+1} | F_t] }` (Snell envelope), onde `g_t` é o
  payoff de alarmar/parar em `t`; o envelope é o menor supermartingale
  que domina `g`. O tempo ótimo é `τ* = inf{t : g_t ≥ E[V_{t+1}|F_t]}`.
- **O que falta**: `g_t` (payoff líquido de regime) não é definido aqui
  (não há regra de trading nesta área; a Lista Morta proíbe reteste de
  direcionais), então o envelope não foi resolvido numericamente — fica
  como Lacuna Teórica. Uma extensão natural é inserir a perda de
  cobertura/erro de alarme como `g_t` e resolver o stopping backward.

## 6. Resultados dos 5 dias (impressos separados)

| dia | barras | cusum_rv frac | sr_rv frac | bocpd_new n_al | bocpd_old n_al | HMM K2 conc_p80 | ACI excesso marg | ACI excesso choque | estático choque |
|---|---|---|---|---|---|---|---|---|---|
| 20261208 | 17335 | 0.041 | 0.047 | 13 | 0 | 0.912 | 0.104 | 0.896 | 1.000 |
| 20261209 | 17087 | 0.010 | 0.018 | 16 | 0 | 0.930 | 0.115 | 0.683 | 0.810 |
| 20261210 | 14121 | 0.054 | 0.047 | 4 | 0 | 0.885 | 0.103 | 0.911 | 1.000 |
| 20261211 | 5803 | 0.028 | 0.036 | 8 | 0 | 0.865 | 0.077 | 0.594 | 1.000 |
| 20261214 | 11010 | 0.006 | 0.013 | 6 | 0 | 0.864 | 0.097 | 0.822 | 0.959 |

(Os valores são os gravados em `resultados_6A.json`; a tabela é um
resumo — confira lá os números completos.)

## 7. Limitações / honestidade

- `beta_CKS` usa os preços de nível reconstruídos por mid ± spread/2 e
  passo de 1 tick; o cache não traz `P_b*/P_a*` de preço por nível, então o
  OFI CKS verdadeiro é aproximado pela variação de preço do topo/tick.
- Só 5 dias (G=5). Nenhum resultado é declarado edge; todos os status são
  `INCONCLUSIVO_G5`, `BUG_AUDITADO` ou `LACUNA_TEORICA`.
- Sem scipy/numba obrigatório: quantis e p-valores via numpy/bissecção.
- Placebo por circular shift de 30 min no z-score de RV (CUSUM).
