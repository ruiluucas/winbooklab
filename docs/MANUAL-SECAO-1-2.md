# Manual Técnico — WIN Book Lab

**Seções 1 e 2: Árvore de diretórios e Contratos de dados**

> Gerado a partir da leitura direta do código em `/home/rui/Projetos/winbooklab`.
> Cada afirmação abaixo vem do docstring/cabeçalho do arquivo ou da assinatura real.
> Onde o código contradiz a documentação, isso está marcado com **⚠️ DIVERGÊNCIA**.

---

# SEÇÃO 1 — ÁRVORE DE DIRETÓRIOS

## 1.1 Mapa de topo

```
winbooklab/
├── core/          motor Python (coleta, estratégia, persistência)
│   ├── python/winbookcore/   pacote em camadas (domínio → portas → aplicação → adaptadores → infra)
│   ├── sql/                  DDL TimescaleDB
│   ├── tests/                suíte pytest do core
│   └── main.py               entrypoint / PID 1 do container
├── bridge/        ponte RPyC que roda DENTRO do Wine, falando com o MT5
├── app/           Electron + React (renderer)
├── research/      pesquisa/backtest/gráficos — NÃO é caminho de decisão
├── scripts/       shell de orquestração + auditorias pontuais
└── docs/          documentação (inclui este manual)
```

A regra de dependência é **unidirecional, para dentro**
(`core/python/winbookcore/__init__.py`):

```
infra/        config, logging, wiring              pode importar TUDO
  └─> adaptadores/   mt5, postgres, websocket      implementa portas
        └─> aplicacao/  casos de uso               usa portas + domínio
              └─> portas/   interfaces             só domínio + stdlib
                    └─> dominio/  entidades puras
```

`core/tests/test_arquitetura.py` lê o AST dos arquivos e **falha o build** se alguém furar isso.

---

## 1.2 `core/python/winbookcore/dominio/` — entidades puras

> Só `dataclasses`, `enum`, `typing`, `math`. Nenhuma lib externa.

| Arquivo | O que faz hoje |
|---|---|
| `__init__.py` | Só docstring: declara a "regra de ouro" (nada de import externo) que `test_arquitetura.py` verifica. |
| `mercado.py` | Define **`Snapshot`**, **`Tick`**, **`AgregadoSegundo`**, **`ResultadoOrdem`** — dataclasses `frozen=True, slots=True`. Propriedades `mid`, `spread`, `valido`, `ladder_por_nivel()`, `por_lado()`. |
| `lado.py` | `Lado(IntEnum)` com `ASK = 1`, `BID = 2`; constantes `LADO_BID`/`LADO_ASK`; função `lado_inferido(last, bid, ask) -> int` (+1/-1/0). |
| `a9.py` | Funções puras da regra A9: `pct()`, `zigzag()`, `arredonda_tick()`, `zonas_de()`, `amplitude_percentual()`, `decisao_entrada()`. Porte literal de `estrategia.js`. |
| `parametros.py` | Constantes fixas do A9 — `TICK=5`, `CAMPO=10`, `FILTRO_ZIG=50`, `ALVO_PCT=60`, `STOP_PCT=30`, `CUSTO=7.5`, `AGRESSAO_MIN=50`, `FATOR_AGRESSAO=1.5`, `VOLUME_POR_TRADE=1`. **Não são configuráveis por ambiente** (por desenho). |

## 1.3 `core/python/winbookcore/portas/` — interfaces

| Arquivo | O que faz hoje |
|---|---|
| `__init__.py` | Docstring: por que portas existem (testar a regra sem MT5/banco/socket). |
| `fonte_mercado.py` | `Protocol FonteDeMercado` (`abrir`, `fechar`, `ler_book`, `ler_tick`) e `class ErroDeFonte(RuntimeError)`. |
| `persistencia.py` | `Protocol RepositorioDeBook` (`gravar_book`, `gravar_tick`, `gravar_agregado`, `iniciar`, `parar`, `estatisticas`), `RepositorioDeTrades` (`gravar_evento`), `LeitorDeHistorico` (`mids_do_dia`). |
| `saidas.py` | `Protocol ExecutorDeOrdem` (`enviar`), `PublicadorDeEstado` (`iniciar`, `parar`, `publicar`), e o alias `Relogio = Callable[[], float]`. |

## 1.4 `core/python/winbookcore/aplicacao/` — casos de uso

| Arquivo | O que faz hoje |
|---|---|
| `__init__.py` | Docstring da camada; explica por que o estado da sessão mora aqui e não no domínio. |
| `coletar_snapshot.py` | Caso de uso **`EstadoDeMercado`** + coleta: dono único do estado de mercado (último snapshot, ladder, contadores, agregado por segundo). Substitui a duplicação antiga (violação V3). |
| `sessao.py` | Classe **`SessaoA9`** — máquina de estados da estratégia sem I/O: `ligar/parar`, `aquecer`, `empurra`, `empurra_tick`, `repõe_agressao`, `passo()`, `estado()`. Devolve evento, não envia ordem. |
| `decidir_entrada.py` | Classe **`DecidirEntrada`**: lê o evento de `SessaoA9.passo()` e, se `modo == "real"`, chama a porta `ExecutorDeOrdem`. Erro de ordem nunca derruba o loop. |
| `ligar_ponta.py` | Caso de uso **`LigarPonta`**: liga/desliga a leitura do MT5 independentemente da regra. |
| `publicar_estado.py` | Função **`montar_estado(...)`**: junta snapshot + estado A9 + contadores num dict do contrato WS. Não serializa, não abre socket. |
| `tratar_comando.py` | **`interpretar_comando`**: dono único da autorização (`real` exige `CONFIRMO`, violação V4). O servidor WS só transporta. |

## 1.5 `core/python/winbookcore/adaptadores/` — o mundo real

| Arquivo | O que faz hoje |
|---|---|
| `__init__.py` | Docstring: regra de dependência dos adaptadores. |
| `mt5.py` | Implementa `FonteDeMercado`/`ExecutorDeOrdem` sobre o transporte RPyC legado (`mt5_cliente.py`, não reescrito). Traz a trava `MT5_ALLOW_TRADING`. |
| `coletor.py` | As **duas threads** (`ThreadBook`, `ThreadTick`) e a classe `Coletor`. Thread é detalhe de execução, por isso mora aqui. |
| `postgres.py` | **`GravadorPostgres`** (veste o `banco.Gravador` legado com `RepositorioDeBook`/`RepositorioDeTrades`) e **`LeitorPostgres`** (`mids_do_dia`). Traduz `Tick.symbol` → `tk.sym` via `_TickParaGravador`. Sem cálculo — só tradução. |
| `websocket.py` | `ServidorWS` por trás de `PublicadorDeEstado`. O servidor em si não foi reescrito. |
| `historico.py` | Leitura de histórico do banco para o app (o app nunca abre Postgres direto). |

## 1.6 `core/python/winbookcore/infra/` + entrypoints

| Arquivo | O que faz hoje |
|---|---|
| `infra/__init__.py` | Docstring: camada mais externa, único lugar que conhece tudo. |
| `infra/config.py` | **`Config(BaseSettings)`** (pydantic-settings): `simbolo`, `mt5_host/port`, `ws_host/port/max_msg_mb`, `dsn`, `passo_s`, `log_level`, `allow_trading`, `boot_modo`. Validadores de trava de dinheiro (`"1"` exato; `boot_modo` whitelist → `paper`). |
| `infra/wiring.py` | Composition root: monta `FonteMT5`, coletor, gravador, servidor WS e injeta nas portas. Único arquivo que conhece MT5+Postgres+WebSocket juntos. |
| `__init__.py` | Docstring com o mapa de camadas. |
| `main.py` *(em core/)* | Entrypoint PID 1: monta wiring, roda o laço, trata SIGTERM. |
| `banco.py` | **`Gravador`** em lote (código provado, NÃO reescrito): duas filas com políticas opostas, teto de buffer, retry, DDL em savepoints. Contém o `SCHEMA` com as strings `INSERT`. |
| `mt5_cliente.py` | Transporte RPyC para a ponte (reconexão com backoff, `market_book_add`, normalização do book, trava `MT5_ALLOW_TRADING`). |
| `servidor_ws.py` | **`ServidorWS`** — push a cada 100 ms, envelope `{"tipo":"estado","dados":{...}}`, `ping`/`pong`, ack de comando. |
| `abrir_mt5.py` | Abre o MT5 no host (Wine) e o andaime para o container alcançar `127.0.0.1`. |
| `versao.py` | `versao_coletor()` — hash curto do conteúdo dos arquivos que decidem o comportamento da coleta, gravado em cada linha. |
| `coletor.py` | **Facade** — reexporta `Coletor` de `adaptadores/coletor.py` para `from winbookcore.coletor import Coletor` continuar valendo. |
| `estrategia.py` | ⚠️ **LEGADO — duplicação ativa.** Contém uma **segunda cópia** de `pct`, `zigzag`, `arredonda_tick`, `zonas_de`, `amplitude_percentual`, `decisao_entrada` **e a classe `MotorA9`** (linha 186). É o antecessor pré-refatoração de `dominio/a9.py` + `aplicacao/sessao.py`. **Continua sendo o que a suíte de teste importa**: `test_estrategia.py`, `test_paridade_js.py` (a paridade com `estrategia.js`!), `test_pipeline.py`, `test_integracao.py`; `servidor_ws.py` importa `CONFIRMACAO_REAL` daqui; `scripts/auditoria/audita_a9_core.py` roda este `MotorA9`. **Correção na regra precisa ser feita nos dois lugares.** |
| `compat/__init__.py` | Fachada de compatibilidade: mantém nomes antigos apontando para o código novo, para os 58 testes originais rodarem contra a refatoração. |
| `compat/estrategia.py` | **`class MotorA9(SessaoA9)`** — subclasse fina + reexport de `pct/zigzag/...` de `dominio/a9`. |
| `compat/coletor.py` | Fachada: reexporta `Coletor`/`Snapshot`/`Tick`/`lado_inferido`. |
| `compat/banco.py` | Fachada para `Gravador` e `ler_mids_do_dia`. |
| `compat/mt5_cliente.py` | Fachada que reexporta `ClienteMT5`. |
| `compat/servidor_ws.py` | Fachada do servidor WS; reexporta `valida_modo` de `aplicacao.tratar_comando`. |

## 1.7 `core/tests/` — suíte pytest

| Arquivo | O que faz hoje |
|---|---|
| `conftest.py` | Põe `core/python` no `sys.path`. Sem fixture global. |
| `dubles.py` | Dublês das portas (fonte, repositório, executor, publicador) — nenhum abre socket. |
| `ponte_falsa.py` | Servidor RPyC que expõe um módulo com a **mesma API** do `MetaTrader5` (`initialize`, `symbol_select`, `market_book_add`, `market_book_get`, `symbol_info_tick`). Roda o core sem MT5. |
| `ponte_standalone.py` | Sobe a `PonteFalsa` como processo, para testar `main.py` isolado. |
| `test_aplicacao.py` | Um teste por caso de uso, só com dublês — prova que a lógica roda sem MT5/banco/WS. |
| `test_arquitetura.py` | Guarda das regras de import via AST. |
| `test_boot.py` | Smoke real: `main.py` sobe contra `ponte_falsa` e serve o WS. (Foi quem pegou o bug `Tick.sym`.) |
| `test_coletor.py` | Ligar/parar a leitura da ponte, inclusive ciclo `parar()`→`iniciar()`. |
| `test_estrategia.py` | Testes da lógica pura do A9 (usa `fixtures/mids_dia_20063.json`, trecho real de 18/11). |
| `test_gravador.py` | Regressões do gravador: dado de arquivo não pode cair por causa da decisão. |
| `test_integracao.py` | Integração contra ponte RPyC **real** (MT5 aberto). Pula se `MT5_HOST` ausente. |
| `test_paridade_js.py` | Compara `zigzag`/`zonas_de`/alvo/stop Python × JS sobre o dia real. |
| `test_pipeline.py` | Pipeline ponta a ponta: ponte falsa → Coletor → Estado → MotorA9 → ServidorWS → Gravador → Postgres. |
| `test_queda_fluxo.py` | Fase B: book cai / tick cai / os dois caem — degradação e ressassinatura. |
| `test_referencia_a9.py` | Congela números de referência do A9 (regressão de "silêncio"). |
| `test_schema_insert.py` | Integridade entre `SCHEMA` (INSERT), tuplas do gravador e schema real do banco. (Nasceu do bug `t_recv_ns` 100% nulo.) |
| `test_shutdown.py` | O processo tem de terminar limpo em SIGTERM (drain do gravador). |

