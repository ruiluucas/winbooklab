# Agente A — OFI/MLOFI e desequilíbrio (A1–A5)

**Data:** 21/12/2026 · **Régua única:** `research/harness/` (custos 2,5 / 7,5;
h ∈ {5, 15, 30, 60} s; LODO 5-fold com purga/embargo 300 s; t por cluster de
dia G−1 g.l.; Wild Cluster Bootstrap). **Ledger:** `research/trials/A.csv`
(A-001…A-015) e `research/trials_global.csv`. **Orçamento:** 15/15 trials.

---

## 1. Hipóteses testadas (ids)

- **A1 — OFI de topo (OFI_L1 acumulado em h)** prevê `Δmid`? (A-001, A-002, A-014, A-015)
- **A2 — MLOFI5** (OFI dos 5 níveis acumulado) supera o de topo? Ganho incremental
  bivariado sobre OFI_L1 (A-003, A-004, A-011).
- **A3 — Desequilíbrio `I = Qb/(Qb+Qa) − 0,5` (topo)** adiciona ao OFI?
  Teste bivariado com OFI (A-005, A-006, A-012).
- **A4 — `microprice − mid`** prevê em h ≥ 5 s, OOS com purga/embargo?
  (A-007, A-008, A-013).
- **A5 — `beta_CKS = cov(Δmid, OFI_CKS)/var(OFI_CKS)` em janela 60 s** como
  **moderador de regime** (não direção): magnitude `|Δmid|` e condicionamento de
  A1 no quantil de beta (A-009, A-010).

**Construção dos eventos (idêntica nos 15 trials).** Grade regular de 1 s
sobre os snapshots do book (`grade` em `sinais_a.py`), **5 pregões
concatenados**, `alvo = mid[t+h] − mid[t]` em BRUTO (pts), feature em `t`
usa só snapshots ≤ t (verificado: sinal recomposto com a série truncada em
`t` é idêntico até 1e-12). **Máscara de lacuna:** pontos de grade cujo
`[t, t+h]` contém `dt > 3 s` entre snapshots são removidos. Isso importa:
o 14/12 tem uma parada de **5453 s** (11:11→12:42) e o 11/12 uma de 2489 s;
sem a máscara, centenas de pontos repetem o mesmo snapshot e o alvo vira o
salto de reabertura (|Δmid| ≈ 300 pts), inflando o IC do microprice de 0,03
para **0,68** no 14/12. Com a máscara: micro h=15 por dia = 0,022 / 0,044 /
0,046 / 0,044 / 0,030.

**Sinal em unidades naturais.** OFI (contratos), `I` (adimensional), microprice
(pts). O harness faz `r = sinal·alvo` e `liq = r − custo`, então o "líquido"
por observação depende da escala do sinal e **não é PnL**. A leitura económica
(pts por evento, lado previsto) está na seção 2b, calculada como
`sign(sinal)·alvo` no quantil |sinal| ≥ p80.

---

## 2. Tabela dos trials (harness)

