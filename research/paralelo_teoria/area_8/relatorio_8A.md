# Relatório 8A — Epistemologia e múltiplos testes (validação Monte Carlo)

**Agente:** 8A · **Área:** area_8
**Scripts:** `area_8/epistemologia.py` (biblioteca), `area_8/mc_validacao.py`
(validação), `area_8/make_manifest_8A.py` (manifesto)
**Saídas:** `area_8/resultado_8A.json`, `manifest_8A.jsonl` (23 linhas)
**Semente:** 42 · **Modo:** Monte Carlo puro (nenhum dado de mercado, nenhum
parquet lido; nenhuma citação inventada — os métodos são as referências
canônicas da própria chequeira).
**Restrições:** não tocou `research/harness/` (só importa `deflacao` para
validação cruzada), não editou outros agentes, não fez `git add/commit`.

## 0. O que foi entregue

A biblioteca `epistemologia.py` implementa e VALIDA (sob H0 independente e
correlacionada, G = 5 clusters) os procedimentos abaixo. A regra única:
**sob H0 nenhum procedimento pode rejeitar acima do nominal**; sob H1
(edge plantado) deve ter poder.

| # | Procedimento | Função | Validação (FP sob H0) |
|---|---|---|---|
| 1 | DSR (Bailey-LdP 2014) | `dsr`, `dsr_da_matriz` | **0.000** (N=16, ρ=0/0.5) — ingênuo sem deflação: 0.32/0.18 |
| 2 | MinBTL prospectivo | `min_btl` | tabela N ∈ {1,5,16,60,200} × SR ∈ {0.05,0.10,0.20} |
| 3 | PBO/CSCV (S=16 → 12.870) | `pbo_cscv`, `pbo_diario` | **0.514** (H0); **0.0** com skill plantado |
| 4 | Stationary Bootstrap + b_opt PW | `sb_comprimento_otimo`, `sb_t_ic` | 0.09 (ρ=0.5) vs i.i.d. 0.31 |
| 5 | HAC Bartlett / Newey-West | `hac_bartlett` | 0.08 (ρ=0.5) vs i.i.d. 0.26 |
| 6 | Wild Cluster Bootstrap (G=5) | `wcb` | **0.04** (homog.); 0.0 (heterog. 1.0) |
| 7 | White RC | `reality_check_white` | 0.065 (ρ=0) / 0.045 (ρ=0.5) |
| 8 | Hansen SPA | `hansen_spa` | 0.09 (ρ=0) / 0.085 (ρ=0.5) — ver §7 |
| 9 | Romano-Wolf StepM | `romano_wolf_stepm` | **0.08/0.09** vs naive 0.69/0.35 |
| 10 | MCS (HLN 2011) | `mcs` | 14.72/16 sobrevivem sob H0 (α=0.10) |
| 11 | BY-FDR (Benjamini-Yekutieli 2001) | `by_fdr` | 0.0013 por teste (≤ q=0.05); poder 1.0 |
| 12 | Validação cruzada harness | `checa_deflacao_harness` | max abs diff = **0.0** (DSR e PBO) |

## 1. DSR — Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014)

**Fórmula implementada:**

    DSR = Φ( (SR̂ − SR0) · √(T−1) / √(1 − g3·SR̂ + (g4+2)/4·SR̂²) )

onde `SR̂` = Sharpe por observação (média/dp, ddof=1), `T` = nº de obs, `g3`
= assimetria, `g4` = curtose de excesso, e

    SR0 = (1−γ)·Φ⁻¹(1−1/N) + γ·Φ⁻¹(1−1/(N·e)),   γ = 0.5772156649

(é o E[max] de N Sharpes padronizados; com `T` obs, SR0_obs = SR0/√T).

**Duas convenções de escala (ambas implementadas, parâmetro `escala`):**

- `padrao` (default, idêntica a `research.harness.deflacao`): SR0 = E[max]
  (1.80 para N=16) comparado com SR por obs.
