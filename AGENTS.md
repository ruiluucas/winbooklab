# AGENTS.md — mapa e regras para quem vai MEXER no winbooklab

Repositório: laboratório de microestrutura do **WIN** (mini-índice B3). Transforma
book e fita do MT5 em sinal **no instante em que o dado chega** e arquiva depois,
fora do caminho crítico.

## A documentação tem DOIS lados — não misture

| lado | pasta | governa | envelhece quando |
|---|---|---|---|
| **Arquitetura** | `docs/arquitetura/` | como o sistema é construído e opera | o sistema muda |
| **Estratégia** | `docs/estrategia/` | o que foi testado, medido e o que sobrou | a tese muda |

Comece pelo índice de cada lado: `docs/arquitetura/README.md` e
`docs/estrategia/README.md`. Cada um lista os documentos e diz o papel de cada.

**O teste que decide onde um fato mora:** *"se a estratégia mudar, esta frase
deixa de ser verdade?"* Se sim, é de **estratégia** — mesmo que pareça técnica.

```
custo de 10,06 pts        -> estrategia (premissa de execução; era 7,5)
zigzag com/sem defeito    -> estrategia (define QUAL estratégia foi medida)
LOTE_SEG = 0,1 s          -> arquitetura (durabilidade do dado, não alpha)
camadas hexagonais        -> arquitetura
```

Isto não é organização estética. Um valor de estratégia esquecido dentro de um
documento de arquitetura **envelhece sem ninguém re-medir**: foi assim que um
custo desatualizado sobreviveu em `AGENTS.md` e `core/README.md` enquanto o
código já cobrava os 10,06 pts do domínio, e que o `GLOSSARIO` mandou preservar
um zigzag já corrigido.

Fora das duas pastas, e de arquitetura: este arquivo, `README.md`,
`core/README.md`, os `README.md` de camada, e `docs/DECISOES.md` (ADRs — cada
um diz se é de arquitetura ou de estratégia).

## 0. Por que este projeto existe

**Gerar alpha a partir da microestrutura** — operar em horizontes de segundos a
poucos minutos, explorando agressão, liquidez e dinâmica do book.

A engenharia é **meio**, não fim. A regra que decide prioridade:

> Nenhuma estratégia é confiável se a integridade dos dados que a sustentam não
> estiver demonstrada. E nenhuma estratégia é alpha só porque deu lucro histórico.

**As duas frentes são distintas e não se substituem:**

| frente | pergunta |
|---|---|
| Confiabilidade da infra | o dado que o MT5 entregou chegou íntegro ao banco? |
| Qualidade da pesquisa | o experimento mostra alpha, ou ruído e overfitting? |

Atravessando as duas: **observabilidade** — saber, em tempo real, quando algo
falhou.

### O que a medição diz hoje (05/12/2026)

Isto não é opinião de quem mantém o código; está em `docs/estrategia/HISTORICO-DE-RESULTADOS.md`:

- **Custo round trip medido: 10,06 pts** (01/12/2026).
- **Melhor gatilho sobrevivente (exaustão v2): +2,65 pts.** Lacuna: **−7,41**.
- **Refutados:** os 4 mecanismos M1–M4, as **7 etapas** 7–13, absorção, sweep e
  meta-labeling. Sobreviveu **um** gatilho — e ele não paga o custo.

**"7 etapas refutadas" ≠ 7 hipóteses independentes.** São 7 **mecanismos
distintos** (stop, filtro de book, agressão vs mediana, padrões H3/H4, vizinhos
em 22 features, teto de previsibilidade, volume profile), mas vários rodaram
sobre o **mesmo dado e o mesmo desenho** — refutar um não isola a família
inteira. Antes de descartar uma família, olhe `HISTÓRICO §C` e pergunte se a
configuração era justa, não só se o número era negativo.

**E "passou no teste" ≠ robusto.** M1 (fade de agressão) passou no Holm com
p=0,004 e **mesmo assim não é edge**: com 4 dias-cluster o IC95 encosta em zero
(`[−6,72; −0,07]`), e sem 19/11 vira `[−5,33; +0,01]` — cruza zero.

