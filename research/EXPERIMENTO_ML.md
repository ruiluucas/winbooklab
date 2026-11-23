# EXPERIMENTO ML MICROESTRUTURA — resultado real

**Script:** `research/experimento_ml_microestrutura.py`
**Data:** 23/11/2026, bloco 11:00–15:00 (após limpeza, 11:00:29 → 15:07:54)
**Rodar com:** `env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/experimento_ml_microestrutura.py`
**Isolado:** não importa `winbookcore`, não toca em `core/`, não afeta `test_referencia_a9.py`

---

## Dados de entrada

```
ticks ......... 2.586.721  (volume > 0, last não nulo)
book ..........   138.187 snapshots  (0 nulos, bid<ask em 100%, spread p50 = 5,0)
volume total .. 8.902.657 contratos
lado +1 ....... 1.279.841    lado −1 ... 1.306.880    (flags nativas)
```

---

## 1. Barras de informação vs. relógio fixo

```
tipo             barras     AC(1)       JB p   curtose    sd(bp)
----------------------------------------------------------------
relógio 5s        2.810   -0.0515      0.000      2.57      1.75
relógio 15s         944   -0.0970      0.000      1.67      2.89
volume 500       17.243   -0.0042      0.000      2.50      0.70
volume 1500       5.747   -0.0153      0.000      0.66      1.21
tick 100         25.867   -0.0248      0.000      4.16      0.59
```

**AC(1)** = autocorrelação lag-1 dos log-retornos. Mais perto de 0 = menos memória.
`sd` em pontos-base do log-retorno. **JB p** = Jarque-Bera (p alto = normal).

**Leitura:** as barras de informação têm AC(1) 10× mais próxima de zero que as de
relógio (−0,004 a −0,025 contra −0,052 e −0,097). Confirma o esperado: barras de
volume/tick amostram o mercado por *atividade*, não por *tempo*, e por isso
reduzem a dependência serial artificial.

Mas **nenhuma das cinco é normal** (JB p = 0,000 em todas). Curtose vai de 0,66
(volume 1500) a 4,16 (tick 100) — todas leptocúrticas exceto a volume 1500, que é
platicúrtica. Nenhuma escolha de barra resolve não-normalidade nesse dado; só
reduz a autocorrelação.

**Achado colateral:** barras de **relógio 5 s produzem 2.810 barras em 4 h** —
uma barra a cada 5,1 s. O book grava a 9,6 Hz, então há ~48 snapshots por barra.
Faz sentido.

---

## 2. Features + Triple Barrier

```
barras de volume 500 ......... 17.243
após limpar NaN .............. 17.243   (nenhuma linha perdida)
rótulos:  alvo +1 = 6.669  |  stop −1 = 10.508  |  neutro = 66
```

**Desbalanceamento estrutural:** 61,5% dos rótulos são stop, 38,9% são alvo.
Isso não é propriedade do mercado — é propriedade das barreiras escolhidas
(+30 / −20) aplicadas a um dia com amplitude de 1.850 pts. A barreira de stop é
mais próxima em pontos, então é tocada primeiro com mais frequência.

```
split temporal + embargo 300 s
  treino ... 12.070 barras   11:00:29 → 13:13:02
  teste .....  4.924 barras   13:18:04 → 14:59:58
```

O split é **temporal e purgado**, nunca aleatório. Baralhar vazaria o futuro:
a barra t+1 é quase idêntica à t, e o modelo aprenderia a prever o passado.

---

## 3. Modelos — fora da amostra

### Baseline 1 — Regressão Logística L1

```
features com coeficiente ≠ 0: 12 de 12    (a L1 não zerou nenhuma)

top 8 por |coef|:
  book_skew          -0.7293      ← dominante, 4× o segundo
  microprice_mid     +0.1888
  vol_compra         -0.1091
  taxa_recomposicao  -0.0767
  dist_val           -0.0324
  delta_agressao     -0.0316
  dentro_va          +0.0261
  spread             +0.0194
```

