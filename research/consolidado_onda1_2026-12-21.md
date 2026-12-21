# Consolidação da Onda 1 — 9 frentes em paralelo (5 pregões WINZ26, 21/12/2026)

Mesma base congelada dos ciclos anteriores: WINZ26, 5 dias (08, 09, 10, 11 e
14/12), book BID 0..9 / ASK 10..19, custo congelado em `research/sanitizacao.py`
(ativo 7,56 / passivo 2,56 pts), LODO 5 folds (4 → 1), +100 ms, sem cruzar gaps
> 3,0 s, controle pareado por horário e lado (semente 42). Nenhuma frente
re-testa A9, absorção, sweep, >50 ct, filtro C por microprice ou F1–F5.

## Tabela única — resultado por frente (5 dias separados)

| Agente | Frente | Nº variantes | Melhor resultado (5 dias) | Veredito |
|---|---|---|---|---|
| 3 | `beta_CKS` / `acf1` → RV e amplitude, J60/J180 | 24 células | `acf1` ΔMSE −2,6 a −3,6 % em 5/5 (h60) e −10,8 a −13,2 % (J180, 3/3); `beta_CKS` J60 4–5/5, J180 piora | **acf1 TAKE** (vol, J60); **beta_CKS PASS** |
| 4 | Calibração da execução passiva B / C_SA | 5 expirações × 2 janelas × 4 quartis | B−A = **+6,67 pts/ordem** 5/5 (liq_B −4,16, liq_A −10,82); C_SA por quartil de rajada **plano** | **B sobrevive** (desenho), C_SA sem evidência |
| 5 | Continuação em volume bars (500/1500) + beta/acf | 12 configs | bruto ~0 a −12; liq_B máximo 3/5 (1500\|beta\|p85, média −3,05); liq_A positivo em 1/5 | **PASS** |
| 6 | Volume Profile causal (POC/VAH/VAL/VWAP) | 2 hipóteses × 4 h | liq_A −5 a −35 pooled; alpha ≤ 0 em 7/8 células; n=0–90/dia | **PASS** |
| 7 | Permutation/Sample Entropy + Transfer Entropy | 4 direções × 3 h + TE 5 lags | só reversão com bruto positivo, n=17–185, t~1–2; TE: fluxo→dmid lead >15 s (0,034–0,206) | **PASS** |
| 8 | PC2 do book + momentum intradiário | 2×3 h + 4 momentum | PC2 q ~+2 a +3 liq_A (3/5, t<1); momentum liq_A −28 a −40, 0–1/5 | **PASS** |
| 9 | R(τ) até 600 s + reversão z-score | 6×8 + z300/z900 | R(τ) reverte (mediana ~0/−5/−35); z900 h600 pooled +65 mas 2 dias, n=124 | **PASS** |
| 10 | ML tabular (30 s/60 s) + embargo | 6 configs × 3 modelos | AUC OOS 0,47–0,56 (IC cruza 0,5); decil extremo liq_A −1,5 a −24,2 | **PASS** |
| 11 | Relógio de barras + sazonalidade amplitude/custo | 8 relógios × 3 faixas | tick_300 e range_25: 5,9× passivo, ACF1 ≈ 0; vol_500 < custo ativo | **PASS** |

## Contagem de múltiplos testes

Variantes direcionais avaliadas na Onda 1 (aproximado, por agente):

| Agente | variantes (configs × horizontes) |
|---|---|
| 5 | 12 × 6 = 72 |
| 6 | 2 × 4 = 8 |
| 7 | 4 × 3 = 12 (+ TE 5 lags × 4 pares) |
| 8 | 2 × 3 + 4 = 10 |
| 9 | 6 × 8 + 4 = 52 |
| 10 | 6 × 3 = 18 |
| 3 | 6 células × 4 modelos = 24 (não-direcional) |

**Total direcional ≈ 200+ combinações** sobre **5 dias**. Com essa contagem,
um resultado de 4/5 por poucos décimos é **esperado por sorte** (n de dias
= 5; p(4/5 acerto) sob nula ≈ 0,19). Só sobrevive quem: (i) líquido B > 0
em ≥ 4/5 dias, (ii) alpha > 0 sobre o controle pareado, (iii) coerência entre
horizontes vizinhos, (iv) n suficiente (≥ 200/dia) e (v) sobrevive ao
placeholder/placebo.

## Sobreviventes à barra

**Nenhuma frente direcional sobrevive.** Os únicos resultados 5/5 são:

1. **`acf1` do agressor como preditor de volatilidade** (Agente 3):
   ΔMSE −2,6 a −3,6 % (J60) e −10,8 a −13,2 % (J180, 3/3 dias), QLIKE menor,
   consistente em h=60/180/300. É insumo de **sizing/regime**, não direcional.
   O `beta_CKS` **não** se confirmou como preditor robusto: melhora 4–5/5 em
   J60 mas **piora** em J180 (h180/h300: +7,0/+5,5 e +16,6/+11,1/+4,5) — o
   resultado anterior (5/5) era da janela de 60 s e da versão sem `acf1`.

2. **Execução passiva B vs A** (Agente 4): B economiza **+6,67 pts/ordem**
   em 5/5 (liq_B −4,16 vs liq_A −10,82), com catch-up +100 ms. É **desenho de
   execução**, não sinal. C_SA por quartil de rajada ficou **plano** (sem
   monotonia) — sem evidência de seleção adversa crescente com rajada.

## Notas de execução (para o registro)

- **Agente 4** nota: o +100 ms no catch-up quase não muda liq_B (diferença
  ≤ 0,1 pts/dia) — a premissa antiga era otimista só na cauda.
- **Agente 10** nota: `.venv` **não tem** sklearn nem lightgbm; os modelos
  foram reimplementados em numpy puro (Logistic L1, Ridge logit, GBDT raso);
  o GBDT rodou só em p60_h60.
- **Agente 6** nota: 14/12 teve **n=0** em rejeição (warm-up 30 min over a
  janela curta de 14/12: 09:52→14:41); amostra 0–90 trades/dia.
- **Agente 9** nota: z900 tem n=1 em 11/12 (janela de 3,8 h) e o ganho
  pooled é puxado por 2 dias (08 e 10/12), com 14/12 negativo.
- **Agente 7** nota: TE mostra fluxo agressor/OFI precedendo o dmid com lag
  > 15 s (TE_corr 0,034 a lag30, 0,017 a lag60, positivo em 4–5/5 dias), mas
  magnitude pequena e não testado como sinal executável.
- **Agente 11** nota: tick_300 e range_25 têm payoffs estáveis por faixa
  (15,0 pts, 5,9× o passivo) e ACF1 ≈ 0 — bom relógio candidato, mas **sem
  edge de timing**; o sinal teria que vir de condicionamento (fluxo/book).

## Leitura de conjunto

O ciclo de microestrutura do WIN fecha com **uma única família de sinal
viva** — previsão de volatilidade via `acf1` (e, em janela curta, `beta_CKS`)
— e **um fato de execução** (B > A). Nenhuma das nove frentes produz EV
líquido positivo na direção. O caminho segue sendo: acumular 20–50 pregões
(ago. `research/pre_registro_H1.md`, ainda não testada) e usar `acf1` para
sizing/regime quando a amostra crescer.