## 1.8 `core/sql/`

| Arquivo | O que faz hoje |
|---|---|
| `01-schema.sql` | DDL TimescaleDB idempotente (`IF NOT EXISTS`): tabelas `tick`, `book`, `book_delta_v2`, `trade`, `zona`, `book_seg`; hypertables + índices. **Único** `.sql` do repo. |

## 1.9 `bridge/`

| Arquivo | O que faz hoje |
|---|---|
| `server.py` | Servidor RPyC da ponte MT5 (roda DENTRO do Wine/Proton). Equivalente em fonte do `mt5server.exe`. |
| `python/healthcheck.py` | Healthcheck **real**: abre conexão RPyC de verdade, roda `initialize()` e lê `symbol_info()` (não só testa a porta). |

## 1.10 `app/` — Electron / React

### 1.10.1 Processo principal (Electron, JS puro)

| Arquivo | O que faz hoje |
|---|---|
| `launch.sh` | Abre o painel Electron no host (`--no-sandbox`). Não sobe infra. |
| `main.js` | Processo principal: abre janela, carrega renderer e **orquestra a stack** (MT5, ponte, core, banco) por clique. |
| `preload.js` | Única ponte renderer↔Electron: controles de janela + orquestração de stack. |
| `lib/stack.js` | Toda a regra de stack: quais peças existem, como detectar se estão no ar, qual script chamar. |
| `renderer/app.js` | Cliente legado do core (vanilla JS): WS → `Estado.aplicar()` → rAF → pinta painéis. |
| `renderer/bookmap.js` | Heatmap de profundidade do book (versão vanilla). |
| `renderer/carregador.js` | Equivalente Node do `<script>` em ordem: monta o global `Nucleo` para rodar em `node --test`. |
| `renderer/estado.js` | Estado local do cliente mantido pelo push (versão vanilla). |
| `renderer/nucleo/buffer.js` | Ring buffer de colunas do bookmap (vanilla). |
| `renderer/nucleo/candles.js` | Agrega snapshots em candles por tempo (vanilla). |
| `renderer/nucleo/contrato.js` | Normaliza o frame do WS (vanilla) — **o contrato de referência citado nos docstrings do core**. |
| `renderer/nucleo/operacao.js` | Estado único de operação a partir de `ponte` + `ativo` (vanilla). |
| `renderer/nucleo/ponte.js` | Deixa os módulos `nucleo/` funcionarem em navegador e em node. |
| `renderer/nucleo/reconexao.js` | Backoff 2 s→30 s + fachada WS (vanilla). |
| `scripts/mock_ws.js` | Servidor WS com o MESMO contrato do core; `--cair` derruba para testar reconexão. |
| `scripts/smoke.js` | Prova por execução: Electron real + WS real + CDP (abre, conecta, desenha por pixel). |
| `tests/nucleo.test.js` | Testes `node --test` do núcleo JS legado. |

### 1.10.2 React — raiz e núcleo (`app/src/`)

| Arquivo | O que faz hoje |
|---|---|
| `main.tsx` | Monta o React (`createRoot`), `TooltipProvider`, `instalarSuperficie()`. |
| `App.tsx` | Composição da tela; único com estado de UI (modal/config). Dado ao vivo não passa por aqui. |
| `superficie.ts` | Superfície fina para o smoke E2E (`window.*`) lendo dos stores reais; não guarda estado. |
| `global.d.ts` | Globais de teste: `window.stack`, `window.__ready`. |
| `nucleo/tipos.ts` | **O contrato do WS como tipo TS**: `LadoMT5`, `Celula`, `Ladder`, `Zona`, `Trade`, `Stats`, `Posicao`, `VolAgressivo`, `EstadoWS`, `EnvelopeWS`, `Bruto`, `NumeroBruto`. |
| `nucleo/contrato.ts` | API pública: monta `estado` interno e envelope a partir do frame cru. |
| `nucleo/contrato-campos.ts` | Normalização campo a campo (`num`, `lado`, `texto`, `stats`, `posicao`). |
| `nucleo/contrato-lista.ts` | Normalização de listas (`ladder`, `zonas`, `mids`, `trades`) — item quebrado é pulado. |
| `nucleo/estado.ts` | `aplicar(estado, frame)` → estado novo (puro, imutável). |
| `nucleo/estado-tipos.ts` | Tipo `EstadoLocal`, `Sujo`, `SUJO_TUDO` e a fábrica `estadoInicial()`. |
| `nucleo/estado-acoes.ts` | Operações fora do push: trocar timeframe, redimensionar ring, medir janela, limpar. |
| `nucleo/buffer.ts` | `BufferColunas` — ring de colunas do bookmap. |
| `nucleo/buffer-anel.ts` | Máquina do ring (escrita por frame, leitura de faixa). |
| `nucleo/buffer-faixa.ts` | Leitura da janela visível e conversão de estado. |
| `nucleo/candles.ts` | `AgregadorCandles` — agregação por balde de tempo no cliente. |
| `nucleo/operacao.ts` | `derivar({ponte, ativo})` → um único estado de operação + rótulos + `acao`. |
| `nucleo/politica.ts` | Conta do backoff (pura, sem socket). |
| `nucleo/cliente-ws.ts` | Ciclo conectar/queda/reconexão sobre socket injetado. |
| `nucleo/cliente-abrir.ts` | Passo "criar o socket"; construtor que estoura = queda, não erro fatal. |
| `nucleo/cliente-queda.ts` | Regra da queda: encerrou pelo app → nunca reconecta; caiu sozinho → backoff. |
| `nucleo/reconexao.ts` | API pública de conexão (repasse de `politica` + `cliente-ws`). |
| `nucleo/socket.ts` | Tipo mínimo `SocketMinimo` + opções do cliente (permite socket falso em teste). |

### 1.10.3 React — stores, hooks, IPC

| Arquivo | O que faz hoje |
|---|---|
| `store/mercado.ts` | Dado ao vivo a 10 Hz fora do React; `receber()` só marca `versao`. |
| `store/conexao.ts` | Estado do socket, log e envio de comandos. |
| `store/grafico.ts` | Preferências de desenho (timeframe etc.). |
| `store/analise.ts` | Agregador de candles + ring mutáveis que o store não pode guardar. |
| `hooks/useMercado.ts` | `useSyncExternalStore` com throttle — único jeito de um painel ler dado ao vivo. |
| `hooks/useCanvas.ts` | Canvas imperativo em rAF + throttle, fora do ciclo de render. |
| `hooks/useBookmap.ts` | Zoom, pan e hover do bookmap em refs (zero re-render). |
| `hooks/useChart.ts` | Ciclo de vida do lightweight-charts (cria uma vez, `setData`/`update`). |
| `hooks/useChart.partes.ts` | Opções do gráfico + conversão candle → dado da lib (puro). |
| `hooks/useConexao.ts` | Abre o WS, normaliza pelo contrato, alimenta `store/mercado`. |
| `hooks/useHistorico.ts` | Carrega o passado do banco antes do primeiro candle ao vivo. |
| `hooks/useReplay.ts` | Carrega um dia de replay do disco em blocos (IPC ou fetch). |
| `ipc/janela.ts` | Ponte tipada `window.win` com degradação para browser (no-op). |
| `ipc/stack.ts` | Tipos do `window.stack` exposto pelo preload (`NomePeca = 'mt5'\|'ponte'\|'core'\|'db'`). |
| `lib/utils.ts` | `cn()` — clsx + tailwind-merge. |
| `teste/setup.ts` | Setup vitest/jsdom (ResizeObserver, jest-dom). |
| `vitest.config.ts` | Config do vitest com alias `@/`. |

### 1.10.4 React — componentes

