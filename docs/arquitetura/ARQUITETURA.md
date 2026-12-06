# ARQUITETURA — fluxo de dados do WIN Book Lab

Sinal **no instante em que o dado chega**; gravar depois, fora do caminho crítico.
Descreve o código real; planejado em `DECISOES.md`.

## 0. Deployment real

| serviço | imagem / build | host | papel |
|---|---|---|---|
| `mt5` | `gmag11/metatrader5_vnc`, **perfil `mt5`** | 3000, 8001 | terminal MT5 em container. **Não sobe por padrão.** |
| `core` | `./core` (`python:3.12-slim`), **`network_mode: host`** | 8765 (`127.0.0.1`) | coletor + estado + A9 + WS + gravador |
| `db` | `timescale/timescaledb:latest-pg16` | 5435 (`127.0.0.1`) | arquivo morto |
| `app` | **fora do compose** | — | Electron no host, `ws://127.0.0.1:8765` |

**Fonte em uso:** ponte RPyC no **host (Wine)**, `MT5_HOST=127.0.0.1`
`MT5_PORT=18812`; `core` em host mode alcança o loopback (medido 35 ms). O
container `mt5` (8001) é opção; `172.25.0.1:18813` **não responde mais**. Em host
mode o DNS `db` não resolve: Postgres via `DSN` em `127.0.0.1:5435`. O `core`
roda `user: 1000:1000` e **não monta `docker.sock`**.

## 1. O banco não é barramento

Desenho antigo: `INSERT` no coletor + `SELECT` no app a cada 1 s — decisão
dependia de query. Salvar é a **última** etapa; banco fora não derruba o sinal
(`depends_on: service_started`) e `t_recv_ns` torna a auditoria fiel.
**Memória é a fonte de verdade na sessão; o banco é o registro dela.**

## 2. Dentro do `core` — hexagonal, 1 processo

`core/python/winbookcore/`, 5 camadas; dependência aponta para dentro.
`portas/` (Protocol): FonteDeMercado, RepositorioDeBook, RepositorioDeTrades,
ExecutorDeOrdem, PublicadorDeEstado, LeitorDeHistorico. `dominio/` é puro (sem
I/O): mercado, lado, a9 (+a9_incremental), perfil_volume, microestrutura, risco,
execucao, correlacao, cursor_fita, parametros. `aplicacao/` são os casos de uso
(coletar_snapshot, decidir_entrada, sessao, ligar_ponta, publicar_estado,
tratar_comando, guardiao_risco, emergencia). `adaptadores/`: mt5 (FonteMT5),
coletor (2 threads), postgres (Gravador/LeitorPostgres), historico, websocket.
`infra/`: config (Pydantic), wiring (único que conhece MT5+PG+WS), watchdog,
diario_intencoes, revisao_intencoes.

```
 FonteMT5 (book) ─┐
 FonteMT5 (tick) ─┴─> ColetarSnapshot ─> EstadoDeMercado + SessaoA9
                     ├─> DecidirEntrada ─(real)→ ExecutorMT5
                     ├─> LigarPonta / TratarComando
                     ├─> PublicadorWS (montar_estado) :8765
                     └─> GravadorPostgres (lote 0,1 s)
```

`main.py` só orquestra; a montagem é `infra/wiring.py`. **Duas threads, duas
conexões:** RPyC serializa request/response, então `FonteMT5` não é thread-safe —
uma instância por thread. Dependência: `core -> mt5 (RPyC)` · `core -> db (lote)` ·
`app -> core (WS)`; o `app` nunca importa `pg`.

## 3. Contrato com o app

`montar_estado()` devolve dict puro (sem I/O): `ts, mid, bid, ask, spread, ladder,
zonas, pernadas, alvo, stop, posicao, trades, stats, sigma, ponte, ativo, modo,
agressao, volAgressivo, volPorSegundo, coleta, arquivo, motor, microestrutura,
risco, idade_dado`. Chave ausente é `None`, **nunca omitida**.

- `agressao` = **contagem** de negócios (o que a regra usa); `volAgressivo` =
  **volume** (o que o bookmap desenha). Unidades diferentes.
- `microestrutura` = retrato O(1): Volume Profile (sessão + D−1), Delta,
  Microprice, Book Skew, OFI, absorção/exaustão.
- `motor.ciclo_p50/p95/p99` — a cauda importa. WS exige `WBL_WS_TOKEN` para
  origem `file://`/`null`.

## 4. Latência e gravação

| salto | típico | origem |
|---|---|---|
| MT5 -> ponte (`market_book_get`) | 6–48 ms | `[MEDIDO]` |
| MT5 -> ponte (`symbol_info_tick`) | 6–41 ms | `[MEDIDO]` |
| polling do book (~8 snap/s) | ~118 ms/snapshot | `[MEDIDO]` |
| estado + delta + A9 incremental | < 1 ms | `[MEDIDO]` |
| core -> Electron (WS localhost) | 1–3 ms | `[ESTIMADO]` |
| gravação Postgres | off-path, lote 0,1 s | — |

O gargalo é a ponte. Meta: **p99 estável**, não média baixa. O A9 era O(dia) por
mid (~156 ms em 150 mil mids); `a9_incremental` o torna O(1), bit-idêntico.

Gravador: buffer com teto, descarta o **mais antigo** (O(1)) sem bloquear o
produtor. **Duas políticas opostas:** `RepositorioDeBook` descarta (arquivo);
`RepositorioDeTrades` **nunca** (ordem executada). DDL em `SAVEPOINT`; SIGTERM faz drain.

## 5. A9 no mesmo processo

Módulo do `core`, não serviço — sem salto rede+serialização. `dominio/a9.py` é
**puro**: `pct` (interpolação linear, igual ao JS), `zigzag`, `arredonda_tick`
(half-up, não banker's), `zonas_de`, `decisao_entrada`, com paridade em
`core/tests/test_paridade_js.py`. Janela, posição e envio vivem em `aplicacao/`.
Parâmetros em `dominio/parametros.py`, **não** configuráveis por ambiente.

## 6. Variáveis

| variável | default | uso |
|---|---|---|
| `MT5_HOST` / `MT5_PORT` | `127.0.0.1` / `18812` | ponte RPyC (Wine) |
| `MT5_USER` / `MT5_PASSWORD` | — | VNC, **não** corretora |
| `DB_PASSWORD` / `DB_NAME` | — / `mercado` | Postgres |
| `WBL_DB_PORT` | 5435 | host (5434 é de outro container) |
| `WBL_WS_HOST` | `127.0.0.1` | bind do WS — **só loopback** |
| `WBL_WS_PORT` | 8765 | `WBL_WS_PORT_CONTAINER` no código |
| `WBL_WS_TOKEN` | — | handshake `file://` |
| `WBL_BOOT_MODO` / `MT5_ALLOW_TRADING` | `paper` / 0 | `real` exige trading=1 |
| `VNC_PORT` / `LOG_LEVEL` | 3000 / INFO | — |

Conflitos medidos (18/11/2026): 5434 `mercado-db`, 8765 `whatsapp-bridge`, 3000 node.
Healthcheck lê o **estado publicado** (`WBL_HEALTH_IDADE_MAX_S`=10 s), não só socket.

## 7. Aberto

- Imagem MT5 não fixada por digest.
- `network_mode: host` exigido pela ponte no loopback; container `mt5` removeria
  o caso especial de rede/DSN.
- Hypertables de 1 dia (`tick, book, book_delta_v2, book_seg, trade, zona,
  instrumentacao`); índice em hypertable pode abortar — SAVEPOINT. Uma posição por
  vez (A9); multi-contrato/rolagem não tratados.
