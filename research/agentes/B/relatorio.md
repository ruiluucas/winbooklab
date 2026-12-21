# Agente B — Fluxo e propagador (B1–B3)

**Data:** 21/12/2026 · **Régua única:** `research/harness/` (LODO 5-fold, purga/embargo 300 s,
custos 2,5 / 7,5, cluster de dia G−1 g.l., horizontes {5, 15, 30, 60} s).
**Dados:** `research/cache_loader.py`, 5 pregões (08, 09, 10, 11, 14/12/2026), janela comum
09:52:38–14:41:58. **Ledger:** `research/trials/B.csv` (15 linhas, B-001..B-015).
**Script:** `research/agentes/B/roda_b.py` (reproduz os 15 trials do zero).

**Veredito curto:** B1 (fluxo) passa **P1** em h=5 e h=15 (IC 0,029 / 0,014, t 12,2 / 7,1,
5/5 dias, bate B1 e B2 do harness), mas **falha P2** (líquido −2,25 e −2,29 pts a 2,5;
bruto 0,26 / 0,21 pts ≪ custo; quantil extremo −1,51 / −1,58). B2 (Hawkes) tem IC
**negativo** (−0,014; 0/5 dias) → rejeitado. B3 (filtro desvio) **não melhora** o fluxo
(ΔIC = −0,004). Nenhum trial passa P1+P2. P4 (DSR com N global = 59) = 0,00 → rejeita.
Conclusão: **previsão sem exploração**.

---

## 1. Hipóteses testadas (ids)

| id | hipótese | preditor | alvo |
|---|---|---|---|
| **B1** | Autocorrelação do fluxo `C(ℓ)~ℓ^−γ`, impacto `G(ℓ)~ℓ^−β`, `β_c=(1−γ)/2`, `desvio=β−β_c` como regime | fluxo agressor assinado por snapshot (`Σ lado·vol` dos ticks em `(bts[k−1], bts[k]]`), **rank causal** (janela 300 snaps) e **lag 1 snapshot** (estritamente causal: usa ticks ≤ `bts[k−1]`) | `Δmid` em h ∈ {5,15,30,60} s, BRUTO |
| **B2** | Hawkes bivariado (compra/venda agressoras, inibição permitida) | desequilíbrio da intensidade condicional `(λ_c−λ_s)/(λ_c+λ_s)`, bins de 1 s, kernel exponencial, Poisson por bin | `Δmid` em h ∈ {5,15} s |
| **B3** | `desvio` de B1 como filtro de regime sobre o fluxo | fluxo de B1 restrito aos blocos (300 s) cujo `desvio` do bloco **anterior** ≥ q80 do treino LODO | `Δmid` em h ∈ {5,15} s |

### Estimativas γ, β, β_c, desvio por dia (lags 1..60 s em grade de 1 s; log-log)

| dia | γ | β | β_c=(1−γ)/2 | desvio=β−β_c | n lags C>0,005 | n lags G>0 |
|---|---|---|---|---|---|---|
| 08/12 | 0,839 | −0,155 | 0,080 | **−0,235** | 27 | 60 |
| 09/12 | 0,677 | 0,671 | 0,162 | **+0,510** | 26 | 32 |
| 10/12 | 0,767 | 0,067 | 0,116 | **−0,049** | 26 | 60 |
| 11/12 | 0,563 | 0,889 | 0,218 | **+0,671** | 28 | 8 |
| 14/12 | 0,895 | 0,014 | 0,053 | **−0,039** | 25 | 60 |

- `C(1)` = 0,15–0,26 (fluxo persistente, metaordens); `C` cruza ~0,005 em ~15–25 s.
- **β fora de [0,2] em 08/12 (−0,155)** — a própria falsificação de B1 manda tratar isso
  como estimação ruim (G é ruidoso: sd bootstrap do β ≈ 0,49, faixa −0,63..+1,12).
- γ estável-ish (0,56–0,90); β **instável** (split-half do 08/12: −0,03 vs −0,08; 09/12:
  +0,01 vs −0,15; 11/12: −0,30 vs +0,35). β_c só depende de γ (razão γ/2).

