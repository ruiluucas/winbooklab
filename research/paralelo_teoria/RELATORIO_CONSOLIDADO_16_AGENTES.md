# RELATÓRIO CONSOLIDADO — 16 agentes em paralelo (paralelo_teoria)

**Data:** 21/12/2026. **Base:** WINZ26, 5 dias (08, 09, 10, 11, 14/12/2026),
cache parquet `cache_202612/` (5.096.481 ticks, 950.863 snapshots), janela
comum 09:52:38–14:41:57, gaps > 3,0 s invalidam janela, custos congelados
2,56 / 7,56 (sanitizacao.py), G = 5 dias → inferência por cluster de dia.

---

## 1. Orçamento global de testes (N)

**N total = 610 linhas** em `runs_manifest.jsonl` (16 manifests, 0 campos
faltantes; soma 8+9+17+78+27+15+32+5+20+18+63+213+21+58+23+3).

| agente | n | agente | n | agente | n | agente | n |
|---|---|---|---|---|---|---|---|
| 1A | 8 | 2A | 17 | 3A | 27 | 4A | 32 |
| 1B | 9 | 2B | 78 | 3B | 15 | 4B | 5 |
| 5A | 20 | 6A | 63 | 7A | 21 | 8A | 23 |
| 5B | 18 | 6B | 213 | 7B | 58 | 8B | 3 |

**Distribuição de status:** NO_GO 82 · INCONCLUSIVO_G5 195 · LACUNA_TEORICA
218 · BUG_AUDITADO 22 · GO_CANDIDATO 34 · BLOQUEADO_DADO 1 · PASS 58 (7B,
status fora do enum).

**Impacto na barra (P4 com N = 610):**
- `SR_0 = E[max SR]` de N=610 ≈ **3,11** (Sharpe por observação com
  variância 1) — a barra de ruído mais dura de todo o projeto (era 2,34 com
  N=59, 2,04 com N=16).
- **MinBTL:** `sr_hat ≤ sr0` para todos os candidatos → **T_min indefinido**
  (nenhum Sharpe observado supera a seleção).
- **DSR = 0** para os candidatos de dados (nenhum sobrevive).
- **PBO/CSCV:** não aplicável (nenhuma área tem S ≥ 16 configurações
  comparáveis no mesmo alvo).

---

## 2. Tabela única dos 16 agentes

