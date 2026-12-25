# Fase 3 — Lado e book (WBL-009): contratos separados + P-BOOK stateful

Base: HEAD `5d52821`. Código real lido; nenhuma alteração de produção.
Status do defeito: **confirmado no código** (WBL-009).

## 1. Convenções reais de lado encontradas

| Domínio | Representação real | Arquivo:linha | Observação |
|---|---|---|---|
| Lado do book (ladder) | `Lado` IntEnum: `ASK = 1`, `BID = 2`; aliases `LADO_BID=Lado.BID`, `LADO_ASK=Lado.ASK` | `core/dominio/lado.py:5-11` | `Snapshot.ladder: tuple[tuple[Lado,int,int],...]` (`core/dominio/mercado.py:15`) |
| Convenção "int" do MT5 | `LADO_BID = 2`, `LADO_ASK = 1` re-declarados soltos | `core/mt5_cliente.py:17-18` | usados em `mt5_cliente.py:462-465`; `book()` normaliza para `LADO_BID/LADO_ASK` |
| Agressor (tick) | `lado: int` em `Tick`, com valores `+1` (compra), `-1` (venda), `0` (neutro/inferido) | `core/dominio/mercado.py:56` (`lado: int`), `:64-65` `agressivo = lado != 0` | **não é `Lado`** — é int solto com semântica oposta |
| Flags nativas (agressor) | `TICK_FLAG_BID=2, TICK_FLAG_ASK=4, TICK_FLAG_LAST=8, TICK_FLAG_VOLUME=16, TICK_FLAG_BUY=32, TICK_FLAG_SELL=64`; `lado_das_flags`: BUY|SELL simultâneo → `0`; BUY→`+1`; SELL→`-1`; sem flag → `lado_inferido` | `core/dominio/lado.py:13-27`; `:29-36` `lado_inferido` | máscara real: `if (flags & 32) and (flags & 64): return 0` (`lado.py:21-22`) — **não é 1 nesse caso** |
| Produção do tick | `Tick(..., lado=lado_das_flags(flags, last, bid, ask), flags_tick=flags)` | `core/adaptadores/mt5.py:205,208` | `flags_tick` preserva a máscara nativa |

### Colisão concreta (confirmada)
`agressor_compra` = `lado == +1`; `LADO_ASK` = `1`. Ou seja: `agressor BUY (1) == lado de book ASK (1)`, e `SELL (-1) ≠ LADO_BID (2)`. Dois tipos semânticos distintos com a **mesma representação numérica** para um deles — `int` solto em `Tick.lado` e `Lado` IntEnum no ladder (`mercado.py:56` vs `mercado.py:15`).

### Numeração dos níveis do ladder — confirmação real
- O ladder em memória/domínio é uma tupla `(lado, preco, vol)` **sem campo `nivel`** (`core/dominio/mercado.py:15`); ordenação canônica é `por_lado()` (`mercado.py:39-44`: bids por preço desc, asks por preço asc).
- `Snapshot.valid`/`em_leilao` usam topo `bid`/`ask` (`mercado.py:28-34`).
- O `book` do MT5 é ordenado por preço em `mt5_cliente.py:468-469` e guarda `bids + asks` (`:474`); `FonteMT5.ler_book` normaliza cada nível (`mt5.py:96-99`).
- A persistência grava `enumerate(snap.ladder)` como `i` — `core/banco.py:226-231` (`(snap.ts, sym, l, i, p, v, ...)` para `i,(l,p,v) in enumerate(snap.ladder)`) — isto é, `nivel` no banco é **índice do ladder concatenado bid+ask** (0..N-1), **não** a numeração 0..4/5..9 nem 0..9/10..19.
- A referência recomposição de 20 níveis por lado aparece em `git show 4af135a:research/pre_registro_H1.md` ("`lado=1` ASK 10..19, `lado=2` BID 0..9") — é convenção de um artefato de pesquisa congelado, **não** do schema/código atual (`core/sql/01-schema.sql` não tem coluna `nivel` fixa 0..19).
- **Conclusão:** não há nenhuma numeração 0..4/5..9 ou 0..9/10..19 no código de produção atual; verificado.

## 2. Contratos separados (taxa tipada, não int solto)

| Aspecto | `Agressor` (proposto) | `LadoDoBook` (= `Lado` existente) |
|---|---|---|
| Valores | `COMPRA=+1`, `VENDA=-1`, `NEUTRO=0` (mais `INDETERMINADO` se separar do 0?) | `ASK=1`, `BID=2` |
| Origem | `lado_das_flags(flags, last, bid, ask)` (`lado.py:20`) | `lado` do ladder MT5 (`mt5_cliente.py:462-465`) |
| Invariante | BUY&SELL → 0; sem flags → `lado_inferido` | domínio exclusivo `{1,2}`; topo `bid<ask` fora de leilão |
| Não-mistura | **NÃO comparar com `LADO_ASK`/`LADO_BID`** | não usar como agressor |

> No repo real: um único `Lado` IntEnum para o book e `int` para o agressor (`mercado.py:15,56`); o contrato separado é exigência de P-BOOK/evidência, ainda **não implementado**.

## 3. Teste stateful P-BOOK por sequência de deltas

