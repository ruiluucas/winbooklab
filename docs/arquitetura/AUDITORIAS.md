# Auditorias — pendências, achados resolvidos e medições

Consolidação de cinco relatórios de 03/12/2026 (rodada 1, rodada 2, instanciação,
performance dos testes, plano K3/K4). O histórico de investigação foi descartado;
ficou o que ainda vale. Cada item "resolvido" traz o commit que o fechou —
`git show <sha>` é a prova.

Números são os medidos no relatório original. Nada aqui foi remedido depois: a
coluna "data" é a data da medição, não a de hoje. Item sem medição fica sem número.

---

## 1. Pendências abertas

### 1.1 A credibilidade do número da A9

| # | pendência | número que ainda vale |
|---|---|---|
| A1 | **O relatório nunca foi republicado com o custo real.** O E1 corrigiu a *origem* do custo (`custo_por_contrato` vem do domínio, 7c27377), **não** o valor: `custo_por_contrato = 2 × custo_lado_pts × estresse` continua sem slippage (`simulador.py:201`) e o `runner.py` não põe SPREAD_PTS em parte alguma. O artefato que sustenta o veredito da A9 usou **1,3 pts**; o custo real é **10,06** (`parametros.py:49` = S 5,00 + E 2,56 + C 2,50 + X 0,00). | déficit **3,76 a 8,76 pts/trade** conforme o caminho do fill. `expectancia_r = −0,2714 R/op` (n=59) com 1,3 pts — **reprovação não cai** com 10,06, mas "não paga 7,5" é inferência, não medição |
| A2 | **Expectativa bruta em pontos não publicada.** Sem `risco_pts` médio não se converte `em_r` para pontos. A afirmativa "negativo antes do custo" (rodada 1) **não se sustenta** — a rodada 2 recusou explicitamente. | ausente |
| A3 | **RESOLVIDA em `244e390`** (E2, 06/12). O default hoje deriva do domínio: `PerfilDeExecucao()` → `custo_lado_pts=2,53`, `slippage_pts=0,0` (verificado ao vivo), ou seja 10,06 de round trip. O `0,15 / 0,5` sobrevive só em `research/testes/test_execucao.py:125` como caso explícito. Resta o **A1** (republicar o relatório antigo). | 0,15 / 0,5 → resolvido |
| A4 | **Corretagem de 2,50 tem origem frágil** — vem de nota de out/2026 e precisa reapurar (`HISTORICO-DE-RESULTADOS.md §2`). O 10,06 depende dela. | 10,06 pts |
| A5 | **Divergência A9 referência × core aberta** — `HISTORICO-DE-RESULTADOS.md §1`: **−1.693,5 pts** em 16/11 (referência +1.595, n=91 vs core −98,5, n=13). Nunca fechada; `MotorA9` foi apagado, a comparação é histórica. Registro canônico é o HISTORICO, não este arquivo. | −1.693,5 pts |

### 1.2 Execução real (cadeados restantes)

| # | pendência | estado |
|---|---|---|
| X1 | **K4b — `perdas_consecutivas` real não sobrevive a restart.** O K4 derivado dos deals (71437aa) resolve o valor ao vivo, mas não há persistência do contador; a linha `perdas_consecutivas=` da sessão em `wiring.py:307` ainda injeta o P&L virtual (hoje ofuscado pelo derivado). Restart com posição aberta → contador recomeça. | não reproduzido com processo real |
| X2 | **K4 em paper não tem contador separado.** Regra proposta (PLANO_K3_K4 §3.5) — real e paper contam igual; proposta de dois contadores não implementada. | proposta, não medida |
| X3 | **`position_id` na ponte não confirmado** — `history_deals_get` repassa `position_id`/`commission`/`swap`? Sem isso não se agrupa por operação. Também não confirmado se a corretora aceita `position= ticket` no `order_send` desta ponte, nem o comportamento de `entry=3` (OUT_BY). | exige MT5 real |
| X4 | **H3 — `negocios()` sem filtro de `magic`** — outra estratégia no mesmo símbolo pode contaminar a leitura. | depende de saber se há outro robô no WINZ26 |
| X5 | **H4 — `positions_get` devolvendo `[]` durante ordem em voo** → reenvio duplicado. | não medido |

### 1.3 Dados