| Arquivo | O que faz hoje |
|---|---|
| `componentes/Bookmap.tsx` | Heatmap de profundidade em `<canvas>`; React só reserva o elemento. |
| `componentes/Bookmap.tipos.ts` | `Coluna`, `Hit` — o que o bookmap precisa ver de um snapshot. |
| `componentes/Bookmap.desenho.ts` | Passada de pintura imperativa (heatmap, mid, volume agressivo). |
| `componentes/Bookmap.eixos.ts` | Eixos, legendas, crosshair e tooltip. |
| `componentes/Bookmap.geometria.ts` | Margens, retângulos, janela visível, `TICK`. |
| `componentes/Bookmap.hit.ts` | Coordenada de tela → coluna/preço → célula; `hitTest`. |
| `componentes/Bookmap.paleta.ts` | Escala de cor: duas rampas (BID/ASK), percentil 98 + raiz quarta. |
| `componentes/Bookmap.zoom.ts` | Matemática do zoom por scroll (pura): `aplicarZoom`, `fracDoCursor`. |
| `componentes/LivroOfertas.tsx` | Ladder do book (5 melhores de cada lado). |
| `componentes/Metricas.tsx` | Tiles de métricas (`PosicaoVista`). |
| `componentes/PainelTrades.tsx` | Tabela de trades (`TradeVista`). |
| `componentes/PainelLog.tsx` | Lista de linhas de log. |
| `componentes/PainelPreco.tsx` | Gráfico de candles via lightweight-charts. |
| `componentes/PainelStack.tsx` | Painel de orquestração da stack (um botão sobe na ordem). |
| `componentes/PainelStack.partes.tsx` | Desenho do painel: peça compacta e ações inline. |
| `componentes/BarraOperacao.tsx` | UM botão ligar/parar + seletor de modo. |
| `componentes/BarraOperacao.partes.ts` | Rótulos, cores e dicas do botão de operação (tabela pura). |
| `componentes/SeletorModo.tsx` | Escolha PAPER/REAL sem atalho escondido. |
| `componentes/FaixaAviso.tsx` | Diz QUAL elo caiu (WS do core vs ponte do MT5). |
| `componentes/Titlebar.tsx` | Barra superior: identidade, pílulas de status (1000 ms), janela. |
| `componentes/Titlebar.partes.tsx` | Pílula de estado, botão de janela, seletor das pílulas. |
| `componentes/ModalConfig.tsx` | Modal de configuração. |
| `componentes/CorpoConfig.tsx` | Corpo do modal (campos). |
| `componentes/config.ts` | `ConfigApp` + `CONFIG_PADRAO` + memórias/timeframes. |
| `componentes/Campo.tsx` | Rótulo + dica + controle em largura cheia. |
| `componentes/Card.tsx` | Reexport dos primitivos do modal (5 linhas, só `export`). |
| `componentes/Controles.tsx` | `Select`, `Botao`, `Opcao`. |
| `componentes/TemplateModal.tsx` | Moldura do controle dentro do campo (input/select full-width). |
| `componentes/Layout.tsx` | Grade da tela; não segura dado ao vivo. |
| `componentes/Tooltip.tsx` | API pública do tooltip + cascas de painel (`Painel`, `Info`, `CabecalhoPainel`). |
| `componentes/Badge.tsx` | `Badge`, `Ponto`, `Tom` (cor). |
| `componentes/formato.ts` | `fmt`, `fmtP`, `fmtSinal`, `separarLadder`, `Lado`, `Nivel`. |
| `componentes/ReplayTrade.tsx` | Modo análise: bookmap de um dia com trades e VP. |
| `componentes/ReplayCamadas.tsx` | Camadas SVG sobre o canvas (trades + VP). |
| `componentes/Replay.tipos.ts` | Contrato do JSON de replay: `Bloco`, `RefVolume`, `PontoPerfil`, `TradeA9`, `Indice`, `Marca`. |
| `componentes/ui/dialog.tsx` | Dialog do shadcn (Radix) adaptado ao tema. |
| `componentes/ui/input.tsx` | Input e Label do shadcn adaptados ao tema. |
| `componentes/ui/resizable.tsx` | Painéis redimensionáveis (react-resizable-panels v4). |
| `componentes/ui/scroll-area.tsx` | ScrollArea do shadcn (Radix). |
| `componentes/ui/select.tsx` | Select do shadcn (Radix) — substitui o `<select>` nativo. |
| `componentes/ui/table.tsx` | Table do shadcn — substitui `<pre>`+`padStart`. |
| `componentes/ui/tabs.tsx` | Tabs do shadcn (Radix) — substitui botões feitos à mão. |
| `componentes/ui/tooltip.tsx` | Tooltip do shadcn (Radix + Tailwind). |
| `componentes/__tests__/Bookmap.geometria.test.ts` | Testes da janela visível e do pan (o pan ficou morto por muito tempo sem ninguém notar). |
| `componentes/__tests__/Bookmap.test.tsx` | O canvas monta e não quebra com dados vazios (ctx 2d mockado). |
| `componentes/__tests__/FaixaAviso.test.tsx` | Testa a decisão pura de "o que dizer ao operador" (caso 19/11, mercado fechado). |
| `componentes/__tests__/formato.test.ts` | `fmt`/`fmtP`/`fmtSinal`/`separarLadder` — arredondamento pt-BR e travessão. |
| `componentes/__tests__/LivroOfertas.test.tsx` | Desenha só os 5 melhores de cada lado. |
| `componentes/__tests__/Metricas.test.tsx` | Mostra os 6 tiles do contrato. |
| `componentes/__tests__/ModalConfig.test.tsx` | Modal de configuração. |
| `componentes/__tests__/PainelLog.test.tsx` | Linhas em ordem, uma por linha. |
| `componentes/__tests__/PainelTrades.test.tsx` | Painel é `<table>` (não `<pre>`); mede por `role` e texto de célula. |
| `componentes/__tests__/Tooltip.test.tsx` | O contrato do balão (Radix/shadcn), não a implementação. |
| `nucleo/__tests__/buffer.test.ts` | Porte 1:1 dos casos de buffer (ordem, descarte de repetido/atrasado). |
| `nucleo/__tests__/candles.test.ts` | Agrega por balde e fecha o candle certo. |
| `nucleo/__tests__/cliente-ws.test.ts` | Ciclo conectar/queda/reconexão contra um servidor WebSocket de verdade. |
| `nucleo/__tests__/contrato-primitivas.test.ts` | Primitivas do contrato (`num`, `texto`, `lado`, `zonas`, `trade`, `stats`, `posicao`, `mids`) — armadilha `Number(null) === 0`. |
| `nucleo/__tests__/contrato.test.ts` | Porte 1:1 dos casos do contrato + os novos tipos. |
| `nucleo/__tests__/estado-puro.test.ts` | Imutabilidade: `aplicar()` nunca muta o estado recebido. |
| `nucleo/__tests__/estado.test.ts` | `aplicar(estado, frame)` → estado novo, incluindo os casos que parecem "errados". |
| `nucleo/__tests__/operacao.test.ts` | Ligado só quando leitura e regra concordam. |
| `nucleo/__tests__/reconexao.test.ts` | Backoff 2 s → dobra → teto 30 s. |
| `nucleo/__tests__/servidor-falso.ts` | Servidor WS mínimo (handshake RFC 6455 à mão) para testar reconexão. |
| `nucleo/__tests__/debug-conexao.test.ts` | ⚠️ Arquivo de **diagnóstico temporário** — conecta no mock real na 8765. Não é teste de unidade e tende a falhar sem o mock no ar. |

## 1.11 `research/` — pesquisa (fora do caminho de decisão)

> Todo script aqui lê o banco com `WBL_RESEARCH_DSN`. Nenhum envia ordem.

### 1.11.1 Pacote reaproveitável `research/wbl_research/`

| Arquivo | O que faz hoje |
|---|---|
| `__init__.py` | Vazio (0 linhas). |
| `runner.py` | Orquestra: replay → execução → trades → Monte Carlo → portão. |
| `experimento.py` | Contrato do experimento: pré-registro imutável e auditoria. |
| `experimento_inercia.py` | H-2026-11-19: filtro e saída por inércia (mede, não escolhe). |
| `relatorio.py` | CLI: evidência → Monte Carlo → portão (emitir veredito, inclusive reprovar). |
| `dominio_compat.py` | Camada de compatibilidade do harness com o `core` (sem PYTHONPATH). |
| `zigzag_incremental.py` | Zigzag O(1) amortizado por mid novo, mesma saída. |
| `zonas_incremental.py` | Zonas incrementais O(preços distintos), mesma saída. |
| `desvio_incremental.py` | Desvio-padrão incremental (Welford), mesma saída de `_desvio`. |
| `avaliacao/__init__.py` | Vazio (0 linhas). |
| `avaliacao/montecarlo.py` | Monte Carlo **por blocos** (não bootstrap de operações soltas) + métricas de sobrevivência. |
| `avaliacao/portao.py` | Portão de aprovação que **recusa**: cada critério devolve `Veto`; dúvida → REPROVAR. |
| `estrategias/__init__.py` | Vazio (0 linhas). |
| `estrategias/a9.py` | O A9 como baseline do harness, reusando a **`SessaoA9` real** do core. |
| `estrategias/a9_inercia.py` | A9 com filtro de entrada e saída por inércia (H-2026-11-19). |
| `execucao/__init__.py` | Vazio (0 linhas). |
| `execucao/simulador.py` | Simulador de execução com latência e fila — recusa "tocou, executou". |
| `experiencia/__init__.py` | Docstring do pacote de captura de experiência por trade. |
| `experiencia/amostra.py` | Amostra por trade: MAE/MFE, tempos até cada extremo, caminho opcional. |
| `experiencia/agressao.py` | Agressão no instante da entrada (o que `empurra_tick` descarta). |
| `experiencia/estado_a9.py` | Retrato do estado do A9 no instante da entrada. |
| `mercado/__init__.py` | Vazio (0 linhas). |
| `mercado/banco.py` | Leitura das sessões do banco para o replay, **com hash de procedência**. |
| `mercado/replay.py` | Replay cronológico sem lookahead (garantia estrutural: um evento por vez). |

### 1.11.2 Scripts de pesquisa — pipeline de estudo

