# AGENTS.md — mapa do winbooklab para quem (humano ou IA) vai mexer aqui

Repositório: laboratório de microestrutura do **WIN** (mini-índice B3).
Transforma book e fita do MT5 em sinal **no instante em que o dado chega** e
guarda tudo depois, fora do caminho crítico.

> Este arquivo responde: *onde fica o quê, como rodar, como testar, e o que eu
> nunca posso quebrar*. Se você só tem 2 minutos, leia a seção 3 e a 6.

---

## 1. O desenho em uma tela

```
[container mt5]  :3000 VNC · :8001 RPyC
      │ RPyC (book 5+5, tick)
      ▼
[container core]  ColetarSnapshot → EstadoDeMercado + SessaoA9
      │                                   │            │
      │                                   │            └─ DecidirEntrada ─(real)─▶ ordem
      │                                   └─ PublicadorWS ─▶ :8765
      └─ Gravador (lote 1 s) ─▶ [container db] TimescaleDB — ARQUIVO MORTO
                                          ▲
[host] Electron app ── ws://127.0.0.1:8765 ──┘ (o app NUNCA fala com o banco)
```

Dois fatos que explicam quase todas as decisões de código:

1. **A memória é a fonte de verdade durante a sessão; o banco é o registro dela.**
   A decisão nunca espera I/O de disco. Se o banco cair, o sinal continua.
2. **Estratégia e coletor são o MESMO processo.** Separar viraria mais um salto
   de rede no caminho crítico.

---

## 2. Onde fica o quê

```
core/
  main.py                     entrypoint: só orquestra o ciclo (PID 1 no container)
  python/winbookcore/
    dominio/                  ▲ NÃO importa NADA de fora (nem numpy)
      a9.py                   zigzag, zonas_de, pct, decisao_entrada  ← a REGRA
      parametros.py           alvo p60, stop p30, custo 7.5 — número num só lugar
      mercado.py              Snapshot, Tick, AgregadoSegundo (entidades)
      lado.py                 Lado(IntEnum): BID=2, ASK=1 + lado_inferido()
    portas/                   ▲ interfaces: FonteDeMercado, RepositorioDeBook,
                              ExecutorDeOrdem, PublicadorDeEstado, LeitorDeHistorico
    aplicacao/                ▲ casos de uso; usa portas, nunca adaptadores
      sessao.py               SessaoA9: janelas, posição, trades — dono do estado
      decidir_entrada.py      decide + aplica efeito pela PORTA (não chama MT5)
      coletar_snapshot.py     aplica book/tick no estado e na sessão
      publicar_estado.py      monta o dict do contrato do WS
      ligar_ponta.py          ligar/parar = abrir/fechar a leitura do MT5
      tratar_comando.py       ligar/parar + AUTORIZAÇÃO de modo real
    adaptadores/              implementam as portas (é onde o mundo real entra)
      coletor.py              Coletor + ThreadBook/ThreadTick (execução, 2 threads)
      mt5.py                  FonteMT5, ExecutorMT5 (RPyC)
      postgres.py             GravadorPostgres, LeitorPostgres
      websocket.py            PublicadorWS
    infra/                    config + wiring (composition root)
      config.py               Config.do_ambiente()
      wiring.py               montar() — único lugar que conhece tudo junto
    compat/                   fachadas com os nomes antigos (ver §5)
    coletor.py                shim: só reexporta de compat/ (nada de lógica)
    banco.py, servidor_ws.py, mt5_cliente.py,
    estrategia.py             ← CÓDIGO ORIGINAL, ainda na raiz do pacote (ver §7)
  tests/                      ver §4
  sql/01-schema.sql           schema TimescaleDB
app/                          Electron no host: renderer/nucleo/* é PURO e testado
  renderer/nucleo/contrato.js O CONTRATO do WS mora aqui (normaliza o push)
  renderer/nucleo/operacao.js UM estado de operação (ligado/ligando/falhou) a
                              partir de `ponte`+`ativo`: o botão único do app
research/                     HARNESS DE PESQUISA — reusa o A9 do core (não copia)
  README.md                   como rodar, o que cada garantia custa
  wbl_research/mercado/       replay cronológico sem lookahead + carga do banco
  wbl_research/execucao/      simulador com latência, fila e parcial
  wbl_research/avaliacao/     Monte Carlo por blocos + portão que REPROVA
  wbl_research/*_incremental  zigzag/zonas/desvio O(1): 38x, equivalência exata
  testes/                     80 testes; os de equivalência exigem igualdade exata
docs/                         ARQUITETURA · DECISOES (ADRs) · GLOSSARIO ·
                              HISTORICO-DE-RESULTADOS · RESEARCH · CONTROLE_PAREADO
bridge/                       servidor RPyC da ponte (roda DENTRO do Wine)
```

