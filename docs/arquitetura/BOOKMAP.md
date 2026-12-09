# Como ler o bookmap do WIN Book Lab

Documento de **interpretação**: o que um gráfico de bookmap permite afirmar, o
que ele não permite, e por que. Não descreve código vivo — o gerador que
produzia estes gráficos foi arquivado (`docs/legado/`); os PNGs e álbuns
viviam em `app/trades/` e `app/mecanismo/` e saíram do repositório em 09/12
(80 MB, nenhum código lia) — ficaram no histórico do git.

Fusão de `BOOKMAP_POR_TRADE.md` (leitura de entradas/saídas) e
`BOOKMAP_MECANISMO.md` (absorção e exaustão), ambos de 20/11/2026.

## 1. O que o gráfico mostra (e a resolução)

| elemento | significado |
|---|---|
| **heatmap verde** (abaixo do preço) | liquidez no **bid** — ordens de compra passivas |
| **heatmap vermelho** (acima) | liquidez no **ask** — ordens de venda passivas |
| **brilho / intensidade** | volume no nível (escala log, ancorada no p95 da janela) |
| **linha branca** | mid do book |
| **▲ / ▼ + rótulo** | entrada, na direção da operação |
| **● colorido + rótulo** | saída (verde = ganho, vermelho = perda) |
| **tracejado vermelho / verde** | stop / alvo calculados |
| **POC azul · HVN amarelo · LVN cinza** | maior volume, região de alto e de baixo volume do dia anterior |
| **barra inferior** | agressão por segundo (verde = compra, vermelho = venda) |
| **faixa azul (absorção)** | volume ≥ p75 **e** eficiência ≤ p40, na janela do trade |
| **faixa laranja (exaustão)** | eficiência cai a ≤ 30% da janela anterior, com volume ≥ p75 |

**Resolução real dos dados:** book de **5 níveis por lado**, snapshots a ~101 ms,
uma coluna por segundo. Liquidez além do 5º nível é invisível; evento mais rápido
que 100 ms não aparece. **Agressão é estimada** por regra (`last == ask` →
compra), não é identificação de ordem.

**Persistência entre snapshots é inferência:** assume-se que o nível mantém o
volume até o snapshot seguinte que o altere. Isso não distingue "ninguém mexeu" de
"mexeu e voltou" entre dois snapshots.

**Referências sempre de D−1.** Usar o perfil do próprio dia seria look-ahead: ele
só existe no fechamento.

## 2. As duas razões que a leitura procura

```
ABSORÇÃO = volume executado ALTO ÷ deslocamento de preço BAIXO
EXAUSTÃO = deslocamento por contrato CAI ao longo do movimento  (eficiência em queda)
```

Nem absorção nem exaustão são cores: são **razões**. Um bookmap só de heatmap +
agressão não tem onde ancorar a leitura — foi por isso que o painel de
**eficiência** (`|Δpreço| ÷ volume`, janela de 3 s) e o de **consumo do book**
(consumido vs reposto, por nível) passaram a existir.

**Consumo vs absorção** é a distinção que mais engana: ver agressão compradora
com o ask secando pode ser **consumo** (a oferta foi comida, preço deve seguir) ou
**absorção** (ordem grande absorve sem o preço andar, e o lado oposto vence). O
critério observável é a **eficiência**: se o preço anda por contrato, houve
consumo; se o volume sai alto e o preço não anda, houve absorção.

### O erro de contagem que a série deslizante cria

Com janela de 3 s e passo de 1 s, um único evento acende **3 segundos seguidos** e
é contado três vezes. A primeira versão marcou 362 absorções em 18 trades (até 58
num só). A regra correta é **agrupar segundos contíguos em regiões e só contar
regiões com ≥ 2 s** — o que deu 88 absorções e 7 exaustões em 18 trades (~5 e 0–1
por trade). Qualquer contagem de eventos sem esse agrupamento é inflada por ~3x.

## 3. Exemplos de leitura (casos, não achados)

- **Trade #43 de 16/11, compra, −161,3 pts, stop em 17 s.** Absorção bem delimitada
  entre −16 s e −10 s antes da entrada (volume > p75 = 93, eficiência ~0,05 contra
  p40 = 0,091), preço parado. Depois da entrada, o preço despencou e a eficiência
  disparou para 0,75–0,85: **vácuo de liquidez**. Havia absorção, e ela não segurou —
  comprar nela foi comprar o lado errado do rompimento. Saída com 96 pts de
  slippage sobre o stop teórico.
- **Trade #1 de 16/11, compra, −66 pts.** Entrada em cima de faixa vermelha densa;
  agressão vendedora virou logo depois; o alvo exigiria atravessar várias bandas.
- **Trade #7 de 17/11, compra, +104 pts.** Parede verde abaixo, asks acima; o preço
  atravessou e passou do alvo.

São **casos escolhidos**, não amostra. O #43 foi selecionado por ser o pior do dia.

## 4. O que isto NÃO permite concluir

- Amostra pequena e selecionada (dezenas de trades em 3 dias, todos da mesma
  estratégia, num instrumento). Nada aqui valida filtro de entrada.
- **Janela de 3 s é grossa.** Se o mecanismo resolve em ~200 ms (a Etapa 4 suspeita
  disso para reposição), este gráfico **não tem resolução para ele**. Encurtar a
  janela troca o problema por ruído de poucos eventos.
- Absorção mais curta que 2 s é descartada como ruído por construção.
- Correlação visual não é sinal: **se olhar dezenas de gráficos e achar um padrão
  convincente, é exatamente o momento de desconfiar.** Seleção visual é o caminho
  mais rápido para achar padrão que não existe.

## 5. Como a leitura vira pesquisa

Qualquer coisa que apareça no bookmap precisa passar pelo desenho estatístico de
`docs/estrategia/RESEARCH.md`: instante de observação **declarado antes**, controle pareado,
bootstrap por dia e comparação contra custo (spread de 5 pts + slippage, ≈ 7,6 a
22,6 pts por round trip no cenário realista).

O veredito já registrado continua de pé: o A9 não tem evidência de alpha; absorção
em POC/HVN apontou continuação e não reversão (n=23); o "delta" da Etapa 4 era
bid-ask bounce. Um gráfico bonito não muda nenhum desses três.
