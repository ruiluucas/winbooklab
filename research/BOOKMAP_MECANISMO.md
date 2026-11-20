# Bookmap de mecanismo — absorção e exaustão visíveis

**Data:** 20/11/2026 · **Substitui** o bookmap genérico em `app/trades/` para fins de leitura de mecanismo

---

## Você estava certo, e o motivo é técnico

O bookmap anterior mostra **liquidez passiva** (heatmap) e **agressão líquida** (barra).
Nem absorção nem exaustão aparecem ali, porque as duas são **razões**, não cores:

```
ABSORÇÃO = volume executado ALTO  ÷  deslocamento de preço BAIXO
EXAUSTÃO = deslocamento por contrato CAI ao longo do movimento
```

Sem plotar essas razões como série temporal, o olho não tem onde ancorar.
Não era falta de dado — era falta de gráfico.

---

## O que mudou

De 2 painéis (heatmap + agressão) para **4 painéis**:

| painel | pergunta que responde |
|---|---|
| **1. Preço + liquidez** | onde estava o book? (heatmap bid/ask, mid, POC/HVN/LVN de D−1) |
| **2. Eficiência** | quantos pontos o preço anda por contrato? (`\|Δpreço\| ÷ volume`, janela de 3 s) |
| **3. Volume executado** | quanto foi negociado, separado compra/venda |
| **4. Consumo do book** | quanto do topo foi consumido vs reposto (`book_delta_v2`) |

### As marcações

| faixa | critério | origem |
|---|---|---|
| **azul (absorção)** | volume ≥ p75 **e** eficiência ≤ p40 | critérios da Etapa 3, não otimizados |
| **laranja (exaustão)** | eficiência cai a ≤30% da janela anterior, com volume ≥ p75 | idem |

Percentis calculados **na janela do próprio trade** — não são thresholds fixos.

### Um erro que precisei corrigir no caminho

Primeira versão marcou **362 absorções em 18 trades** (até 58 num só). O motivo:
a série é deslizante (passo de 1 s, janela de 3 s), então **um evento acendia 3
segundos seguidos e era contado 3 vezes**.

Correção: agrupar segundos contíguos em **regiões**, e só contar regiões com
≥ 2 s. Resultado: **88 absorções e 7 exaustões** em 18 trades — cerca de 5 e 0–1
por trade, que é o que se consegue ler.

---

## O que aparece agora

Exemplo real — **trade #43 de 16/11, COMPRA, −161,3 pts, stop em 17 s**:

1. **Uma absorção bem delimitada** entre −16 s e −10 s, antes da entrada.
2. Volume executado no pico da janela (> p75 = 93) e eficiência em ~0,05 (p40 = 0,091).
3. Preço **não** se moveu durante a absorção.
4. Depois da entrada, o preço **despencou** — e a eficiência **disparou** para 0,75–0,85.
5. Saída em 170.804, com stop teórico em 170.900: **96 pts de slippage**.

**A leitura que o gráfico permite:** havia absorção, mas ela não segurou. O
mercado passou de "muito volume, pouco deslocamento" para "pouco volume, muito
deslocamento" — vácuo de liquidez. Comprar na absorção foi comprar o lado errado
do rompimento.

**Essa leitura NÃO é um achado.** É um caso, escolhido por ser o pior do dia.

---

## Artefatos

| arquivo | conteúdo |
|---|---|
| `research/bookmap_mecanismo.py` | gerador dos 4 painéis |
| `research/mecanismo_indice.py` | álbum HTML |
| `app/mecanismo/*.png` | 18 PNGs (6 piores de cada dia) |
| `app/mecanismo/index.html` | álbum para navegar |

```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"
Q="env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python"

$Q research/bookmap_mecanismo.py --dias 16,17,18 --limite 6
$Q research/mecanismo_indice.py
```

**Atenção ao `env -u PYTHONPATH`.** O `PYTHONPATH` global deste shell aponta para
outro venv e injeta um numpy incompatível (`No module named
numpy._core._multiarray_umath`). Sem o `env -u`, o script não roda.

---

## Limitações — as mesmas de antes, e uma nova

| limitação | efeito |
|---|---|
| book de 5 níveis | liquidez além do nível 5 é invisível |
| snapshots de ~101 ms | eventos mais rápidos não aparecem |
| persistência entre snapshots | assumo estado constante; não distingo "ninguém mexeu" de "mexeu e voltou" |
| agressão estimada | regra `last==ask`, não medida |
| **eficiência em janela de 3 s** | **nova:** um evento de 200 ms é diluído; a janela é grossa para o fenômeno |
| **blocos ≥ 2 s** | absorção mais curta que isso é descartada como ruído |

A janela de 3 s é o ponto fraco. Se o mecanismo resolve em 200 ms (como a Etapa 4
suspeita para reposição), este gráfico **não tem resolução para ele**. Aumentar
a resolução exigiria janelas menores, e aí entra o ruído de poucos eventos.

---

## O que isso muda na pesquisa

**Nada.** É ferramenta de leitura.

E o gráfico, na verdade, **reforça o veredito negativo** já registrado: no trade
que examinei, a absorção estava lá, bem marcada, e não produziu entrada boa.

Isso é consistente com a Etapa 3, onde absorção em POC/HVN apontou **continuação**
e não reversão (n=23), e com a Etapa 4, onde o "sinal" de delta era bid-ask bounce.

**Se você olhar os 18 gráficos e achar um padrão visual convincente — esse é
exatamente o momento de desconfiar.** Seleção visual é o caminho mais rápido para
encontrar padrão que não existe. Qualquer coisa que apareça aqui precisa passar
pelo desenho estatístico de `market-data-audit`: instante de observação declarado,
controle pareado, bootstrap por dia, e comparação contra custo.
