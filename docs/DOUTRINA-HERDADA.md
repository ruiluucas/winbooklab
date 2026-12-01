# Doutrina herdada do `win-book-lab` (13/11/2026)

> **De onde isto veio.** O repositório `win-book-lab` foi o coletor v5, antecessor
> do `winbooklab`. Ele foi desativado em 01/12/2026 e o que sobreviveu de
> verdadeiro está aqui, **revisado contra a fonte de dado atual** — não copiado.
>
> Regra que ficou: só entra o que ainda governa uma decisão. Documento que
> fotografava o estado de um código morto ficou para trás.

---

## 1. Pré-registro antes de olhar dado

Este é o bem mais valioso daquele repositório, e é uma lição paga com erro.

**O erro (13/11/2026):** foram testados **6 horizontes × 4 limiares = 24
comparações** sobre os mesmos 80 minutos de dado, e o melhor foi destacado
(5 min, 62,5%, +50,6 pts/op). Isso é **seleção sobre ruído**. A amostra virou
exploratória e **queimada**.

**A regra que nasceu:**

| item | como se faz |
|---|---|
| hipótese | **uma** primária, pré-registrada, testada sozinha |
| hipóteses secundárias | família declarada, correção de **Holm** |
| α | 0,05 |
| amostragem | 1 observação a cada `h` minutos — **sem sobreposição** |
| mínimo operacional | 20 sessões com regimes variados |
| amostra usada para escolher | **queimada**, não serve de confirmação |

**A primária NÃO entra na família Holm.** Holm controla erro tipo I *dentro de
uma família de comparações*; a primária é única e não é escolha entre
alternativas.

> No `winbooklab` a versão operacional disso é a regra de três controles
> (pareado por horário, drift, recorte por dia) e a proibição de tratar
> eventos sobrepostos como independentes.

---

## 2. O que a fonte de dado não permite (revisado 01/12/2026)

Verificado ao vivo contra o MT5 do `winbooklab`, não herdado de memória:

| # | limitação | status em 01/12/2026 |
|---|---|---|
| 1 | **profundidade de 5 níveis por lado** (`ticks_bookdepth = 5`, BTG retail) | **VALE** — `market_book_get` devolve 10, ou seja 5+5 |
| 2 | **polling, não eventos** — mudanças entre leituras são invisíveis | **VALE** |
| 3 | **sem identificação de cancelamento vs execução** por snapshot | **VALE** |
| 4 | **timestamp do book é relógio local**, sem hora do servidor | **VALE** |
| 5 | `copy_ticks_from` devolvia **0** para qualquer janela | **CAIU** — hoje devolve 500 ticks em 82 ms |

A limitação 5 caiu porque o problema não era a API: era a ponte RPyC quebrada e
o `getattr(t, "time", 0)` num dict. Ver `HISTORICO-DE-RESULTADOS.md` §7.

**Consequência de 1 a 4:** qualquer feature de profundidade agregada olha só 5
níveis. Dizer "desequilíbrio do livro" é dizer "desequilíbrio dos 5 primeiros
níveis do lado da BTG" — e o texto deve dizer isso, não a versão curta.

---

## 3. Por que o `OFI_top_classic` do paper NÃO pode ser usado

Cont, Kukanov & Stoikov (2014) definem OFI por **eventos** no melhor nível:

```
e_n =  I(P_bid >= P_bid_prev) · V_bid
     - I(P_bid <= P_bid_prev) · V_bid_prev
     - I(P_ask <= P_ask_prev) · V_ask
     + I(P_ask >= P_ask_prev) · V_ask_prev
```

Cada termo pressupõe saber **o que aconteceu entre dois estados**, não só os
estados. Com snapshot de 5 níveis a ~8 Hz isso não é observável:

| requisito do paper | temos? |
|---|---|
| sequência completa de add/cancel/execução | **não** |
| identificação de execução vs cancelamento | **não** — só Δvolume |
| profundidade além de 5 níveis | **não** |

Um add de 100 e um cancel de 100 entre dois snapshots aparecem como **zero**.
Chamar isso de "OFI do paper" seria falso.

**O que o `winbooklab` faz em vez disso:** OFI normalizado pela profundidade
média do topo (`profundidade_l1`), cuja interpretação é *fração do livro
consumida por segundo*. É adaptação declarada, e o nome diz isso.

---

## 4. Resolução de janela: por que 1 s, não 250 ms

Com o coletor a ~4,22 Hz medidos à época, uma janela de 250 ms contém **1,05
snapshot** — não dá para detectar mudança de preço com uma amostra. Uma janela
de 1 s contém 4,22.

**Regra:** a janela de uma feature de fluxo precisa conter pelo menos ~4
observações na taxa de coleta real. Abaixo disso, a feature mede o próprio
ruído de amostragem.

> No `winbooklab` atual a taxa é ~17 ticks/s e ~8 snapshots/s, então a mesma
> regra exigiria janela mínima de ~0,5 s para snapshot e ~0,25 s para tick.
> Verificar antes de adotar qualquer janela nova — não herdar 1 s por hábito.

---

## 5. Referências

- Cont, Kukanov & Stoikov — *The Price Impact of Order Book Events* (2014).
- Holm — *A Simple Sequentially Rejective Multiple Test Procedure* (1979).
