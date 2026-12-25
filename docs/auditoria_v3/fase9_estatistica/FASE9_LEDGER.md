# Fase 9 — Protocolo estatístico: Stage 0 ledger (spec) + leitura dos manifestos

Base: HEAD `5d52821`. Leitura **somente-leitura** via `git show` (nada restaurado ao working tree).
Fontes: `git show 4af135a:research/paralelo_teoria/area_8/runs_manifest.jsonl`,
`.../runs_manifest_resumo.json`, `.../auditoria_pre_registro.json`,
`git show 4af135a:research/pre_registro_H1.md`.

## 1. Evidência lida (números reais)

| Artefato (git `4af135a`, read-only) | Conteúdo verificado |
|---|---|
| `research/paralelo_teoria/area_8/runs_manifest.jsonl` | **610 linhas** (610 registros JSON); campos: `agent_id, area, test_id, hypothesis, params, target_type, horizon_s, cost_pts, metric_name, metric_val, by_day, n_eff, clusters_G, p_val_raw, placebo_val, status, notes` |
| `runs_manifest_resumo.json` | `n_manifests=16`, `n_real_total=610`, `por_agente` 16 entradas, `por_status` |
| `auditoria_pre_registro.json` | 8 achados (`A1..A8`), **2 abertos** (`n_abertos=2`): `A2_placebo_dois_metodos`, `A6_abate_flags` (ver conteúdo) |
| `research/pre_registro_H1.md` | **182 linhas**; `linhas_totais` registrado no próprio auditoria |

### Distribuição real dos 610 registros
| status | n |
|---|---|
| `LACUNA_TEORICA` | 218 |
| `INCONCLUSIVO_G5` | 195 |
| `NO_GO` | 82 |
| `PASS` | 58 |
| `GO_CANDIDATO` | 34 |
| `BUG_AUDITADO` | 22 |
| `BLOQUEADO_DADO` | 1 |

- `cost_pts` observados: `0.0` (251), `2.56` (221), `7.56` (138) — **régua de custo não uniforme** no ledger.
- `area` aparece 3× `area_5` e 18× `5` (inconsistência de formato do campo `area`).
- `agent_id` presentes: 16 agentes (`1A..8B`).
- `placebo_val`/`p_val_raw` contêm `NaN` em algumas linhas (ex.: `1A-FLAM-REV`).

### Estrutura do ledger observada (base para o schema)
O manifesto real de cada trial já contém quase o schema exigido:
`test_id` (id), `agent_id`, `area`, `hypothesis`, `params` (config), `cost_pts` (custo),
`status`, `metric_name/metric_val`, `by_day` (data), `n_eff`, `clusters_G`, `p_val_raw`,
`placebo_val`, `notes`.

## 2. Spec do Stage 0 ledger (append-only, leak-safe)

```
TrialLedger (append-only, um registro JSONL por trial)
  trial_id        str  (único, ex. test_id + timestamp)
  hypothesis      str  (texto da hipótese, antes do resultado)
  config          json (params, janela, horizon, target_type, segmentação)
  data_ref        str  (dia/sessão ou janela de dias usada)
  cost_pts        number (régua explícita: 0 / 2.56 / 5.06 / 7.56 / 10.06)
  metric_name     str
  metric_val      number | null
  status          enum (PASS|NO_GO|INCONCLUSIVO_G5|GO_CANDIDATO|LACUNA_TEORICA|BUG_AUDITADO|BLOQUEADO_DADO)
  recorded_at     str ISO-8601 UTC (clock fixo/injetado — determinismo)
```

Regras (leak-safe):
1. **Append-only**: linha só é acrescentada; nunca atualizada/apagada (idempotência por `trial_id`).
2. **Pré-registro primeiro**: `hypothesis`+`config` gravados **antes** de qualquer leitura de
   retorno (registro do pré-registro H1: `research/pre_registro_H1.md`, 182 linhas, data 2026-12-21).
