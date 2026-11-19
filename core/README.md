# core — coletor, estratégia e WebSocket do WIN Book Lab

Um processo Python que fala RPyC com o MT5, mantém o book na memória, roda a
estratégia A9 **no mesmo processo** e publica o estado por WebSocket. O
Postgres grava em lote, por último, e não está no caminho da decisão.

```
MT5 --RPyC--> ColetarSnapshot --> EstadoDeMercado + SessaoA9 --> WebSocket :8765 --> Electron
                                          |                 |
                                          |                 +--> DecidirEntrada (real) --> ordem
                                          +--> Gravador (lote de 1 s) --> Postgres
```

As camadas estão descritas em **`AGENTS.md` (raiz do repo)**; aqui é o serviço.
`dominio/` (regra) · `portas/` (interfaces) · `aplicacao/` (casos de uso) ·
`adaptadores/` (MT5, Postgres, WS) · `infra/` (config + wiring).

**A regra que define o desenho:** a estratégia lê a memória, nunca o banco. No
desenho antigo (`win-book-lab`) o `estrategia.js` fazia `SELECT` no Postgres a
cada 1 s e a decisão herdava a latência do banco. Aqui, medido: leitura do mid
da memória leva **~0,3 µs**; um round trip ao Postgres local custa de 0,3 a 2 ms
e sobe para dezenas ou centenas de ms quando o banco está sob carga.

---

## Rodando no Docker (produção)

O `core` é um serviço do `docker-compose.yml` da raiz. Ele depende do serviço
`mt5` (a ponte RPyC) e do `db`.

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
| `DATABASE_URL` | — | DSN completo; tem precedência sobre `DSN` |
| `DSN` | `postgresql://postgres:senha@db:5432/mercado` | DSN que o compose monta |
| `WBL_WS_PORT_CONTAINER` | `8765` | porta de escuta **dentro** do container |
| `WBL_WS_HOST` | `0.0.0.0` | bind do WebSocket (precisa ser 0.0.0.0 para o mapeamento de porta funcionar) |
| `WBL_SIMBOLO` | `WINZ26` | contrato |
| `WBL_PASSO_S` | `0.1` | período do ciclo de decisão |
| `MT5_ALLOW_TRADING` | `0` | **trava de capacidade**: sem `1`, nenhuma ordem sai |
| `MT5_CLIENT` | `rpyc` | `mt5linux` só se quiser o wrapper (ver nota abaixo) |
| `LOG_LEVEL` | `INFO` | `DEBUG`/`INFO`/`WARNING` |

O WebSocket dentro do container escuta em `0.0.0.0:8765`; no host o app conecta
em `ws://127.0.0.1:${WBL_WS_PORT:-8765}`.

---

## Rodando fora do Docker (desenvolvimento)

Precisa de um MT5 acessível por RPyC e de um Postgres. Com o MT5 do host (Wine)
e a ponte em `127.0.0.1:18812`:

```bash
cd core
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# Caminho 1: com a ponte real do host
MT5_HOST=127.0.0.1 MT5_PORT=18812 \
DATABASE_URL=postgresql://postgres:mercado_local@127.0.0.1:5434/mercado \
python main.py
```

### Sem MT5 nenhum (ponte falsa)

Os testes trazem uma ponte RPyC falsa que expõe a mesma API
(`initialize`, `market_book_add`, `market_book_get`, `symbol_info_tick`) e um
preço que anda. Ela prova todo o código do core — serialização RPyC, as duas
threads, o estado, a estratégia, o WebSocket e a escrita no banco — sem
Windows, Wine ou MT5:

```bash
cd core
python tests/ponte_standalone.py 18814 &      # ponte falsa em 127.0.0.1:18814

MT5_HOST=127.0.0.1 MT5_PORT=18814 WBL_WS_PORT_CONTAINER=8766 \
DATABASE_URL=postgresql://postgres:mercado_local@127.0.0.1:5434/mercado \
python main.py
```

Cliente mínimo para ver o estado:

```python
import asyncio, json, websockets
async def main():
    async with websockets.connect("ws://127.0.0.1:8766") as ws:
        await ws.send(json.dumps({"cmd": "ligar", "modo": "paper"}))
        print(json.loads(await ws.recv()))
asyncio.run(main())
```

---

## Testes

```bash
cd core
python -m pytest tests -q     # 103 passam; os da ponte real pulam sem MT5
```