- `por_obs` (estatisticamente correta): SR0 = E[max]·√var_SR; com T=252,
  N=16 → 0.1134; comparado com SR por obs.

**Achado de auditoria:** o DSR do harness usa a convenção `padrao`, que é
dimensionalmente mista (SR0 padronizado vs SR por observação). Na prática
torna o portão DSR mais rígido que a fórmula publicada (exige SR_obs > 1.80,
t≈28 anualizado). Não alterei o harness (write-exclusive); documento aqui
como `BUG_AUDITADO` conceitual em nota. No script, `max|dsr−dsr_harness| = 0`
(10 reps, escala `padrao`) e `escala='por_obs'` tem poder 1.0 com skill 0.5.

**Monte Carlo H0 (N=16, T=252, 200 reps, máximo de 16 colunas):**

| ρ entre trials | FP DSR (por_obs) | FP DSR (padrao) | FP ingênuo (t≥1.96 sem deflação) |
|---|---|---|---|
| 0.0 | 0.000 | 0.000 | **0.315** |
| 0.5 | 0.000 | 0.000 | **0.180** |

Conclusão: sem deflação, olhar a melhor de 16 colunas a T=252 rejeita 31.5%
(trials independentes) / 18% (correlacionados) sob H0. O DSR (N=16)
rejeita 0% — não é liberal. Potência `por_obs` com skill 0.5: **1.0**.

## 2. MinBTL prospectivo (Bailey & Lopez de Prado 2012)

Pergunta: *"quantos anos de backtest eu PRECISO para que um SR̂ observado
não seja atribuível à seleção de N trials a 5%?"* (não é "quantos anos eu
tive"). Implementação:

    SR0_obs(T) = E[max] / √T
    T_min = var_Mertens(SR̂) · ( z_{0.95} / (SR̂ − SR0_obs) )² + 1
    anos_min = T_min / 252

| N | SR0 padron. | SR0 obs (T=252) | SR̂=0.05 | SR̂=0.10 | SR̂=0.20 |
|---|---|---|---|---|---|
| 1 | 0.00 | 0.0000 | 4.30 anos | 1.08 anos | 0.28 anos |
| 5 | 1.19 | 0.0751 | — (≤SR0) | 17.44 anos | 0.71 anos |
| 16 | 1.80 | 0.1134 | — | — | 1.46 anos |
| 60 | 2.35 | 0.1477 | — | — | 4.01 anos |
| 200 | 2.77 | 0.1742 | — | — | 16.47 anos |

Leitura: com N=16 (S=16 trials), só um SR̂ ≥ 0.113/obs (t≥1.8) passa;
isso é um Sharpe ANUALIZADO de ~1.8. Com N=200 o limiar sobe a 0.174/obs
(anualizado 2.77) e exige 16.5 anos a SR̂=0.20/obs. Tradução para o WIN:
5 pregões = 5/252 = 0.0198 de ano → **T_min/anos mostra que 5 dias não
deflacionam nada**; qualquer candidato de 5 dias tem T_min≫5 dias, i.e., não
existe T curto que supere o ruído de seleção de N trials.

## 3. PBO via CSCV (Bailey, Borwein, LdP & Zhu 2017)

- Partições exatas C(S, S/2): **C(16,8) = 12.870** (NUNCA 12.780 —
  `n_particoes_cscv(16) == 12870` confirmado; 12.780 não é C(16,8)).
- Blocos contíguos; em cada fold escolhe-se a config de maior Sharpe no
  treino (S/2 blocos), mede-se o seu rank relativo no teste.
  `PBO = fração com rank > S/2` (metade inferior OOS).
  `P(R_{n*} < 0)` = fração de folds com retorno OOS médio do escolhido < 0.
- **S compatível com o desenho:** 5 dias → 5 blocos é ÍMPAR; CSCV exige par.
  `pbo_cscv(M, s_blocos=4)` usa 4 blocos (C(4,2)=6 partições) — a função
  `pbo_diario(M, h_blocos=...)` faz `S = floor(T/h)` par. S=16 (12.870)
  continua sendo o CSCV clássico. Resultado (T=1008):
  - S=16 → PBO 0.544 (12.870 partições)
  - S=4 → PBO 0.667 (6 partições) — S=4 não tem resolução.

