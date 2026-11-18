# GLOSSÁRIO — termos do domínio, com definição numérica precisa

> Sem definição numérica, "zona" e "absorção" viram opinião. Cada entrada aqui
> ou tem fórmula, ou diz explicitamente **como é medido e onde está o limite**.
> Marcadores: `[MEDIDO]` veio de execução real · `[HIPÓTESE]` não validado.

---

## A. Dados de mercado

### Tick
Um negócio da fita. Campos: `bid`, `ask`, `last`, `volume`, `time_msc`.
No WIN, 1 ponto = R$ 0,20 por contrato (1 contrato = R$ 20 mil de notional).

### Book / ladder
Livro de ofertas. O MT5 entrega **10 níveis** (5 bids + 5 asks) via
`market_book_get`. Convenção que **não se inverte**:

| `type` | lado | valor em `Lado` | ordem do cru | melhor preço |
|---|---|---|---|---|
| 2 | BID (compra) | `Lado.BID` | decrescente | `max(preço)` |
| 1 | ASK (venda) | `Lado.ASK` | crescente | `min(preço)` |

### Tick do WIN
`TICK = 5` pontos. O spread típico é ímpar, então o mid cai em `.5` em
**97,1 %** dos snapshots `[MEDIDO]` em 18/11/2026 (80.708 de 83.114).

### mid
`(bid + ask) / 2`. Não é preço de negócio; é o meio do book. Os candles do app
são feitos de **mid**, não de `last`.

### spread
`ask − bid`, em pontos. Custo implícito de entrar e sair.

### Snapshot
Um retrato do book em um instante: `ts`, `bid`, `ask`, `ladder`, `t_recv_ns`
(recebimento monotônico). Só é aceito se `0 < bid < ask` (book cruzado é dado
inválido).

### Agressão (volume agressivo)
Quantidade negociada **batendo** no book. O MT5 **não expõe** flag de agressor
e `copy_ticks_from` devolve 0 neste servidor, então é **inferida**:

```
last >= ask  → +1  (compra agressiva)
last <= bid  → −1  (venda agressiva)
senão        →  0  (dentro do spread: lado não observável, descartado)
```

A coluna `tick.lado_inferido` no banco **é essa inferência**, não dado do
servidor. Toda análise sobre ela tem de declarar isso.

### Janela de agressão
`JANELA_AGRESSAO = 30 s`. Agressão é contada em **número de ticks**, não em
volume de contratos (herança do A9 original).

---

## B. Estrutura de preço

### Pernada
Movimento direcional com amplitude ≥ `FILTRO_ZIG = 50` pontos, medido pelo
`zigzag()` entre pivôs. A **pernada** é a amplitude `|pivô − pivô anterior|`.

⚠️ **`zigzag()` tem um defeito conhecido e preservado.** Como `tend` começa em
0 e satisfaz `>= 0` **e** `<= 0`, o ramo de baixa roda na mesma barra e
`ext` acompanha o preço na alta — a distância nunca chega ao limiar. Numa serra
perfeita de 100 pts o resultado é **zero pernadas**. Nos dados reais: **245**
pernadas contra **339** de um zigzag de direção explícita (**−28 %**)
`[MEDIDO]`. Mas **p60/p30/mediana idênticos (100/70/90)** — e o A9 só usa os
percentis, então a decisão não muda. Corrigir invalida o histórico medido.

### Zona
Região de preço onde o **tempo** foi acima do normal (densidade de tempo).

```
1. arredonda cada mid para o tick:  p = floor(mid/5 + 0.5) * 5
2. conta quantas vezes cada p apareceu:  n[p]
3. média = média(n[p]) sobre TODOS os preços visitados
4. "forte" = n[p] > média * 1.5
5. agrupa preços fortes CONTÍGUOS (gap ≤ 2 ticks) em [min, max]
6. descarta zona com largura < 2 ticks (10 pts)
```

Duas consequências que parecem bug e são o original: distribuição **uniforme
não produz zona nenhuma** (ninguém passa de 1,5× a média), e não existe limite
superior de largura (quem impede a zona esticada é a contiguidade).

**Janela:** `JAN_MEMORIA = 6.000` snapshots ≈ 10 min a 10 Hz.

### Bordas / "beirada"
`CAMPO = 2 * TICK = 10` pontos. O mid está "no nível" quando
`|mid − borda| ≤ 10`.

### Alvo e stop
Percentis das pernadas **do dia** (`mids_dia`, até 200 mil pontos):

```
alvo = p60(pernadas)     ± no WIN, tipicamente 100 pts
stop = p30(pernadas)     ± tipicamente 70 pts
```

