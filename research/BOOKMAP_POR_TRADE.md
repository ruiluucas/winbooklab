# Bookmap por trade — leitura de entradas e saídas

**Data:** 20/11/2026 · **Base:** bookmap existente do projeto (`bookmap_mpl.py`)
**Trades:** os 59 do A9 em 16, 17 e 18/11 (`/tmp/a9h2.json`)

---

## O que foi construído

Um PNG por operação, com a janela em volta do trade, para leitura de
microestrutura **na entrada e na saída**.

```
research/bookmap_trade.py    gera os 59 PNGs
research/bookmap_indice.py   gera o álbum HTML (miniaturas + links)
```

| artefato | caminho |
|---|---|
| PNGs em tamanho real | `app/trades/*.png` (29 MB) |
| miniaturas | `app/trades/mini/*.jpg` (2,2 MB) |
| álbum para navegar | `app/trades/index.html` |
| gerador | `research/bookmap_trade.py` |
| índice | `research/bookmap_indice.py` |

```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"
Q=~/Projetos/quant-lab/.venv/bin/python

$Q research/bookmap_trade.py --dias 16,17,18 --janela 30
$Q research/bookmap_indice.py --dias 16,17,18
```

---

## O que cada gráfico mostra

| elemento | significado |
|---|---|
| **heatmap verde** | liquidez no **bid** (ordens de compra passivas) |
| **heatmap vermelho** | liquidez no **ask** (ordens de venda passivas) |
| **brilho** | volume no nível (escala log, ancorada no p95 da janela) |
| **linha branca** | mid do book |
| **▲ / ▼ branco + rótulo** | entrada, na direção da operação |
| **● colorido + rótulo** | saída (verde=ganho, vermelho=perda) |
| **linha tracejada vermelha** | stop calculado |
| **linha tracejada verde** | alvo calculado |
| **POC azul** | preço de maior volume negociado no **dia anterior** |
| **HVN amarelo** | região de alto volume no dia anterior |
| **LVN cinza** | região de baixo volume no dia anterior |
| **barra inferior** | agressão por segundo (verde=compra, vermelho=venda) |

**A janela cobre o trade inteiro.** Trade de 73 s com janela de ±30 s terminava
fora do gráfico — corrigido para `min(entrada − 30, saída − 10)` até
`max(saída + 10, entrada + 30)`.

**Referências sempre de D−1.** Usar o perfil do próprio dia seria look-ahead:
ele só é conhecido no fechamento.

---

## Álbum

`app/trades/index.html` — 59 cards, **ordenados do pior para o melhor**, para o
estudo começar pelos erros.

| dia | trades | acertos | resultado |
|---|---|---|---|
| 16/11 | 29 | 12 (41%) | −173 pts |
| 17/11 | 16 | 6 (38%) | −201 pts |
| 18/11 | 14 | 3 (21%) | **−708 pts** |
| **total** | **59** | **21 (36%)** | **−1.082 pts** |

Clique em qualquer card abre o PNG em tamanho real.

---

## O que a leitura já mostrou

Dois exemplos, sem conclusão estatística:

**Trade #1 de 16/11 (−66 pts, stop em 10 s):**
comprou em 173.280 logo depois de uma perna de alta, exatamente em cima de uma
faixa vermelha densa (asks). A agressão vendedora virou logo após a entrada, o
mid fez topo local e caiu até 173.214 — abaixo do stop teórico de 173.220.
O gráfico mostra que o alvo em 173.340 exigiria atravessar várias bandas
vermelhas.

**Trade #7 de 17/11 (+104 pts, alvo):**
entrada em 170.826 com parede verde (bids) logo abaixo e asks acima. O preço
subiu, atravessou a região e saiu em 170.930, passando do alvo de 170.890 —
o HVN de 170.955 estava logo acima.

**O que isso NÃO é:** não é evidência de que "entrar acima de ask denso" perde.
São 2 casos escolhidos por mim, e o projeto já mostrou que seleção por leitura
visual é o caminho mais rápido para encontrar padrão que não existe.

---

## Problemas que apareceram e como foram resolvidos

Registro porque cada um custou uma rodada:

| problema | causa | correção |
|---|---|---|
| heatmap invisível | **alpha 0** no primeiro stop do colormap: célula de valor 1 (a maioria) ficava transparente | alpha inicial 0.55 |
| heatmap esparso (14% das células) | preenchia só o segundo exato do snapshot | persistência do estado entre snapshots |
| saída fora do gráfico | janela fixa ±30 s não cobria trade de 73 s | janela cobre o trade inteiro |
| saída sem heatmap | `carrega_book` parava em `entrada + 32 s` | carrega até `saída + 32 s` |
| 55 de 59 imagens quebradas | 27 MB de PNG no navegador | miniaturas de 720 px (2,2 MB) |
| miniaturas não carregavam | salvas `.png`, referenciadas `.jpg` | nome do arquivo alinhado |
| referências sumindo | POC fora do range de preço | seta na borda indicando a direção |

---

## Limitações — dizer antes que alguém pergunte

1. **O book tem 5 níveis por lado.** Não é o livro inteiro. Liquidez além do
   nível 5 é invisível.
2. **Snapshots de ~101 ms.** Eventos mais rápidos que isso não aparecem.
3. **Persistência entre snapshots é inferência.** Assumo que o nível mantém o
   volume até o próximo snapshot que o altere. Isso é fiel ao dado de estado,
   mas não distingue "ninguém mexeu" de "mexeu e voltou entre dois snapshots".
4. **Agressão é estimada** pela regra `last==ask → compra`, não medida. Vale o
   mesmo alerta de todas as etapas anteriores.
5. **O alvo é calculado** como `entrada + risco`, não é o alvo real da
   estratégia. Usei `risco_pts` porque é o que o JSON traz.
6. **59 trades em 3 dias, todos perdedores.** Não servem para validar nada —
   servem para *olhar*. Qualquer padrão que apareça aqui precisa ser testado
   com o desenho que as etapas anteriores estabeleceram.

---

## Estado do projeto

Esta é uma ferramenta de **leitura**, não de pesquisa. Não mede nada, não
produz número novo, não muda conclusão nenhuma.

As quatro camadas seguem separadas, como combinado:

| camada | estado |
|---|---|
| 1. qualidade da captura | instrumentação implementada (ETAPA 6), validação ao vivo pendente |
| 2. reconstrução do mercado | auditar (ETAPAS 1–2), com os defeitos documentados |
| 3. simulação de execução | **não existe ainda** — este bookmap ajuda a desenhar, não simula |
| 4. rentabilidade | **nada aprovado**; os 59 trades aqui mostram −1.082 pts |

O bookmap não mexe na camada 3. Para simular execução de verdade, falta o
simulador L2 aprovado no plano da ETAPA 6.
