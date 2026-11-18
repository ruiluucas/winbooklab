# AUDITORIA — winbooklab antes da refatoração

> Documento de diagnóstico. Fotografa o repositório **antes** de ser mexido.
> Commit de referência: `3034efb` (18/11/2026). Suíte de referência medida nesse
> estado: **58 passed, 9 skipped** (`cd core && python -m pytest tests -q`).

---

## 1. Mapa do que existe hoje

O código do `core` não está em `core/dominio/...`; está achatado em
`core/python/winbookcore/` — cinco módulos, cada um misturando camadas.

```
core/
  main.py                         292 l  orquestra TUDO (I/O + montagem + contrato WS)
  python/winbookcore/
    estrategia.py                 440 l  A9 puro + MotorA9 (estado + regra + ordem)
    coletor.py                    364 l  threads RPyC + Estado compartilhado + agregação SQL-shaped
    banco.py                      391 l  Gravador (fila, lote, DDL, conexão) + SELECT de aquecimento
    servidor_ws.py                202 l  transporte WS + envelope + autorização de modo
    mt5_cliente.py                274 l  transporte RPyC + normalização do book + envio de ordem
    __init__.py                    16 l  docstring com o "mapa" de dependências
  tests/                          test_estrategia, test_pipeline, test_integracao,
                                  test_paridade_js, ponte_falsa.py
  sql/01-schema.sql                     schema TimescaleDB (tick, book, book_delta_v2, trade, zona)

app/                              Electron: main.js, preload.js,
  renderer/{app,estado,bookmap,carregador}.js, renderer/nucleo/{ponte,contrato,buffer,candles,reconexao}.js
docs/ARQUITETURA.md               304 l  bom documento de fluxo e latências, escrito ANTES do código
bridge/                           legado (ponte RPyC do host) — não é mais usado
```

O `app/` (Electron) já está razoavelmente separado: `nucleo/` é puro e testado
por `node --test` (16 testes verdes). **O problema está no `core/`.**

---

## 2. Violações encontradas

### V1 — A REGRA DE NEGÓCIO chama o adaptador de ordem (violação grave)

`estrategia.py:384-393` — o `MotorA9` (que deveria ser a regra) guarda um
`callable` de envio de ordem e o invoca diretamente:

```python
if self.modo == "real":
    self._ordem("entrada", direcao, 1, mid)      # linha 352
```

A decisão "entrar com 1 contrato, direção +1" é domínio. O *efeito* de mandar a
ordem ao MT5 é adaptador. Hoje os dois moram no mesmo objeto. Consequência
prática: é impossível testar a regra sem construir o motor inteiro, e trocar o
broker exige mexer no motor.

### V2 — O orquestrador escreve no estado privado do domínio

`main.py:157-160`:

```python
self.motor._ticks.clear()
for t in ticks:
    self.motor._ticks.append((t.ts.timestamp(), t.lado))
```

O `main` (camada de aplicação/infra) acessa `_ticks`, atributo privado do motor,
a cada ciclo de 100 ms. Não existe API para "repõe a janela de agressão" — então
a aplicação fura o encapsulamento. É o sintoma mais claro de que a fronteira não
existe.

### V3 — O mesmo dado mora em dois lugares (duplicação de estado)

O `Estado` do coletor (`coletor.py:87`) mantém `mids`, `mids_dia` e `ticks`.
O `MotorA9` (`estrategia.py:202-205`) mantém `mids`, `mids_dia` e `_ticks`
**de novo**. Cada snapshot é escrito nos dois. As duas cópias têm janelas
diferentes (`JAN_MEMORIA=6000` no motor vs `maxlen=6000` hardcoded no Estado) e
o `main` copia de uma para a outra a cada ciclo. Qualquer divergência entre as
cópias é um bug silencioso de janela.

### V4 — A camada de apresentação monta a regra de autorização

`servidor_ws.py:38` importa `CONFIRMACAO_REAL` de `estrategia.py`, e
`main.py:84` valida o modo antes de chamar `motor.ligar()`, que valida **de
novo** (`estrategia.py:229`). A constante de segurança vive no arquivo da regra
matemática, e a autorização está espalhada em três pontos. Funciona, mas a regra
"real exige CONFIRMO" não tem um dono único.

### V5 — God objects

Medido com `ast`:

| classe | arquivo | linhas | responsabilidades misturadas |
|---|---:|---:|---|
| `MotorA9` | estrategia.py | **239** (L186-424) | janelas de memória, cálculos, decisão, posição, P&L, envio de ordem, serialização de estado |
| `Gravador` | banco.py | **267** (L90-356) | DDL, conexão, retry, duas filas com políticas, batching, parsing de evento→linha SQL, contrato round-trip |
| `ClienteMT5` | mt5_cliente.py | **223** (L52-274) | conexão RPyC, reconexão/backoff, normalização do book, envio de ordem, leitura de env |
| `Estado` | coletor.py | 108 (L87-194) | lock, ladders, mids, ticks, agregação por segundo (formato de tabela SQL!) |
| `ServidorWS` | servidor_ws.py | 132 | transporte + envelope + push loop + comandos |
| `_grava` | banco.py | 82 (L209-290) | uma função, não um método de 5 linhas |

Funções acima de 80 linhas: `Gravador._grava` (82). `zigzag` tem 50 linhas de
código mas ~50 de docstring — está aceitável.

### V6 — Detalhe de persistência dentro do coletor

`coletor.py:123-140` — `Estado.aplica_snapshot` monta um dict com chaves
`nivel_bid`, `vol_bid`, `vol_ask`, `n_snap`, `ts` que **são exatamente as colunas
da tabela `book_seg`**. Ou seja: o formato do banco vazou para dentro do coletor.
Se o schema mudar, o coletor muda.

