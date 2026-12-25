# WinBookLab — Especificação de Verificação, Testes e Auditoria Científica

Pesquisa de 10 frentes (v1, 2026-12-24 noite / 25). **Versão 3 — revisão crítica 2 incorporada**
(v2: 03 bloqueadores corrigidos + 10 pendências fechadas; v3: SHM latest-value, IFR None
fail-closed com filtro ligado, PBO computável≠informativo). Sem modificar
código de produção. Fontes por nível de evidência: **A** = código/teste/benchmark/paper lido
(com commit/tag + caminho + data), **B** = doc oficial, **C** = issue/discussão, **D** =
hipótese/recomendação derivada. O corpo da pesquisa está em `docs/research/` (9 relatórios,
2.389 linhas) — este arquivo é a síntese unificada e o índice dos 10 entregáveis.

Fontes: relatórios individuais em `docs/research/*.md` (metodologia, citações, evidência por item).
**Evidência A exige versão reproduzível:** commit/tag + caminho do arquivo + data de consulta
(cada linha do catálogo traz o caminho do artefato; a data de consulta é a da sessão, 2026-12-24).

---

## Entregável 1 — Catálogo de referências (≥15, verificáveis)

| Projeto/artigo | URL | Área | Metodologia | Evid. | Aplicabilidade WBL | Limitações |
|---|---|---|---|---|---|---|
| NautilusTrader | github.com/nautechsystems/nautilus_trader | trading engine | 413 Rust test files + 218 py, proptest, 25 cargo-fuzz, determinism `CanonicalReference` fingerprint, madsim/turmoil DST, Criterion benchmarks | A | **A referência**: a única com filosofia de teste escrita + executada | Gherkin 2 files só; formal verification "aspirational"; sem mutation testing |
| QuantConnect LEAN | github.com/QuantConnect/Lean | backtest | 852 `Tests/*.cs`, NUnit + `ExpectedStatistics` string regression (incl `OrderListHash`), 4-way CI shard, benchmark master-vs-PR | A | regression por golden string; cuidado com escape hatch `DataPoints != -1` | sem PBT/fuzz/mutation; determinismo opt-out por algoritmo |
| HftBacktest | github.com/nkaz001/hftbacktest | LOB replay | 22 `#[test]` Rust, 0 em `backtest/proc/*` (os 4 matching models), CI não roda cargo test | A+ | **antirreferência**: simulação sem teste próprio; útil só como fonte de modelos de fila/latência | praticamente não testado; replay não modela impacto de mercado (dizem eles) |
| vn.py | github.com/vnpy/vnpy | trading framework | 201 funções de teste (FakeGateway OMS routing, conversor de offset, fill-timing) | A | FakeGateway: substituição de exchange por objeto fake simples — padrão aplicável | sem risk-engine tests, sem benchmark; CI 1 job Windows |
| Backtrader | github.com/mementum/backtrader | backtest | 83 arquivos, tabelas golden, 1 teste de replay | A | golden-value tables | sem pytest config, sem CI (travis morto) |
| Zipline-reloaded | github.com/stefan-jansen/zipline-reloaded | backtest | fixture-heavy, `--reruns 2/5`, `TZ=UTC`+`PYTHONHASHSEED=0` num job CI só | A | determinismo por env em CI | tolerância a flake esconde flakiness |
| Freqtrade | github.com/freqtrade/freqtrade | crypto bot | testes de *bias detectors* como features (`test_biased_strategy`), exchanges mockadas parametrizadas, `--random-order`, `--longrun` | A | **antibiased**: teste que afirma que o detector detecta look-ahead | sem determinismo garantido, sem gate de cobertura |
| ABIDES | github.com/jpmorganchase/abides-jpmc-public | market sim | single-seed determinism, PRNG por agente, kernel ns, ITCH/OUCH, price-time priority + partial fills | A | modelo de eventos discretos determinístico | fee handling não exaustivo |
| OrderBook-rs | (repos学研究 de ordem) | LOB | propriedade de conservação, replay `OutcomeMismatch`, fee/notional checked arithmetic, modify rollback | A | **conservação + rollback**: testes de invariante que pegam o "epsilono de aritmética" | — |
| Bailey et al. PBO/CSCV | SSRN / Journal of Computational Finance 2016 DOI 10.21314/JCF.2016.322 | estatística | probability of backtest overfitting via CSCV | A (PDF) | protocolo estatístico WBL | **N=15 (nossa simulação) dá PBO com sd≈0,22 — computável para N≥2, mas "computável" ≠ "informativo": exploratório em N pequeno; "N<16 → n/a" era regra de ruído, não limite matemático** |
| Bailey & López de Prado DSR | JPM 40(5), SSRN 2460551 | estatística | Deflated Sharpe Ratio (corrige N trials + não-normalidade) | A (PDF) | dimensionar barra de "Sharpe real" | assume iid; convenção de anualização/capa anual tem armadilhas |
| Cont, Kukanov & Stoikov (OFI) | arXiv / J.Financial Econometrics 2014 | microestrutura | definição do Order Flow Imbalance | A | oráculo do `ofi()` | convenções de borda são escolha (B) |
| Wilder (1978) | livro "New Concepts in Technical Trading Systems" | indicador | RSI/IFR com RMA (suavização Wilder) | A | oráculo do IFR (`ifr.py`) | close-to-close; candles flat exigem convenção |
| Hypothesis | hypothesis.readthedocs.io | PBT | `RuleBasedStateMachine`, `@invariant`, shrinkage | A | propriedades de estado do WBL | learning curve; counterexample é input, não probabilidade |
| MacIver heap / depthforge bug log | github.com/DRMacIver; depthforge BUGS.md | PBT | bugs achados pelos próprios testes, com shrink reproduzível | A | prova de que stateful acha bug que comparação de estado não acha | — |
| StrykerJS | stryker-mutator.io | mutação TS/JS | mutation testing JS/TS | A | frontend crítico (se houver lógica) | runtime |
| mutmut / cosmic-ray | mutmut 3.10.0; cosmic-ray (pip) | mutação Python | mutation score interpretação | A | verificado **neste repo** (abaixo) | ver Entregável 8 — 77 sobreviventes **não classificados** |
| Hsueh et al. (1997) | DOI 10.1109/2.585157 | fault injection | taxonomia | A | S1–S18 do relatório de reliability | — |
| FoundationDB SIGMOD 2021 | ACM DOI 10.1145/3477132.3483569 | DST | deterministic simulation testing | B | simulação determinística de falhas | — |
| LOBSTER | lobsterdata.com | dataset LOB | message + level-10 NASDAQ | B | reconstrução/replay | pago, sem licença aberta |
| FI-2010 | (dataset) | dataset | forecasting-only, pré-normalizado | B | **não serve** para reconstrução (não dá para voltar ao LOB) | — |
| Jessop / Flores… surveys | (ver relatórios) | — | — | C/D | — | — |

Catálogo completo com quotes verbatim e níveis: `docs/research/*.md`.

---

## Entregável 2 — Comparação de metodologias

