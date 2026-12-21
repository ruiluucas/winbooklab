# Agente Auditor (2a rodada, adversarial) — veredito por hipotese

**Data:** 21/12/2026 · **Regua:** `research/harness/` (custos 2.5/7.5, LODO 5-fold,
purga/embargo 300 s, t por cluster de dia G-1 g.l.). **Escrita apenas em
`research/agentes/auditor/`. Nada em A/B/C/D nem no harness foi editado.**

## Sumario executivo

- **Nenhuma hipotese SOBREVIVE.** Unico `passou=True` do ledger (A-007) e'
  **QUEBRADO** por tres motivos independentes: (i) P2 e' artefato de escala do
  `_p2` do harness; (ii) a leitura economica e' negativa; (iii) a escada de
  posicao unica (teste 6) derruba P1 e P2.
- **Bug de P2 do harness (confirmado, nao consertado):** `_p2` usa
  `max(liq_2.5_longo, liq_2.5_curto)` no quantil extremo `|sinal|>=p80`, com
  `r = sinal*alvo` e `liq = r - custo`. Para sinal em unidades grandes
  (contratos, pts) isso e' `|sinal| * sign(sinal)*alvo - custo`; no extremo o
  |sinal| grande multiplica o retorno previsto e **gera falso positivo**:
  A-001..A-004, A-010, A-011, A-015 (sinal em contratos, `liq` -63 a -2068),
  A-007 (micro em pts, `liq=-0.80` mas `liq_longo=+4.49` no extremo) e
  **C-004/C-006** (sinal binario +-1, `liq=-1.78` mas `liq_longo=+4.14`).
  O P2 correto seria sobre `sign(sinal)*alvo - custo` (ou exigir
  `bruto_pooled > custo`): com leitura binaria A-007 da' `liq=-1.57` (P2
  False) e C-004 da' `liq=-1.78` (P2 False). Nada passa P2 economicamente.
- **P1-True sem P2 (A-005/A-006/A-012, A-009, A-013, B-001/B-002/B-005/B-006,
  D-001..D-015):** passam os testes 1/2/4/5, mas **falham o teste 3
  (contabilidade economica) e o teste 6 (escada)**; a leitura economica e'
  negativa (liq passivo -0.80 a -2.39; bruto 0.05 a 1.70 << 2.5).
  A-009 e' dominante em magnitude (`|alvo|`), nao direcao.

---

## 6 testes por resultado que passa P1 ou P2

Metodologia: reconstrui os arrays do Agente A do zero (`aud_ref.py`,
`aud_t1_repro.py`), causalidade (`aud_leak.py`, `aud_leak_beta.py`,
`aud_leak2.py`), custo (`aud_t3_contabilidade.py`, `aud_costcheck.py`),
instabilidade e placebo (`aud_t45.py`, `aud_t5c.py`), escada (`aud_t6_escada.py`,
`aud_t6b.py`). Para C-004/C-006 reconstrui a grade 30 s e o C2 (`aud_c004.py`).

### A-007 / A4 (microprice-mid, h=15, custo 2.5) — **QUEBRADO**

**1. Reproducao do zero** (`aud_t1_repro.py`): `n=65196`, IC `0.03708`,
t `7.997`, 5/5 dias, bruto `1.7024`, liq `-0.7976`, p1 True, p2 True —
identico ao ledger A-007 (A-005 IC 0.03662 t 7.77, A-013 IC 0.05733 t 10.02
conferem). **Reproduz.**

**2. Vazamento** (`aud_leak.py`, `aud_leak_beta.py`, `aud_leak2.py`):
- micro/I dependem so do snapshot k: `maxdiff=0.0`; beta truncado em k vs
  full `bad=0` em 200 pontos (`beta_cks_60` janela (t-60,t], causal;
  `alvo` = `mid[j]-mid[k]` com `j=searchsorted(bts,bts+h)` conferido
  `diff=0.0`).
- Sem normalizacao/limiar refit por fold (A nao usa threshold); regime LODO:
  `_lodo_blocos` devolve te=dia, tr=0 para 1 dia; `ic_t` e' `mean_t` das 5
  ICs diarias.
- Sobreposicao rotulo: `IC(s_t, alvo_{t+1})=-0.0057` (sem leak de futuro);
  `IC(s_t, alvo_{t-1})=-0.0281`. **Sem vazamento.**

**3. Contabilidade de custo** (`aud_t3_contabilidade.py`, `aud_costcheck.py`):
`bruto - liq = 2.5000` exato; `liq_ativo = bruto - 7.5`; lado curto
`r_curto = +1.8676` (correto: sinal<0 preve queda); invertido `-1.7024`.
Custo em segundos (h consumido por `searchsorted` em bts) correto.
**Sem dupla contagem.** Mas **o "bruto" do harness e' `sinal*alvo` e NAO
e' PnL** (sinal em pts, |s| ate 2.5): a leitura economica e'
`sign(s)*alvo - 2.5` = `liq = -1.57` (micro) e `-1.83` (I), **negativo**;
`extremo` binario `liq_longo=-1.70`, `liq_curto=-1.42` -> **P2=False**.
O P2=True do ledger e' artefato de `sinal*alvo` (q4 bruto 5.78 =
`|s|*sign*alvo`).

