# Agente C — Execução passiva e fila (C1–C4)

**Data:** 21/12/2026 · **Amostra:** WINZ26, 5 pregões (08, 09, 10, 11, 14/12/2026),
janela comum 09:52:38 → 14:41:57. **Régua:** `research/harness/` (LODO 5-fold,
purga/embargo 300 s, custos 2,5 / 7,5 pts, t por cluster de dia, WCB).
**Simulador de fila CONSERVADORA** (`sim_fila.py`): ordem nova entra atrás da
fila do topo real (BID 0 compra / ASK 0 venda); a fila à frente só é abatida
por tick com `(flags&96) IN (32,64)` do lado oposto e `last == p_ent`;
cancelamentos saem do fim da fila (não abatem a fila à frente); preenche
também se o preço atravessar o nível (`pb0 < p_ent` na compra / `pa0 > p_ent`
na venda); expiração 5 s; sem crossing, sem catch-up; não cruza lacuna > 3 s.

## 1. IDs dos trials (14 de 15 — `research/trials/C.csv`)

| id | hipótese | o que é |
|---|---|---|
| C-001 | C1 | fill por quartil de agressão (rajada 1 s, LODO), h=5 |
| C-002 | C1 | idem, h=15 |
| C-003 | C2 | C_SA por quartil de rajada 100 ms, h=5 |
| C-004 | C2 | C_SA quartil 100 ms, h=30 |
| C-005 | C2 | C_SA quartil 1 s, h=5 |
| C-006 | C2 | C_SA quartil 1 s, h=30 |
| C-007 | C3 | reversão \|I−0,5\| ≥ p90 (LODO), sinal contrário, h=5 |
| C-008 | C3 | idem, h=15 |
| C-009 | C3 | idem, h=30 |
| C-010 | C3 | idem, h=60 |
| C-011..C-014 | C4 | expiração 2 / 5 / 10 / 15 s, h=30 (grade inteira) |

## 2. Tabela bruto / líquido 2,5 / 7,5 / n_eventos / n_dias / dias positivos / t cluster / vs B0-B1-B2

Sinal de C1/C2 = lado da ordem na grade neutra 30 s (k%2), alvo = retorno da
perna executada (mid(t_exec+h) − p_ent)·lado; é teste de CALIBRAÇÃO da
execução, não de predição — o P1 de C1/C2 não é o critério pré-registrado.

| id | hip. | h | bruto | liq 2,5 | liq 7,5 | n_eventos | n_dias | dias+ | t cluster | IC | p_wild | P1 | P2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C-001 | C1 | 5 | −0,094 | −2,594 | −7,594 | 1859 | 5 | 3/5 | −0,73 | −0,027 | 0,867 | F | F |
| C-002 | C1 | 15 | +0,724 | −1,776 | −6,776 | 1858 | 5 | 5/5 | +2,69 | +0,047 | 0,061 | F | F |
| C-003 | C2 | 5 | +0,077 | −2,423 | −7,423 | 1859 | 5 | 2/5 | +0,72 | +0,026 | 0,867 | F | F |
| C-004 | C2 | 30 | +0,721 | −1,779 | −6,779 | 1856 | 5 | 3/5 | +0,14 | +0,004 | 0,881 | F | T* |
| C-005 | C2 | 5 | +0,077 | −2,423 | −7,423 | 1859 | 5 | 2/5 | +0,72 | +0,026 | 0,867 | F | F |
| C-006 | C2 | 30 | +0,721 | −1,779 | −6,779 | 1856 | 5 | 3/5 | +0,14 | +0,004 | 0,881 | F | T* |
| C-007 | C3 | 5 | +0,383 | −2,117 | −7,117 | 6189 | 5 | 2/5 | −0,15 | −0,003 | 0,819 | F | F |
| C-008 | C3 | 15 | +0,133 | −2,367 | −7,367 | 6186 | 5 | 3/5 | +0,00 | +0,000 | 1,000 | F | F |
| C-009 | C3 | 30 | −0,190 | −2,690 | −7,690 | 6172 | 5 | 3/5 | +0,07 | +0,003 | 0,815 | F | F |
| C-010 | C3 | 60 | −0,057 | −2,557 | −7,557 | 6154 | 5 | 2/5 | +0,33 | +0,014 | 0,876 | F | F |
| C-011 | C4 | 30 | −0,247 | −2,747 | −7,747 | 6011 | 5 | 2/5 | +0,08 | +0,003 | 0,876 | F | F |
| C-012 | C4 | 30 | −0,190 | −2,690 | −7,690 | 6172 | 5 | 3/5 | +0,07 | +0,003 | 0,815 | F | F |
| C-013 | C4 | 30 | +0,328 | −2,172 | −7,172 | 6241 | 5 | 3/5 | +0,25 | +0,008 | 0,757 | F | F |
| C-014 | C4 | 30 | +0,584 | −1,916 | −6,916 | 6263 | 5 | 3/5 | +0,34 | +0,011 | 0,757 | F | F |

