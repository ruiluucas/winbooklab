# Fase 8 — Mutation testing: inventário de preservação

Base: HEAD `5d52821`. **Sem alteração de produção.**
Artefato de mutação está **fora do repo**, em `~/.hermes/profiles/quant/cache/scratch/mutcheck/`.

## 1. Contagens verificadas (por leitura real dos artefatos)

| Item | Caminho | Contagem real | Status |
|---|---|---|---|
| Testes do harness | `~/.hermes/profiles/quant/cache/scratch/mutcheck/test_risco.py` | **17 `def test_`** (grep `^def test_`) | confere com o v3 (17) |
| Backup v1 | `.../mutcheck/test_risco_v1.py.bak` | 3967 B (cópia antiga) | existe, fora do repo |
| Config mutmut | `.../mutcheck/pyproject.toml` | `[tool.mutmut] source_paths=["risco.py"], tests_dir=["."], pytest_add_cli_args_test_selection=["test_risco.py"]` | confere |
| Código testado | `.../mutcheck/risco.py` | 4515 B, sha256 `a4ec4a3f...` = `core/dominio/risco.py` (diff rc=0) | confere com HEAD |
| Spans | `.../mutcheck/mutants/risco.py.spans` | **177** spans: **174** mutantes (`_mutmut_N`) + 3 `_orig` (`x__fmt`, `x_pode_operar`, `x_deve_fechar_posicao`) | 174 = v3 |
| Meta / exit codes | `.../mutcheck/mutants/risco.py.meta` | `exit_code_by_key` 174 chaves: **97 killed (exit!=0)**, **77 survivors (exit==0)** | confere com v3 |
| Stats por função | `.../mutcheck/mutants/mutmut-stats.json` | 3 funções: `risco.x__fmt`, `risco.x_pode_operar`, `risco.x_deve_fechar_posicao`; os 17 testes cobrem as 3 | confere |
| Funções mutadas | — | `x__fmt`, `x_pode_operar`, `x_deve_fechar_posicao` (`core/dominio/risco.py:39-126`) | — |

> **Contagem real: 17 testes, 174 mutantes (177 spans incl. 3 orig), 97 mortos + 77 sobreviventes.**

## 2. Lacuna de localização / risco de perda

- O harness, a config (`pyproject.toml`), os spans/meta e o `risco.py` copiado vivem em
  `/home/rui/.hermes/profiles/quant/cache/scratch/mutcheck/` — **fora do repositório**
  (`git status` não os rastreia, e é um caminho de *cache/scratch* que o runtime limpa
  por inatividade de 24h — "entries idle for 24h are pruned", conforme o ambiente).
- **Risco real:** durante as Fases 0–7 esse diretório pode ser limpo (poda de 24 h), levando
  os 17 testes, a config e os 174 mutantes → a medição deixa de ser auditável.
- Ação exigida (não feita aqui — não commitar): preservar o artefato em local versionado
  (ex.: `docs/auditoria_v3/fase8_mutacao/artefato/`), conforme o v3 §"Artifact do mutation testing (preservar)".
- O `test_risco.py` está sincronizado com `risco.py` (mesmo sha256 do `core/dominio/risco.py`),
  mas fora do repo não há garantia de versionamento com o commit.
- Não há `core/tests` no repo (v3: o repo **não tem suíte**); os números são do harness,
  não de uma suíte do projeto — declarado no v3.

## 3. Os 77 sobreviventes (v3): **NÃO CLASSIFICADOS**

- 77 mutantes com `exit_code == 0` (sobreviveram). O v3 exige classificação individual:
  equivalente / sem efeito observável / não exercitado / sem assertion / contrato textual /
  baixo valor semântico.
- **Status: 77 sobreviventes NÃO CLASSIFICADOS.** O fato de a maioria ser de string
  (`motivo`) é característica sintática, **não** prova de ruído (v3 revisão 3, item 7).
- Classificação ainda não foi feita: nenhum dos 77 foi catalogado nesta frente.
- Critério de aceitação (v3): zero sobrevivente nas classes "não exercitado" e "sem assertion"
  nos módulos críticos; "equivalente"/"sem efeito" verificados um a um; `motivo` só sai da
  lista com contrato documentado.

## 4. Veredito da frente
| Critério | Status |
|---|---|
| 17 testes existem e contados | OK (17) |
| Config do mutcheck | OK (`pyproject.toml`) |
| 174 mutantes (spans/meta) | OK (174 mutantes, 177 spans, 97/77) |
| Risco de perda durante Fases 0–7 | **ALTO** — artefato fora do repo, sujeito a poda de 24 h |
| 77 sobreviventes | **NÃO CLASSIFICADOS** (registrado) |
| Nenhum commit | OK |

## 2. Backup no repo (revisão 2026-12-25) — cópia, sem rodar mutação

O artefato fora do repo (`~/.hermes/.../scratch/mutcheck/`) foi **copiado** para
`docs/auditoria_v3/fase8_mutacao/backup_mutcheck/` (não versionado antes; agora entra no
commit de docs):

| Caminho no backup | Conteúdo |
|---|---|
| `test_risco.py.bak` | os **17** `def test_` (nome original `test_risco.py`, renomeado a `.bak` para o pytest não coletar dentro de `docs/`) |
| `pyproject.toml` | config mutmut (`source_paths=["risco.py"]`, `tests_dir=["."]`, `pytest_add_cli_args_test_selection=["test_risco.py"]` — **apontar para `test_risco.py.bak` se reexecutar**) |
| `risco.py` | sha256 `a4ec4a3f…` = `core/dominio/risco.py` |
| `mutants/risco.py.spans` | **177** spans = 174 mutantes + 3 `_orig` |
| `mutants/risco.py.meta` | 174 exit codes: **97 mortos / 77 sobreviventes** |
| `mutants/mutmut-stats.json` | 3 funções: `x__fmt`, `x_pode_operar`, `x_deve_fechar_posicao` |
| `mutants/risco.py` | artefato mutmut (417K, 359 marcas `_mutmut_`, diferente do risco.py original) |
| `test_risco_v1.py.bak` | versão anterior do harness |

Sem rodar mutação nesta rodada. Fonte externa original permanece em
`~/.hermes/profiles/quant/cache/scratch/mutcheck/`.