**O projeto ainda não tem alpha.** Infraestrutura **implementada e parcialmente
validada**: a integração real com o MT5 e as garantias de integridade temporal
seguem **pendentes** (ver §5.1.0). A pesquisa não achou edge que vença o custo.

Enquanto for assim, o trabalho honesto é **infra + pesquisa rigorosa**, e
"estratégia lucrativa" não entra em relatório sem passar por rentabilidade
líquida, Monte Carlo, dispersão de parâmetros e fora-da-amostra.

Por que "parcialmente": a ponte com o terminal real não foi exercitada, a origem
do `time_msc` é desconhecida, e a recuperação de fita só rodou contra dublê. O
que está provado é o comportamento do **código**, não o do **sistema**.

**Não é HFT.** O alvo é segundos a poucos minutos, com a latência real do MT5.
Microssegundo não está no escopo e persegui-lo desvia do que importa.

### As duas trilhas

| trilha | o que é | estado |
|---|---|---|
| **A — confiabilidade do dado** | captura real, integridade de tick/book, persistência, reconciliação origem↔banco | **em andamento**; é pré-requisito da B |
| **B — descoberta de alpha** | hipóteses de microestrutura, experimentos reproduzíveis, custo realista | **parada** até A fechar; 1 gatilho sobrevivente, nenhum que pague |

### Controle de múltiplos testes — regra da trilha B

Um agente testando muitas combinações **sempre** acha algo que parece bom. Monte
Carlo e dispersão de parâmetros ajudam, mas não eliminam o viés de seleção.

Obrigatório em experimento da trilha B, antes de chamar algo de achado:

1. **Definição congelada antes de olhar retorno** (o que foi feito em `HISTORICO §C.1`).
2. **Contagem de testes feitos**, não só o resultado do melhor.
3. **Correção para múltiplas comparações** (Holm, como em M1–M4) — e saber que
   passar nela **não** basta (ver M1 acima).
4. **Controle pareado** no mesmo dia e horário.
5. **Fora da amostra por dia**, nunca por fração do relógio — o vazamento de
   split por fração já custou uma rodada inteira (V1, erro de método nº 2).

Regra herdada, que vale citar porque foi aprendida na dor: **nenhum número entra
em conclusão sem controle pareado por horário + drift aleatório + recorte por dia.**

### A regra de cada sessão

> **Toda sessão de engenharia tem de aproximar o WinBookLab da pesquisa de
> alpha — não apenas aumentar a quantidade de código e de testes.**

Sessão que só adiciona teste e refactor **não é progresso**; é manutenção. Isso
está escrito aqui porque a manutenção é mais confortável que a pesquisa: dá
problema claro, solução verificável e teste que morde. Pesquisa de alpha dá
"não" ao fim de uma semana. Quando a trilha A estiver fechada, o trabalho é B —
e B é onde o resultado pode ser vazio.

### Antes de abrir um experimento novo

Leia **`docs/estrategia/HIPOTESES.md`**. É o registro de estado de cada hipótese em sete
níveis (não investigada → em investigação → refutada → promissora → não robusta
→ validada fora da amostra → candidata operacional). **Só o último autoriza
falar em estratégia.**

Lá está o que já foi refutado e com que desenho. Repetir um experimento refutado
com a mesma configuração não é rigor, é desperdício — e pior, é a forma mais
fácil de "descobrir" algo que já se sabe ser ruído.

**Não congele a trilha B em silêncio.** Pausar novos experimentos é correto
enquanto a captura não é confiável; apagar o que já se aprendeu, não.

Este arquivo responde: *onde fica o quê, quais regras não se negociam, como rodar e testar*. Precisa dele **antes de editar código**; para só subir a stack, o `README.md` basta.

## 1. O desenho em uma tela

