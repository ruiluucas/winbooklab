# Fase 0 (Frente A) — Catálogo e triagem dos testes do commit `821e5d4`

Data: 2026-12-25. Base de leitura: `821e5d4^` (o commit `821e5d4` **remove** estes arquivos; `git show 821e5d4:<path>` não existe no commit — os blobs foram lidos via `821e5d4^`, os mesmos hashes que `821e5d4` apagou).
Produção intocada; nada restaurado fora de `docs/auditoria_v3/`. Sem commit.

Escopo verificado por `git show 821e5d4 --name-status` (373 mudanças): **20 arquivos de teste/apoio fora de `research/`** — `core/tests` (5), `app/tests` (3), `app/src/**/*.test.*` (3), `app/scripts` (3: `teste_inibe_suspensao.py`, `teste_segundo_plano.js`, `smoke.js`), setups (2), configs (2: `pytest.ini`, `app/vitest.config.mts`), fixture (`dia.wbr`), 2 PNGs de UI. `research/harness/tests/*` (7 arquivos) ficam fora desta frente por decisão do plano (área `research/`).

IDs WBL: `docs/ESPECIFICACAO_DE_TESTES_E_AUDITORIA.md` §Entregável 3b (WBL-001..WBL-010).

---

## 1) Resumo por arquivo

