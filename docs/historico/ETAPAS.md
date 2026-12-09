# ETAPAS — registro consolidado da pesquisa (fases 0 a 13)

Consolida 14 documentos de etapa (20–23/11/2026, instrumento WIN / WINZ26).
Cada linha: o que a etapa investigou → o que mediu → veredito. Números medidos
preservados como publicados; etapa sem conclusão → **inconclusiva**.
Planos já executados e repetições de contexto foram descartados (ver `git log`
para os originais).

---

## Linha do tempo (uma linha por etapa)

- **Fase 0 — inventário e poder:** `book` 3.369.155 linhas, `tick` 513.441;
  book termina 19/11 19:30 e tick vai a 20/11 11:52 (20/11 não entra em teste com
  profundidade); 336.915/336.916 snapshots com 5 níveis por lado; latência
  tick→book p50 = 0,055 s, p95 = 0,185 s. Autocorrelação ρ(lag1) = +0,934,
  ρ(lag5) = +0,802, soma lags 1–20 = +12,2 → fator 25,42; 17.106 eventos aparentes
  ÷ 25,42 = **673 efetivos**. **Veredito:** atende para efeito ≥5 pts (precisa
  ~400–1.830); para 2 pts precisaria de ~2.500 efetivos — não atende.
- **Etapa 1 — schema de `tick`/`book`:** 100% das linhas com `volume ≥ 1` (sem tick
  de cotação); 0 ticks com vol = 0 em 16/11 (219.863), 17/11 (107.450), 18/11 (116.421)
  e 19/11 (69.629), volumes médios 2,975 / 2,814 / 3,022 / 2,639; 58,4% dos negócios
  com volume 1 (299.906 de 513.441); `t_recv_ns` 100% NULO; `ts − time_msc` = 180,0 min
  (fuso GMT+0 × BRT), máx 275,1 (17/11) / 201,9 (19/11), 0,0 nos corrompidos (18/11);
  18/11: 0,138 s média entre ticks, p50 0,090 s, p99 0,185 s, máx 2.590 s, 6 gaps > 5 s;
  18/11 com **128 ticks fora da grade de 5** (659 preços distintos), 56 com meio ponto,
  janela 14:45:03→14:46:10, faixa 171.918,5..171.988,5; book: 16/11 = 169.183
  snapshots, spread mediano 5,00, 97,5% com spread 5 · 17/11 = 79.699, 5,00, 96,5% ·
  18/11 = 83.152, 5,00, 97,0%, 38 sem topo válido · **19/11 = 4.882, todos sem topo
  válido** (ask nos níveis 5–9, bid 0–4, nunca se encontram); alinhamento tick↔book
  com snapshot anterior: 100,0% / 99,9% / 98,2% / 99,7%; `book_delta_v2` = 1.946.778
  linhas (`vol_up` 885.250 · `vol_down` 612.786 · `entrou_janela` 224.371 ·
  `saiu_janela` 224.371); `book_seg` 10.346 (com lixo), `trade` 11, `zona` 0.
  **Veredito:** book serve para 16, 17 e 18/11; **19/11 inutilizável** (excluir);
  usar sempre `ts`, filtrar `last % 5 = 0`.
- **Etapa 2 — Volume at Price:** 16/11: 219.863 negócios, 654.181 contratos,
  delta +24.125, POC 171.040, VAH 172.065, VAL 170.300, 686 preços · 17/11:
  107.450, 302.336, −6.202, 171.100 / 172.045 / 170.390, 605 · 18/11: 116.293,
  350.757, +12.041, 169.270 / 170.800 / 168.585, 591. Top-1 preço ≤1,0% do volume
  (0,7% / 1,0% / 0,9%); ~200 preços para 65% (64,1% / 69,0% / 69,0%); VA de 70% cobre
  51–65% do range diário (1.655–2.215 pts). Perfil congelado: POC de 16/11 aplicado
  a 17/11 → 72,4% do tempo na VA; 17/11→18/11 → 37,7%. Developing (6 instantes,
  sem look-ahead): preço fora da VA em 4 de 6. **Veredito:** perfil é plano demais;
  VA não serve como zona operável — usar POC/HVN. **n = 2** no teste congelado:
  descrição, não conclusão.
