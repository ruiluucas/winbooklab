# DOUTRINA — regras que governam qualquer número neste projeto

> Funde a doutrina herdada do coletor v5 (`win-book-lab`, desativado 01/12/2026)
> e o guia de engenharia do motor de microestrutura. Só entra o que governa uma
> decisão. Protocolo estatístico em `RESEARCH.md`; réguas/becos em `METODO-E-BECOS.md`.

## 1. Pré-registro antes de olhar o dado

**Erro pago (13/11/2026):** 6 horizontes × 4 limiares = 24 comparações sobre os
mesmos 80 min, e destacou-se a melhor (5 min, 62,5 %, +50,6 pts/op). Isso é
seleção sobre ruído — a amostra virou exploratória e **queimada**.

| item | regra |
|---|---|
| hipótese | **uma** primária, pré-registrada, sozinha |
| secundárias | família declarada, correção de **Holm** (α = 0,05) |
| amostragem | 1 obs a cada `h` min — **sem sobreposição** |
| mínimo | 20 sessões com regimes variados |
| amostra que escolheu | **queimada**, não confirma |

A primária **não** entra na família Holm (é única, não escolha entre alternativas).

## 2. O que a fonte não permite (revisado 01/12/2026)

| # | limitação | status |
|---|---|---|
| 1 | profundidade de **5 níveis/lado** (`market_book_get` devolve 10) | VALE |
| 2 | **polling, não eventos** — mudanças entre leituras invisíveis | VALE |
| 3 | sem distinguir **cancelamento vs execução** por snapshot | VALE |
| 4 | timestamp do book é relógio **local**, sem hora do servidor | VALE |
| 5 | `copy_ticks_from` devolvia 0 | **CAIU** (era ponte RPyC quebrada) |

De 1 a 4: "desequilíbrio do livro" é "dos 5 primeiros níveis do lado da BTG".

## 3. OFI do paper não é observável

Cont, Kukanov & Stoikov (2014) definem OFI **por eventos** no melhor nível —
cada termo exige saber o que aconteceu *entre* dois estados. Com snapshot de 5
níveis a ~8 Hz: sem add/cancel/execução, sem separar execução de cancelamento,
sem profundidade além de 5. Um add de 100 e um cancel de 100 entre snapshots
aparecem como **zero** — "OFI do paper" seria falso. O `winbooklab` usa OFI
**normalizado pela profundidade média do topo** (`profundidade_l1`): *fração do
livro consumida por segundo*, nome que declara a adaptação.

## 4. Resolução de janela

Janela de fluxo precisa conter **≥ ~4 observações** na taxa real; abaixo mede o
ruído de amostragem. (A ~4,22 Hz, 250 ms = 1,05 snapshot; 1 s = 4,22.) Hoje ~17
ticks/s e ~8 snap/s → mínimo ~0,25 s (tick) e ~0,5 s (snapshot). **Verificar
antes de adotar; não herdar 1 s por hábito.**

## 5. Engenharia do motor — acumular, nunca re-varrer

- **Incremental.** Dict `price_bin → nível` que só cresce; "janela rolante" tem de
  **decrementar** na expiração (`deque` + total corrente por lado, não `sum()`).
- **O(n²) escondido é invisível lendo o código.** Um helper que somava a janela
  inteira, chamado no laço de expiração, levava 95 µs/tick; com totais correntes,
  3,75 µs. `cProfile` nomeou em uma rodada. Orçamento vira **teste que falha**,
  não comentário: `assert us_per_event < 1000`, imprimindo a medição.
- **Bin não é `round()`.** Python é banker's (`round(2.5)==2`) e alterna para cima
  e para baixo; use `floor(preço/bin + 0.5) * bin`.
- **Volume Profile:** lado desconhecido entra em `vol_total`, não em
  `vol_compra − vol_venda` (senão subestima POC/VA). Value Area expande do POC,
  comparando vizinhos até 70 %, com desempate explícito. Cache com dirty flag
  (~2 µs). D−1 é **arquivado**, não recalculado; dia vazio não apaga o POC de
  ontem.
- **Microprice** pesa pela fila do topo: `I = Qb0/(Qb0+Qa0)`, `micro = I·ask +
  (1−I)·bid`, zero → mid. Book skew é o mesmo desequilíbrio nos 5 níveis.
- **OFI assimétrico** por cenário: bid com preço subindo → `+Qb(t)`; parado →
  `Qb(t)−Qb(t−1)`; caindo → `−Qb(t−1)` (espelhado/negado para ask). Usar a
  diferença nos três casos vira eco da variação de preço. Teste cada ramo com o
  outro lado constante.
- **Absorção ≠ exaustão.** Absorção = volume que **não moveu o preço** (agressão
  alta, `ΔP ≤ 0`, fila oposta reconstruída). Exaustão = **fluxo que morreu**
  (agressão caiu, OFI virou, preço num nível). Ambas exigem nível estrutural
  próximo; guardar só por volume confunde as duas.
- **`null` é o valor honesto de "não medido"** (OFI na 1ª snapshot, microprice em
  leilão). Nunca `0.0`, que o app desenha como leitura real.
- **Detector que nunca disparou em dado real está não testado, não funcionando.**
  Reprocessar os dias gravados, contar ativações/dia. Zero é achado de calibração.
