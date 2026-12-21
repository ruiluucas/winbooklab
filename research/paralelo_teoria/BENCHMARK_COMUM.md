# BENCHMARK COMUM — 16 agentes em paralelo (paralelo_teoria)

**Congelado 21/12/2026.** Todo agente lê **exclusivamente** os parquet de
`research/paralelo_teoria/cache_202612/` (zero SQL na Onda 1). Escreve
**exclusivamente** em `research/paralelo_teoria/area_<N>/` (sua pasta) e no
seu `manifest_<agente_id>.jsonl`. **Proibido** editar `core/`, `app/`,
`scripts/saude_semanal_coleta.py`, `research/pre_registro_H1.md`,
`research/sanitizacao.py` ou a pasta de outro agente.

## Estado real do banco (verificado em 21/12/2026)

- **5 dias, só WINZ26**: `2026-12-08, 09, 10, 11, 14`. **23–26/11 não existem.**
- 5.097.847 ticks brutos; **5.096.481** no cache (após excluir `ask < bid`
  [1.366] e `last <= 0`); **950.863** snapshots (`10/12`: 3 de 19 linhas,
  `14/12`: 1 de 19 linhas — preservados com `n_linhas`).
- Schema book: **`BID` = lado 2, nível 0..9**; **`ASK` = lado 1, nível 10..19**.
  `ASK 5..9` **não existe** (não use `ASK` com nível 5..9).
- `flags_tick`: bitmask. 3 baldes:
  `(flags & 96) == 0` → sem lado; `== 96` → neutro (BUY|SELL, **não** abate
  fila `Q_frente`, entra no volume total); `32` ou `64` exclusivo → lado
  válido (`lado_valido` = +1 compra, −1 venda, 0 neutro).
- `ts_ns` = epoch em nanossegundos (int64); `t_recv_ns` no banco é relativo
  (uptime ns) — **não** está no cache; use `ts_ns`.
- **Gaps `> 3,0 s`** (`is_gap_after` no cache, computado com `GAP_ALERTA_S`
  de `sanitizacao.py`): `10/12` (máx 3.046 s), `11/12` (13.522 s),
  `14/12` (5.655 s), `09/12` (182 s), `08/12` (28 s). Fins de pregão vão de
  **14:41 (10/12)** a **18:24 (11/12 e 14/12)**. **Nunca compara dias
  inteiros sem estratificar por hora ou restringir à janela comum.**
  Qualquer janela/barra/alvo que cruze gap `> 3,0 s` é invalidada.

## Colunas do cache (`cache_202612/`)

`ticks_YYYYMMDD.parquet` (6 colunas):
`ts_ns` int64 · `last` f64 · `vol` f64 · `flags_tick` i32 ·
`lado_valido` i8 (−1/0/+1) · `is_gap_after` bool

`book_YYYYMMDD.parquet` (45 colunas):
`ts_ns` i64 · `n_linhas` i16 · `mid` f64 · `spread` f64 · `is_gap_after` bool ·
`Q_b0..Q_b9`, `P_b0..P_b9` (volume e proporção BID por nível) ·
`Q_a0..Q_a9`, `P_a0..P_a9` (ASK por nível). `P_* = Q_k / (Q_b_total + Q_a_total)`.

## Custos congelados (importe de `research/sanitizacao.py`)

`CUSTO_PASSIVO = 2,56 pts` · `CUSTO_ATIVO = 7,56 pts` · `GAP_ALERTA_S = 3,0`.
Latência realista: sensibilidade em **+100 ms**.

## Janela horária comum (uso obrigatório para comparar dias)

Cada dia começa em hora diferente (08: 09:30; 09: 09:04; 10: 09:02;
11: 09:47; 14: 09:52) e termina em 14:41 a 18:24. Para comparações entre dias,
restrinja a **`09:52:38 → 14:41:57`** (interseção real — `SOD_LO/SOD_HI` =
35558.1 .. 52917.9 s) **ou** compare dentro de cada faixa horária
(09:30–10:30, 10:30–12:00, 12:00–14:40), nunca o dia inteiro.

## Manifest (zero file-drawer)

Cada configuração/variante/feature/hipótese testada = **1 linha** num arquivo
**separado por agente**: `research/paralelo_teoria/manifest_<agente_id>.jsonl`
(ex.: `manifest_1A.jsonl`). O Coordenador concatena em
`runs_manifest.jsonl` na Onda 2 (sem lock/condição de corrida). Campos
obrigatórios:

```
agent_id, area, test_id, hypothesis, params, target_type, horizon_s,
cost_pts, metric_name, metric_val, by_day, n_eff, clusters_G, p_val_raw,
placebo_val, status, notes
```

`status` ∈ `GO_CANDIDATO | NO_GO | INCONCLUSIVO_G5 | BLOQUEADO_DADO | LACUNA_TEORICA | BUG_AUDITADO`

## Rigidez científica (obrigatória)

Nenhum agente chama resultado de edge com **G = 5** dias sem:
(a) **os 5 dias impressos separados**;
(b) **baseline** ingénuo/sazonal + **placebo** (circular shift 30 min ou
surrogate);
(c) **inferência por dia/cluster** (não t-stat intra-dia i.i.d.).

Sementes fixas (`seed=42`). Ambiente: `env -u PYTHONPATH .venv/bin/python`
(raiz `/home/rui/Projetos/winbooklab`). Lint:
`.venv/bin/ruff check research/paralelo_teoria/`.

**Não inventar dados nem citações.** Cross-asset (IND/WDO/BOVA11), L3/MBO,
ou literatura offline → `BLOQUEADO_DADO` / `LACUNA_TEORICA`, com teste
sintético/verificação algébrica viável apenas.

## Lista morta (NÃO re-testar sem hipótese estrutural nova explícita)

`A9`, Absorção L1 v1/v2, Sweep v2, Exaustão L1, `MLOFI5` standalone,
`A1–A5`, `B1–B3`, `C1–C4`, `D1–D2`, `F1–F5`, `P2` vazado, `P3 C vs B`,
`P4` OAS 120 s discreto, `P5` CVD, `>50 ct` direcional `+100 ms`.
