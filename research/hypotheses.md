# Pré-registro de hipóteses — Fase 1 (21/12/2026)

**Missão:** existe, no book do WIN, informação que prevê o movimento do
mid-price em horizonte `h` com magnitude condicional MAIOR que o custo, fora
da amostra, de forma consistente ENTRE DIAS?

**Base congelada:** WINZ26, 5 pregões (08, 09, 10, 11, 14/12/2026), book
`BID 0..9 / ASK 10..19`, ticks sanitizados (`sanitizacao.py`), janela comum
`09:52:38.1 → 14:41:57.9` (SOD_LO..SOD_HI = 35558.1 .. 52917.9).
Custos ida e volta: **2,5 pts (passivo)** e **7,5 pts (agressivo)**.
*(APROVADO pelo Rui em 21/12: usam-se exatamente 2,5 / 7,5 da missão —
não os 2,56 / 7,56 de `sanitizacao.py`.)*

**Baselines (APROVADO pelo Rui em 21/12, adaptados aos 5 dias):**
B0 = sinal aleatório (1.000 repetições); **B1 = média por hora do bloco
de treino (4 dias)** (a "média móvel 22 dias" não existe com 5 pregões;
substituída pela média por hora do treino, sem vazamento); B2 = controle
pareado por hora + drift + dia (mantido).

**Horizontes pré-registrados (únicos e definitivos):** `h ∈ {5 s, 15 s,
30 s, 60 s}`. Nenhum outro, nunca.

**Unidade de independência:** o PREGÃO. Inferência por cluster de dia
(t com G−1 g.l.); Wild Cluster Bootstrap se G ≤ 20.

**Letra morta que NÃO se re-testa** (encerrado em ciclos anteriores, ver
`historico_pesquisa.md`): A9, absorção, sweep, exaustão L1, `>50 ct`, filtro
C por microprice, F1–F5, PC2/momentum, volume bars, volume profile,
entropia/TE, ML tabular, R(τ)/z-score, relógio de barras. Se uma hipótese
abaixo colidir com uma dessas, a **nova** formulação (com preditor/alvo
diferente) é a que vale.

**Critério de sucesso numérico (todos, por hipótese):**
1. **P1** — IC (Spearman) médio > 0 com t por cluster significativo
   (|t| ≥ 2,0, G−1 g.l.), positivo na maioria dos dias (≥ 3/5), e **acima
   de B1/B2 fora da amostra**; IC > 0 mostra a diferença entre explicar
   (OFI contemporâneo) e prever.
2. **P2** — tabela por quantil do sinal: `n_eventos`, `n_dias`, retorno
   médio, líquido em 2,5 e 7,5. O movimento esperado condicional (média do
   decil extremo) **excede o custo** (≥ 2,5 pts líquido passivo, ≥ 7,5 ativo).
   Se não, a conclusão é "previsão sem exploração".
3. **P3** — execução passiva conservadora (agente C): líquido > 0 em dias de
   alta, baixa e lateral; reportar a queda bruto → passivo conservador.
4. **P4** — deflação com o N global: DSR < 0,95 rejeita; PBO > 0,3 rejeita;
   MinBTL declarado.
5. **Auditor** — não foi quebrado por reprodutibilidade, vazamento,
   contabilidade de custo, instabilidade por dia, placebo embaralhado,
   ou cascata de posição única.

**Critério de falsificação:** qualquer um dos 5 acima falha → hipótese
REJEITADA (não "inconclusiva" por omissão). Se o problema for amostra
faltando (ex.: n < 30 eventos em ≤ 2 dias), reportar **DADOS INSUFICIENTES**
com o número exato de pregões que faltam.

**Regras gerais:** causalidade (feature em t usa só dados ≤ t); bruto e
líquido com n_eventos/n_dias/dias positivos; sem subgrupo post-hoc; sem
"melhor de K recortes"; resultado bom demais = BUG até provar contrário
(listar as 3 causas mais prováveis); proibido rede neural profunda,
indicadores fora da lista, otimização fina de limiares, dependências novas.

**Orçamento:** máximo **15 trials por agente** de frente (`research/trials/
<agente>.csv`, append-only, IDs `A-001`, `A-002`...). O N que vale para
DSR/PBO é o TOTAL de todos os agentes.

---

## AGENTE A — OFI/MLOFI e desequilíbrio

**A1 — OFI de topo é preditivo acima do contemporâneo?**
- Preditor: `OFI_L1` acumulado em `h` (Cont-Kukanov-Stoikov: Δbid_qty nas
  mudanças de preço do bid − Δask_qty no ask; 5 níveis de topo no MLOFI5).
