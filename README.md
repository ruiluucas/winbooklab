# WIN Book Lab — laboratório de microestrutura do WIN (mini-índice B3)

Coleta o livro de ofertas tick a tick do MetaTrader 5, mantém o estado do book em memória, roda a estratégia A9 **no mesmo processo** e publica por WebSocket. O banco é **arquivo morto**: grava a sessão para auditoria e pesquisa, e nunca fica entre o dado e a decisão.

**É projeto de pesquisa, não produto.** Nenhum edge foi demonstrado — o A9 reprovou no portão estatístico nos 3 dias disponíveis (`docs/estrategia/HISTORICO-DE-RESULTADOS.md`).

```
[container mt5] :3000 VNC · :8001 RPyC
       │ RPyC (book 5+5, tick)
       ▼
[container core] coletor + SessaoA9 + WebSocket :8765
       │                                    │
       └─ Gravador (lote 0,1 s) ─▶ [container db] TimescaleDB   (arquivo morto)
                                            ▲
[host] Electron app ── ws://127.0.0.1:8765 ─┘  (o app nunca fala com o banco)
```

## Como rodar

Requisitos: Docker ≥ 24 com `compose` v2, Node ≥ 22 (app), ~6 GB de disco e conta na corretora para logar o MT5 uma vez pelo VNC.

```bash
cp .env.example .env && chmod 600 .env && $EDITOR .env   # senhas do VNC e do banco
./scripts/start.sh            # compose up -d + healthcheck + abre o Electron
./scripts/start.sh --status   # estado dos serviços
./scripts/start.sh --no-app   # sobe o stack sem app
./scripts/stop.sh             # down, volumes preservados
```

Primeira subida: abra `http://127.0.0.1:3000`, logue no MT5 e habilite o *AutoTrading*; a sessão fica no volume `mt5_config`.

| serviço | porta no host | variável |
|---|---|---|
| `mt5` VNC (navegador) | 3000 | `VNC_PORT` |
| `mt5` RPyC | 8001 | — |
| `core` WebSocket | 8765 | `WBL_WS_PORT` |
| `db` TimescaleDB | 5435 | `WBL_DB_PORT` |

O `start.sh` detecta porta ocupada e mostra o processo. Se o `db` estiver fora, o sinal continua e o gravador acumula/descarta.

## Sem Docker: só os testes

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r core/requirements.txt -r core/requirements-dev.txt

.venv/bin/python -m pytest core/tests -q        # ponte real e Postgres real pulam
.venv/bin/python -m pytest research/testes -q
cd app && bun run test:ts && bun test tests/    # nucleo (TS) e renderer legado (JS)
```

`core/requirements.txt` é a imagem de produção; as bibliotecas de teste
(`numpy`, `pandas`, `protobuf`, `polars`, `pyarrow`) estão no `requirements-dev.txt`
— sem elas o pytest aborta na coleta.

## Onde ler o quê
| documento | para quê |
|---|---|
| [`AGENTS.md`](AGENTS.md) | **quem vai mexer no código**: camadas, invariantes, mapa de arquivos |
| [`core/README.md`](core/README.md) | o serviço: variáveis de ambiente, contrato do WS, banco |
| [`docs/estrategia/README.md`](docs/estrategia/README.md) | o harness que **reprova** estratégias e o que cada módulo garante |
| [`docs/arquitetura/ARQUITETURA.md`](docs/arquitetura/ARQUITETURA.md) | fluxo, latência por salto, por que o banco é arquivo morto |
| [`docs/DECISOES.md`](docs/DECISOES.md) | ADRs com o porquê |
| [`docs/arquitetura/GLOSSARIO.md`](docs/arquitetura/GLOSSARIO.md) | pernada, zona, absorção, OBI, PFD |
| [`docs/estrategia/RESEARCH.md`](docs/estrategia/RESEARCH.md) | protocolo de pesquisa e critérios do portão |
| [`docs/arquitetura/BOOKMAP.md`](docs/arquitetura/BOOKMAP.md) | como ler o bookmap; o que ele **não** permite concluir |
| [`docs/legado/`](docs/legado/) | resultados medidos de pesquisa encerrada — não descreve o código atual |

Licença: MIT.