| id | hip | sinal | h | c | n_ev | n_dias | dias+ | IC | t_cl | p | p_wild | bruto | liq_2,5 | liq_7,5 | P1 | P2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A-001 | A1 | ofi1_L1 | 15 | 2.5 | 65196 | 5 | 0/5 | −0.0371 | −4.23 | 0.0134 | 0.0606 | −60.65 | −63.15 | −68.15 | False | True |
| A-002 | A1 | ofi1_L1 | 15 | 7.5 | 65196 | 5 | 0/5 | −0.0371 | −4.23 | 0.0134 | 0.0606 | −60.65 | −63.15 | −68.15 | False | True |
| A-003 | A2 | ofi5_L1L5 | 15 | 2.5 | 65196 | 5 | 0/5 | −0.0393 | −5.12 | 0.0069 | 0.0606 | −2066.49 | −2068.99 | −2073.99 | False | True |
| A-004 | A2 | ofi5_L1L5 | 15 | 7.5 | 65196 | 5 | 0/5 | −0.0393 | −5.12 | 0.0069 | 0.0606 | −2066.49 | −2068.99 | −2073.99 | False | True |
| A-005 | A3 | deseq_I | 15 | 2.5 | 65196 | 5 | 5/5 | 0.0366 | 7.77 | 0.0015 | 0.0606 | 0.67 | −1.83 | −6.83 | **True** | False |
| A-006 | A3 | deseq_I | 15 | 7.5 | 65196 | 5 | 5/5 | 0.0366 | 7.77 | 0.0015 | 0.0606 | 0.67 | −1.83 | −6.83 | **True** | False |
| A-007 | A4 | micro_mid | 15 | 2.5 | 65196 | 5 | 5/5 | 0.0371 | 8.00 | 0.0013 | 0.0606 | 1.70 | −0.80 | −5.80 | **True** | **True** |
| A-008 | A4 | micro_mid | 15 | 7.5 | 65196 | 5 | 5/5 | 0.0371 | 8.00 | 0.0013 | 0.0606 | 1.70 | −0.80 | −5.80 | **True** | False |
| A-009 | A5 | beta_absdmid | 15 | 2.5 | 65160 | 5 | 5/5 | 0.2344 | 12.02 | 0.0003 | 0.0606 | 0.11 | −2.39 | −7.39 | **True** | False |
| A-010 | A5 | ofi1_beta_hi | 15 | 2.5 | 19548 | 5 | 0/5 | −0.0660 | −3.41 | 0.0270 | 0.0606 | −197.34 | −199.84 | −204.84 | False | True |
| A-011 | A2 | ofi5_res_ofi1 | 15 | 2.5 | 65196 | 5 | 1/5 | −0.0210 | −1.55 | 0.1955 | 0.2492 | −1275.84 | −1278.34 | −1283.34 | False | True |
| A-012 | A3 | I_res_ofi1 | 15 | 2.5 | 65196 | 5 | 5/5 | 0.0374 | 7.86 | 0.0014 | 0.0606 | 0.67 | −1.83 | −6.83 | **True** | False |
| A-013 | A4 | micro_mid_h5 | 5 | 2.5 | 65320 | 5 | 5/5 | 0.0573 | 10.02 | 0.0006 | 0.0606 | 1.42 | −1.08 | −6.08 | **True** | False |
| A-014 | A1 | ofi1_L1_h5 | 5 | 2.5 | 65320 | 5 | 0/5 | −0.0460 | −5.85 | 0.0043 | 0.0606 | −110.42 | −112.92 | −117.92 | False | False |
| A-015 | A1 | ofi1_L1_h30 | 30 | 2.5 | 64975 | 5 | 2/5 | −0.0231 | −1.18 | 0.3048 | 0.3145 | −284.18 | −286.68 | −291.68 | False | True |

> `bruto`/`liq_*` são `sinal·alvo` e `sinal·alvo − c` do harness (unidade =
> unidade do sinal × pts). Para OFI em contratos isso vira milhares; **não é
> PnL**. A leitura em pts/evento está em 2b. `p` = bilateral com G−1 g.l.;
> `p_wild` = WCB de 1.500 replicações (mínimo possível ≈ 0,0007).

### 2a. IC por dia (5 pregões)