```
[container mt5]  :3000 VNC · :8001 RPyC
      │ RPyC (book 5+5, tick)
      ▼
[container core]  ColetarSnapshot → EstadoDeMercado + SessaoA9
      │                                   │            │
      │                                   │            └─ DecidirEntrada ─(real)─▶ ordem
      │                                   └─ PublicadorWS ─▶ :8765
      └─ Gravador (lote 0,1 s) ─▶ [container db] TimescaleDB — ARQUIVO MORTO
                                         ▲
[host] Electron app ── ws://127.0.0.1:8765 ──┘ (o app NUNCA fala com o banco)
```

Dois fatos que explicam quase tudo: (1) **memória é a fonte de verdade na sessão; o banco é
o registro** — a decisão nunca espera I/O; (2) **estratégia e coletor são o MESMO processo**.

## 2. Onde fica o quê

```
core/
  main.py                     entrypoint: orquestra o ciclo (PID 1 no container)
  python/winbookcore/
    dominio/                  ▲ NÃO importa NADA de fora (nem numpy)  (ver core/README.md)
      a9.py                   zigzag, zonas_de, pct, decisao_entrada, arredonda_tick ← a REGRA
      a9_incremental.py       zigzag/zonas/desvio O(1), provados equivalentes
      parametros.py           alvo p60, stop p30, custo 10.06 — número num só lugar
      mercado.py              Snapshot, Tick, AgregadoSegundo (entidades)
      lado.py                 Lado(IntEnum): BID=2, ASK=1 + lado_inferido()
    portas/                   ▲ Protocol: FonteDeMercado, Repositorio*, ExecutorDeOrdem…
    aplicacao/                ▲ casos de uso; usa portas, nunca adaptadores
      sessao.py               SessaoA9: janelas, posição, trades — dono do estado
      decidir_entrada.py      decide + aplica efeito pela PORTA (não chama MT5)
      tratar_comando.py       ligar/parar + AUTORIZAÇÃO de modo real
      guardiao_risco.py · emergencia.py   limites de perda e zeragem
    adaptadores/              implementam as portas (o mundo real entra aqui)
      coletor.py              Coletor + ThreadBook/ThreadTick (2 threads)
      mt5.py · postgres.py · websocket.py · historico.py   FonteMT5/ExecutorMT5,
                              GravadorPostgres, PublicadorWS, paginação de fita
    infra/                    config + wiring (composition root): Config, montar(),
                              diario_intencoes, revisao_intencoes, watchdog
    banco.py · servidor_ws.py · mt5_cliente.py · politica_ws.py · cliente_ws.py
                              ← CÓDIGO ORIGINAL na raiz do pacote (ver §7)
  tests/ · sql/01-schema.sql  108 test_*.py (ver §4) · schema TimescaleDB
app/
  src/nucleo/                 TS puro e testado (vitest): contrato, operacao, estado, reconexao
  src/componentes/            UI React atual (build Vite → dist/)
  renderer/nucleo/contrato.js contrato do WS legado (JS) · main.js · preload.js
research/                     HARNESS DE PESQUISA — reusa o A9 do core (não copia)
  wbl_research/mercado|execucao|avaliacao   replay sem lookahead · simulador com
                              latência · Monte Carlo + portão que REPROVA
  wbl_research/*_incremental  zigzag/zonas/desvio O(1), igualdade exata    testes/ 17
docs/                         ARQUITETURA · DECISOES · GLOSSARIO · RESEARCH · BOOKMAP …
                              legado/ (pesquisa encerrada)   bridge/ ponte RPyC (Wine)
scripts/                      start.sh · stop.sh · health_core.py · auditoria/
```

**A seta de dependência aponta só para dentro**: `infra → adaptadores → aplicação →
portas → domínio`. Ninguém importa para fora, exceto `main.py`/`wiring.py`. Exceção
conhecida: `adaptadores/*` importa o código original da raiz (`..banco`, `..servidor_ws`).

## 3. Invariantes que NUNCA podem ser quebradas
Várias são verificadas por teste. Vermelho? **Não "conserte o teste"** — leia o porquê.