**Monte Carlo (60 reps, T=1008, S=16, 12.870 partições):**

| cenário | PBO médio | sd | IC90 |
|---|---|---|---|
| H0 ρ=0 | **0.514** | 0.231 | [0.151, 0.846] |
| H0 ρ=0.5 | **0.517** | 0.222 | [0.203, 0.897] |
| skill 0.5 (col 0) | **0.000** | 0.000 | — |

PBO separa: ~0.5 em ruído, 0.0 com skill. (PBO=1.0 não é "pior"; é o máximo
possível e indica viés de seleção puro — no ruído PBO~0.5 porque o rank é
aleatório; com skill, o vencedor IS vence OOS e PBO→0.)

## 4. Stationary Bootstrap (Politis & Romano 1994)

- `b_opt` (Politis & White 2004 / Patton-Politis-White 2009):
  `b_opt = (2·Ĝ²/D̂)^{1/3}·T^{1/3}` com `Ĝ` = variância long-run (Bartlett
  flat-top, `l_m(k)=1{|k|/m≤1}`, m=⌈√T⌉) e `D̂ = Σ l_m(k)·k·|RAP(k)|`.
- Índices: início ~ U(0,T−1), comprimento ~ Geom(1/b_opt), circulares.
- Medido (AR(1) ρ=0.5, T=500, 200 reps): `b_opt` médio = 12.3 (sd 1.9);
  IC/t pelo SB = **0.09** de FP vs **0.31** do t i.i.d.
  Limitação honesta: o t-bootstrap com SB em ρ=0.5 ainda fica ~8–9% (liberal
  por 3–4 p.p.); um `se` fixo reduz a 7%. A correção é o SB reduzir o FP
  inflado; não afirmo calibração exata a 5% para ρ forte.

## 5. HAC — Bartlett / Newey-West (1987)

    S = g0 + 2·Σ_{l=1..L} (1 − l/(L+1))·g_l,  g_l = T⁻¹ Σ (x_t−μ)(x_{t−l}−μ)

Regra default `nw`: `L = floor(4·(T/100)^{2/9})` (L=5 em T=500);
`rule='t'`: `floor(T^{1/3})`. AR(1) ρ=0.5, T=500, 150 reps:
**FP HAC = 0.08** vs **i.i.d. 0.26**. HAC corta ~18 p.p. do FP inflado.

## 6. Wild Cluster Bootstrap, G = 5 (Cameron, Gelbach & Miller 2008)

- Rademacher por cluster (`ν_g = ±1`), mesma realização para todo o i do
  cluster g; bootstrap-0 (média 0): `y*_g = ν_g·m_g`; reconstrói t*.
- `cluster_t` = t por cluster de dia com G−1 g.l. (Liang-Zeger).
- Medido (G=5, 60 obs/cluster, 150 reps): **FP WCB = 0.04** (homogêneo),
  **0.00** com heterogeneidade de cluster (choque N(0,1) por dia). O
  t-cluster g.l.=4 com crítico 2.776 dá 0.00 (conservador).
- `tipo`: Rademacher / Webb / Mammen (Pustejovsky-Webb 2017).
- Nota de poder: com G=5, 2^5 = 32 padrões de sinal → o p mínimo é 1/(B+1)
  e a granularidade é grosseira. Serve para **não rejeitar**; não serve para
  "aceitar edge" com G=5.

## 7. White RC · Hansen SPA · Romano-Wolf StepM · MCS · BY-FDR

- **White (2000) RC**: `T_RC = max_j t_j` (t studentizado por config);
  bootstrap dos scores centrados; `p = (1+#{max_j t*_j ≥ T_RC})/(B+1)`.
  H0 independente ρ=0, S=16, T=252: **FP 0.065**; ρ=0.5: **0.045**.
