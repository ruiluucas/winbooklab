# ARQUITETURA — fluxo de dados do WIN Book Lab

Objetivo do sistema: transformar book e fita do WIN em sinal **no mesmo instante
em que o dado chega**, e guardar tudo depois, fora do caminho crítico.

Tudo roda em Docker Compose, exceto o app Electron (precisa de display nativo).

---

## 0. Visão de deployment

```
┌─────────────────────────── docker compose ───────────────────────────┐
│                                                                      │
│  ┌───────────────┐   RPyC    ┌───────────────────────────┐           │
│  │   [mt5]       │◄─────────►│        [core]             │           │
│  │ MT5 + Wine    │  :8001    │  coletor + estado book    │           │
│  │ + Xvfb +      │           │  + estrategia (memória)   │           │
│  │ KasmVNC       │           │  + WebSocket + gravador   │           │
│  │               │           └──────┬──────────────┬─────┘           │
│  │ :3000 VNC     │                  │ lote         │ :8765           │
│  │ (navegador)   │                  ▼              │                 │
│  └───────────────┘          ┌───────────────┐      │                 │
│                             │    [db]       │      │                 │
│                             │ TimescaleDB   │      │                 │
│                             │ :5432 interno │      │                 │
│                             │ ARQUIVO MORTO │      │                 │
│                             └───────────────┘      │                 │
└────────────────────────────────────────────────────┼─────────────────┘
                                                     │ ws://127.0.0.1:8765
                                                     ▼
                                            ┌──────────────────┐
                                            │  [host] Electron │
                                            │  bookmap/candles │
                                            └──────────────────┘
```

| serviço | imagem | portas no host | papel |
|---|---|---|---|
| `mt5` | `gmag11/metatrader5_vnc` | 3000 (VNC), 8001 (RPyC) | terminal MT5 completo em container |
| `core` | build `./core` (`python:3.12-slim`) | 8765 (`WBL_WS_PORT`) | coletor + estratégia + WebSocket + gravador |
| `db` | `timescale/timescaledb:latest-pg16` | 5434 (`WBL_DB_PORT`) | arquivo morto |
| `app` | **não está no compose** | — | Electron no host, consome o WebSocket |

Comandos: `./scripts/start.sh` (`docker compose up -d` + espera healthcheck +
abre o app) e `./scripts/stop.sh` (`docker compose down`, volumes preservados).

---

## 1. O que estava errado

Arquitetura anterior (três repositórios, MT5 no Wine do host):

```
MT5 ──RPyC──> coletor v5 ──INSERT──> TimescaleDB ──SELECT──> app/lib/estrategia.js ──> tela
```

Três consequências medidas/observadas:

1. **O banco virou barramento.** O `estrategia.js` fazia `SELECT` no Postgres a
   cada 1 s (`passo()`), mais um `SELECT` de aquecimento de 120 000 snaps na
   largada. A decisão dependia de uma query, não de um dado em memória.
2. **O sinal herdava o estado do Postgres.** Banco lento, `vacuum`, lock de
   escrita do coletor — tudo isso virava atraso de decisão. O comentário no
   topo do `estrategia.js` admite a escolha: *"Ler do banco evita uma segunda
   conexão RPyC concorrente"*. O motivo era técnico, o custo era de arquitetura.
3. **Duas verdades sobre o mesmo dado.** O coletor escrevia e o app lia depois;
   qualquer descompasso entre eles aparecia como comportamento estranho da
   estratégia, não como bug de infraestrutura.

Salvar no banco precisa ser a **última** etapa, não a primeira.

---

## 2. Arquitetura alvo (dentro do container `core`)

