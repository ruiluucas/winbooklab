# Prompt para o Claude — revisão de leitura de book no WIN

Copie o bloco abaixo inteiro e cole no Claude, junto com os prints do bookmap.

---

## PROMPT

Você é analista de microestrutura de mercado com experiência em tape reading e
order flow no mercado futuro brasileiro (WIN, mini-índice B3). Vou te mostrar
capturas de um **bookmap** — visualização de liquidez do livro de ofertas ao
longo do tempo — e quero sua leitura crítica de duas operações específicas.

### O instrumento e os dados

- **Ativo:** WIN (mini-índice B3), tick de **5 pontos**.
- **Bookmap:** eixo X = tempo. Eixo Y = preço.
  - **Verde (abaixo do preço)** = liquidez de **compra** (bid / lado do comprador).
  - **Laranja/vermelho (acima do preço)** = liquidez de **venda** (ask / lado do vendedor).
  - A **intensidade da cor** codifica volume disponível naquele nível. Mais claro
    = mais volume.
  - A **linha clara no meio** é o mid.
  - O **histograma na base** é volume executado por segundo, verde = agressão
    compradora, vermelho = agressão vendedora.
- **Cada quadradinho = 1 segundo.** Um segundo tem ~10 snapshots do book, mas a
  visualização agrega em 1 coluna por segundo.
- **Resolução:** book de **5 níveis** por lado, snapshots a ~101 ms. Liquidez
  além do 5º nível é invisível. Eventos mais rápidos que 100 ms não aparecem.
- **Agressão é estimada** por regra (negócio no ask = compra; no bid = venda),
  não é identificação real de ordem. Trate como estimativa.

### Os marcadores de operação

- **Triângulo na entrada**, apontando no sentido da operação (▲ = compra, ▼ = venda).
- **Círculo na saída**.
- Rótulo `#N` = número da operação, e o valor abaixo = resultado em pontos.
- Retângulo semitransparente = do instante da entrada ao da saída.

### As duas operações que quero sua leitura

**Operação #1 (compra):**
- Entrada em **173.280**, saída em **173.233** (10 segundos depois).
- Resultado: **−47,5 pontos**.
- Minha leitura: o preço subiu ~37 pontos em 6 segundos até a entrada, enquanto a
  liquidez de venda (ask) no topo quase **dobrava** (1.093 → 2.067). Subida rápida
  contra oferta crescente = exaustão. Quem compra ali compra o topo.

**Operação #3 (compra):**
- Entrada em **173.251**, saída em **173.212** (18 segundos depois).
- Resultado: **−38,3 pontos**.
- Minha leitura: no segundo da entrada, agressão compradora 13 contra 2 vendedora;
  no segundo seguinte 35 contra 6. A liquidez de venda no ask **secou** (1.173 → 937).
- Controvérsia: eu leio isso como **consumo** (a oferta foi comida, o preço deve
  continuar subindo) — e de fato o preço foi a 173.319 (+69) depois. Mas o dono da
  conta lê como **absorção** (pico de compra sem o preço seguir = venda). Quero sua
  opinião sobre qual leitura o dado sustenta.

### O que quero que você responda

1. **Leitura de fluxo de cada operação.** Dado o padrão visível nos prints, qual
   lado o book favorecia no instante da entrada? Seja específico sobre quais
   elementos visuais você está usando.

2. **Como distinguir consumo de absorção** nesse tipo de visualização, com esta
   granularidade (book de 5 níveis, 1 s por coluna). Dê critérios operacionais, não
   conceitos genéricos. Se a distinção não for possível nestes dados, diga isso
   claramente.

3. **Existe um filtro de entrada observável** — calculável com o que está na tela —
   que rejeitaria a #1 e aceitaria a #3? Ou que rejeitaria as duas? Descreva em
   termos mensuráveis (ex.: "taxa de variação da liquidez do lado oposto nos
   últimos N segundos > X%"), não em termos de "parece exaustão".

4. **Onde minha leitura está errada.** Eu tenho uma hipótese explícita nas duas
   operações. Ataque-a. Se você acha que estou lendo o bookmap errado — por exemplo,
   confundindo consumo com absorção, ou a cor com o lado errado — diga.

5. **O que estes prints NÃO permitem concluir.** Seja duro aqui. A amostra é de
   duas operações, num dia, num único instrumento.

### Regras

- Não invente números que não aparecem nos prints. Se precisar de um dado que não
  está lá, diga "não observável".
- Não escolha limiar olhando o resultado das operações que você já sabe que
  perderam. Se propuser um filtro, diga qual seria o valor **antes** de olhar, e de
  que premissa ele vem.
- Prefira dizer "não dá para concluir" a dar uma resposta confiante sem base.
- Se você já viu material sobre bookmap/order flow do WIN ou B3, pode citar — mas
  diga o que é conhecimento geral e o que é leitura destes prints.

### Contexto do projeto (para você não repetir trabalho morto)

Já foram refutados com dado: reversão de delta como sinal, absorção em POC/HVN
prevendo continuação, reposição de book (iceberg aparente), exaustão por eficiência
de fluxo, rompimento de HVN/LVN, rejeição de POC. Nenhum sobreviveu ao custo
(spread de 5 pts + slippage ≈ 7,6 a 22,6 pts por round trip no cenário realista).
Se sua sugestão cair num desses buracos, diga.

Também: uma medição com 30 stops mostrou que o preço anda em média **+29 pontos nos
3 segundos antes do stop** (93% dos casos > 10 pts). Isso sugere que o stop fixo
chega tarde — se a leitura de invalidação for por fluxo, não por preço, talvez saia
antes. Comente se isso muda sua leitura das duas operações.

---

## FIM DO PROMPT