- **Etapa 3 — mecanismos descritivos (17 e 18/11):** volume validado como negociado
  (`volume_real` no `adaptadores/mt5.py:98`, 108 valores distintos, CV 1,59 / 1,61 /
  1,66, faixa 1–673, 1,2% dos negócios excedem a liquidez do topo, vol/liquidez p50
  = 0,02). Janela de 0,5 pt de 18/11 = 169 linhas inteiras (bid e ask com meio ponto
  em 100%, last 69%), resolução de 0,5 pt por 67,2 s; impacto 0,029% dos ticks e
  0,10% do volume. Eventos: absorção 23 (8/15), exaustão 550 (221/329), rompimento
  100 (63/37), rejeição 213 (66/147), controle 184.972. Controle carrega a tendência
  (17/11 ret300 +8,88; 18/11 −5,94). Excesso sobre controle: absorção −2,46 / −5,93
  (h20), −6,11 / −9,82 (h60), −15,13 / −14,39 (h300); rompimento −3,60 / −5,28,
  −5,14 / −13,68, +0,49 / −21,49; exaustão e rejeição com sinal trocado entre dias.
  VP dentro vs fora: spread delta+ − delta− de 2,98 (17/11) e 7,51 (18/11) dentro,
  2,09 e 0,62 fora. **Veredito:** absorção e rompimento com sinal consistente nos
  2 dias **na direção oposta à esperada**; nada chega perto do custo de 7,6 pts/RT.
  Absorção n=23 é limite duro.
- **Etapa 4 — book e informação incremental (16–18/11):** `book_delta_v2` é diff por
  `(ts, lado, preco)`, sem coluna `nivel`; grava 3,07 preços por lado (snapshot tem
  5,00) — ausência = inalterado, não zero. Quedas no topo com tick correspondente
  ±200 ms: 64,5% (151.056→97.385) / 63,7% (72.770→46.354) / 63,0% (78.546→49.456) —
  ~63% compatível com execução, o resto candidato a cancelamento (estimativa suja).
  Volume do topo ~105 / ~91 / ~104 no nível 0 contra ~435–465 no nível 4. Features
  com 401.445 linhas, cobertura 100%. Incremental com 6.691 observações (cooldown 60
  ticks): `delta_sinal` ρ = −0,159 [−0,182; −0,135] (h20), −0,100 [−0,125; −0,076]
  (h60), −0,041 [−0,065; −0,016] (h300); `qos` +0,040 e `repo_ask` −0,046 só em h20.
  Spread decil h20 −1,23 pts, h60 −3,02 pts. R² OOS: A (delta) +0,0128 / +0,0031 /
  +0,0001; B (VP) −0,0015 / −0,0017 / −0,0079; C (delta+VP) +0,0056 / −0,0012 /
  −0,0080; D (delta+book) +0,0107 / +0,0018 / −0,0030; E (tudo) +0,0042 / −0,0050 /
  −0,0117. **Veredito:** VP e book **não acrescentam** — retiram; magnitude
  4× menor que o custo. (O "delta prevê reversão" foi refutado na Etapa 5.)
- **Etapa 5 — auditoria do sinal de delta:** bounce medido — compra no ask fica
  +3,07 / +3,75 / +3,25 pts acima do mid e venda no bid −3,12 / −3,38 / −3,29.
  Mesmos 6.716 eventos (T3 com 6.595), só o preço de referência muda: `last→last`
  −0,1550 (h20) / −0,0848 / −0,0402; `mid→mid` +0,0902 / +0,0636 / +0,0237;
  execução real (ask→bid / bid→ask) −0,0140 / −0,0186 / −0,0341; `last→mid`
  −0,1742 / −0,0914 / −0,0411. `mid→mid` por dia: +0,0820 (16/11), +0,0604 com IC
  [−0,008; +0,113] cruzando zero (17/11), +0,1274 (18/11); geral +0,0911
  [+0,064; +0,115], mean(s·r) = **+1,24 pts** em h20. Cauda: todos +1,241 · sem os
  1% maiores +0,708 · sem os 5% **−0,516** · sem os 10% **−1,658**; |ret| ≤5 pts
  +0,144 vs |ret| >30 pts +9,924. Decis h20: 5º +1,295 · 7º +1,298 · 8º +1,435 ·
  9º +0,605 (decil 9 com vol 7–100; 57,5% dos ticks com volume 1). Autocorrelação
  `ret_300` lag1 = +0,805 → n_eff 711 (11%), IC de h300 em blocos 50 e 200 cruza
  zero. Efeito real = 12,4% (2 cruzamentos) a 24,8% (1 cruzamento) do spread; 16,3%
  do custo 7,6; morre na execução realista.
  **Veredito:** a "reversão" da Etapa 4 é **artefato de bid-ask bounce**; a
  "continuação" no mid é fraca, concentrada na cauda e **inútil contra custo**.
  Não congelar nada.
