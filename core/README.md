# core — coletor, estratégia e WebSocket do WIN Book Lab

Um processo Python que fala RPyC com o MT5, mantém o book na memória, roda a estratégia A9 **no mesmo processo** e publica o estado por WebSocket. O Postgres grava em lote, por último, e não está no caminho da decisão.

```
MT5 --RPyC--> ColetarSnapshot --> EstadoDeMercado + SessaoA9 --> WebSocket :8765 --> Electron
                                          |                 +--> DecidirEntrada (real) --> ordem
                                          +--> Gravador (lote de 1 s) --> Postgres
```

As camadas estão em **`AGENTS.md`** (raiz do repo). Aqui: `dominio/` · `portas/` · `aplicacao/` · `adaptadores/` · `infra/`, cada uma com README próprio; na raiz do pacote ainda mora o código original (`banco.py`, `servidor_ws.py`, `mt5_cliente.py`, `politica_ws.py`, `cliente_ws.py`) que os adaptadores vestem (`AGENTS.md` §7).

**A regra que define o desenho:** a estratégia lê a memória, nunca o banco. Medido: mid da memória em **~0,3 µs**; round trip ao Postgres local, 0,3–2 ms (dezenas/centenas sob carga). O `estrategia.js` antigo fazia `SELECT` a cada 1 s.

## Rodando no Docker

O `core` é um serviço do `docker-compose.yml` da raiz (depende de `mt5` e `db`).

```bash
cd ..                      # raiz do repo
cp .env.example .env       # preencher DB_PASSWORD e MT5_PASSWORD
docker compose up -d       # sobe mt5 -> core -> db
docker compose logs -f core
```

Variáveis lidas pelo core (todas têm default):

| variável | default | para que serve |
|---|---|---|
| `MT5_HOST` | `mt5` | host da ponte RPyC (nome do serviço no compose) |
| `MT5_PORT` | `8001` | porta da ponte |
| `DSN` | — | DSN do Postgres montado pelo compose; `infra/config.py` lê **só** `DSN` |
| `WBL_WS_PORT_CONTAINER` | `8765` | porta em que o WS escuta no container |
| `WBL_WS_HOST` | `127.0.0.1` | bind do WS; o compose injeta `0.0.0.0` |
| `WBL_SIMBOLO` | `WINZ26` | contrato |
| `WBL_BOOT_MODO` | `paper` | modo ao subir; `real` só com a palavra exata |
| `WBL_WS_TOKEN` | vazio | token do handshake (`politica_ws.py`) |
| `MT5_CLIENT` | `rpyc` | `mt5linux` só se quiser o wrapper |
| `LOG_LEVEL` | `INFO` | `DEBUG`/`INFO`/`WARNING` |

No host o app conecta em `ws://127.0.0.1:${WBL_WS_PORT:-8765}`.

## Rodando fora do Docker

Precisa de um MT5 acessível por RPyC e de um Postgres (ex.: MT5 do host via Wine na ponte `127.0.0.1:18812`):

```bash
cd core
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt   # -dev traz as 4 libs de teste

# Caminho 1: com a ponte real do host
MT5_HOST=127.0.0.1 MT5_PORT=18812 \
DSN="host=127.0.0.1 port=5435 dbname=mercado user=postgres" \
python main.py
```

### Sem MT5 nenhum (ponte falsa)

Os testes trazem uma ponte RPyC falsa (mesma API, preço andando) que prova todo o core — RPyC, as duas threads, estado, estratégia, WS e escrita no banco — sem Windows, Wine ou MT5:

```bash
cd core
python tests/ponte_standalone.py 18814 &      # ponte falsa em 127.0.0.1:18814

MT5_HOST=127.0.0.1 MT5_PORT=18814 WBL_WS_PORT_CONTAINER=8766 \
DSN="host=127.0.0.1 port=5435 dbname=mercado user=postgres" \
python main.py
```

Cliente mínimo para ver o estado: `websockets.connect("ws://127.0.0.1:8766")`, `send({"cmd":"ligar","modo":"paper"})`, `recv()`.

## Testes

```bash
cd core
python -m pytest tests -q     # os de ponte real pulam sem MT5
```

Mapa dos testes e onde botar teste novo: `AGENTS.md` §4. Com banco, exporte `DSN=...`.

## O que foi portado

`zigzag`, `zonasDe`, `pct`, `procuraEntrada`, `gerencia` vêm de `win-book-lab/app/lib/estrategia.js`. `test_paridade_js.py` foi escrito para rodar o **JS original** contra o Python sobre os 83.114 mids de 18/11, **mas ele NÃO roda neste checkout**: `node` e `estrategia.js` estão ausentes, e os 3 testes ficam SKIPPED. A paridade, portanto, **não está provada aqui** — a afirmação anterior de que ela roda era falsa. O JS existe em `docs/legado/referencia/win-book-lab/app-lib/estrategia.js` para quem quiser restaurar a prova. Parâmetros (A9): `FILTRO_ZIG=50`, alvo p60, stop p30, `CUSTO=10,06` (spread 5,00 + emol 2,56 + corretagem 2,50 + slippage 0,00), `CAMPO=10`. O `7,5` citado no histórico de resultados é o valor vigente à época daquelas medições — não o custo de hoje.

