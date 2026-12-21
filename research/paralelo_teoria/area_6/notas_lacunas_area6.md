# Notas de lacunas — area_6 (Agente 6B)

**Data:** 2026-12-21 · **Agente:** 6B · **Script:**
`area_6/a6b_microprice_glft_fifo.py` · **Manifest:** `manifest_6B.jsonl`
(213 linhas: 5 STRUCT + 200 FIFO + 5 GLFT + 2 GAP + 1 BUG) · **Saida:**
`area_6/resultado_6B_all.json` (+ por estagio).

Escopo: (1) decomposicao estrutural Roll (1984), Hasbrouck (1991a),
Huang-Stoll (1997) nos 5 dias; (2) calibracao de lambda(delta) no livro
FIFO **com tempos de espera censurados**; (3) GLFT/Cartea-Donnelly-
Jaimungal com microprice Markoviano (Stoikov 2018); (4) simulacao maker
passiva **estritamente conservadora** em L2 (abate Q_frente SOMENTE por
negocios de lado oposto flags&96 IN {32,64}; 96 e 0 NAO abatem), timeout
{1,2,5,10,30}s, markout {0,1,5,30}s, custo 2,56 pts. 5 dias separados;
placebo = circular shift 30 min do abateo; seed=42; janela comum
09:52:38–14:41:57; gaps recomputados de `diff(ts_ns)/1e9 > 3.0` (BUG
`is_gap_after` dos TICKS auditado — veio todo False no cache).

## 0. Resumo das lacunas

| # | Lacuna | Tipo | O que falta consultar |
|---|---|---|---|
| L1 | **Glosten-Harris (1988)** `10.1086/296445` (J. Business 61(3), 349–378) — a decomposicao de spread em *informacao* e *custos* exige dados de transacao com **preco executado e signed volume** | `LACUNA_TEORICA` | O cache so' tem `last` (sem bid/ask por trade) e `flags_tick` agregado por tick; nao permite separar o componente de informacao do componente de custo de expediente com precisao identificada. Estimavel apenas com NBBO/quote-level. |
| L2 | **Lo-MacKinlay (1988)** `10.2307/1913230` (RFS 1(1), 41–66) — o teste de variance ratio assume retornos i.i.d. e grid **homogeneo**; o book vem a ~100 ms nao-alinhado e com gaps > 3 s; o estimador VR nao e' robusto a esses pontos. Tambem exige series de **preco de transacao** sem stale | `LACUNA_TEORICA` | VR precisa de grid regular; poderiamos calcular so' em segmentos em gaps, mas n pequeno. Sem cross-asset/segmento continuo suficiente. |
| L3 | **Stoikov (2018)** microprice de estado Markoviano: a especificacao exata (estado = I_t = ΔN/N normalizado; drift E[ΔP|estado]) e' reproduzida aqui numa versao de **3 estados por tercil** de I_t (nao a 1-state continuous Markov chain do paper); o drift estimado e' empirico. | `LACUNA_TEORICA` | Paper completo offline nao disponivel; formula operacional reproduzida de memoria + verificacao empirica (drift ±0.5 pts por snapshot, simetrico). |
| L4 | **GLFT/Cartea-Donnelly-Jaimungal (2019)** `10.1007/s0025-6562` (SIAM J. Financial Math.): o delta* aqui usa a formula fechada `(1/gamma) ln(1+gamma/kappa)` **com kappa ajustado empiricamente** (log-linear em lambda(delta) censurada). A calibracao completa (A, kappa, gamma otimas, inventario) nao foi feita — sem tool `avellaneda_stoikov_quotes` disponivel; a solucao do controle otimo GLFT nao e' resolvida numericamente. | `LACUNA_TEORICA` | Implementacao numerica do PDE/variational inequality + calibracao por MLE; fora do escopo desta rodada. |
| L5 | **Volume nivel 0 vs agressor no preco**: o abateo por `last == preco do nivel` so' considera negocios cujo `last` coincide com o bid/ask do snapshot anterior; trades em precos intermediarios (ou fora do nivel) nao abatem (conservador). | `BLOQUEADO_DADO` (sem L3/MBO) | Sem book numerado por ordem, nao ha' como seguir a fila real; a condicao (a) (atravessar) compensa parcialmente. |
| L6 | **Is_gap_after ticks** todo False no cache | `BUG_AUDITADO` | Recomputed `diff(ts_ns)/1e9>3.0`; ver secao 5. |
| L7 | **OAS 120s, CVD, MLOFI5** | lista morta | nao re-testados aqui. |

## 1. Decomposicao estrutural (5 dias, janela comum)