| id | sinal | 08/12 | 09/12 | 10/12 | 11/12 | 14/12 |
|---|---|---|---|---|---|---|
| A-001 | ofi1_L1 h15 | −0.018 | −0.030 | −0.034 | −0.034 | −0.070 |
| A-003 | ofi5_L1L5 h15 | −0.020 | −0.036 | −0.050 | −0.027 | −0.063 |
| A-005 | I h15 | +0.022 | +0.044 | +0.046 | +0.042 | +0.030 |
| A-007 | micro h15 | +0.022 | +0.044 | +0.046 | +0.044 | +0.030 |
| A-009 | beta→\|Δmid\| h15 | +0.241 | +0.260 | +0.276 | +0.163 | +0.232 |
| A-011 | ofi5_res_ofi1 | −0.015 | −0.028 | −0.067 | −0.012 | +0.017 |
| A-012 | I_res_ofi1 | +0.022 | +0.044 | +0.047 | +0.043 | +0.031 |
| A-013 | micro h5 | +0.048 | +0.077 | +0.062 | +0.054 | +0.045 |
| A-014 | ofi1 h5 | −0.035 | −0.060 | −0.042 | −0.068 | −0.026 |
| A-015 | ofi1 h30 | +0.016 | −0.050 | +0.031 | −0.042 | −0.071 |

**A3 e A4 são a mesma variável** (colineares): `microprice − mid = I·spread/2`
e o spread mediano é 5 pts em 96,5% dos snapshots → `micro ≈ 2,5·I`.
corr(I, micro) = 0,989. A diferença de IC (0,0366 vs 0,0371) é só o spread
variável. Não são dois testemunhos independentes.

### 2b. Economia real (extremo |sinal| ≥ p80, `sign(sinal)·alvo` em pts/evento)

| sinal | h | bruto pts | liq_2,5 | liq_7,5 | n_ext | por dia (08/09/10/11/14) |
|---|---|---|---|---|---|---|
| micro | 15 | **2,65** | **+0,15** | −4,85 | 13060 | 1,58 · 1,96 · 3,93 · 2,62 · 3,30 |
| I | 15 | 2,62 | +0,12 | −4,88 | 13040 | 1,67 · 1,72 · 4,01 · 2,32 · 3,39 |
| ofi1 | 15 | 0,46 | −2,04 | −7,04 | 13044 | 3,21 · −0,14 · 0,20 · −3,48 · −0,64 |
| ofi5 | 15 | 0,52 | −1,98 | −6,98 | 13043 | 3,53 · −0,52 · 0,07 · −4,76 · 0,88 |
| micro | 5 | 1,63 | −0,87 | −5,87 | 13080 | 1,59 · 1,70 · 1,84 · 0,46 · 1,85 |
| ofi1 | 5 | −0,35 | −2,85 | −7,85 | 13102 | 0,52 · −0,74 · −0,70 · −2,99 · 0,52 |
| ofi1 | 30 | −0,38 | −2,88 | −7,88 | 13015 | 0,94 · −4,75 · 5,59 · −8,94 · 0,64 |

**Leitura:** microprice a h=15 tem **+0,15 pts líquido passivo** no extremo,
5/5 dias positivos, mas **−4,85 pts no ativo**. Persistência zero: o IC cair
de 0,057 (h=5) para 0,037 (h=15) para 0,024 (h=30) para 0,016 (h=60) é o
decaimento esperado de um sinal de meio-spread, não de alpha.

### 2c. Comparação com B0/B1/B2 (rodada por sinal, 5 dias, seed 0)

| sinal | h | IC obs | B1 IC | bate B1 | B2 p | bate B2 | p vs B0 |
|---|---|---|---|---|---|---|---|
| ofi1 | 15 | −0.0371 | −0.0047 | não | 0.000 | sim (negativo) | 0.000 |
| ofi5 | 15 | −0.0393 | +0.0021 | não | 0.000 | sim (negativo) | 0.000 |
| I | 15 | +0.0366 | −0.0129 | **sim** | 0.000 | **sim** | 0.000 |
| micro | 15 | +0.0371 | −0.0140 | **sim** | 0.000 | **sim** | 0.000 |
| micro | 5 | +0.0573 | +0.0035 | **sim** | 0.000 | **sim** | 0.000 |
| ofi1 | 5 | −0.0460 | −0.0003 | não | 0.000 | sim (negativo) | 0.000 |
| ofi1 | 30 | −0.0231 | +0.0112 | não | 0.000 | sim (negativo) | 0.000 |

