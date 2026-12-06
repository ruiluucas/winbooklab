# GLOSSÁRIO — termos do domínio, com definição numérica

> Cada entrada tem fórmula, ou diz **como é medido e onde está o limite**.
> `[MEDIDO]` = execução real · `[HIPÓTESE]` = não validado.
> Constantes conferidas contra `core/python/winbookcore/dominio/parametros.py`.

## A. Dados de mercado

**Tick** — negócio da fita: `bid, ask, last, volume, time_msc`. 1 ponto = R$ 0,20
por contrato (1 contrato = R$ 20 mil de notional).

**Book / ladder** — 10 níveis (5+5) via `market_book_get`; convenção que **não se
inverte**:

| `type` | lado | `Lado` | ordem do cru | melhor preço |
|---|---|---|---|---|
| 2 | BID | `Lado.BID` | decrescente | `max(preço)` |
| 1 | ASK | `Lado.ASK` | crescente | `min(preço)` |

**Tick do WIN** — `TICK = 5` pts. Spread típico ímpar → mid cai em `.5` em **97,1 %**
dos snapshots `[MEDIDO]` em 18/11/2026 (80.708/83.114).

**mid** — `(bid + ask) / 2`; meio do book, não preço de negócio. Candles são de
**mid**.

**spread** — `ask − bid`, pts; custo implícito. `p50 = 5,0 pts` em **93,6 %** do
tempo (336.915 snapshots de 23–26/11 + 1.134 de 01/12) `[MEDIDO]`.

**Snapshot** — `ts, bid, ask, ladder, t_recv_ns`. Aceito só se `0 < bid < ask`;
book cruzado é inválido (leilão é registrado, não alimenta a regra).

**Agressão** — volume negociado **batendo** no book. Sem flag de agressor no MT5,
é **inferida**: `last >= ask → +1`, `last <= bid → −1`, senão `0` (dentro do
spread, descartado). `tick.lado_inferido` **é essa inferência**, não dado do servidor.

**Janela de agressão** — `JANELA_AGRESSAO = 30 s`, em **nº de ticks**, não volume
(herança A9). No WS `agressao` = contagem, `volAgressivo` = volume.

## B. Estrutura de preço

**Pernada** — movimento direcional com amplitude ≥ `FILTRO_ZIG = 50` pontos,
medido pelo `zigzag()` entre pivôs; a pernada é `|pivô − pivô anterior|`.

**`zigzag()` — defeito CORRIGIDO em 02/12/2026.** O porte original tinha
`tend = 0`, que satisfaz `>= 0` **e** `<= 0`: o ramo de baixa rodava na mesma
barra da alta, `ext` seguia a alta e a distância nunca abria. Serra perfeita de
100 pts dava **zero pernadas**. Medido: **246** pernadas com o defeito contra
**340** corrigidas em 18/11 (**−28 %**) `[MEDIDO]`; p60/p30/mediana idênticos
(100/70/90), então a decisão do A9 não mudava.

O código hoje usa `tend = ±1` (`dominio/a9.py`) e `test_referencia_a9.py`
**falha se o defeito voltar**. O histórico de resultados medido com o zigzag
antigo continua válido como registro do que foi medido na época — reescrevê-lo
seria apagar a medição. O que NÃO vale é reintroduzir o defeito "para preservar
paridade": a paridade que importava (p60/p30) nunca dependeu dele.

**Zona** — região onde o **tempo** foi acima do normal (densidade de tempo):

```
1. arredonda cada mid:  p = floor(mid/5 + 0.5) * 5   (half-up, não round())
2. conta n[p] = vezes que p apareceu
3. média = média(n[p]) sobre TODOS os preços visitados
4. "forte" = n[p] > média * 1.5
5. agrupa fortes CONTÍGUOS (gap ≤ 2 ticks) em [min, max]
6. descarta zona com largura < 2 ticks (10 pts)
```

Duas consequências que parecem bug e são o original: distribuição **uniforme não
produz zona nenhuma**; não há limite superior de largura (a contiguidade trava).
**Janela:** `JAN_MEMORIA = 6.000` snapshots ≈ 10 min a 10 Hz.

**Bordas / "beirada"** — `CAMPO = 2 * TICK = 10` pts; "no nível" quando
`|mid − borda| ≤ 10`.