| # | invariante | onde é garantido |
|---|---|---|
| 1 | **lado 2 = BID, lado 1 = ASK** (convenção MT5). Inverter troca compra por venda em silêncio. | `dominio/lado.py`, `test_arquitetura.py`, `nucleo/contrato.ts` |
| 2 | **`vol_down` NÃO distingue execução de cancelamento** — limitação do dado, não bug. | `core/sql/01-schema.sql`, GLOSSARIO |
| 3 | **paper e real nunca se misturam.** `paper` não gera ordem em caminho nenhum; `real` exige `CONFIRMO` **e** `MT5_ALLOW_TRADING=1`. | `aplicacao/decidir_entrada.py`, `test_cadeados_de_dinheiro.py` |
| 4 | **alvo = p60, stop = p30 das pernadas, custo 10,06 = spread 5,00 + emol 2,56 + corretagem 2,50 + slippage 0,00, campo 10, filtro 50, fator 1.5.** O `7,5` que aparece em `HISTORICO-DE-RESULTADOS`/`ETAPAS` é o número VIGENTE À ÉPOCA daquelas medições — registro histórico, não o custo de hoje. | `dominio/parametros.py`, `test_referencia_a9.py` |
| 5 | **uma posição por vez.** | `aplicacao/sessao.py` |
| 5b | **O custo tem UMA fonte: `dominio/parametros.py`.** Nunca escrever o número final (10,06) como literal em documento, teste ou relatório — cite os componentes ou importe. `CUSTO` é derivado de `SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS + SLIPPAGE_PTS`; mudar um componente tem de mover o total sozinho. Foi divergência de literal (`7,5` na doc × `10,06` no código) que produziu o achado E1. | `dominio/parametros.py`, `test_e1_custo_real.py` |
| 6 | **zigzag causal; defeito do JS CORRIGIDO** (`tend = 1` explícito). O defeito dava **246** pernadas, corrigido dá **340** (18/11); p60/p30/mediana IDÊNTICOS (100/70/90) — o A9 só usa percentis, então a correção não o invalidou. | `dominio/a9.py::zigzag`, `test_referencia_a9.py` |
| 7 | **`arredonda_tick` é half-up, não banker's.** 97,1 % dos mids do WIN terminam em .5. | `dominio/a9.py::arredonda_tick` |
| 8 | **a decisão nunca lê o banco.** O banco é arquivo, escrito em lote. | `test_boot.py` (sobe com DSN morto) |
| 9 | **contrato do WS:** `ts` em **segundos**, `pernadas` é **CONTAGEM**, `ladder` bid primeiro. Sem `ts` o app descarta. | `aplicacao/publicar_estado.py`, `nucleo/contrato.ts`, `test_boot.py` |
| 9b | **"ligado" só com `ponte=ligada` E `ativo=true`** — ligar abre a leitura do MT5 e autoriza a regra no MESMO comando; botão ligado com dado congelado é o modo de falha bloqueado pelo vigia e pelo `test_boot.py`. | `aplicacao/ligar_ponta.py`, `nucleo/operacao.ts` |
| 10 | **domínio não importa nada de fora**; aplicação não importa adaptador. | `tests/test_arquitetura.py` (AST) |

## 4. Como rodar e como testar

Testes do core (sem Docker, MT5, Windows ou banco): `cd core && python -m pytest tests -q`
(ponte real e Postgres real pulam). Sem mexer no Python do sistema: `uv venv .venv --python
3.12 && uv pip install --python .venv/bin/python -r core/requirements.txt pytest`.

| arquivo | o que prova |
|---|---|
| `test_estrategia.py` · `test_referencia_a9.py` | zigzag/zonas/percentis/decisão; 18/11 travado (340/100/70) |
| `test_paridade_js.py` | paridade com `estrategia.js` — **SKIPPED neste checkout** (`node` e `estrategia.js` ausentes). **A paridade NÃO está provada localmente**; verde aqui não significa nada. O JS vive em `docs/legado/referencia/` para quem for restaurar. |
| `test_aplicacao.py` · `test_arquitetura.py` | caso de uso (dublês) · dependência entre camadas (AST) |
| `test_pipeline.py` · `test_boot.py` | coletor→WS→banco (ponte falsa) · `main.py` real com banco fora, ligar/parar |
| `test_gravador.py` · `test_integracao.py` | DDL ⇄ schema · ponte RPyC real + Postgres real (MT5) |