| arquivo | o que cobre | precisa de |
|---|---|---|
| `test_estrategia.py` | zigzag, zonas, percentis, decisão, modo real/paper | nada |
| `test_paridade_js.py` | **paridade com `estrategia.js`** sobre o dia real | `node` |
| `test_pipeline.py` | coletor → estratégia → WS → banco, com ponte falsa | — (banco opcional) |
| `test_integracao.py` | ponte RPyC **real** e Postgres real | MT5 aberto |
| `test_arquitetura.py` | regra de dependência entre camadas (AST) | nada |
| `test_aplicacao.py` | **um teste por caso de uso**, com dublês das portas | nada |
| `test_boot.py` | `main.py` sobe de verdade e serve o WS **com o banco fora** | nada |
| `test_shutdown.py` | SIGTERM encerra limpo (drain não pode virar laço) | nada |

Com banco, exporte o DSN para os testes de persistência não pularem:

```bash
DATABASE_URL=postgresql://postgres:mercado_local@127.0.0.1:5434/mercado \
python -m pytest tests -q
```

---

## O que foi portado e o que mudou

### Porte fiel

`zigzag`, `zonasDe`, `pct`, `procuraEntrada`, `gerencia` vêm de
`win-book-lab/app/lib/estrategia.js`. A paridade é verificada por teste
executando o **JS original** e comparando com o Python sobre os 83.114 mids do
dia 18/11/2026: mesmas pernadas, mesmas zonas, mesmos percentis.