Exigem `PERNADAS_MIN = 8` pernadas; abaixo disso alvo/stop são `None` e
**nenhuma entrada acontece**. Percentil com interpolação linear (idêntico ao JS).

### OBI (Order Book Imbalance)
Números do painel do app, 5 melhores níveis de cada lado:

```
somaB = Σ volume(bids, 5 melhores)
somaA = Σ volume(asks, 5 melhores)
OBI   = (somaB − somaA) / (somaB + somaA)      ∈ [−1, +1]
```
`OBI > 0` = mais liquidez na compra. É **descritor**, não sinal de entrada
(o A9 não usa OBI).

### PFD (reserva)
`PFD = Peso do Fluxo na Direção`. **Não implementado neste repositório** — se
aparecer em código, é pesquisa do `win-estrategia`. Não invente a fórmula aqui:
ela pertence ao repo de pesquisa e precisa do documento de origem.

### Absorção `[HIPÓTESE]`
Situação em que volume agressivo entra e o preço **não anda** (a liquidez
absorve). Numericamente: agressão alta na janela + `|Δmid|` pequeno.
**Não é medida nem usada pelo A9.** Se for medir, defina o limiar antes de olhar
o resultado.

### Exaustão `[HIPÓTESE]`
Agressão **decaindo** ao fim de uma perna (o movimento perde combustível).
Mesma regra: não é usada pelo A9 e precisa de limiar declarado antes.

### Alfa
Retorno **acima do custo**. No A9: `pnl = bruto − CUSTO`, `CUSTO = 7.5` pts por
round trip (spread + corretagem). Um trade "no alvo" com p60 = 100 pts rende
`100 − 7.5 = 92.5` pts. Sem subtrair custo, todo resultado é fantasia.

### σ (sigma)
Desvio-padrão dos mids da janela do dia. **Descritor de volatilidade**, não
sinal. Aparece no estado do WS para o painel.

---

## C. Regras operacionais

### Modo paper
Simulação. **Nenhuma ordem sai.** A posição e o P&L são calculados do mesmo
jeito, e o motivo é legível: um trade em `paper` nunca pode ser contado junto
com um `real` numa análise de performance.

### Modo real
Envia ordem de verdade. Exige **dois cadeados independentes**:

| cadeado | onde | o que impede |
|---|---|---|
| autorização | `aplicacao/tratar_comando.py` | `modo:"real"` sem `confirmacao == "CONFIRMO"` |
| capacidade | `adaptadores/mt5.py` | `MT5_ALLOW_TRADING != 1` |

### Uma posição por vez
REGRA DO A9. Enquanto `posicao is not None`, nenhuma entrada nova é avaliada —
só a gestão (alvo/stop) da posição aberta.

### Critério de entrada
```
1. pernadas do dia >= 8            (senão: nada)
2. comp + vend >= AGRESSAO_MIN (50)
3. mid a ≤ 10 pts de uma borda de zona
4. borda de CIMA  + comp >= 1.5 × vend  → dir = +1
   borda de BAIXO + vend >= 1.5 × comp  → dir = −1
```
⚠️ Em zona **estreita** (largura ≤ 20 pts) o mid fica "na borda" dos dois lados
ao mesmo tempo; a ordem do `if` decide (compra tem precedência). É o
comportamento do JS original, fixado por teste.

### Saída
```
av = (mid − entrada) × direção
av >= alvo   → bruto = +alvo,  motivo = "alvo"
av <= −stop  → bruto = −stop,  motivo = "stop"
pnl = bruto − 7.5
```

---

## D. Infraestrutura

### TimescaleDB / hypertable
Postgres com tabelas particionadas por tempo. `tick` e `book` são hypertables
(chunk de 1 dia). **Criar índice em hypertable existente pode falhar e abortar
a transação** — por isso o DDL do `banco.py` roda cada comando em seu próprio
`SAVEPOINT`.

### volume `vol_down` `[LIMITAÇÃO DE DADO]`
Delta do book onde o volume **caiu** num preço. Isso acontece por **execução**
ou por **cancelamento** — e o book **não distingue**. Separar exige reconciliar
com a fita. Toda análise que trate `vol_down` como "consumo" está errada.

### Arquivo morto
O banco não está no caminho de decisão. Serve para backtest, auditoria e
replay. Se ele cair, a sessão continua; o gravador acumula com teto e descarta
o **mais antigo** (a fila de **decisão** nunca descarta).

### Ponte
Servidor RPyC que expõe o `MetaTrader5` do container. O core fala
`rpyc.classic`, **não** `mt5linux` (que gerencia container e faz `docker pull`).