`test_coletor.py` (sem thread órfã), `test_shutdown.py` (SIGTERM limpo) e ~90 outros cobrem execução parcial, fila, watchdog, diário de intenções, risco, WS etc. Research e app:

```bash
cd research && ../.venv/bin/python -m pytest testes -q
cd app && bun test tests/ && bun run test:ts    # legado JS + nucleo TS
cd app && bun run smoke                          # Electron real + mock WS
```

**O core não importa `research/`; o research importa o core** (`wbl_research/dominio_compat.py`).

**Teste novo:** regra → `test_estrategia.py` (puro); caso de uso → `test_aplicacao.py` (dublês de `tests/dubles.py`); costura → `test_boot.py` ou `test_pipeline.py`.

## 5. Ao mudar código: o caminho curto

**Antes de criar, procure.** A regra que evita 90% da dívida deste repositório:

> Nenhuma implementação nova introduz **segunda fonte de verdade** para algo que
> já tem dono. Se você está prestes a escrever uma função/classe/script que
> "faz quase o mesmo", a resposta é usar a existente — ou apagar a antiga no
> mesmo commit.

| área | onde procurar antes | já aconteceu |
|---|---|---|
| função/script | `grep -rn 'def nome'`, e veja se é `python -m` (entry point) | `preflight_coleta.py` duplicado, byte-idêntico, 249 linhas |
| classe | responsabilidades e instâncias existentes | dois `ThreadTick`; um consertado, o outro não |
| configuração | `infra/config.py` é a única leitura de env | `DATABASE_URL` documentada e nunca lida |
| contrato | `app/src/nucleo/contrato.ts` (TS) é o dono | doc listava 3 chaves; real são ~28 |
| teste | `grep '^def test_'` — não re-teste o mesmo comportamento | 0 duplicados hoje; mantenha |
| documento | `docs/`; se repetir, apague o outro no mesmo commit | `GUIA-RAPIDO.md` era o 3º mapa igual |

**Duplicação acidental × intencional.** Elimine a acidental (duas implementações
independentes do mesmo comportamento). Preserve a intencional quando ciclos de
vida, desempenho ou responsabilidades forem de fato separados — `postgres.py`
delega para `banco.py` de propósito: um fala a língua do domínio, o outro é o
`COPY FROM STDIN`. **DRY aplicado cegamente no caminho de captura custa tick.**

### 5.1 Dono de recurso (thread, conexão, processo, timer, cache)

Todo recurso que vive além da chamada que o criou precisa de **um dono
nomeado** e um `parar()` que **não minta**. A regra que nasceu de um defeito
real (05/12/2026):

> `join(prazo)` é **espera**, não garantia. Quem desiste de esperar **mantém a
> referência** — senão ninguém mais consegue esperar de novo.

O caso: `Gravador.parar()` fazia `join(5)` e logo `self._thread = None`. Com a
thread travada em I/O, a referência desaparecia: ninguém mais fazia `join`, e
como é `daemon=False` o container só morria no SIGKILL, **perdendo o drain do
buffer**. `Watchdog.parar()` tinha a mesma forma (lá é `daemon=True`, então o
estrago era outro: `iniciar()` criava uma segunda thread de watchdog).

| recurso | dono | encerra | teste |
|---|---|---|---|
| thread `gravador` | `banco.Gravador` | `parar(prazo)` — drain final | `test_lifecycle_recursos.py` |
| thread `watchdog` | `infra.Watchdog` | `parar(prazo)` | idem |
| threads book/tick | `adaptadores.Coletor` | `parar()` — recusa órfã | `test_reassinar_*`, `test_ciclo_vida*` |
| conexão Postgres | `banco.Gravador._conecta` | `_derruba()` | `test_shutdown.py` |
| conexão RPyC | `mt5_cliente.ClienteMT5` | `fechar()` | `test_ciclo_vida_conexao.py` |
| conexão WS | `cliente_ws` (picows) | `with` / `close()` | `app/src/nucleo/__tests__` |
| cobertura de fita | `dominio/CursorDeRecuperacao` | `cobertura` (tabela) | `test_recuperacao_no_boot.py` |