| Arquivo | O que faz hoje |
|---|---|
| `fase0_inventario.py` | Inventário, qualidade de dados e análise de poder. |
| `fase0_poder.py` | Quantos eventos **independentes** existem de verdade. |
| `etapa1_auditoria_schema.py` | Auditoria do schema real de `tick`/`book`. |
| `etapa2_volume_profile.py` | **Volume at Price**: POC/VAH/VAL/HVN/LVN, perfil estático e developing. |
| `etapa3_0_validacao_volume.py` | O volume do tick bate com o consumo do book? |
| `etapa3_mecanismos.py` | Motor de eventos: absorção, exaustão, rompimento, rejeição. |
| `etapa3_mecanismos_v2.py` | Idem, com critérios calibrados pela distribuição (+ cooldown aplicado). |
| `etapa3_analise.py` | Análise descritiva dos eventos vs controle (sem escolher threshold). |
| `etapa3_relatorio_anomalias.py` | Relatório da janela anômala de 18/11 (resolução 0,5 pt). |
| `etapa4_1_auditoria_book.py` | Auditoria do `book_delta_v2` (execução vs cancelamento, níveis). |
| `etapa4_2_features.py` | Features de microestrutura (QoS, dQbid/dQask, consumo_rel) + teste incremental. |
| `etapa4_3_incremental.py` | Informação incremental: delta vs VP vs book. |
| `etapa5_1_reconciliacao.py` | Reconciliação M1 vs Etapa 4 (uma variável por vez). |
| `etapa5_2_bounce.py` | O efeito é bid-ask bounce? |
| `etapa5_3_estabilidade.py` | Dependência temporal e magnitude do sinal restante. |
| `etapa6_ida_volta.py` | Ida e volta dos campos de instrumentação contra Postgres real. |
| `etapa6_qualidade.py` | Relatório automático de qualidade por sessão. |
| `etapa7_stop_velocidade.py` | Stop por velocidade de invalidação. |
| `etapa8_filtro_book.py` | O book no instante da entrada separa trades bons? |
| `etapa9_agressao_relativa.py` | Entrada por agressão acima da mediana do horário. |
| `etapa10_detector.py` | H3 (subida sem participação) e H4 (chegou no pico). |
| `etapa11_vizinhos.py` | O padrão do Rui existe fora dos 9 casos? (vizinhos mais próximos) |
| `etapa11b_vizinhos_mm.py` | Vizinhos com médias móveis e inclinação (corrige a v1). |
| `etapa12_teto.py` | Existe previsibilidade em 1 s? Quantos dias bastam? |
| `etapa13_toque_vp.py` | Entrada no toque do VP móvel, condicionada a contexto. |
| `mecanismos.py` | Descoberta: 4 mecanismos com magnitudes brutas e líquidas. |
| `m4_reposicao.py` | M4 — reposição aparente do book (não é iceberg). |
| `consolida_mecanismos.py` | Consolida os 4 mecanismos + bootstrap por dia + Holm. |
| `custo_decomposto.py` | Decomposição do custo sem dupla contagem. |
| `blocos_captura.py` | Blocos contínuos de captura utilizáveis. |
| `dias_utilizaveis.py` | Dias com tick E book, bloco contínuo ≥ 10 min, sobrepostos. |
| `filtra_sessoes.py` | Cobertura mínima + trade que não atravessa buraco. |
| `exclui_buracos.py` | Exclui trades que atravessam gap de TEMPO (não de preço). |
| `mede_gaps.py` | Gaps de preço dentro de cada trade. |
| `mede_gaps_tempo.py` | Gap por preço **e** por tempo. |
| `salva_base.py` | Base de medição do A9: o que vale, o que foi descartado e por quê. |
| `junta_experiencia.py` | Junta amostras à base, casando por `(sessao_id, ordem_na_sessao)`. |
| `auditoria_dados_20261120.py` | Auditoria do dado: os números sustentam as conclusões escritas? |
| `roda_a9_dia.py` | Roda o A9 completo por dia, salva trades em JSON. |
| `roda_a9_comparativo.py` | A9 com o mid CERTO vs o mid ANTIGO. |
| `mede_a9_relogio.py` | Mede o A9 pelo harness e captura a HORA de entrada/saída. |
| `mede_a9_harness.py` | Mede o A9 pelo harness (latência + custo), guarda trades. |
| `mede_a9_experiencia.py` | Harness v2: MAE/MFE + agressão + estado A9 + caminho. |
| `simula_alvo_stop.py` | Simula alvo×stop com MAE/MFE reais. |
| `simula_parcial.py` | Simula parcial com MAE/MFE (versão corrigida). |
| `otimiza.py` | Otimiza stop×alvo×parcial e mede se é PLATÔ ou sorte. |
| `exporta_replay.py` | **Exportador de replay**: escreve `indice.json` + `bloco_<n>.json` para o app. |
| `bookmap_a9.py` | Bookmap com entradas do A9 e curva de resultado. |
| `bookmap_cells.py` | Células do bookmap: (segundo, preço, lado, volume máx). |
| `bookmap_grad.py` | Bookmap com gradiente HSL contínuo + volume por agressão. |
| `bookmap_mpl.py` | Bookmap em PNG via matplotlib (gradiente real). |
| `bookmap_trade.py` | Um PNG por operação (±30 s). |
| `bookmap_zoom.py` | Um painel por entrada, 5 min em volta do trade. |
| `bookmap_mecanismo.py` | Bookmap de absorção e exaustão visíveis. |
| `bookmap_indice.py` | Índice HTML dos bookmaps por trade. |
| `mecanismo_indice.py` | Índice dos bookmaps de mecanismo. |
| `heat_dia.py` | Heatmap do book por dia: minuto × faixa de preço. |
| `bookmap_imagem/densidade_eventos.py` | Quanto de dado um rótulo humano rende? Densidade de eventos raros. |
| `bookmap_imagem/mede_compressao.py` | Quanto se perde ao comprimir o bookmap em 1 número por segundo. |
| `bookmap_imagem/teste_aprendivel.py` | Teste de aprendibilidade com rótulo sintético, antes de pedir anotação humana. |
| `grafico_a9.py` | HTML do gráfico: bookmap + entradas/saídas do A9 + curva (SVG puro, sem dependência). |
| `grafico_auditoria.py` | Gráfico único da auditoria: cobertura por bloco e contaminação por pregão. |
| `grafico_base.py` | Anatomia da base válida (51 trades), quatro painéis (curva, duração, etc.). |
| `grafico_blocos.py` | Gráfico dos blocos de captura usados — mostra o que vale, não o dia todo. |
| `grafico_book_a9.py` | Bookmap com entradas do A9 e curva de resultado. |
| `grafico_candles.py` | Candles do WIN com os trades do A9 marcados por dentro. |
| `grafico_cobertura.py` | Cobertura da captura: onde gravei e onde faltei. |
| `grafico_etapa3.py` | Síntese da Etapa 3: excesso sobre o controle por mecanismo e dia. |
| `grafico_etapa4.py` | Etapa 4: correlação por feature/dia e R² incremental. |
| `grafico_etapa5.py` | Etapa 5: reconciliação e teste de bounce. |
| `grafico_filtro.py` | Efeito do filtro: o que sobrevive quando se exige cobertura. |
| `grafico_grade.py` | Grade alvo × stop simulada com MAE/MFE reais (procura PLATÔ, não pico). |
| `grafico_m4.py` | M4 reposição aparente: magnitude, consistência e líquido. |
| `grafico_mecanismos.py` | 4 mecanismos: magnitude bruta vs custo, com IC95. |
| `grafico_otim.py` | Distribuições: onde o resultado mora e se a otimização é real. |
| `grafico_parcial.py` | Parcial: o que o tape reading faria, medido nos 51 trades. |
| `grafico_sintese.py` | Síntese das 6 hipóteses testadas (MAE/MFE, agressão na entrada, etc.). |
| `grafico_volume_profile.py` | Gráfico do Volume at Price — 3 dias elegíveis. |
| `referencia/win-book-lab/app-lib/estrategia.js` | Código JS legado — **a referência de paridade** do A9. |
| `referencia/win-estrategia/scripts/db.py` | Conexão **read-only** com o banco; toda análise do repo de referência usa este módulo. |
| `referencia/win-estrategia/scripts/analise_a5b.py` | A5b — resposta de fluxo (quem respondeu manda, não quem atacou). |
| `referencia/win-estrategia/scripts/analise_a7.py` | A7 — absorção/exaustão nas beiradas com rotulagem corrigida (zonas expansivas causais). |
| `referencia/win-estrategia/scripts/bookmap_eventos.py` | Bookmap de eventos A7 v3 (uma imagem RGBA: verde bid, vermelho ask). |
| `referencia/win-estrategia/scripts/bookmap_ops.py` | Bookmap das operações A7: heatmap + entradas marcadas. |
| `referencia/win-estrategia/scripts/bookmap_trades.py` | Bookmap de operações: heatmap + setas de entrada→saída + P&L. |
| `referencia/win-estrategia/scripts/diag_saida.py` | Quanto se perde por sair tarde (saída fixa em 60 s). |
| `referencia/win-estrategia/scripts/estuda_frequencia.py` | Estudo da estratégia de frequência (p60/p20): hora, cadência, sensibilidade. |
| `referencia/win-estrategia/scripts/estuda_zigzag.py` | Malha fina do filtro do zigzag + critério anti-overfit. |
| `referencia/win-estrategia/scripts/grade_alvo_stop.py` | Grade alvo × stop sem tempo fixo (o que vier primeiro). |
| `referencia/win-estrategia/scripts/grade_atr_poc.py` | Alvo/stop dinâmicos por ATR e POC. |
| `referencia/win-estrategia/scripts/grade_egarch.py` | Alvo/stop em múltiplos de sigma do EGARCH (expanding window). |
| `referencia/win-estrategia/scripts/grade_frequencia.py` | Alvo/stop ancorados na frequência histórica (causal). |
| `referencia/win-estrategia/scripts/grade_parede.py` | Alvo = próxima parede de volume à frente; stop em ATR. |
| `referencia/win-estrategia/scripts/grafico_patrimonio.py` | Curva de patrimônio da A7 com custo (in-sample, só para ver a FORMA). |
| `referencia/win-estrategia/scripts/mede_frequencia.py` | Mede a frequência do mercado: tamanho típico das pernadas. |
| `referencia/win-estrategia/scripts/paper_a9.py` | Paper trader A9 ao vivo pela ponte RPyC. **Nunca envia ordem.** |
| `referencia/win-estrategia/scripts/raiox_celulas.py` | Raio-x das melhores células: distribuição, concentração, curva, taxa stop/alvo. |
| `referencia/win-estrategia/scripts/saida_evento.py` | Saída antecipada por evento contrário no book (absorção oposta). |
| `referencia/win-estrategia/scripts/simula_a7.py` | Simulador A7 com posição única e duração configurável. |
| `testes/test_a9_equivalencia.py` | Equivalência ponta a ponta: modo rápido do A9 == A9 original (sequência de trades idêntica). |
| `testes/test_desvio_incremental.py` | Equivalência do desvio incremental contra `sessao._desvio` (igualdade exata). |
| `testes/test_execucao.py` | Simulador de execução: não assumir execução porque o preço tocou o nível. |
| `testes/test_experiencia.py` | Captura de experiência: ordem, excursão, custo e limites (MAE/MFE vs resultado). |
| `testes/test_experimento.py` | Contrato de experimento: impede afrouxar regras depois de ver o resultado. |
| `testes/test_montecarlo.py` | Monte Carlo: o risco não pode sumir no reamostreio. |
| `testes/test_portao.py` | Prova que o portão **RECUSA** (estratégias lucrativas reprovadas quando falta evidência). |
| `testes/test_replay.py` | Ausência de lookahead é estrutural, não prometida. |
| `testes/test_zigzag_incremental.py` | Equivalência do zigzag incremental — igualdade EXATA de floats, sem tolerância. |
| `testes/test_zonas_incremental.py` | Equivalência das zonas incrementais contra `a9.zonas_de` — igualdade exata. |

---

## 1.12 `scripts/`

| Arquivo | O que faz hoje |
|---|---|
| `start.sh` | Sobe o stack via Docker Compose (mt5 → core → db) e abre o Electron. Core sobe mesmo com o banco fora. |
| `stop.sh` | Derruba o stack na ordem inversa. Volumes preservados. |
| `migra-dados.sh` | Migra as 5,7M linhas capturadas no Postgres antigo (5434) para o banco do container. |
| `analisa_sessao.py` | Relatório HTML da sessão (preço × book × agressão × trades). **Só lê.** |
| `diag_entrada.py` | Diagnóstico: por que a estratégia não entrou (lê o push do core). |
| `grafico_sessao.py` | Desenha a sessão como PNG com codificador PNG próprio (zlib+struct, zero dependência). |
| `auditoria/audita_a9_core.py` | Roda o **`MotorA9` real** contra o banco, reproduzindo `main.py`. |
| `auditoria/backtest_a9.py` | Backtest do A9 pós-correção do zigzag (16/11 e 18/11). |
| `auditoria/bench_passo.py` | Mede o custo real de `MotorA9.passo()` em regime de produção. |
| `auditoria/compara_variantes.py` | Compara 4 combinações (zonas, filtro de agressão) nas duas sessões. |
| `auditoria/custo_filtro_core.py` | Custo do filtro 1.5x e da janela curta de zonas **no core**. |
| `auditoria/decompoe.py` | Decompõe a divergência 91→13 trades por definição de zona. |
| `auditoria/diag_divergencia.py` | Diagnóstico core × referência do A9 (R/J/C). |
| `auditoria/filtro_15x.py` | Efeito do filtro 1.5x isolado, sem o motor completo. |

---

# SEÇÃO 2 — CONTRATOS DE DADOS E SCHEMAS

## 2.0 Resumo do modelo de validação

| Camada | Mecanismo | Onde |
|---|---|---|
| Domínio Python (tick/book) | `@dataclass(frozen=True, slots=True)` — **imutável, mas sem validação de tipo em runtime** (só anotação) | `dominio/mercado.py` |
| Lado/inferência | `IntEnum` + função pura | `dominio/lado.py` |
| Decisão/evento | **`dict` puro** com chaves fixas (sem dataclass, sem schema) | `aplicacao/sessao.py`, `publicar_estado.py` |
| Config | **Pydantic `BaseSettings`** — validação real com `field_validator` | `infra/config.py` |
| Portas | `typing.Protocol` + `@runtime_checkable` (estrutural, sem checagem de valor) | `portas/*.py` |
| Persistência | `psycopg2` com tuplas posicionais — **sem model, sem ORM**; integridade garantida por `test_schema_insert.py` | `banco.py` |
| Front-end | **Interfaces TypeScript** — mas só depois da normalização; o bruto é `Record<string, unknown>` | `nucleo/tipos.ts` |
| Replay em disco | Interfaces TS espelhando JSON escrito por Python | `componentes/Replay.tipos.ts` |

**Não existe** Pydantic no domínio, não existe ORM, não existe Zod/ajv no front.

---

## 2.1 TICK — o negócio da fita

### 2.1.1 Entidade de domínio

`core/python/winbookcore/dominio/mercado.py:72`

```python
@dataclass(frozen=True, slots=True)
class Tick:
    """Um negócio da fita, com o book do mesmo instante.

    `lado` é a inferência de `lado_inferido()`; 0 significa "não dá para
    saber" e é descartado do cálculo de agressão.
    """

    ts: datetime
    symbol: str
    time_msc: int
    bid: float
    ask: float
    last: float
    volume: float
    lado: int
    t_recv_ns: int = 0
    # ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) -----------------
    # Todos com default 0 = "nao medido". Linha antiga e linha de coletor
    # antigo ficam com 0, que e a verdade: nao sabiamos. Nunca inventar.
    t_ponte_ns: int = 0      # relogio da PONTE (Wine) ao serializar o tick
    t_commit_ns: int = 0     # relogio do COLETOR apos o commit do lote
    rtt_ponte_ns: int = 0    # RTT da ultima medicao de ida-e-volta da ponte
    flags_tick: int = 0      # `flags` cru do MT5 (nao interpretado)

    @property
    def agressivo(self) -> bool:
        return self.lado != 0
```