| agente | status | métrica principal | dia a dia (08/09/10/11/14) | placebo | custo 2,56/7,56 | p bruto | red team |
|---|---|---|---|---|---|---|---|
| **1A** propagador/FLAM | NO_GO | FLAM 0,0155 (t 4,81, share); excesso 0,10–0,85 pts | IC/líq neg. 5/5; líq 1 s −1,60 | FLAM plac ~0,0004 | bruto ≤1,36 « 2,56 | t 4,81 (share), não edge | OK |
| **1B** auditoria 1A | 6 achados | cond. round-trip satisfeita na barra 1 s (S_A −3,83); tick S_A +0,046 = artefato de empate mid | 0/5 | shift +0,0002 | G(ℓ) satura ~3,6 | — | OK |
| **2A** Kramers-Moyal/OU | NO_GO | **D(4)/SE >> 2 todos os dias** (z4 7–58; curtose 50–1054) → Fokker-Planck rejeitada | z4_x1 19,0 t 11; x3 46,7 t 11 | x2 ganho = artefato VWAP (placebo igual) | FPT x1 −1,45, x3 −1,75 (5/5) | — | OK |
| **2B** entropia/irreversib. | INCONCLUSIVO_G5 | D_KL 0,048–0,147 dentro do nulo i.i.d.; AR(1) R² 0,18–0,38 coexiste com D_KL~0 | 5/5 | perm i.i.d. = 0,076–0,145 | — | — | OK (achou bug gap) |
| **3A** signatures/Lévy | 26 NO_GO + 1 INCONC | L2 sobre \|dmid\| ΔR² +0,011 (t 2,17, p 0,096) | 4/5 pos (11/12 −) | circ shift −0,022 | sem ΔR² incremental | 0,096 | OK |
| **3B** MODWT/Koopman | OK | MODWT causal: pert. futura = **0,0** (controle 29,65); DMD > naive 5/5, HAR 3/5 | 5/5 determinístico | — | — | — | OK |
| **4A** PE/SampEn/TE/DFA | GO_CANDIDATO (descritivo) | PE < IAFT 5/5 (z −14 a −1375); TE direcional z 9–42; DFA = IAFT | 5/5 | IAFT + circ shift | **sem edge executável** | 0,005–0,015 | OK |
| **4B** RMT/TDA/SPD | INCONC/LACUNA | λ_max/MP 4,89–5,67 (5/5), 4–6 outliers, IPR_top 0,07 | 5/5 | perm colunas | SPD sep 1,68–2,25 vs 0,15–1,14 | — | OK |
| **5A** Hawkes identif. | BUG/INCONC | **β pinado na borda 0,5 (5/5), LL cresce até β=10**; n 0,02→0,85–0,995; μ cai 3,7–23,5× | 5/5 | — | — | dLL 25k–189k | OK |
| **5B** RFSV/invariância | NO_GO | H(q) 0,057→0,039 (decresce); MSE RFSV/HAR 1,045; QLIKE 0,420 vs 0,393 | 5/5 | shift ≠ inverte | — | — | OK |
| **6A** regimes/ACI | INCONCLUSIVO_G5 | BOCPD hazard 1/240 (alarme 0,1%); HMM K2 concorda 0,86–0,93; ACI excesso 0,08–0,12 | 5/5 | circ shift | — | — | OK |
| **6B** Roll/HS/GLFT/FIFO | NO_GO | s_hat 5,19–5,53; **maker passivo net −2,76 a −3,67 (5/5)**; fill 63–66% | 5/5 | shift −3,0 a −3,9 | **custo 2,56: net < 0** | — | OK |
| **7A** ML baixo SNR | NO_GO | ridge HAR R² 0,28/0,40; P(fill) AUC 0,59–0,64 vs 0,50–0,54 | 4–5/5 | — | magnitude, não edge | — | OK |
| **7B** RED TEAM | PASS 58 | 0 falhas de contabilidade; mutação futura OK 11/11; nula calibrada | — | — | — | — | — |
| **8A** epistemologia | GO (método) | biblioteca validada em MC; DSR/PBO idênticos ao harness (diff 0,0) | — | H0 0,00–0,10 | — | — | OK |
| **8B** auditoria H1 | 2 achados | pre_registro_H1: 2 ambiguidades abertas (placebo "ou"; h do Δ_bloco) | — | — | — | — | OK |

---

## 3. O que sobreviveu (candidatos reais para WING27)

**NENHUM.** Nenhum resultado passou em (i) baseline+placebo, (ii) custo/latência,
(iii) maioria dos dias, (iv) red team limpo **e** (v) deflação com N=610.

O que existe são **achados de método/descritivos**, não alpha:
- **3B** MODWT causal sem vazamento (propriedade de método).
- **4A** entropia/Transfer Entropy (estrutura temporal descritiva — TE
  direcional real, sem edge executável; decai a custo).
- **8A** biblioteca de múltiplos testes validada (instrumento, não edge).
- **1B** condição round-trip satisfeita na barra de 1 s.
- **5A** β do Hawkes não identificável (diagnóstico, não sinal).

**Único resquício de dado para re-testar com G maior:** `3A L2 sobre |dmid|`
(ΔR² +0,011, t 2,17, p 0,096; heterogêneo, 11/12 negativo) — evidência
fraca, **não** sobrevive a N=610.

---

## 4. O que morreu definitivamente ou foi bloqueado

**NO_GO (refutado nos dados):** 1A (propagador/FLAM), 2A (Fokker-Planck/OU),
3A (26 variantes de signatures/Lévy), 5B (RFSV/invariância), 6B (maker
passivo nível 0), 7A (ML: magnitude prevista ≠ edge; VPIN sem poder).