| # | pendência | número |
|---|---|---|
| D1 | Lacunas: o `_recupera_buraco` agora roda (N1), mas **nada persiste lacuna não recuperada** — se a recuperação falhar, o buraco ainda morre com o processo (`estado.erros`, lista em memória). O custo de recuperar está medido: **10 s → 40 ms, 60 s → 151 ms, 180 s → 503 ms**. | 3 pontos medidos |
| D2 | Drift de servidor MT5 (fuso, `time_msc` na virada de dia) **não medido no banco**. | — |

### 1.4 Concorrência (forma confirmada, nunca observada em produção)

| # | pendência | evidência |
|---|---|---|
| C1 | **C4 — ordem de locks invertida** (`estado.lock` × `_lock_fita`) entre WS e coleta. Deadlock latente, janela de µs; stress de 20 s não travou. Falta `faulthandler` no core por um pregão. Nenhum `faulthandler` no repo. | stress 20 s |
| C2 | **C3 — `on_disconnect` não dispara no fechamento normal** (rpyc manda HANDLE_CLOSE). Defesa por `fileno()` está travada (3bac23d), mas **a causa continua**: 5077 conexões, 0 "cliente saiu". | 5077 / 0 |

### 1.5 Segurança / ambiente

| # | pendência |
|---|---|
| S1 | **I3 — WS sem header `Origin` é aceito sem token** (`politica_ws.py:175`), por design: processo local ou container abre o WS e manda comandos. |
| S2 | **`ufw` sem resposta** (pede senha) — estado do firewall desconhecido. |
| S3 | **CVEs das dependências não escaneadas** (só versões lidas). |

### 1.6 Performance

| # | pendência | número |
|---|---|---|
| P1 | **`_recalcula` fallback O(n)** — 140 ms a 200k mids contra orçamento de 100 ms. Não dispara hoje (28k mids/dia). Latente. | 140 ms |
| P2 | **`AgregadoSegundo` imutável por tick** — mutar no lugar ganharia 0,58% de núcleo. **Não fazer**: quebra imutabilidade por ruído (ver §3). | 2,695 µs/tick |
| P3 | **`test_boot` usa `PORTA_WS` fixa** — pode colidir entre workers do `-n 4`; passou 2×, não foi forçado. | 2 corridas |
| P4 | **`test_boot` pula se a porta 8765 está ocupada.** O flake foi corrigido (5107d52), o skip por porta ocupada não foi tratado. | — |

---

## 2. Achados resolvidos

Achado → como foi medido → commit. Sem commit, a coluna diz onde está a prova.

| achado | medido como | commit |
|---|---|---|
| **K1** kill switch não enviava (`enviar_dict` inexistente) | 7 cenários, `ExecutorMT5` real, **0 envios** em todos | `d818de6` |
| **K2** `_pedido_fechamento` recusava posição sem `type`/`price_current` | cenário 3 da matriz B.1: erro mudava, 0 envios | `d818de6` |
| **T1/T2** mutações de risco passavam verdes | 4 de 9 mutações passavam na cópia; **9 de 9** detectadas depois (+46 testes = 882) | `d818de6`, `6670347` |
| **K3** `sessao.modo` virava `real` sem capacidade (inconsistência, **não** bypass: matriz 8/8, três eixos) | `ligar('real','CONFIRMO')` → `{'ok': True}`, modo real, 0 ordens | `fd9c2d8` |
| **K4** `perdas_consecutivas` contava P&L virtual | 5 cenários (stop −40,1 → 1; alvo +49,9 → 0; rejeitada ficava contada) | `71437aa` |
| **N1** `_recupera_buraco` com 0 chamadores (AST) | AST do módulo: 0 chamadas vs 2 de `_declara_buraco` | `4d6fec1` |
| **N2** tick fora de ordem descartado em silêncio | — | `f63a778` |
| **N3** `tick`/`book` sem PK → releitura duplicava linhas | — | `6f66521` |
| **N4** `book_ok` calculado e ignorado no health | `book_ok=False` + idade fresca → health dizia `healthy` | `bfa978e` |
| **C1** `parar()` abandonava thread viva | **4 ESTAB para 2 leitores** | `6f23ea3` |
| **C2** `reassinar()` sem lock → thread órfã | — | `dd8d998` |
| **I1** core root com `/var/run/docker.sock` RW | — | `739d3a9` |
| **I2** `ws_host` default `0.0.0.0` | default agora `127.0.0.1` (`config.py:80`) | `bfa978e` |
| **E1** custo do relatório vindo de default do harness | origem do custo passou ao domínio — **o valor não** (ver A1) | `7c27377` |
| **E3** replay só avaliava stop/alvo quando o mid mudava | — | `771ffcc` |
| **E4** `latencia_livro_idx` documentada e nunca usada | — | `c3391da` |
| **E5** OFI/dP ancorados no relógio do último tick | — | `5f3829f` |
| **E6** sem holdout: calibrava e testava nos mesmos dias | `_separa_holdout` em `relatorio.py` | `4604f42` |
| **T3** dois testes provavam a CÓPIA, não a produção | — | `801818d` |
| **Desvio populacional × amostral** na cópia do research | 288,675 vs 288,7 | `732f1fb` (núcleo: `b1fcc2e`) |
| **Suíte lenta** — 80% do tempo em 7 arquivos | 125,2 s → 26,27 s `-n 4`; 13,83 s `-m "not lento" -n 4` | `a727e17`, `58ef197` |