| # | Arquivo (`821e5d4^`) | Nº testes (medido) | Alvo exercitado (imports/caminhos) | Dependências externas | WBL | Classe |
|---|---|---|---|---|---|---|
| 1 | `core/tests/test_canal_shm.py` | 13 `def test_` (0 parametrize) | `winbookcore.canal.comando.CanalArquivo/CanalComando`; `canal.servidor_shm.ServidorSHM`; `adaptadores.websocket.PublicadorWS` (dinâmico) | pytest, stdlib (`asyncio`, `os`), tmp_path; env `WBL_SHM`, `WBL_CANAL` | cobre zona 003/004 **sem testar** corrida/salto | **MISTO**: 12 APROVEITÁVEL + 1 SUSPEITO (`test_publicador_respeita_wbl_canal_ws`) |
| 2 | `core/tests/test_gatilhos_absorcao_exaustao.py` | 40 `def test_` (1 expande 2 → 41 casos) | `dominio.mercado.Snapshot`; `dominio.microestrutura.{LeituraFluxo,absorcao,exaustao,AGRESSAO_MIN_ABSORCAO}`; `dominio.rastreador.RastreadorMicroestrutura`; `dominio.lado.Lado` | pytest, stdlib (`datetime`) | WBL-009 (lado) | **MISTO**: 37 APROVEITÁVEL + 3 SUSPEITO; threshold D sem oráculo |
| 3 | `core/tests/test_canal_comando_layout.py` | 2 `def test_` | `core/canal/comando.py`, `canal/servidor_shm.py`, `_node_canal_probe.js` (escrito), `app/canal-comando.js` (via Node) | pytest, Node no PATH (`skipif`), subprocess, tmp_path | WBL-003/004 (layout; não corrida) | **MISTO**: 2 APROVEITÁVEL com revisão; 1 depende de `ServidorSHM` ter `comando` e de Node |
| 4 | `core/tests/test_proto_arquivo.py` | 2 `def test_` | `proto_gerado.winbook_pb2`, `proto_gerado.ponte_proto.{bytes_de_estado,estado_para_dict}` | pytest, stdlib | nenhum | **APROVEITÁVEL** |
| 5 | `core/tests/_node_canal_probe.js` | 0 (script auxiliar, 2 modos) | `app/canal-comando.js` (`EscritorCanal`, `LeitorCanal`) | Node 26, `node:path` | — | **APROVEITÁVEL** (helper) |
| 6 | `app/tests/test_fechar_tudo_mata_mt5.py` | 3 `def test_` | `app/main.js` (`PRAZO_LIMPEZA_MS`), `app/lib/stack.js` (`matarWine`, `wineserver -k`) | pytest, leitura de texto dos fontes (não executa JS) | nenhum | **OBSOLETO** (teste textual acoplado ao layout; aceita variante frágil) |
| 7 | `app/tests/test_launch_sem_notificacao.py` | 4 `def test_` | `app/launch.sh` (`fora()`, `notify-send`) | pytest, regex sobre shell | nenhum | **MISTO**: 3 APROVEITÁVEL + 1 SUSPEITO (`test_so_resta_a_notificacao_de_falha`, `== 1` conta chamada) |
| 8 | `app/tests/test_stack_estado.py` | 3 `def test_` | `app/lib/stack.js` (estado), `app/leitor-shm.js`, `/dev/shm/winbooklab` em cópia | pytest, Node, **Electron** (`/usr/lib/electron44/electron`), `/dev/shm/winbooklab` de produção | nenhum (mas toca SHM de produção) | **SUSPEITO** (exige `/dev/shm/winbooklab` real; `ELECTRON` hardcoded) |
| 9 | `app/scripts/teste_inibe_suspensao.py` | 0 (script, `sys.exit(main())`) | Electron + `busctl`/logind | Electron, busctl, DBus | nenhum | **OBSOLETO** (script manual de diagnóstico, não é teste) |
| 10 | `app/scripts/teste_segundo_plano.js` | 0 (`main()` do Electron) | Electron `BrowserWindow`, `app/src/componentes` | Electron, display gráfico | nenhum | **OBSOLETO** (script manual, não é teste; precisa de display) |
| 11 | `app/scripts/smoke.js` | 0 (script manual) | app Electron completo / umbral | Electron, display, core vivo | nenhum | **OBSOLETO** (smoke manual) |
| 12 | `app/src/componentes/componentes.test.tsx` | 145 `it/test` (30 describes) | 30+ componentes em `app/src/componentes/*` (`EstadoVazio`, `Bookmap*`, `LivroOfertas`, `CamadaVP`, `Painel*`, `Metricas`, `Tooltip`, `formato`, `FaixaAviso`, `ModalConfig`, `ModalFechar`, `Titlebar`) | vitest, jsdom, @testing-library/react+user-event+jest-dom, react, lucide-react | **WBL-009?** — ver abaixo (convenção só na apresentação); nenhum WBL do core | **SUSPEITO em parte** (UI; `sem_dado_s`/arranque congelam decisões de produto; 1/3 do arquivo é estilização de classe) |
| 13 | `app/src/hooks/hooks.test.tsx` | 19 `it/test` (5 describes aninhados) | `hooks/useChart.partes.decidirDesenho`, `hooks/useCanvas.useCanvas`, `hooks/useMercado.useMercadoComVersao`, `superficie.desenho`, `store/mercado`, `store/analise.volumeDoSegundo` | vitest, jsdom, @testing-library/react, react | nenhum | **APROVEITÁVEL** (com guarda de implementação: alguns asserem sobre `desenho`) |
| 14 | `app/src/nucleo/nucleo.test.ts` | 102 `it/test` (1 `.skip`) | `nucleo/{buffer,candles,contrato,estado,operacao,reconexao,proto,wbr,gerado/winbook}`, `hooks/useChart.partes` | vitest, protobufjs, `node:fs` (fixture `dia.wbr`) | **WBL-009 (paridade de lado)**, WBL-006/7 indireto? não | **MISTO**: maioria APROVEITÁVEL; **1 grupo SUSPEITO** (lado 1=ASK/2=BID como contrato único) |
| 15 | `app/src/test/setup.ts` | 0 | stubs: ResizeObserver, rAF, matchMedia, canvas 2D | vitest (`vi`), jsdom | — | APROVEITÁVEL (setup de jsdom; está no `vitest.config.mts` como `setupFiles`) |
| 16 | `app/src/teste/setup.ts` | 0 | `@testing-library/jest-dom/vitest`, `@testing-library/react` `render`, `afterEach(cleanup)`, `beforeAll` stubs (ResizeObserver, pointer capture, scrollIntoView) | vitest, @testing-library, react | — | APROVEITÁVEL (extra de helpers) |
| 17 | `app/vitest.config.mts` | 0 | alias `@`→`./src`; `environment: jsdom`; `globals: true`; `setupFiles: ['./src/test/setup.ts']`; `include: ['src/**/*.test.{ts,tsx}']` | vitest, vite | — | APROVEITÁVEL (config; `include` já cobre `nucleo.test.ts`) |
| 18 | `pytest.ini` | 0 | `testpaths = core, app/tests`; `workers = 4`; markers `integracao/lento`; `norecursedirs` | pytest; **`[rpytest]` é typo** (seção lida pelo pytest-xdist? não: `pytest.ini` real é `[pytest]`) | — | **SUSPEITO** (config inválida: `[rpytest]` não é seção reconhecida; `workers=4` não é opção do pytest) |
| 19 | `app/src/nucleo/__tests__/fixtures/dia.wbr` | fixture binária 37.672 B | lida por `nucleo.test.ts` (`wbr — leitor binário`) | nenhuma | — | APROVEITÁVEL (fixture golden vinda do próprio repo — **não** oráculo externo) |
| 20 | `app/teste-ui/conectado.png`, `desconectado.png` | 0 | screenshots | — | — | OBSOLETO (evidência de UI, não teste) |