- Alvo: `Δmid` futuro em `h` (mid[t+h] − mid[t]).
- Critério: P1 (IC > B1/B2), P2 (decil extremo > 2,5 pts líquido passivo),
  P4. **Falsificação:** IC médio ≤ 0 ou decil extremo < 2,5 pts.

**A2 — MLOFI (5 níveis) supera o OFI de topo?**
- Preditor: `MLOFI5` (OFI somado nos 5 níveis) normalizado por barra.
- Alvo: `Δmid` em `h`.
- Critério: P1–P4; medir ganho incremental sobre A1 (ΔIC fora da amostra).
- **Falsificação:** ΔIC ≤ 0 vs A1, ou P2 não passa.

**A3 — Desequilíbrio `I = Qb/(Qb+Qa)` (nível 0) adiciona ao OFI?**
- Preditor: `I` no topo, normalizado (0..1); `I − 0,5` como sinal.
- Alvo: `Δmid` em `h`.
- Critério: P1–P4; teste bivariado com OFI (incremental).
- **Falsificação:** adhesão nula ao OFI (colinearidade) ou P2 falha.

**A4 — `microprice − mid` prevê acima de `h = 5 s`?**
- Preditor: `micro = (Qa·bid + Qb·ask)/(Qb+Qa) − mid`, causal.
- Alvo: `Δmid` em `h`.
- Critério: P1–P4. *Nota: a versão 0 ms já morreu em latência 200–500 ms
  (Fase 2); aqui o teste é OOS com purging/embargo e custos 2,5/7,5.*
- **Falsificação:** IC fora da amostra não sobrevive a B1/B2, ou P2 falha.

**A5 — `β_t` do Kalman 1D (CKS) é regime (não preditor de direção).**
- Preditor: `beta_CKS = cov(Δmid, OFI_CKS)/var(OFI_CKS)` em janela 60 s
  (mesma definição da Fase 1/validação; OFI CKS real 5 níveis).
- Alvo: `|Δmid|` (magnitude) e `RV`; **não** direção. Testa se o regime
  de `beta_CKS` condiciona A1–A4 (bivariado).
- Critério: P1–P4 como moderador (o ganho de A1–A4 no quantil de beta).
- **Falsificação:** nenhum ganho condicional OOS, ou ganho só em 1 dia.

---

## AGENTE B — Fluxo e propagador

**B1 — Autocorrelação do fluxo `C(ℓ) ~ ℓ^(−γ)` e impacto `G(ℓ) ~ ℓ^(−β)`**
- Preditor: estimação de `γ` e `β` por dia (regressão log-log das
  C(ℓ)/G(ℓ) medidas em lags 1..300 s); `β_c = (1−γ)/2`; `desvio = β − β_c`.
- Alvo: `desvio` como indicador de regime (tendência se β<β_c, reversão se
  β>β_c) — condiciona A1/A2 num teste de terceira dimensão.
- Critério: P1–P4 no subconjunto de dias/casos de `desvio` alto vs baixo;
  reportar `γ`, `β`, `β_c` por dia.
- **Falsificação:** `desvio` não ordena o desempenho de A1/A2, ou Γ/β
  estimados fora do plausível (β fora de [0, 2]) — sinal de estimação ruim.

**B2 — Hawkes bivariado (compra/venda agressoras, com inibição)**
- Preditor: intensidade estimada `λ` do Hawkes bivariado (α, β, μ) —
  probabilidade de próxima agressão no lado; testar a intensidade
  condicional e o desequilíbrio das duas intensidades.
- Alvo: `Δmid` em `h`.
- Critério: P1–P4.
- **Falsificação:** IC ≤ B1/B2; ou o modelo não converge em ≥ 2 dias.

**B3 — Desvio `β − (1−γ)/2` como filtro de regime para o fluxo**
- Preditor: o `desvio` de B1 aplicado como filtro (só opera quando
  `desvio` está no quantil extremo, ajustado no treino LODO).
- Alvo: `Δmid` em `h` (o mesmo de A1/A2, condicionado).
- Critério: P1–P4; comparar com o mesmo sinal sem filtro.
- **Falsificação:** filtro não melhora OOS (ΔIC ≤ 0) ou melhora só 1 dia.

---

## AGENTE C — Execução passiva e fila

**C1 — Probabilidade de execução (fill) da ordem passiva**
- Preditor: para ordem passiva no topo real (BID0 compra / ASK10 venda),
  probabilidade de fill em até 5 s (fila conservadora: cancela saem do
  fim; só preenche se o volume consumir toda a fila à frente ou o preço
  atravessar).