### 2.1.2 DDL

`core/sql/01-schema.sql:22`

```sql
CREATE TABLE IF NOT EXISTS tick (
    ts            timestamptz      NOT NULL,
    symbol        text             NOT NULL,
    time_msc      bigint,
    bid           double precision,
    ask           double precision,
    last          double precision,
    volume        double precision,
    lado_inferido smallint,
    t_recv_ns     bigint,
    -- ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) --------------
    -- Quatro marcas para separar as etapas do caminho:
    --   t_mt5 (time_msc, hora do SERVIDOR) -> ponte -> coletor -> commit
    -- REGRA: relogios diferentes NUNCA se subtraem. time_msc e hora do
    -- servidor MT5; os *_ns sao relogios locais dos processos. Comparar
    -- time_msc com t_ponte_ns da a diferenca de FUSO (180 min), nao latencia.
    --   t_ponte_ns    relogio da PONTE (Wine) ao serializar o tick
    --   t_commit_ns   relogio do COLETOR apos o commit do lote
    --   rtt_ponte_ns  RTT da ultima medicao de ida-e-volta da ponte
    --   flags_tick    `flags` cru do MT5, nao interpretado
    -- NULL = nao medido (todo o historico anterior a 20/11/2026).
    t_ponte_ns    bigint,
    t_commit_ns   bigint,
    rtt_ponte_ns  bigint,
    flags_tick    integer
);

SELECT create_hypertable('tick', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS tick_sym_ts_idx ON tick (symbol, ts DESC);
```

### 2.1.3 Tabela campo a campo

| Domínio (`Tick`) | Coluna SQL | Tipo SQL | Nulo? | Semântica |
|---|---|---|---|---|
| `ts` | `ts` | `timestamptz` | NOT NULL | Instante local de recebimento (resolvido fora do domínio). Chave da hypertable. |
| `symbol` | `symbol` | `text` | NOT NULL | `WINZ26` por padrão. |
| `time_msc` | `time_msc` | `bigint` | sim | Milissegundos **do servidor MT5**. Nunca subtrair de `*_ns` (fuso 180 min). |
| `bid` | `bid` | `double precision` | sim | Melhor bid no instante. |
| `ask` | `ask` | `double precision` | sim | Melhor ask no instante. |
| `last` | `last` | `double precision` | sim | Preço do negócio. |
| `volume` | `volume` | `double precision` | sim | Contratos negociados. |
| `lado` | **`lado_inferido`** | `smallint` | sim | `+1` compra agressiva, `-1` venda agressiva, `0` indeterminado. **Inferência nossa**, não flag do MT5. |
| `t_recv_ns` | `t_recv_ns` | `bigint` | sim | Monotônico de recebimento — dedupe e latência. |
| `t_ponte_ns` | `t_ponte_ns` | `bigint` | sim | Relógio da ponte (Wine) ao serializar. |
| `t_commit_ns` | `t_commit_ns` | `bigint` | sim | Relógio do coletor após o commit. |
| `rtt_ponte_ns` | `rtt_ponte_ns` | `bigint` | sim | RTT da última medição da ponte. |
| `flags_tick` | `flags_tick` | `integer` | sim | `flags` cru do MT5, não interpretado. |
| — | **`versao`** | `text` | — | ⚠️ Ver 2.1.5: existe em runtime, **não** na DDL do arquivo. |

### 2.1.4 Regra de inferência do lado (`dominio/lado.py`)

```python
class Lado(IntEnum):
    """Lado de um nível do livro. Os valores são a convenção do MT5."""

    ASK = 1   # venda  (oferta)
    BID = 2   # compra (demanda)

LADO_BID = Lado.BID
LADO_ASK = Lado.ASK


def lado_inferido(last: float, bid: float, ask: float) -> int:
    """+1 compra agressiva, -1 venda agressiva, 0 indeterminado.
    ...
        last >= ask  ->  +1   (negócio bateu na oferta: alguém comprou)
        last <= bid  ->  -1   (negócio bateu na demanda: alguém vendeu)
        ao contrário ->   0   (negócio dentro do spread: lado não observável)
    """
    if last >= ask:
        return 1
    if last <= bid:
        return -1
    return 0
```

> ⚠️ Atenção à **assimetria de valores**: no *lado do book*, BID=2 e ASK=1. No *lado do tick (`lado_inferido`)*, compra=+1 e venda=-1. São duas escalas diferentes; misturá-las troca compra por venda.

### 2.1.5 ⚠️ DIVERGÊNCIA CONFIRMADA — coluna `versao`

`core/python/winbookcore/banco.py:33` define o INSERT com **14 colunas**, incluindo `versao`:

```python
SCHEMA = {
    "book": ("INSERT INTO book (ts,symbol,lado,nivel,preco,volume,versao,"
             "t_recv_ns,t_ponte_ns,t_commit_ns,rtt_ponte_ns) "
             "VALUES %s"),
    "tick": ("INSERT INTO tick (ts,symbol,time_msc,bid,ask,last,volume,"
             "lado_inferido,versao,t_recv_ns,t_ponte_ns,t_commit_ns,"
             "rtt_ponte_ns,flags_tick) VALUES %s"),
    "agregado": ("INSERT INTO book_seg (ts,symbol,bid,ask,mid,nivel_bid,nivel_ask,"
                 "vol_bid,vol_ask,n_snap) VALUES %s"),
}
```

Mas `grep versao core/sql/01-schema.sql` **não retorna nada**. A coluna só existe porque o gravador faz o `ALTER` em runtime (`banco.py:68`):

```python
"CREATE TABLE IF NOT EXISTS tick (
     ts timestamptz NOT NULL, symbol text NOT NULL, time_msc bigint,
     bid double precision, ask double precision, last double precision,
     volume double precision, lado_inferido smallint, versao text,
     t_recv_ns bigint, t_ponte_ns bigint, t_commit_ns bigint,
     rtt_ponte_ns bigint, flags_tick integer)",
"ALTER TABLE tick ADD COLUMN IF NOT EXISTS versao text",
```

**Consequência:** o schema efetivo ≠ `core/sql/01-schema.sql`. Quem criar o banco só pelo initdb e ler a documentação verá `tick` com 13 colunas. Para efeito de manual, **o schema autoritativo é a união de `01-schema.sql` + DDL embutido em `banco.py`**. Há também a tabela `instrumentacao` (1 linha/minuto: `rtt_ponte_ns`, `rtt_p50_ns`, `rtt_p99_ns`, `offset_relogio_ns`, `ticks_no_minuto`, `snaps_no_minuto`, `gaps_acima_1s`, `versao`) que **só existe em `banco.py`**.

---

## 2.2 BOOK / DOM — o snapshot do livro

### 2.2.1 Entidade de domínio

`core/python/winbookcore/dominio/mercado.py:14`

```python
@dataclass(frozen=True, slots=True)
class Snapshot:
    """Um retrato do livro em um instante.

    `ladder` é uma tupla de `(Lado, preço_int, volume_int)`, ordenada
    bid do melhor para o pior e depois ask do melhor para o pior. Essa ordem
    é o contrato que o bookmap do app desenha de cima para baixo.

    `ts` é o instante local do recebimento; `t_recv_ns` é monotônico de
    recebimento e serve para deduplicar e medir latência.
    """

    ts: datetime
    t_recv_ns: int
    bid: float
    ask: float
    ladder: tuple[tuple[Lado, int, int], ...] = ()
    # ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) -----------------
    # O book nao tinha timestamp proprio nenhum ate agora. 0 = nao medido.
    t_ponte_ns: int = 0      # relogio da PONTE (Wine)
    t_commit_ns: int = 0     # relogio do COLETOR apos commit
    rtt_ponte_ns: int = 0    # RTT da ultima medicao

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    @property
    def valido(self) -> bool:
        """Book utilizável: tem os dois lados e não está cruzado.

        `bid >= ask` é dado inválido (mercado travado ou leitura rasgada).
        Mid negativo não pode entrar em zona, então também é inválido.
        """
        return bool(self.ladder) and 0 < self.bid < self.ask

    def ladder_por_nivel(self) -> dict[tuple[Lado, int], int]:
        """O book como `{(lado, preço): volume}` — o formato que o Estado usa."""
        return {(lado, preco): vol for lado, preco, vol in self.ladder}

    def por_lado(self) -> list[tuple[Lado, int, int]]:
        """Níveis ordenados para desenho: bid do melhor ao pior, ask idem."""
        bids = sorted((x for x in self.ladder if x[0] == Lado.BID),
                      key=lambda t: -t[1])
        asks = sorted((x for x in self.ladder if x[0] == Lado.ASK),
                      key=lambda t: t[1])
        return bids + asks
```

**`ladder` em memória:** `tuple[tuple[Lado, int, int], ...]` = `(lado, preço_INTEIRO, volume_INTEIRO)`.
**Atenção ao tipo:** no domínio, preço e volume do ladder são **`int`**, enquanto `bid`/`ask` são `float`. O `mid` pode ser fracionário (1000.5) e o preço do nível é inteiro.

### 2.2.2 DDL — formato de armazenamento

O book é gravado **achatado**: 10 linhas por snapshot (5 bids + 5 asks).

`core/sql/01-schema.sql:54`

```sql
-- ---------------------------------------------------------------- book ----
-- Snapshot do livro: 10 linhas por instante (5 bids + 5 asks).
-- CONVENÇÃO DO MT5 (importante, e fonte de bug se invertida):
--   lado = 2 -> ASK (venda),  e o preço vem em ordem DECRESCENTE
--   lado = 1 -> BID (compra), e o preço vem em ordem CRESCENTE
-- Portanto: melhor bid = max(preco) do lado 2; melhor ask = min(preco) do lado 1.
CREATE TABLE IF NOT EXISTS book (
    ts     timestamptz      NOT NULL,
    symbol text             NOT NULL,
    lado   smallint         NOT NULL,
    nivel  smallint,
    preco  double precision NOT NULL,
    volume double precision NOT NULL,
    -- ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) --------------
    -- O book nao tinha timestamp proprio nenhum. Repetido nas 10 linhas do
    -- snapshot: e o mesmo instante de captura. Mesmas regras do `tick`.
    t_recv_ns     bigint,
    t_ponte_ns    bigint,
    t_commit_ns   bigint,
    rtt_ponte_ns  bigint
);

SELECT create_hypertable('book', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '1 day');

CREATE INDEX IF NOT EXISTS book_sym_ts_idx ON book (symbol, ts DESC);
```

### 2.2.3 Semântica de `lado` — verificada, consistente

O comentário da DDL (`01-schema.sql:56-59`) está **correto** e bate com todo o resto do sistema:

```sql
-- CONVENÇÃO DO MT5 (importante, e fonte de bug se invertida):
--   lado = 2 -> BID (compra), e o preço vem em ordem DECRESCENTE
--   lado = 1 -> ASK (venda),  e o preço vem em ordem CRESCENTE
-- Portanto: melhor bid = max(preco) do lado 2; melhor ask = min(preco) do lado 1.
```

Confirmação cruzada em 5 lugares independentes:

| Fonte | Afirmação |
|---|---|
| `dominio/lado.py:6` | "`LADO_BID = 2` e `LADO_ASK = 1`. Não é escolha deste projeto: é a convenção do MT5" |
| `01-schema.sql:183` (COMMENT ON TABLE) | `'Snapshot do livro (5 bids + 5 asks). lado 2=bid, lado 1=ask.'` |
| `01-schema.sql:58` | `melhor bid = max(preco) do lado 2; melhor ask = min(preco) do lado 1` |
| `nucleo/tipos.ts:12` | "MT5 numera 1 = ASK (venda) e 2 = BID (compra). Inverter troca compra por venda no bookmap inteiro" |
| `componentes/formato.ts:1` | `/** lado 1 = ask, 2 = bid (convenção MT5). */` |