Notas de contagem: `13 + 40 + 2 + 2 + 3 + 4 + 3 = 67` `def test_` em Python (41 casos em `test_gatilhos` por causa do `parametrize("ofi", [-1.0, -50.0])`); `145 + 19 + 102 = 266` casos JS/TS. Total 333 casos de teste.

Referências ao `pytest.ini`: o arquivo começa com `[rpytest]` (medido via `git show 821e5d4^:pytest.ini`), não `[pytest]`. Em pytest 9, um `pytest.ini` sem `[pytest]` gera `PytestConfigWarning: Unknown config option: ...` e **não aplica `testpaths`** — logo o `pytest` sem argumentos não coletaria `core/` nem `app/tests/`. `workers = 4` também não existe no pytest core (seria `-n 4` do xdist). Classificado SUSPEITO por não ser config utilizável como está.

---

## 2) Classificação com justificativa

### `core/tests/test_canal_shm.py` — 13 testes
Cobre a máquina de comando (`CanalArquivo` / `CanalComando`: publicar/ler/consumir, corpo maior que slot, arquivo ausente, despacho, idempotência por `(epoch,id)`, ping, exceção→ACK de erro) e o servidor (`ServidorSHM` sem socket, push, comando pela loop, `parar()` remove os arquivos, `PublicadorWS` por `WBL_CANAL`).

| teste | classe | justificativa |
|---|---|---|
| `test_escritor_e_leitor_concordam_byte_a_byte` | APROVEITÁVEL | regressão `CanalArquivo`; usa `tmp_path`, não `/dev/shm/winbooklab`. Observação: exercita o anel de comando, não o de estado (`shm.py`). |
| `test_corpo_maior_que_o_slot_e_recusado_sem_corromper` | APROVEITÁVEL | limite slot/corpo + `descartados` contado. |
| `test_leitor_em_arquivo_ausente_nao_explode` | APROVEITÁVEL | contrato "arquivo ausente ≠ erro". |
| `test_despachar_executa_e_responde_no_rsp` | APROVEITÁVEL | ida e volta comando/resposta. |
| `test_id_repetido_nao_reexecuta` | APROVEITÁVEL | P-IDEM: `(epoch,id)` não maior não reexecuta. Só testa mesmo payload; **não testa** payload diferente com mesmo `(epoch,id)` (critério P-IDEM do Entregável 4 pede conflito sinalizado). |
| `test_comando_que_levanta_vira_ack_de_erro` | APROVEITÁVEL | exceção → ACK `ok=false` com mensagem. |
| `test_ping_nao_chega_ao_tratar` | APROVEITÁVEL | `ping` responde `pong` sem chamar `tratar`. |
| `test_servidor_shm_publica_e_nao_abre_socket` | APROVEITÁVEL | `ServidorSHM` publica bytes protobuf e `host/porta is None`; usa `WBL_SHM` em `tmp_path` via monkeypatch. `sleep(0.4)` é temporal — risco de flake; manter com margem/retry. |
| `test_servidor_shm_executa_comando_pela_loop` | APROVEITÁVEL | comando pela tarefa assíncrona; polling 40×0.05s. |
| `test_parar_remove_os_arquivos` | APROVEITÁVEL | `parar()` remove `canal` e `canal.rsp`; verifica que core não cria `.cmd`. Toca atributo interno `s.comando.cmd.aberto/_abre_lado_leitura_se_preciso` — aprovável mas frágil a refactor. |
| `test_publicador_escolhe_shm_por_default` | APROVEITÁVEL | default do canal = SHM (`_servidor_base`). |
| `test_publicador_respeita_wbl_canal_ws` | **SUSPEITO** | `PublicadorWS` só usa `ServidorWS` se `WBL_CANAL=ws`; confirma `servidor` correto mas `porta=8765` é um detalhe de `WBL_TCP_PORT` que não testa o WebSocket (não exercita `ServidorWS` — só o nome da classe e `p._s.porta`). Teste de fumaça de dispatch; pode ser aproveitado como contrato de seleção, mas não prova o canal WS. |
| `test_tcp_nao_e_mais_um_canal` | APROVEITÁVEL | `WBL_CANAL=tcp` cai em SHM (regressão de remoção do TCP). |
| (ausente) | **GAP WBL-003/004** | nenhum teste exercita o anel de **estado** (`CanalSHM`, `app/leitor-shm.js`) nem releitura da seq depois do corpo, nem contagem de saltos. O arquivo testa só `comando.py`. Não é "suspeito" por defeito — é lacuna: a Fase 1 (frente B) deve criar o stress concorrente Python+Node. |

> Nota: **não há teste SHM como "fila de eventos"** neste arquivo. O comentário do docstring fala em "anel", mas os testes afirmam `l.ler() is None` após `consumir()` (latest-value). O que existe é a ausência de teste da corrida (WBL-003) e de saltos (WBL-004).

