# Histórico de pesquisa — o que morreu e por quê

Registro formal para não retestar. Toda decisão abaixo usa o custo congelado
em `research/sanitizacao.py`: `CUSTO_PASSIVO=2,56` (round-trip passivo/BTG+RLP)
e `CUSTO_ATIVO=7,56` (cruzando 1 tick de spread). Retorno executável embute o
spread; retorno sobre mid cru paga `CUSTO_ATIVO`.

Amostra: 5 dias (`08, 09, 10, 11, 14/12/2026`), WINZ26. **n=5 não sustenta
decisão** — é diagnóstico de pipeline.

## Encerrados

| Item | Status | Evidência | Nível |
|---|---|---|---|
| **A9** (reversão por zonas, agressão) | REPROVADA | Fase v2 | — |
| **Absorção L1 v1/v2** | ENCERRADA | `absorcao_compra` n=35, liq a 30s = 5,94 / `absorcao_venda` n=50, liq = −7,56 (t<1); sinal troca 3× em 5 dias | backtest |
| **Sweep v2** | ENCERRADO | Fase v2 | — |
| **Exaustão L1** (original e invertida) | **ENCERRADA 20/12/2026** | `exaustao_alta` n=237, liq 30s = −12,38 (t=−3,50 vs custo); `exaustao_baixa` n=218, liq = −13,00 (t=−3,35). Invertido: −7,93 / −7,26, t0=−0,81/−0,57 → não é edge invertido, é ausência de sinal | backtest |
| **MLOFI5 standalone** (L1..L5 normalizado) | **ENCERRADO 20/12/2026 — inclusive para maker** | Executável (15s, cooldown 15s): liq_pass < 0 em 4/5 dias com n>200; LONG −7,6 a −11,2, SHORT −6,1 a −8,6 (t_pass −7 a −14). Curva por \|z\| (0-1, 1-2, 2-3, ≥3) em LONG e SHORT: ≈ −5 a −13 pts a 15s. Combinação com `microprice−mid` piora. **Mid puro (sem spread)**: \|z\|≥2 a 15s LONG = −0,59 / −2,98 / −12,00 / −2,58 / −0,14 (0/5 dias > 2,56); SHORT = +0,40 / −0,91 / +124,7 (n=9) / +2,07 / −0,80. \|z\|≥3: n=3–14/dia, t<1, ruído. R² contemporâneo 0,40–0,64 ≠ preditivo | backtest |

## Fatos verificados da amostra (20/12/2026)

| Fato | Valor medido |
|---|---|
| Ticks (`volume>0`) | 5.097.847 |
| Ticks `BUY|SELL` simultâneos (flags 96 → lado neutro) | 67.859 |
| Snapshots de book | **950.863** |
| Linhas L2 no banco | 19.017.256 = 20 por snapshot (10 níveis × 2 lados) |
| Schema do book | `lado=1` ASK níveis 10..19 (9.508.626 linhas); `lado=2` BID níveis 0..9 (9.508.630); zero ASK em 5..9 |
| Ticks com `ask < bid` (corrompidos) | 1.366 nos 5 dias (524 em 10/12 às 09:02:56); 0 disparam gatilho |
| Dessincronização tick↔book (`max(ts)` diff) | 0,013 / 0,003 / 0,049 / −0,254 / 0,071 s |
| Janela de sessão por dia | 08: 09:30–15:59 · 09: 09:04–15:31 · 10: 09:02–14:41 · 11: 09:47–18:24 · 14: 09:52–18:24 |

## Cuidados de leitura

- **"18,8 M snapshots" é contagem de linhas do book**, não de snapshots (fator
  20×). O número correto é 950.863.
- **O "14,7× no 10/12" não é anomalia**: `med|MLOFI5|` = 1,434 / 0,111 / 1,617 /
  0,097 / 0,076 — há dois dias altos (08 e 10). Na mesma hora os cinco batem
  (às 10h: 1,79 / 1,40 / 1,74 / 1,58 / 0,90; às 14h: 0,17 / 0,04 / 1,01 / — /
  0,09; às 17h: — / — / — / 0,08 / 0,05). A diferença é a janela de pregão que
  cada dia cobre (08 e 10 terminam antes das 16h; 11 e 14 vão até 18:24).
  **Filtrar por hora (ou restringir à mesma janela) antes de comparar dias.**
  `|MLOFI5|` é quantizado: `|ofi5|/prof` mediano 1,44 / 1,62 / 0,10 — bimodal
  (wobble de fila vs mudança de nível); a proporção dos regimes varia com a hora.
- **Hipóteses de artefato já descartadas**: schema 5 níveis (não existe no
  banco), profundidade zero (0 linhas `preco<=0`/`volume<=0`), book cruzado em
  massa (524 ticks = 0,05%), defasagem de relógio (≤ 0,25 s).
- **Curtose de barras de volume**: 456,7 (10/12) e 190,6 (14/12) caem para
  17,6 e 15,2 ao excluir barras que cruzam lacuna (`dt_gap > 3 s`). Era
  retomada pós-gap, não sinal.

## Regra herdada (obrigatória)

Nenhum número entra em conclusão sem:
1. **controle pareado por horário** (placebo no mesmo intervalo),
2. **drift aleatório** (recorte por dia / placebo sobre o mid),
3. **recorte por dia** (o pooled esconde troca de sinal).

`t > 3,0` é a régua de referência para múltiplos testes. Nada é promovido para
`core/` a partir de n=5.

## Agenda aberta (proposta, não medida)

Prioridades da revisão de literatura: (1) fragilidade do livro → volatilidade
realizada (1–5+ min, HAR-RV + LODO) — **testada 20/12, ver abaixo**;
(2) MLOFI5 e microprice como filtro de timing de execução (crossing vs
waiting, com fila conservadora) — **testada 20/12, ver abaixo**;
(3) detecção não supervisionada de regimes; (4) divergência CVD vs preço em
pivôs de 5–15+ min; (5) coleta multi-dia para sair de n=5.

## 20/12/2026 — Prioridades 2 e 3 (janela comum 09:52–14:41, 289 min/dia)

Janela horária comum aos 5 dias: **09:52:38 → 14:41:57** (o 10/12 encerra
14:41; o 14/12 começa 09:52). Barras de volume 500 contratos, sem cruzar
lacuna > 3 s; barras que cruzam lacuna descartadas.

### P2 — fragilidade do book → RV (HAR-RV + LODO, 4→1) — **RETRATADO 21/12**

**O resultado original era VAZAMENTO DE JANELA. Re-auditado: o `beta` NÃO
sobrevive.** `alvos()` define `rv[k]` = soma das barras `k+1..j` (janela
`(t1[k], t1[k]+h]`) e `har_design()` usa `RV_{t-1} = rv[i-1]`, cuja janela
começa ANTES de `t1[i]` e contém a barra i → **99,5% de sobreposição**
medida (200 de 201 barras). O `R² OOS = 0,9956` era isso; o coef −0,10 a
−0,19 era a correção mecânica da diferença `rv[k] − rv[k-1]`; a previsão
imóvel (0,27 pts) e o QLIKE morto (Δ ~10⁻⁴%) idem; a amplitude nula idem.

Auditoria com **amostragem não sobreposta** (`t1[i] >= t1[prev] + h`,
passo ≥ h): h=60 → 127/38/48/39/30 obs/dia; **h=180 e 300 → n=0–22 obs,
insuficiente**. Resultado (h=60):