**A seta de dependência aponta só para dentro.** `infra → adaptadores →
aplicação → portas → domínio`. Ninguém importa para fora, exceto `main.py`.

---

## 3. Invariantes que NUNCA podem ser quebradas

Cada uma destas é verificada por um teste. Se você mudar e o teste ficar
vermelho, **não "conserte o teste"** — leia o porquê.

| # | invariante | onde é garantido |
|---|---|---|
| 1 | **lado 2 = BID, lado 1 = ASK** (convenção MT5). Inverter troca compra por venda em silêncio. | `dominio/lado.py`, `test_arquitetura`, `contrato.js` |
| 2 | **`vol_down` NÃO distingue execução de cancelamento.** É limitação do dado, não bug a corrigir. | `sql/01-schema.sql`, GLOSSARIO |
| 3 | **paper e real nunca se misturam.** `paper` não gera ordem em caminho nenhum; `real` exige CONFIRMO **e** `MT5_ALLOW_TRADING=1`. | `aplicacao/decidir_entrada.py`, `adaptadores/mt5.py` |
| 4 | **alvo = p60, stop = p30 das pernadas, custo 7.5, campo 10, filtro 50, fator 1.5.** | `dominio/parametros.py`, `test_constantes_do_a9_nao_mudaram` |
| 5 | **uma posição por vez.** | `aplicacao/sessao.py`, `test_motor_uma_posicao_por_vez` |
| 6 | **o zigzag é causal e o defeito do JS foi CORRIGIDO** (`tend = 1`, direção explícita). O defeito (`tend = 0`, duas seções por barra) dava 245 pernadas; corrigido, 340. p60/p30/mediana IDÊNTICOS (100/70/90) — por isso a correção não invalidou o A9, que só usa percentis. `test_referencia_a9` trava 340. | `dominio/a9.py::zigzag`, `test_referencia_a9` |
| 7 | **`arredonda_tick` é half-up, não banker's.** 97,1 % dos mids terminam em .5. | `dominio/a9.py::arredonda_tick` |
| 8 | **a decisão nunca lê o banco.** O banco é arquivo, escrito em lote. | `test_boot` (sobe com DSN morto) |
| 9 | **contrato do WS:** `ts` em segundos, `pernadas` é CONTAGEM, `ladder` bid primeiro. Sem `ts` o app descarta o frame. | `aplicacao/publicar_estado.py`, `contrato.js`, `test_boot` |
| 9b | **"ligado" só com `ponte=ligada` E `ativo=true`.** Ligar abre a leitura do MT5 e autoriza a regra no MESMO comando; parar fecha as duas. Botão ligado com dado congelado é o modo de falha que o vigia (`main`) e o `test_boot` bloqueiam. | `aplicacao/ligar_ponta.py`, `main.py`, `nucleo/operacao.js` |
| 10 | **domínio não importa nada de fora**; aplicação não importa adaptador. | `tests/test_arquitetura.py` (AST) |

---

## 4. Como rodar e como testar

### Testes (não precisa de Docker, MT5, Windows nem banco)

```bash
cd core
python -m pytest tests -q          # 140 passam; os de ponte real pulam
```

