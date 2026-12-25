# Fase 5 — Persistência (WBL-010): contrato `GravadorPostgres.gravar_tick(Tick)`

Base: HEAD `5d52821`. Linhas verificadas em `core/adaptadores/postgres.py`, `core/banco.py`, `core/portas/persistencia.py`, `core/sql/01-schema.sql`.
Status do defeito: **fragilidade de contrato** (não é falha de persistência comprovada por repro).

## 1. Contrato real observado

| Item | Código verificado |
|---|---|
| Porta | `RepositorioDeBook.gravar_tick(self, tick: Tick) -> None` (`core/portas/persistencia.py:12`) |
| Adapter | `GravadorPostgres.gravar_tick(self, tick: Tick)` (`core/adaptadores/postgres.py:27-28`) chama `self._g.empurra_tick(_tick_como_gravador(tick))` |
| Wrapper | `_tick_como_gravador` (`postgres.py:69-70`) → `_TickParaGravador(tick)` (`postgres.py:48-67`) que copia `self.sym = t.symbol` (`postgres.py:56`) e demais campos |
| Consumidor (beneficiário) | `Gravador.empurra_tick(tk)` (`core/banco.py:234-244`) lê **`tk.sym`** (`banco.py:237`) e `tk.time_msc`, `tk.bid`... |
| Campo real do domínio | `Tick.symbol: str` (`core/dominio/mercado.py:50`); **`Tick` não tem `.sym`** |
| Consequência | O wrapper existe porque a porta usa `.symbol` e o gravador lê `.sym`. `GravadorPostgres.gravar_tick(Tick)` **sem** wrapper faria `AttributeError` em `tk.sym` (fragilidade de contrato) |

### Chave de idempotência / deduplicação real
- `Gravador._grava` filtra: `ticks = _sem_repetidos(ticks, (1, 2, 9))` (`core/banco.py:386`) — chave = colunas índice `(1=symbol, 2=time_msc, 9=t_recv_ns)` do tuple emitido por `empurra_tick` (`banco.py:237-244`: `(ts, sym, time_msc, bid, ask, last, volume, lado, versao, t_recv_ns, t_ponte_ns, t_commit_ns, rtt_ponte_ns, flags_tick)`).
- Índice único em `core/banco.py:146-147`: `tick_natural_uidx ON tick (symbol, time_msc, t_recv_ns, ts)` (4 colunas).
- `core/sql/01-schema.sql:27-28`: `tick_natural_uidx ON tick (symbol, time_msc, t_recv_ns)` (3 colunas) — **divergência de chave real** entre o DDL SQL e o `banco.py`.
- Semântica: `t_recv_ns` é `perf_counter_ns` (`mt5.py:199-200`), **muda a cada reingestão**, então `tick_natural_uidx` não impede duplicata de reingestão (o mesmo trabalho já observado em `docs/research/market-data-integrity-qr.md:13`).

### `.symbol` / `.sym`
- `GravadorPostgres.empurra` (via `_TickParaGravador`) tem `sym` (`postgres.py:56`).
- `Snapshot` vai direto (`_snapshot_como_gravador` devolve `snap`, `postgres.py:45-46`) e `empurra_book` usa `simbolo or self.simbolo` (`banco.py:224`) — não depende de `.sym` no snapshot.
- O wrapper precisa ser removido/exposto num teste de contrato porta↔adapter com `Tick` real (sem wrapper) para a fragilidade aparecer.

### `book_delta_v2`
- Schema existe em `core/sql/01-schema.sql:54-68` (tabela, hypertable, índice) e comentário `:164`.
- **Nunca escrito** por código Python: nenhuma ocorrência de `book_delta_v2` em `core/` além do SQL (confirmado por busca; `SCHEMA` de `banco.py` não a inclui; `DDL_COMANDOS` em `banco.py:57-133` não a cria).
- Sua própria coluna `evento` admite `vol_down não distingue execução de cancelamento` (`01-schema.sql:164`).

## 2. Contrato proposto (texto normativo)

```
GravadorPostgres.gravar_tick(tick: Tick) -> None

Pré-condições:
  - tick é graduado de `core.dominio.mercado.Tick` (não duck-typing de `.sym`)
  - campos: ts, symbol, time_msc, bid, ask, last, volume, lado, t_recv_ns,
            t_ponte_ns, t_commit_ns, rtt_ponte_ns, flags_tick

Pós-condições (observáveis):
  - grava 1 linha em tick com (ts, symbol, time_msc, bid, ask, last, volume,
    lado_inferido=lado, versao, t_recv_ns, t_ponte_ns, t_commit_ns,
    rtt_ponte_ns, flags_tick)
  - idempotência: reenvio do mesmo (symbol, time_msc, t_recv_ns, ts) no
    mesmo lote é deduplicado (_sem_repetidos); o índice único é a barreira
  - conflito: se a chave natural existir com ts divergente → deve falhar
    (não pode sobrescrever silenciosamente)
  - símbolo: usa tick.symbol; NÃO aceitar atributo .sym como contrato
    (o wrapper é o que mascara a diferença)
  - t_recv_ns é monotônico local: não pode ser usado como ordenador entre
    reinícios/processos (ver Fase 2)
```

## 3. Teste de contrato (falsificável)

| Caso | Entrada | Assertiva |
|---|---|---|
| C1 Tipo direto | `Tick` real (sem `_TickParaGravador`) direto em `gravar_tick` | deve gravar (hoje: `AttributeError` em `tk.sym` no `Gravador`) — **documentar como falha de contrato esperada** |
| C2 Caminho atual | `GravadorPostgres.gravar_tick(Tick)` via adapter | linha emitida com `symbol` preenchido a partir de `Tick.symbol` |
| C3 Idempotência | mesmo `Tick` 2× no mesmo lote | 1 linha; `_sem_repetidos` usa `(symbol, time_msc, t_recv_ns)` |
| C4 Chave natural divergente | `tick_natural_uidx` do SQL (3 cols) vs `banco.py` (4 cols) | verificar qual DDL está ativo; asserir sua política |
| C5 `book_delta_v2` | tentar escrever delta | não há API produtora — **gap declarado** |
| C6 `None`/campo ausente | `tick` com `volume=None` | não converter `None` em 0 silenciosamente (P-QCONS) |

## 4. Veredito da frente
| Critério | Status |
|---|---|
| Contrato `gravar_tick(Tick)` sem wrapper documentado | OK — wrapper identificado (`postgres.py:48-70`) |
| Idempotência (chave real) | OK — `banco.py:386`, índice `banco.py:146-147`; divergência de 3 vs 4 colunas declarada |
| `.symbol` vs `.sym` | OK |
| `book_delta_v2` | OK — schema existe (`01-schema.sql:54`), nunca escrito |
| Repro de falha de persistência comprovada | **NÃO** (é fragilidade de contrato, como o v3 registra) |
| Produção intocada | OK |