- **Etapa 6 — instrumentação (plano + entrega), 20/11:** causa raiz do `t_recv_ns`
  nulo era o INSERT de `banco.py:35-36` (coluna existia, valor nunca gravado); `book`
  não tinha a coluna; ponte sem timestamp. Entregue: 8 `ALTER … ADD COLUMN IF NOT
  EXISTS` + tabela `instrumentacao`, INSERT de tick 8→14 colunas e book 7→11, triagem
  `_grava` por largura (7→11 / 14) — se não mudasse, **toda linha sumiria em silêncio**.
  **26 testes novos** (`pytest` 26 passed), suíte 5 failed/172 passed → **3 failed /
  174 passed / 9 skipped** (as 3 são ambientais: `pydantic` ausente). Ida-e-volta OK
  (5 campos do tick + book + tabela `instrumentacao`). Histórico intacto: 513.441
  ticks e 3.369.155 linhas de book, NULL = não medido; soma por dia 1.691.830 +
  796.985 + 831.520 + 48.820 = 3.369.155 (os 60 de diferença eram 2 blobs de teste
  `TESTE_INTEG_*`). Qualidade das 5 sessões: %tick 85 / **27** / **44** / **8** / 19;
  %book 86 / **41** / 44 / **42** / 0; gap máx 1049 s / 1848 s / 2590 s / **21.528 s**
  / 64 s; **nenhuma sessão passa**, `t_recv_ns` = 0% em todas. Simulador escolhido:
  **L2 (varredura do ladder)**; L0 proibido para P&L. **Veredito:** encanamento
  pronto, validação de campo pendente; `t_ponte_ns`, RTT e `flags_tick` ficam em
  0/NULL até a ponte mudar. `symbol_info_tick` é polling — **tick entre chamadas
  se perde, e nenhum timestamp conserta**.
- **Etapa 7 — stop por velocidade de invalidação (50 trades, 3 dias):** nos 30 stops
  com dado, queda média **+29,3 pts** nos 3 s anteriores (mediana +25,1); 28/30 (93%)
  com queda > 10 pts e 19/30 (63%) com > 20 pts; extremos #43 = 96 pts e #47 = 59 pts.
  Varredura (janela 3 s, todos os thresholds reportados): base −703,2 pts (−14,06/op);
  thr 10 −404,2 (+299,0, 31 salvos/17 perdidos) · 15 −207,2 (+496,0) · **20**
  −128,3 (−2,57/op, +574,9, 30/12) · 25 −167,0 (+536,3) · 30 −287,5 (+415,8) ·
  40 −554,4 (+148,8). Por dia (thr 20): 16/11 +120,1 vs −177,0 base · 17/11 −43,2 vs
  **+160,3** · 18/11 −205,3 vs −686,5. **Veredito:** inconclusivo com sinal promissor;
  reduz a perda em 82% (curva suave, mínimo largo 15–25) mas segue negativo
  (−2,57/op < 7,5 de custo), inverte o único dia positivo e corta 43 de 50 trades
  (86% das entradas nunca estiveram certas). Threshold 20 **não** escolhido.
- **Etapas 8–10 — hipóteses de entrada:** Etapa 8 (filtro de book): "parede do lado
  oposto" **não separa** (+0,4 nos dois lados). Etapa 9 (agressão relativa à mediana
  do horário): venda prevê queda com **+6,71 bruto (K=3×, n=105)**; compra não prevê
  alta → assimetria; +6,71 < custo 7,6 e não sobreviveu ao leave-3-out. Etapa 10
  (H3 subida sem participação / H4 chegou no pico, pré-registrado em
  `hipoteses_etapa10.md`): **sanidade falhou nos 3 casos** com D_MIN = 50 pts porque
  os movimentos reais eram 12–23 pts; detecção de pico da v1 estava **errada**
  (recalculava a janela atual em vez de andar para trás). **Veredito:** 8 e 10
  negativas; 9 inconclusiva (fragilidade pós-confirmada pelo controle pareado).