**4. Instabilidade (remove cada dia)** (`aud_t45.py`): IC 0.0349..0.0408,
t 6.32..11.61, 4/4 dias, p1/p2 True em **todas** as 5 rodadas — nao depende
de 1-2 dias. (Passa.)

**5. Placebo (200 sementes)** (`aud_t45.py`, `aud_t5c.py`): IC placebo
mean 0.0006 sd 0.0044, `p(|IC|>=obs)=0.0000`; liq max -1.849, p=0.0000.
Placebo `|s|` preservado: IC mean -0.0004, p=0.0000, P2 True frac 0.00
(com sinal binario `sign(micro)`: IC 0.0289, liq -1.57, **P2 False**).
Placebo do alvo: p=0. **Nao e' artefato de embaralhamento.**

**6. Escada de posicao unica** (`aud_t6_escada.py`, `aud_t6b.py`): 1 vaga
(bloquear trade enquanto o anterior abre em t+h=15 s) -> n 4231 (6.5%),
IC **0.0287**, t **1.17**, bruto 0.3817, liq -2.1183, **p1 False, p2 False,
3/5 dias**. Janela 15 s: idem; janela 30/60 s: p1 True mas liq -0.54 /
+1.78 e IC 0.05-0.07 com n 2 mil (subamostra ruidosa). **Derruba P1 e P2
com o horizonte real (h=15): a vaga unica reduz o n em 15x e o t cai a
1.17.** A vaga so abre em t+15; o trade bloqueado e' descartado (nao
espera preco novo).

**Veredito A-007: QUEBRADO** (P2 e' artefato de escala; P2 economico
negativo; escada derruba P1).

### A-005 / A-006 / A-012 (A3, I h=15) — **QUEBRADO**
Reproduz (IC 0.0366/0.0366/0.0374; `aud_t1_repro`). Sem vazamento (I e'
snapshot corrente). Custo exato. Remove-dia (`aud_t4b.py`): IC
0.0342..0.0403, t 6.05..10.83, p1 True p2 False em todas. Placebo p=0.
**Teste 6 (`aud_t6b.py`): escada h=15 -> n 4231, IC 0.0280, t 1.09, p1
False, p2 False.** P2 economico negativo (liq -1.83). QUEBRADO.

### A-013 (A4 micro h=5) — **QUEBRADO**
Reproduz (IC 0.0573, t 10.02, 5/5, p1 True p2 False). Sem vazamento.
Custo exato. Remove-dia (`aud_a013.py`): IC 0.0525..0.0605, t 7.78..13.54,
p1 True em todas. Placebo `|s|` preserve: IC 0.0573, p=0.0000, P2 frac 0.00.
Escada h=5: n 12514, IC 0.0662, t 4.06, liq -0.915, p1 True p2 False —
passa 1-5 e o t da escada, mas **P2 economico e' negativo (-0.92) e bruto
1.58 < 2.5 -> sem exploracao.** QUEBRADO por P2 economico.

### A-009 (A5 beta_CKS vs |dmid| magnitude) — **QUEBRADO como alpha**
IC 0.2344 (t 12.0) e' sobre `alvo = |alvo|` (magnitude), nao direcao:
`beta vs alvo direcional` IC 0.0187, p1 False (`aud_t4b.py`). Nao e' edge
de direcao; P2 False, liq -2.39. (Passa 1-5 como preditor de volatilidade,
mas nao e' "exploravel" e nao e' o alvo do pre-registro.)

### B-001/B-002/B-005/B-006 (B1 fluxo) — **QUEBRADO**
P1 True (IC 0.0291/0.0143, t 12.15/7.07, 5/5), P2 False; bruto 0.255/0.212
<< 2.5, liq -2.245/-2.288. Sem P2 economico, nao ha exploracao.
(Sinal causal: rank causal lag1; custo exato; o resultado nao passa P2 por
construcao.)