Ambiente reprodutível sem mexer no Python do sistema:

```bash
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python \
  pytest psycopg2-binary rpyc websockets
.venv/bin/python -m pytest tests -q
```

| arquivo | o que prova | precisa de |
|---|---|---|
| `test_estrategia.py` | zigzag, zonas, percentis, decisão, paper/real | nada |
| `test_paridade_js.py` | **paridade com `estrategia.js`** sobre o dia real | `node` + repo `win-book-lab` |
| `test_aplicacao.py` | **um teste por caso de uso, com dublês** | nada |
| `test_arquitetura.py` | regra de dependência entre camadas (lê o AST) | nada |
| `test_pipeline.py` | coletor → estratégia → WS → banco, com ponte falsa RPyC | — |
| `test_boot.py` | `main.py` sobe de verdade e serve o WS **com o banco fora**; ligar/parar abrem e fecham a ponta | nada |
| `test_coletor.py` | ligar/parar o coletor (ponte falsa): sem thread órfã, sem conexão acumulada | nada |
| `test_shutdown.py` | SIGTERM encerra limpo (o drain não pode virar laço) | nada |
| `test_gravador.py` | DDL de `trade` ⇄ schema canônico; decisão recusada **não** derruba o book do lote | nada (SQLite) |
| `test_integracao.py` | ponte RPyC **real** + Postgres real | MT5 aberto |

Research (harness de pesquisa — não precisa de Docker para testar):

```bash
cd research && ../.venv/bin/python -m pytest testes -q     # 80 passam
WBL_RESEARCH_DSN=postgresql://... ../.venv/bin/python -m wbl_research.relatorio
```

Protocolo completo em `docs/RESEARCH.md`. **O core não importa `research/`;
o research importa o core** por `dominio_compat.py` (caminho explícito).

App (renderer puro, roda no Node):

```bash
cd app && bun test                 # bun test tests/  (24 testes)
cd app && bun run smoke            # Electron real + mock WS (UI de verdade)
```

### Stack completa

```bash
./scripts/start.sh                 # docker compose up + healthcheck + abre o app
./scripts/start.sh --status
./scripts/stop.sh                  # volumes preservados
```

### Onde botar teste novo

- Regra de mercado → `test_estrategia.py` (função pura, sem dublê).
- Caso de uso → `test_aplicacao.py` com dublês de `tests/dubles.py`.
- Costura entre camadas → `test_boot.py` (processo real) ou `test_pipeline.py`.

---

## 5. Ao mudar código: o caminho curto

1. **Mexeu na regra?** `dominio/a9.py` + `dominio/parametros.py`. Rode
   `test_paridade_js.py`: ele compara com o JS original. Se divergir, a
   estratégia deixou de ser a que foi medida.
2. **Mexeu em ordem/dinheiro?** Leia `docs/DECISOES.md` ADR-0004 antes.
   Toda mudança aqui exige os dois cadeados continuarem de pé.
3. **Mexeu no contrato do WS?** Atualize `aplicacao/publicar_estado.py` **e**
   `app/renderer/nucleo/contrato.js` — os dois lados são testados.
4. **Mexeu no schema?** `core/sql/01-schema.sql` + `banco.py` (DDL idempotente
   que roda em banco já existente). Os dois precisam concordar.
5. **Adicionou dependência ao `core`?** Pine em `core/requirements.txt`.

`compat/` existe para os testes antigos continuarem válidos. **Não adicione
lógica lá** — se precisar de comportamento, ele pertence à camada real.

---

## 6. Armadilhas já pagas (leia antes de "melhorar")

- **`mt5linux.MetaTrader5` cria container.** Ele procura um container na porta
  e, se não achar, faz `docker pull` e sobe outro. O transporte é `rpyc.classic`
  direto. Não troque sem ler `mt5_cliente.py`.
- **RPyC serializa request/response por conexão.** Daí duas conexões/threads
  (book e tick). Compartilhar uma conexão transforma 10 Hz em fila.
