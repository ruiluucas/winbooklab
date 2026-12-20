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

Prioridades da revisão de literatura, ainda **não testadas**: (1) fragilidade
do livro → volatilidade realizada (1–5+ min, HAR-RV + LODO); (2) MLOFI5 e
microprice como filtro de timing de execução (crossing vs waiting, com fila
conservadora); (3) detecção não supervisionada de regimes; (4) divergência CVD
vs preço em pivôs de 5–15+ min; (5) coleta multi-dia para sair de n=5.