| Metodologia | Detecta | Não detecta | Custo | Risco de falsa confiança | Prioridade WBL |
|---|---|---|---|---|---|
| Unit example-based | regressão de função pura | estado/concorrência/oráculo errado | baixo | alta: cobertura ≠ correção | base |
| Integration | acoplamento entre camadas | lógica-fronteira raras | médio | médio | alta (bridge/DB) |
| Contract (Protocol) | implementação de porta | invariante semântico | baixo | alto p/ obvia | média |
| Property-based (stateless) | classes de entradas ruins | sequências de estado | médio | médio | **alta** (math, ordem) |
| Stateful/model-based | sequências de eventos que corrompem estado | oráculo errado | médio-alto | médio | **alta** (sessão, risk, book) |
| Differential | divergência entre 2 impls | bug comum às duas | alto | médio | **alta** (indicadores, replay) |
| Metamorphic | relação SUT/oráculo inexistente | o que não tem relação | médio | baixo | alta (thresholds, D) |
| Golden/fixture | mudança de output | output errado desde o início | baixo | **altíssimo** se golden vem do próprio código | média (só com oráculo externo) |
| Replay testing | determinismo com a mesma entrada | representatividade | médio | médio | **alta** (replay) |
| Mutation testing | fraqueza da suíte | o que nunca foi escrito | alto (runtime) | baixo | **alta** (risco, gates) |
| Fuzzing | crashes em decoders/parsers | lógica de negócio | alto/infra | baixo | média (proto/WBR) |
| Stress/soak | degradação sob carga/tempo | bug determinístico | alto | médio | alta (coleta contínua) |
| Fault injection/chaos | degradação sob falha | corrupção silenciosa não-alertada | médio-alto | médio | **alta** (pipeline) |
| Performance benchmark | regressão latência/throughput | correção | médio | médio | alta (captura) |
| Validação estatística | achado falso de alpha | ausência de edge real | alto | alto (gaming) | **crítica** (laboratório) |

Risco de falsa confiança: o golden test criado a partir do próprio código travaria o bug (caso IFR).
**Regra WBL: golden só de oráculo externo (Wilder, numpy, pandas, Cont-Kukanov).**

---

## Entregável 3 — Matriz de risco do WBL

Critério: impacto = perda financeira ou de integridade de dado; probabilidade = exposição do
caminho ao defeito; detectabilidade atual = há mecanismo agora? (o código, antes de testes).

| Componente | Falha possível | Impacto | Prob. | Detect. atual | Método recomendado |
|---|---|---|---|---|---|
| `dominio/ifr.py::_ganho_perda` | **sinal do IFR usa corpo do candle (`abre→fecha`) enquanto magnitude usa fechamento anterior; em candle flat de 1 tick/min (abre=fecha) o IFR trava em 50 e o gate não bloqueia** | **alto** (veto de entrada desligado) | **alta** (repro: série `[100..113, 90]` 1 tick/min → repo 50.0 vs Wilder 34.4195; `_ganho_perda([11→10 corpo-zero],1)` → (0,0) vs Δclose=−1.0) | **nenhuma** | differential contra oráculo Wilder close-to-close; golden de oráculo externo; ver WBL-006 |
| `dominio/lado.py` vs `mt5_cliente.py:17` | 2 convenções de lado: `Lado.ASK=1/BID=2` (ladder) vs `tick.lado=+1/-1/0` (agressor); `agressor 1 == LADO_ASK 1` | **alto** | média | **nenhuma** | property: agressor compra(1) ≠ LADO_ASK; round-trip `lado_das_flags` |
| `adaptadores/mt5.py:98` | `ts=datetime.now(BRT)` em toda snapshot/tick → `ts` é wall-clock do ingest, `time_msc` é venue; backfill mistura | **alto** | alta | nenhuma | clock-domain test: tick com `time_msc`<ultimo não pode rewarp `ts` sem marca; invariante monotônico |
| `dominio/rastreador.py:219` | `_preco_ini_e_fim` congela `_mid_ini_janela` no 1º snapshot; janela devolve preço inicial do dia | **médio** | alta | nenhuma | stateful: inicial da janela é o da janela atual |
| `adaptadores/postgres.py` / cobertura | `confirmar()` avança cobertura mesmo com 0 ticks (backfill vazio parece coberto) | alto | média | nenhuma | teste de cobertura: 0-tick nenhum não avança `ultimo_s` |
| `canal/shm.py` | ring 8 slots 64KB **sobrescreve in place**; `descartados` só conta corpo grande demais | médio | média | parcial (log) | fault injection: ring cheio → contador de perda; soak |
| `banco.py` | `TETO_LINHAS=200_000` **descarta da esquerda** sem bloquear | **alto** (perda de dado) | média | warning | stress: enchimento + asserção de perda contada; alerta |
| `canal/shm.py`/`comando.py` | id/epoch: reexecução de comando pode entrar duas vezes | alto (posição dobrada) | baixa | **sim** (`test_canal_shm`: id repetido não reexecuta — apagado hoje) | restaurar teste; property idempotência |
| `banco.empurra_tick` | `tk.sym` vs `Tick.symbol`; wrapper `_TickParaGravador` esconde | **alto** (gravação quebrada silenciosa) | média | nenhuma | contract test porta↔adapter com `Tick` real (sem wrapper) |
| `gestor-risco`/`risco.py` | gate pode ser afrouxado por mutação de `and`/`None` — **verificado via mutmut: 97/174 mortos; 7 gaps reais** | **crítico** | média | nenhuma | mutation testing com mutações de risco (os 7 gaps: `_fmt`, `and→or`, `teto is None`) |
| `dominio/rastreador.py` | 6 campos mortos (`_vol_*`, `_*_janela_anterior`, `_preco_ini_janela`) | baixo | — | — | teste de `zera_dia` que afirma limpeza |
| `estrategias/base.py` + `portas/estrategia.py` | 2 Protocols de estratégia divergentes + `AdaptadorSessaoA9`, todos mortos | baixo (dívida) | alta | nenhuma | teste de contrato único; remover ou alinhar |
| `publicar_estado.py` | 16 args / 85 statements (ruff) | baixo | — | — | lint |
| `dominio/microestrutura.py` | thresholds D (150, 0.25, 0.5) sem oráculo | médio | — | — | metamorphic (não "threshold correto") |
| frontend | cálculo/fill/estado visual | médio | média | nenhuma (testes apagados) | port dos 3 `*.test.tsx` do 821e5d4 + contratos de estado |

---

## Entregável 3b — Registro de defeitos (WBL-001..WBL-010)

Estado = o que foi reproduzido nesta auditoria, não o que se suspeita. Campos
adicionais quando corrigir: responsável, commit, evidência de regressão. Um defeito
não fecha só porque o teste passa: exige demonstração contra a especificação.