### V7 — Regra de domínio implementada em código de transporte

`mt5_cliente.py:243` — `if melhor_bid >= melhor_ask: return None` (rejeita book
cruzado). E `book()` faz o sort bid-desc/ask-asc. Essas são **invariantes de
domínio** (book válido tem bid < ask; lado 2 = bid) implementadas no cliente RPyC.
O domínio não consegue validar nada por si.

### V8 — `lado_inferido` é regra de domínio escrita no coletor

`coletor.py:74-84` — a regra "+1 se last >= ask, -1 se last <= bid, 0 senão" é
interpretação de mercado, pura, mas mora no módulo de threads. Não é testável
sem importar `threading` e `mt5_cliente`.

### V9 — `config` por `os.getenv` no import

`servidor_ws.py:42-45` e `mt5_cliente.py:43-45` leem variável de ambiente no
import. Isso torna impossível rodar dois servidores com porta diferente no mesmo
processo (o teste de integração contorna passando `porta=` explícito). É dívida,
não urgência.

### V10 — Código morto que confunde quem lê

- `estrategia.py:251` — `self.mids.mean if False else None  # noqa` (no-op).
- `banco.py:85-87` — `_sqlite(d)` só faz `return str(d)`; o nome mente.
- `banco.py` — `SCHEMA`/`DDL_COMANDOS` duplicam o que já está em
  `core/sql/01-schema.sql`, com diferenças reais: no `banco.py` a coluna `trade`
  é `borda_integer integer`, no `.sql` é `duracao_s double precision`. As duas
  definições não são a mesma tabela.

### V11 — Duplicação de janela/constantes

`JAN_MEMORIA = 6000` em `estrategia.py` e `deque(maxlen=6_000)` literal em
`coletor.py:100`. `200_000` aparece em `estrategia.py:31`, `coletor.py:95` e
`main.py:196/334`. Nenhum ponto único de verdade.

---

## 3. O que está BOM (não mexer)

Isto não é elogio decorativo — é o que a refatoração **preserva**:

1. **A lógica pura do A9 é exemplar.** `pct`, `zigzag`, `arredonda_tick`,
   `zonas_de`, `decisao_entrada` são funções livres, sem `self`, sem I/O,
   com docstrings que registram os defeitos conhecidos herdados do JS. O
   porte é fiel e está provado por `test_paridade_js.py`.
2. **A decisão de arquitetura central está certa e documentada:**
   memória é a fonte de verdade, banco é arquivo morto, fora do caminho crítico
   (`docs/ARQUITETURA.md` §5). Isso não se discute.
3. **O tratamento de falha do gravador é maduro:** duas filas com políticas
   opostas (arquivo descarta o antigo; decisão nunca descarta), teto de buffer,
   retry sem matar a thread. A refatoração move isso, não reescreve.
4. **O `app/` já tem núcleo puro:** `contrato.js`, `buffer.js`, `candles.js`,
   `reconexao.js` rodam no Node e no browser, com 16 testes.
5. **A ponte falsa (`ponte_falsa.py`) é uma ferramenta de teste de verdade** —
   permite provar o pipeline inteiro sem MT5 nem Windows.

---

## 4. Ordem de refatoração (e por quê dessa ordem)

A ordem é por **risco crescente de quebrar comportamento**. Cada passo roda a
suíte; nenhum passo altera regra.

| # | passo | por que nesta ordem |
|---|---|---|
| 0 | venv + suíte verde (58 passed, 9 skipped) como linha de base | sem baseline, "refatorei" é opinião |
| 1 | `dominio/` — extrair entidades e funções puras sem tocar em comportamento | é o centro da regra; o resto depende dele existir |
| 2 | `portas/` — declarar as interfaces que o domínio/aplicação precisam | só depois de saber o que o domínio precisa |
| 3 | `aplicacao/` — casos de uso com as janelas de memória e a máquina de estados | resolve V2 e V3 (dono único do estado da sessão) |
| 4 | `adaptadores/` — mover `ClienteMT5`, `Gravador`, `ServidorWS` por trás das portas | resolve V1, V6, V7, V8 |
| 5 | `infra/` — config, logging, wiring (`main.py` deixa de montar à mão) | resolve V9, e o `main` vira 20 linhas legíveis |
| 6 | fachada `winbookcore/` mantendo os nomes antigos | compatibilidade: os testes e a ponte falsa não são reescritos para "provar" a refatoração |
| 7 | testes de aplicação com dublês | prova que a regra roda sem MT5, sem banco, sem socket |
| 8 | docs harness (AGENTS.md, GLOSSARIO, ADRs, README por camada) | documentar o desenho final, não o transitório |

**Por que a fachada (passo 6) e não "renomear tudo":** se eu reescrevesse os
testes junto com o código, o verde não provaria nada — os dois lados teriam
mudado. Mantendo `from winbookcore.estrategia import MotorA9` funcionando, os
**mesmos 58 testes** rodam contra o código novo. Esse é o argumento de
não-regressão.

---

## 5. O que a refatoração NÃO faz

- Não muda `ALVO_PCT=60`, `STOP_PCT=30`, `CUSTO=7.5`, `FATOR_AGRESSAO=1.5`,
  `CAMPO=10`, `FILTRO_ZIG=50`, `PERNADAS_MIN=8`, `AGRESSAO_MIN=50`.
- Não conserta o defeito conhecido do `zigzag` (documentado e fixado por teste).
- Não muda o contrato JSON do WebSocket (`app/renderer/nucleo/contrato.js`).
- Não muda o schema do banco.
- Não toca em `bridge/` (legado) nem no `app/` além de documentação.
- Não apaga código antigo antes de o novo estar provado: o passo 6 mantém a
  fachada; a remoção dos módulos achatados é um commit separado no fim.