**Alvo e stop** — percentis das pernadas **do dia** (`JAN_DIA = 120.000`, teto
`JAN_DIA_MAX = 200.000`), interpolação linear igual ao JS: `alvo = p60`
(`ALVO_PCT=60`, ~100 pts) e `stop = p30` (`STOP_PCT=30`, ~70 pts). Exigem
`PERNADAS_MIN = 8`; abaixo, alvo/stop `None` e **sem entrada**. O(1) via
`a9_incremental`.

**OBI** — painel, 5 melhores níveis de cada lado:
`OBI = (Σvol bids₅ − Σvol asks₅) / (Σvol bids₅ + Σvol asks₅) ∈ [−1,+1]`.
`OBI > 0` = mais liquidez na compra. **Descritor**, não sinal (A9 não usa).

**PFD** — "Peso do Fluxo na Direção". **Não implementado aqui**; se aparecer em
código é pesquisa do `win-estrategia` e precisa do documento de origem.

**Absorção `[HIPÓTESE]`** — volume agressivo entra e o preço **não anda**
(agressão alta + `|Δmid|` pequeno). **Exaustão `[HIPÓTESE]`** — agressão
**decaindo** ao fim de perna. Nenhuma é usada pelo A9; fixe o limiar antes.

**Alfa** — retorno **acima do custo**: `pnl = bruto − CUSTO`. `CUSTO` = soma das
parcelas, hoje **10,06 pts**/round trip (um trade "no alvo" com p60 = 100 rende
`100 − 10,06 = 89,94` pts). Sem custo, o resultado é fantasia.

| parcela | valor | status |
|---|---:|---|
| `SPREAD_PTS` | 5,00 | `[MEDIDO]`, p50 em 93,6 % |
| `EMOL_PTS` | 2,56 | tabela B3, não conferido |
| `CORRETAGEM_PTS` | 2,50 | R$0,50/R$0,20 por ponto (RLP BTG), nota OUT/2026 |
| `SLIPPAGE_PTS` | 0,00 | **não medido**; meio tick/lado somaria 5,0 |
| **`CUSTO`** | **10,06** | soma |

Antes de 02/12/2026, `CUSTO = 7.5` tratava emolumentos + corretagem como um item —
P&L superestimado em ≥ 2,56 pts/op.

**σ (sigma)** — desvio-padrão dos mids do dia. Descritor, não sinal.

## C. Regras operacionais

**Modo paper** — simulação; **nenhuma ordem sai**. `paper` nunca conta junto com `real`.

**Modo real** — dois cadeados independentes: autorização (`aplicacao/tratar_comando.py`,
`real` sem `confirmacao == "CONFIRMO"`) e capacidade (`adaptadores/mt5.py`,
`MT5_ALLOW_TRADING != 1`).

**Uma posição por vez** (A9) — com `posicao is not None`, só a gestão alvo/stop.

**Critério de entrada**:

```
1. pernadas do dia >= 8                         (PERNADAS_MIN)
2. comp + vend >= 50                            (AGRESSAO_MIN, contagem)
3. mid a <= CAMPO (10 pts) de uma borda de zona
4. borda de CIMA  + comp >= 1.5 × vend → dir = +1
   borda de BAIXO + vend >= 1.5 × comp → dir = −1
```

⚠️ Em zona **estreita** (≤ 20 pts) o mid está "na borda" dos dois lados e a ordem
do `if` decide (**compra tem precedência**) — comportamento do JS, fixado por teste.

**Saída**:

```
av = (mid − entrada) × direção
av >= alvo  → bruto = +alvo,  motivo = "alvo"
av <= −stop → bruto = −stop,  motivo = "stop"
pnl = bruto − CUSTO (10,06)
```

## D. Infraestrutura

**TimescaleDB / hypertable** — `tick, book, book_delta_v2, book_seg,
instrumentacao` são hypertables (chunk de 1 dia). Criar índice em hypertable pode
abortar a transação — por isso o DDL de `banco.py` usa `SAVEPOINT` por comando.

**volume `vol_down` `[LIMITAÇÃO]`** — volume **caiu** num preço: **execução** ou
**cancelamento**, e o book **não distingue**. Tratar `vol_down` como "consumo"
está errado.

**Arquivo morto** — o banco não está no caminho de decisão (backtest, auditoria,
replay). Se cair, a sessão continua: o gravador tem teto e descarta o **mais
antigo** (a fila de **decisão** nunca descarta).

**Ponte** — servidor RPyC que expõe o `MetaTrader5` do host (Wine). O core fala
`rpyc.classic`, **não** `mt5linux` (que gerencia container e faz `docker pull`).