| ID | Achado | Estado | Evidência (mínima repro) | Invariante | Teste que detecta |
|---|---|---|---|---|---|
| **WBL-001** | Cursor de recuperação avança com lote vazio de 0 ticks | **Reproduzível no código** (repro direta) | `CursorDeRecuperacao.confirmar(200)` sem `tem_dado`: `ultimo_coberto_s` 100→200, `segundos_recuperados=100`; `coletor.py` `_recupera_buraco` chama `confirmar(intervalo.ate_s)` por intervalo **antes** de checar `ticks_recuperados == 0` (o erro só vem depois) | P-RECOVERY | recuperação que devolve 0 tick **não** pode declarar intervalo recuperado |
| **WBL-002** | Lacuna irrecuperável é confundida com cobertura | **Reproduzível no código** (repro direta) | `marcar_coberto(150)` + `confirmar(180)` → `ultimo_coberto_s=180` (lacuna coberta); `_declara_buraco()` chama `confirmar(agora)` **depois** de registrar a lacuna; `cobertura.ultimo_s`=`GREATEST` não distingue observado/recuperado/abandonado | P-RECOVERY / P-VALID | lacuna declarada permanece distinguível do coberto; três estados separados |
| **WBL-003** | SHM aceita corpo alterado durante leitura | **Corrida possível demonstrada por simulação de interleaving** (não observada em execução concorrente) | Escritor: `_PREFIXO_SLOT` → corpo → `CAB_SEQ` (`shm.py:59-61`). Leitor: lê `seqGlobal` → `pre` seqSlot → corpo, **sem reler a seq após copiar o corpo** (`app/leitor-shm.js:67-97`, `comando.py:121-144`). Simulei a ordem: leitor captura `seqGlobal=N` e `pre(N)`; escritor reusa o slot 8+N com outro corpo; leitor copia corpo novo → aceita `b'XXXIGO'` (etiqueta velha, corpo novo). `descartados` não conta isso | P-DET / P-IDEM | stress concorrente Python+Node com revalidação de sequência antes **e** depois do corpo; spec do protocolo (ver §SHM) |
| **WBL-004** | Sequências intermediárias do SHM não são contabilizadas | **Reproduzível no leitor** | `LeitorSHM.ler()` só vai à `seqGlobal` mais recente; pula de `ultimaSeq` para `seqGlobal` sem incrementar contador de saltos; `descartados` só conta `seqSlot !== seqGlobal` e tamanho inválido | P-DET | publicar N frames entre duas leituras e asserir saltos contados |
| **WBL-005** | Relógio de ingestão e horário da origem têm semânticas diferentes | **Confirmado no código** | `mt5.py:98` `ts=datetime.now(BRT)` (ingest) e `:201` para Tick; `time_msc` = venue; `t_recv_ns` = `perf_counter_ns()` (monotônico local, **não** timestamp absoluto — não comparar entre processos/reinícios) num schema de wall-clock (`core/sql`) | P-TEMPORAL | testes com atraso, relógios divergentes e backfill |
| **WBL-006** | Sinal do IFR usa corpo do candle; magnitude usa fechamento anterior | **Confirmado por reprodução** | `_ganho_perda`: `forca=abs(fecha − fecha[i-1])` mas `lado=_lado_do_candle(abre, fecha)`. Candle com 1 tick/min (abre=fecha): série `[100..113, 90]` → repo **50.0** vs Wilder **34.419551934826885** (oráculo close-to-close, minha repro). Wilder usa Δ close→close; a magnitude do repo já usa isso, só o sinal não | P-METAMORPHIC / P-VALID | oráculo independente de Wilder (close-to-close) |
| **WBL-007** | `ifr_atual()` não incorpora a variação do candle corrente | **Confirmado matematicamente**; intenção a confirmar | `ifr_atual()`: `media_g*(n-1)/n` e `media_p*(n-1)/n` — mesmo fator nas duas → a razão não muda. Reproduzi: fechado 65.0 e atual 65.0 antes e depois de mover o close atual de 106→90; só reescala, nunca reflete o candle em formação | P-VALID | comparar IFR intraminuto com referência independente |
| **WBL-008** | `None` no IFR não bloqueia o gate | **Confirmado no código**; **política decidida (v3): fail-closed quando `FILTRO_IFR=true`** | `bloqueia_por_ifr`: `if ifr is None or not direcao: return False`; `bloqueia_por_ifr_estado` chama com `agregador.ifr_atual()` que devolve `None` antes de `PERIODO_PADRAO` candles fechados. E `FILTRO_IFR = False` em `parametros.py:35` — o gate está desligado por default. **Decisão**: `FILTRO_IFR=true` + IFR `None` ⇒ bloqueia entrada (registra indisponível); `false` ⇒ não aplica; bloquear entrada ≠ interromper posição/saída | P-RISK | sinal com indicador indisponível; fail-closed com filtro ligado |
| **WBL-009** | Convenções numéricas de lado colidem | **Confirmado no código** | `dominio/lado.py`: `Lado.ASK=1, BID=2`; `mt5_cliente.py:17-18` re-declara `LADO_ASK=1/LADO_BID=2` como `int` soltos; `Tick.lado ∈ {+1,-1,0}` (agressor) → `agressor_compra(1) == LADO_ASK(1)` | P-BOOK | contratos separados (tipos distintos) para agressor e lado do book |
| **WBL-010** | Wrapper mascara a diferença `.symbol` / `.sym` | **Fragilidade de contrato** (não é falha de persistência comprovada sem repro da falha real) | `adaptadores/postgres.py` `_TickParaGravador` lê `.sym`; `dominio/mercado.py:50` `Tick.symbol`; `banco.empurra_tick` usa `tk.sym` (`banco.py:237`). O wrapper acopla o domínio a um nome de campo que o `Tick` não tem; **não** há comportamento de persistência errada demonstrado até agora | P-IDEM / P-VALID | contrato porta↔adapter com `Tick` real (sem wrapper) — expõe a fragilidade; só se escala para falha com repro |

Adicionais (não numerados, achados da mesma auditoria):
- `book_delta_v2` — schema no `core/sql/01-schema.sql:54`, nunca escrito por código Python.
- `TETO_LINHAS=200_000` em `banco.py` descarta da esquerda (perda de dado, só warning).
- `ts_snap` vs `_ts_ultimo` (tick) misturados em `rastreador._atualiza_detectores`/`_volumes`.
- `_preco_ini_e_fim` congela `_mid_ini_janela` no primeiro snapshot (`rastreador.py:219-225`).
- 6 campos mortos em `rastreador.py` + `_preco_ini_janela`; 2 Protocol de estratégia mortos e divergentes; `PersistenciaDeCobertura` morto; `amplitude_percentual` morto.
- 8 violações ruff (2 em `main.py` PLR0912/PLR0915, `gate.py:95` PLR0912, `publicar_estado.py:12` 16 args).

---

## Entregável 4 — Especificação de invariantes (10)

Cada invariante definida independente da implementação; com oráculo (ou justificativa de
ausência), teste falsificável, critério objetivo de aprovação e o que NÃO garante.