### D-001..D-015 (D1 ofi_l1 / D2 CUSUM) — **QUEBRADO**
P1 True (IC 0.015..0.052, t 5.4..41.5, 5/5), P2 False em todos; liq -2.40 a
-2.54; bruto 0.005..0.104 << 2.5. Nenhum explora. (D1 hi/lo sao o mesmo
ofi_l1 zerado em metade dos eventos: `np.where(mask, s, 0.0)` — o n_eventos
= 648.843 continua o total, so' dilui; reportado pelo proprio D.)

### C-004 / C-006 (C2, P2=True) — **QUEBRADO (P2 e' artefato do harness)**
Reconstrui (`aud_c004.py`): IC 0.0042, bruto 0.721, liq **-1.779**,
p1 False, p2 **True**; `extremo.liq_2_5_longo = +4.14`, `liq_curto = -7.686`,
n=1856. Causa: sinal binario +-1 -> `|sinal|>=p80` = TODOS; `s*alvo =
lado * (-(mf-m0)*lado) = -(mf-m0)` (o `lado` cancela!), e `_p2` pega
`max(liq_longo, liq_curto)` = `liq_longo = 4.14 > 2.5` mesmo com o pooled
em -1.78. **Confirmado o artefato de P2 do harness.**

### A-001..A-004, A-010, A-011, A-015 (P2=True por escala) — **P2 e' artefato**
Sinal em contratos (OFI/MLOFI5, |s| ~ dezenas a centenas): `liq` = -63 a
-2068; `max(liq_longo, liq_curto)` no extremo e' dominado por `|s|` grande
e fica > 2.5 mesmo com IC negativo (0/5 dias) e bruto economico -2.04 a
-0.38 pts (`relatorio` A §2b). **Confirmado: artefato de escala do `_p2`.**

---

## Bug de harness (nao consertado, apenas reportado)

`research/harness/avaliar.py`, `_p2(ext, c)`:
```python
cands = [ext.get("liq_2_5_longo"), ext.get("liq_2_5_curto")]
return bool(vals and max(vals) > c)
```
com `r = sinal*alvo` e `liq = r - custo`. Dois defeitos:
1. **Escala:** `r` e' `sinal*alvo`, nao PnL. Para sinal em unidades grandes
   (contratos, pts), `|sinal|` multiplica o retorno previsto; no quantil
   extremo `|s|>=p80` o `max(lado)` vira > custo mesmo com o lado previsto
   perdendo dinheiro. Deve-se usar `sign(sinal)*alvo - custo` (ou
   `sinal/|sinal|`) e/ou exigir `bruto_pooled > custo`.
2. **Lado:** `max(liq_longo, liq_curto)` ignora o lado previsto e aceita o
   lado mais forte; com sinal binario e' so' o melhor dos dois lados.
   O pre-registro (P2) fala em "movimento esperado condicional (media do
   decil extremo) > custo", nao no max de dois lados.

Efeito: **falsos positivos** em A-001..A-004/A-010/A-011/A-015, A-007,
C-004/C-006. Corrigido (sinal binario), o P2 e' False em todos; nada passa
P2 economicamente.

## Tabela final

| id / hip | P1 | P2 | 1 repro | 2 leak | 3 custo | 4 dias | 5 placebo | 6 escada | veredito |
|---|---|---|---|---|---|---|---|---|---|
| A-007 A4 h15 | T | T* | ok | ok | ok (P2 artefato) | ok | ok | **p1 F p2 F** | **QUEBRADO** |
| A-005/006/012 A3 | T | F | ok | ok | liq -1.83 | ok | ok | **p1 F** | **QUEBRADO** |
| A-013 A4 h5 | T | F | ok | ok | liq -0.92 | ok | ok | p1 T p2 F | **QUEBRADO** |
| A-009 A5 | T* | F | ok | ok | magnitude, nao direcao | ok | ok | — | **QUEBRADO** |
| A-001..004/010/011/015 | F | T* (escala) | ok | ok | — | — | — | — | P2 e' artefato |
| B-001/002/005/006 | T | F | ok (B) | ok | liq -2.25 | — | — | — | **QUEBRADO** |
| D-001..D-015 | T | F | ok (D) | ok | liq -2.4 | — | — | — | **QUEBRADO** |
| C-004/006 | F | T* (artefato) | ok | ok | liq -1.78 | — | — | — | **QUEBRADO** |

`T*` = P2 falso positivo do `_p2` (escala/lado).

**Sobreviventes: nenhum.**
**Quebrados: A-007, A-005, A-006, A-012, A-013, A-009, B-001, B-002, B-005,
B-006, D-001..D-015, C-004, C-006, A-001..A-004, A-010, A-011, A-015.**

## Archivos da auditoria (somente em `research/agentes/auditor/`)

`aud_ref.py`, `aud_t1_repro.py`, `aud_leak.py`, `aud_leak_beta.py`,
`aud_leak2.py`, `aud_leak3.py`, `aud_t3_contabilidade.py`, `aud_costcheck.py`,
`aud_t23.py`, `aud_t45.py`, `aud_t4b.py`, `aud_t5c.py`, `aud_t6_escada.py`,
`aud_t6b.py`, `aud_a013.py`, `aud_c004.py`, `aud_p2_bug.py`,
`aud_scale_check.py`, `out_t45.txt`, `_cache_a15.npz`, `relatorio.md`.