**Regra fixa:** `lado = 2 → BID`, `lado = 1 → ASK`. Não confundir com o `Tick.lado` (`lado_inferido`), que usa `+1`/`-1`/`0` — **escala diferente** (ver 2.1.4).

### 2.2.4 Tabela campo a campo (book)

| Domínio (`Snapshot`) | Coluna SQL | Tipo SQL | Nulo? | Semântica |
|---|---|---|---|---|
| atributo de `ladder[i][0]` | `lado` | `smallint` | NOT NULL | **2 = BID**, **1 = ASK** (convenção MT5). |
| atributo de `ladder[i][1]` | `preco` | `double precision` | NOT NULL | Preço do nível (inteiro na prática, múltiplo de 5). |
| atributo de `ladder[i][2]` | `volume` | `double precision` | NOT NULL | Volume parado no nível. |
| — | `nivel` | `smallint` | sim | Índice do nível 0-4 (profundidade). |
| `ts` | `ts` | `timestamptz` | NOT NULL | Instante de captura — **repetido nas 10 linhas**. |
| — | `symbol` | `text` | NOT NULL | Símbolo. |
| `t_recv_ns` | `t_recv_ns` | `bigint` | sim | Igual em todas as 10 linhas do snapshot. |
| `t_ponte_ns` | `t_ponte_ns` | `bigint` | sim | Idem. |
| `t_commit_ns` | `t_commit_ns` | `bigint` | sim | Idem. |
| `rtt_ponte_ns` | `rtt_ponte_ns` | `bigint` | sim | Idem. |
| — | **`versao`** | `text` | — | ⚠️ Só via `ALTER` em `banco.py`. |

**Não persistidos** (existem só em memória/contrato): `bid`, `ask`, `mid`, `spread` do `Snapshot` — são **derivados** da ladder ao ler (`max(preco) do lado 2` = bid, `min(preco) do lado 1` = ask).

### 2.2.5 `book_delta_v2` — o derivado

`core/sql/01-schema.sql:90`

```sql
-- --------------------------------------------------------- book_delta_v2 --
-- Diferença entre dois snapshots consecutivos, por preço.
-- `evento` classifica a mudança:
--   vol_up       -- volume subiu em preço que já estava na janela (reforço)
--   vol_down     -- volume caiu em preço que já estava na janela (consumo OU cancelamento)
--   entrou_janela-- preço novo apareceu na janela de 5 níveis
--   saiu_janela  -- preço saiu da janela
-- ATENÇÃO: vol_down NÃO distingue execução de cancelamento. Separar exige
-- reconciliar com a fita (tick).
CREATE TABLE IF NOT EXISTS book_delta_v2 (
    ts        timestamptz      NOT NULL,
    symbol    text             NOT NULL,
    lado      smallint,
    preco     double precision NOT NULL,
    vol_antes double precision,
    vol_agora double precision,
    delta     double precision,
    evento    text
);
```

### 2.2.6 `book_seg` — agregado de 1 segundo

`core/sql/01-schema.sql:165`

```sql
-- ------------------------------------------------------------- book_seg ---
-- Agregado de um segundo de book. É o que o core grava em lote.
--
-- NOME: `book_seg`, não `book_1s`. O nome `book_1s` já existia no banco legado
-- como VIEW do projeto antigo, e reaproveitá-lo criaria duas coisas diferentes
-- com o mesmo nome (uma view lá, uma tabela aqui). `book_seg` evita a colisão.
CREATE TABLE IF NOT EXISTS book_seg (
    ts        timestamptz      NOT NULL,
    symbol    text             NOT NULL,
    bid       double precision NOT NULL,
    ask       double precision NOT NULL,
    mid       double precision NOT NULL,
    nivel_bid double precision,
    nivel_ask double precision,
    vol_bid   double precision,
    vol_ask   double precision,
    n_snap    integer
);
```

Entidade correspondente, `dominio/mercado.py:102`:

```python
@dataclass(frozen=True, slots=True)
class AgregadoSegundo:
    """Resumo de um segundo de book/tick — o que vai para a tabela `book_seg`.

    Existe para o replay não precisar reprocessar 10 snapshots por segundo.
    `nivel_bid`/`nivel_ask` são o preço MÉDIO ponderado por volume de cada
    lado; `vol_bid`/`vol_ask` são volume agressivo do segundo.
    """

    ts: int
    bid: float
    ask: float
    mid: float
    nivel_bid: float = 0.0
    nivel_ask: float = 0.0
    vol_bid: int = 0
    vol_ask: int = 0
    n_snap: int = 0
```

Tradução no adaptador (`adaptadores/postgres.py:35`):

```python
def _agregado_como_dict(a: AgregadoSegundo) -> dict:
    """`AgregadoSegundo` -> as colunas de `book_seg` que o Gravador espera."""
    return {
        "ts": a.ts, "bid": a.bid, "ask": a.ask, "mid": a.mid,
        "nivel_bid": a.nivel_bid, "nivel_ask": a.nivel_ask,
        "vol_bid": a.vol_bid, "vol_ask": a.vol_ask, "n_snap": a.n_snap,
    }
```

---

## 2.3 Contrato WebSocket (o "book" que o app recebe)

O app não lê o banco: consome um push a cada 100 ms. O formato é o do livro inteiro montado por `montar_estado`.

### 2.3.1 Envelope e comandos — `core/python/winbookcore/servidor_ws.py:3`

```
    push  a cada 100 ms:
        {"tipo":"estado","dados":{ts,mid,ladder,zonas,pernadas,alvo,stop,
                                  posicao,trades,stats,sigma,ponte,...}}
      - `ts` em SEGUNDOS (contrato.js descarta a mensagem sem ts);
      - `ponte` = "desligada"|"ligando"|"ligada": estado da leitura do MT5.
      - `pernadas` e CONTAGEM (contrato.js faz num(d.pernadas, 0));
      - `ladder` = [[lado, preco, volume], ...] com lado 1=ask, 2=bid;
      - `zonas` = [[lo, hi], ...];
      - `posicao` = {entrada, direcao, alvoPreco, stopPreco} ou null;
      - `sigma` >= 0 ou null — `num(d.sigma)` precisa existir.
    recebe:
        {"cmd":"ligar","modo":"paper"|"real","confirmacao":"..."}
            abre a ponte MT5 e autoriza a estrategia (o ack vem DEPOIS);
        {"cmd":"parar"}
            fecha as conexoes e as threads de leitura.
        {"cmd":"ping"} -> {"tipo":"pong"}
```

> ⚠️ O docstring do `servidor_ws.py` está **desatualizado** quanto a `ponte`: hoje `publicar_estado.py:67` envia **booleano** (`estado_a9.get("ponte") == "ligada"`) e o texto vai em `ponte_estado`. O comentário no próprio código confirma a mudança:
> ```python
> # CONTRATO: `ponte` é LIGA/DESLIGA (boolean). Antes ia o texto interno
> # (desligada|ligando|ligada) e o app tratava texto; a faixa de aviso
> # chegou a acender com tudo funcionando.
> "ponte": estado_a9.get("ponte") == "ligada",
> "ponte_estado": estado_a9.get("ponte", "ligada"),
> ```

### 2.3.2 Montagem do payload — `aplicacao/publicar_estado.py:33`

```python
def montar_estado(snap: Snapshot | None, estado_a9: dict, agressao: tuple[int, int],
                  stats_coleta: dict, stats_arquivo: dict,
                  ciclo_ms: float = 0.0, ciclos: int = 0,
                  relogio: Relogio | None = None,
                  volume_agressao: tuple[float, float] | None = None) -> dict:
    """Dict completo do contrato. Puro: não toca em I/O."""
```

Campos emitidos (ordem real do `return`):

| Campo | Tipo JSON | Semântica |
|---|---|---|
| `ts` | `number` (s) | `snap.ts.timestamp()` — **segundos**, não ms. Sem ele o app descarta o frame. |
| `mid` | `number \| null` | `(bid+ask)/2` do snapshot. |
| `bid`, `ask` | `number \| null` | Melhores do livro. |
| `spread` | `number \| null` | `ask - bid`. |
| `ladder` | `[[int, int, int], ...]` | `[[lado, preco, vol]]`, **bid do melhor ao pior, depois ask do melhor ao pior**. |
| `zonas` | `[[lo, hi], ...]` | Faixas `lo <= hi` (não é `[preço, preço]`). |
| `pernadas` | `int` | **Contagem** de pernadas, não a lista. |
| `pernada_mediana` | `number \| null` | p50 das amplitudes. |
| `alvo`, `stop` | `number \| null` | p60 / p30 das pernadas. |
| `posicao` | `{entrada, direcao, alvoPreco, stopPreco} \| null` | Posição aberta. |
| `trades` | `Trade[]` | Últimos 30. |
| `stats` | `{n, total, mediana, acerto}` | Estatísticas da sessão. |
| `sigma` | `number \| null` | Desvio do mid na janela. |
| `ponte` | `bool` | `true` = lendo o MT5. |
| `ponte_estado` | `string` | `desligada \| ligando \| ligada`. |
| `ativo` | `bool` | A regra está autorizada a decidir. |
| `modo` | `string` | `paper \| real`. |
| `ponte_erro` | `string \| null` | Erro da ponte. |
| `agressao` | `[int, int]` | **Contagem** de negócios (compra, venda) — o que a REGRA usa. |
| `volAgressivo` | `{compra: number, venda: number}` | **Volume real** negociado — o que o bookmap DESENHA. |
| `coleta` | `dict` | Contadores de coleta. |
| `arquivo` | `dict` | Contadores do gravador. |
| `motor` | `{ciclo_ms, ciclos}` | Telemetria do laço. |
| `erro` | `string \| null` | Último erro da sessão. |
| `sem_dado_s` | `number \| null` | Segundos desde o último snapshot (detecta mercado fechado com tudo "verde"). |

> **Duas unidades diferentes de propósito** (`publicar_estado.py:72`):
> ```python
> #   `agressao`     = CONTAGEM de negócios — é o que a REGRA usa
> #                    (`AGRESSAO_MIN=50`, `FATOR=1.5`: A9 medido assim);
> #   `volAgressivo` = VOLUME real negociado — é o que o bookmap DESENHA.
> # Antes `volAgressivo` repetia a contagem: o painel mostrava ~2x o
> # volume real que existe na fita (medido 19/11: 319 vs 151).
> ```

### 2.3.3 Tipo TypeScript — `app/src/nucleo/tipos.ts`

```typescript
export const LADO_ASK = 1 as const;
export const LADO_BID = 2 as const;

// [lado, preco, volume] — 1 = ask, 2 = bid.
export type LadoMT5 = typeof LADO_ASK | typeof LADO_BID;
export type Celula = [lado: LadoMT5, preco: number, volume: number];
export type Ladder = Celula[];

// [lo, hi] — semantica de FAIXA (lo <= hi). Nao e [preco, preco].
export type Zona = [lo: number, hi: number];

export interface Trade {
  entrada: number | null;
  saida: number | null;
  pnl: number | null;
  motivo: string;
  dur: number | null;
}

export interface Stats {
  n: number;
  total: number;
  mediana: number;
  acerto: number;
}

export interface Posicao {
  entrada: number;
  direcao: number;
  alvoPreco: number | null;
  stopPreco: number | null;
}

export interface VolAgressivo {
  compra: number;
  venda: number;
}

export interface EstadoWS {
  ts: number; // segundos (hora do servidor MT5, GMT-3)
  mid: number | null;
  ladder: Ladder;
  zonas: Zona[];
  pernadas: number;
  alvo: number | null;
  stop: number | null;
  posicao: Posicao | null;
  trades: Trade[];
  stats: Stats;
  sigma: number | null;
  ativo: boolean;
  modo: string; // 'paper' | 'real' — normalizado em minusculo
  ponte: boolean;
  ponteErro: string | null;
  semDadoS?: number | null;
  volAgressivo: VolAgressivo | null;
}

export interface EnvelopeWS {
  tipo: 'estado'
  dados: EstadoWS
  bruto?: Record<string, unknown>
}

// O que chega de fora, ainda nao confiavel. `numero` aceita string/Decimal.
export type Bruto = Record<string, unknown> | null | undefined;
export type NumeroBruto = number | string | null | undefined;
```