---

## 2. Tabela de desempenho (regua única; bruto e líquido)

### B1 — fluxo (rank causal, lag 1 snapshot) — `n = 64.933 / 64.887 / 64.812 / 64.663` (5 dias)

| id | h | custo | n_eventos | n_dias | dias positivos | IC | t cluster | bruto (pts) | líq 2,5 | líq 7,5 | p (t) | P1 | P2 | b0_p | B1 ic | B2 p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B-001 | 5 | 2,5 | 64.933 | 5 | **5/5** | **0,0291** | **12,15** | 0,255 | **−2,245** | −7,245 | 0,0003 | **SIM** | não | 0,000 | −0,0017 | 0,000 |
| B-002 | 15 | 2,5 | 64.887 | 5 | **5/5** | **0,0143** | **7,07** | 0,212 | **−2,288** | −7,288 | 0,0021 | **SIM** | não | 0,000 | 0,0016 | 0,000 |
| B-003 | 30 | 2,5 | 64.812 | 4 | 4/5 | 0,0079 | 1,66 | 0,213 | −2,287 | −7,287 | 0,17 | não | não | 0,150 | — | 0,150 |
| B-004 | 60 | 2,5 | 64.663 | 3 | 3/5 | 0,0049 | 1,22 | 0,174 | −2,326 | −7,326 | 0,29 | não | não | 0,300 | — | 0,300 |
| B-005 | 5 | 7,5 | 64.933 | 5 | 5/5 | 0,0291 | 12,15 | 0,255 | −2,245 | **−7,245** | 0,0003 | SIM | não | — | — | — |
| B-006 | 15 | 7,5 | 64.887 | 5 | 5/5 | 0,0143 | 7,07 | 0,212 | −2,288 | **−7,288** | 0,0021 | SIM | não | — | — | — |
| B-007 | 30 | 7,5 | 64.812 | 4 | 4/5 | 0,0079 | 1,66 | 0,213 | −2,287 | **−7,287** | 0,17 | não | não | — | — | — |
| B-008 | 60 | 7,5 | 64.663 | 3 | 3/5 | 0,0049 | 1,22 | 0,174 | −2,326 | **−7,326** | 0,29 | não | não | — | — | — |

IC por dia (h=5): 08 **0,0312** · 09 **0,0228** · 10 **0,0314** · 11 **0,0245** · 14 **0,0357**.
IC por dia (h=15): 08 0,0119 · 09 0,0157 · 10 0,0093 · 11 0,0135 · 14 0,0213.

**Leitura:** o IC é positivo e consistente em 5/5 dias (bate B0: p=0,000; B1 do harness:
IC −0,0017 / +0,0016; B2 pareado: p=0,000). Mas o **bruto** condicional (0,26 / 0,21 pts
média) é **~10× menor que o custo passivo 2,5 pts**; o decil extremo do sinal é que decide
P2 — e lá o líquido continua negativo (extremo h=5: `liq_2_5_longo` = **−1,51**,
`liq_2_5_curto` = **−1,58**; h=15: **−1,43 / −1,62**). P2 = **NÃO**.

### B2 — Hawkes bivariado (desequilíbrio da intensidade; bins 1 s)

| id | h | custo | n_eventos | n_dias | dias positivos | IC | t cluster | bruto | líq 2,5 | líq 7,5 | P1 | P2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B-009 | 5 | 2,5 | 74.547 | 5 | **0/5** | **−0,0144** | −3,00 | 0,0028 | −2,497 | −7,497 | não | não |
| B-010 | 5 | 7,5 | 74.547 | 5 | 0/5 | −0,0144 | −3,00 | 0,0028 | −2,497 | −7,497 | não | não |
| B-011 | 15 | 2,5 | 74.497 | 5 | **0/5** | **−0,0130** | −2,91 | 0,0086 | −2,491 | −7,491 | não | não |
| B-012 | 15 | 7,5 | 74.497 | 5 | 0/5 | −0,0130 | −2,91 | 0,0086 | −2,491 | −7,491 | não | não |

