# DECISÕES — ADRs curtos do winbooklab

Formato: **contexto → decisão → consequência**. Cada ADR registra o *porquê*,
não o *como* (o como está no código). Data do registro, não da primeira ideia.

Status possíveis: `aceita` · `substituída por NNNN`.

---

## ADR-0001 — Camadas explícitas (Clean Architecture) no `core`

**Contexto.** O `core` nasceu achatado: `estrategia.py` misturava cálculo,
posição e envio de ordem; `main.py` montava tudo à mão e escrevia em atributo
privado do motor (`main.py:157` fazia `motor._ticks.clear()`); o coletor
guardava cópia das mesmas janelas que o motor (auditoria §V2, §V3).

**Decisão.** Separar em `dominio/ → portas/ → aplicacao/ → adaptadores/ →
infra/`, com a seta de dependência apontando só para dentro. A regra é
**verificada por teste** (`tests/test_arquitetura.py`, leitura de AST), não por
disciplina.

**Consequência.** +5 pacotes e algum `import` a mais; em troca, a regra de
mercado roda em teste sem MT5, sem banco e sem socket, e trocar broker/banco
passa a ser escrever um adaptador. A fachada `compat/` existe para os 58 testes
originais continuarem provando não-regressão sem serem reescritos.

---

## ADR-0002 — O banco é arquivo morto, nunca barramento

**Contexto.** No desenho antigo (`win-book-lab`) o `estrategia.js` fazia
`SELECT` no Postgres a cada passo. A decisão herdava `vacuum`, lock de escrita
e latência de disco — o único salto com cauda longa no caminho crítico.

**Decisão.** A **memória é a fonte de verdade durante a sessão**; o banco é
escrito em lote (1 s ou 500 linhas), fora do caminho da decisão.
`depends_on: db: service_started` (não `healthy`) é proposital.

**Consequência.** O sinal continua com o banco fora (`test_boot` prova com DSN
morto). Em troca, o banco pode perder amostras: o buffer tem teto e descarta o
mais antigo — exceto a fila de decisão, que **nunca** descarta.

---

## ADR-0003 — Domínio puro e funções livres para o A9

**Contexto.** O A9 foi validado com `estrategia.js`. O risco ao portar é
"melhorar" a matemática e perder o histórico medido.

**Decisão.** `pct`, `zigzag`, `arredonda_tick`, `zonas_de`, `decisao_entrada`
são **funções livres** (sem `self`), sem I/O, e o port é literal — inclusive
dos **defeitos** (`tend` preso em 0 em `zigzag`; `arredonda_tick` half-up).
Paridade com o JS é um teste que executa o Node (`test_paridade_js.py`).

**Consequência.** O código carrega três comportamentos que parecem bug, cada um
documentado no docstring e fixado por teste. Quem "consertar" um deles deixa a
estratégia diferente da que foi medida — a decisão é de pesquisa, não de
refactor.

---

## ADR-0004 — Dois cadeados independentes para ordem real

**Contexto.** Ordem enviada não volta. Um clique acidental (ou um bug de UI)
virando ordem em conta real é o pior modo de falha do sistema.

**Decisão.** Separar **autorização** de **capacidade**:
- autorização (`aplicacao/tratar_comando.py`): `modo:"real"` exige
  `confirmacao == "CONFIRMO"`, validado no servidor;
- capacidade (`adaptadores/mt5.py`): `MT5_ALLOW_TRADING=1` no ambiente.

**Consequência.** Duas variáveis para operar de verdade — o que é o ponto. O
domínio **não sabe** se pode operar: ele só diz "deveria entrar em +1 @ preço".
`DecidirEntrada` consulta a porta; o adaptador decide se tem capacidade.
O teste `test_caso_decidir_paper_nunca_chama_o_executor` trava o invariante.

---

## ADR-0005 — Estratégia no mesmo processo do coletor

**Contexto.** A tentação natural é separar a estratégia num serviço/conteiner.

**Decisão.** Mesmo processo, comunicação **em memória**.

**Consequência.** Um salto de rede a menos no caminho crítico (o gargalo real
é a ponte RPyC, 6–48 ms `[MEDIDO]`). Em troca, não se pode escalar a
estratégia separadamente nem reiniciá-la sem reiniciar a coleta — aceitável
para uma sessão de pregão e um contrato.

---

## ADR-0006 — RPyC clássico, duas conexões, não `mt5linux`

**Contexto.** `mt5linux.MetaTrader5(host=, port=)` **não** é cliente RPyC: o
`__init__` procura container na porta e, se não achar, faz `docker pull` e sobe
outro (medido: 66 s, ~4 GB, criou `mt5linux-18813` e tomou a 8080 do firecrawl).

**Decisão.** `rpyc.classic.connect` direto, com `MT5_CLIENT=mt5linux`
disponível como opt-in. **Duas conexões** (book e tick), uma por thread, porque
RPyC clássico serializa request/response por conexão.

**Consequência.** Um `market_book_get` de 6–48 ms não bloqueia a leitura de
tick. Compartilhar conexão entre threads transformaria 10 Hz em fila — é o tipo
de "otimização" que degrada.

---

## ADR-0007 — `compat/` em vez de reescrever os testes

