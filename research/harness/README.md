# `research/harness/` — REGUA UNICA de avaliacao (Fase 1)

Pacote que TODOS os agentes A–D usam para avaliar qualquer hipotese. Nao
existe outra regua: P1/P2, custos, LODO, purga/embargo, inferencia por
cluster e ledger vivem aqui.

> **Regua oficial (21/12, bloco novo): 2.56 (passivo) / 7.56 (ativo)**,
> alinhada a `sanitizacao.py`. Os valores 2.5/7.5 da missao da fase 1
> continuam aceitos em `CUSTOS_VALIDOS` (trials antigos), mas o default do
> proximo bloco e 2.56/7.56.
> Horizontes: **{5, 15, 30, 60} s** (referencia, fase 1) +
> **{180, 300, 900} s** (bloco novo, `HORIZONTES_ESTENDIDOS`).
>
> **P2 (corrigido 21/12):** `r = sign(sinal)*alvo` (tamanho unitario, 1
> contrato) e `liq_extremo > custo` (buffer 2x), sem `max(lado)`. O
> `sinal*alvo` antigo gerava falso positivo em sinal de escala grande
> (contratos/pts/binario) — ver `consolidado.md` e o auditor.
>
> **Escada de posicao unica (obrigatoria):** `p1` e `p2` finais sao o cru
> E o da escada (1 vaga por vez em `t+h`); o resultado traz `escada` com n,
> IC, t, liq, p1, p2 e dias positivos.

## Arquivos

| arquivo | conteudo |
|---|---|
| `avaliar.py` | `avaliar(...)` (fonte unica) e `avalia_nucleo(...)` (sem ledger) |
| `baselines.py` | B0 (1.000 repeticoes), B1 (media por hora do treino), B2 (pareado hora+drift+dia) |
| `deflacao.py` | DSR, MinBTL, PBO/CSCV (S=16, 12.870 particoes) |
| `util.py` | constantes, Spearman, t por cluster de dia (G−1 g.l.), Wild Cluster Bootstrap (G ≤ 20) |
| `ledger.py` | ledger append-only `research/trials/<agente>.csv` + `research/trials_global.csv` |
| `exemplo_agente.py` | exemplo minimo de chamada (nao grava no ledger) |
| `tests/validacao_ruido.py` | VALIDACAO OBRIGATORIA em ruido puro sintetico |
| `tests/test_harness.py` | suite pytest (11 testes) |
| `validacao_ruido_2026-12-21.json` | numeros da validacao em ruido (rodada de 21/12) |

## Assinatura

```python
avaliar(sinal, alvo, horizonte, custo,
        *, dias=None, t0=None,
        agente=None, hipotese=None, descricao="", gravar=True, seed=0) -> dict
```

- `sinal`: `(n,)` float, >0 preve ALTA do alvo, <0 preve BAIXA, 0/NaN = sem
  evento naquele instante (entradas NAO finitas sao descartadas).
- `alvo`: `(n,)` float, retorno FUTURO do mid em BRUTO (pts) em `t+h`. O
  chamador garante causalidade (so dados ≤ t+h).
- `horizonte`: `5 | 15 | 30 | 60` (validado; outro valor -> `ValueError`).
- `custo`: `2.5 | 7.5` (validado).
- `dias`: `(n,)` rotulo do pregao (str/int). Com 5 dias o LODO e 5-fold:
  cada dia e testado uma vez com os outros 4 no treino. `dias=None` ->
  1 cluster (so validacao sintetica).
- `t0`: `(n,)` segundos do evento (epoch). Usado na purga/embargo de
  300 s do treino que fica a menos de 300 s do bloco de teste do mesmo dia.
- `agente`: `'A'`..`'D'` (exige `hipotese`). `gravar=True` (default) grava
  **uma linha** no ledger do agente; `gravar=False` so validacao.
- `hipotese`: id pre-registrado (`A1`..`A5`, `B1`..`B3`, `C1`..`C4`, `D1`, `D2`).

Metricas que `avaliar` retorna:

- por dia: `n_eventos`, `n_dias`, `dias_positivos` (`"x/y"`), `ic_spearman`
  (Spearman sinal vs alvo por dia, media dos 5 dias), `bruto_mean`,
  `liq_passivo_mean`, `liq_ativo_mean`;
- inferencia: `ic_t` e `ic_df` (t por cluster de dia, G−1 g.l.), `ic_p`,
  `ic_p_wild` (Wild Cluster Bootstrap, G ≤ 20), `liq_t`, `liq_p_wild`;
- P1: IC > 0, |t| ≥ 2.0 (G−1 g.l.), ≥ 3/5 dias positivos, p < 0.05;
- P2: quantil extremo (|sinal| ≥ p80) do lado previsto e liquido > custo
  (`liq_2.5` > 2.5 ou `liq_7.5` > 7.5);
- `p1`, `p2`, `passou` (= p1 e p2), `lds`, `ledger_id`, `veredito_portoes`;
- `por_dia {dia: {...}}`, `quantil_tabela` (q0..q4), `extremo`, `direcoes`.

## Como cada agente A–D chama (exemplo minimo)

```python
import os, sys, numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.getcwd()), "research"))
import cache_loader as C
from harness import avaliar as H

d = C.carrega("2026-12-08")
sinal = ...                    # seu preditor causal em t, shape (n,)
mid = d.mid
h = 15                         # s, um de {5,15,30,60}
j = np.searchsorted(d.bts, d.bts + h)
alvo = np.where(j < d.n, mid[np.minimum(j, d.n - 1)] - mid, np.nan)  # BRUTO
r = H.avaliar(sinal, alvo, h, 2.5,
              dias=np.full(d.n, d.dia), t0=d.bts,
              agente="A", hipotese="A1",
              descricao="OFI L1 h=15 passivo")
print(r["ic_spearman"], r["ic_t"], r["dias_positivos"], r["p1"], r["p2"])
```