IC por dia (h=5): −0,008 · −0,016 · −0,006 · −0,032 · −0,010 (todos negativos).
Modelo convergiu nos 5 dias (LL máximo, μ_c≈μ_s, a_cc≈a_ss≈0,005–0,02, a_cs≈0, a_bs≈0;
b≈0,02; `deseq` sd 0,0006–0,087). Não há evidência de previsão; o desequilíbrio da
intensidade condicional é levemente **contrário** ao movimento (RF = −0,013, t=−3,0).

### B3 — filtro `desvio` sobre o fluxo (blocos 300 s, desvio do bloco anterior ≥ q80 treino LODO)

q80 do treino por dia: 08 **+0,034** · 09 +0,002 · 10 −0,029 · 11 −0,029 · 14 −0,059.

| id | h | custo | n_eventos | n_dias | dias positivos | IC | t cluster | bruto | líq 2,5 | líq 7,5 | P1 | P2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B-013 | 5 | 2,5 | 8.650 | 5 | 5/5 | 0,0254 | 2,56 | 0,205 | −2,295 | −7,295 | não | não |
| B-014 | 15 | 2,5 | 8.650 | 5 | 4/5 | 0,0088 | 1,97 | 0,122 | −2,378 | −7,378 | não | não |
| B-015 | 5 | 7,5 | 8.650 | 5 | 5/5 | 0,0254 | 2,56 | 0,205 | −2,295 | −7,295 | não | não |

IC por dia (h=5): 08 0,018 · 09 0,021 · 10 0,004 · 11 0,063 · 14 0,020.
**Comparação com o mesmo sinal sem filtro (todos os 64.933 eventos, h=5):**
B1 IC **0,0291** → B3 IC **0,0254** → **ΔIC = −0,0037** (piora). O filtro só recorta n
(8650 = 13,3% dos eventos), não ordena desempenho; a correlação entre `desvio` do bloco
anterior e IC do bloco seguinte é **−0,006** (144 blocos). **Falsificação de B3: ΔIC ≤ 0.**

### P4 — deflação (N global)

N global = 15 (A) + 15 (B) + 14 (C) + 15 (D) = **59**.
DSR da melhor config (B1 h=5, ret = sinal×alvo por observação): **DSR = 0,000** (rejeita:
< 0,95; SR 0,0345 vs Sh[~] 2,339). MinBTL: `sr_hat ≤ Sh[~]` → **anos mínimos ∝ ∞** (nenhum T
supera o ruído de seleção com N=59). PBO/CSCV exige S=16 configs — não aplicável a B
(15 trials); declarado.

---

## 3. Em qual portão parou

- **B1**: parou no **P2**. Passou P1 (IC>0, |t|≥2,0 com G−1 g.l., ≥3/5 dias, p<0,05, acima
  de B1/B2 do harness) **somente em h=5 e h=15**; em h=30/60 P1 já falha (t 1,66 / 1,22).
  O líquido do quantil extremo é **negativo** em 2,5 e 7,5 → P2 não passa. Frase de
  conclusão do pré-registro: **previsão sem exploração**.
- **B2**: parou no **P1** (IC < 0; 0/5 dias). Nenhum ganho; rejeitado.
- **B3**: parou no **P1** (t 2,56 mas p(t, 4 g.l.) = **0,063** ≥ 0,05; p_wild 0,061 → não
  rejeita; e o IC cai vs. B1 sem filtro). O filtro não melhora OOS (ΔIC −0,0037).
  Rejeitado por P1 e pela falsificação da própria B3 (ΔIC ≤ 0).
- **P4**: DSR 0,000 com N=59 → rejeita todas as configurações.

## 4. O que pode estar errado (mínimo 3 itens)