### 5.1.0 O que está ABERTO (não é resolvido, é registrado)

**Contador de descarte por teto é único.** `Gravador.descartados` soma os dois
caminhos: o descarte no `_empurra_arquivo` (coleta mais rápida que o banco) e o
descarte no `_devolve_arquivo` (banco fora por muito tempo, lote devolvido
estourando o teto). São diagnósticos diferentes — "escrita lenta" e
"indisponibilidade longa" — e hoje se parecem. Vai para o painel como um número
só. Separar é barato (dois contadores); **não foi feito** porque nenhuma medição
mostrou o caso ainda.

**Fronteira de cobertura não está provada.** `ts` do tick é `datetime.now(BRT)`,
relógio LOCAL de recebimento (`adaptadores/mt5.py`), enquanto `cursor.agora_s`
vem de `_relogio_servidor()` (`time.time() + _offset_srv_s`). O offset é medido
(`coletor.py`), não presumido zero. **Não há hoje campo do tick que seja, ao
mesmo tempo, relógio de origem do MT5, em segundos e contíguo** — `time_msc` é
sintético (auditoria de 04/12). Portanto: `max(ts)` como fronteira de cobertura
é uma garantia FALSA. A garantia real hoje é só o furo visível; a recuperação no
boot semeia pelo cursor, que é limitado por essa mesma base temporal.

**`+101 ms` regular: pista, NÃO diagnóstico.** O padrão (`...014, ...115, ...216`)
é regular demais para ser jitter de rede, mas isso **não** prova que a origem é
aritmética. Candidatos ainda abertos: construção sintética do `time_msc`,
arredondamento, cadência de polling, transformação na ponte, ou combinação.
Localizar exige comparar os valores brutos em cada fronteira — origem do MT5,
recebido pelo Python, entregue ao core, gravado no banco — **sem transformar o
dado antes de registrá-lo**. Não confundir a pista com a causa.

### 5.1.0-b Risco diário: o que está verificado e o que não

Investigado em 06/12/2026 (os 4 testes vermelhos eram dependência de relógio,
não defeito do guardião). Estas três coisas **foram conferidas no código**:

**1. `negocios()` indisponível é fail-closed — em todos os caminhos.**
`FonteMT5.negocios()` devolve `None` quando: a chamada levanta, a ponte devolve
`dict` (`{"erro": ...}`), ou devolve algo que não é lista. O guardião testa
`if deals is not None` e, no ramo `None`, monta retrato com
`fonte=FONTE_INDISPONIVEL` e `resultado_dia_pts=None` — que **bloqueia** entrada.
Nenhum desses caminhos devolve `[]`.

**2. "Dia" é dia CIVIL LOCAL, e o fuso do servidor nunca é passado.**
`janela_do_dia(agora, fuso_servidor=None)` usa `datetime.fromtimestamp()` sem
tz, ou seja, o fuso do processo (`TZ`, hoje `-03`). `guardiao_risco` **nunca**
chama `soma_realizado` com `fuso_servidor` — logo `dia_confiavel` é **sempre
`False`** e o motivo sai em `motivo_janela`. Isso é honesto (o número não finge
certeza) mas significa que **a janela pode estar errada se o servidor usar
outro fuso**. Aberto.

**3. Ordem: risco antes da entrada — mas só por posição no código, sem teste
de comportamento.** `wiring` chama `talvez_avaliar()` (303) antes de
`decidir.executar()` (318), e `decidir_entrada._bloqueio_por_risco` consulta
`permitido`. **Não existe** teste que observe "com o limite atingido, NENHUMA
ordem chega ao executor" — os testes do K4 verificam o `retrato`, não o envio.
Refatorar a ordem do `wiring` não seria pego. Aberto.

**O que NÃO está validado, e nenhum teste de dublê resolve:** o kill switch
contra o MT5 real — negócio fechado de verdade, `history_deals_get` com o fuso
do servidor, conta reconciliada. Isso exige sessão real.