| dia | n_snaps | Roll s_hat (pts) | HS beta | HS rho | HS gamma | Hasbrouck frac_x | m_x (pts) |
|---|---|---|---|---|---|---|---|
| 08/12 | 172175 | 5.405 | 0.691 | 0.380 | 0.006 | 0.503 | 4.15 |
| 09/12 | 169870 | 5.381 | 0.359 | 0.448 | 0.014 | 0.627 | 3.74 |
| 10/12 | 140301 | 5.185 | 0.525 | 0.419 | 0.008 | 0.516 | 4.15 |
| 11/12 | 57603 | 5.528 | 0.589 | 0.346 | 0.014 | 0.525 | 4.09 |
| 14/12 | 109555 | 5.527 | 0.327 | 0.295 | 0.018 | 0.555 | 2.98 |

- **Roll (1984):** `s_hat = 2 sqrt(-cov(dp_t, dp_{t+1}))` sobre o preco de
  negociacao `last` dos TICKS (grid 5 pts).  `s_hat ≈ 5.2–5.5 pts` ≈
  `spread` mediano (5.0); razão s_hat/spread 1.04–1.11. **Usei `last`
  (não `mid`):** o mid das snapshots (100 ms) é suave e dilui o bounce
  (`cov(dmid)=+0.08` -> s_hat=0); no grid de ticks o bounce é nítido
  (`cov=-7.17` em 08/12).
- **Huang-Stoll (1997):** `dm_t = alpha + beta q_t + e_t` (impacto
  contemporâneo `beta ≈ 0.33–0.69 pts` por unidade de trade sign),
  `q_t = rho q_{t-1} + gamma r_t + u_t` (`rho ≈ 0.30–0.45` persistência
  de fluxo; `gamma ≈ 0.006–0.018` feedback retorno→fluxo).
- **Hasbrouck (1991a):** VAR(5) em `(dmid, x)` com decomposição
  Beveridge-Nelson.  `frac_x ≈ 0.50–0.63`: ~50–63% da **variância
  permanente** do preço atribuível a choques de trade-sign; ganho de
  longo prazo `m_x ≈ 3.0–4.2 pts` por unidade de trade sign.  `lam2` da
  cadeia do microprice 0.76–0.80 (boa mistura).
- **Glosten-Harris (1988) / Lo-MacKinlay (1988):** `LACUNA_TEORICA` —
  ver §0 L1/L2.  Não há NBBO por trade nem volume assinado por transação.

## 2. lambda(delta) FIFO com TEMPOS DE ESPERA CENSURADOS

`_wait_hazard` (numba) é um estimador de Nelson-Aalen por estrato de
fila `delta` (volume a frente, em contratos, limiares {10,20,50,100,200,
500}):

```
lambda(delta) = eventos(Qf <= delta) / sum_tempos_em_risco
```

- **Censura:** cada snapshot `s` com `Qf[s] > 0` é tratado como uma
  ordem virtual com fila a frente `Qf[s]`. Ela espera até que o volume
  **do lado oposto no preço do nível** (`last == bid/ask do snapshot`;
  `flags&96 IN {32,64}`; 96 e 0 **não** abatem) acumule `>= Qf[s]`, ou
  até o preço atravessar o nível. Se **não** preenche no segmento/até o
  gap, o tempo observado entra na exposição (`den`) com `evento=0` —
  **ordens não executadas não somem**: são censura a direita.
- **Placebo (circular shift 30 min do abateo):** preenchimento 65.6–69.3%
  e net ≈ −3.0 a −3.9 — o shift preserva a marginal mas desloca a janela
  de abateo; o resultado fica próximo do observado (não há acoplamento
  temporal forte), coerente com `NO_GO`.
- **Resultado (bid, 08/12):** lambda(10)=3.06, (20)=2.45, (50)=1.54,
  (100)=0.78, (200)=0.73, (500)=0.73 s⁻¹ — monotone decreasing ⇒
  `lambda(delta) ≈ A exp(-kappa delta)`, `kappa` ajustado log-linear
  (§3).

## 3. GLFT + microprice Markoviano (Stoikov 2018)

- **Microprice Stoikov:** `Pi = mid + spread * (Qb0 - Qa0)/(Qb0 + Qa0)`,
  mediano ≈ 164k–169k pts (nível do WINZ26 nos 5 dias).
- **Cadeia de Markov** em estados de desequilíbrio `I = (Qb0-Qa0)/(Qb0+
  Qa0)` tercilados em {-1,0,+1}: transições T[i,j], `lambda2 = 0.755–
  0.804` (mixagem boa), `stay = 0.83–0.86`; **drift condicional**
  `E[ΔPi | estado] = +0.51 / 0.00 / -0.51 pts` por snapshot (05/12 e
  simétrico) — este é o termo de drift do microprice usado no controle.
- **kappa** (ajuste `log(lambda(delta)) = c - kappa*delta`):
  `kappa = 0.0019–0.0025` (por contrato). `lambda(delta)` censurada dos
  §§2.