Parâmetros (de `win-estrategia/docs/04-HIPOTESES.md` A9, "não tocar por 5
sessões"): `FILTRO_ZIG=50`, alvo p60, stop p30, `CUSTO=7,5`, `CAMPO=10`.

### Defeitos do original preservados de propósito

Três comportamentos do JS parecem bug. Foram **medidos** e mantidos, porque o
A9 validado nas duas sessões rodou com eles — mudar agora invalida o histórico:

1. **`zigzag()` perde pernadas.** `tend=0` satisfaz `>= 0` e `<= 0`, então o
   ramo de baixa rebaixa `ext` em toda barra de alta. Numa serra perfeita de
   100 pts ele produz **zero** pernadas. Nos dados reais: 245 pernadas contra
   339 de um zigzag de direção explícita (−28%) — mas p60/p30/mediana
   **idênticos** (100/70/90). Como o A9 só usa percentis, a decisão não muda.
2. **`zonasDe()` não tem limite superior de largura**, mas exige contiguidade
   (gap ≤ 2 ticks). Acúmulos separados por 495 pts viram clusters distintos e
   ambos são descartados por largura < 2 ticks.
3. **Zona mais estreita que `2*CAMPO`** faz o mid estar "na borda" dos dois
   lados; a ordem do `if/else` decide a direção. Verificado no JS: retorna −1
   para o mesmo input.

### Correção necessária no porte

`Math.round(x/5)*5` do JS é **half-up**; `round()` do Python é *banker's*
(`round(2.5)=2`). No WIN o spread é ímpar, então **97,1% dos mids terminam em
`.5`** (80.708 de 83.114). Com `round()` do Python, 2 das 5 zonas do dia
sumiam. `arredonda_tick()` reproduz o `Math.round`.

### O que o desenho antigo fazia e aqui é diferente

| antigo (`estrategia.js`) | agora |
|---|---|
| `SELECT` de mid a cada 1 s | leitura da memória a cada snapshot (~10 Hz) |
| `SELECT` de agressão a cada 1 s | deque em memória, janela de 30 s |
| aquecimento: `SELECT` de 120k snaps | um `SELECT` no start, **fora** do loop |
| uma conexão RPyC | duas (book e tick), como o coletor v5 |
| coletor morria mudo quando a ponte caía | reconexão com backoff exponencial e `vivo()` por chamada real |

---

## Contrato do WebSocket

Push a cada 100 ms. O formato espelha `app/renderer/nucleo/contrato.js` — se
mudar aqui, aquele arquivo quebra.

```json
{"tipo": "estado", "dados": {
  "ts": 1763485000.123,          // SEGUNDOS (contrato.js descarta sem ts)
  "mid": 172014.0, "bid": 172009, "ask": 172019, "spread": 10,
  "ladder": [[2, 172009, 57], [2, 172004, 64], ..., [1, 172019, 43], ...],
  "zonas": [[168670, 168680], [168760, 168800]],
  "pernadas": 247,               // CONTAGEM, não lista
  "alvo": 100, "stop": 70, "sigma": 827.9,
  "posicao": null,               // ou {entrada, direcao, alvoPreco, stopPreco}
  "trades": [], "stats": {"n": 0, "total": 0, "mediana": null, "acerto": null},
  "ativo": true, "modo": "paper",
  "agressao": [71, 87],          // [compra, venda] nos últimos 30 s
  "coleta": {"n_snap": 175, "lat_med": 9.4, "lat_p95": 25.5},
  "arquivo": {"buffer": 15, "gravados": {"book": 740, "tick": 336}}
}}
```

`ladder` sai **bid primeiro (melhor → pior), depois ask (melhor → pior)**.
Lado `2` = bid, lado `1` = ask — convenção do MT5, e a ordem crua vem invertida
(pior preço primeiro), por isso o coletor ordena.

Comandos aceitos:

```json
{"cmd": "ligar", "modo": "paper"}
{"cmd": "ligar", "modo": "real", "confirmacao": "CONFIRMO"}
{"cmd": "parar"}
{"cmd": "ping"}
```

Resposta: `{"tipo":"ack","cmd":...,"ok":true|false,"msg":...}`.

`ligar` e `parar` são a **operação inteira**, não só a regra:

- `ligar` abre as duas conexões RPyC com o MT5, sobe as threads de leitura
  (book e tick), semeia o dia com o histórico do banco quando ainda não há
  dia em memória e só então autoriza a regra. O **ack vem depois**: "ligado"
  no ack, ou o motivo de não ter ligado (`"ponte fora: ..."`).
- `parar` fecha as duas conexões e as threads. Idempotente.

O push carrega o estado da operação: `ponte` (`desligada|ligando|ligada`),
`ponte_erro` (motivo quando a ponte não subiu) e `ativo`. O app só mostra
"ligado" quando `ponte=ligada` **e** `ativo=true`. Se o MT5 cair com o botão
ligado, o core percebe (o book para de chegar), fecha a ponte e religa sozinho
quando o dado volta; um `parar` do operador não é desfeito por nada disso.

No boot, o core liga a ponta sozinho em `WBL_BOOT_MODO` (padrão `paper`). Com
`real`, só liga de verdade se `MT5_ALLOW_TRADING=1`; sem ela avisa e usa
paper.

### Dois cadeados para ordem real

1. **`modo: "real"` exige `confirmacao == "CONFIRMO"`**, validado **no
   servidor** (`servidor_ws.valida_modo`). O app não decide isso.
2. **`MT5_ALLOW_TRADING=1`** precisa estar no ambiente. Sem ela,
   `ClienteMT5.envia_ordem` recusa com `ErroPonte`.

O padrão é `paper`: o motor só registra o trade e calcula o P&L. Uma ordem
enviada não volta.

---

## Banco

Lote a cada 1 s ou 500 linhas, com `execute_values` e um `commit` por lote.
Fora do caminho crítico: se o banco cair, o sinal continua e o buffer tem teto
(200 mil linhas); o excedente é descartado com registro em log.

Duas políticas diferentes, de propósito:

- **arquivo** (`book`, `tick`, `book_seg`): perder amostra é aceitável →
  descarta a **mais antiga** quando o buffer enche.
- **decisão** (`trade`): perder linha de ordem executada não é aceitável →
  sem teto, e falha de escrita é reportada como erro.

Tabelas: `book` (10 linhas por snapshot), `tick`, `book_seg` (agregado por
segundo), `trade` (round trip: linha só na saída). O schema idempotente está em
`sql/01-schema.sql` (montado no initdb do compose) e o core também aplica um
DDL de segurança ao conectar — comando a comando, em savepoints, porque o
`mercado-db` local guarda `book`/`tick` como hypertables do TimescaleDB e um
`CREATE INDEX` que falha abortaria a transação inteira.

> `book_seg` tem nome próprio porque `book_1s` já existe no banco de pesquisa
> como **view** do projeto antigo (`segundo`, `melhor_bid`, `vol_bid`...).
> Escrever nela é impossível.

---

## Nota sobre `mt5linux`

`mt5linux.MetaTrader5(host=, port=)` **não é um cliente RPyC**: o `__init__`
instancia um `ContainerManager` que procura um container publicando aquela
porta e, se não achar, **baixa a imagem `lprett/mt5linux` e cria um container
novo**. Medido em 18/11/2026: 66 s, ~4 GB de pull, um container `mt5linux-18813`
criado e a porta 8080 tomada do firecrawl. Num compose onde o MT5 já é serviço,
isso inventa um segundo terminal vazio.

Por isso o transporte padrão é `rpyc.classic` direto — a mesma API do módulo
remoto, sem gerenciar container. `MT5_CLIENT=mt5linux` continua disponível.