### 5.1.1 Onde a captura parou sobrevive ao processo

`ultimo_coberto_s` vive no módulo do coletor — sobrevive a `fechar()/reabrir()`
da ponta, **não ao processo**. Um SIGKILL (OOM, reboot, `docker kill`) zerava, e
`planejar()` lê 0 como "começo de sessão, sem referência": o furo entre a última
linha gravada e a abertura ficava órfão, embora o MT5 o reenviasse de graça.

Desde 05/12/2026 a cobertura é gravada na tabela `cobertura` (~1 write/s, não
1 por lote) e **semeada no boot**, antes do laço de tick. Semeou = há furo =
`recuperacao_pendente`, o mesmo caminho da queda de ponte.

Janela exposta a um SIGKILL, medida: **até 0,3 s** (`estado.ticks` 0,2 s +
`lote_seg` 0,1 s). Pequena — e recuperável.

Três guardas no `semear_cobertura`, cada uma por um modo de falha real:
`None` (primeira sessão) não semeia; valor **no futuro** é ignorado (senão
`planejar()` calcula intervalo negativo e tudo parece coberto); valor **mais
velho que `janela_cobertura_s`** não é buscado sozinho (o MT5 pode ter
rotacionado a fita).

**Ao criar um recurso novo:** diga quem o encerra no mesmo commit. Sem dono
nomeado, o recurso vaza em silêncio — e vazamento de thread num coletor não
aparece como erro, aparece como "o container não sobe na segunda vez".

**Singletons:** não. Propriedade explícita (um objeto que recebe as dependências
em `infra/wiring.py`) é mais fácil de testar e de encerrar.

### 5.2 Onde ficam os invariantes executáveis

`core/tests/test_invariantes_estruturais.py` guarda três tabelas: duplicata
proibida, nome que engana, e `parar()` sem `is_alive()`. Cada linha tem de
declarar **qual bug ela teria pego**. Nome que você achou feio não entra —
invariante sem motivo vira folclore. Adicione só quando o defeito **já
aconteceu e passou despercebido**.

1. **Regra** (`dominio/a9.py`, `dominio/parametros.py`): rode `test_paridade_js.py` — divergir = deixou de ser a estratégia medida.
2. **Contrato do WS**: `aplicacao/publicar_estado.py` **e** `app/src/nucleo/contrato.ts` **e**
   `app/renderer/nucleo/contrato.js` — os três lados são testados.
3. **Schema**: `core/sql/01-schema.sql` **e** o DDL idempotente de `banco.py` têm de concordar.
4. **Ordem/dinheiro**: leia `docs/DECISOES.md`; os dois cadeados (§3 item 3) seguem de pé.
5. **Dependência nova**: pine em `core/requirements.txt` com o porquê — nunca `import` solto.

## 5.3 Tamanho e simplicidade — a regra do Karpathy (07/12/2026)

Fonte: a skill *andrej-karpathy coding guidelines*, pedida pelo dono junto das
regras de Python modular. O ponto dela é que **abstração é dívida, não crédito**:
cada camada a mais custa leitura futura e esconde o que o código faz.

### Os limites são MECÂNICOS, não pedidos

Configurados em `pyproject.toml` (`[tool.ruff.lint.pylint]`) e cobrados pelo
Ruff. Não depende de bom senso do agente — `ruff check` RECUSA:

| Regra | Limite | O que pega |
|---|---|---|
| `PLR0915` | 60 statements | função que faz coisa demais |
| `PLR0913` | 10 argumentos | função que sabe demais |
| `PLR0912` | 12 branches | função com caminhos demais |

Alvo de leitura (não travado por linter, porque conta linhas, não lógica):
**200–300 linhas por módulo, 40–50 por função**. O comentário conta menos que o
código: `coletor.py` tem 1.193 linhas e só 489 de código — os outros 700 são
documentação de decisão, que é ativo, não peso.

### Alteração cirúrgica

