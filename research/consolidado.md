# Relatório consolidado — missão multiagente WIN Book Lab (21/12/2026)

**Pergunta central:** existe, no book do WIN, informação que prevê o movimento
do mid-price em horizonte `h` com magnitude condicional MAIOR que o custo,
fora da amostra, consistente ENTRE DIAS?

**Base:** WINZ26, 5 pregões (08, 09, 10, 11, 14/12/2026), 14 hipóteses
pré-registradas (`research/hypotheses.md`), horizontes {5,15,30,60} s,
custos 2,5 (passivo) / 7,5 (ativo), régua única `research/harness/`
(LODO 5-fold, purga/embargo 300 s, t por cluster de dia G−1 g.l., Wild
Cluster Bootstrap, DSR/MinBTL/PBO).

## Matriz agente × portão

| Agente | Hipótese | P1 (IC>B1/B2, t≥2, ≥3/5 dias) | P2 (extremo líquido > custo) | P3 (fila conservadora) | P4 (deflação) | Auditor | Veredito |
|---|---|---|---|---|---|---|---|
| **A** | A1 OFI_L1 | NÃO (IC −0,037, 0/5) | — | — | — | — | NÃO PASSOU |
| **A** | A2 MLOFI5 | NÃO (IC −0,039, 0/5; ΔIC −0,021) | — | — | — | — | NÃO PASSOU |
| **A** | A3 desequilíbrio I | SIM (IC +0,0366, t 7,77, 5/5) | NÃO (extremo +0,12 liq) | — | — | QUEBRADO (escada p1 F) | NÃO PASSOU |
| **A** | A4 microprice−mid | SIM (IC +0,0371, t 8,00, 5/5) | NÃO (extremo +0,15 liq; colinear c/ A3) | — | — | **QUEBRADO** (P2 artefato + escada) | NÃO PASSOU |
| **A** | A5 beta_CKS moderador | SIM só magnitude (IC +0,234) | NÃO (−2,39 passivo) | — | — | QUEBRADO | NÃO PASSOU |
| **B** | B1 fluxo/propagador | SIM em h5/h15 (IC 0,029/0,014) | NÃO (bruto 0,26/0,21 → liq −2,25) | — | — | QUEBRADO | NÃO PASSOU |
| **B** | B2 Hawkes bivariado | NÃO (IC −0,014, 0/5) | — | — | — | — | NÃO PASSOU |
| **B** | B3 filtro desvio | NÃO (p 0,063; ΔIC −0,0037) | — | — | — | — | NÃO PASSOU |
| **C** | C1 fill da passiva | NÃO (IC~0) | NÃO | fail próprio (q0 0,83<0,85) | — | — | NÃO PASSOU |
| **C** | C2 C_SA por rajada | NÃO | NÃO (artefato) | — | — | QUEBRADO | NÃO PASSOU |
| **C** | C3 reversão de desequil. | NÃO (t −0,15..+0,33) | NÃO (liq −2,1..−2,7) | NÃO (1/5 dias) | — | — | NÃO PASSOU |
| **C** | C4 expiração 2/5/10/15 s | NÃO | NÃO (liq −1,9..−2,8) | — | — | — | NÃO PASSOU |
| **D** | D1 irreversibilidade | SIM (IC +0,0515, 5/5) | NÃO (extremo −2,0 liq) | — | DSR 0 | QUEBRADO | NÃO PASSOU |
| **D** | D2 CUSUM/BOCPD | SIM (IC +0,0153) | NÃO | — | — | QUEBRADO | NÃO PASSOU |

**Sobreviventes: NENHUM.** **Quebrados pelo auditor:** A-007, A-005, A-006,
A-012, A-013, A-009, B-001, B-002, B-005, B-006, D-001..D-015, C-004, C-006.

## N global e deflação

- **N global = 59 trials** (A 15, B 15, C 14, D 15) em
  `research/trials_global.csv`.
- **DSR = 0,000** (< 0,95 → rejeita). Sharpe esperado sob nula com N=59:
  `sr0 = 2,339`; o Sharpe por observação do melhor trial (A-007) é
  **0,031** (t/sqrt(n)) — 75× abaixo.
- **MinBTL:** `sr_hat ≤ sr0` → não há amostra suficiente para qualquer Sharpe
  observado (T_min não definido).
- **PBO/CSCV:** não aplicável (menos de 16 configs comparáveis por frente).
- **Unidade de independência:** o pregão (G=5). Por isso o P1 usa t por
  cluster de dia, não t de ticks.

## Veredito único

**"PREVISÃO SEM EXPLORAÇÃO"** — e, para a maior parte, **não demonstrado**.

O que existe: sinais com **IC fora da amostra** acima dos baselines (A3
desequilíbrio, A4 microprice, D1 irreversibilidade, B1 fluxo em h5/h15).
Nenhum tem **magnitude condicional > custo**: o extremo líquido passivo
fica entre −2,4 e +0,15 pts (custo 2,5) e o ativo entre −4,8 e −7,5.
O sinal de A4 (microprice) e A3 (desequilíbrio) são **colineares**
(corr 0,989) — é o mesmo efeito de topo de book.

**Nenhuma hipótese é candidata a alpha.** Execução agressiva está encerrada
para estes preditores.

## Bugs e alertas encontrados (não consertados — reportados)

1. **`_p2` do harness é artefato de escala** (`research/harness/avaliar.py`):
   usa `max(liq_2.5_longo, liq_2.5_curto)` no quantil `|sinal| ≥ p80` com
   `r = sinal·alvo`. Sinal em unidades grandes (contratos: A-001..004, A-010,
   A-011, A-015; pts: A-007; binário: C-004/C-006) gera **falso positivo**
   (liq pool −0,80 a −2068 mas `liq_longo` +4,49). Correto: `sign(sinal)·alvo − custo`.
   O próprio A e o C reportaram; o auditor confirmou.
2. **Máscara de lacuna é crítica** (A): sem ela, o 14/12 (parada de 5453 s)
   inflava o IC do microprice de 0,03 para **0,68** (o alvo vira o salto de
   reabertura). Todos os trials do A usam a máscara.
3. **Escada de posição única derruba A-007**: n 65196 → 4231 (6,5%),
   IC 0,0287, t 1,17, p1/p2 False. A vaga única por h=15 s reduz 15× o n.
4. **BOCPD não degenerou nesta rodada** (0% das barras > 0,5; p99 0,0086) —
   diferente da Fase 3 (99% changepoint). Sem sinal útil, mas o diagnóstico
   anterior não se repetiu em outro desenho.
5. **`beta_CKS` prevê magnitude** (IC +0,234, t 12,0, 5/5) mas não direção —
   confirma a Fase 1/validação anterior.
6. **B1: passou P1, mas o P2 econômico é negativo** (liq −2,25).

## Perguntas ao Rui

1. Os 5 pregões atuais **não sustentam** decisão (G=5, DSR 0, MinBTL
   indefinido). Próximo passo natural: acumular **20–50 pregões** do WIN e
   re-rodar com o mesmo pré-registro e harness (com o `_p2` corrigido).
2. Quer que eu **corrija o `_p2`** do harness (trocar para
   `sign(sinal)·alvo − custo`) antes do próximo bloco? Sem isso, qualquer
   trial com sinal em escala grande continua a gerar P2 falso.
3. A hipótese H1 (execução passiva × regime `beta_CKS`, `pre_registro_H1.md`)
   segue pré-registrada e **não foi testada** — testar junto no bloco novo?