| ID | Definição | Oráculo / justificativa | Teste falsificável | Aprovação | NÃO garante |
|---|---|---|---|---|---|
| P-DET | **Ambiente determinístico**: mesma sequência de entrada + mesma seed + **relógio injetado, scheduler/concorrência fixos, ordem de dicionário/set normalizada (PYTHONHASHSEED=0), hash estável, sem `datetime.now()` de parede** ⇒ mesmo estado de saída (fingerprint). O determinismo é do *ambiente declarado*, não um pressuposto. | comparação byte/estrutura de duas execuções no ambiente declarado (`env` fixo, `TZ=UTC`, `PYTHONHASHSEED=0`, clock fake) | replay determinístico 2× no mesmo ambiente; rodar com fontes de não-determinismo controladas (clock fake, concurrency serializada) | fingerprint idêntico no ambiente declarado; **divergência fora do conjunto de fontes declaradas ⇒ falha** | não garante entrada correta, não garante cobertura de caminhos, não garante que o seed cobriu tudo; determinismo não é correção |
| P-IDEM | reenviar comando com mesmo `(epoch,id)` e **mesmo payload** não reaplica; **payload diferente com mesmo `(epoch,id)` ⇒ rejeitar (conflito)** ou regra explícita documentada | modelo de idempotência (log de executados por `(epoch,id)` + hash do payload) | stateful: 2× mesmo id/payload → 1 execução; **mesmo id + payload diferente → conflito sinalizado (não executa 2ª vez)** | contador de execução == 1 para idempotente; conflito == 1 rejeição | não cobre id diferente com mesmo efeito; não garante que o comando é válido |
| P-QCONS | `Σ vol_compra + Σ vol_venda == Σ volume`; nenhum volume negativo; **volume indeterminado/`None` é rejeitado ou marcado (não entra na soma silenciosamente)** | conservação aritmética (incl. volume indeterminado explicitamente tratado) | Hypothesis `@invariant` sobre sequências geradas incl. tick com volume `None`/0 | soma confere; `None`/indeterminado nunca vira 0 silencioso | não garante que todo tick da bolsa chegou (flag de origem MT5) |
| P-BOOK | **Reconstrução**: sequências de `book_delta` aplicadas preservam (i) `best_bid < best_ask` fora de leilão, (ii) ladder ordenado e sem níveis duplicados, (iii) `mid` calculado como `(bid+ask)/2` só se bid/ask do mesmo snapshot (não tautológico: conferir também que os níveis e a reconstrução do estado batem com a sequência de deltas), (iv) nenhuma quantidade negativa | identidade do livro **+ reconstrução dirigida por sequência de deltas** | **stateful: gerar sequência de alterações do livro e verificar que a reconstrução preserva as propriedades** (não só snapshots já válidos) | cada sequência reconstruída mantém as propriedades; cross/dup/qty negativa ⇒ falha | não garante book correto contra fonte independente (exchange) |
| P-TEMPORAL | **Não exigir monotonicidade global de todos os timestamps.** Cada relógio tem semântica própria: `event_time` (origem, **pode chegar fora de ordem**), `ingest_time` (recepção, não retrocede no relógio de ingestão definido), `monotonic_time` (`perf_counter_ns` — só duração local, não comparável entre processos/reinícios), `server_time` (operacional, sujeito a ajuste), `recovery_time` (não substitui o original). A garantia é que **ordenação usa o relógio apropriado e o sistema não confunde semânticas**. | domínio temporal explícito (tabela de campos, ver abaixo) | testes com atraso de entrega, relógios divergentes, backfill, reordenamento por `event_time`; asserir que ordenação de feed usa `event_time`/`time_msc` e duração usa monotônico | zero inversão na ordenação do relógio correto; mistura de relógios fora da regra ⇒ falha | não garante clock sync da bolsa; não transforma `event_time` em monotônico |

**Semântica de relógios (fixa):**

| Campo | Semântica | Garantia esperada |
|---|---|---|
| `event_time` (`time_msc`) | horário informado pela origem | pode chegar fora de ordem; ordenação de eventos pela origem usa este |
| `ingest_time` (`ts` doi repo = `datetime.now(BRT)`) | horário de recepção | não deve retroceder no relógio de ingestão definido |
| `monotonic_time` (`t_recv_ns` = `perf_counter_ns()`) | relógio monotônico local | ordenação de duração dentro do mesmo domínio/processo; **não** é timestamp absoluto comparável entre processos ou reinícios |
| `server_time` | relógio do servidor | referência operacional, sujeita a ajuste |
| `recovery_time` | momento da recuperação | não substitui o horário original |

| P-POS | **posição aberta = Σ fills** (net); **PnL total = PnL realizado + PnL aberto (marcação)**; definir **bruto/líquido, custos, preço de marcação**; nunca posição "órfã" | reconciliação contra fonte + definição algébrica explícita (realizado + marcação − custos) | differential: fills gerados vs posição/PnL reconstruídos; separar PnL bruto/líquido e marcar o preço de marcação usado | igualdade campo-a-campo com definição explícita; qualquer ambiguidade ⇒ falha | não garante que a fonte não mentiu nem que a marcação é a correta do mercado |
| P-RISK | **cada condição fail-closed com precedência explícita**: fonte≠corretora ⇒ veta; PnL `None` ⇒ veta; perda ≥ limite ⇒ veta; `teto is None` ⇒ **não autoriza** (veta); etc. — listar todas as condições e a ordem de precedência | regra fail-closed (domínio), tabela completa de condições | mutation + property sobre `risco.py` (Entregável 8) cobrindo **cada** condição e `None` | nenhum mutante vivo nas classes críticas; toda condição fail-closed lista e testada | não garante dados de PnL corretos |
| P-RECOVERY | **igualdade para dados confirmados** (persistidos/commitados) e **tratamento explícito de estado incompleto**: após queda/restart, estado reconstruído = gravado confirmado; dados não duráveis/lacuna são **distinguíveis** e não se fundem com observado | log de cobertura com estados separados (observado / recuperado / lacuna) + comparação | fault injection/crash-recovery; cenário 0-tick; comparar só o conjunto confirmado | restarted confirmed == persisted; lacuna != coberto; estado incompleto marcado | não garante durabilidade de gravação não confirmada no disco (fsync) |
| P-VALID | **máquina de estados da sessão especificada** (estados: desligada→ligando→ligada→…), **todas** as transições permitidas enumeradas; transição fora da lista é inválida | máquina de estados de domínio (especificar estados e arestas) | rule-based state machine: gerar sequências e rejeitar as que saem da lista | toda sequência legal termina em estado permitido; ilegal falha | não garante que todas as arestas necessárias foram enumeradas |
| P-METAMORPHIC | **relação escrita explicitamente por indicador** (não frase genérica): ex. `pct(x,c) == numpy.percentile(x,c)`; Wilder: sinal = `sign(fecha_i − fecha_{i−1})` close-to-close, magnitude = `|fecha_i − fecha_{i−1}|`; escala de preço s× a mesma relação; janela maior não inverte monotonicidade **definida** para o indicador (ex.: `absorção` cresce monotonicamente com volume no mesmo lado, com a mesma janela) | relação metamórfica externa (numpy; Wilder; transformação s×) | metamorphic por indicador, com transformação e relação explícitas | relação mantida em N transformações; qualquer divergência ⇒ falha | não arbitra parâmetros D (threshold 150/0,25/0,5 — escolha sem oráculo) |

**Ordem de prioridade (revisão do usuário):** 1 Captura/SHM → 2 Domínio temporal → 3 Book/semântica de lado → 4 Indicadores/oráculos → 5 Persistência/recuperação → 6 Replay/simulação → 7 Refatoração OO. Refatoração só depois de contratos e comportamento esperado. Comparação com fonte externa de mercado é trilha separada de validação da origem dos dados; não prometer garantia que a arquitetura não pode observar.

---

## Entregável 5 — Plano de testes do WBL

Estrutura proposta (espelha o que o 821e5d4 tinha + o que falta):

```
tests/
  unit/            # dominio puro: microestrutura, ifr, perfil, risco, a9 (property + golden)
  stateful/        # Hypothesis RuleBasedStateMachine: sessao, rastreador, book, risco
  contract/        # Portas: FonteDeMercado, RepositorioDeBook, ExecutorDeOrdem, Relogio
  integration/     # postgres adapter (teste com testcontainer), canal SHM, proto round-trip
  replay/          # .wbr golden + determinism fingerprint
  fault_injection/ # S1-S18 (padrão reliability), ring cheio, DB down, SIGTERM, crash
  mutation/        # mutmut em risco.py, microestrutura, ifr (mutantes críticos)
  bench/           # teardown: latência de coletor/leitura; microbenchmark
  conftest.py      # seed fixo, tmp_path shm, fake clock
```

- Frameworks: pytest (já no venv), hypothesis, numpy.testing, pytest-mutmut/mutmut 3.10.0.
- Fixtures: clock injetável (porque hoje `datetime.now` é chamado no adapter), shm em tmp_path,
  gerador de Ladder válido/inválido, tick factory com `symbol`+`time_msc`.
- Oráculos: Wilder/RSI independente, `numpy.percentile`, `pandas.ewm`, reimplementação de
  microprice/skew/OFI em **Decimal ou outra linguagem** para reduzir bug compartilhado.