| dia | n | R²_base | R²_feat | ΔMSE% beta | coef beta | placebo |
|---|---|---|---|---|---|---|
| 08/12 | 127 | 0,049 | 0,066 | −1,75 | +5,60 | +0,35 |
| 09/12 | 38 | −0,138 | −0,098 | −3,47 | +4,72 | +0,13 |
| 10/12 | 48 | 0,083 | 0,232 | −16,24 | +2,35 | −3,54 |
| 11/12 | 39 | 0,001 | 0,095 | −9,45 | +4,31 | −0,32 |
| 14/12 | 30 | −0,304 | −0,638 | **+25,55** | +5,21 | **−9,80** |

- **O HAR-RV não prevê nada** (R²_base ≈ 0,05 a −0,30) com amostra disjunta.
- **`beta` falha em 5/5**: 4 dias a favor mas o 14/12 sai +25,55%, e o
  **placebo embaralhado melhora mais que o beta** (−9,80% em 14/12).
  Sem consistência dia-a-dia (a régua é 4/5) → **P2 reprovado**.
- Coef invertido (+2,3 a +5,6, contra o −0,10 do vazado) → confirma que o
  sinal anterior era arte de sobreposição, não do beta.
- A amplitude (h=60) dá +0,18 / −0,29 / +2,96 / −1,75 / +6,55 — ruído.
- Depois da correção, não há evidência de que a fragilidade do book
  antecipe RV com esta amostra (n disjunta ~30–130/dia; com 5 dias não dá
  para testar 4 regressores + feature).

### P3 — MLOFI5/microprice como filtro de timing (grade 30 s)

**Veredito inalterado**: C (adaptativa) pior que B em 5/5; B vence A em 5/5.
A decomposição (21/12) mostra o custo real:

- **IS do fill passivo** ≈ −2,55 pts (recebe meio spread) em todos os dias.
- **IS do catch-up**: mean +16,6 a +28,7 pts, **p50 +12,5 a +23,8**, p90
  +32,5 a +54,0, p99 +68 a +112 — a cauda carrega o custo. É isso que faz
  **11/12 IS_B = 1,92** (catch-up +28,57, o mais caro; fill 86% iguais aos
  demais). 11/12 não é cauda de um lado só: COMPRA 2,04 / VENDA 1,80.
- **Piso ultra-conservador (fill só por cruzamento de preço)**: fill cai de
  85% para 66–79%; catch-up p99 sobe a +75/+115. Mesma conclusão: o custo do
  catch-up governa e B não tem margem para pagar.
- Markouts por política (JSON): A tem mk1 −2,2 a −3,3; B +0,1 a +0,8;
  C ≈ B — a política passiva captura o spread, o sinal não acrescenta.
- COMPRA/VENDA: diferença até −1,20 pts (14/12 B: compra 0,27 / venda 1,47)
  — assimetria de lado, sem consistência de sinal nos 5 dias.

### P4 — regimes não supervisionados (OAS + Log-Euclidean)

Janelas de 120 s; features (RV, spread, dep15, |MLOFI5|); distância
Log-Euclidean entre covariâncias OAS consecutivas vs baseline euclidiano.
**Separação de regimes em 3/5 dias** (d_le médio alto-RV > baixo-RV em
08/09/10: 0,99 vs 0,70 · 0,86 vs 0,63 · 3,00 vs 0,63), **inverte** em 11/12
(1,01 vs 5,80) e 14/12 (1,03 vs 3,25). CUSUM sem alarmes (h>5 = 0 em 5/5).
**P4 NO-GO**: sem separação consistente com 5 dias; a "regime" não é
estável entre dias.

### P5 — divergência estrutural CVD × preço (5–15 min)

Pivôs causais: recuo mínimo 120 pts consolidado por ≥180 s (pivôs
24–61/dia; 1 pivo/min era ruído e foi descartado). CVD com lado 0 nos
BUY|SELL. **Divergência (CVD não confirma)**: 08/12 +5min +45,6 (se 29,0),
09/12 +31,1 (se 27,5), 10/12 +12,0 (se 30,4), 11/12 −21,6 (se 39,9),
14/12 −10,4 (se 45,9). **Sem consistência**: 3/5 positivos, todos t<1, e
n=19–54 por dia. **P5 NO-GO** (n insuficiente com 5 dias; n=24–61 pivôs/dia
não sustenta os 3 horizontes).

**Veredito P2: NO-GO** — o sinal era vazamento; com amostra disjunta o `beta`
falha em 5/5 (placebo melhora mais). Próximo passo possível: coleta multi-dia
para ter n disjunta suficiente (hoje n=30–127/dia).

**Veredito P3: NO-GO para a política adaptativa** (C < B em 5/5 → não há
edge de timing do MLOFI5/microprice); **GO só para o fato mecânico** de que
maker+5 s bate taker (B < A em 5/5), mas isso não é edge preditivo — é
arbitragem de spread paga com risco de não-execução (fill 82–90%) e o custo
do catch-up (p50 +12,5 a +23,8 pts) come a economia em dias como 11/12.

**Veredito P4: NO-GO** — separação de regimes em 3/5 dias, inverte em 2/5;
CUSUM sem alarmes.

**Veredito P5: NO-GO** — divergência CVD × preço em 3/5 dias, todos t<1,
n=19–54 pivôs/dia (ondas 5–15 min).

## 21/12/2026 — reteste P2 limpo, propagador, paredes L2-L10 e LVN/HVN

### Reteste P2 (janelas disjuntas, amostragem densa 10 s, log(RV), HAC)

Defeito do teste anterior: amostragem disjunta com passo ≥ H deixava n=30–127.
Agora: `[t-H,t]` vs `(t,t+H]` **disjuntas**, 10 s de passo → n=571–1.721/dia.
Alvo `log(RV_fut)`, HAC (Newey-West, lag 10), LODO 4→1, Spearman.

| H | M0 logrv R²oos | M2 logrv+logbeta | M3 logrv+slope | placebo |
|---|---|---|---|---|
| 60 s | 0,074–0,425 | 0,100–0,458 | 0,107–0,442 | 0,071–0,409 |
| 180 s | −0,114–0,440 | −0,109–0,431 | −0,106–0,469 | −0,117–0,441 |

- **`beta` tem coeficiente positivo e massivamente significante** a H=60:
  +0,143 a +0,212 (se 0,022–0,031; **t = 6,5–7,6 em 5/5 dias**); a H=180:
  +0,152 a +0,287 (se 0,030–0,065; **t = 3,9–5,1 em 5/5**).
- **MAS o ganho OOS sobre M0 é pequeno**: M2−M0 em R² OOS = +0,005 / −0,005 /
  +0,033 / +0,004 / +0,026 (H=60) e −0,009 / −0,005 / +0,106 / +0,005 /
  +0,045 (H=180). Bootstrap de blocos: delta MSE significativo em **2/5 dias**
  (10/12, 14/12) a H=60 e 1/5 a H=180. Placebo ≈ M0 (não ganha).
- `slope_opp` (M3): coef −0,11 a −0,16 (t alto) e ganho OOS +0,02 a +0,03
  em 4/5 (H=60). Semelhança com o beta.
