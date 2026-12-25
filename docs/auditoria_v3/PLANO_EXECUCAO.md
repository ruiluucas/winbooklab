# Plano — Execução paralela das frentes independentes da auditoria v3

Data: 2026-12-25. HEAD base: `5d52821`. Produção intocada; sem commit automático.

## Onda 0 — inventário (feito)

| item | resultado |
|---|---|
| HEAD | `5d52821`; `git status` limpo |
| docs/ | `ESPECIFICACAO_DE_TESTES_E_AUDITORIA.md` + `research/` (9 relatórios) — convenção: MD em `docs/`, research em `docs/research/` |
| suíte atual | **nenhuma** (`core/tests`, `app/tests`, `bridge/tests` não existem) |
| `.venv` | Python 3.12.16; pytest 9.2.0; ruff 0.17.6; mutmut; hypothesis **ausente** |
| node | v26.15.0; `node_modules/` na raiz (104 pacotes, incl. electron) |
| pasta de saída | `docs/auditoria_v3/` (novos artefatos, testes e evidências) |
| `research/` | **não existe** no HEAD (foi removido em `821e5d4`); congelados vivem no git (`4af135a`: `research/pre_registro_H1.md`, `research/paralelo_teoria/area_8/runs_manifest.jsonl`) |
| IDs canônicos | `WBL-001..WBL-010` em `docs/ESPECIFICACAO_DE_TESTES_E_AUDITORIA.md` §"Entregável 3b" (linhas 98-116). Uso obrigatório, nomenclatura idêntica |
| legado `821e5d4^` | 20 arquivos de teste fora de `research/`: `core/tests` (5), `app/tests` (3), `app/src/*.test*` (5), `app/scripts` (2), setups (2), probe (1) |

## Onda 1 — frentes paralelas (subagentes)

| frente | fase | escopo | WBL |
|---|---|---|---|
| **A** | 0 | triagem dos testes do `821e5d4` (catálogo + APROVEITÁVEL/OBSOLETO/SUSPEITO) | — |
| **B** | 1 | `docs/SPEC_SHM.md` + teste concorrente Python+Node isolado (`tmp`, nunca `/dev/shm/winbooklab`) + repro determinística | 001..004 |
| **C** | 4 | oráculo Wilder V-A/V-B independente + `ifr_atual` + gate fail-closed | 006..008 |
| **D1** | 2 | tabela canônica de relógios + matriz de testes (relógios, backfill, `t_recv_ns`) | 005 |
| **D2** | 3 | contratos de tipos agressor vs lado do book (níveis reais) + P-BOOK stateful por deltas | 009 |
| **D3** | 5 | contrato `GravadorPostgres.gravar_tick(Tick)`, idempotência, `.symbol/.sym`, `book_delta_v2` | 010 |
| **D4** | 6 | blueprint de determinismo de replay/simulação (clock fake, `PYTHONHASHSEED=0`, fingerprint, custos) | — |
| **D5** | 8 | inventário de preservação: 17 testes + config + 174 mutantes | — |
| **D6** | 9 | spec Stage 0 ledger (schema, leitura dos manifestos em `4af135a`, nota PBO) | — |

## Onda 2 — verificação cruzada (serial, após resultados)

1. rodar pytest/Node nos artefatos novos (com `env -u PYTHONPATH`, `.venv/bin/python`); capturar contagens.
2. `ruff` só nos arquivos novos (se `.py`).
3. `git status` / `git diff --stat`: zero produção, zero congelados.
4. relatório consolidado em `docs/auditoria_v3/RELATORIO_CONSOLIDADO.md` com tabela
   `Fase | WBL | Artefato | Status | Evidência | Bloqueio/Gate`, seguida de (a) reproduzidos vs não
   reproduzidos, (b) divergências reais (paths, níveis, flags, 17/174), (c) proposta de ordem de
   commit e gate da Fase 1 em produção.

## Travas

- Não editar `core/`, `app/src/`, `bridge/` (produção) — só leitura/importação.
- Não tocar `research/pre_registro_H1.md`, `research/paralelo_10/`, `runs_manifest.jsonl` de
  `4af135a`, cron jobs de 28/12.
- SHM: nunca abrir/apagar `/dev/shm/winbooklab`; usar nome temporário com PID/UUID e teardown.
- Sem afrouxar asserção: defeito WBL reproduzido vira `xfail` documentado ou evidência explícita.
- Sem `git commit` até revisão do usuário.
