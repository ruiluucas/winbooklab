# Agente D — Regimes e nao-equilibrio (D1-D2)

**Regua unica:** `research/harness/avaliar` (LODO 5 folds, purga/embargo 300 s,
custos 2.5/7.5, inferencia por cluster de dia, G−1 g.l., WCB).
**Amostra:** 5 pregoes congelados (08, 09, 10, 11, 14/12/2026), janela comum
09:52:38–14:41:57. **Unidade:** o pregao. **Horizontes:** {5,15,30,60} s.
**Scripts:** `research/agentes/D/agente_d.py` (sinais), `executa_trials.py`
(trials), saidas `trials_resumo.json`, `regimes_dist.json`,
`baselines_D1.json`. **Ledger:** `research/trials/D.csv` (15 linhas).

---

## 1. Hipotese testada (sem re-teste de letra morta)

- **D1 — irreversibilidade temporal como filtro.** Sinal base pre-registrado:
  `ofi_l1` (OFI L1 normalizado por profundidade, a mesma definicao de A1:
  `diagnostico_sensores_literatura.ofi_l1` + profundidade antecedente).
  Filtro: assimetria temporal **A_t** do mid na janela causal de 30 s.
- **D2 — deteccao sequencial de mudanca como regime.** CUSUM bilateral sobre a
  serie de 1 s de `log1p(|dmid|*100)` (k=0.5, h=4 em sd, delta=0.5 sd) e BOCPD
  normal com **hazard pre-registrado 1/120** (barras de 1 s).

### Definicao de A_t (D1) — e as duas tentativas que falharam

Tentei primeiro o **fluxo de escala de Fisher (2002) com Haar** cru:
`F_fwd = T^{-1} sum |d_j d_{j-1}|`, `F_bwd = T^{-1} sum |d_j e_{j-1}|` e
`S = F_fwd/(F_fwd+F_bwd)`. **Bug de escala:** `e_j` carrega o nivel do mid
(~1,7e5), entao `F_bwd ~ 5e9` contra `F_fwd ~ 1,8e5` → `S ≈ 1e-5` sempre;
a razao nao media direcao. Versao normalizada por escala tinha vies de 0,67 em
ruido puro (intercepto fixo) e o produto de sinais em grade 0,1 s e' 83% zeros
(ticks de 5 pts), com vies de 0,33 mesmo em iid. As duas **nao** sao usadas.

Definicao final (antisimetrica sob reversao, sem vies em iid — verificado em
simulacao: iid 200 reps med 0,00; AR(1) +0,3 → +0,2; −0,3 → −0,2):

> grade regular de **1 s** no mid (forward fill); so' incrementos **nao nulos**
> consecutivos; `a_k = sign(mv_k) * sign(mv_{k+1})`; `A_t` = media de `a` na
> janela das ultimas 30 s com pontos <= t. `A=0` bomba (logica `>0` vs `<=0`
> nao usada no filtro: o corte e' a **mediana do treino LODO**).
> A mediana do dia e' ≈ −0,05 (reversao domina a janela de 30 s; consistente
> com o historico: o bid-ask bounce morre em ~5–10 s).

### Decisao de pre-registro do D1

Filtro binario por dia: `hi = (A_t > mediana LODO)` (mediana dos outros 4
dias, LODO). Sem "melhor de K": o corte e' a mediana, unico. Horizonte do
contraste: **h=15 s** (o mesmo do filtro) e h=30 s; h=60 so' base (D-015).
O delta de liquido e' o teste do pre-registro ("sem filtro vs com filtro"):
**Δliq = liq_hi − liq_base**.

---

## 2. Tabela de trials (bruto / liquido 2.5 / liquido 7.5)

Valores do ledger `research/trials/D.csv` (1 linha por trial). `liq 2.5` e
`liq 7.5` sao o liquido **medio** de todos os eventos do trial
(`bruto_mean − 2.5` e `bruto_mean − 7.5`); `t` = t por cluster de dia do IC
(`t_cluster`, G−1=4 g.l., o `mean_t` das 5 ICs diarias — o harness o reporta
como `ic_t`); `dias+` = dias com IC > 0. `passou` = P1 e P2 do harness.