Dois números da rodada 2 **não foram aceitos** e valem como registro:
7 de 9 mutações detectadas (não 4 de 9 — a taxa muda com a versão do baseline), e
"9/9 detectadas" na primeira execução era **falso positivo** (baseline quebrado
por falta de `bridge/`).

---

## 3. Medições que ainda valem

Datas no formato dd/mm/aaaa. "Condição" é o que tem de ser verdade para o número valer.

| # | o quê | valor | data | condição |
|---|---|---|---|---|
| M1 | `aplicar_tick` + `tick_de_linha` | 10,8 µs (p99 31 µs) + 2,84 µs ≈ **13,6 µs/tick** | 03/12/2026 | 2.318 ticks/s sintéticos |
| M2 | CPU total do core no pico | **3,5% de um núcleo** a 2.318 ticks/s | 03/12/2026 | idem — **base da decisão de não otimizar** |
| M3 | Lote de gravação / COPY | 242 linhas a 100 ms; COPY **0,18%** de núcleo | 03/12/2026 | — |
| M4 | `AgregadoSegundo` nova instância por tick | **2,695 µs/tick**, 1,588 µs só instanciar (59%); mutar economizaria **0,58%** de núcleo | 03/12/2026 | 2.318 ticks/s, pico |
| M5 | Alocação em regime | 20.000 ticks + 2.000 snapshots em **297 ms**; objetos vivos 10.275 → 30.880 (**+20.605**) = **≈0,94 objeto/evento** | 03/12/2026 | lotes sintéticos; não há vazamento (tetos dos deques) |
| M6 | `_recalcula` O(n) | **140 ms** a 200k mids | 03/12/2026 | orçamento 100 ms; real 28k mids/dia |
| M7 | `json.dumps` | docstring diz 10,3 µs, medido **124 µs** | 03/12/2026 | 0,12% de núcleo |
| M8 | `arquiva` | 20k a 5 Hz = **0,055%** de núcleo | 03/12/2026 | — |
| M9 | Suíte — baseline | **125,2 s** serial, CPU **57%**, RSS pico **348 MB**, **836 passed · 12 skipped**, amplitude 1,2% em 3 corridas (0 flaky) | 03/12/2026 | determinística; 1,2% de vibração |
| M10 | Suíte — `-n 8` | **47,6 s**, CPU **232% de 800%** | 03/12/2026 | por isso `-n 4` (2,3×) e não `-n 8` |
| M11 | Suíte — final | **882 passed · 12 skipped**; serial **71,69 s**; `-n 4` **26,27 s**; `-m "not lento"` **13,83 s** | 03/12/2026 | 46 testes novos (8+13+25); 9/9 mutações |
| M12 | Causa do tempo: O(n²) | `zonas_de(n)` **0,22 / 1,13 / 3,43 ms** a n=1k/5k/15k; projeção 26,0 s vs medido **26,81 s** (3%) | 03/12/2026 | 1 chamada por mid, janela crescente |
| M13 | Custos da A9 — as três fontes | **7,5** (spread 5,0 + corretagem 2,5, legado); **7,56** (S+E, sem corretagem); **10,06** (S+E+C+X) | 01/12/2026 | todas round trip; só 10,06 não tem parcela duplicada/ausente |
| M14 | Custo que o artefato da A9 aplicou | **1,3 pts** (2×0,15 + 2×0,5) + spread estrutural do ladder até **~5,0** | 03/12/2026 | déficit real **3,76 a 8,76 pts** |
| M15 | `expectancia_r` da A9 | **−0,2714 R/op**, n=59 | 18/11/2026 | com 1,3 pts; ver A1 |
| M16 | Matriz de autorização K3 | **8/8** correta; três eixos independentes (CONFIRMO / modo / `MT5_ALLOW_TRADING`) | 03/12/2026 | `ExecutorMT5` real + fonte falsa |
| M17 | `zerar()` isolado (com `enviar` funcional) | aceite 10009 sem fechar → `seguro=False`; `None` nunca vira zero | 03/12/2026 | desenho correto — **não mexer** |
| M18 | Recuperação de fita | 10 s → **40 ms**, 60 s → **151 ms**, 180 s → **503 ms** | 04/12/2026 | custo de `_recupera_buraco` |