**Diferença de nome:** o core manda `ponte_erro` e `sem_dado_s` (snake_case); o normalizador do app expõe `ponteErro` e `semDadoS` (camelCase). O `EstadoWS` é o formato **depois** de `contrato.ts`.

---

## 2.4 VOLUME PROFILE — POC / VAH / VAL / HVN / LVN

**Estado atual: só existe em `research/`, NÃO no core.** Não há tabela no banco, não há cálculo no caminho de decisão. É produzido offline e consumido pelo modo replay do app.

### 2.4.1 Binning — `research/etapa2_volume_profile.py:1`

```
PRINCIPIO
    Cada negocio tem preco e volume. Volume inteiro vai para o preco onde ocorreu.
    Nenhum volume e rateado entre niveis. Nenhuma interpolacao.

FONTE ...... wbl-db / tick, symbol WINZ26, filtro preco %% 5 = 0
JANELA ..... 2026-11-16 .. 2026-11-19
```

**Não há binning.** O bin é o **preço negociado exato**, já na grade de 5 pontos do WIN (`TICK = 5.0`, filtro `(last::bigint % 5) = 0`). É um volume-at-price puro:

```python
TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19")
TICK = 5.0
SAIDA = "/tmp/volume_profile.json"
```

```python
def perfil(ticks):
    """Volume at price a partir de negocios. Sem rateio.

    Retorna dict com: vol_por_preco, compra, venda, delta, total.
    """
    vol = defaultdict(float)
    compra = defaultdict(float)
    venda = defaultdict(float)
    sem_lado = defaultdict(float)
    for _ts, preco, v, lado in ticks:
        vol[preco] += v
        if lado > 0:
            compra[preco] += v
        elif lado < 0:
            venda[preco] += v
        else:
            sem_lado[preco] += v
    delta = {p: compra.get(p, 0.0) - venda.get(p, 0.0) for p in vol}
    return {
        "vol_por_preco": dict(vol),
        "compra": dict(compra),
        "venda": dict(venda),
        "sem_lado": dict(sem_lado),
        "delta": delta,
        "total": sum(vol.values()),
        "n_trades": len(ticks),
    }
```

> Contraste: o *bookmap* usa binning (`bookmap_cells.py`: "o bin é 1 SEGUNDO x 2,5 pts (meio tick do WIN), e o valor é o volume MÁXIMO do nível naquele segundo"). O **Volume Profile não usa** — é volume executado por preço exato.

### 2.4.2 Cálculo de POC/VAH/VAL — `zonas()`

`research/etapa2_volume_profile.py:99`

```python
def zonas(p, pct_valor=70.0):
    """Value Area pelo metodo classico (expansao a partir do POC).

    POC  = preco de maior volume negociado.
    VAH  = limite superior da Value Area.
    VAL  = limite inferior.
    HVN  = pico local com volume >= 2.0x a media por preco, com vizinhanca
           de +-3 precos (15 pontos) monotonica em direcao ao pico.
    LVN  = vale local com volume <= 0.4x a media, mesma vizinhanca.
    """
    vol = p["vol_por_preco"]
    if not vol:
        return None
    precos = sorted(vol)
    total = sum(vol.values())
    poc = max(vol, key=lambda k: vol[k])

    meta = total * pct_valor / 100.0
    acum = vol[poc]
    lo = hi = precos.index(poc)

    while acum < meta and (lo > 0 or hi < len(precos) - 1):
        v_baixo = vol[precos[lo - 1]] if lo > 0 else -1
        v_cima = vol[precos[hi + 1]] if hi < len(precos) - 1 else -1
        if v_cima >= v_baixo and hi < len(precos) - 1:
            hi += 1
            acum += vol[precos[hi]]
        elif lo > 0:
            lo -= 1
            acum += vol[precos[lo]]
        else:
            break

    val, vah = precos[lo], precos[hi]
    ...
    return {
        "poc": poc, "vah": vah, "val": val,
        "cobertura_va_pct": 100.0 * acum / total,
        "n_precos": len(precos),
        "preco_min": precos[0], "preco_max": precos[-1],
        "hvn": sorted(hvn), "lvn": sorted(lvn),
        "media_vol_por_preco": media,
    }
```

**Regra de binning da Value Area:** expansão a partir do índice do POC, sempre escolhendo o vizinho de **maior volume** (empate → sobe). Para quando acumulado ≥ `70%` do total. `VAL`/`VAH` são preços, não índices.

**HVN/LVN** (linhas 139-155): janela de ±3 preços; HVN exige `v >= 2.0 * media` e monotonia dos dois lados (ou `v >= 3.0*media` sem monotonia); LVN exige `v <= 0.4 * media` (ou `<= 0.2*media`).

### 2.4.3 Anti-look-ahead — perfil estático × developing

```
REGRA ANTI-LOOK-AHEAD (obrigatoria)
    - `perfil_estatico(dia D)` = perfil completo de D. Pode ser usado para
      formar zonas que valem para D+1. NUNCA para D.
    - `developing(dia D, t)` = perfil acumulado usando SOMENTE ticks com ts <= t.
    Toda avaliacao intraday usa `developing`, jamais o estatico do proprio dia.
```

```python
def perfil_developing(ticks, ate_ts):
    """Perfil acumulado usando SOMENTE ticks com ts <= ate_ts."""
    return perfil([t for t in ticks if t[0] <= ate_ts])
```

### 2.4.4 Contrato do que vai para o app — `componentes/Replay.tipos.ts`

```typescript
/** Referências de Volume Profile do dia ANTERIOR (congeladas). */
export interface RefVolume {
  poc: number;
  hvn: number[];
  lvn: number[];
}

/**
 * Perfil DESENVOLVIDO: um ponto a cada ~30 s, recalculado só com o volume
 * acumulado ATÉ aquele instante. O POC se move conforme o dia se forma —
 * diferente do `refDia`, que é fixo e vem do pregão anterior.
 *
 * Nunca contém informação futura: no instante T, só entram negócios ≤ T.
 */
export interface PontoPerfil {
  ts: number;
  poc: number;
  hvn: number[];
  lvn: number[];
}
```

> **Note a assimetria:** o app recebe `poc`, `hvn`, `lvn` — **não recebe `vah`/`val`**. VAH/VAL só existem no JSON de `/tmp/volume_profile.json` (etapa2) e nos scripts que os imprimem. O gerador de replay (`exporta_replay.py::perfil_dev`) emite `{ts, poc, hvn, lvn}`.
> **No `RefVolume`** (dia anterior) também não há `val`/`vah`.

---

## 2.5 SINAIS / ORDENS / POSIÇÃO

Não há dataclass de `Sinal` nem de `Ordem`. O modelo é **`dict` puro com chaves convencionadas** dentro de `SessaoA9`.

### 2.5.1 Estado da posição — `aplicacao/sessao.py:263`

```python
        agora = self._relogio()
        self.posicao = {
            "abre": agora,
            "entrada": mid,
            "direcao": direcao,
            "borda": borda,
            "alvo": alvo,
            "stop": stop,
            "alvoPreco": mid + direcao * alvo,
            "stopPreco": mid - direcao * stop,
        }
```

### 2.5.2 EVENTO de entrada — `aplicacao/sessao.py:273`

```python
        return {
            "evento": "entrada",
            "ts": agora,
            "direcao": direcao,
            "entrada": mid,
            "borda": borda,
            "alvo": round(alvo, 1),
            "stop": round(stop, 1),
            "comp": comp,
            "vend": vend,
            "modo": self.modo,
        }
```

### 2.5.3 EVENTO de saída / trade fechado — `aplicacao/sessao.py:286`

```python
    def _gerencia(self, mid: float) -> dict | None:
        p = self.posicao
        if p is None:
            return None
        av = (mid - p["entrada"]) * p["direcao"]
        bruto = motivo = None
        if av >= p["alvo"]:
            bruto, motivo = p["alvo"], "alvo"
        elif av <= -p["stop"]:
            bruto, motivo = -p["stop"], "stop"
        if bruto is None:
            return None
        pnl = bruto - CUSTO
        agora = self._relogio()
        trade = {
            "entrada": p["entrada"],
            "saida": mid,
            "direcao": p["direcao"],
            "bruto": bruto,
            "pnl": round(pnl, 1),
            "motivo": motivo,
            "abre": p["abre"],
            "fecha": agora,
            "dur": int(round(agora - p["abre"])),
        }
        self.trades.append(trade)
        self.posicao = None
        return {"evento": "saida", **trade, "modo": self.modo}
```

### 2.5.4 Tabela campo a campo dos eventos

| Campo | Tipo Python | Presente em | Semântica |
|---|---|---|---|
| `evento` | `str` | ambos | `"entrada"` \| `"saida"`. Discriminante. |
| `ts` | `float` | entrada | Segundos do relógio injetado. |
| `entrada` | `float` | ambos | Mid de entrada. |
| `saida` | `float` | saída | Mid de saída. |
| `direcao` | `int` | ambos | `+1` compra, `-1` venda. |
| `borda` | `float` | entrada | Borda da zona tocada (`hi` ou `lo`). |
| `alvo`, `stop` | `float` (1 casa) | entrada | p60 / p30 das pernadas. |
| `comp`, `vend` | `int` | entrada | **Contagem** de negócios na janela de 30 s. |
| `bruto` | `float` | saída | Pontos brutos (alvo ou stop). |
| `pnl` | `float` (1 casa) | saída | `bruto - CUSTO` (CUSTO=7.5). |
| `motivo` | `str` | saída | `"alvo"` \| `"stop"`. |
| `abre`, `fecha` | `float` | saída | Timestamps. |
| `dur` | `int` | saída | Segundos inteiros. |
| `modo` | `str` | ambos | `paper` \| `real`. |

### 2.5.5 Payload de ordem — a porta

`portas/saidas.py:21`

```python
class ExecutorDeOrdem(Protocol):
    """Manda ordem de verdade. Nunca levanta: falha vira `ResultadoOrdem(ok=False)`."""

    def enviar(self, etapa: str, direcao: int, volume: float,
               preco: float, symbol: str) -> ResultadoOrdem: ...
```

`ResultadoOrdem` — `dominio/mercado.py:122`:

```python
@dataclass(frozen=True, slots=True)
class ResultadoOrdem:
    """O que voltou do executor. Nunca levanta: falha é dado, não exceção."""

    etapa: str
    ok: bool
    detalhe: str | None = field(default=None)
```

Chamada real — `aplicacao/decidir_entrada.py:42`:

```python
    def _aplica_ordem(self, evento: dict) -> None:
        executor = self.executor
        if executor is None:
            return
        etapa = evento["evento"]
        direcao = evento["direcao"]
        # Entrada e saída usam o preço corrente da sessão: no modelo do A9 a
        # saída fecha a mercado no mid em que a condição disparou.
        preco = evento["entrada"] if etapa == "entrada" else evento["saida"]
        try:
            r = executor.enviar(etapa, direcao, VOLUME_POR_TRADE,
                                preco, self.sessao.simbolo)
```

### 2.5.6 DDL da tabela `trade` (auditoria)