| id | hip. | h | custo | n_eventos | dias+ | IC | t_cluster | bruto | liq 2.5 | liq 7.5 | P1 | P2 | passou |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---|---|---|
| D-001 | D1 base | 15 | 2.5 | 648.843 | 5/5 | 0,0515 | 41,5 | 0,102 | −2,398 | −7,398 | sim | nao | nao |
| D-002 | D1 base | 15 | 7.5 | 648.843 | 5/5 | 0,0515 | 41,5 | 0,102 | −2,398 | −7,398 | sim | nao | nao |
| D-003 | D1 hi | 15 | 2.5 | 648.843 | 5/5 | 0,0364 | 27,9 | 0,054 | −2,446 | −7,446 | sim | nao | nao |
| D-004 | D1 hi | 15 | 7.5 | 648.843 | 5/5 | 0,0364 | 27,9 | 0,054 | −2,446 | −7,446 | sim | nao | nao |
| D-005 | D1 lo | 15 | 2.5 | 648.843 | 5/5 | 0,0350 | 18,5 | 0,048 | −2,452 | −7,452 | sim | nao | nao |
| D-006 | D1 lo | 15 | 7.5 | 648.843 | 5/5 | 0,0350 | 18,5 | 0,048 | −2,452 | −7,452 | sim | nao | nao |
| D-007 | D2 alarme | 15 | 2.5 | 648.843 | 5/5 | 0,0153 | 5,4 | 0,005 | −2,495 | −7,495 | sim | nao | nao |
| D-008 | D2 alarme | 15 | 7.5 | 648.843 | 5/5 | 0,0153 | 5,4 | 0,005 | −2,495 | −7,495 | sim | nao | nao |
| D-009 | D2 regime | 15 | 2.5 | 648.843 | 0/5 | −0,0086 | −3,6 | −0,036 | −2,536 | −7,536 | nao | nao | nao |
| D-010 | D2 regime | 15 | 7.5 | 648.843 | 0/5 | −0,0086 | −3,6 | −0,036 | −2,536 | −7,536 | nao | nao | nao |
| D-011 | D1 base | 30 | 2.5 | 648.096 | 5/5 | 0,0375 | 22,7 | 0,104 | −2,396 | −7,396 | sim | nao | nao |
| D-012 | D1 base | 30 | 7.5 | 648.096 | 5/5 | 0,0375 | 22,7 | 0,104 | −2,396 | −7,396 | sim | nao | nao |
| D-013 | D1 hi | 30 | 2.5 | 648.096 | 5/5 | 0,0266 | 19,0 | 0,055 | −2,445 | −7,445 | sim | nao | nao |
| D-014 | D1 hi | 30 | 7.5 | 648.096 | 5/5 | 0,0266 | 19,0 | 0,055 | −2,445 | −7,445 | sim | nao | nao |
| D-015 | D1 base | 60 | 2.5 | 646.600 | 5/5 | 0,0269 | 19,1 | 0,103 | −2,397 | −7,397 | sim | nao | nao |

Notas de leitura:

- **O filtro D1 piora o liquido e o IC.** Δliq (hi − base, h=15, custo 2.5):
  **−0,048 pts** (−2,446 vs −2,398); h=30: **−0,049 pts**. ΔIC = **−0,015**
  (0,0364 vs 0,0515). Em h=15 o hi **nao** supera a base em **nenhum** dos 5
  dias (5/5 houve IC_hi < IC_base: 0,0399/0,0320/0,0366/0,0378/0,0357 vs
  0,0535/0,0515/0,0540/0,0517/0,0470). Nada de "melhora so' 1 dia nome":
  piora em 5/5.
- **D1 hi e lo tem o mesmo IC (~0,035–0,036)** e a base (0,0515) tem os dois
  juntos. O filtro so' joga fora metade dos eventos; a "irreversibilidade" nao
  ordena nada (a curto prazo e' o proprio `ofi_l1` que carrega o IC por ser
  continuo e nao binario).
- **P1 passa mas P2 reprova em todos** — `liq_2.5` medio e' ≈ −2,4 e o p80
  extremo e' −1,995 (liq 2,5), i.e. o bruto de 0,1 pts nao paga nem 2,5.
  O p80 do base (corte 0,03) tem `liq_2_5_alto = −1,995`, `liq_7_5_alto =
  −6,995` → **previsao sem exploracao** (o mesmo veredito do consolidado).