- Replay: `.wbr` golden gerado por um oráculo (não pelo próprio `gerar.py`), fingerprint.
- CI: um job por suite; timeout; determinismo `PYTHONHASHSEED=0`.
- Processo: golden só de oráculo externo; proibido snapshot do próprio código sem nota.

---

## Entregável 6 — Benchmarks (resultados publicados)

Nenhum número foi inventado. Só entra o que a fonte publicou; "não encontrado" onde não há.

| Benchmark | Projeto | Métrica | Resultado publicado | Ambiente | Fonte | Limitação |
|---|---|---|---|---|---|---|
| — (benchmarks de trading open source) | NautilusTrader | Criterion/iai (sem número no relatório) | números não tabelados no repo | — | `docs/research/trading_platform_test_architecture.md` | benchmarks existem mas sem tabela publicada |
| — | LEAN | benchmark master-vs-PR | compara artefato, sem valor fixo | self-hosted | `benchmarks.yml` | números só comparados, não publicados |
| PBO de puro ruído | minha simulação (nível D) | CSCV T=512, N=15, S=16, 40 seeds | PBO médio 0,472 ± 0,225; um trial forte → 0,064 | — | `docs/research/validacao_estatistica...` §4 | simulação própria, não publicado |
| expected_max(N) | Bailey, própria fórmula | N=10/50/100/1000 | 1,575 / 2,276 / 2,531 / 3,255 | — | §4 do relatório estatístico | — |
| datasets de reconstrução | LOBSTER/FI-2010 | erro de reconstrução | **não encontrado** (não há número publicado) | — | `lob-datasets-benchmarks-survey.md` | gap real: nenhum dataset L2 aberto com book conferível |

**Sério:** não há benchmark numérico de reconstrução de LOB publicado que sirva de régua hoje.
Isso é uma lacuna, não um resultado — e **não impede criar um benchmark interno** com entradas
sintéticas e oráculos verificáveis (ex.: reconstrução do book a partir de deltas gerados; IFR
V-A/V-B; matching FIFO price-time; candidato de alpha net de custos) com entrada fixa, oráculo e
critério objetivo de aprovação. A ausência de referência externa pública limita a *validação contra
o mercado*, não a *verificação interna da reprodução*.

---

## Entregável 7 — Oráculos independentes

- **Book/microestrutura**: reimplementar microprice, book_skew e OFI em **outra linguagem** (ex.
  reimplementação em Python puro com `Decimal`/numpy e uma em TS) para diferencial. Cont-Kukanov
  para OFI (A). Convenção de preço igual/anda é escolha (B) — congelar.
- **Indicadores**: Wilder RSI separado — **oráculo independente reimplementado nesta sessão
  (`ref_wilder_rsi` close-to-close, RMA n=14)**, com dois vetores de referência *explícitos*
  (a reconciliação dos dois valores que apareciam no doc está no quadro abaixo);
  `pandas.ewm(adjust=False)`, `pandas.ewm(halflife=)` p/ EMA; `numpy.percentile` para `pct`;
  `Decimal` para custos (10,06 pontos exatos).
- **Custos/PnL**: `Decimal`/centavos inteiros como oráculo independente do float de produção.
- **Execução/replay**: reimplementar matching do book mínimo (FIFO+price-time) como oráculo; ou
  diferencial contra `OrderBook-rs`/um LOB simples (evidência A).
- **Persistência**: um dump SQLite em memória como referência; comparar com Postgres.
- **Sempre**: o oráculo nunca pode ser o próprio código de produção (senão tranca o bug).

### Vetores de referência do IFR (fixos — reconciliam `34.41955` e `28.40297`)

Os dois números **não são o mesmo teste**: são séries diferentes, período n=14 nos dois, inicialização
=RMA Wilder (SMA dos primeiros 14 g, 14 p; depois `(m*13 + x)/14`), convenção de zero = 50,0.
Oráculo: `ref_wilder_rsi` reimplementado nesta sessão (close-to-close, sem importar `ifr.py`).