- **Etapa 11 — vizinhos no espaço de contexto:** 36.601 segundos rotulados, 22
  features; os 8 casos marcados pelo Rui encontraram **4, 5, 5, 6, 4, 5, 4, 5**
  vizinhos (pedido 200; interpretação exigia n ≥ 30), distância 4–17 unidades z
  numa amostra de 36.601. Os dois casos com n≥4 (18/11 12:33:58 e 12:31:34) com
  `inc20` −0,97 / +0,97 pts/s, `pos5` 16% / 49%, razão de pico 0,26 / 0,94 —
  coerentes com a tese, mas **n = 4**. **Veredito:** inconclusivo; contexto é raro
  ou as features não o capturam — 3 dias não separam as hipóteses. Gargalo é dado.
- **Etapa 12 — teto de previsibilidade:** OLS com 7 features, treino em 16/11 e teste
  em 17 e 18/11: R² −0,0060 (30 s, 17/11), −0,0054 (30 s, 18/11), −0,0158 (60 s,
  17/11), −0,0033 (60 s, 18/11); IC de rank indistinguível de zero nas 4 células.
  **Nenhum sinal linear nem monotônico.** ρ lag1 dos retornos de 60 s = +0,989:
  20.653 segundos valem n_eff = 116 (fator 0,006; z inflado 13,3×). sd(ret 60 s) =
  69,6 pts; 30 obs independentes/dia → 7,6 pts exige 658 obs = **21 dias**, 10 pts
  = 12 dias, 15 pts = 5,4 dias. 28 h em 6 dias ≈ 180 efetivos vs 28 h em 28 dias
  (1 h/dia) ≈ 840. **Veredito:** teto zero; o gargalo é n independente, não
  não-linearidade — deep learning não resolve e o LSTM já refutado falhou por isso.
- **Etapa 13 — toque no VP móvel (77 toques):** POC fica a 447 / 757 / 406 pts em
  média; preço a ≤15 pts em 3% / 3% / 5% do dia (≤30 pts: 6% / 6% / 8%). 77 toques
  (29/19/29) com histerese (≤15 vindo de >40): V0 puro h60 +5,33, **h120 +20,67**,
  h180 +1,26 · V1 inclinação alinhada (n=17) −7,69 / −19,20 / −35,40 · V2 book
  oposto ≤1,0 (n=6) −52,47 / −78,78 / −77,99 · V3 ≤0,8 (n=4) −62,05 / −74,00 /
  −60,10 · V4 agressão ≥1,5× (n=5) +16,37 / −21,32 / −73,10. Por dia (V0): 16/11
  −13,65 em h120, 17/11 +32,58, 18/11 +47,91; agregado +20,30. **Veredito:** não
  conclusivo — todo filtro piorou; 16/11 inverte o sinal; precisa ≥200 toques e
  ≥6 dias.
- **Experimento ML (23/11, 11:00–15:00):** 2.586.721 ticks, 138.187 snapshots
  (spread p50 = 5,0), 8.902.657 contratos; barras de volume reduzem AC(1) ~10×
  (−0,004 a −0,025 contra −0,052 a −0,097 das de relógio), mas **nenhuma barra é
  normal** (JB p = 0,000). Triple barrier em barras de volume 500 (17.243): 6.669
  alvo, 10.508 stop, 66 neutro; split temporal com embargo 300 s (12.070 treino /
  4.924 teste). OOS: logística L1 **2.483 sinais, −6,16 pts/trade, total −15.292,5,
  44,3%**; LightGBM **2.592, −6,48, −16.785,0, 43,5%** (custo 7,5/RT) sobre +1,34
  e +1,02 pts brutos. **Veredito:** sem edge operável — custo 6× o sinal bruto;
  um dia só; `book_skew` dominante e features concordam entre modelos (pista, não
  achado).

---

## Armadilhas de método (vieses encontrados e como cada um foi pego)

1. **Comparar a regra com ela mesma.** "Agressão inferida é 100% coerente" era
   tautologia (o lado é definido por `last == ask → +1`). Pego na Etapa 3; desde
   então agressão é **ESTIMADA**, nunca "medida".
2. **Retorno no preço que define o sinal.** Medir `last→last` quando o `last` gera o
   delta embute bid-ask bounce de **±3,2 pts** e inventou a "reversão" da Etapa 4.
   Pego na Etapa 5 pelo teste T1–T4 (troca de preço de referência inverte o sinal);
   regra permanente: retorno sempre no **mid** quando o `last` participa do sinal.