B0 (random sign, 300 rep): IC médio 0,0002, p95 0,0068 → os ICs de A3/A4
(0,037) e de A1 (−0,037) estão muito fora da nula. B2 (permutação dentro de
(dia, hora)) p = 0,000 em tudo — a informação horária não explica o IC.

**A1/A2 ficam do lado NEGATIVO.** O OFI contemporâneo tem corr 0,62 com o
Δmid do mesmo snapshot (CKS: impacto), mas o acumulado em (t−h, t] prevê
**reversão** em h=5 e h=15: IC −0,037 (t=−4,23), 0/5 dias. Contratar a
direção do OFI perde dinheiro (−2,04 pts líquido passivo no extremo, h=15).

---

## 3. Em qual portão parou e por quê

**A1 e A2 — REJEITADAS no P1.** IC médio ≈ −0,037 (A1) / −0,039 (A2), t
−4,23 / −5,12, **0/5 dias positivos**; P1 exige IC>0 e ≥3/5 dias. O `P2=True`
mostrado no ledger é artefato de escala: o harness usa `sinal·alvo` e o sinal
está em contratos (bruto −60 / −2066), então `|sinal|>=p80` acerta o lado
por construção de magnitude; na leitura em pts (2b) o extremo é −2,04 (A1) e
−1,98 (A2) líquido passivo. **Não há edge; há reversão.**

**A3 — REJEITADA no P2.** P1 passa (IC +0,0366, t 7,77, 5/5 dias, p 0,0015,
bate B1/B2), mas o extremo yield só **+0,12 pts** líquido passivo (P2 exige
> 2,5) e −4,88 no ativo.

**A4 — REJEITADA no P2 (e colinear com A3).** P1 passa (IC +0,0371, t 8,00,
5/5, p 0,0013, bate B1/B2); no extremo micro h=15: bruto 2,65, **liq_2,5
+0,15** (< 2,5), liq_7,5 −4,85. O `P2=True` no harness (A-007) é outra arte
de escala: o sinal está em pts (|micro| até 2,5) e `sinal·alvo` no q4 dá
5,78 "pts" porque multiplica sinal por retorno; a leitura binária
(`sign(sinal)·alvo`, 2b) dá 2,65 bruto → 0,15 líquido. A h=5 o IC sobe a
0,057 mas o bruto do extremo cai a 1,63 → −0,87 líquido.

**A5 — REJEITADA como moderador.** (i) `beta_CKS` prevê **magnitude**
(|Δmid|: IC +0,234, t 12,0, 5/5) — confirma o achado da Fase 1, mas não é
direção e não paga custo (−2,39 passivo). (ii) Condicionar A1 ao quantil
alto de beta **piora**: IC −0,066 (0/5 dias) contra −0,037 incondicional.
(iii) Bivariado: o resíduo de MLOFI5 sobre OFI_L1 tem IC −0,021 (1/5) →
**MLOFI5 não adiciona**; o resíduo de I sobre OFI_L1 tem IC +0,037 (5/5) →
**I adiciona ao OFI, mas o ganho total ainda não paga 2,5** (extremo +0,12).

**P4 (deflação).** N global = total de `research/trials_global.csv` no
momento da escrita (≈53–56; outros agentes seguem anexando); `Sh[~]`(N) está
em 2,27–2,32 para N=49–56. O Sharpe por observação dos melhores sinais é
ordem 1e-3 a 1e-2 (muito abaixo de 2,30) → MinBTL `anos_min = None`
(`sr_hat ≤ Sh[~]`). PBO/CSCV não se aplica (menos de 16 configurações
comparáveis por agente; S=16 exige matriz T×16). Nada sobrevive ao P4.

**Veredito:** nenhuma hipótese do Agente A é candidato a alpha. A1/A2 são
reversão (direção oposta ao pre-registro); A3/A4 têm previsão estatística
minúscula e económica **zero** (liq_2,5 +0,12/+0,15 << 2,5); A5 prevê
volatilidade, não preço, e não condiciona A1.