---

## 4. O que não deve ser alterado (decisões vindas das auditorias)

- **Domínio sem import externo**; **a decisão nunca lê o banco** (`test_boot` sobe com DSN morto).
- **Estratégia e coletor no mesmo processo** — separar põe um salto de rede no caminho crítico.
- **Backpressure que descarta em vez de bloquear** — falta contar o descarte, não mudar a política.
- **Zigzag: o defeito do JS JÁ FOI CORRIGIDO** (`tend = ±1`, 02/12/2026) — **não reintroduza**. `test_referencia_a9.py` falha se voltar a 0; p60/p30/mediana são idênticos (100/70/90), então a correção não invalidou o A9. Esta linha dizia "manter o defeito" e ficou para trás do código.
- **Gate de 20 sessões / 100 ops / 30 blocos** (`portao.py:97-106,169`) — reprova de verdade.
- **`ResultadoZeragem.seguro` só `True` com consulta bem-sucedida e vazia.**
- **Duas conexões `ClienteMT5`** (book + tick) — RPyC serializa por conexão; uma vira gargalo.
- **Nenhum Singleton** — injeção explícita em `wiring.montar()` é estritamente melhor.
- **Nenhuma biblioteca Rust/Cython** — 3,5% de núcleo (M2); o ganho seria ~1%, contra 5–40 ms de latência de rede.
- **Passar payload de fechamento por `envia_ordem()` abriria posição no sentido oposto** — `position` é o campo que faz fechar.

---

## Conferência do M1 de 07/12 contra o MT5 (09:30 → 09:51)

Pedido do dono: *"faz um recorte pra começar às 9:30, e das 9:30 pra frente
auditoria pra ver se os dados batem com o MT5"*.

Feita **antes** do corte, com o período ainda completo. Base: 22 barras M1
nativas do MT5 (`copy_rates_range`, timeframe 1) contra os ticks do banco
agregados por minuto.

**OHLC: 87 de 88 campos = 98,9%.**
Open, High e Low: 22/22 exatos. O único desvio de Close é 09:51 (+15 pts) —
era o **minuto em aberto** no instante da leitura, o MT5 ainda fechava a barra.

**Volume: 18 de 22 exatos = 81,8%.**
O `volume` do banco é o **`real_volume`** do MT5 (contratos), não o
`tick_volume` (nº de negócios). Confirmado em 18 minutos exatos, incluindo
o 09:37 da tela do dono: **26.921**.

Os 4 restantes — diferença líquida de **−598 pts em ~598 mil (0,1%)**:

| hora | banco | MT5 | dif |
|---|---|---|---|
| 09:43 | 22.729 | 23.209 | −480 |
| 09:46 | 64.351 | 64.395 | −44 |
| 09:49 | 27.122 | 27.902 | −780 |
| 09:51 | 15.653 | 14.947 | **+706** |

O 09:51 ser **positivo** importa: se fosse censura do `copy_ticks_from`
(`COUNT_TICKS=600`), o banco só poderia ter **a menos**. Ter mais significa
que o banco capturou o negócio antes de o MT5 consolidar a barra — os dois
medem o mesmo, em instantes diferentes de fechamento. Viés líquido de 0,1%,
em dois sentidos, não de um.

**Conclusão: os dados batem.** Não há fator de escala nem troca de unidade.

### O corte aplicado

Removido de 09:06:39 a 09:30:00: `tick` 50.034, `book` 158.860,
`book_seg` 794. A série agora começa em **09:30:00.017**.

Cobre os 6 min em que o sistema estava cego — ponte travada e banco saindo de
deadlock (corrigidos no mesmo dia). Manter aqueles 24 min seria começar a
série antes da abertura oficial da captura sem marcador que o dissesse.

Preservado para reauditoria em `dados/cortes/` (ignorado pelo git):
`tick_2026-12-07_ante0900-0930.csv` (50.035 linhas) e
`mt5_m1_2026-12-07.json` (as 22 barras). O corte limpa o banco, não o
conhecimento.