- Alvo: indicador de fill (0/1) e o `Δmid` condicional (seleção adversa).
- Critério: reportar fill rate por quartil de agressão; se o fill for
  ≤ 0,85 em todos os quartis, a passiva não é utilizável.
- **Falsificação:** fill muito baixo (≤ 0,5) ou seleção adversa crescente
  e significativa com o volume à frente.

**C2 — Seleção adversa por quartil de rajada de mensagens**
- Preditor: quartis de rajada (100 ms / 1 s) antes da ordem, no treino
  LODO; `C_SA = mid(t+1 s, +5 s, +30 s) − preço de execução` (sinal
  positivo = perna a descoberto).
- Alvo: `C_SA` em 1, 5, 30 s.
- Critério: P2/P4; monotonia dos quartis (q3 > q0 significativa).
- **Falsificação:** sem monotonia (como no Agente 4 anterior, plano).

**C3 — Captura de reversão de desequilíbrio com execução passiva**
- Preditor: desequilíbrio do topo (`I − 0,5`) extremo (p90 do treino),
  sinal CONTRÁRIO (capturar a reversão, vendendo no ask quando `I` alto).
- Alvo: `Δmid` em `h` com execução passiva conservadora (P3).
- Critério: P1–P4; líquido > 0 em dias de alta, baixa e lateral.
- **Falsificação:** líquido ≤ 0 sob fila conservadora, ou o sinal só
  funciona no ativo (7,5) e não no passivo (2,5).

**C4 — Sensibilidade da execução à expiração (2/5/10/15 s)**
- Preditor: mesmo sinal de C3, variando a expiração da ordem passiva.
- Alvo: fill e `Δmid` em `h` por expiração.
- Critério: P1–P4; relatar a grade inteira (2, 5, 10, 15 s) — sem
  "melhor de K"; o ponto escolhido é o pré-registrado (5 s).
- **Falsificação:** o ganho só aparece em expiração não pré-registrada
  (10/15 s) → artefato de seleção.

---

## AGENTE D — Regimes e não-equilíbrio

**D1 — Irreversibilidade temporal (KL / HVG in/out) como filtro**
- Preditor: assimetria temporal do fluxo/preço (KL forward-backward ou
  grafo de visibilidade horizontal, in/out degree) — mede quão
  "irreversível" o processo está na janela; filtro de condicionamento.
- Alvo: `Δmid` em `h` (o mesmo sinal de A1/A2, condicionado a
  irreversibilidade alta vs baixa).
- Critério: P1–P4; só vale se **melhorar o líquido fora da amostra** de
  A/B/C (Δ líquido > 0 no mesmo sinal, sem filtro vs com filtro).
- **Falsificação:** não melhora OOS, ou melhora só em 1 dia.

**D2 — Detecção sequencial de mudança (CUSUM / BOCPD) como regime**
- Preditor: alarme de mudança de regime (CUSUM sobre `RV` ou `Δmid`;
  BOCPD com hazard pré-registrado — **não** degenerado: relatar a
  distribuição de changepoints e recusar se > 90 % das barras for alarme).
- Alvo: `Δmid` em `h` após o alarme (condicionado).
- Critério: P1–P4; só vale se melhora A/B/C fora da amostra.
- **Falsificação:** BOCPD degenerado (como na Fase 3, ~99 % changepoint) →
  hipótese morta por construção; CUSUM sem alarmes → DADOS INSUFICIENTES.

---

## Saídas por agente (`research/agentes/<X>/relatorio.md`)

1. Hipóteses testadas (ids).
2. Tabela: bruto, líquido 2,5 e 7,5, n_eventos, n_dias, dias positivos/total,
   t por cluster, comparação com B0/B1/B2.
3. Em qual portão parou e por quê.
4. O que PODE estar errado (mínimo 3 itens).
5. Trials usados do orçamento.

## Relatório consolidado (orquestrador, `research/consolidado.md`)

Matriz agente × portão (PASSOU / NÃO PASSOU / QUEBRADO pelo auditor /
DADOS INSUFICIENTES); N global e DSR/MinBTL/PBO com esse N; veredito único:
**"candidato a alpha"**, **"previsão sem exploração"** ou **"dados
insuficientes (faltam X pregões)"**; perguntas ao Rui.

## Critério final

Só é candidato a alpha o que, simultaneamente: bate B1/B2 fora da amostra;
é positivo líquido sob fila conservadora; é positivo na maioria dos dias com
inferência por cluster; NÃO foi quebrado pelo auditor; e sobrevive ao DSR
com o N global. Qualquer outra coisa é "não demonstrado".