Estado = livro `dict[(lado,preco)] = vol` reconstruído das alterações do livro (não só snapshots já válidos). Entradas: sequência de operações `(lado, preco, novo_vol)` ou `(lado, preco, delta_vol)`.

| Propriedade | Checklist |
|---|---|
| i) `best_bid < best_ask` fora de leilão | `max(preco bid) < min(preco ask)` em todo passo válido; quando `bid>=ask` ⇒ marcar `em_leilao=True` (não "corrigir") |
| ii) ladder ordenado e sem duplicados | chaves `(lado,preco)` únicas; bids desc / asks asc (espelha `mercado.py:39-44`) |
| iii) mid não tautológico | `mid = (bid+ask)/2` só quando bid e ask são do **mesmo snapshot**; além disso reconstruir estado a partir da sequência de deltas e comparar nível-a-nível com o snapshot esperado |
| iv) nenhuma quantidade negativa | `vol >= 0` em todo passo; delta que leve vol<0 ⇒ falha da sequência (ou clamp documentado) |

### Oráculo
- Implementar o livro de dois lados minimamente **independente** (ex.: reimplementação em `Decimal` ou lista ordenada) e comparar com a reconstrução (não usar o próprio código de produção como oráculo).
- Gerar sequências de deltas aleatórias (determinístico, seed fixo) e verificar as 4 propriedades em cada passo (cada sequência reconstrói um livro).

### Evidência de código atual
- Não existe `book_delta_v2` escrito pelo Python (`core/banco.py` não contém `book_delta`; `core/sql/01-schema.sql:54-68` cria a tabela; nenhum `INSERT INTO book_delta_v2` no `core/`).
- `SCHEMA` de inserção em `core/banco.py:44-55` cobre `book`, `tick`, `agregado` apenas (`banco.py:381-390`).
- Portanto o estado inicial para o teste stateful hoje é o `book` de snapshots (`core/sql/01-schema.sql:30-52`), com `lado` e `nivel` como colunas — delta reconstruível só se gerado por um produtor futuro; **gap declarado**.

## 4. Veredito da frente
| Critério | Status |
|---|---|
| Contratos separados AGRESSOR vs LADO DO BOOK | OK (especificado; não implementado) |
| Máscara real de flags (BUY|SELL→0) verificada | OK (`lado.py:20-27`) |
| Numeração real do ladder | 0..N-1 via `enumerate` (`banco.py:226-231`); **sem** 0..4/5..9 no código |
| Teste P-BOOK stateful por sequência de deltas | OK (4 propriedades + oráculo independente) |
| `book_delta_v2` tem produtor? | **NÃO** — gap declarado |
| Produção intocada | OK |

## 4. Mapeamento `0..N−1` → schema TimescaleDB (`lado`, `nivel`) (esclarecimento)

Verificado no código/schema real hoje:
- **Escrita atual** (`core/banco.py:222-231` `empurra_book`): `linhas = [(snap.ts, sym, l, i, p, v, ...) for i, (l, p, v) in enumerate(snap.ladder)]` — a coluna `nivel` é o **índice `i` no ladder concatenado**, i.e. `0..N−1`, onde `l ∈ {Lado.BID=2, Lado.ASK=1}`. Não existe "lado=2 BID 0..9 / lado=1 ASK 10..19" no produtor: `core/mt5_cliente.py:462-465` faz `bids.sort(... per preço desc)`, `asks.sort(... per preço asc)` e retorna `bids + asks` (sem truncar a 5+5); `core/adaptadores/mt5.py:96-99` normaliza `l` para `LADO_BID`/`LADO_ASK` sem renumerar.
- **Schema**: `book` (`core/sql/01-schema.sql:30-52`) tem `lado smallint` e `nivel smallint`, índice único `(symbol, ts, lado, nivel, preco)` (`:51-52`), e o comment da tabela diz `'Snapshot do livro (5 bids + 5 asks). lado 2=bid, lado 1=ask.'` (`:161`). I.e. o comment assume 5+5 e **não fixa** `nivel` por lado; não há CHECK/enum que imponha `0..9/10..19`.
- **Convenção "20 níveis" só existe em pesquisa congelada**: `4af135a:research/pre_registro_H1.md:28-30` ("`lado=1` ASK 10..19, `lado=2` BID 0..9, conforme o schema atual") — mas o schema atual **não** codifica isso; ela vinha de um artifact de pesquisa que assumiu book de 20 linhas.
- **Consequência para a Fase 3**: o contrato de tipos deve fixar explicitamente a regra de `nivel` por lado. Recomendação alinhada ao produtor atual: ou (a) manter `nivel = índice no ladder concatenado (0..N−1)` e **documentar** que `lado`+`nivel` são a chave (o `lado` já discrimina o lado), ou (b) renumerar por lado `nivel_por_lado = 0..n_bids-1` para BID e `0..n_asks-1` para ASK (mais estável contra drift de N). A opção (b) é a que satisfaz a invariante de que `nivel=0` é sempre topo do lado; o código atual usa (a) e `por_lado()` (`core/dominio/mercado.py:39-44`) já dá o topo do lado por ordenação de preço, não por nível.
- **Nenhuma das duas** é "lado=1 ASK 10..19 / lado=2 BID 0..9" no core real; essa numeração é só do pré-registro congelado e **não deve** ser assumida pela integração sem mudar o produtor.