3. **Vocabulário tomado por contradição.** M1 (aposta contra o agressor, `-r`) e
   Etapa 4 (correlação direta) mediam a mesma coisa com sinais opostos na fórmula.
   Pego na reconciliação Etapa 5.1–1.2.
4. **Observação tratada como independente.** Tick tem ρ lag1 = 0,934 (fator 25,42
   na Fase 0) e retorno de 60 s tem ρ = 0,989 (n_eff 116 em 20.653). Cada vez que
   se usou n bruto, apareceu "significância" que sumia na checagem por dia; em h300
   o IC erra por 3× (lag1 = 0,805). Pego na Fase 0 e na Etapa 12.
5. **Efeito que mora na cauda.** A "continuação" no mid vira **negativa** sem os 5%
   maiores (+1,241 → −0,516) e o alpha de absorção fora da VA cai de +43,5 para
   +25,5 (IC cruza zero) sem 3 eventos. Pego em Etapa 5.2 e no controle pareado.
6. **Controle que carrega o viés do dia.** Comparar evento contra zero mistura o
   mecanismo com a tendência da sessão (17/11 +8,88 vs 18/11 −5,94 em h300).
   Sempre usar **controle do mesmo dia**, pareado por hora e horário.
7. **Filtro que seleciona o oposto.** Em Etapa 13, "inclinação alinhada" ao lado da
   entrada captura **rompimento**, não rejeição — o filtro mede o contrário do que a
   hipótese afirma. Só apareceu porque o resultado invertia.
8. **Bug silencioso de janela deslizante.** `etapa11` v1 recalculava a janela atual
   no lugar de andar para trás (`pico_c`, `razao_pico` errados; depois também na
   detecção de pico da Etapa 10). Nenhum resultado dessas v1 vale. Lição: teste de
   monotonicidade da janela ou um caso com resposta analítica conhecida.
9. **Linha que some em silêncio.** Triagem de `_grava` por largura de tupla: coluna
   nova sem mudar a largura = **toda linha descartada sem erro** (mesmo padrão do
   `t_recv_ns`). Pego pelo teste "colunas do INSERT == largura da tupla".
10. **Look-ahead estrutural.** `symbol_info_tick` é polling; tick entre chamadas se
    perde. Nenhum timestamp conserta — declarar em toda conclusão. Book ligado ao
    negócio sempre pelo **último snapshot com `ts <= ts_negocio`**.
11. **Relógios incompatíveis.** `time_msc` está 180 min adiantado (servidor GMT+0); a
    ponte (Wine) e o coletor não compartilham relógio. Nunca subtrair relógios de
    máquinas diferentes; latência só como RTT/2 ± variância.
12. **Bom demais para ser verdade.** 92% das colunas do replay com `bid >= ask` era
    bug de `date_trunc` + `max(volume)` misturando snapshots — corrigido com o
    snapshot mediano de cada segundo (0%, spread mediano 5,00, 10.595 colunas).
    Foi encontrado olhando a tela, não pelos testes.
13. **Procurar no lugar errado.** Rotular parquet de `last` como "mid" (−1,845 →
    +1,241) e supor `nivel=0 = topo dos dois lados` quando o ASK ocupa níveis 5–9
    (ask nulo em 100% das primeiras snapshots do experimento ML).

---

## Módulos de pesquisa vivos

`research/wbl_research/` (harness pós-20/11; os scripts `etapa*.py`,
`exporta_replay.py` e `experimento_ml_microestrutura.py` citados nas etapas
originais **não existem mais** — o harness substituiu).