**Sinal trocado:** `book_skew` positivo (mais liquidez no bid) tem coeficiente
**negativo** para prever alta. É contra-intuitivo e merece investigação — pode ser
correlação com o regime de tendência do dia, não causalidade.

**A L1 não fez seleção.** Com `C=0,1` as 12 features sobreviveram. Para seleção
esparsa de verdade seria preciso `C` bem menor, mas aí o modelo perde capacidade.

### Matriz de confusão (teste OOS, 4.924 barras)

Linhas = real; colunas = previsto. Ordem das colunas: **−1, 0, +1**.

```
Logística L1:
  [   0  1769  1356]      real stop  → 0 previsto stop
  [   0    12    38]      real neutro
  [   0   660  1089]      real alvo

LightGBM:
  [   0  1688  1437]
  [   0    12    38]
  [   0   632  1117]
```

**A coluna de previsão `−1` é toda zero.** O modelo nunca prevê queda, porque o
alvo do treino era binário (`alvo +1` vs. resto). Isso torna a precisão da classe
−1 = 0,000 por construção, não por falha do modelo. Para prever os dois lados
seria preciso treinar três classes ou dois modelos separados.

### Resultado fora da amostra

```
modelo                      sinais   exp pts     total   acerto
Logística L1 (long)          2.483     -6.16  -15.292,5    44.3%
LightGBM raso (long)         2.592     -6.48  -16.785,0    43.5%

custo considerado: 7,5 pts por round trip
```

**Bruto:** +1,34 pts/trade (L1) e +1,02 pts/trade (LightGBM).
**Líquido:** −6,16 e −6,48 pts/trade.

O modelo **acerta ligeiramente melhor que o acaso** (44,3% / 43,5% de acerto numa
tarefa de 3 classes) e tem expectativa **bruta positiva** de ~1,2 pts. Mas o custo
de 7,5 pts por round trip consome o sinal com folga: o resultado líquido é
−6 pts/trade, em 2.500 trades por dia.

### Importância das features (LightGBM)

```
book_skew              191
dist_poc               111
microprice_mid         100
taxa_recomposicao       67
vol_venda               51
ofi_norm_1s             35
vol_compra              19
delta_agressao           8
```

Os dois modelos concordam nos três primeiros: `book_skew`, `microprice_mid` e
(troca de posição) `dist_poc` / `taxa_recomposicao`. É convergência entre um
modelo linear e um de árvore — sinal de que essas quatro features carregam
informação real, não ruído de ajuste.

---

## Veredito

**O experimento não encontrou edge operável.** Duas razões independentes:

1. **O custo mata.** Expectativa bruta de +1,2 pts contra 7,5 pts de custo. Seria
   preciso um sinal 6× mais forte para empatar.
2. **Um dia só.** Sem replicação em outros pregões, nada aqui é generalizável.
   44,3% de acerto pode ser 41% ou 48% amanhã.

**O que sobreviveu e vale seguir:**
- Barras de volume reduzem autocorrelação em 10× — a decisão de amostragem está certa.
- `book_skew` é a feature dominante nos dois modelos.
- `microprice_mid` e `dist_poc` convergem entre modelos distintos.

**O que o desenho não permitiu testar:**
- Previsão de queda (modelo binário só previu alta).
- Meta-labeling de verdade: o LightGBM foi treinado no mesmo alvo do L1, não
  filtrado sobre eventos de absorção já aprovados.
- Os α de absorção medidos no controle pareado (`+11,7 / −10,3`). Este experimento
  usou triple barrier genérico, não os eventos de absorção. São coisas diferentes.

---

## Correção de dado aplicada

A primeira versão da query dava **ask nulo em 100% dos snapshots**. Causa: no
ladder deste MT5 o BID ocupa `nivel` 0..4 e o ASK ocupa `nivel` 5..9. A suposição
`nivel=0 = topo dos dois lados` estava errada. O topo do ask é `min(preco)` do lado 1.

Isso está documentado no próprio script, na função `carrega_book`.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/experimento_ml_microestrutura.py
```

O `env -u PYTHONPATH` é obrigatório: o shell tem um PYTHONPATH global que injeta
um numpy incompatível com o venv do quant-lab.