- **Edite o que a tarefa pede.** Não reformate o arquivo de passagem, não
  renomeie vizinhos, não "aproveite para limpar". O `git diff` da revisão é a
  única coisa que alguém vai ler.
- **Nenhuma abstração sem uma segunda ocorrência.** Se existe uma vez, escreva
  direto. A classe base para um único filho é custo sem retorno.
- **Não crie camada para separar o que já está separado.** `adaptadores/` que
  só repassa para `banco.py` é dívida registrada (D1, §7) — não a repita.
- **Prefira apagar a adicionar.** O melhor diff deste projeto no dia 07/12 foi
  um `notify-send` removido e 200 linhas de teste que não provavam nada.

### Antes de encerrar a tarefa

1. `ruff check core/python research core/tests` → tem que passar.
2. `pytest -q` sem pipe → tem que passar.
3. Se você adicionou um `# noqa: PLR...`, **justifique no comentário** por que
   aquela função não pode ser quebrada agora. `rg 'noqa: PLR'` lista a dívida.

**Dívida atual: 14 violações em 11 arquivos.** Pior caso:
`coletor.py::_run_janela` (63 statements, 19 branches, 249 linhas). Não cresce:
qualquer função nova acima do limite é recusada.

## 6. Armadilhas já pagas (leia antes de "melhorar")

- **`mt5linux.MetaTrader5` cria container** (procura na porta, se não achar faz pull e sobe outro). O transporte é `rpyc.classic` direto — não troque sem ler `mt5_cliente.py`.
- **RPyC serializa request/response por conexão**: daí duas conexões/threads (book e tick).
- **O recálculo do A9 é QUADRÁTICO.** `SessaoA9._recalcula()` refaz `zonas_de` + `zigzag` + `_desvio` sobre `mids_dia` a cada mid novo: ~10 ms no fim da sessão, 165 s/sessão (dia 18). `zonas_de` custa 5,9x o zigzag. Versão incremental equivalente: `dominio/a9_incremental.py`, `research/` (38x). Otimizar? meça o **fim** do dia.
- **`book_1s` já existe** como VIEW no banco antigo: usamos `book_seg`.
- **`ts` local**: `TZ=America/Sao_Paulo` no compose, senão sai 3 h adiantado da B3.
- **Banco fora no start NÃO impede subir** (o gravador acumula/descarta), mas o drain final não pode re-enfileirar (era laço infinito — corrigido, tem teste).
- **Uma decisão ruim não pode levar o book junto.** Book/tick/agregado e decisões na MESMA transação, cada decisão em `SAVEPOINT`; senão um erro em `trade` derrubava as linhas de arquivo do lote (já consumidas, não voltam). ADR-0009.
- **Leilão é mantido**: book com um lado vazio não é descartado a priori.

## 7. Dívida conhecida (não é surpresa)

- **Código antigo na raiz do pacote**: `banco.py`, `servidor_ws.py`, `mt5_cliente.py`, `politica_ws.py`, `cliente_ws.py` — os `adaptadores/` delegam para eles; remoção depois (ADR-0007). `estrategia.py` e `compat/` **já foram removidos**.
- **D1 — `trade` tem duas autorias** (`banco.py` DDL e `core/sql/01-schema.sql`); alinhadas e travadas por `test_gravador.py`, mas ainda dois arquivos para a mesma tabela.
- **D2 — `PublicadorDeEstado` mente**: a porta declara `iniciar()`/`parar()` síncronos, `PublicadorWS` expõe `iniciar_async()`/`parar_async()`. Ou a porta vira async, ou o adaptador satisfaz o nome.
- **Healthcheck do compose** só prova que a porta abriu, não que há dado chegando (ARQUITETURA §8). **`research/` não abre fonte**: `SessaoA9(...).ligar("paper")` direto, sobre replay — de propósito.

## 8. Comandos que não se inventa

```bash
ss -lnt | grep -E ':(3000|8001|8765|5435)$'   # quem está usando a porta
docker compose logs -f --tail=100 core        # log vivo do core
psql "$DSN" -c "select count(*) from book"    # arquivo morto
```