---

## 4. O que PODE estar errado (mínimo 3 itens)

1. **Escala do sinal no harness.** `bruto = sinal·alvo`, `liq = sinal·alvo −
   c`. Para OFI (contratos) isso não tem unidade de PnL (bruto −2066); para
   microprice (pts) o "q4" usa `sinal·alvo` contínuo e dá 5,78 "pts" quando o
   lado previsto vale 2,65 pts. Os dois `P2=True` de A1/A2 (escala) e A4
   (escala) são artefatos de multiplicação. Eu reportei a leitura em pts bem
   como a do harness; se o orquestrador usar só a coluna `p2`, A1/A2/A4
   parecem passar quando na verdade falham P2 económico.
2. **Colinearidade A3/A4.** `microprice − mid = I·spread/2` (spread 5 pts em
   96,5% dos snapshots, corr 0,989). Os dois testes não são dois testemunhos
   independentes; o IC de A4 é o de A3 com spread variável. Se o consolidado
   contar 15 trials como 15 hipóteses distintas, há dupla contagem.
3. **Máscara de lacuna.** Sem ela o 14/12 (parada de 5453 s) injeta salto de
   reabertura e o IC de microprice vai a 0,684. Adotei máscara `dt > 3 s` no
   `[t, t+h]` (`mascara_sem_gap`). Se outro agente não mascara, as grades não
   são comparáveis; e mesmo com máscara, o 11/12 só tem 5.6 mil eventos
   (~59 min de sessão) contra 17 mil nos outros dias — o peso do 11/12 é menor.
4. **Grade de 1 s vs todos os snapshots.** O D usou ~129,8 mil eventos/dia
   (todos os snapshots, n=648 k) e obteve IC +0,0515 para `ofi_l1`; com a
   grade de 1 s o mesmo OFI dá −0,0371. A diferença é de definição (o D
   provavelmente usa o OFI do snapshot corrente, não acumulado) e não de
   bug, mas reforça que "OFI" não é uma coisa só — a forma acumulada em (t−h,t]
   e a do snapshot contínuo têm sinais opostos. Se a missão esperava o
   snapshot corrente, A1 foi testado na variante errada.
5. **Sem série de retornos para DSR/PBO.** Não construí matriz T×16 de
   retornos (as 5 configs de A são altamente correlacionadas no mesmo
   instante); reportei `Sh[~]` e MinBTL com `sr_hat` aproximado. DSR não foi
   computado numericamente (só o limiar). O portão P4 fica "não demonstrado"
   em vez de "rejeitado com número".
6. **Peso das 5 sessoes.** A janela comum tem 5 pregões, e 14/12 e 11/12 têm
   lacunas grandes; `t` por cluster com G=5 tem cauda pesada (a própria
   validação em ruído do harness mostra 14,5% de |t|≥2). Um IC de 0,037 com
   t=8 (h15 micro) é forte em magnitude de t, mas o `p_wild` (mínimo 0,0007)
   não é granular o suficiente para distinguir 5/5 de 4/5.

---

## 5. Trials usados do orçamento

**15/15** — A-001 … A-015 em `research/trials/A.csv` (22 colunas, append-only).
`research/trials_global.csv` tem 53–56 linhas conforme o momento (A 15 + B 9–12
+ C 14 + D 15), sem duplicatas; N global de DSR = total do arquivo global.

Arquivos produzidos em `research/agentes/A/`:
`relatorio.md`, `sinais_a.py`, `run_trials.py`, `baselines_e_economia.py`,
`tabela_dias.py`, `verifica_p4.py`, `resultados_a.json`, `baselines_a.json`,
`tabela_dias.md`.

Reprodução (da raiz):
`env -u PYTHONPATH .venv/bin/python research/agentes/A/run_trials.py`
(grava o ledger — **não reexecutar**, append-only; o script aborta se `A.csv`
já existe).