1. **Alinhamento tick↔snapshot e a definição de "fluxo causal".** O fluxo `f_k` soma os
   ticks em `(bts[k−1], bts[k]]`; o snapshot em `bts[k]` já reflete o efeito desses ticks
   (corr(f_k, Δmid_k)=0,27 contemporâneo). Um sinal de trading em `mid[k]` não pode usar
   `f_k`; usei `f_{k−1}` (lag 1 snapshot) por isso. Mas o estimador do propagador (γ, β)
   usou `X_t` no instante t (contemporâneo) — se houver um erro de 1 snapshot nessa
   contagem o β fica deslocado. **β instável (split-half) e β fora de [0,2] em 08/12
   (−0,155) é o sintoma mais forte de estimação ruim.**
2. **Estimativa de β por dia tem ruído da ordem do sinal.** Bootstrap de blocos (30 s) na
   08/12: β sd ≈ 0,49 (faixa −0,63..+1,12), γ sd ≈ 0,10. Portanto `desvio = β − β_c` por
   dia é praticamente sorteio; qualquer conclusão sobre regime a partir do desvio diário
   tem n=5 e erro de ±0,5. O filtro B3 por blocos de 300 s herda esse ruído (γ/β por bloco
   de 300 s são ainda mais instáveis; só ~2/3 dos blocos têm estimativa finita).
3. **O IC do B1 é quase todo o impacto do mesmo intervalo + persistência curta de fluxo.**
   O sinal decai rápido com o lag: corr(f_{k−1}, Δmid_{k+h}) = 0,045 (lag 1) → 0,024 (lag 2)
   → 0,006 (lag 5) → 0,004 (lag 10). O "edge" está nos primeiros 0,1–0,3 s, não em h=5–15 s;
   o IC a h=5 é ~0,03 em Spearman (≈ 0,05 em Pearson), potência de previsão minúscula
   (bruto 0,25 pts), que não paga 2,5 pts de custo. Um erro de arredondamento no tempo dos
   ticks (flag de lado do MT5 — `flags 32/64/96`, 67.859 ticks neutros) pode inflar ou
   zerar esse resíduo.
4. **Sinal unitário construído por rank causal (janela 300 snaps).** O rank usa a janela
   passada do fluxo (não o futuro) — causal — mas é uma escolha minha, não pré-registrada
   como "o preditor" de B1. Uma escolha diferente de escala (sign puro; z-score; fluxo
   bruto) muda o bruto (magnitude) e o P2 sem mudar o IC.
5. **Amostra n=5 dias.** A unidade de independência é o pregão; com G=5, t(G−1 g.l.) tem
   cauda pesada (validado no harness: ~14,5% de |t|≥2 sob H0), e o próprio p_wild (0,061
   em h=5) não rejeita a 5%. O IC positivo em 5/5 dias é evidência fraca (5 pontos).
6. **Ausência de L3/cancelamentos.** O "fluxo" é só agressão (vol×lado do tick); a fluxo
   passiva (cancelamentos/fila) não entra — o Hawkes bivariado fica confundido com
   autocorrelação do próprio fluxo agressor (o a_cc estimado é ~0,005–0,02, quase nulo).

## 5. Trials usados

**15 / 15** (B-001..B-015 em `research/trials/B.csv`, append-only):
B1 = 8 (4 horizontes × 2 custos) · B2 = 4 (2 horizontes × 2 custos) · B3 = 3
(h=5,15 a 2,5; h=5 a 7,5). Nenhum trial fora dos horizontes {5,15,30,60} nem dos custos
{2,5,7,5}. N global para P4 = 59 (A 15 + B 15 + C 14 + D 15).

## Referências de arquivo

- `research/agentes/B/roda_b.py` — reproduce os 15 trials (grava no ledger).
- `research/agentes/B/b2_hawkes.py` — Hawkes bivariado (counts/1 s, kernel exp, inibição).
- `research/agentes/B/common.py`, `explora_b1.py`, `b1_estimativas.json`, `b1_diag.json` —
  estimativas e diagnósticos auxiliares (não gravam no ledger).
- `research/trials/B.csv` — 15 linhas B-001..B-015.