```
 core (1 processo Python)
 ┌────────────────────────────────────────────────────────────────────┐
 │  ┌──────────┐   ┌──────────────┐   ┌──────────┐   ┌────────────┐   │
 │  │ cliente  │──>│ estado book  │──>│estrategia│──>│ difusor WS │───┼──> Electron
 │  │  RPyC    │   │  em memória  │   │  (A9)    │   │   :8765    │   │
 │  │ 2 conex. │   │ snapshot+Δ   │   │ mesmo    │   └────────────┘   │
 │  └────┬─────┘   └──────┬───────┘   │ processo │                    │
 │       │                │           └────┬─────┘                    │
 │       │                └────────────────┼────────────────┐         │
 │       │                                 ▼                ▼         │
 │       │                          ┌────────────┐   ┌───────────┐    │
 │       │                          │  sinais /  │   │ gravador  │    │
 │       │                          │  posição   │   │  em lote  │    │
 │       │                          └────────────┘   └─────┬─────┘    │
 └───────┼──────────────────────────────────────────────────┼──────────┘
         │ RPyC :8001                                       │ COPY/INSERT
         ▼                                                  ▼  (a cada 1-10 s)
    [container mt5]                                  [container db]
```

### Fronteiras

| componente | responsabilidade | não faz |
|---|---|---|
| `mt5` (container) | terminal MT5 + ponte RPyC | não interpreta dado, não decide |
| `core/` | mantém book/tick em memória, calcula delta, roda a estratégia, difunde estado | não abre janela |
| `core/` (gravador) | junta linhas e grava em lote | nunca bloqueia o caminho do sinal |
| `app/` | desenha (bookmap, candles, posição) | **não conecta no banco**, não decide entrada |
| `db` | arquivo morto: backtest, auditoria, replay | não está no caminho de decisão |

Regra de dependência, em uma linha:

```
core -> mt5 (RPyC)        core -> db (lote)        app -> core (WebSocket)
```

Nada aponta de volta. O `app` nunca importa `pg`.

---

## 3. Por que o MT5 em container

O MT5 no host (Lutris/Proton) era a fonte mais instável do sistema, e o
`mt5-bridge/start_server.sh` é a prova documentada disso:

| problema com o MT5 no host | o que acontecia | como o container resolve |
|---|---|---|
| `PROTONPATH` muda quando o Lutris/umu atualiza (11-7 → 11-9, medido 15/10/2026) | script quebrava em silêncio, apontava para o terminal errado | Wine fixo dentro da imagem; nada depende do runner do host |
| duas instalações possíveis (wine-ge do Lutris vs umu/Proton) | tinha que *derivar* o binário do `/proc/<pid>/exe` | um único prefixo, sempre o mesmo caminho |
| `WINESERVERSOCKET` exportado | `wine` morria com "Bad server socket 22" | não há `wineserver` do host a ser herdado |
| `WINEPREFIX`/`XAUTHORITY` lidos do processo vivo | ponte e terminal podiam divergir | prefixo e display são internos ao container |
| MT5 precisa do notebook ligado com sessão gráfica | impossível rodar 24/7 | Xvfb + KasmVNC: sem display, sobrevive a logout/suspensão |

O ganho operacional é o mais importante: **o container sobe sozinho**
(`restart: unless-stopped`) e continua coletando com a máquina sem sessão
gráfica aberta. O MT5 em container é acessado pelo navegador em
`http://127.0.0.1:3000` para login inicial na corretora; depois disso ele
`autotrading` roda sem intervenção.

Trade-off explícito: o `mt5_config` é um volume nomeado. Trocar a versão da
imagem pode exigir reautenticar no VNC — por isso o volume é preservado no
`stop.sh`.

---

## 4. Latência esperada por salto

Números com marcador `[MEDIDO]` vêm de execução real sobre a infraestrutura
existente (`win-book-lab/README.md` §5, coletor v5, 13/11/2026). Os demais são
`[ESTIMADO]` e **precisam ser medidos** pela primeira versão do `core`.

| salto | típico | p95 / nota | origem |
|---|---:|---|---|
| MT5 server -> ponte RPyC (`market_book_get`) | **6–48 ms** | depende da carga do MT5 | `[MEDIDO]` |
| MT5 server -> ponte RPyC (`symbol_info_tick`) | **6–41 ms** | idem | `[MEDIDO]` |
| polling do book no `core` (loop, 2 conexões) | ~8,3–8,5 snap/s | ou seja ~118 ms entre snapshots | `[MEDIDO]` |
| RPyC deserialização no processo `core` | 1–3 ms | aumenta com o payload do book | `[ESTIMADO]` |
| atualização do estado em memória + delta | < 1 ms | operação pura de dict | `[ESTIMADO]` |
| avaliação da estratégia | < 1 ms | só roda quando o estado muda | `[ESTIMADO]` |
| core -> Electron (WebSocket localhost, JSON) | 1–3 ms | ~2 KB por frame | `[ESTIMADO]` |
| **total, dado -> tela** | **~10–55 ms** | dominado pela ponte RPyC, não pelo código | `[ESTIMADO]` |
| gravação em Postgres | **off-path** | em lote; pico não afeta o sinal | — |