- **Veredito P2: REABERTO e fraco** — o `beta` prediz direção de RV com
  significância forte, mas incremental sobre o próprio `log(RV_lag)` é
  ~0–3% de R² e só significante em 2/5 dias. Não é edge econômico; é
  evidência de que fragilidade (beta) tem ~mesmo poder que o RV passado.

### Propagador de Bouchaud (autocorrelação do sinal e resposta de preço)

- `C(1)` = 0,35–0,50 (sinal de agressão é fortemente persistente: metaordens);
  decai a ~0,04–0,07 em 100 ticks, ~0,01 a 500; zero em 2500–5000.
- `R(1)` = 0,13–0,20 pts; cresce rápido: `R(100)`=2,8–4,4, `R(500)`=2,7–4,7
  e satura (R(1000)≈R(500)) — o impacto é finito, não super-difusivo.
- **Efeito de horário 5/5**: abertura 10:00–10:45 tem `R(500)`=4,3–6,0 vs
  meio do dia 12:00–14:30 = 2,1–3,8. Regime de abertura mais super-difusivo
  (impacto ~1,5× maior), coerente com o volume/liquidez de manhã.
- **Runs de agressão**: mediana de comprimento 13–16 ticks, ratio
  permanente/pico ≈ 1,0 (mediana) e mean 1,05–1,07 — impacto permanente
  ≈ pico em runs de metaordens (não 2/3 da literatura ações; no WIN é ≈1).

### Paredes L2–L10 e LVN vs HVN

- **Paredes** (aumento de fila > p99 do dia, cooldown 30 s, L1..9 e A1..9):
  2.216–6.574 eventos/dia. Desfecho em 60 s: **atravessada 56–70%**,
  **cancelada 25–38%**, **rejeitou 4–8%**. Deslocamento de mid a +60 s:
  atravessada +2,2 (08/12) e +5,2 (09/12), −3,4 (10/12), −6,5 (11/12),
  −10,6 (14/12); rejeitou +3,5/+6,5/+3,0/−3,7/+1,9; cancelada −1,5/+5,2/
  −4,0/−11,7/−4,0. **Sem direção consistente** (3/5 dias negativos no
  atravessada). Metade das paredes é consumida; parede não é sinal de
  reversão.
- **LVN vs HVN** (perfil causal 30 min, quantis 10/90, cruzamento de nível):
  n=1.229–2.806 LVN, 911–4.348 HVN. Métrica corrigida (impacto por janela de
  30 s: |dP|/V acumulado) — a razão por tick é degenerada (dp=5/vol=2=2,5).
  - Veredito: **LVN **não** atravessa sistematicamente mais** que HVN — |dP|/V
  mediano por janela de 30 s: 08/12 LVN 0,0021 vs HVN 0,0017 (LVN maior);
  09/12 0,0019 vs 0,0015 (LVN maior); 10/12 0,0018 vs 0,0023 (HVN maior);
  11/12 0,0017 vs 0,0017 (empate); 14/12 0,0015 vs 0,0017 (HVN maior).
  2/5 LVN maior, 2/5 HVN maior, 1 empate → **NO-GO**. |dP|/dt segue igual
  nessa métrica. LVN vs HVN não separa velocidade nem impacto no WIN.

### Checagens do item 4 (P3 e dados de nov)

- **mk0 vs mk1** (seleção adversa no 1º s): mk1 = −2,20 (11/12), −2,08
  (10/12), −1,47 (09/12), −1,35 (14/12), −1,10 (08/12) — **negativo em 5/5
  dias**: há seleção adversa no 1º segundo (o preço anda contra a posição
  logo após o fill passivo). Mas o IS do fill passivo é constante em ~−2,5
  pts (recebe meio spread).
- **Timeout sem catch-up forçado**: taxa de fill 54,1–71,4% em 1 s;
  68,1–81,6% em 2 s; 82,5–89,6% em 5 s; 87,0–92,9% em 10 s; 92,8–95,8% em
  30 s. mk1 acompanha o timeout (mais negativo nos curtos, positivo em
  5–30 s): a ordem que fica exposta por mais tempo capta mais seleção
  adversa; a que não preenche em 1–2 s já ficou velha.
  mk1 a 1 s: 08/12 −2,01 · 09/12 −0,71 · 10/12 −1,21 · 11/12 −2,20 ·
  14/12 −0,84; a 30 s: +1,05 · +1,95 · +2,05 · +1,22 · +1,43.
- **Dados de 23–26/11**: **não existem**. Banco tem só 08–14/12
  (min/max confirmado); nenhum dump `.wbr`/parquet nos volumes Docker nem
  em disco. Só o texto do histórico de novembro permanece como evidência.

## 21/12/2026 (2) — reconciliacoes, quoting profundo, runs, M4

### Reconciliacao do `mk1` (erro de definicao, corrigido)

O `mk1` antigo era `(mid[t0+1s] - p_ent)*lado` **acumulado sobre todos os
fills ate' o timeout E**, nao markout a partir do fill. Com E=30 s isso
mistura tempos: por isso "melhorava" (−1,39 → +1,54). Definicao correta
(t_exec = t_fill, por faixas disjointas de latencia, 30 s timeout):

| faixa | n/dia | % | mk1 | mk5 | mk30 | mk60 |
|---|---|---|---|---|---|---|
| [0,1)s | 135–388 | 59–69% | −2,49 · −0,26 · −0,88 · −0,19 · −0,73 | −1,27 · −1,71 · −1,61 · −0,20 · −0,62 | −8,22 · −0,57 · −2,21 · −4,28 · −0,31 | +2,71 · +1,93 · +3,24 · −2,26 · +3,86 |
| [1,2)s | 17–77 | 8,7–13,6% | −3,13 · +1,62 · −1,51 · −1,18 · +0,25 | −5,12 · −0,42 · −4,58 · +0,44 · +1,05 | −8,65 · −1,98 · −10,05 · −2,50 · −2,70 | −7,78 · −8,83 · −1,77 · −2,65 · +5,80 |
| [2,5)s | 18–86 | 9,2–15,0% | +0,04 · −0,61 · −1,80 · −1,39 · −0,36 | −5,34 · +1,69 · −1,75 · +4,72 · +2,32 | −10,89 · +3,72 · −15,45 · −15,42 · +1,90 | −13,77 · +2,59 · −13,35 · +13,47 · −0,12 |
| [5,10)s | 6–28 | 3,1–5,5% | −5,69 · −3,21 · +2,21 · −5,83 · −3,55 | −9,86 · −3,30 · −2,88 · +10,00 · −2,76 | −27,22 · +6,16 · −17,02 · −46,67 · −23,82 | −4,17 · +10,00 · −23,46 · +21,67 · −37,24 |
| [10,30)s | 9–30 | 4,0–5,2% | +2,07 · +0,17 · −11,67 · +0,83 · +0,56 | −8,15 · −0,33 · −7,81 · +0,28 · −7,50 | −10,22 · −6,00 · +6,15 · −8,06 · −11,94 | −44,24 · +1,75 · +12,19 · +5,83 · −15,28 |

Lido a partir do fill, o markout a 1 s e' ~−1 e a 60 s e' POSITIVO na faixa
dominante [0,1)s (+1,93 a +3,86) — a ordem passiva captura o spread.

