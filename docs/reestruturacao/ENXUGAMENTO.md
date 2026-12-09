# Auditoria de enxugamento — winbooklab

Cada linha foi **medida** (comando ao lado), não estimada. Ordem = o que mais enxuga.

## 1. Já enxugado nesta sessão

| commit | o quê | ganho |
|---|---|---|
| `47543a5` | 366 PNGs de `app/{trades,mecanismo,bm_*,bookmap_*}` — nenhum código lê | **-80 MB** no repo |
| `1ca0524` | `contrato/winbook.proto` — 2º dono do contrato, divergente, 0 refs | -203 L |
| `9c027bd` | `core/health_core.py` — 0 bytes | -1 arquivo |
| `b020984` | `__init__.py` ("custo 7.5") + `INDICE.md` (3 links mortos) | contexto |

## 2. Código morto — medido, pronto para remover

`docs/reestruturacao/_audita.py` + `_audita_simbolos.py` (AST em qualquer nível + busca textual).
Core: **61 módulos**, 8 sem import de produção; **248 símbolos públicos**, **16 sem uso nenhum**.

### 2a. Módulos sem consumidor de produção (3, provado)

| módulo | L | consumidor prod | decisão |
|---|---:|---|---|
| `dominio/correlacao.py` | 187 | **nenhum** (só 3 testes) | apagar + testes |
| `dominio/filtros_kalman.py` | 208 | **nenhum** (só 1 teste + 2 scripts research) | apagar + teste; número R²=3e-5 fica em `ESTADO.md` |
| `portas/adaptador_coletor.py` | 74 | **nenhum** (só 1 teste) | apagar + teste |

**-469 L + 3 arquivos de teste.**

### 2b. Símbolos sem nenhum uso (16, 371 L)

| onde | linha | nota |
|---|---|---|
| `a9.py`: `bloqueia_direcional`, `bloqueia_direcional_baixa`, `bloqueia_instantaneo`, `amplitude_percentual` | 92-180 | **as travas medidas como "não pagam"** (parametros.py: "LIGADAS SÃO DESLIGADAS AQUI") — mantidas só por teste. `amplitude_percentual` calcula o mesmo p60/p30 que `sessao` já faz |
| `filtros_kalman.py`: 3 classes | 208 | cai junto com 2a |
| `correlacao.correlaciona` | 59 | cai junto com 2a |
| `estrategias/base.AdaptadorSessaoA9` | 37 | substituído por `PortaDaEstrategia` (commit `98cdb33`) |
| `cliente_ws.tentar_conectar` | 17 | wrapper |
| `mt5_unico.ponte_viva`, `lock_segurado_por_filho_do_python`, `terminal_exe` | 37 | wrappers por compat (docstrings dizem "compat") |

**-371 L** (dos quais 267 L saem com 2a).

## 3. Dependências

| item | medido | ação |
|---|---|---|
| `numpy`, `pandas`, `protobuf`, `polars`, `pyarrow` | **não estão** no `core/requirements.txt`, mas sem eles `pytest` **não collection** | não remover: **declarar** em `requirements-dev.txt` |
| `-n` no `addopts` do `pytest.ini` | `pytest-xdist` não está em dependência nenhuma → `pytest` cru **falha** | remover `-n` ou declarar xdist |
| `@radix-ui/react-slot`, `class-variance-authority`, `@testing-library/dom` | 0 imports em `app/` (fora `package.json`) | remover de `app/package.json` |

## 4. Docs / contexto de agente — onde está o peso

| arquivo | linhas | problema |
|---|---:|---|
| `AGENTS.md` | 468 | carregado em **toda** sessão; §0 é histórico datado (05/12), §6-7 são bug log |
| `docs/estrategia/` (12 arquivos) | 1.675 | `ETAPAS` 20 K + `HISTORICO` 18 K + `PLANO-DEMO-EXAUSTAO` 13 K = registro, não instrução |
| `docs/arquitetura/` | ~600 | `BUGS.md` 15 K (bug log — é histórico) |
| contagens de teste | 4 valores diferentes | 108 / 107 / 1050 / 1.327 — real **1177 passed, 145 arquivos** |

**Corte proposto:** `AGENTS.md` 468→~150 (histórico → `docs/historico/`), `ETAPAS`+`HISTORICO`+`PLANO-DEMO` → `docs/historico/`.

## 5. O que NÃO é enxugável (e por quê)

- `core/tests` **24.738 L vs 16.308 L de código** — inflado, mas é onde a regra de dinheiro mora. O que dá para cortar são os testes de símbolos do §2.
- `research/` **16.858 L** — laboratório; "sem consumidor" é o normal e é onde vive o experimento negativo.
- `docs/legado/` — imutável por ADR.