**INCONCLUSIVO_G5 (falta de dias):** 2B (D_KL), 3A (1 variante), 3B (DMD),
4B (RMT/SPD), 5A (Hawkes β), 6A (regimes/ACI), 7A (P(fill)).

**BLOQUEADO_DADO (precisa multi-ativo ou L3/MBO):** 4B
(cointegração/ECM/Johansen WIN+IND+WDO+BOVA11 — cache só tem WINZ26).

**LACUNA_TEORICA (precisa literatura primária):** 1B (Grinold-Kahn),
2B (Kramers em LOB, FDT, SOC, Donier et al., Laplace FPT), 4B (RQA),
5B (Mittag-Leffler), 6B (Glosten-Harris 1988, Lo-MacKinlay 1988), 6A
(Lorden/Pollak, Snell), 4B (TDA — sem ripser/gudhi).

**BUG_AUDITADO (22 linhas):** `is_gap_after` dos ticks (exportador Onda 0
— **corrigido**, agora 47/108/38/9/22 gaps, mismatch 0); BOCPD hazard
antigo (recalibrado 1/10 → 1/240); 2B/5B/6A/6B confirmaram e recomputaram.

**Achados de auditoria do red team (7B):** 0 falhas de contabilidade
(nenhuma dupla contagem, SHORT ok, ASK 5..9 não usado, flags 96 não abate
fila); mutação do futuro passou 11/11; nula calibrada; cascata de posição
única é obrigatória (discrepância 26,8 pts num controle com φ=0,5).

**Achados do 8B sobre `pre_registro_H1.md` (2 ambiguidades abertas):**
1. L.68 "placebo embaralhado por bloco/faixa horária **ou** circular shift"
   vs critério 3 (l.86-87) e refuta (l.95) que fixam só circular shift 30 min.
2. L.81 usa `Δ_bloco` sem fixar o horizonte h (l.134-136/152-155 fixam
   {180,300,900} sem dizer se h=300 é o primário ou co-primário).

---

## 5. Próximo passo operacional

1. **`config.simbolo`:** WINZ26 **venceu em 16/12/2026** — a próxima coleta
   deve migrar para **WING27** (não misturar blocos; os 5 dias atuais são
   WINZ26 e não podem ser usados para validar WING27).
2. **Corrigir as 2 ambiguidades do `pre_registro_H1.md`** (placebo único →
   circular shift 30 min semente 42; fixar h do Δ_bloco → h=300 primário) —
   **antes** de coletar.
3. **Frentes para pré-registro congelado (máximo 3):**
   - **H1** (execução passiva B × regime `beta_CKS`) — já pré-registrada,
     prioridade #1; corrigir as 2 ambiguidades e rodar em WING27.
   - **`acf1` → RV/amplitude** (só sizing/regime, nunca direção) — se o Rui
     quiser, congelar como extensão 1.
   - **`3A L2 |dmid|`** — só se com G maior (20–50 dias); não congelar agora.
4. **Coletar 20–50 pregões de WING27** antes de qualquer novo teste; o
   harness (P2 corrigido, escada, DSR, custos 2,56/7,56, horizontes
   {180,300,900}) está validado em ruído.

---

## Caminhos gerados

- `research/paralelo_teoria/RELATORIO_CONSOLIDADO_16_AGENTES.md` (este)
- `research/paralelo_teoria/BENCHMARK_COMUM.md`, `exporta_cache.py`
- `research/paralelo_teoria/cache_202612/` (10 parquets)
- `research/paralelo_teoria/area_1..area_8/` (scripts, JSONs, relatórios,
  notas de lacunas)
- `research/paralelo_teoria/manifest_<id>.jsonl` (16 arquivos, 610 linhas)
- `research/paralelo_teoria/area_8/runs_manifest.jsonl`,
  `runs_manifest_resumo.json` (concatenação), `auditoria_pre_registro.json`

**Verificação:** `ruff check research/paralelo_teoria/` → All checks passed;
`git diff core/ app/ research/pre_registro_H1.md research/sanitizacao.py` →
vazio (só `research/paralelo_teoria/` tocado, + a correção do
`exporta_cache.py` dentro da própria pasta).
