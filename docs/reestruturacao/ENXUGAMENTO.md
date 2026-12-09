# Auditoria de enxugamento — winbooklab

Cada linha foi **medida** (o comando está na última seção), não estimada.

## Feito (`96ee986`, `47543a5`, `7defac3`)

| o quê | ganho |
|---|---|
| 366 PNGs de `app/{trades,mecanismo,bm_*,bookmap_*}` — nenhum código lê | **-80 MB** |
| `dominio/correlacao.py` + `dominio/filtros_kalman.py` + `portas/adaptador_coletor.py` — 0 importador de produção, só teste | **-469 L + 5 testes** |
| `contrato/winbook.proto` — 2º dono do contrato, divergente, 0 refs | -203 L |
| `core/health_core.py` — 0 bytes | -1 arquivo |
| `AGENTS.md` 468 → **161 linhas**; bug log e medições → `docs/historico/` | contexto de toda sessão |
| 3 deps do `app` com 0 imports (`react-slot`, `cva`, `testing-library/dom`) | -3 pacotes |
| `core/requirements-dev.txt` — as 4 libs sem as quais `pytest` não coleta | CI honesto |

## Ainda enxugável (medido, não feito)

| item | nº | por que não foi |
|---|---|---|
| `app/a9book.html` 202 K, `a9candles.html` 94 K, `bookmap_a9.html` **7,6 MB**, `c16.html`, `zzig.html`, 20 PNG na raiz do `app/` | **~8 MB** | artefato de análise; decisão de onde mora o histórico é sua |
| `docs/estrategia/ETAPAS.md` (20 K) + `HISTORICO-DE-RESULTADOS.md` (18 K) + `PLANO-DEMO-EXAUSTAO.md` (13 K) | **-1.100 linhas** de contexto | são registro; só saem se você autorizar mover para `docs/historico/` |
| contagens de teste contraditórias em `docs/estrategia/README.md`, `ESTADO.md`, `INDICE.md`, `PLANO-MESTRE` | 4 números | número em doc operacional carrega o comando ou é marcado “registro” |
| histórico do git ainda carrega os 80 MB de PNG | 114 MB em `.git` | exige `git filter-repo` + force-push; reescreve história |

### Símbolos sem uso: 7, e só 3 são removíveis (corrigido)

A primeira medição disse "16 símbolos mortos, 371 L". **Quatro eram falso
positivo** — as travas do `a9.py` (`bloqueia_direcional`, `bloqueia_direcional_baixa`,
`bloqueia_instantaneo`) e `amplitude_percentual` **são chamadas** em
`sessao.py:630-645` (atrás de flags `False` em `parametros.py`) e por
`test_travas_entrada.py`. O regex do auditor barrava `a9.` — corrigido.

| símbolo | L | status |
|---|---:|---|
| `AdaptadorSessaoA9` | 37 | **manter**: implementa `EstrategiaBase` (`98cdb33`); tem consumidor de teste que prova o contrato |
| `mt5_unico.lock_segurado_por_filho_do_python` | 9 | sem chamador; **documentado como tal** na docstring. Remoção na próxima rodada |
| `mt5_unico.terminal_exe` | 4 | única fonte do caminho do terminal |
| `a9.amplitude_percentual` | 6 | testado isoladamente; a `sessao` usa `decisao_entrada` |
| `coletor.zerar_recuperacao_para_teste` | 4 | helper de teste |
| `cliente_ws.tentar_conectar` | 17 | coberto por `test_ws_servidor_recusa` |
| ~~`adaptadores/mt5._agora_ns`~~ | 3 | **removido** — zero referência em código e teste |

### Varreduras que voltaram vazias (não reabrir à toa)

| alvo | comando | resultado |
|---|---|---|
| duplicação de corpo no core | AST com nomes de variável normalizados, ≥4 statements | **0** blocos equivalentes |
| duplicação scripts/research | mesmo hash de corpo | 3 helpers de 3–16 L (conexão/leitura de banco em scripts) — intencional, cada script roda sozinho |
| env do compose sem leitura | cruzar `docker-compose.yml` × `os.getenv`/`process.env` | 1 sobra real:
`WBL_CONTAINER` (**removida**, `f945395`). As outras 9 são de serviço (Postgres/VNC) ou lidas por teste (`WBL_BOOT_MODO`, `WBL_ESTRATEGIA`, `LOG_LEVEL`) |
| módulos sem import de produção | `_audita.py` | 0 (os 8 que apareceram "sem import AST" são entry `python -m` ou usados por string) |

## Como foi medido

```bash
.venv/bin/python docs/reestruturacao/_audita.py           # módulo sem import de produção
.venv/bin/python docs/reestruturacao/_audita_simbolos.py  # símbolo sem uso em produção
```

AST em **qualquer nível** (import dentro de função conta) + busca textual para
entry `python -m`. Os dois falsos positivos clássicos: `main.py` importa
`Watchdog`/`montar` dentro de função, e `cliente_ws.py` só é usado por string.

Verde depois de tudo: `ruff` All checks passed · core **1124 passed, 15 skipped**
· research **150 passed** · app **269 passed** (39 arquivos) e `tsc --noEmit` limpo.