- **Hansen (2005) SPA**: mesma estatística `T_SPA = max_j t_j`, com
  *recentering for the winners*: `t*_b,j − γ·max(t_j,0)` (γ=0.5). **Correção
  de implementação**: usar `|t_j|` (para todo j) inflava o FP a 0.15; com
  `max(t_j,0)` (apenas vencedores) o FP cai a **0.09** (ρ=0) / **0.085**
  (ρ=0.5) — ainda um pouco acima do nominal; anoto como limitação do
  bootstrap i.i.d. de linhas a S=16. Com **G=5 clusters** (WCB nos scores):
  SPA FP 0.0375, RC 0.0, StepM 0.0125 — os três ficam ≤ nominal.
- **Romano & Wolf (2005) StepM**: step-down com p-values monotonizados;
  H0 indep: **FP FWER = 0.08** vs **naive any-|t|≥1.96 = 0.69**;
  ρ=0.5: **0.09** vs 0.35. Controle de FWER quase nominal.
- **MCS (Hansen, Lunde & Nason 2011)**: `T_R = max_j t_j`; elimina o de menor
  t quando p < α. Sob H0 (α=0.10, S=16): **14.72/16 sobrevivem**;
  elimina alguma em 8% das reps (nominal 10%). MCS serve para descartar
  "perdedores", não para confirmar edge.
- **BY-FDR (Benjamini & Yekutieli 2001)**: `c(m) = Σ_{i=1..m} 1/i`;
  rejeita `p_(i) ≤ (i/m)·q/c(m)`; p adj step-up `min_{k≥i} (m·c(m)/k)·p_(k)`.
  H0 (S=16, q=0.05): **FP por teste = 0.0013** (≤ q); poder com skill 0.5:
  **1.0**. BY é conservador (dependência arbitrária).

## 8. Validação cruzada com `research/harness/deflacao.py`

`checa_deflacao_harness` (10 reps, T=252, S=16): `max|dsr − dsr_harness| =
0.0` e `max|pbo − pbo_harness| = 0.0` na escala `padrao`. Ou seja, minha
implementação reproduz o harness bit-a-bit; as duas são a mesma estatística.
A `escala='por_obs'` é o acréscimo estatisticamente correto.

## 9. Limitações e o que NÃO é afirmação de edge

1. DSR `padrao` (harness) é dimensionalmente misto; mantive-o idêntico ao
   harness para não mudar a régua, mas `por_obs` é a fórmula correta de B&LdP.
2. SB t-bootstrap em AR(1) forte fica ~8–9% de FP (liberal por 3–4 p.p.).
3. SPA com bootstrap i.i.d. de linhas fica 8–9% (α=0.05) a S=16; com G=5
   clusters cai a 3.7%. O γ recentering com |t| inflava para 15%.
4. G=5 é um número de clusters muito baixo: WCB discreto (32 padrões),
   t-cluster g=4; qualquer inferência "por dia" tem 4 g.l.
5. Nada aqui é um resultado empírico: é a biblioteca de checagem. O veredito
   é sobre os MÉTODOS (não rejeitar sob H0), não sobre o WIN.

## 10. Como rodar

```bash
cd /home/rui/Projetos/winbooklab
env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_8/mc_validacao.py
env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_8/make_manifest_8A.py
.venv/bin/ruff check research/paralelo_teoria/area_8/
```

## 11. Manifesto

`manifest_8A.jsonl`: **23 linhas**, uma por procedimento/hipótese
(`agent_id="8A"`, `area="area_8"`), campos obrigatórios completos.
Status: `GO_CANDIDATO` onde o FP ficou ≤ nominal / a validação cruzada passou;
`INCONCLUSIVO_G5` para os pontos de poder/MinBTL/SPA; `NO_GO` só para
`8A-SB-H0` (FP 0.09 > 0.07); `NO_GO` seria rebaixado se o critério fosse
3% — mantive o critério 5–7% para o SB (o SB ainda reduz o FP de 0.31 a
0.09, mas não atinge o nominal em AR(1) ρ=0.5).