### `core/tests/test_gatilhos_absorcao_exaustao.py` — 40 testes (41 casos)
Exercita `microestrutura.absorcao/exaustao` via `LeituraFluxo` e `RastreadorMicroestrutura` (campos privados `_fluxo`, `_mids`, `_ultimo_q_*`, `_last_fire`, `_mid_ini_janela`). Usa `Lado.BID=2, Lado.ASK=1` em `Snapshot(ladder=...)` — o mesmo valor de `Lado` do domínio.

Classificação: **37 APROVEITÁVEL**, **3 SUSPEITO**.

- **SUSPEITO** — `test_topo_livro_usa_so_o_melhor_nivel`: verifica `_topo_livro` com ladder contendo `Lado.BID/BID/BID/ASK/ASK` e afirma `(p_bid,p_ask)==(167500,167505)` e `q_bid==40, q_ask==55`. Aqui `Lado.BID=2` é a convenção do domínio, **mas** o teste fixa a convenção numérica 1/2 sem contrastar com o agressor `Tick.lado ∈ {+1,-1,0}` (WBL-009). Passa a ser **regressão útil** se a frente D2 criar tipos separados; hoje acopla o teste ao valor literal.
- **SUSPEITO** — `test_base_anterior_usa_faixa_de_2_janelas`: assere `r._volumes() == (10.0, 0.0, 400.0, 0.0)` — prende a semântica de janelas [t-W,t] e [t-2W,t-W) e os nomes internos `_volumes`/`_fluxo`/`_ts_ultimo`. É regressão da implementação atual (que inclui `_preco_ini_e_fim` congelando `_mid_ini_janela`; ver achados adicionais do doc). Aproveitável só como teste de característica, com nota de que a semântica de janela é a "atual", não oráculo externo.
- **SUSPEITO** — `test_fluxo_guarda_duas_janelas`: assere `len(r._fluxo)==1 and r._fluxo[0][0]==t-1.0` após `_expira_fluxo()`; teste de estrutura interna (tamanho de deque) — frágil e sem valor de contrato.

Restantes (37): testam limiares de `absorcao`/`exaustao` (piso 250, queda 0.5, desequilíbrio 0.25, tolerância 15, ruptura 10, topo 5, impulso 5) e cooldown por tipo. **Atenção de escopo**: os thresholds D (150, 0.25, 0.5, 10, 5, 250) são escolha sem oráculo (Entregável 4, P-METAMORPHIC: "não arbitra parâmetros D"). Esses testes congelam valores atuais, não validam o valor "correto". Classifico os 37 como APROVEITÁVEIS **como regressão de característica** sob a condição de não serem lidos como oráculo; para P-METAMORPHIC faltam as relações (ex.: `absorção` monotônica em volume no mesmo lado).

### `core/tests/test_canal_comando_layout.py` — 2 testes
| teste | classe | justificativa |
|---|---|---|
| `test_comando_escrito_pelo_node_e_lido_pelo_python` | APROVEITÁVEL (com revisão) | layout Python↔Node no `.cmd`; `skipif` sem Node; `tmp_path`. Não toca `/dev/shm/winbooklab`. **Mas**: o teste afirma que o Python vê o **último** comando (`cmd=='ping'`, `id==3`) — isto é exatamente a semântica latest-value do anel; se algum dia o anel for "fila", o teste deve mudar. Hoje é contrato legítimo. |
| `test_resposta_do_python_e_lida_pelo_node` | APROVEITÁVEL (com revisão) | escreve `.rsp` e lê pelo Node; monta `CanalComando` com `ServidorSHM(...)` sem `iniciar()`. Usa `servidor.comando = CanalComando(nome=...).iniciar()` (atributo de instância) — depende de `ServidorSHM` ter atributo `comando`; verificar contra o código atual. |

Cobre layout (u64/u32, endian) mas **não** a corrida de leitura (WBL-003) nem saltos (WBL-004).

### `core/tests/test_proto_arquivo.py` — 2 testes
APROVEITÁVEL. `test_arquivo_atravessa_o_protobuf` (round-trip `bytes_de_estado`→`Envelope.ParseFromString`→campos `Arquivo`: `buffer/decisoes/descartados/conectado/gravados`) e `test_ida_e_volta_de_dict` (`estado_para_dict` devolve `buffer` e `gravados.book`). Não cobre WBL. É regressão de contrato proto; não usa oráculo externo (é a própria `ponte_proto` — golden de si mesmo, aceitável para round-trip, não para validação semântica).