Para os 4 agentes (**A** ofi/desequilibrio, **B** fluxo/propagador,
**C** execucao passiva, **D** regimes): concatene os 5 dias num unico
vetor, chame **uma vez por (hipotese, horizonte, custo)**. O orcamento e
**15 trials/agente** (`research/trials/<agente>.csv`, IDs `A-001`...).
O agente que nao gravar o ledger nao tem trial contado; o harness anexa a
linha automaticamente e atualiza `research/trials_global.csv`.

Os 3 baselines sao comparados com o IC do sinal:

```python
from harness import baselines as HB
bl = HB.baselines(sinal, alvo, dias, t0, seed=0)   # B0, B1, B2
bl["p_vs_b0"], bl["b1"]["ic_medio"], bl["bate_b2"], bl["b2"]["p_valor"]
```

P1 pre-registrado exige IC > B1 e nao significativo em B2 (pareado); use
`bl["bate_b1"]`, `bl["p_vs_b0"]` e `bl["b2"]["p_valor"]` no relatorio.

## Ledger (`research/trials/<agente>.csv`, append-only)

22 colunas fixas:

```
id, agente, fase, hipotese, ts_utc, horizonte, custo, n_eventos, n_dias,
dias_positivos, ic_spearman, bruto_mean, liq_passivo_mean, liq_ativo_mean,
t_cluster, p_wild, p1, p2, passou, lds, descricao, seed
```

- `id` = prefixo do agente + sequencial (`A-001`, `A-002`, ..., `B-001`);
- append-only: `ledger.anexa` le o CSV e usa `max(indice)+1`, nunca reusa;
- `research/trials_global.csv` = uniao dos 4 ledgers (append incremental,
  colunas `agente, fase, id, ...`); o orquestrador usa `ledger.une_global()`;
- N global de DSR/PBO = total de linhas de todos os agentes:
  `sum(ledger.n_trials(a) for a in "ABCD")`.

## P4 — DSR, MinBTL, PBO/CSCV

```python
from harness import deflacao as D
D.dsr(ret, n_trials=N_global)      # DSR < 0,95 rejeita
D.min_btl(N_global, sr_hat=sr)     # anos minimos (declarar no relatorio)
D.pbo_cscv(M)                      # M (T, 16) -> pbo, n_particoes=12870
```

- `dsr(ret, n_trials)`: Bailey & Lopez de Prado (2014); `ret` e a serie de
  retornos por observacao da melhor configuracao; `n_trials` e o N global.
- `min_btl(n_trials, sr_hat)`: Bailey & Lopez de Prado (2012); devolve
  `sr0` (Sh[~] esperado sob H0) e `anos_min` (None se `sr_hat <= sr0`).
- `pbo_cscv(M)`: CSCV com S=16 blocos contiguos e as C(16,8)=12.870
  particoes; `pbo = fracao de folds com rank OOS <= S/2`; ruido ~0.5–1.0,
  skill plantado -> ~0.0. Matriz de trials com < 16 configuracoes:
  `pbo=None` com aviso (CSCV exige S=16).

## Validacao obrigatoria em ruido puro (21/12/2026)

Rodar (da raiz do repo):

```bash
env -u PYTHONPATH .venv/bin/python -m pytest research/harness/tests/test_harness.py -q
cd research && env -u PYTHONPATH ../.venv/bin/python harness/tests/run_validacao_ruido.py
```

(ou `python -c "from harness.tests import validacao_ruido as V; raise SystemExit(V.main())"`
a partir de `research/`; exit 0 = PASSAR.)

Configuracao: 5 dias x 3.000 eventos = 15.000 eventos/rep, h=15 s, alvo =
`normal(0, 5)` iid (sem relacao com o sinal), sinal = `normal(0, 1)` iid;
**200 repeticoes** com sementes diferentes. Resultado numerico
(`validacao_ruido_2026-12-21.json`):

| metrica | valor |
|---|---|
| `ic_medio` (media das 200 reps) | **−0,00092** (sd 0,0087) |
| `t_medio` | **−0,121** (sd 1,38) |
| `\|t\| >= 2` | **29/200 = 14,5%** (t(4) teorico ~11%: cauda pesada com G=5) |
| **P1 falso positivo** | **5/200 = 2,5%** (portao P1 exige p < 0,05) |
| **P2 falso positivo** | **0/200 = 0,0%** |
| `bruto_medio_ruido` | −0,0039 pts (esperado 0) |
| **DSR** (N=60, 20 series) | **0/20 >= 0,95**, dsr_max = **0,000** |
| **PBO/CSCV ruido** | **0,817**; particoes = **12.870** |
| PBO skill plantado (col. 0 +0,5) | **0,004** (controle positivo) |
| `Sh[~]` N=60 | **2,345** |
| B0 `p_vs_b0` | 0,105; B2 p = 0,10 (nao rejeita) |
| custo | liq_2.5 − bruto = **−2,5**; liq_7.5 − bruto = **−7,5** (exatos) |

Conclusao: em ruido puro o harness **NAO acusa edge** (P1 2,5%, P2 0%,
DSR<0,95 em 100%, t medio ~0, PBO alto). O portao P1 usa p < 0,05 (t com
G−1 g.l.) porque o t empirico com G=5 tem cauda mais pesada que t(4):
sem ele, 6,0% (12/200) das reps de ruido passariam com |t|>=2 sozinho.

`tests/run_validacao_ruido.py` imprime o JSON e devolve exit 0 se
`passou=true`.

## Ruff

`env -u PYTHONPATH .venv/bin/ruff check research/harness/` -> All checks passed!