| Vetor | Entrada (closes, 1 candle/min) | Entrada de ticks (repro exata) | n | Repo | Oráculo Wilder | Veredito |
|---|---|---|---|---|---|---|
| **V-A** (28.40297) | `[100..114] = 15 subidas (`100+i`, i=0..14) + [114..100] = 15 descidas (`114−k`, k=1..15) + 15 × `100` = 45 candles, candles com `abre = prev close`, `fecha = close` | `ag.empurra(i*60+1, prev); ag.empurra(i*60+30, close)` | 14 | **28.40297256293212** | **28.40297256293212** | **bate exato** (abre≠fecha) |
| **V-B** (34.41955) | `[100,101,…,113, 113, 90]` = 14 subidas `100..113` + candle 15 flat em 113 + candle 16 flat em 90 (1 tick/min ⇒ `abre==fecha`), fechado por 1 tick extra no min 16 | `ag.empurra(m*60+1, p)` para cada; `ag.empurra(16*60+1, 90)` confirma o 15 | 14 | **50.0** | **34.419551934826885** | **divergência V-B**: repo = 50 (trava), Wilder = 34.4196 |

Regra para o oráculo (obrigatória no golden): registrar **série exata, n, inicialização, convenção
de zero, fórmula de suavização e momento em que o indicador passa a ser válido** (período `n` fechados
= primeiro `ifr` não-`None`). Os dois valores do documento anterior eram V-A e V-B; o `34.41955`
aparece no contexto de V-B (candle flat), não de V-A.

**Contratos separados de IFR** (decisão desta revisão):
1. `ifr_fechado()` — candles fechados, Wilder close-to-close (compatível com V-A).
2. `ifr_atual()` — candle em formação: **comportamento a definir explicitamente** (o atual só
   reescala as médias, sem incorporar o close corrente — ver WBL-007). Não é obrigado a reproduzir
   o `ifr_fechado`; o contrato precisa dizer o que se espera durante a formação da vela
   (ex.: mesma fórmula com o close corrente provisório).

---

## Entregável 8 — Plano de mutation testing

Ferramentas: `mutmut 3.10.0` (Python, já validado nesta sessão), `StrykerJS` (TS/JS).

**Medição real feita nesta sessão** (17 testes de harness em `risco.py`, não do repo — o repo não
tem testes): 174 mutantes, 90 mortos na 1ª rodada; 3 testes adicionais fecharam 7 gaps reais
(`_fmt→"?"`, `and→or` em `perda_dia`, `teto is None`); restaram 77 sobreviventes, **todos** de
mensagem `motivo` (string). O fato de serem strings é só característica sintática — **não é
prova de ruído**; até classificação individual permanecem "sobreviventes não classificados".

Classificação exigida dos 77 (categorias alinhadas à revisão do usuário):
| Classe | Interpretação |
|---|---|
| Equivalente | não altera comportamento observável |
| Sem efeito observável | altera valor interno, não afeta saída/estado relevante |
| Não exercitado | o teste nunca executa o caminho mutado |
| Sem assertion | o caminho executa, mas nenhum teste verifica o resultado |
| Contrato textual | a string faz parte de interface operacional/auditoria/automação |
| Baixo valor semântico | alteração real, mas sem risco relevante |

Alvos por prioridade:
1. `risco.py` (fail-closed): mutação de comparadores (`>=`, `not`, `or`), `None` checks, limites.
2. `microestrutura.py`/`ifr.py`: sinais/limiares; mutação de condição em `absorcao`/`exaustao`.
3. `sessao.py`: transições de estado, `zera_dia`.
4. `banco.py`: descarte, dedupe, cobertura (`confirmar`).
5. `canal/shm.py`: wrap de slot, idempotência.

Mutações críticas = violação de invariante (P-RISK, P-BOOK, P-IDEM). Critério de aceitação:
**zero sobrevivente nas classes "não exercitado" e "sem assertion"** nos módulos críticos — e
verificação individual para "equivalente"/"sem efeito" — não uma meta global de 90%.
Strings de contrato textual (`motivo`) só saem da lista com contrato documentado.

---

## Entregável 9 — Plano estatístico de pesquisa de alpha

Protocolo (detalhe: `docs/research/validacao_estatistica_estrategias_win.md`):

- **Stage 0 — ledger**: registro append-only de todo trial (hipótese, config, data, custo); pré-registro.
- **Stage 1 — higiene de dados**: rolagem de contrato WIN (WING27), embargo/purge temporal,
  `shuffled-return` como sanity (se edge sobrevive a permutação de retorno, é artefato).
- **Stage 2 — seleção**: walk-forward + CPCV (com purge/embargo), nunca in-sample puro.
- **Stage 3 — multiplicidade**: DSR (corrige N trials + kurtose/skew), PBO/CSCV (S=16 → 12.870 combos),
  BH-FDR/White RC/SPA. **PBO é matematicamente computável para qualquer N≥2, mas "computável" não
  significa "informativo"**: com N pequeno a estimativa é instável (a nossa simulação: N=15, T=512,
  S=16 → PBO com sd≈0,22, média 0,47 em ruído puro; um trial com edge forte 0,064 — **resultado
  exploratório, não evidência robusta**). Separar explicitamente **(a) possibilidade de calcular,
  (b) suficiência dos dados para interpretar, (c) confiança na estimativa**; reportar PBO com o N
  da família, a sd/bootstrapping e a classificação de confiança; nunca declarar "n/a" por N<16.
  O critério de decisão é o **DSR/PSR** (que exige N do ledger) e o **PBO** como auditoria de
  procedimento de seleção — os dois juntos, não um substituindo o outro.
- **Stage 4 — custos**: tiers T0–T4 (bruto→spread→emol+corretagem→slippage/latência), break-even
  de slippage; fill model por fila (Snapshot/Trade/wbr).
- **Stage 5 — holdout trancado** usado **uma vez**; paper-trading como confirmação (evidência
  `backtest→paper→live-small→live-full`).
- **Stage 6 — revalidação mensal**; regime-change check.
- **O que nenhum método prova**: que o edge persiste; que o simulador representa a realidade;
  que custos futuros são os atuais. Todos assumem iid/estacionariedade parcial.

**Regra de veredito** (como já foi usado nesta sessão): com N=610, barra de ruído `E[max SR] ≈ 3,11`;
se DSR=0 em todos, **nenhum candidato sobrevive** — não se "salva" um candidato por narrativa.

---

## Entregável 10 — Roadmap incremental

**Gate de aceitação de cada fase: nenhuma regressão comportamental; os cenários de falha
correspondentes passam a ser detectáveis.**

| Fase | Escopo | Deps | Esforço | Critério de conclusão |
|---|---|---|---|---|
| **0** | **Recuperação e triagem do legado de testes** (`git show 821e5d4:...` — não é critério de aceitação) | git | baixo | testes recuperados e catalogados; **cada um classificado como aproveitável / obsoleto / suspeito**; nenhum test é válido só por passar; casos de regressão históricos preservados se ainda representam contratos válidos |
| **1** | **Integridade da captura e SHM** (WBL-001..004): semântica de publicação/leitura, validação de sequência antes e depois do corpo, contagem de saltos/overflow, separar observado/recuperado/lacuna | nenhum | alto | stress concorrente (Python+Node) com revalidação; 0-tick não avança cobertura; lacuna distinguível; spec SHM (ver §SHM) |
| **2** | **Domínio temporal** (WBL-005): event time vs ingest time, relógio do servidor, monotônico, backfill | paralelo à fase 1; assina a tabela de relógios | médio | testes com atraso, relógios divergentes, backfill; zero inversão na ordenação do relógio correto |
| **3** | **Book e semântica de lado** (WBL-009): reconstrução a partir de deltas, agressor vs BID/ASK em tipos distintos | paralelo (specs/oráculos de Wilder V-A/V-B podem ser feitos já; ver acima) | médio | contratos separados; P-BOOK sobre sequência de deltas; contraexemplo do lado reproduzido |
| **4** | **Indicadores e oráculos** (WBL-006..008): Wilder close-to-close V-A/V-B, `ifr_atual` refletir candle corrente (contrato separado), gate com `None` | oráculo Wilder independente (não depende de fase 1/3) | médio | todos os indicadores batem com oráculo externo; V-A exato; V-B divergência documentada/corrigida |
| **5** | **Persistência e recuperação** (WBL-010): durabilidade, idempotência, `.symbol/.sym`, `book_delta_v2` | specs paralelas; execução após 1-3 | alto | `GravadorPostgres.gravar_tick(Tick)` sem wrapper (falha de contrato exposta, não "corrigida" sem repro); recovery confirmado == persistido |
| **6** | **Replay e simulação**: determinismo (ambiente declarado), fingerprint, custos, latência, fila/execução | após 1-5 | alto | replay determinístico no ambiente declarado; fingerprint rejeita mudança material |
| **7** | **Refatoração OO/Clean Code** — só depois de contratos e comportamento esperado | após 1-6 | médio | sem regressão; contratos estabelecidos primeiro |
| **8** | Mutation testing nos módulos críticos + CI + benchmark interno | após 3-7 | alto | sobreviventes classificados; zero "não exercitado"/"sem assertion"; 17 testes do harness preservados (ver abaixo) |
| **9** | Protocolo estatístico (ledger, DSR, PBO, CSCV) nos experimentos do laboratório | — | alto | candidato de alpha passa por DSR/PBO; PBO reportado com N e sd |

**Paralelismo vs dependência:** as prioridades valem como **ordem de execução** (1→7), não como
cadeia rígida de dependências: especificações e oráculos independentes (ex.: oracle de Wilder V-A/V-B,
spec do protocolo SHM, tabela de relógios) podem ser produzidos em paralelo a qualquer fase; só a
**execução de integração** de uma fase depende da anterior.

**Ordem do usuário (revisão):** 1 Captura/SHM → 2 Domínio temporal → 3 Book/lado → 4 Indicadores
→ 5 Persistência → 6 Replay → 7 Refatoração OO/Clean Code **por último**. A primeira fase **não**
tenta provar que o MT5 entrega todos os eventos da bolsa — prova o que o WBL garante a partir dos
eventos que recebe. Comparação com fonte externa de mercado é trilha separada de validação de origem.

### Semântica do SHM — `latest-value` (decisão; condição de reavaliação)

**Decisão: SHM é canal *latest-value* de estado/snapshot — não é fila de eventos.**

Fundamentação verificada no código:
- O que trafega no SHM é `montar_estado(...)` (`core/aplicacao/publicar_estado.py:12-69`) —
  snapshot do estado (mid/bid/ask/ladder/zonas/posição/risco/micro), publicado a cada
  `INTERVALO_PUSH=0.1s` (`servidor_shm.py`) pelo `provedor_estado` = `snapshot_estado`
  (`wiring.py:100`); consumido pelo app pelo timer de 5 ms (`preload-tcp.js`), que só quer o
  estado mais recente.
- O histórico de ticks tem **outro** caminho de persistência (`tick`/`book` no Postgres via
  coletor/banco), não o SHM.
- Logo, perder snapshots intermediários **não é perda de eventos de mercado** — não confundir
  as duas coisas. Não há consumidor que dependa da entrega de cada frame no SHM.

Regras do contrato (a implementar):
1. **Leitura**: o leitor deve detectar leitura inconsistente (validar seq antes **e** depois da
   cópia do corpo; se mudou ⇒ descartar e re-tentar) e **contabilizar sequências puladas**
   (saltos de sequência) além das inconsistências — não só `descartados` por tamanho.
2. **Escritor**: marcar slot em escrita (ex.: versão ímpar), publicar, publicar a sequência global
   ao final; fence de memória entre as operações; definir o que acontece no wrap-around e se o
   escritor morrer no meio da publicação.
3. **Python↔Node**: a validade de atomicidade/ordenação precisa valer entre as duas
   implementações (ambas leem o mesmo layout; o leitor Node já é `app/leitor-shm.js`).
4. **Reavaliação obrigatória** se o SHM passar a transportar eventos que **não** são persistidos
   em outro lugar — nesse caso a decisão `latest-value` não vale e volta a "fila com confirmação
   de consumo". Hoje isso não ocorre (o que sai pelo SHM é snapshot de estado; ticks têm canal
   própria de persistência).

Esta decisão fecha a pendência da revisão 1 sobre latest-value vs fila — condicionada à
condição 4 (não há, hoje, evento que só viva no SHM).

### Spec do canal SHM (a escrever antes de escolher protocolo)

Antes de implementar, uma **especificação pequena e independente do código** (`latest-value`,
cf. decisão acima). O documento precisa definir:
1. como o escritor marca o slot "em escrita" (ex.: versão ímpar);
2. como publica o conteúdo;
3. como garante a ordem das operações de memória (barrera/fence);
4. como o leitor verifica versão antes e depois da cópia (reler a sequência após copiar o corpo);
5. o que acontece no wrap-around da sequência;
6. o que acontece se o escritor morrer no meio da publicação;
7. o que acontece se o leitor ler durante a escrita;
8. **validade entre Python e Node.js** (ambas implementações) — a garantia de atomicidade/ordenação
   precisa valer entre as duas, não só dentro de uma;
9. semântica de perda contabilizada (saltos de sequência, inconsistência);

A corrida descrita em WBL-003 foi demonstrada por **simulação de interleaving** (não por falha
observada em execução concorrente); a garantia real precisa de teste concorrente Python+Node.

### Política do IFR `None` — fail-closed quando o filtro estiver habilitado (decisão)

| Configuração | IFR | Comportamento |
|---|---|---|
| `FILTRO_IFR=false` | qualquer | não aplicar o filtro (comportamento atual; default em `parametros.py:35`) |
| `FILTRO_IFR=true` | válido | aplicar a regra configurada (`sobrecompra 70` / `sobrevenda 30`, `ifr.py:211-218`) |
| `FILTRO_IFR=true` | `None` (indicador ainda não inicializado) | **bloquear entrada** e registrar "indicador indisponível" |

Motivo: indicador não inicializado não pode ser lido como autorização para operar (fail-closed).
**Bloquear entrada por IFR indisponível não significa necessariamente interromper posições
existentes nem impedir operações de saída** — essas decisões seguem regras próprias (não mudar
saída/stop/gestão de risco aqui).

Estado atual (WBL-008): `bloqueia_por_ifr` retorna `False` para `ifr is None` (fail-open) e
`bloqueia_por_ifr_estado` retorna `False` quando `agregador is None` (`sessao.py:484-489`).
A mudança para fail-closed é da fase 4 (indicadores) e deve vir com teste: `FILTRO_IFR=true` +
IFR `None` ⇒ bloqueia; `FILTRO_IFR=false` + `None` ⇒ não aplica.

### Artifact do mutation testing (preservar)

Os 17 testes do harness, versão do código testado, config do mutmut e a **lista dos 174 mutantes**
devem ser preservados em artefato versionado (hoje: `~/.hermes/profiles/quant/cache/scratch/mutcheck/`,
fora do repo). Sem isso é medição relatada, não experiência auditável.

---

## Lacunas e limitações declaradas (não escondidas)

- **Não há benchmark numérico público de reconstrução de LOB** que sirva de régua (survey #9).
- **Não há dataset L2 aberto com book conferível** de forma validada (só LOBSTER pago).
- Busca web retornou vazio na sessão; evidência veio de GitHub raw/API, arXiv/Crossref, docs
  diretos. Sem evidência nível C (issues/discussões) obtida.
- Os números de mutation testing são de um **harness de 17 testes que eu escrevi**, não do repo
  (o repo não tem suíte); reproduzíveis em `~/.hermes/profiles/quant/cache/scratch/mutcheck/`.
- Nenhum dos 9 relatórios executou sua própria suíte em produção; claims de bug são lidos do
  código e, quando possível, reproduzidos (IFR close-to-close, lado, cobertura, `book_delta_v2`, shm).

## Índice dos relatórios (fonte)

`docs/research/`:
- `trading_platform_test_architecture.md` — 7 plataformas, testes reais (A)
- `market-data-integrity-qr.md` — integridade de market data/LOB (defeitos A no WBL)
- `property-based-testing-financial-systems.md` — PBT/stateful/metamórfico + 10 propriedades
- `mutation-testing-python-ts-evidence-brief.md` — mutação + medição real no `risco.py`
- `sim-validation-spec.md` — validação de sim/execução + failing modes
- `reliability-concurrency-testing-qr.md` — concorrência/fault injection/S1–S18
- `numerical-validation-qr.md` — oráculos matemáticos + bug do IFR
- `validacao_estatistica_estrategias_win.md` — PBO/DSR/CSCV/walk-forward/protocolo
- `lob-datasets-benchmarks-survey.md` — datasets e benchmarks (com lacunas)

**Nenhum arquivo de produção foi modificado.** Só `docs/` foi criado (pesquisa).

---

## Revisão crítica 3 (2026-12-24) — três definições operacionais fechadas

Terceira rodada: v2 aprovada conceitualmente, com 3 decisões operacionais a incorporar.

| # | Decisão | Como ficou na v3 |
|---|---|---|
| 1 | **SHM = `latest-value`** | §"Semântica do SHM": decisão fechada. Verificado no código que o SHM carrega `montar_estado()` (snapshot) via `snapshot_estado` (wiring) a cada `INTERVALO_PUSH=0.1s`; ticks têm canal próprio de persistência. Perder snapshots ≠ perder eventos de mercado. Leitor valida seq antes e depois, conta saltos/inconsistências. **Reavaliar** se o SHM passar a carregar evento que só viva nele |
| 2 | **IFR `None` fail-closed com filtro ligado** | §"Política do IFR `None`": tabela `FILTRO_IFR=false` (não aplica) / `true`+válido (regra) / `true`+`None` (**bloqueia entrada**, registra indisponível). Bloquear entrada ≠ interromper posição/ saída (regras próprias). Estado atual: `bloqueia_por_ifr` retorna False em `None` (WBL-008) → mudar na fase 4 com teste |
| 3 | **PBO: computável ≠ informativo** | Stage 3/Entregável 1/2: separar **(a) possibilidade de calcular**, **(b) suficiência dos dados**, **(c) confiança na estimativa**; N=15 é **exploratório**, não evidência robusta; reportar PBO com N da família + sd/bootstrapping; nunca "n/a" por N<16 |

Pendência de aprovação final: a v3 fecha as 3 definições — resta o usuário revisar a versão
final e aprovar o documento como contrato de aceitação.

---
## Revisão crítica 2 (2026-12-24 noite) — pendências de aprovação fechadas

Segunda revisão do usuário: "aprovada com ressalvas estruturais", com 10 pendências de aprovação.
Fechadas nesta rodada:

| # | Pendência | Fechada como |
|---|---|---|
| 1 | Reconciliar os dois valores do oráculo Wilder e fixar vetores de referência | **V-A (28.40297)** e **V-B (34.41955)** no Entregável 7: séries diferentes, n=14, RMA Wilder, convenção 50 — V-A bate exato, V-B é a divergência (repo 50 vs Wilder 34.41955) |
| 2 | Corrigir regra `N<16` do PBO e explicar simulação `N=15` | PBO é computável para qualquer N≥2; a simulação de N=15 deu PBO mean 0,472 ± 0,225 (ruído) e 0,064 (edge forte); "N<16 → n/a" era regra de ruído, não limite matemático — corrigido em 3 places |
| 3 | P-QCONS incluir volume indeterminado | P-QCONS: `None`/indeterminado **rejeitado ou marcado**, não vira 0 silencioso |
| 4 | Separar relógios e corrigir P-TEMPORAL | Tabela de relógios (event/ingest/monotonic/server/recovery) + P-TEMPORAL reescrito: não exigir monotonicidade de todos; exigir ordenação pelo relógio apropriado; `t_recv_ns` = monotônico local, não comparável entre processos/reinícios |
| 5 | Formalizar P-DET, P-IDEM, P-BOOK, P-POS, P-RECOVERY, P-METAMORPHIC | P-DET = ambiente determinístico declarado; P-IDEM = mesmo payload → 1×, payload diferente → conflito; P-BOOK = reconstrução por sequência de deltas; P-POS = aberto+realizado+marcação, bruto/líquido, custos; P-RECOVERY = confirmados == persistidos, incompletos distinguíveis; P-METAMORPHIC = relação explícita por indicador; P-RISK e P-VALID com tabela/máquina-escritos |
| 6 | Especificar protocolo SHM e garantias Python↔Node | §"Spec do canal SHM" (9 pontos: marca em escrita, publicação, fence de memória, revalidação antes/depois, wrap-around, morte do escritor, leitura durante escrita, validade entre Python e Node, perda contabilizada); WBL-003 reclassificado como **corrida demonstrada por simulação**, não falha observada |
| 7 | Remover "survivors como ruído" | Feito no Entregável 1 (mutmut) e mantido no 8: 77 **não classificados** |
| 8 | Fase 0 = triagem do legado, não aprovação por contagem | Fase 0 renomeada "Recuperação e triagem do legado de testes"; critério = classificar aproveitável/obsoleto/suspeito; nenhum test válido só por passar; fase 0 não é gate de aceitação |
| 9 | Evidências A com versões, commits e caminhos | Cabeçalho: A exige commit/tag + caminho + data (data de consulta 2026-12-24); cada linha do catálogo cita o relatório; o doc registra a limitação de que os surveys não guardam commit |
| 10 | Corrigir data e reclassificar WBL-010 | Data do cabeçalho: v1 2026-12-24 noite / 25; rodadas de revisão datadas; WBL-010 = **fragilidade de contrato** (não falha de persistência comprovada) |

Adicional desta rodada: benchmark interno (entradas sintéticas + oráculo) em Entregável 6;
paralelismo vs dependência (prioridade é ordem de execução, não cadeia rígida); artefato do
mutation testing a preservar (17 testes + config + lista de 174 mutantes).

---
## Revisão crítica 1 (2026-12-25) — o que foi ajustado nesta rodada

Todas as correções da revisão 1 foram incorporadas, com reprodução direta onde cabia:

1. **Cobertura (WBL-001/002) — reforçado.** "Cobertura" não é garantia de completude; é cursor de
   recuperação. `CursorDeRecuperacao.confirmar()` sem `tem_dado` avança o cursor (repro: `semear(100)`
   → `confirmar(200)` → `ultimo_coberto_s=200`, `segundos_recuperados=100`); `_declara_buraco()` chama
   `confirmar(agora)` depois de registrar lacuna (repro: `marcar_coberto(150)`+`confirmar(180)`→180).
   `CursorFita.coberto_ate_s()` usa `max(base, agora_s)` (repro: ultimo tick 1s, agora 5000 →
   coberto_ate_s=5000). Único consumidor: `semear_cobertura` no boot. Conclusão: separar **observado /
   recuperado / lacuna abandonada** no domínio; não chamar de "cobertura completa".
2. **SHM (WBL-003/004) — corrida confirmada por leitura e simulação.** Escritor escreve cabeçalho →
   corpo → `CAB_SEQ`; leitor lê `seqGlobal` → `pre` → corpo **sem reler a seq depois do corpo**
   (`app/leitor-shm.js:67-97`, `core/canal/comando.py:121-144`). Simulei: leitor aceita `b'XXXIGO'`
   (corpo novo com etiqueta velha) quando o escritor reusa o slot entre o `pre` e a leitura do corpo.
   Além disso o leitor só vai à `seqGlobal` mais recente (não percorre os 8 slots) e não conta saltos.
   Decisão de garantia a definir: **latest-value** (detectar leitura inconsistente + contar saltos) ou
   **fila com confirmação de consumo**; versão ímpar/par validada antes e depois da cópia é opção.
3. **IFR (WBL-006) — formulação corrigida.** O defeito não é "candle flat => perda 0": é o **sinal**.
   `forca = abs(fecha − fecha[i-1])` (close-to-close) mas `lado = _lado_do_candle(abre, fecha)`
   (corpo). Reprodução com oráculo Wilder close-to-close: série `[100..113, 90]` (1 tick/min → candle
   flat) → repo **50.0**, Wilder **34.419551934826885**. No exemplo do usuário (11→10, corpo zero):
   Wilder perda 1; repo `(0,0)`. Wilder exige o sinal de Δ close→close; a magnitude do repo já usa isso.
4. **IFR `ifr_atual()` (WBL-007) e `None` (WBL-008).** `ifr_atual()` multiplica `media_g` e `media_p`
   por `(n-1)/n` — mesmo fator → razão idêntica; reproducido: fechado 65.0, atual 65.0 antes e depois
   de mover o close atual de 106→90 (só reescala). `bloqueia_por_ifr`: `ifr is None → return False`
   (fail-open) e `FILTRO_IFR=False` por default em `parametros.py:35`. Política pendente de decisão.
5. **Mutation (77 sobreviventes).** Retirada a conclusão "strings `motivo` = ruído". Ficam como
   **sobreviventes não classificados** até a classificação individual (equivalente / sem efeito
   observável / não exercitado / sem assertion / contrato textual / baixo valor semântico).
   Critério de aceitação reescrito: zero nas classes "não exercitado"/"sem assertion" nos módulos
   críticos; "equivalente"/"sem efeito" verificados um a um; `motivo` só sai com contrato documentado.
6. **Ordem/roadmap.** Reordenado conforme a revisão: 1 Captura/SHM → 2 Domínio temporal → 3 Book/lado
   → 4 Indicadores/oráculos → 5 Persistência → 6 Replay → 7 Refatoração OO/Clean Code **por último**;
   8 mutation+CI+benchmark; 9 protocolo estatístico. A primeira fase não tenta provar que o MT5
   entrega todos os eventos da bolsa — prova o que o WBL garante a partir do que recebe.
