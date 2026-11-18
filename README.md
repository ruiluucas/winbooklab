# WIN Book Lab — laboratório de microestrutura do WIN (mini-índice B3)

Este repositório junta num só lugar o que antes estava espalhado em três
(`win-book-lab`, `mt5-bridge`, `win-estrategia`) — e, mais importante, **corrige
a direção do fluxo de dados**.

O erro da arquitetura antiga:

```
MT5 -> Postgres -> app/estratégia
```

Salvar no banco era a **primeira** etapa. O app lia o que o coletor tinha
acabado de gravar. Isso colocava um banco relacional no caminho crítico do
sinal: cada decisão pagava o custo de um `INSERT`/`COMMIT` e de um `SELECT`
depois.

A arquitetura deste repositório:

```
[container mt5]  :3000 (VNC no browser)  :8001 (RPyC)
       |
       v
[container core] coletor + estrategia + WebSocket
       |          :8765 (host)   db:5432 (interno)
       v
[container db]   TimescaleDB  — arquivo morto
       |
       v
[host] Electron app  <-- ws://127.0.0.1:8765
```

O banco é **arquivo morto**: guarda a sessão para backtest e auditoria, e nunca
fica entre o dado e a decisão. Detalhes, latências por salto e justificativa em
[`docs/ARQUITETURA.md`](docs/ARQUITETURA.md).

> **Estado (18/11/2026): núcleo funcionando.** Coletor, estratégia A9, WebSocket
> e gravador em operação; `core/` reorganizado em camadas explícitas
> (`dominio/ → portas/ → aplicacao/ → adaptadores/ → infra/`).
> **Nenhum edge foi demonstrado** — o A9 não tem resultado validado em diante.
>
> Se você é uma IA ou um dev chegando agora: leia ** [`AGENTS.md`](AGENTS.md) **
> primeiro. Ele diz onde fica o quê, como testar e o que nunca quebrar.

---

## Estrutura

| pasta | papel |
|---|---|
| `core/` | serviço do compose: coletor RPyC, estado do book em memória, estratégia A9, gravador em lote, WebSocket. Internamente em camadas: `dominio/ → portas/ → aplicacao/ → adaptadores/ → infra/` |
| `app/` | Electron: renderer + WebSocket, sem acesso ao banco. Roda no **host** |
| `bridge/` | legado: ponte RPyC do MT5 no Wine do host. Substituído pelo container `mt5` |
| `scripts/` | `start.sh` / `stop.sh` — ciclo de vida via `docker compose` |
| `docs/` | `ARQUITETURA` (fluxo, latência) · `AUDITORIA` · `GLOSSARIO` · `DECISOES` (ADRs) |
| `AGENTS.md` | mapa do repo para IA/dev: onde fica o quê, como testar, invariantes |

## Requisitos

- Docker Engine ≥ 24 com o plugin `compose` (v2)
- Node.js ≥ 22 para o app Electron
- ~6 GB de disco para as imagens (`mt5` ≈ 4 GB, `timescaledb` ≈ 500 MB)
- Conta na corretora para logar o MT5 uma vez pelo VNC

## Como rodar

```bash
cp .env.example .env && chmod 600 .env && $EDITOR .env   # senhas do VNC e do banco

./scripts/start.sh          # docker compose up -d + espera healthcheck + abre o app
./scripts/start.sh --status # estado dos serviços
./scripts/start.sh --no-app # sobe o stack, sem Electron
./scripts/stop.sh           # docker compose down (volumes preservados)
```

Depois da primeira subida, abra `http://127.0.0.1:3000` para fazer login no MT5
(uma única vez, credenciais da corretora) e habilite o *AutoTrading*. A sessão
fica no volume `mt5_config`.

Validação sem subir nada:

```bash
docker compose config --quiet && echo ok
```

## Portas

| serviço | porta padrão no host | variável |
|---|---|---|
| `mt5` VNC (navegador) | 3000 | `VNC_PORT` |
| `mt5` RPyC | 8001 | — |
| `core` WebSocket | 8765 | `WBL_WS_PORT` |
| `db` TimescaleDB | 5434 | `WBL_DB_PORT` |

**Confira antes de subir:** nesta máquina, em 18/11/2026, as portas 5434
(`mercado-db`) e 8765 (`whatsapp-bridge`) estavam ocupadas. O `start.sh` detecta
o conflito em 1 s e mostra qual processo está usando a porta.

```bash
ss -lnt | awk '{print $4}' | grep -E ':(3000|8001|8765|5434)$'
```

O `core` **não depende** do banco para funcionar: se o `db` estiver fora, o
sinal segue e o gravador acumula/descarta conforme a política de buffer.

## Documentação

- [`AGENTS.md`](AGENTS.md) — **comece aqui**: mapa, como rodar/testar, invariantes
- [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md) — fluxo, latências por salto, MT5 em container, por que o banco é arquivo morto
- [`docs/AUDITORIA.md`](docs/AUDITORIA.md) — diagnóstico que antecedeu a refatoração
- [`docs/GLOSSARIO.md`](docs/GLOSSARIO.md) — pernada, zona, absorção, OBI, PFD… com número
- [`docs/DECISOES.md`](docs/DECISOES.md) — ADRs curtos com o porquê
- metodologia, hipóteses e medições vivem em `win-estrategia/docs/` (repo de pesquisa, separado)

## Licença

MIT.
