# GUIA-RAPIDO.md — guia do WIN Book Lab para IA

> Este arquivo tem o mesmo papel de um `AGENTS.md`, mas ele está bloqueado por
> política do ambiente. Se quiser promovê-lo, renomeie para `AGENTS.md` ou peça
> ao agente para escrever com sua aprovação explícita.

## O que é

Pesquisa de microestrutura e execução no **WIN** (mini-índice B3). Coleta o livro
de ofertas tick a tick do MetaTrader 5, calcula a estratégia A9, publica o estado
em tempo real e executa em paper ou conta real.

**É projeto de pesquisa, não produto.** Regra número um: nenhum número de
performance vale sem controle negativo e sem out-of-sample.

## Como está montado

```
mt5 (container)  →  core (coleta + estratégia + WebSocket)  →  app (Electron)
                            ↓
                     db (TimescaleDB)     ← arquivo morto, NÃO barramento
```

O banco fica **no fim** do fluxo. A estratégia lê da memória do core (~0,3 µs),
não do banco (segundos). Se você pensar em pôr query no caminho da decisão, está
errado.

## Mapa

| caminho | o que é | pode importar |
|---|---|---|
| `core/python/winbookcore/dominio/` | A9, entidades puras | **nada externo** |
| `core/python/winbookcore/portas/` | interfaces | só `dominio` |
| `core/python/winbookcore/aplicacao/` | casos de uso | `dominio`, `portas` |
| `core/python/winbookcore/adaptadores/` | MT5, Postgres, WebSocket | tudo |
| `core/python/winbookcore/infra/` | config, wiring | tudo |
| `core/python/winbookcore/compat/` | fachada dos nomes antigos | — |
| `app/` | Electron, cliente WebSocket | nada do core |
| `scripts/auditoria/` | backtests | `dominio` |

`tests/test_arquitetura.py` **falha** se a regra de import for violada.

## Invariantes — se quebrar, a pesquisa fica inválida

1. **`lado 2 = bid`, `lado 1 = ask`.** Bid vem em ordem *decrescente*. Melhor
   bid = `max(preco)` do lado 2; melhor ask = `min(preco)` do lado 1.
2. **`lado_inferido`: 1 = compra, -1 = venda, 0 = indeterminado.** Não é 2/-2.
3. **`vol_down` NÃO distingue execução de cancelamento.** Separar exige cruzar
   com a fita (`tick`).
4. **`trade.modo` separa paper de real.** Nunca misturar numa análise.
5. **Arredondamento de tick é half-up** (`arredonda_tick`), não `round()` do
   Python: 97,1% dos mids do WIN terminam em `.5` e o `round()` vai para o par.
6. **Zigzag devolve AMPLITUDES**: `|pivo_i - pivo_{i-1}|`.
7. **`p60`/`p30` sobre o dia inteiro**, não sobre a memória curta: com 6000 snaps
   o zigzag devolve zero pernadas em alguns trechos.
8. **Modo real exige `CONFIRMO`** validado **no servidor**.

## Como rodar

```bash
cp .env.example .env      # DB_PASSWORD e MT5_PASSWORD
docker compose up -d      # mt5 + db + core
cd app && npm start       # Electron no host, ws://127.0.0.1:8765
```

Portas: `3000` VNC · `8001` RPyC · `5435` Postgres · `8765` WebSocket.

## Como testar

```bash
cd core && python -m pytest tests/ -q
cd app && npm test && npm run smoke
python scripts/auditoria/compara_variantes.py
```

## Estado da pesquisa

Leia `docs/HISTORICO-DE-RESULTADOS.md` antes de citar número.

- **A9 (frequência):** replicou em 2 sessões **com a regra antiga**; há
  divergência conhecida entre a doc da hipótese e o código que mediu o número.
- **Absorção, exaustão, OFI clássico:** refutados ou inconclusivos.
- **Nenhum resultado nível A.** O melhor é B, com n pequeno.

## Armadilhas já pagas

- `mt5linux` **não** serve como cliente RPyC: instancia ContainerManager, baixa
  4 GB e toma portas do host.
- Book de derivativo **só popula no pregão**. Fora dele, `market_book_get`
  devolve vazio mesmo logado — inclusive para ações.
- Duas instâncias de MT5 brigam pelo mesmo `wineserver`.
- `docker compose up` sem variáveis explícitas não publica portas.

Becos sem saída são registrados em `research/PLACAR.md` (hipóteses refutadas).