### Recon 09/12 propagador
NAO havia discrepancia: o JSON tem 10:00–10:45 R(500)=3,23 e 12:00–14:30
2,27 (meu "trace" antigo era de um terminal truncado que mostrou so' 2 dias).
Valores finais por dia (abertura vs meio): 5,78/3,62 · 3,23/2,27 · 5,97/3,45 ·
4,46/3,83 · 4,30/2,05.

### Quoting atras do topo (d=0..3 ticks), sem catch-up, timeout 30 s
Todas as distancias tem liq30 NEGATIVO em 5/5 dias contra CUSTO_PASSIVO=2,56:
d0: −11,73 · −3,24 · −9,45 · −10,90 · −5,71
d1: −12,23 · −3,09 · −9,24 · −12,86 · −4,80
d2: −11,23 · −2,09 · −7,05 · −14,70 · −2,66
d3: −11,88 · −5,09 · −6,41 · −13,71 · −2,84
Fill 94,5% (d0) → 58–74% (d3). **NO-GO**: nenhuma distancia paga em >=4/5.

### Runs (seguir pressao persistente, nao fade)
Entrada ao fim do run a mercado (ask/bid), cooldown 30 s, bucket 30 min.
Retorno medio por horizonte e' **negativo em quase toda celula** — e ja'
sem descontar nada; contra CUSTO_ATIVO 7,56 nao ha' uma celula de 5 dias
que pague. Por percentil de vol do run, por lado e por janela: so' caudas
isoladas (>=p95 a 300 s: +22,9 · +18,5 · −9,4 · +7,4 · −17,0; COMPRA vs
VENDA: 08/12 COMPRA −13,80 VENDA −20,97, 09/12 −?/+? etc). **NO-GO**
(media pooled negativa; nenhuma celula consistente 4/5).

### Fechamento P2 — M4 e padronizacao
- Bruto (H=60): M4 R²oos 0,387 / 0,438 / 0,472 / 0,230 / 0,133 vs M0 0,349 /
  0,410 / 0,425 / 0,247 / 0,074 → **M4−M0 em 5/5** (+0,038 a +0,059). Coefs
  β +0,141–0,209 (t 6,7–8,0), slope −0,129–0,162 (t −6,4–−9,6).
- **Com z-score por dia o R² OOS desaba e fica negativo** (M0_z: −0,409 /
  −0,065 / +0,349 / −0,160 / −0,650): o ganho bruto vem do **intercepto
  por dia** (shift de nivel), nao de prediccao dentro do dia.
- H=180: mesmo padrao (M4 bruto melhora M0 em 5/5 por +0,02 a +0,11; z cai
  para −0,6 a +0,30).
- Coefs de β e slope continuam significantes (t 3,6–5,7 no M4_z), mas o
  ganho OOS fica nulo → **a resposta do P2 era niveis, nao timing**.
- Quartis de β → |R(500)|: beta alto = impacto maior em 4/5 (84,3 vs 56,0 ·
  50,9 vs 35,1 · 72,0 vs 46,6 · 68,1 vs 65,9 · 50,5 vs 32,4); slope alto
  (lado oposto mais fino) = impacto menor em 4/5. Consistente com a fisica
  de propagador, mas nao e' edge.


## 21/12/2026 (3) — FASE 0: auditoria forense do |MLOFI5| "anomalo" (RESOLVIDO)

**Causa raiz: NAO e' artefato de captura, indice ou contrato. O |MLOFI5| e'
BIMODAL em todos os 5 dias; a "mediana 1,62 vs 0,11" e' so' qual modo domina.**

- Dados reais (re-consultados agora no banco): ticks 1.438.634 / 1.170.347 /
  1.078.694 / 671.167 / 739.005 (total 5.097.847); book 19.017.256 linhas;
  `lado=2` (bid) niveis 0..9 e `lado=1` (ask) 10..19 (10 niveis/lado);
  simbolo unico **WINZ26**; versoes de schema 4 distintas.
- Integridade L2: bid<=0 0, ask<=0 0, cruzado (bid>=ask) **0% em 5/5**,
  monotonicidade estrita 100%, Q==0 0%, precos duplicados 0%.
- `dt` entre snapshots: p50 0,100 s em 5/5; p95 0,106–0,126; p99 0,12–0,16;
  max 27,9 s / 182 s / 3046 s / 13522 s / 5655 s (**gaps**, 5–10 por dia
  > 3 s — normal); `max(tick.ts)-max(book.ts)` entre −0,25 s e +0,07 s
  (**sem dessincronizacao**).
- `|MLOFI5|` bruto na janela comum: p50 = **0,000** em 5/5 dias, frac zeros
  72–75%, p95 1,87–1,95 → **identico**. Excess kurtosis: +1143 / +32 / +18 /
  +29 / +492 → **leptocurtica em 5/5** (nao platicurtica).
- O numero "mediana 1,62 vs 0,11" vinha de `zscore_causal_nz` (zscore
  causal sobre os eventos NAO-ZERO, janela 300 s). Sobre os nao-zero,
  `p50|nz|` = **1,43 (08/12) · 0,11 (09/12) · 1,62 (10/12) · 0,10 (11/12) ·
  0,08 (14/12)**; mas os quantis sao bimodais em 5/5: p10 ~0,02, p90 ~1,95.
  Fracao no modo baixo (<0,5): 44,7% / 57,1% / 40,3% / 59,4% / 66,0%.
  A mediana cai no modo que tem maioria — nos dias 08 e 10 o modo ALTO
  (>=1,0) vence (53–57%), nos outros o baixo (57–66%).
- **10/12 NAO e' anomalo**: kurt_ex +18,4 (o MENOR dos 5), zeros 72,9%.
- Calendario B3 (09/12 Super Quarta, 10/12 −1,5%) e' irrelevante: o sinal
  nao distingue 10/12 dos demais; WINZ26 e' o mesmo contrato nos 5 dias
  (vencimento 16/12 posterior a amostra).
- DECISAO: **nenhum dia e' isolado**. Fases 1–4 rodam com os 5 dias; o
  resumo do |MLOFI5| nao deve usar mediana (bimodal) — usar quantis ou
  fracao de cada modo.

## 21/12/2026 (4) — Fases 1–4 (eixo nao-direcional / execucao, 5 dias congelados)

Scripts: `fase1_fragilidade_rv.py`, `fase2_pca_latencia.py`,
`fase3_regimes_oas_bocpd.py`, `fase4_cvd_estrutural.py` (+ JSONs).

### FASE 1 — fragilidade -> RV (HAR-RV, LODO 4->1, barras 60 s)
dMSE% por dia (17–29 barras/dia a h=60; h=180/300 sao 3 dias e ruido):
  beta_60      -4,8 / +4,1 / -1,3 / -1,1 / -5,4   (4/5 negativos)
  slope_same_60 -2,5 / +9,0 / -1,9 / -0,2 / -3,0  (4/5)
  resil_60     -0,7 / -0,2 / +0,7 / -0,7 / -0,4   (4/5, magnitude ~0)
  vpin_60      +0,4 / +0,2 / -0,3 / +5,8 / -0,2   (2/5) — morre como esperado
  hawkes_60    -1,9 / -3,4 / +2,5 / +3,9 / -2,7   (3/5)
  kyle_60      +0,1 / -0,0 / +0,1 / -0,0 / +22,0  (2/5)
**Nenhuma feature com 4/5 e magnitude util** (beta e slope 4/5 mas ~1-5% com
1 dia positivo grande); n pequeno (17–29 barras por dia). NO-GO.

### FASE 2 — PCA multinivel + decaimento por latencia
- PC1 explica **0,832–0,897** da variancia (literatura ~0,89).
- `E[dmid * sinal]` a h=15 s / 30 s, por atraso de entrada:
  microprice-mid: 0 ms 0,48–1,56 | 100 ms 0,30–1,32 | 200 ms 0,17–1,20 |
    500 ms -0,07–0,92 | 1000 ms -0,21–0,85 | 2000 ms -0,32–0,78
  MLOFI5:  0 ms 0,07–0,17 | 100 ms 0,06–0,17 | 500 ms ~0 | 1000 ms neg
  Integrated OFI: 0 ms 0,06–0,17 | 500 ms ~0
- **A janela util e' ~200-500 ms** — o sinal morre exatamente na escala do
  latencia MT5 (~100 ms). Microprice domina; MLOFI5/IntegratedOFI sao 10x
  menores. NO-GO para execucao via MT5 alem de microprice com latencia
  controlada.

### FASE 3 — regimes (BOCPD, OAS Log-Euclidean, IF)
- d_LE med com p90 = 0,52–0,58 / 1,29–1,61 em 5/5 dias (7–29 transicoes/dia).
- **BOCPD degenerado**: marca cp>0,5 em ~99% das janelas (h=10 com RV
  volatil) — nao discrimina.
- **Nao separa** o dia da Fase 0 (que afinal nao era anomalo): d_LE e rv
  ordered iguais entre dias. NO-GO (sem separacao estavel).

### FASE 4 — regime do propagador por tamanho + CVD
- `R_mid(300)` positivo em **5/5 faixas e 5/5 dias** (3,8->11,3 crescendo com
  tamanho); `R_exec(300)` = -1,6/-1,4/-1,6 (1-1,2-5,6-20) -> **0/5**;
  21-50: +1,83/+0,51/-1,59/-1,10/-0,66 (2/5); **>50 contratos**:
  +6,10/+2,84/-2,60/+1,12/+3,32 -> **4/5 positivos em exec**, mas contra
  CUSTO_ATIVO 7,56 so 2/5 pagam (+6,10, +3,32).
- **NO-GO**: o impacto de blocos grandes existe e e' o unico consistente
  (4/5 em exec), mas nao paga o custo ativo; e so' 20-56 k trades/dia.
- CVD divergencia: div em 3/5 (08:+45,6 09:+31,1 10:+12,0 11:-21,6 14:-10,4
  a 5 min, n=14-54, t<1) — repete o NO-GO de P5.

### Lista curta
- **Sobreviveu OOS**: nada com magnitude/custo; o reset e' microprice
  (<200 ms) e o >50 ct (4/5 exec, mas nao paga 7,56).
- **Morreu**: F1 (fragilidade->RV, 4/5 fraco e n pequeno), F3 (regimes),
  CVD (3/5, t<1), F2 para MLOFI5/IntegratedOFI.
- **Depende de dados que nao existem**: cross-impact defasado (WIN+IND+BOVA11+WDO),
  dezenas de sessoes completas para momentum intradiario, L3 para fila.

## 21/12/2026 (5) — 4 checagens antes de fechar as Fases 1-4

### Checagem 1 — Fase 4: spread ja embutido + latencia +100 ms
`dexc = (bid[j] - ask[i]) * eps` — o spread JA esta embutido; a regua certa e'
2,56 (nao 7,56). Mesmo assim `>50 ct`: R_exec(300) = +6,10/+2,84/-2,60/+1,12/
+3,32 -> 3/5 > 2,56 (nao 4/5). Com **latencia +100 ms** (t_tick+100ms) e
cooldown 300 s (n_ns=20-58/dia), R_exec(100ms->300s) = **-43,4/-23,3/+45,3/
-16,0/-28,0** -> **1/5**. O impacto morre nos primeiros 100 ms.
C(1)=+0,24..+0,56 e C(10)=+0,05..+0,21 em todas as faixas; R_mid[0-100ms] =
+0,2..+4,6 e R_mid[100ms-300s] = -66..+65 (ruido grande, n pequeno).
**NO-GO confirmado** — o >50 ct nao sobrevive a latencia realista.

### Checagem 2 — Fase 2 na mesma escala
Por 1 sigma (`E[dmid*z]`, h=15 s): microprice +0,54..+1,84; MLOFI5 +0,10..+0,16;
PC1 +0,03..+0,30 -> **microprice 5-10x maior**. Por `sign(x)`:
microprice +0,33..+1,65; MLOFI5 +0,03..+0,17; PC1 +0,05..+0,21. A regua
"0,48-1,56" era microprice em pts por sinal; os 0,06-0,17 eram MLOFI5/PC1 —
escalas diferentes, mesmo sinal relativo. **NO-GO** para MLOFI5/PC1.

### Checagem 3 — Fase 1 (bug do h) + Signature Plot + H
**BUG: `h` em segundos (60/180/300) usado como indice de barra** em `lodo()`
(`bs[i+h-1]`), derrubando n para 17-29 e zerando h=300. Corrigido
(`hb = round(h/60)`): n volta a 85-288/dia e o resultado INVERTE:
  beta_60      -2,9 / -10,3 / -4,4 / -3,7 / -7,5   (5/5)
  beta_180     -5,1 / -9,3 / -2,2 / +2,6 / -7,2    (4/5)
  beta_300     -8,5 / -4,2 / -2,5 / +0,8 / -9,4    (4/5)
  hawkes_60    -10,7 / -16,9 / -11,4 / -10,5 / -14,9 (5/5)
  hawkes_180   -7,5 / -17,3 / -6,9 / +0,1 / -12,7  (4/5)
  slope_same_60 -4,4 / -11,6 / -0,4 / -4,0 / -2,9  (5/5)
  slope_opp_60  -2,1 / -10,4 / -1,2 / -4,4 / -6,5  (5/5)
  vpin 0/5 (some); kyle 1-3/5; resil 0/5 (nulo)
  **A Fase 1 NAO e' NO-GO: beta/hawkes/slope melhoram MSE em 5/5 a h=60.**
- Signature Plot: Var/tau cai de ~220-246 (0,1 s) para ~60-105 (900 s); a
  queda maior e' ate ~10 s (o bid-ask bounce morre em ~5-10 s).
- H da log-RV (janelas disjuntas 10 s/30 s): 0,025-0,075 (10 s) e
  0,025-0,099 (30 s) -> **H~0,03-0,07, proximo do 0,1 de vol rugosa**;
  H do preco = 0,42-0,49 (difusao normal). Confirma vol rugosa no WIN.

### Checagem 4 — Fase 0: bimodalidade = churn vs tick
|MLOFI5| nao-zero: `Δmid==0` (queue churn) p50 = 35-49; `Δmid!=0` (mudou
tick) p50 = 140-208. Fracao churn/tick: 45,1/54,9 · 57,6/42,4 · 40,6/59,4 ·
59,8/40,2 · 66,4/33,6 — e' a variacao de peso dos dois modos que muda a
mediana. **Nao e' anomalia** (fecha a Fase 0).
4 linhas: 4 snapshots com **19 linhas** em vez de 20 — 10/12 13:16:08.135/
.235/.335 e 14/12 13:12:56.958 -> perda pontual de 1 nivel (total 4 linhas).

## 21/12/2026 (6) — leitura fina dos JSONs + filtro crossing/waiting

### Fase 1 corrigida — magnitude real (dMSE% dia a dia, n 85-284/dia)
  beta_60       -2,9 -10,3 -4,4 -3,7 -7,5   (5/5; media -5,8%)
  hawkes_60    -10,7 -16,9 -11,4 -10,5 -14,9 (5/5; media -12,9%)
  slope_same_60 -4,4 -11,6 -0,4 -4,0 -2,9   (5/5; media -4,6%)
  slope_opp_60  -2,1 -10,4 -1,2 -4,4 -6,5   (5/5; media -4,9%)
  beta_180/300, hawkes_180/300, slope_180/300: 4/5 (perdem no 11 ou 10)
  vpin 2/5, kyle 1/5, resil 0/5 — nao prestam
MSE base (HAR-RV) 371-795 pts^2; ganho 3-17% por dia. **O ganho e' real
(5/5 dias, magnitude 3-17%) mas ele e' sobre MSE de previsao de RV de 1 min,
nao PnL.** QLIKE e R^2 nao foram salvos nesta rodada (faltam no JSON).

### Checagem 1 (>50 ct com latencia) — o numero que fecha a Fase 4
  R_exec(100ms->300s) = -43,4 -23,3 +45,3 -16,0 -28,0 -> 1/5
  C1 = 0,53-0,56 (sinal persistente); R_mid[0-100ms] +1,4 a +4,6 (morre logo)
  21-50 ct: -33,3 +13,2 +60,2 -56,5 +23,2 -> 3/5, ruido enorme (n=20-58)
**NO-GO definitivo** para trade direcional por tamanho de negocio.

### Checagem 2b — filtro crossing/waiting (microprice, fila conservadora 5 s)
  IS (pts, medio):  A = cruzar  B = apregoar  C = adaptativa
  08/12: +2,72  +1,39  +2,02 (fillB 89%)
  09/12: +2,52  +0,21  +0,88 (fillB 86%)
  10/12: +2,67  +0,48  +1,78 (fillB 86%)
  11/12: +2,84  +1,88  +2,90 (fillB 89%)
  14/12: +2,73  +0,71  +1,46 (fillB 85%)
  **C perde de B em 5/5** (delta +0,63 a +1,30); C so' vence A. Contra o
  custo passivo 2,56: C liquido = -0,54/-1,68/-0,78/+0,34/-1,10 -> 1/5.
  markouts: B melhor que A e C em 5/5 (mk30 B -0,64 a -7,89 vs A -2,95 a -9,23).
**NO-GO para o filtro de microprice**: apregoar sempre (B) domina; o
microprice nao adiciona economia.

## 21/12/2026 (7) — auditoria final das Fases 1 e 2 (3 questoes)

### A1 — Fase 1: vazamento, sinal do beta, R2/QLIKE/unidade
- **SEM vazamento de parametros**: `beta` e `hawkes` NAO sao ajustados por
  modelo nenhum — sao features por barra (beta = cov(dmid,MLOFI5)/var(MLOFI5)
  dentro da barra; hawkes = acf1 dos sinais). Nao ha Q/R do Kalman nem
  mu/alpha/beta do Hawkes estimados por dia inteiro. O unico ajuste e' o OLS
  do HAR, feito em treino (LODO 4->1) — ok.
- **CORRECAO: o "beta" da Fase 1 NAO e' o Kalman** — e' um beta OLS
  intra-barra. E ele esta NEGATIVO em 100% das barras (min -0.056, max
  -0.0046, p10/p50/p90 ~ -0.05/-0.02/-0.01, std 0.0086; corr(beta, rv) =
  -0.62; corr(beta_t, rv_{t+1}) = -0.47). Sinal economico: beta mais NEGATIVO
  = mais RV futura. E' isso que o coef -800 a -1000 diz: -1088 * 0.0086 =
  9.3 pts por 1sd (~9,5% da RV media). Nao e' bug de escala, e' a escala do
  regressor.
- R2 OOS (LODO) e QLIKE, h=60 s:
  | dia | R2base | R2 beta | R2 hawkes | R2 slope_same |
  |---|---|---|---|---|
  | 08/12 | 0,376 | 0,394 | 0,443 | 0,404 |
  | 09/12 | 0,401 | 0,462 | 0,502 | 0,470 |
  | 10/12 | 0,279 | 0,311 | 0,361 | 0,282 |
  | 11/12 | 0,014 | 0,050 | 0,118 | 0,053 |
  | 14/12 | 0,016 | 0,090 | 0,162 | 0,045 |
  QLIKE base 0,032-0,049 -> beta 0,031-0,047, hawkes 0,027-0,044,
  slope 0,030-0,055 (slope piora no 14/12: 0,0491->0,0553).
  Alvo: **RV = sqrt(sum dmid^2) da barra de 60 s**, em **pts** (mediana
  61-91 pts); logo MSE em pts^2. Nao e' variancia.
  **Hawkes e' o melhor (R2 +0,07 a +0,15; QLIKE -0,003 a -0,006, 5/5).**

### A2 — checagem 2: simetria, markout, fila
- **Balanco compra/venda**: 290/289 · 287/286 · 239/238 · 98/98 · 185/184 —
  simetrico (alternancia k%2).
- **Markout 30s de -9,23 nao e' o spread**: `mk = (mid[t+h] - pe)*lado`
  com pe = ask/bid em t0+100 ms. O mid tem **sd 67 pts em 30 s** (mean|dm|
  46,5), entao o markout a 30 s e' variancia de preco, nao custo — a media
  fica -2,95 a -9,23 por causa do sie drift da amostra + o spread de 2,5.
  A 60 s o mkA volta a -2,5..-2,7 (8/12, 9/12) — como esperado.
- **Premissas de B**: (a) expiracao 5 s; (b) **a fila so e' abatida por
  trades executados** (ult==p_ent e lado oposto), NAO por cancelamentos —
  nao ha dado de cancelamento no banco (sem L3); (c) **o catch-up NAO tem
  +100 ms** — ele entra exatamente em t0+100ms+5s (jc) pelo bid/ask;
  (d) **C_SA por quartil de rajada NAO foi calculado** (nao esta no JSON).
- **B-A (economia liquida)** = -1,34/-2,31/-2,19/-0,97/-2,02 em 5/5 (B
  melhor por ~1-2,3 pts). **C-B = +0,63/+0,67/+1,30/+1,02/+0,75** em 5/5
  (C pior). Confirmado com Q_frente abatido so por negocios: B domina.

### A3 — leitura de C-2,56 retirada
`IS` ja e' em pts: `IS_A` = +2,5..2,84 (spread medio ~2,5); comparar com
2,56 era comparar spread com tarifa — sem sentido. O numero que vale e'
**B-A (economia)** e **C-B**; o custo de corretagem B3 entra depois, como
parcela propria.

## 21/12/2026 (8) — CORRECOES da Fase 1: nome, sinal e o beta do OFI CKS

1. **`hawkes` e' `acf1` dos SINAIS DO TICK (lado do agressor), nao Hawkes**
   (`corrcoef(lad[:-1], lad[1:])` em `fase1_fragilidade_rv.py`). Nao e'
   acf1(dmid) nem de MLOFI5. Leitura: persistencia de fluxo/agressao.
2. **O "beta" da Fase 1 nao era o OFI CKS.** Usava `ml = (dQbid - dQask) @ w5`
   (variacao de fila), correlacionada **-0,557** com o OFI CKS
   (`diagnostico_sensores_literatura.ofi_nivel`). Daí o sinal negativo
   em 100% das barras. Com o **OFI CKS correto**, o beta e' **POSITIVO em
   100% das barras** (frac>0 = 1,00 nos 5 dias; p10/p50/p90 = 0,00/0,00/0,01)
   e o ganho LODO e' MAIOR que o acf1:
   | dia | R2base | R2 beta_CKS | dR2 |
   | 08/12 | 0,376 | 0,468 | +0,092 |
   | 09/12 | 0,401 | 0,478 | +0,078 |
   | 10/12 | 0,279 | 0,383 | +0,104 |
   | 11/12 | 0,014 | 0,180 | +0,166 |
   | 14/12 | 0,016 | 0,158 | +0,142 |
   (coef +12k a +13,7k em unidades dP/Q; beta_CKS ~ 0,00x, escala do OFI).
   **beta (OFI CKS) > acf1** em 5/5 dias.
3. **beta + acf1 juntos NAO superam acf1 isolado** (+0,002 a +0,009 de R2
   em 5/5) — sao redundantes entre si.
4. A conta da escala do beta antigo: -1088 * 0,0086 = -9,36 pts (nao -9,5%);
   -800 * 0,0086 = -6,88 pts. O sinal economico era "beta mais negativo ->
   mais RV", coerente mas pela definicao invertida.
5. **R2 completo dos 5 dias** (HAR-RV base): 0,376 / 0,401 / 0,279 / **0,014**
   / **0,016** — o HAR colapsa nos dois dias calmos (11 e 14/12), e e' la
   que acf1 (0,118/0,162) e beta_CKS (0,180/0,158) mais aumentam o R2.
6. Checagem 2: `B` (apregoar) sobrevive — **B-A = -1,77 pts/ponta (media),
   -3,53 pts ida e volta, 5/5**; `C` (microprice) morreu — **C-B = +0,87
   pts/ponta, 5/5**. Ressalvas abertas: catch-up de B sem +100 ms (otimista
   na cauda) e C_SA por quartil de rajada nao calculado.

## 21/12/2026 (9) — experimento fora-da-caixa (5 hipoteses >15 s), 5 dias, LODO

Scripts: `experimento_fora_da_caixa.py` (F1-F3), `experimento_f4_f5.py`
(F4-F5). Custos: bruto (mid->mid), liq A 7,56 (taker +100ms), liq B 2,56
(passivo fila conservadora + catch-up +100ms); LODO 5 folds (limiar no
treino); 1 posicao/vez (cooldown 30 s); controle aleatorio pareado.

Liq_B mediano (pts) em h=60 s por dia (08/09/10/11/14):
  F1 cost-to-sweep (p85 -> ~424 ordens/dia):
      -5,1 / -0,1 / -2,6 / +2,4 / -0,1    -> 1/5 positivo  NO-GO
  F2 robo/LZ (r<p15 -> ~450/dia):
      -0,1 / -10,1 / -0,1 / -5,1 / -5,1   -> 0/5           NO-GO
  F3 parede fantasma (L2-L5 -40%/1s -> ~440/dia):
      -5,1 / +4,9 / -10,1 / +4,9 / -5,1   -> 2/5           NO-GO
  F4 cicatriz de vacuo (tiro>=40 pts/5s; reentrada):
      +14,9 / -0,1 / -5,1 / -12,6 / -0,1  -> 1/5           NO-GO
  F5 mola comprimida (rv<5 & beta>p70; deslocamento 10 pts/10 s):
      versao ---INVALIDA--- 5/5 (acerto 0,66-0,70) por LOOK-AHEAD:
      direcao usada era mid[i+100]-mid[i] com entrada em i.
      CORRIGIDA (entrada em j=i+100, causal):
      -5,1 / -0,1 / -0,1 / +2,4 / -7,6    -> 1/5           NO-GO

**Veredito: 5 NO-GO.** Nenhuma das cinco ideias paga A ou B fora da amostra
com LODO. Observacao: a F5 "boa" era o look-ahead mais grosseiro possivel
(usar o proprio deslocamento para prever o deslocamento) — exatamente o erro
que o controle aleatorio pareado nao pega; a versao causal some.

### Ressalvas de implementacao do experimento fora-da-caixa (F1, F5)

- **F5 usou o beta ERRADO.** O codigo calculou `corr(dmid, dqb-dqa)` na
  janela 60 snaps — a versao INVERTIDA (sempre negativa, -0,66 a -0,93), so'
  que este script usou `np.corrcoef` (nao cov/var), entao `beta > p70`
  selecionou o MENOS negativo (menos correlacionado), e nao o livro fino
  (beta_CKS). Re-run com o beta_CKS (OFI CKS normalizado, positivo) em
  `experimento_f5_betacks.py`.
- **F1 e' um imbalance de 10 niveis, nao cost-to-sweep por +-25 pts.**
  `log(C_dn/C_up)` usa a soma TOTAL de volume dos 10 niveis, nao o custo em
  contratos para deslocar exatamente +-25 pts. Num large-tick como o WIN os
  dois sao bem correlacionados, mas o que foi testado foi o imbalance.
- F2 (LZ 0/5), F3 (parede 2/5), F4 (vacuo 1/5) morreram limpos.

### F5 re-exec com beta_CKS (OFI CKS, positivo) — `experimento_f5_betacks.py`
Líquido B mediano (h=60 s): -5,06 / -0,06 / -5,06 / +14,94 / -5,06 →
**1/5 positivo** (só 11/12). Acerto 0,46-0,57. Ctrl pareado ~0 a +12,5.
A h=180: -20,06 / -5,06 / -15,06 / +39,94 / +4,94 → 2/5.
**F5 NO-GO confirmado** com o beta correto. O 11/12 positivo aparece em
todas as versoes (F4, F5, F5bc) — e' um dia de cauda, nao sinal.

## 21/12/2026 (10) — pre-registro de H1 (execucao passiva x regime beta_CKS)

Ver `research/pre_registro_H1.md`. Escrito ANTES de abrir os novos pregoes.
Resumo: B-A maior no regime de livro fragil (beta_CKS > p70) que no grosso;
aceite = >=4/5 folds, media >=0,5 pts/ponta, sobrevive ao placebo do beta
embaralhado, n>=200/fold. Refutacao = sinal troca em >=40% dos folds ou IC
cruza zero ou placebo reproduz. Rodada unica sobre o bloco novo (20-50
pregoes). Nao usa 08-14/12 para validar.

## 21/12/2026 (11) — Onda 1: 9 frentes em paralelo (cache parquet compartilhado)

Cache `research/cache/win_YYYYMMDD.parquet` (5 dias, 2 row groups: ticks e
snapshots L2 com 20/19 linhas, gap_apos/gap_antes>3 s, lado_valido,
nivel_ausente). Bug de layout ASK corrigido no gerador (offset col+10 escrevia
ask_px em bid_qty); loader `research/cache_loader.py` byte-exato vs.
`experimento_fora_da_caixa.Dia`. Commit `adeea24`.

Resultado das 9 frentes (LODO 4->1, +100 ms, custo 7,56/2,56, controle seme 42):
- A3 `acf1` -> RV: ΔMSE -2,6 a -3,6% (J60, 5/5 em h60) e -10,8 a -13,2%
  (J180, 3/3). `beta_CKS`: J60 4-5/5, J180 PIORA (+7 a +16%). -> **acf1 TAKE
  (vol, sizing); beta_CKS PASS**.
- A4 execucao passiva B: B-A +6,67 pts/ordem em 5/5 (liq_B -4,16 vs
  liq_A -10,82); +100 ms catch-up quase nao muda (<=0,1 pts); C_SA por
  quartil de rajada (0,1 s e 1 s) PLANO -> sem evidencia.
- A5 volume bars + beta/acf: 12 configs, bruto ~0..-12, liq_B max 3/5 ->
  PASS.
- A6 Volume Profile causal: liq_A -5..-35 pooled, alpha<=0 7/8 -> PASS.
- A7 entropia + TE: so reversao com bruto+, n 17-185, t~1-2; TE fluxo->dmid
  lag>15 s (0,034-0,206) -> PASS.
- A8 PC2 + momentum: PC2 q ~+2..+3 liq_A (3/5, t<1); momentum liq_A -28..-40
  (0-1/5) -> PASS.
- A9 R(tau) + z-score: R(tau) reverte; z900 h600 pooled +65 mas 2 dias,
  n=124 -> PASS.
- A10 ML tabular (30/60 s, embargo): AUC 0,47-0,56 (IC cruza 0,5); decil
  extremo liq_A -1,5..-24,2 -> PASS. Nota: .venv sem sklearn/lightgbm ->
  reimplementado em numpy.
- A11 relogios + sazonalidade: tick_300 e range_25 5,9x passivo, ACF1~0;
  vol_500 < custo ativo -> PASS (relogio candidato, sem edge de timing).

~200+ variantes direcionais em 5 dias: com essa contagem, 4/5 por poucos
decimos e' sorte. NENHUMA frente direcional sobrevive. Sobrevivem:
`acf1` (vol) e B>A (execucao). Plano: acumular 20-50 pregoes (H1 pre-registrada).

## 21/12/2026 (12) — Missao multiagente (Fase 1+2): 14 hipoteses, 59 trials, auditor

Pre-registro `research/hypotheses.md` (A1-A5, B1-B3, C1-C4, D1-D2; h in
{5,15,30,60} s; custos 2,5/7,5). Harness unico `research/harness/`
(LODO 5-fold, purga 300 s, t por cluster de dia, WCB, DSR/MinBTL/PBO,
validado em 200 reps de ruido: P1 FP 2,5%, P2 0%, DSR 0/20).
Agentes A/B/C/D + auditor adversarial; N global = 59 trials.

RESULTADO: nenhum sobrevivente. Matriz agente x portao + veredito unico em
`research/consolidado.md`. Veredito: "PREVISAO SEM EXPLORACAO" (e nao
demonstrado para a maioria).
- A1/A2 (OFI, MLOFI5): P1 falha (IC -0,037/-0,039, 0/5; e reversao).
- A3 (deseq I): P1 passa (IC +0,0366, t 7,77, 5/5), P2 falha (extremo +0,12).
- A4 (microprice): P1 passa (+0,0371), P2 falha (+0,15; colinear c/ A3, corr
  0,989). Auditor: QUEBRADO (P2 artefato de escala + escada de posicao unica
  derruba: n 65196->4231, t 1,17).
- A5 beta_CKS: magnitude IC +0,234 mas nao direcao, nao paga custo.
- B1 (fluxo): P1 passa h5/h15 (IC 0,029/0,014), P2 falha (liq -2,25);
  B2 Hawkes IC<0; B3 filtro piora.
- C: C1 fill q0 0,83<0,85; C2 C_SA plano (confirma Onda 1); C3/C4 liq -1,9..-2,8.
- D: D1 IC +0,0515 5/5 mas extremo -2,0; D2 piora. BOCPD nao degenerou
  desta vez (0% >0,5; p99 0,0086). CUSUM 3,5% alarmes.
- P4: DSR 0,000 (N=59); sr0 2,339 vs sr por obs 0,031. MinBTL indefinido.
- BUG do harness `_p2`: `max(liq_longo, liq_curto)` no quantil |sinal|>=p80
  com r=sinal*alvo -> falso positivo em sinal de escala grande (contratos,
  pts, binario). Correto seria sign(sinal)*alvo - custo. NAO consertado
  (reportado por A, C e auditor). Corrigir antes do proximo bloco.
- Descoberta A: mascara de lacuna critica — sem ela o 14/12 (parada 5453 s)
  inflava IC do microprice de 0,03 para 0,68.
Falta: acumular 20-50 pregoes; re-rodar com o mesmo pre-registro.

## 21/12/2026 (13) — saneamento do harness + pre-registro do bloco novo

(1) Harness corrigido (research/harness/):
- P2: r = sign(sinal)*alvo (tamanho unitario); liq_extremo > custo (buffer
  2x), sem max(lado). O antigo sinal*alvo gerava falso positivo em sinal de
  escala grande (contratos/pts/binario) — o auditor tinha flagrado.
- Escada de posicao unica OBRIGATORIA embutida: p1/p2 finais = cru E escada
  (1 vaga em t+h). A-007 agora da passou=False (escada n=4231, t=1,17).
- DSR: n_eff via correlacao entre trials (n_eff_por_correlacao) e n_eff
  opcional no dsr; sr0 documentado na mesma base (Sharpe por obs).
- Custos OFICIAIS 2,56/7,56 (alinhados a sanitizacao.py); 2,5/7,5 aceitos
  (fase 1). Horizontes {180,300,900} s adicionados (HORIZONTES_ESTENDIDOS).
- Validacao em ruido (200 reps): P1 FP 0/200 (antes 2,5%), P2 FP 0/200.
  11 pytest passando; ruff limpo.

(2) Diagnostico de 1 pagina (research/diagnostico_reversao_hawkes_2026-12-21.md):
- A1/A2 IC negativo = REVERSAO GENUINA, nao convencao: OFI contemporaneo
  x dmid = +0,67..+0,80 (5/5 dias), futuro h=5/15 = -0,024..-0,069 (5/5
  negativos). OFI explica o movimento atual e o preco reverte.
- Hawkes B2: beta (b) no PISO do grid (0,020 em 5/5) -> n(beta) nao
  identificado; mu(t) varia por dia/hora (08/12 p50 62, 09/12 p50 45).
  Extender grid de beta se re-testar; IC negativo do preditor e
  consequencia do piso.

(3) Pre-registro do bloco novo congelado em pre_registro_H1.md:
- Regua oficial 2,56/7,56; horizontes alvo {180,300,900} s; {5..60} s so
  referencia; escada e P2 corrigido.
- Prioridade #1 = H1 (execucao passiva x regime beta_CKS), usando o poder de
  magnitude do A5 (|dmid| IC +0,234, 5/5).
- Serie sincronizada IND/WDO: INVIavel sem mudar o coletor (1 simbolo por
  sessao: config.simbolo/Sessao). Bloco novo = so WINZ26.