`core/sql/01-schema.sql:110`

```sql
-- ------------------------------------------------------------- trades -----
-- Trades executados pelo core (paper e real), para auditoria.
-- `modo` separa simulação de dinheiro real: nunca misturar as duas séries
-- numa análise de performance.
CREATE TABLE IF NOT EXISTS trade (
    id          bigserial PRIMARY KEY,
    aberto_em   timestamptz      NOT NULL,
    fechado_em  timestamptz,
    symbol      text             NOT NULL,
    modo        text             NOT NULL DEFAULT 'paper',
    direcao     smallint         NOT NULL,
    entrada     double precision NOT NULL,
    saida       double precision,
    alvo        double precision,
    stop        double precision,
    bruto       double precision,
    liq         double precision,
    motivo      text,
    ticket      bigint,
    duracao_s   double precision
);

CREATE INDEX IF NOT EXISTS trade_aberto_idx ON trade (aberto_em DESC);
CREATE INDEX IF NOT EXISTS trade_modo_idx ON trade (modo, aberto_em DESC);
```

### 2.5.7 DDL da tabela `zona`

`core/sql/01-schema.sql:135`

```sql
-- ------------------------------------------------------------- zonas ------
-- Regiões de preço onde o mid passou tempo acima do normal (densidade de
-- tempo). Persistidas porque a pesquisa precisa saber se uma zona de ontem
-- ainda vale hoje — pergunta que o backtest faz e o tempo real não pode.
CREATE TABLE IF NOT EXISTS zona (
    id        bigserial PRIMARY KEY,
    symbol    text             NOT NULL,
    sessao    date             NOT NULL,
    preco_lo  double precision NOT NULL,
    preco_hi  double precision NOT NULL,
    tempo_s   double precision,
    densidade double precision,
    volume    double precision,
    criada_em timestamptz      NOT NULL DEFAULT now()
);
```

### 2.5.8 Como a zona é calculada — `dominio/a9.py:115`

```python
def zonas_de(mids):
    """Zonas por densidade de tempo: preços onde o mid passou > 1.5x a média.

    PORTE LITERAL de `zonasDe()` do estrategia.js. Dois comportamentos do
    original que parecem bug mas estão fixados por teste ...
    """
    if not mids:
        return []
    cont = {}
    for m in mids:
        p = arredonda_tick(m)
        cont[p] = cont.get(p, 0) + 1
    if not cont:
        return []
    vals = list(cont.values())
    media = sum(vals) / len(vals)
    fortes = sorted(p for p, n in cont.items() if n > media * 1.5)
    zonas = []
    atual = []
    for p in fortes:
        if atual and p - atual[-1] > TICK * 2:
            zonas.append([min(atual), max(atual)])
            atual = []
        atual.append(p)
    if atual:
        zonas.append([min(atual), max(atual)])
    return [z for z in zonas if z[1] - z[0] >= TICK * 2]
```

### 2.5.9 Decisão de entrada — `dominio/a9.py:162`

```python
def decisao_entrada(mid, comp, vend, zonas, alvo, stop):
    """Devolve (dir, borda) ou (0, None). Porte de `procuraEntrada()`.

    dir = +1 quando o mid está na borda de CIMA da zona com compra >= 1.5x
    venda; dir = -1 na borda de BAIXO com venda >= 1.5x compra.
    """
    if comp + vend < AGRESSAO_MIN:
        return 0, None
    if alvo is None or stop is None:
        return 0, None
    for lo, hi in zonas:
        na_hi = abs(mid - hi) <= CAMPO
        na_lo = abs(mid - lo) <= CAMPO
        if not na_hi and not na_lo:
            continue
        if na_hi and comp >= vend * FATOR_AGRESSAO:
            return 1, hi
        if na_lo and vend >= comp * FATOR_AGRESSAO:
            return -1, lo
    return 0, None
```

### 2.5.10 Regra de ordenação de `ladder` no contrato

`aplicacao/publicar_estado.py:25`

```python
def _ladder_para_contrato(snap: Snapshot | None) -> list[list]:
    if snap is None:
        return []
    # bid do melhor para o pior, depois ask do melhor para o pior: a mesma
    # leitura de cima para baixo que o bookmap desenha.
    return [[int(lado), preco, vol] for lado, preco, vol in snap.por_lado()]
```

---

## 2.6 Contrato de replay em disco

`research/exporta_replay.py:386`

```python
        indice = {
            "dia": d,
            "symbol": SYM,
            "gerado": datetime.now().isoformat(timespec="seconds"),
            "refDia": refs.get(d),
            "perfilDev": dev,
            "blocos": blocos,
            "trades": trs,
        }
        (pasta / "indice.json").write_text(json.dumps(indice, indent=1))
```

Espelhado em `componentes/Replay.tipos.ts`:

```typescript
export interface Bloco {
  arquivo: string;
  inicio: string;
  fim: string;
  label: string;
  colunas: number;
  celulas: number;
  precoMin: number;
  precoMax: number;
  kb: number;
}

export interface Indice {
  dia: string;
  symbol: string;
  gerado: string;
  refDia: RefVolume | null;
  /** Perfil desenvolvido do próprio dia (~30 s por ponto). Pode faltar em JSON antigo. */
  perfilDev?: PontoPerfil[];
  blocos: Bloco[];
  trades: TradeA9[];
}

/** Marcador desenhado sobre o bookmap. */
export interface Marca {
  tipo: 'entrada' | 'saida' | 'stop' | 'alvo';
  ts: number;
  preco: number;
  direcao: 1 | -1;
  trade: TradeA9;
}
```

E a coluna do bloco — **a mesma do bookmap ao vivo** (`Bookmap.tipos.ts`):

```typescript
export interface Coluna {
  ts: number;
  mid: number | null;
  celulas: [LadoMT5, number, number][];
  compra: number;
  venda: number;
}
```

> `Replay.tipos.ts` é explícito: "A `Coluna` é a MESMA do bookmap ao vivo (`Bookmap.tipos.ts`): o componente não sabe se o dado veio do WebSocket ou de disco. Isso é deliberado — um formato só, dois produtores."

### 2.6.1 `TradeA9` — trade de replay

```typescript
/** Trade do A9, como o exportador grava. */
export interface TradeA9 {
  sessao_id: string;
  ordem_na_sessao: number;
  pontos_liquidos: number;
  risco_pts: number;
  entrada: number;
  saida: number;
  direcao: number;
  motivo: string;
  ts_entrada: string;
  ts_saida: string;

  // ── auditoria da reancoragem ──
  /** false = não havia book no instante; o preço é o do a9h2 e NÃO foi medido. */
  reancorado?: boolean;
  preco_orig?: number;
  saida_orig?: number;
  motivo_nao_reancorado?: string;
}
```

---

## 2.7 Configuração — o único schema com validação real

`core/python/winbookcore/infra/config.py:45`

```python
class Config(BaseSettings):
    """Tudo que o processo precisa saber do ambiente."""

    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    simbolo: str = Field(default="WINZ26", alias="WBL_SIMBOLO")
    mt5_host: str = Field(default="mt5", alias="MT5_HOST")
    mt5_port: int = Field(default=8001, alias="MT5_PORT")

    ws_host: str = Field(default="0.0.0.0", alias="WBL_WS_HOST")
    ws_port: int = Field(default=8765, alias="WBL_WS_PORT_CONTAINER")
    ws_max_msg_mb: int = Field(default=4, alias="WBL_WS_MAX_MSG")

    dsn: str | None = Field(default=None, alias="DSN")
    passo_s: float = Field(default=0.1, alias="WBL_PASSO_S")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    allow_trading: bool = Field(default=False, alias="MT5_ALLOW_TRADING")

    boot_modo: str = Field(default="paper", alias="WBL_BOOT_MODO")

    @field_validator("allow_trading", mode="before")
    @classmethod
    def _so_um_liga(cls, v: object) -> bool:
        """TRAVA DE DINHEIRO: só "1" liga."""
        if isinstance(v, bool):
            return v
        return str(v).strip() == "1"

    @field_validator("boot_modo")
    @classmethod
    def _so_paper_ou_real(cls, v: str) -> str:
        """Whitelist de dinheiro: só `real` exato passa; o resto vira paper."""
        return "real" if v.strip().lower() == "real" else "paper"
```

| Campo | Tipo | Env var | Default | Validação |
|---|---|---|---|---|
| `simbolo` | `str` | `WBL_SIMBOLO` | `WINZ26` | — |
| `mt5_host` | `str` | `MT5_HOST` | `mt5` | — |
| `mt5_port` | `int` | `MT5_PORT` | `8001` | coerção `int` |
| `ws_host` | `str` | `WBL_WS_HOST` | `0.0.0.0` | — |
| `ws_port` | `int` | `WBL_WS_PORT_CONTAINER` | `8765` | coerção `int` |
| `ws_max_msg_mb` | `int` | `WBL_WS_MAX_MSG` | `4` | coerção `int` |
| `dsn` | `str \| None` | `DSN` | `None` | — |
| `passo_s` | `float` | `WBL_PASSO_S` | `0.1` | coerção `float` |
| `log_level` | `str` | `LOG_LEVEL` | `INFO` | `.upper()` |
| `allow_trading` | `bool` | `MT5_ALLOW_TRADING` | `False` | **só `"1"` exato** |
| `boot_modo` | `str` | `WBL_BOOT_MODO` | `paper` | whitelist → `paper` na dúvida |

Objeto `frozen=True` (imutável após construção). `extra="ignore"` (o ambiente tem dezenas de vars alheias) — e o próprio código avisa que **isso não pega nome digitado errado**.

---

## 2.8 Inventário de divergências encontradas

| # | Onde | Problema | Impacto |
|---|---|---|---|
| 1 | `01-schema.sql` vs `banco.py:33` | `INSERT` usa coluna `versao`; a DDL do arquivo não a tem. Só existe via `ALTER TABLE` em runtime (`banco.py:68`). Tabela `instrumentacao` também só existe em `banco.py` (linha 85). | Médio — schema documentado ≠ schema efetivo. |
| 2 | `servidor_ws.py:8` | Docstring diz `ponte` = `"desligada"\|"ligando"\|"ligada"`; o código envia `bool` desde a mudança (`publicar_estado.py:67`), com o texto em `ponte_estado`. | Médio — docstring enganosa para novo integrador. |
| 3 | `winbookcore/estrategia.py` | Segunda cópia completa de `pct/zigzag/arredonda_tick/zonas_de/decisao_entrada` + `class MotorA9`. **É o que a suíte importa** — inclusive `test_paridade_js.py`, que é a garantia de paridade com `estrategia.js`. Uma correção em `dominio/a9.py` **não** é testada se o teste lê o legado. | **Alto** — a regra vive em dois lugares e o teste de paridade mede o lado errado. |
| 4 | `app/src/nucleo/__tests__/debug-conexao.test.ts` | Teste de diagnóstico que conecta no mock real na porta 8765. | Baixo — falha na suíte sem o mock no ar. |
| 5 | Volume Profile | `VAH`/`VAL` calculados em `etapa2` mas **não** propagados no contrato do app (`RefVolume`/`PontoPerfil` só têm `poc`, `hvn`, `lvn`). | Baixo — funcionalidade existe no research, não chega à tela. |
| 6 | `Tick.ladder` | No domínio o preço/volume do nível são **`int`**, mas `bid`/`ask` são `float` e o `mid` pode ter `.5` (97,1% dos mids, por `a9.py:108`). Comparar `mid` com preço de nível exige arredondar por `arredonda_tick` — sem isso o `abs(mid - hi) <= CAMPO` compare tipos diferentes. | Baixo — funciona porque `CAMPO=10` absorve o `.5`, mas é armadilha. |