Duas conclusões que a tabela sustenta:

1. **O gargalo é a ponte, não o desenho.** O polling a ~8 snap/s é a resolução
   real do dado. Otimizar o `core` abaixo de 1 ms não compra nada — por isso o
   esforço vai para não *adicionar* saltos.
2. **O `SELECT` do desenho antigo custava mais que tudo o resto somado.** Uma
   ida e volta ao Postgres fica na casa de 0,3–2 ms quando o banco está
   ocioso — e dezenas ou centenas de ms quando ele está sob `COPY` do próprio
   coletor. Era o único salto com cauda longa e imprevisível no caminho crítico.
   É o salto que este desenho elimina.

> A meta operacional é **p99 estável**, não média baixa. Um sinal que às vezes
> chega em 10 ms e às vezes em 300 ms é pior que um que chega sempre em 60 ms.

### O que o Docker acrescenta (e não acrescenta)

- Rede do compose é *bridge*: RPyC `core -> mt5` passa por NAT do Docker. Custo
  típico ~0,05–0,2 ms — **ruído** frente aos 6–48 ms da própria ponte.
  `[ESTIMADO]`, medir depois.
- O WebSocket é publicado com `ports:`, ou seja também via NAT (`userland-proxy`
  do Docker). Se o app reclamar de jitter, a alternativa é `network_mode: host`
  no `core` — decisão adiada até existir medição.

---

## 5. Por que o banco é arquivo morto e não barramento

| critério | banco como barramento (antigo) | banco como arquivo (novo) |
|---|---|---|
| decisão depende de I/O de disco | sim | não — lê da memória |
| falha do banco derruba o sinal | sim | não |
| custo por snapshot | 1 `INSERT` + 1 `SELECT` + `COMMIT` | 0 no caminho crítico |
| backpressure | escrita lenta trava a leitura | buffer com política explícita |
| replay/backtest | só o que sobreviveu ao lock | arquivo completo da sessão |
| auditoria | ambígua (o que o app leu não é o que o coletor viu) | fiel: gravado uma vez, com `t_recv_ns` |

A troca é deliberada: **a memória é a fonte de verdade durante a sessão; o
banco é o registro dela.** No compose, isso aparece como
`depends_on: db: condition: service_started` (não `service_healthy`): o `core`
sobe mesmo com o banco fora e o gravador apenas acumula/descarta.

### Consequências de projeto (para quem implementa o `core`)

- **Buffer com política explícita.** O gravador acumula linhas e escreve com
  `execute_values`/`COPY` em lotes de ~1 a 10 s — o mesmo desenho que já
  funcionava no coletor v5 (`flush_seg`). Se o banco cair, o buffer tem teto
  (contagem e bytes) e **descarta o mais antigo**, registrando o descarte.
  Nunca bloqueia o produtor.
- **Duas filas separadas.** Uma para dado de arquivo (book/tick), outra para
  eventos de decisão (entradas, saídas, posição). Perder um snapshot do arquivo
  é aceitável; perder a linha de uma ordem executada não é.
- **Timestamp de recebimento sempre.** `t_recv_ns` no instante em que a
  resposta RPyC volta — é ele que permite medir os saltos desta tabela depois.
  O compose fixa `TZ=America/Sao_Paulo` para o `ts` local não virar UTC.
- **Reconexão é requisito, não exceção.** O coletor v5 documentou o modo de
  falha: conexão que "existe" mas não responde, processo vivo e mudo por dois
  dias. O `core` precisa de `vivo()` (chamada real, não `isAlive`) e reconexão
  após N falhas seguidas, zerando o estado do delta na reconexão. No container,
  reiniciar o `mt5` derruba a conexão — reconectar é obrigatório.
- **Ordem é irreversível.** Qualquer caminho que envie ordem passa por
  confirmação explícita e modo `paper` por padrão — herdado do `A9`.