`liq_7.5 = bruto − 7,5` e `liq_2.5 = bruto − 2,5` exatos (contabilidade de custo
do harness). (*) P2=True em C-004/C-006 é artefato do `_p2` (ver §4, item 1);
o número de dinheiro é liq_2,5 = −1,78.

**vs baselines (C3 h=30, `secundario.json`):** IC obs = +0,0026; p vs B0 = 0,86;
B1 = 0,0019 (IC obs > B1 por 0,0007, irrelevante); B2 p = 0,85 (não rejeita);
bate B1 e B2 falsos/irrelevantes. Nenhum sinal de C3 passa dos baselines.

**Queda bruto → passivo conservador (C3 h=30, exp=5):** bruto −0,190 por
ordem executada; fila conservadora fill 96% (4% não executam e ficam fora da
média) → líquido passivo −2,69. A queda é ≈ 2,5 pts de custo + o spread
embutido na perna (entrada no próprio lado do book, não no mid): o bruto já
nasce negativo (C3 h=30 bruto −0,19; 3/5 dias) e o custo 2,5 fecha o resto.
Em C3 h=5 bruto +0,38 → liq −2,12 (maior bruto, ainda negativo).

**C1 — fill rate por quartil de agressão (rajada 1 s, LODO, grade 30 s):**

| quartil | q0 | q1 | q2 | q3 |
|---|---|---|---|---|
| fill (média 5d) | 0,832 | 0,856 | 0,879 | 0,863 |
| por dia (08/09/10/11/14) | .90/.80/.78/.92/.75 | .84/.84/.85/.91/.82 | .90/.84/.85/.90/.91 | .91/.93/.87/.83/.78 |

Fill pooled por dia = 0,81–0,89. Critério C1 (≥ 0,85 em todos os quartis)
**falha em q0** (0,832; e em q1 por 0,006); não há monotonia (q3 < q2).
Seleção adversa por volume à frente (fora da régua): C_SA h=5 → q0 +2,04,
q1 +1,11, q2 +1,14, q3 +0,06 (positivo = contra a ordem) — não monotônica.

**C2 — C_SA por quartil de rajada (positivo = perna a descoberto):**

| w | h | q0 | q1 | q2 | q3 |
|---|---|---|---|---|---|
| 100 ms | 1 s | +2,99 | +3,95 | +3,85 | +4,11 |
| 100 ms | 5 s | +4,64 | +3,13 | +4,48 | +2,54 |
| 100 ms | 30 s | +8,64 | −1,00 | +7,57 | +8,45 |
| 1 s | 1 s | +3,59 | +2,80 | +4,08 | +4,23 |
| 1 s | 5 s | +4,03 | +1,80 | +5,65 | +3,31 |
| 1 s | 30 s | +5,15 | +4,82 | +7,79 | +5,81 |

Sem monotonia (q3 > q0 não se sustenta; q1 é o menor em h=5/30). Confirma o
Agente 4 da Onda 1: **C_SA plano por quartil de rajada** (ruído de ±3 pts).

**C3 — reversão de desequilíbrio extremo, sinal contrário, execução passiva
(p90 LODO; h=30):** bruto +0,19 em h=5, −0,19 em h=30, −0,06 em h=60; líquido
2,5 de −2,12 (h=5) a −2,69 (h=30); 3/5 dias+ em h=15/30, 2/5 em h=5/60;
t = −0,15…+0,33 (|t| < 2), p ≥ 0,75; **P1 e P2 falsos em todos os h.**
Por dia (h=30, exp=5): 08 alta +4,24 (−→ liq +1,74) · 09 alta +1,06 (−1,44) ·
10 baixa −0,18 (−2,68) · 11 baixa −3,16 (−5,66) · 14 lateral +2,86 (+0,36).
**Líquido > 0 em 1/5 dias** (só 08): alta 1/2, baixa 0/2, lateral 1/1 — P3
falha (não é positivo nos três regimes). Não há diferença sistemática entre
regimes: o sinal não foi demonstrado.

**C4 — expiração 2/5/10/15 s (h=30):** fill pooled 92,4–98,8%; bruto
−0,25 / −0,19 / +0,33 / +0,58; líquido 2,5 −2,75 / −2,69 / −2,17 / −1,92.
**Nenhuma expiração paga**; o ganho cresce suave com a expiração (não é
artefato só em 10/15 s). Grade inteira reportada, sem "melhor de K"; o ponto
pré-registrado é 5 s.