**Zigzag — corrigido, não é defeito preservado.** O JS tinha `tend=0` (satisfaz `>= 0` e `<= 0`), que rebaixava `ext` em toda barra de alta: **246** pernadas em 18/11 contra **340** com direção explícita. Corrigido no porte (`tend = 1`); p60/p30/mediana idênticos (100/70/90), porque o A9 só usa percentis. `test_referencia_a9.py` trava 340 — resultado medido antes disso (`docs/legado/`) não é o A9 atual.

**Arredondamento:** `Math.round(x/5)*5` do JS é **half-up**; `round()` do Python é *banker's* (`round(2.5)=2`). No WIN **97,1% dos mids terminam em `.5`**, daí `arredonda_tick()`.

**Sem consulta por ciclo:** antes, `SELECT` a cada 1 s e 120k snaps de aquecimento; agora memória (~10 Hz), deque de 30 s e um `SELECT` no start. `zonas_de()` sem teto de largura, mas exigindo contiguidade (gap ≤ 2 ticks).

## Contrato do WebSocket

Push a cada 100 ms. Espelha `app/src/nucleo/contrato.ts` e o legado `app/renderer/nucleo/contrato.js` — mudar aqui quebra os dois.

```json
{"tipo": "estado", "dados": {
  "ts": 1763485000.123,          // SEGUNDOS (app descarta sem ts)
  "mid": 172014.0, "bid": 172009, "ask": 172019, "spread": 10,
  "ladder": [[2, 172009, 57], ..., [1, 172019, 43], ...],       // bid primeiro
  "zonas": [[168670, 168680]], "pernadas": 247,                 // CONTAGEM
  "alvo": 100, "stop": 70, "sigma": 827.9, "posicao": null, "trades": [],
  "stats": {"n": 0, "total": 0, "mediana": null, "acerto": null},
  "ativo": true, "modo": "paper", "ponte": "ligada", "ponte_erro": null,
  "agressao": [71, 87],                                         // [compra, venda] 30 s
  "coleta": {"n_snap": 175, "lat_med": 9.4, "lat_p95": 25.5},
  "arquivo": {"buffer": 15, "gravados": {"book": 740, "tick": 336}}
}}
```

`ladder` sai **bid primeiro (melhor → pior), depois ask**. Lado `2` = bid, lado `1` = ask (convenção MT5); a ordem crua vem invertida, por isso o coletor ordena.

Comandos aceitos:

```json
{"cmd": "ligar", "modo": "paper"}
{"cmd": "ligar", "modo": "real", "confirmacao": "CONFIRMO"}
{"cmd": "parar"}
{"cmd": "ping"}
```

Resposta: `{"tipo":"ack","cmd":...,"ok":true|false,"msg":...}`.

`ligar` e `parar` são a **operação inteira**, não só a regra: `ligar` abre as duas conexões RPyC, sobe as threads (book e tick), semeia o dia com o histórico do banco se não houver dia em memória e só então autoriza a regra — o **ack vem depois** ("ligado" ou `"ponte fora: ..."`); `parar` fecha as duas e é idempotente.

O push carrega `ponte` (`desligada|ligando|ligada`), `ponte_erro` e `ativo`; o app só mostra "ligado" com `ponte=ligada` **e** `ativo=true`. Se o MT5 cair com o botão ligado, o core religa sozinho quando o dado volta; um `parar` do operador não é desfeito.

### Dois cadeados para ordem real

1. **`modo: "real"` exige `confirmacao == "CONFIRMO"`**, validado **no servidor** (`servidor_ws.valida_modo`). O app não decide isso.
2. **`MT5_ALLOW_TRADING=1`** (default `0`, **trava de capacidade**: sem ela, `ClienteMT5.envia_ordem` recusa com `ErroPonte`).

No boot o core liga sozinho em `WBL_BOOT_MODO` (`paper`; `real` só com `MT5_ALLOW_TRADING=1`). `paper` só registra o trade e calcula o P&L.

## Banco

Lote a cada 0,1 s ou 500 linhas, `COPY FROM STDIN` e um `commit` por lote (psycopg 3; `executemany` mediu 8,4x mais lento — ver `requirements.txt`). Se o banco cair, o sinal continua; o buffer tem teto de 200 mil linhas e o excedente é descartado com log.

Duas políticas, de propósito:

- **arquivo** (`book`, `tick`, `book_seg`): perder amostra é aceitável → descarta a **mais antiga** quando o buffer enche.
- **decisão** (`trade`): perder ordem executada não → sem teto, e falha de escrita é erro.

Tabelas (`sql/01-schema.sql`; `banco.py` reaplica DDL em savepoints): `book` (10 linhas por snapshot), `tick`, `book_seg` (agregado por segundo), `trade` (linha só na saída), `book_delta_v2`, `zona`, `instrumentacao`. `book_seg` tem nome próprio porque `book_1s` já é **view** no banco antigo.

## Nota sobre `mt5linux`

`mt5linux.MetaTrader5(host=, port=)` **não é um cliente RPyC**: o `__init__` instancia um `ContainerManager` que procura container naquela porta e, se não achar, **baixa a imagem `lprett/mt5linux` e cria outro** (~4 GB; num compose onde o MT5 já é serviço isso inventa um segundo terminal vazio). Por isso o transporte é `rpyc.classic` direto; `MT5_CLIENT=mt5linux` continua disponível.