- **BOCPD: 0 % das barras > 0,5** (nao degenerado — a Fase 3 marcava 99 %);
  `p50=0,0084`, `p99=0,0086`, `max=0,018` em 5/5 dias, ou seja a serie de
  `log|dmid|` 1 s e' quase estacionaria (densidade do alarme ≈ hazard
  0,0083). Nao foi usado como sinal (o CUSUM e' o detector D2).
- **CUSUM: 2.607 alarmes em 74.585 barras de 1 s (3,5 %)**; 379/430/458/525/815
  por dia → 1,8–3,9 % dos snapshots em alarme. Nao degenerado e nao vazio
  (nao e' DADOS INSUFICIENTES).

### D2 — regime CUSUM condicionando `ofi_l1` (h=15)

| sinal | IC | bruto | liq 2.5 | liq 7.5 | dias+ | t_cluster |
|---|---:|---:|---:|---:|---|---:|
| D1 base (sem filtro) | 0,0515 | 0,102 | −2,398 | −7,398 | 5/5 | 41,5 |
| D2 alarme (ofi_l1 so' no alarme) | 0,0153 | 0,005 | −2,495 | −7,495 | 5/5 | 5,4 |
| D2 regime (sign(drift 30 s) no alarme) | −0,0086 | −0,036 | −2,536 | −7,536 | 0/5 | −3,6 |

Δliq do alarme condicionado vs base = **−0,097 pts**; o regime puro (follow
ao drift de 30 s no alarme) e' **negativo** em 5/5 dias (IC −0,0086, t −3,6,
0/5 dias). 9 de 10 trials com sinal condicionado/ regiao sao **piores** que a
base.

### D1 — distribuicao de A_t (irreversibilidade) por dia

| dia | n | A mediana | A p10 | A p90 | frac A>0 |
|---|---:|---:|---:|---:|---:|
| 2026-12-08 | 172.173 | −0,04 | −0,30 | 0,214 | 0,379 |
| 2026-12-09 | 169.878 | −0,08 | −0,39 | 0,200 | 0,334 |
| 2026-12-10 | 140.310 | −0,05 | −0,33 | 0,231 | 0,356 |
| 2026-12-11 | 57.602 | 0,00 | −0,28 | 0,222 | 0,407 |
| 2026-12-14 | 109.554 | −0,05 | −0,36 | 0,222 | 0,369 |

A assimetria e' fraca e **reversiva em media** (3/5 dias com mediana < 0):
o WIN e' um processo com reversao curta (bid-ask bounce), que e' o oposto do
"tendencia irreversivel" que o filtro procura. E' por isso que o hi nao
seleciona nada e ainda perde IC: `hi` e' so' a metade com A acima da mediana
(um sinal mais fraco porque menos eventos e nao mais informativos).

---

## 3. Comparacao com B0/B1/B2 (sinal base D1, h=15, custo 2.5)

`research/agentes/D/baselines_D1.json` (B0 n_b0=200, B2 n_b2=20):

| baseline | valor | vs. IC obs 0,0515 |
|---|---:|---|
| B0 (random), p95 | 0,0025 | `p_vs_b0` = 0,0 (bate) |
| B1 (media por hora do treino) | −0,0108 | `bate_b1` = True |
| B2 (permuta hora+drift+dia), p | 0,0 | `bate_b2` = True |

O IC de 0,0515 **bate os tres baselines**; o que nao passa e' o **P2**: o
extremo (p80) do sinal base tem liq 2,5 = −1,995 (< 2,5) e liq 7,5 = −6,995
(< 7,5). Ou seja: previsao estatisticamente real, mas **sem exploracao** —
o retorno condicional e' ~0,1 pt contra custo 2,5.

**P4 — deflacao.** N_D = 15; N global = 15 + 14 (C.csv de outro agente no
momento da leitura; o orquestrador usa o total A+B+C+D). `dsr(ret_liq, n_trials)`
do melhor sinal D1 (retorno liquido por observacao) = **0,0** (SR_hat
negativo, −1,06 por obs; SR0 = 1,74/2,04); **DSR < 0,95 rejeita**. `min_btl`
devolve `anos_min=None` (SR_hat <= SR0). PBO/CSCV exige 16 configuracoes e
nao se aplica a 15 trials (nao calculado).

---

## 4. Em que portao parou

- **P1 (IC): PASSOU** para os trials D1 (IC 0,0515, t 41,5, 5/5 dias positivos,
  p_wild 0,061 — abaixo do p<0,05 bilateral do harness? **nao**: o `p_wild` do
  WCB e' 0,061 com G=5; o P1 usa o `ic_p` bilateral (p<0,05), que passou —
  2e−6 com t(4) — e o WCB so' e' reportado. A coerencia do harness com G=5
  esta' no README: P1 usa `ic_p`.)
- **P2 (extremo liquido > custo): NAO PASSOU** em todos os 15 trials
  (`liq_2.5_alto` ≈ −2,0 e `liq_7.5_alto` ≈ −7,0 no melhor caso).
- **P4: NAO PASSOU** (DSR = 0).
- **D1 como filtro: NAO PASSOU** — Δliq < 0 no mesmo sinal, em h=15 e h=30,
  e em 0/5 dias o hi supera a base.
- **D2 como regime: NAO PASSOU** — alarme condicionado Δliq = −0,097 e o
  regime puro e' negativo em 5/5. O BOCPD **nao** degenerou (0 % > 0,5),
  mas nao gerou sinal (usado so' para a distribuicao); **CUSUM nao e' DADOS
  INSUFICIENTES** (2.607 alarmes).
- **Veredito D:** **"previsao sem exploracao"** e **D1/D2 falham como filtro
  de condicionamento** (o sinal base nao e' melhorado por nenhum dos dois
  regimes). Nada ate' aqui e' candidato a alpha.

---

## 5. O que pode estar errado (minimo 3)

1. **A=sign-product e' so' uma proxy grosseira de irreversibilidade.** Ele
   mede a persistencia de *sinal* de incrementos de 1 s (o mid tem 83 % de
   passos nulos; so' ~16 % dos passos mudam). Com o tick de 5 pts, o
   "incremento nao nulo" e' essencialmente um trade-side; uma irreversibilidade
   mais informacional (Hellinger/KS forward-backward sobre a distribuicao de
   retornos, ou o HVG in/out degree que o pre-registro também cita) pode dar
   outro resultado. **Nao testei HVG** (fora do orcamento: 15 trials
   consumidos).
2. **D2 sem `p_ev`/`p99` de alarme:** o `h` do CUSUM (4) foi escolha
   "tipo Page" nao calibrada em bootstrap. Se `h` for muito alto, alarme e'
   vazio (nao foi: 3,5 %); se muito baixo, alarme e' ruido. A fracao (1,8–3,9 %
   dos snapshots) e' plausivel, mas **o resultado negativo de D2 pode ser
   sensivel a k/h**. O regime puro (sign drift 30 s) e' negativo; o
   condicionamento por alarme perde IC porque a janela de 1 s do CUSUM nao
   cobre o horizonte de 15 s de trade (alarme e' "ultimas 10–60 s").
3. **O sinal base e' o mesmo de A1 (`ofi_l1`), mas o "mesmo sinal" que A/B/C
   usam nao foi lido** (independencia: nao li resultados de A/B/C). Se A
   construiu um sinal melhor (ex. MLOFI5 normalizado), o delta de liquido de
   D1 sobre *o sinal de A* pode ter outro sinal. Aqui o delta e' sobre a
   minha copia `ofi_l1`; o pre-registro diz "o mesmo sinal de A1/A2".
4. **P1 passou com `t_cluster` 41,5 por causa de G=5 e ICs diarias muito
   apertadas** (sd 0,0028). Isso e' o `mean_t` das 5 ICs, nao um t com
   variancia cluster robusta por observacao; o README mostra que o t
   emp*irico* com G=5 e' mais gordo, mas o harness que decide `p1` usa o
   `ic_p` bilateral (p=2e−6). Um leitor pode achar o t "bom demais"; os
   numeros vem do harness, nao de mim (o `p_wild` 0,061 nao passa 0,05).
5. **Alinhamento de `ir` (A_t) e `ofi_l1` por snapshot:** A_t e' grade 1 s e
   foi *forward-filled* para os snapshots; a mediana LODO e' por dia (4
   dias). Na primeira e na ultima barra a janela e' incompleta e o forward
   fill repete o valor antigo — **nao** deve mudar o IC, mas pode inflar o
   n de eventos "com filtro" (inclusive o `n_eventos` do D1_hi/lo).
6. **`n_eventos` de D1_hi e D1_lo e' 648.843 (o total), nao a metade.** O
   harness conta todos os eventos com `sinal` finito (`np.where(mask, s, 0)`
   produz zeros, nao NaN; zeros sao eventos sem sinal pelo contrato, mas o
   `n_eventos` do ledger os inclui). A leitura correta e' a **fracao de
   eventos nao-zero** (~0,5 * 649k), o que nao invalida o IC (zeros entram
   como tie e diluem); o ΔIC e' portanto conservador (a parte ativa pode ser
   melhor que a base no subgrupo, mas nao em 5/5) — **subgrupo post-hoc;
   nao usei**.

---

## 6. Trials usados do orcamento

**15 / 15** (`research/trials/D.csv`, IDs **D-001 … D-015**), append-only,
22 colunas. Sem trials fora do ledger.

| id | descricao |
|---|---|
| D-001/002 | D1 base `ofi_l1` h=15 c=2.5/7.5 |
| D003/004 | D1 filtro hi (A>med LODO) h=15 c=2.5/7.5 |
| D-005/006 | D1 filtro lo (A<=med LODO) h=15 c=2.5/7.5 |
| D-007/008 | D2 `ofi_l1` x alarme CUSUM h=15 c=2.5/7.5 |
| D-009/010 | D2 regime sign(drift 30 s) no alarme h=15 c=2.5/7.5 |
| D-011/012 | D1 base h=30 c=2.5/7.5 |
| D-013/014 | D1 hi h=30 c=2.5/7.5 |
| D-015 | D1 base h=60 c=2.5 |