| arquivo | o que faz |
|---|---|
| `runner.py` | replay → execução → trades → Monte Carlo → portão; hash de procedência |
| `experimento.py` | contrato do experimento: pré-registro imutável e auditoria |
| `relatorio.py` | CLI de uma hipótese: evidência → Monte Carlo → portão (não otimiza) |
| `dominio_compat.py` | compatibilidade com o `core` sem importar `winbookcore` |
| `mercado/banco.py` | leitura das sessões do banco para o replay, com hash de procedência |
| `mercado/copia.py` | COPY binário → NumPy (sessão em 15,7 s era o gargalo antigo) |
| `mercado/replay.py` | replay cronológico sem lookahead (prevalece a regra `ts <= t`) |
| `execucao/simulador.py` | simulador de execução realista (L2; recusa "tocou = executou") |
| `avaliacao/montecarlo.py` | Monte Carlo por blocos, com métricas de sobrevivência |
| `avaliacao/portao.py` | portão de aprovação — construído para dizer NÃO |
| `estrategias/a9.py` | o A9 real (`SessaoA9`) como baseline no harness |
| `estrategias/a9_inercia.py` | A9 com filtro de inércia (H-2026-11-19) |
| `experiencia/agressao.py` | agressão no instante da entrada (volume descartado pelo A9) |
| `experiencia/amostra.py` | MAE/MFE e tempos até cada extremo, por trade |
| `experiencia/estado_a9.py` | retrato do estado do A9 no instante da entrada |
| `experimento_inercia.py` | mede (janela, limiar, saída por inércia) sobre as mesmas sessões |
| `desvio_incremental.py` | desvio-padrão incremental (Welford) — era 82% do tempo de `passo()` |
| `zigzag_incremental.py` | zigzag O(1) amortizado por mid (substitui recálculo quadrático) |
| `zonas_incremental.py` | zonas incrementais — era o maior gargalo (não o zigzag) |

Scripts soltos em `research/*.py` (existem): `motor_v2_microestrutura.py` (sensores
normalizados + 3 máquinas de estado), `motor_v2_pivot_polars.py` (book 5+5 em uma
linha por `ts`), `motor_v2_sensores_polars.py` (OFI, microprice, reload),
`v3_contexto_polars.py` (contexto por evento), `v3_medicao_polars.py` (mede desde a
entrada até alvo/stop/horizonte), `experimento_v3_exaustao.py`, `limpeza_gap.py` /
`limpeza_gap_polars.py` (detector de lacunas), `fixture_mercado.py` (fixture
determinístico, referência da migração pandas → Polars).

---

## Fases V1 e V2 — encerramento (23–26/11/2026)

Absorvido de `FASE_V1_ENCERRAMENTO.md` e `FASE_V2_ENCERRAMENTO.md`.

**V1 — veredito:** a absorção é **fenômeno real e mensurável**, mas **não foi
convertida em trade que pague os 7,5 pts de round trip**. O meta-modelo não
separa evento bom de ruim: precisão igual à taxa base em todas as configurações.

**V2 — veredito:** **um gatilho sobreviveu a todos os controles: exaustão.**
Dos três da v2, só ela tem alpha positivo no controle por horário, no controle
de drift e no recorte dia a dia (4 de 4 dias). **Nenhum gatilho paga o custo** —
alpha da exaustão ~+3 pts contra 7,5. Subir a barreira de ±50/240 s para
±100/600 s não mudou nada.

### Erros de método da V1 (viraram regra)

1. **Recorte `11:00–15:00` hardcoded** descartava dias inteiros em silêncio
   ("sem dados completos"); o dia 26 (09:03–10:34) sumiu por isso.
2. **`split_temporal` por fração do relógio** deixava parte do dia de teste
   entrar no treino — o "fora da amostra" era mentira. Corrigido com
   `split_por_dia()`.
3. **Buraco de coleta não excluído** contamina a rotulagem: barreira de 60 s
   que pula lacuna de 338 s mede o preço de outro momento. No 24/11 os eventos
   caem de **118 para 21** quando o buraco sai.
4. **N com `n` minúsculo tratado como achado:** `+20,00` com n=12, `+27,50` com
   n=3, `+6,71` que era 76% drift. Regra: nenhuma célula entra em conclusão sem
   controle do mesmo dia.
5. **Aceitar resultado sem controle de drift** — o mais grave. Comprar num dia
   de alta parece edge.

### Bugs silenciosos da V2 (todos corrigidos)

| # | defeito | efeito observado |
|---|---|---|
| 1 | `where` sem parênteses mutilava o lado 1 do book | 0 segundos carregados |
| 2 | `reindex` com microssegundos nunca casava | `agr_2s = 0` em 100% das linhas |
| 3 | VWAP com o mesmo problema de índice | `vwap = nan` |
| 4 | `impacto_preco` = 0 em metade dos segundos | limiar p35 virava 0, nada passava |
| 5 | `TOL_ESTRUTURA = 15` cobria 1,6% do dia | absorção zerada por construção |

O nº 5 é registrado como decisão de desenho (p5 medido = 45 pts) com a ressalva
honesta: a tolerância subiu para 50 **depois** de ver que 15 zerava o gatilho.

**Regra herdada para a v3:** barreira assimétrica só se lê contra controle
aleatório do MESMO dia; abrir e fechar no mesmo lado do dia vira drift.