---

## 6. Estratégia no mesmo processo

A estratégia (A9) roda como módulo do `core`, não como serviço separado. Isso
é o ponto central do desenho: se ela fosse um container à parte, o salto
`core -> estratégia` voltaria a ser rede + serialização + um modo de falha novo
— exatamente o que se está removendo.

O que a estratégia consome do `core` é uma interface estreita:

```python
# contrato conceitual (a implementação é do agente do core)
estado.mid             # mid atual
estado.mids            # janela curta para zonas
estado.mids_dia        # dia inteiro para o zigzag de pernadas
estado.agressao_janela # (comp, vend) na janela recente
core.on_snapshot(fn)
core.decidir("entrada" | "saida") -> evento
```

Parâmetros e a lógica (`alvo = p60`, `stop = p30`, entrada na beirada da zona
com agressão ≥ 1,5×, `CUSTO = 7,5 pts`) vêm do `app/lib/estrategia.js` legado e
devem ser portados **sem alteração de comportamento** — a migração se valida
rodando o mesmo histórico pelo código antigo e pelo novo e comparando a lista
de trades.

---

## 7. Portas, variáveis e o que já está ocupado

`.env` (nunca versionado; `.env.example` é o modelo):

| variável | default | uso |
|---|---|---|
| `MT5_USER` / `MT5_PASSWORD` | — | credenciais do **VNC** (não são da corretora) |
| `MT5_HOST` / `MT5_PORT` | `mt5` / `8001` | endereço da ponte RPyC, na rede do compose |
| `DB_PASSWORD` / `DB_NAME` | — / `mercado` | Postgres |
| `DSN` | montado a partir do compose | conexão do `core` com o banco |
| `VNC_PORT` | 3000 | painel do MT5 no navegador |
| `WBL_WS_PORT` | 8765 | contrato com o app: `ws://127.0.0.1:<porta>` |
| `WBL_DB_PORT` | 5434 | `psql`/backtest do host |
| `LOG_LEVEL` | INFO | — |

`[MEDIDO]` Conflitos reais nesta máquina em 18/11/2026, que motivaram as
variáveis de porta:

| porta | ocupada por | decisão |
|---|---|---|
| 5434 | container `mercado-db` (timescaledb) | `WBL_DB_PORT` para 5435 |
| 8765 | processo `whatsapp-bridge` | `WBL_WS_PORT` livre, ou parar o bridge |
| 3000 | processo node (painel local) | `VNC_PORT` livre |
| 8001 | livre | — |

O `start.sh` verifica a porta do WebSocket **antes** de chamar o compose e
aponta o processo culpado; é melhor falhar em 1 s com o nome do dono da porta
do que descobrir na metade do `up`.

---

## 8. O que ainda não está decidido

`[DESCONHECIDO]` Os pontos abaixo exigem medição antes de virar código, e estão
listados para não parecerem resolvidos:

- **Healthcheck do `core`.** O compose usa um `socket.create_connection` na
  8765. Isso prova que o processo abriu a porta, **não** que ele está recebendo
  dados do MT5. Um healthcheck honesto precisa checar `idade_do_ultimo_tick`,
  que é estado interno — a implementar pelo agente do core (`/health` HTTP ou
  mensagem WS `ping`).
- **Imagem do MT5 fixada.** `gmag11/metatrader5_vnc:latest` pode mudar e quebrar
  o login. Fixar por digest depois de validar uma versão.
- **Aquecimento no reinício.** O `estrategia.js` legado mantinha até 200 000
  mids para o zigzag e aquecia pelo banco. Reiniciar o `core` no meio do dia
  perde a base até acumular pernadas. Mitigação possível: leitura única do dia
  no start (fora do loop de decisão).
- **Schema do arquivo.** As tabelas `tick`, `book`, `book_delta_v2` do
  `win-book-lab` servem; o `core` deve gravá-las sem alterar `ts`/`t_recv_ns`.
- **Uma posição por vez** continua sendo a regra (A9). Multi-contrato e rolagem
  de série (WINZ26 → WING27) não estão tratados.
- **`network_mode: host`** para o `core`: adiado até haver medição de jitter do
  WebSocket via NAT.