**Contexto.** Refatoração grande. Se os testes fossem reescritos junto com o
código, o verde não provaria nada: os dois lados teriam mudado.

**Decisão.** Manter os nomes antigos (`winbookcore.estrategia.MotorA9` etc.)
como fachadas finas sobre as camadas novas, **durante** a migração.

**Consequência.** Os mesmos 58 testes rodaram antes e depois da refatoração
(`58 → 103 passed`, zero regressões). Dívida assumida: existem dois caminhos de
import. A remoção dos módulos achatados é um passo separado, com a fachada
provando estabilidade primeiro. **Regra:** nada de lógica nova em `compat/`.

---

## ADR-0008 — Erro de ordem é dado, nunca exceção que derruba o sinal

**Contexto.** Um `order_send` que levanta dentro do laço de decisão pararia a
estratégia no meio de uma posição aberta — o pior momento possível.

**Decisão.** `ExecutorDeOrdem.enviar` devolve `ResultadoOrdem(ok=bool)`; o
adaptador captura tudo. `DecidirEntrada` registra em `sessao.ultimo_erro` e
segue. A posição continua sendo gerenciada.

**Consequência.** Falha de ordem aparece no painel (campo `erro`) em vez de
matar o processo. Em troca, um erro persistente é silencioso para quem só olha
o log do container — por isso o campo vai no contrato do WS.

---

## ADR-0009 — DDL de `trade` com autor único: o schema canônico

**Contexto.** A tabela `trade` tinha **duas autorias divergentes**:
`banco.py:70` criava `(ts, evento, pnl, borda_integer)` e
`core/sql/01-schema.sql` criava `(aberto_em, fechado_em, alvo, liq,
duracao_s)`. O `INSERT` do gravador escrevia no formato do schema, a DDL que
rodava no container era a do `banco.py`. O bug ficava invisível porque todo
banco nasce passando pelo initdb (`01-schema.sql`); só um banco criado
exclusivamente pelo DDL do `banco.py` falharia — e aí **todo** lote com
decisão quebrava.

Pior: o `except` do `_grava` envolvia os INSERTs de book/tick/agregado **e** o
laço de decisões. Uma decisão recusada abortava a transação e levava junto as
linhas de arquivo do mesmo lote, que não voltam ao buffer (`_corta()` já as
consumiu). O dado caro caía por causa do dado acessório.

**Decisão.** (1) A DDL de `trade` no `banco.py` passa a ser **idêntica** à do
`01-schema.sql` — mesmas colunas, tipos e NOT NULL. (2) Cada decisão roda em
`SAVEPOINT` próprio: se o banco recusar, rola para o savepoint, registra
`ultimo_erro` e o lote de book segue. (3) `self._aberto = None` só depois do
INSERT dar certo, para uma saída recusada não perder o round trip.

**Consequência.** As duas autorias continuam existindo (o `.sql` é o init do
compose, o `banco.py` é o DDL idempotente do que já existe), mas agora
**andam juntas por teste**: `test_ddl_de_trade_casa_com_o_schema_canonico` e
`test_insert_de_trade_casa_com_a_ddl_do_banco` quebram se alguém mexer em uma
só. A duplicação de autoria em si (**dívida D1** em `AGENTS.md` §7) permanece:
consolidar exige carregar o `.sql` como recurso do pacote — decisão adiada de
propósito, porque não é o que causa o bug.

**Não muda:** nenhum contrato do WS, nenhum parâmetro do A9, nenhuma coluna
consumida pelo app.

---

## ADR-0010 — Um controle de operação: "ligar" abre a ponta E autoriza a regra

**Contexto.** O app tinha três controles: botão ▶ (ligar a estratégia), botão
■ (parar) e toggle paper/real. Enquanto isso, o coletor subia junto com o core
e lia o MT5 o dia todo, independente do botão. Resultado: "ligar MT5" e
"ligar a estratégia" eram decisões separadas, e nenhum dos dois estados
sozinho deixava o sistema operando — estratégia ligada sem fonte fica muda;
fonte ligada sem estratégia só enche memória (e, em modo real, o banco).

**Decisão.** `{"cmd":"ligar"}` passa a fazer o ciclo inteiro (`LigarPonta`):
abrir as conexões, subir as threads, semear o dia e autorizar a regra; só
depois o ack. `{"cmd":"parar"}` fecha tudo. O push ganha `ponte` e
`ponte_erro`, e o app desenha **um** botão a partir de `ponte` + `ativo`.
O boot mantém o core funcionando sozinho (`WBL_BOOT_MODO`, padrão paper),
porque o app pode não estar aberto.

**Consequência.** O ack de `ligar` voltou a ser visível no app (antes o
`evento`/`ok` do ack não era lido) e agora significa "está ligado", não "vai
ligar". O comando ficou bloqueante: o servidor WS o executa por
`asyncio.to_thread`, fora do loop do push — senão a tela congelava no clique.
Um `ligar` que falha no meio deixa a ponte em "desligada" e o motivo no painel;
se foi o operador que pediu, o laço do core insiste sozinho (a primeira
tentativa que der certo aplica o mesmo modo). O cadeado do modo real continua
**antes** de qualquer I/O: real sem CONFIRMO não abre conexão nenhuma.
O legado (`MotorA9`, `research/`) não foi tocado — ele roda sobre replay.