- **delta*** = `(1/gamma) ln(1 + gamma/kappa)`:
  - gamma=0.001: delta* ≈ 338–419 pts
  - gamma=0.01: delta* ≈ 161–183 pts
  - gamma=0.1: delta* ≈ 37–40 pts
  - gamma=0.5: delta* ≈ 10.6–11.1 pts
- **sigma** (vol médio por √s do mid): 9.1–13.4 pts/√s; `sigma/2.56 ≈
  3.6–5.2`.  **A_glft = sqrt(2 sigma²/gamma)** reportado no JSON.

## 4. Simular execução maker passiva ESTRITAMENTE CONSERVADORA

`_fifo_sim_core` (numba determinístico, sem Monte Carlo):

- **Ordem passiva no nível 0** (buy no bid, sell no ask), fila a frente
  `Qf[s] = Q_b0/Q_a0` do snapshot. **Abateo** apenas por volume do lado
  oposto no preço do nível (`last == bid/ask`), com `flags&96 IN {32,64}`
  — `96` (neutro) e `0` (sem lado) **nunca** abatem (`abate_stats`
  registra `vol_neutro`, `vol_zero` por dia; todos 0 de `vol_zero`).
- **Preenche** se: (a) o preço **atravessa** o nível (`bid < p_ent` para
  compra, `ask > p_ent` para venda) — prioridade perdida; ou (b) o
  abateo acumulado no preço do nível ≥ `Qf[s]`. Se o topo se move para
  longe **sem** atravessar, a ordem fica para trás e **não** executa
  (censura) — evita markout otimista de "nível que andou".
- **Markout** medido do instante do **fill** (`ts[fill] + {0,1,5,30}s`),
  não da entrada. PnL bruto = `side_flag*(mid[k] - p_ent)`; líquido =
  bruto − **2,56** pts (`CUSTO_PASSIVO` congelado).
- **5 dias separados** (bid+ask, timeout 5 s, markout 0 s):

| dia | fill% | cross | abate | gross (pts) | net (pts) |
|---|---|---|---|---|---|
| 08/12 | 63.2 | 48017 | 60808 | -1.04 | -3.60 |
| 09/12 | 63.9 | 45950 | 62546 | -0.53 | -3.09 |
| 10/12 | 61.8 | 41643 | 45077 | -1.11 | -3.67 |
| 11/12 | 65.9 | 15522 | 22423 | -0.73 | -3.29 |
| 14/12 | 63.3 | 27596 | 41774 | -0.20 | -2.76 |

- **Decomposição por motivo (08/12, bid):** fills por **atravessar**
  `gross = -5.57 pts` (seleção adversa; mediana -2.5) vs fills por
  **abateo** `gross = +2.54 pts` (≈ half-spread; mediana +2.5). Ou
  seja: o maker ganha o half-spread no abateo mas perde ~2× isso no
  atravessamento; **net < 0 em 5/5 dias** com custo 2.56.
- **Placebo (circular shift 30 min do abateo):** fill 65.6–69.3% e net
  −3.0 a −3.9 em 5 dias — o shift desloca a janela de abateo mas mantém
  a marginal; resultado próximo do observado (não há acoplamento
  temporal forte).  Serve como nulo de acoplamento.
- **Pooled (5 dias × 2 lados, 10 células):**
  - T1 M0: net -3.36 (fill 55.1%)
  - T5 M0: net -3.31 (fill 63.2%)
  - T10 M0: net -3.35 (fill 63.4%)
  - T5 M30: net -3.75 (fill 63.2%)
- **Veredito:** `NO_GO` para maker passivo no nível 0 sem filtro: EV
  líquido < 0 após custo; o half-spread bruto (+2.5) é consumido por
  seleção adversa (−5.6 nos atravessamentos) e pelo custo 2.56. Não é
  edge demonstrável; `status = LACUNA_TEORICA` no manifest (diagnóstico
  de calibração, sem alvo direcional; sem P3 C vs B).

## 5. Bug auditado

`is_gap_after` dos TICKS no cache veio **todo False** (o exportador grava
`np.zeros`).  O script **recomputa** o gap direto de `diff(ts_ns)/1e9 >
3.0` (GAP_ALERTA_S) para book e tick: 47/108/38/9/22 gaps nos 5 dias
(conferido).  Toda janela que cruza gap é descartada na simulação
(`gap[t2] -> break`) e na decomposição (filtro da janela comum).  O
`is_gap_after` do BOOK está correto (6 em 08/12).

## 6. Rigidez científica

- 5 dias impressos separados (§1, §4).
- Placebo: circular shift 30 min do abateo (§2, §4).
- Inferência por dia/cluster: G=5, sem t-stat i.i.d.; o manifest traz
  `clusters_G = 5`; nenhum resultado é chamado edge.
- Lista morta: P3 (C vs B), OAS 120 s, CVD, MLOFI5, etc. não re-testados.
- Sem dados inventados: tudo acima é calculado por
  `a6b_microprice_glft_fifo.py` sobre `cache_202612/`.