### `app/tests/test_fechar_tudo_mata_mt5.py` — 3 testes
**OBSOLETO** como suíte de qualidade:
- `test_prazo_do_fechar_tudo_e_maior_que_o_compose_stop_medido` — regex `tudo'\s*\?\s*(\d+)\s*:\s*(\d+)` sobre `app/main.js`; afirma `com_tudo>=20000` e `sem_tudo<=5000`. Acopla teste a **forma** da expressão ternária (refactor legítimo → falha) e a números de negócio (15.456 ms). Valor de regressão só se mantido como guarda documentada; é "teste de texto".
- `test_matar_wine_nao_e_pulado_no_fechar_tudo` — regex sobre `app/lib/stack.js`: `"await matarWine()" in codigo` e `if (…fecharApp…) {…matarWine`. Na versão `821e5d4^`, `stack.js` tem `if (!opcoes.fecharApp && opcoes.comWine !== false) { passos.push({ peca: 'wine', ...(await matarWine()) }); }` — contém `matarWine` e `fecharApp`, satisfaz. Mas o teste é sensível a formatação.
- `test_wineserver_k_continua_sendo_o_mecanismo` — `"'wineserver', '-k'" in codigo or "wineserver -k" in codigo`. Verifica string.

Veredito: manter só como documentação de decisão; não entra na suíte nova.

### `app/tests/test_launch_sem_notificacao.py` — 4 testes
| teste | classe | justificativa |
|---|---|---|
| `test_nao_notifica_reconstrucao_do_renderer` | APROVEITÁVEL | proíbe a mensagem antiga no `launch.sh`. |
| `test_nao_notifica_instalacao_do_electron` | APROVEITÁVEL | proíbe outra mensagem antiga. |
| `test_so_resta_a_notificacao_de_falha` | **SUSPEITO** | `_chamadas` conta `notify-send -` e afirma `len==1`; exige que a única notificação esteja dentro de `fora()`. Se o `launch.sh` evoluir (notificação de aviso legítima), quebra; e a regex `fora\(\)\s*\{(.*?)^\}` depende de indentação. Também não distingue notificação de erro de falta de `notify-send` (`command -v`). |
| `test_falha_continua_saindo_com_codigo_de_erro` | APROVEITÁVEL | `exit 1` dentro de `fora()`. |

### `app/tests/test_stack_estado.py` — 3 testes
**SUSPEITO**:
- `_shm_temporario` **exige `/dev/shm/winbooklab` existir** (`raise AssertionError("pré-requisito: /dev/shm/winbooklab não existe — suba o core")`) e **copia de produção** (`shutil.copy2(real, alvo)`) — viola a regra da auditoria de nunca tocar/ler o `/dev/shm/winbooklab` de produção e torna o teste dependente de um core vivo. (A cópia é para `tmp_path`, não modifica o produtivo, mas o lê.)
- `MOTOR = shutil.which("electron") or RAIZ/node_modules/.bin/electron`; o terceiro teste usa Electron (`ELECTRON_RUN_AS_NODE=1`) e cai em `test_core_fresco_e_legivel_nao_fica_degradado` que depende do `leitor-shm.js` e de `estado().degradada`. `ESTADO` do Electron é difícil de isolar; se Electron não estiver instalado, o teste falha (não faz skip).
- Os dois primeiros testes dependem de `WBL_SHM_PATH` (suportado por `stack.js`) e de `mtime`; passam se houver arquivo. A asserção `noAr is False` para idade 600 s é contrato do `IDADE_MAX_SHM_MS=15000`.

Recomendação: **descartar** o arquivo na forma atual; se quiserem manter a sonda, reescrever com SHM construído em `tmp_path` (sem ler `/dev/shm/winbooklab`) e sem Electron (rodando com `node` — o bug de ESM só aparece no renderer Electron, mas isso é outro teste).

### `app/scripts/teste_inibe_suspensao.py`, `teste_segundo_plano.js`, `smoke.js`
**OBSOLETOS** para a suíte: são scripts manuais (usam `busctl`/DBus, Electron com display, core/ponte vivos), sem assertions de pytest/vitest; não devem entrar em CI. Servem como receita de diagnóstico (documentar em vez de restaurar).