3. **Sem leak**: `metric_val/status/notes` só entram no registro depois do pré-registro do
   mesmo `trial_id` estar persistido; resultados não podem informar a definição da hipótese.
4. **N da família**: cada ledger declara `N` = número de trials da família (o PBO/DSR usa o N
   do ledger). Nunca declarar "n/a" por N<16.
5. **Custo explícito** por trial (régua única no ledger — os 3 valores de `cost_pts` da evidência
   mostram que hoje há inconsistência: 0.0 / 2.56 / 7.56; normalizar no Stage 0).
6. **Data**: usar um relógio injetado (TZ/UTC definido); não `datetime.now()` de parede.

## 3. Nota v3 — PBO: computável ≠ informativo

- PBO é **matematicamente computável para qualquer N ≥ 2** (não existe limite N<16).
- A simulação de N=15 (T=512, S=16) deu PBO médio **0,472 ± 0,225** em ruído puro e um
  trial forte = **0,064** — **exploratório**, não evidência robusta (v3 Entregável 9 e §Revisão 3).
- Separar sempre: **(a)** possibilidade de calcular, **(b)** suficiência dos dados para
  interpretar, **(c)** confiança na estimativa (reportar com N da família e sd/bootstrapping).
- Nunca declarar PBO "n/a" por N<16. O critério de decisão é DSR/PSR (exige N do ledger) e PBO
  como auditoria do procedimento de seleção — os dois juntos.

## 4. Veredito da frente
| Critério | Status |
|---|---|
| Spec do Stage 0 ledger (append-only, leak-safe) | OK (campos: hipótese, config, data, custo, trial id) |
| Leitura somente-leitura dos manifestos do git `4af135a` | OK — 610 linhas, 16 agentes, resumo e auditoria lidos |
| Nota PBO computável ≠ informativo (N=15 exploratório) | OK |
| Restaurou algo ao working tree? | **NÃO** (somente `git show`) |
| Inconsistências de dados observadas | `area` 3×`area_5` vs 18×`5`; `cost_pts` com 3 valores; `NaN` em p/placebo; 2 achados abertos em `auditoria_pre_registro.json` |

## Nota (revisão 2026-12-25): fonte prevista `runs_manifest_10.jsonl` (+452 → N_global=1.062)

- **Estado verificado:** `research/paralelo_10/runs_manifest_10.jsonl` **não existe** em nenhum
  commit/objeto do histórico deste repo (busca `git rev-list --all` + `ls-tree`/`grep`; só há
  `research/paralelo_teoria` em `4af135a`, 610 linhas / 16 manifestos). Não restaurado nem criado.
- **Registro previsto no ledger Stage 0:** a fonte `research/paralelo_10/runs_manifest_10.jsonl`
  (452 trials) é registrada como **candidata prevista**; quando existir, somar ao manifesto de
  `4af135a` → `N_global = 610 + 452 = 1062` para DSR/PBO **somente após contagem verificada**
  (linhas lidas e validadas, não presumidas). Sem isso, o N do ledger hoje é **610**.
- Reafirmação v3: `N` menor → PBO **computável mas exploratório** (não "invalido" e não "robusto");
  separar (a) calcular, (b) suficiente, (c) confiança; nunca N<16 → n/a.

## Débito histórico declarado (verificação 2026-12-25)

`research/paralelo_10/` (incl. `runs_manifest_10.jsonl`, +452 trials → `N_global = 1.062`) foi
verificado **inexistente** no disco (busca em `/home/rui`), em `.gitignore` (só há a linha
`research/*.json`) e em qualquer commit/objeto do histórico git (`git rev-list --all` +
`ls-tree`). Fica como **débito histórico declarado**: a rodada terminou sem commit e o artefato se
perdeu; `N_global = 1.062` não é usável hoje — o N válido é **610** (`4af135a`). Se o arquivo
reaparecer, só somar após contagem verificada (`610 + 452 = 1062`).