## 3. Portão onde parou

**P1** (IC > 0, |t| ≥ 2,0, ≥ 3/5 dias, p < 0,05) — **não passou**: C3 tem
|t| = 0,00–0,33 e p ≥ 0,75 em todos os h; C1/C2 têm IC ≈ 0 (e são calibração,
não predição). **P2** (quantil extremo líquido > custo) — **não passou**
em C1/C3/C4 (liq_2,5 ≈ −2,5); C-004/C-006 marcam P2=True por artefato do
`_p2` mas o líquido é −1,78. **P3** (líquido > 0 em dias de alta, baixa e
lateral) — **não passou**: líquido positivo em 1/5 dias (só 08); 0/2 em baixa.
**C1** falha no critério próprio (fill ≤ 0,85 em q0/q1, sem monotonia);
**C2** falha na monotonia (plano); **C4** não resgata (nenhuma expiração paga).
**P4 (deflação):** DSR = 0,0 com N = 14, 15 e 60; MinBTL = None
(sr_hat = 0,024 ≤ sr0 = 1,74); PBO/CSCV não aplicável (14 configs < 16).
**Veredito:** **NAO PASSOU em todos os portões — nenhum candidato a alpha.**

## 4. O que PODE estar errado (mín. 3)

1. **`_p2` do harness marca P2=True para C-004/C-006 com bruto +0,72 < 2,5.**
   Causa: `_p2` compara `max(liq_2.5_longo, liq_2.5_curto)` — com sinal
   binário (+1/−1) um dos lados fica > 2,5 — e não exige `bruto > custo` no
   pooled nem que o quantil extremo seja o lado previsto. É falso positivo
   de P2; o número de dinheiro é liq_2,5 = −1,78.
2. **Fila conservadora sem cancelamentos (sem L3).** "Cancelamentos saem do
   fim" é uma aproximação: só negócios com `last == p_ent` e lado oposto
   abatem a fila à frente. Cancelamentos reais reduzem a fila → o fill real
   seria MAIOR que o simulado (não menor); ainda assim o fill é 0,81–0,89 e o
   custo "2,5 + spread embutido na perna" domina o bruto. Não modelamos a
   fila do lado oposto nem a ordem de chegada/cancelamento; a fila à frente é
   a do snapshot `t0`, sem atualização contínua (limite sem L3).
3. **Latência e catch-up.** A ordem passiva entra no snapshot `t0` (sem
   +100 ms) e não há catch-up: `p_ent` é BID0/ASK0 em `t0`. Em execução real
   o sinal é conhecido em `t0+latência` e a ordem pega a fila que existir
   nesse instante (o sinal C3 reocupa o livro em velocidade). A ausência de
   catch-up também exclui os 4–6% não preenchidos da média — viés de seleção
   (o não-fill tende a ser o caso em que o preço fugiu).
4. **"Bruto" para ordem passiva.** O bruto é (mid(t_exec+h) − p_ent)·lado,
   já inclui o meio-spread de entrada; comparar com CUSTO_PASSIVO 2,5 no
   `avaliar` segue a convenção do harness, mas a métrica só é média sobre
   executados (o não-executado vale 0, não NaN) → superestima a captura.
5. **Sobreposição temporal.** A grade C3 amostra a cada 1 s com h=30/60 s:
   cada evento cai dentro do horizonte dos anteriores. O cluster de dia
   corrige a correlação entre dias, não a sobreposição intra-dia; IC e t
   ficam otimistas/pessimistas de forma não controlada (não muda o sinal nulo
   aqui, mas o t não é independente).
6. **Os 5 dias não são i.i.d.** 08/09 são tendência de alta, 10/11 de baixa,
   14 lateral (drift de +365/+1445/−800/−900/−860 pts). P3 "alta, baixa e
   lateral" com 2/2/1 dias tem potência nula; o fill de q0 (74–92%) varia
   por dia mais que entre quartis — qualquer leitura de regime é frágil.

## 5. Trials usados

**14 de 15** (`C-001`..`C-014`, `research/trials/C.csv`): C1 = 2, C2 = 4,
C3 = 4, C4 = 4. Sobra 1 trial. N global para DSR/PBO = total de todos os
agentes (nesta sessão, só C: 14; com N = 60 o DSR continua 0,0).

## Arquivos gerados (só em `research/agentes/C/` e o ledger)

`sim_fila.py`, `eventos.py`, `rodar_trials.py`, `sec_relatorio.py`,
`deflacao_c.py`, `diag.py`, `probe_*.py`, `trials_resumo.json`,
`secundario.json`, `relatorio.md`; ledger `research/trials/C.csv`.