### `app/src/componentes/componentes.test.tsx` — 145 testes
**SUSPEITO** como suíte de contrato; partes aproveitáveis como regressão de UI.
- Importa `../teste/setup` (não `../test/setup`) e `../nucleo/tipos`, componentes, `superficie`. Roda em jsdom.
- Muitos testes asserem detalhes de estilo/classe Tailwind (`expect(c).toContain('rounded')`, `not.toContain('rounded-[10px]')`, `data-tom`). Isso congela a **implementação visual**, não o comportamento — quebra em refactor visual e não valida significado.
- Há grupos de lógica pura altamente valiosos: `formato` (fmt/fmtP/fmtSinal/separarLadder), `derivarAviso` (8 testes — inclui `sem_dado_s null (book nunca chegou) não inventa aviso de parado`, `book subindo e tick ZERO = o bug de 23/11 é visível`, `tick subindo e book ZERO também é anomalia`, `reconexão > 0 vira aviso`, `buffer acumulado vira aviso`, `book parado com tick vivo`), `PainelStack — nada sobe sem clique` (5), `mensagemDaSubida` (6), `temVolumeDesenhavel` (5), `janela` (8), `arrasto` (4), `colunasDaJanela` (3), `índice do replay satisfaz o contrato TradeA9` (4), `veredito` (9), `números` (5), `saúde por fluxo` (5), `compatibilidade` (2), `yDoPreco`/`linhasVisiveis`/`CamadaVP`.
- `PainelMicroestrutura` (11) e `PainelStack` (6) exibem estado; não cobrem WBL (o IFR não aparece). `veredito`/`números` são da apresentação.
- Veredito: **APROVEITÁVEL apenas** os grupos de lógica pura (formato, FaixaAviso, geometria, PainelStack-parte, PainelTrades/TradeA9, veredito/números, saúde por fluxo, compatibilidade, PelnoMicroestrutura como snapshot) após revisão; **SUSPEITO/OBSOLETO** os que asserem classes Tailwind e estrutura DOM frágil.

### `app/src/hooks/hooks.test.tsx` — 19 testes
**APROVEITÁVEL** com nota:
- `decidirDesenho` (7): decide `completo`/`atualiza`/`setData` com base em candles; lógica pura.
- `useMercadoComVersao` (4): contrato de atualização; usa `renderHook` + `act`.
- `useCanvas` (2): "pintar que lança" — testa exceção no draw.
- `volumeDoSegundo` (6): lógica pura.
Sem WBL. Alguns testes importam `desenho` de `superficie` (implementação) — aceitável.

### `app/src/nucleo/nucleo.test.ts` — 102 testes (1 `.skip`)
**MISTO**: a maioria APROVEITÁVEL (buffer, candles, estado puro, operacao, reconexao, proto, wbr, `AgregadorCandles`, `volume`), com **1 grupo SUSPEITO** relevante a WBL-009:

- `contrato (tipos e armadilhas)` → `test('lado: 1 = ASK (venda), 2 = BID (compra) — inverter troca compra por venda')`: assere `LADO_ASK===1`, `LADO_BID===2`, `lado(2)===2`, `lado('bid')===2`, `lado('compra')===2`, `lado(1)===1`, `lado('ask')===1`, `lado('venda')===1`, `lado(3)===0`.
  - **Isto é a convenção WBL-009**: o mesmo `1` significa ASK no book e "compra" (agressor +1) em outro lugar. O teste **trava a convenção como contrato de UI** e não separa o tipo "agressor" do tipo "lado do book" (nem toca em `mt5_cliente.LADO_ASK/LADO_BID`). Como está, congela a colisão. Deve ser reescrito pela frente D2 com tipos distintos (`LadoBook.ASK` vs `Agressor.COMPRA`) — não deve ser restaurado literalmente como "contrato".
- `fixture dia.wbr`: golden lido do próprio repo (`nucleo/wbr.ts` lê `__tests__/fixtures/dia.wbr`); o Entregável 7 exige oráculo externo, não golden auto-gerado. Usar como regressão de característica, **não** como oracle de `wbr`/`gerar.py`.
- `Candle.mid* — mesmo valor, nome honesto` (7): ok, legado.
- `proto — Microestrutura no frame` (3): ok.
- 1 teste marcado `.skip` — não exercita.

### Setups e configs
- `app/src/test/setup.ts`: stubs jsdom (ResizeObserver, rAF, matchMedia, ctx canvas). **APROVEITÁVEL**; é o `setupFiles` do `vitest.config.mts`.
- `app/src/teste/setup.ts`: `@testing-library/jest-dom/vitest`, `render` com `TooltipProvider`, `cleanup`; **APROVEITÁVEL** (usado por `componentes.test.tsx`). Note duplicidade: dois setups com propósitos diferentes (`test/setup.ts` = stubs; `teste/setup.ts` = render helpers).
- `app/vitest.config.mts`: `include: ['src/**/*.test.{ts,tsx}']` cobre `componentes.test.tsx`, `hooks.test.tsx`, `nucleo.test.ts`; `environment: jsdom`; alias `@`; **APROVEITÁVEL**.
- `pytest.ini`: **SUSPEITO** — header `[rpytest]` (medido) em vez de `[pytest]`; `workers = 4` não é opção de pytest. Sem correção, `pytest` sem args não coleta `testpaths`.

---