- **O recálculo do A9 é QUADRÁTICO, não "< 1 ms".** `_recalcula()` refaz
  `zonas_de` + `zigzag` + `_desvio` sobre `mids_dia` a cada mid novo, e a
  janela cresce o dia todo. Medido (18/11, sessão real): 0,2 ms no início,
  ~10 ms no fim, 165 s por sessão. `zonas_de` é 5,9x mais caro que o zigzag.
  O `research/` tem versões incrementais **provadas equivalentes** (38x). Se
  for otimizar o core, meça também o fim do dia — a medição do começo engana.
- **`book_1s` já existe** no banco antigo como VIEW. Usamos `book_seg`.
- **`ts` local**: `TZ=America/Sao_Paulo` no compose. Sem isso o `ts` sai 3 h
  adiantado em relação à sessão da B3.
- **Banco fora no start NÃO impede subir.** O gravador acumula/descarta. Mas o
  drain final não pode re-enfileirar (era laço infinito — corrigido, tem teste).
- **Uma decisão ruim não pode levar o book junto.** `_grava` roda book/tick/
  agregado e as decisões na MESMA transação; cada decisão vai em `SAVEPOINT`
  próprio. Sem isso, uma coluna errada em `trade` derrubava as linhas de
  arquivo do lote — e essas não voltam ao buffer (`_corta()` já as consumiu).
  Foi exatamente o que aconteceu: ver ADR-0009 e `test_gravador.py`.

---

## 7. Dívida conhecida (não é surpresa)

- **O código antigo ainda está na raiz do pacote** (`banco.py`,
  `servidor_ws.py`, `mt5_cliente.py`). Os `adaptadores/` e `compat/` delegam
  para eles. A remoção é um passo separado, depois que a fachada provar
  estabilidade — ver `docs/DECISOES.md` ADR-0007.
  **`estrategia.py` foi removido em 01/12/2026**: era o `MotorA9`, substituído
  por `SessaoA9` e sem importador em produção. A cobertura dele foi resgatada
  em `core/tests/test_agressao_sessao.py`.
  `coletor.py` **também já foi removido** (era cópia morta de
  `compat/coletor.py`); `winbookcore/coletor.py` hoje é shim de 3 reexports.
- **D1 — `trade` tem duas autorias** (`banco.py::DDL_COMANDOS` e
  `core/sql/01-schema.sql`). Elas foram **alinhadas** e agora andam juntas por
  teste (`test_gravador.py`), mas continuam sendo dois arquivos que descrevem
  a mesma tabela. Consolidar exige carregar o `.sql` como recurso do pacote —
  ver ADR-0009.
- **D2 — `PublicadorDeEstado` não é honrada pelo adaptador.** A porta declara
  `iniciar()`/`parar()` síncronos; `PublicadorWS` implementa
  `iniciar_async()`/`parar_async()` e levanta se alguém chamar o nome da
  porta. Ninguém chama (`publicar()` não é usado). É contrato que mente: ou a
  porta vira async, ou o adaptador satisfaz o nome.
- **`config` por `getenv`** ainda ocorre dentro de `servidor_ws.py` e
  `mt5_cliente.py` (herança). `infra/config.py` é o caminho novo.
- **Healthcheck do compose** só prova que a porta abriu, não que há dado
  chegando (`docs/ARQUITETURA.md` §8).
- **`research/` e `MotorA9` legado não abrem fonte.** Eles chamam
  `SessaoA9(...).ligar("paper")` direto e rodam sobre replay, não sobre a
  ponte — de propósito. No core, quem liga a fonte é `LigarPonta`; se um dia
  o research precisar do caminho real, ele passa por `TratarComando`.

---

## 8. Comandos que não se inventa

```bash
ss -lnt | grep -E ':(3000|8001|8765|5434)$'   # quem está usando a porta
docker compose logs -f --tail=100 core        # log vivo do core
psql "$DATABASE_URL" -c "select count(*) from book"   # arquivo morto
```
