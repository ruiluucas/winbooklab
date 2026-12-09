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
| símbolos sem uso: travas do `a9.py` (`bloqueia_direcional`, `bloqueia_instantaneo`, `bloqueia_direcional_baixa`), `amplitude_percentual`, `AdaptadorSessaoA9`, 4 wrappers `mt5_unico`/`cliente_ws` | **-104 L** | cada um tem teste de comportamento; remover exige decidir se a família refutada continua documentada como código |
| `app/a9book.html` 202 K, `a9candles.html` 94 K, `bookmap_a9.html` **7,6 MB**, `c16.html`, `zzig.html`, 20 PNG na raiz do `app/` | **~8 MB** | artefato de análise; decisão de onde mora o histórico é sua |
| `docs/estrategia/ETAPAS.md` (20 K) + `HISTORICO-DE-RESULTADOS.md` (18 K) + `PLANO-DEMO-EXAUSTAO.md` (13 K) | **-1.100 linhas** de contexto | são registro; só saem se você autorizar mover para `docs/historico/` |
| contagens de teste contraditórias em `docs/estrategia/README.md`, `ESTADO.md`, `INDICE.md`, `PLANO-MESTRE` | 4 números | número em doc operacional carrega o comando ou é marcado “registro” |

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