## 3) Recomendação de aproveitamento como regressão

### Usar na Fase 0 real (portar para `docs/auditoria_v3/fase0_regressao/`, sem commit em produção)
1. `core/tests/test_proto_arquivo.py` — inteiro (2).
2. `core/tests/test_canal_shm.py` — 12 de 13 (excluir `test_publicador_respeita_wbl_canal_ws` ou marcar como smoke de seleção).
3. `core/tests/test_canal_comando_layout.py` + `_node_canal_probe.js` — inteiros (2), com guarda `pytest.importorskip("node")`? o arquivo já faz `skipif`.
4. `core/tests/test_gatilhos_absorcao_exaustao.py` — 37/40 (excluir/dividir os 3 SUSPEITO de estrutura interna: `test_base_anterior_usa_faixa_de_2_janelas`, `test_fluxo_guarda_duas_janelas`, `test_topo_livro_usa_so_o_melhor_nivel`). Renomear/notar como "característica (threshold D sem oráculo)".
5. `app/src/hooks/hooks.test.tsx` — inteiro (19), ressalvando os imports de implementação.
6. `app/src/nucleo/nucleo.test.ts` — 101/102; excluir/reescrever o teste de lado (WBL-009) e tratar `dia.wbr` como golden de característica.
7. `app/src/componentes/componentes.test.tsx` — só os grupos de lógica pura (formato, FaixaAviso, geometria, PainelStack-parte, TradeA9, veredito/números, saúde por fluxo, compatibilidade) (~50-60 testes); descartar de estilo/classe.
8. `app/src/test/setup.ts`, `app/src/teste/setup.ts`, `app/vitest.config.mts` — inteiros.
9. `app/tests/test_launch_sem_notificacao.py` — 3 de 4 (excluir `test_so_resta_a_notificacao_de_falha` ou reescrever para "não há notify-send fora de `fora()`").

### Descartar
- `app/tests/test_stack_estado.py` (lê `/dev/shm/winbooklab` real; Electron hardcoded) — reescrever na Fase 1 do zero.
- `app/tests/test_fechar_tudo_mata_mt5.py` (testes de texto).
- `app/scripts/{teste_inibe_suspensao.py, teste_segundo_plano.js, smoke.js}` (scripts manuais).
- `app/teste-ui/*.png`.
- `pytest.ini` na forma `[rpytest]`; reescrever como `[pytest]` (ou `pyproject.toml [tool.pytest.ini_options]`).

### Revisar / reescrever antes de usar
- `test_id_repetido_nao_reexecuta`: adicionar caso "mesmo `(epoch,id)` com payload diferente ⇒ conflito/rejeição" (P-IDEM).
- `test_publicador_respeita_wbl_canal_ws`: exercitar `ServidorWS` (nome/porta) e não só `p.canal`.
- `nucleo.test.ts` `lado(...)`: separar tipos agressor vs book (WBL-009 / D2); não reafirmar 1=ASK 2=BID como contrato único.
- Testes de `test_canal_shm.py` que usam `asyncio.sleep(0.4)`/`0.05×40`: adicionar `timeout`/determinismo (evitar flake em CI).
- `dia.wbr`: gerar novamente a partir de oráculo externo (Entregável 7) ou rotular como regressão de característica.

### O que falta criar (fora do escopo da triagem; Fase 1+)
WBL-001 (cursor com lote vazio), WBL-002 (lacuna ≠ coberto), WBL-003 (corrida SHM: reler seq antes/depois do corpo, Python+Node concorrente), WBL-004 (saltos de seq), WBL-005 (relógios ingest vs event), WBL-006/007/008 (oráculo Wilder V-A/V-B, `ifr_atual`, `None` fail-closed com `FILTRO_IFR=true`), WBL-009 (tipos separados agressor/book), WBL-010 (contrato Tick `.symbol`/`.sym` sem wrapper). Nenhum teste legado cobre 001..008, 010; só 009 e parcialmente 003/004 (layout).

---

## 4) Testes que cobrem WBL-001..WBL-010 (legado `821e5d4^`)

| WBL | Achado | Teste legado que cobre | Observação |
|---|---|---|---|
| WBL-001 | cursor avança com lote vazio | **nenhum** | ausência total (`test_canal_shm`, `test_gatilhos` não tocam `CursorDeRecuperacao`/`coletor`) |
| WBL-002 | lacuna confundida com cobertura | **nenhum** | idem |
| WBL-003 | corrida corpo alterado durante leitura | **parcial/indireto**: `test_canal_comando_layout.py` (round-trip layout, sem corrida) | não testa interleaving; **deve ser criado** na Fase 1 |
| WBL-004 | saltos de seq não contabilizados | **nenhum** | `leitor-shm.js` não é importado por nenhum teste (`test_stack_estado.py` só chama `estado()`) |
| WBL-005 | relógio ingest vs event | **nenhum** | nenhum teste de `mt5.py`/`ts`/`time_msc`/`t_recv_ns` |
| WBL-006 | sinal do IFR usa corpo vs Wilder | **nenhum** | nenhum teste importa `dominio/ifr.py` |
| WBL-007 | `ifr_atual` não incorpora candle | **nenhum** | idem |
| WBL-008 | IFR `None` não bloqueia gate | **nenhum** | nenhum teste de `bloqueia_por_ifr` / `FILTRO_IFR` |
| WBL-009 | convenções de lado colidem | **parcial**: `app/src/nucleo/nucleo.test.ts` (`lado: 1 = ASK (venda), 2 = BID (compra)`) e `core/tests/test_gatilhos_absorcao_exaustao.py` (`Lado.BID=2, Lado.ASK=1` em `test_topo_livro_usa_so_o_melhor_nivel`) | os dois **celebram** a convenção; nenhum contrasta com `Lado`/`agressor_compra` de `mt5_cliente.py` (`LADO_ASK=1/LADO_BID=2` int solto) |
| WBL-010 | wrapper mascara `.symbol`/`.sym` | **nenhum** | nenhum teste importa `adaptadores/postgres.py` ou usa `Tick` |

Resumo: cobertura legada de WBL = **0 completos**; 2 parciais (003 por layout; 009 por convenção reafirmada). 8 IDs sem qualquer teste.

---

## Correções de fato sobre o enunciado (grounding)
- `git show 821e5d4:<path>` retorna "caminho não existe" para todos os 20 arquivos: `821e5d4` **os apagou**. Leitura feita via `821e5d4^:` (conteúdo idêntico ao que `821e5d4` removeu; blobs confirmados por `git ls-tree 821e5d4^ core/tests/`).
- `pytest.ini` em `821e5d4^` é `[rpytest]`, não `[pytest]` — config suspeita.
- `app/leitor-shm.js` não é importado por nenhum teste legado (só executado indiretamente via `stack.estado()` no `test_stack_estado.py`, que depende de `/dev/shm/winbooklab` real).
- `core/tests` tem 5 arquivos; `app/tests` 3; `app/src/**/*.test.*` 3 (não 5); `app/scripts` 3 (não 2); setups 2; probe 1; configs 2 (`pytest.ini`, `app/vitest.config.mts`). Total 20 (fora de `research/` e dos 2 PNGs).

## Notas de esclarecimento (revisão 2026-12-25)

- **Por que `821e5d4^` (e não `821e5d4`):** `821e5d4` é o commit que **remove** os testes
  (`chore: remove research, testes, scripts, Makefile, comentarios...`). `git show 821e5d4:<caminho>`
  não existe para nenhum deles (`fatal: o caminho ... não existe em 821e5d4`). Os blobs estão no
  **parent** `821e5d4^` (hash `fba84f9`), e são exatamente os que `821e5d4` apagou
  (`git show 821e5d4 --name-status` lista `D`); por isso toda leitura foi `git show 821e5d4^:<path>`.
- **Preservação do artefato de mutação (Fase 8):** os 17 testes + config + 174 mutantes estavam só
  em `~/.hermes/profiles/quant/cache/scratch/mutcheck/` (cache com poda de 24h). Foi feito backup
  **apenas-cópia** (sem rodar mutação) em `docs/auditoria_v3/fase8_mutacao/backup_mutcheck/`:
  `test_risco.py` (17 testes), `pyproject.toml` (config mutmut), `risco.py` (sha256
  `a4ec4a3f…` = `core/dominio/risco.py`), `mutants/risco.py.spans` (177 spans = 174 + 3 orig),
  `mutants/risco.py.meta`, `mutants/mutmut-stats.json`. Fonte externa permanece em
  `~/.hermes/profiles/quant/cache/scratch/mutcheck/` (repontar no relatório de Fase 8).
- **`runs_manifest_10.jsonl` (+452 trials → `N_global=1.062`):** **não localizado** neste repo —
  `paralelo_10` não aparece em nenhum commit/objeto do histórico (`git rev-list --all` +
  `ls-tree`/`grep`; só existe `research/paralelo_teoria` em `4af135a`, com 610 linhas / 16
  manifestos). Fica registrado como **fonte prevista** do ledger Stage 0 (a incluir quando o
  arquivo existir): `research/paralelo_10/runs_manifest_10.jsonl` (452 trials) somando ao
  `runs_manifest.jsonl` de `4af135a` (610) → `N_global = 1062` para DSR/PBO, **não somar sem
  contagem verificada**.
