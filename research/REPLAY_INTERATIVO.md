# Replay interativo — modo de análise dentro do app

**Data:** 20/11/2026 · **Onde:** `app/` (Electron + React) · **Dados:** 3 dias exportados

---

## A ideia, implementada

O JSON é o contrato. O app só monta.

```
banco (TimescaleDB)
   │  research/exporta_replay.py
   ▼
app/data/replay/<dia>/indice.json      ← blocos + trades + VP
app/data/replay/<dia>/bloco_NN.json    ← Coluna[] (~30 min cada)
   │  IPC restrito (Electron) ou fetch (browser)
   ▼
useReplay.ts → ReplayTrade.tsx → Bookmap.tsx (canvas, reaproveitado)
```

**O `Coluna` é o mesmo tipo que o bookmap ao vivo já consome.** Um formato, dois
produtores — o componente não sabe se o dado veio do WebSocket ou do disco.

---

## O que foi construído

| arquivo | papel |
|---|---|
| `research/exporta_replay.py` | exporta o banco em blocos + índice |
| `app/src/componentes/Replay.tipos.ts` | contrato do JSON (espelha o Python) |
| `app/src/hooks/useReplay.ts` | carrega dia/bloco, cache, navegação, atalhos |
| `app/src/componentes/ReplayTrade.tsx` | tela: controles, bookmap, camadas, lista |
| `app/src/App.tsx` | seletor **Ao vivo / Replay** |
| `app/preload.js` | ponte `window.replay` |
| `app/main.js` | handler IPC com validação de caminho |
| `app/vite.config.mts` | copia `data/replay` no build (modo browser) |

### O que a tela faz

- **Seletor de dia** (16, 17, 18/11)
- **Seletor de bloco** com `←` / `→` (ou setas do teclado) — 14, 6 e 9 blocos
- **Bookmap interativo**: zoom com scroll, pan arrastando, duplo clique enquadra
- **Toggle POC/HVN/LVN** — referências do dia anterior
- **Toggle trades** — moldura, stop, alvo
- **Lista lateral** dos trades do bloco, com entrada → saída e resultado

---

## Decisões que valem registrar

### 1. Reaproveitar `Bookmap.tsx` em vez de reescrever

O componente já tinha zoom, pan, hover, hit-test, paleta e desenho em canvas —
6 arquivos testados. Reescrever seria duplicar tudo para ganhar nada.

As camadas extras (trades, VP) vão num **`<svg>` sobreposto**, não no canvas.
O canvas redesenha em rAF com throttle; desenhar nele exigiria passar as listas
por 6 arquivos e sincronizar com o zoom (que vive em refs). O SVG lê o mesmo
bloco e só re-renderiza quando o bloco ou o toggle mudam.

### 2. Por que blocos e não o dia inteiro

Um dia tem 830 mil linhas de book. Medido antes: 59 PNGs de 460 KB já quebravam
o carregamento do navegador.

| dia | blocos | tamanho |
|---|---|---|
| 16/11 | 14 | ~5,5 MB |
| 17/11 | 6 | ~2,6 MB |
| 18/11 | 9 | ~3,5 MB |

O índice carrega na hora; o bloco (~76–610 KB) só quando escolhido. Há cache em
memória: voltar a um bloco visitado é instantâneo.

### 3. IPC restrito, não filesystem

O `preload.js` diz, desde antes: *"O renderer nunca ganha acesso a filesystem"*.
Continuei respeitando. O handler `replay-ler` valida:

```js
dia     contra /^\d{8}$/
arquivo contra /^[A-Za-z0-9_.-]+\.json$/  e recusa '..'
resolve e confere que ficou dentro de app/data/replay/
```

O renderer só consegue pedir "o bloco X do dia Y". Nunca um caminho.

---

## Erros que apareceram e como foram corrigidos

| problema | causa | correção |
|---|---|---|
| 316 MB para **um** dia | `h += bloco_min // 60` → `30 // 60 = 0`, laço infinito | passo em `timedelta` |
| "— sem dias —" no build | página em `/dist/`, `./data/replay/` resolvia para `/dist/data/` | plugin copia no build + fetch tenta 2 caminhos |
| `fs` redeclarado em `main.js` | `require('node:fs')` quando já existia no topo | usar `fs.promises` |
| `Painel` não resolvia | importei de `./ui/Painel`, que não existe | é `./Tooltip` |
| Vite travado em "bundling dependencies" | ambiente, não código | validei por servidor estático |
| **CSP bloqueava o fetch** | `connect-src` só tinha `ws: wss:` | adicionado `'self'` |
| **canvas com 218 px** | `Bookmap` fixa altura em `clamp(220px,38vh,420px)` | nova prop `altura` |

### O canvas de 218 px — encontrado só olhando a tela

O typecheck passou, os 112 testes passaram, o build passou, e o componente
renderizava sem erro. Mesmo assim o gráfico era ilegível.

Medido no navegador:

```
canvas: 706 × 218 px   para uma faixa de preço de 665 pontos
→ 3,1 pontos por pixel vertical
```

Com 665 pontos de preço espremidos em 218 px, o heatmap de 5 níveis vira uma
tarja escura. O `Bookmap` fixa essa altura **de propósito** — no layout ao vivo
ele divide a tela com 4 painéis. Mas no Replay ele é o protagonista.

Solução: prop `altura` no `Bookmap`, padrão preservado (`clamp(220px,38vh,420px)`),
Replay pede `clamp(380px,64vh,760px)`.

**A lição:** passar em typecheck e teste não é o mesmo que funcionar. Foi preciso
abrir a tela e medir o canvas.

### O achado da CSP, que quase passou

O `index.html` declara:

```
connect-src ws: wss:;
```

Isso libera WebSocket e **bloqueia `fetch` para a própria origem**. No Electron
não importa (o dado vem por IPC, que não passa por `connect-src`). Mas no modo
browser o `fetch('./data/replay/…')` seria **silenciosamente bloqueado** — a tela
abriria com "— sem dias —" e o único sinal seria um aviso de CSP no console.

Corrigido para `connect-src 'self' ws: wss:;`.

**Risco declarado:** liberar `'self'` no `connect-src` permite o renderer fazer
requisições HTTP à própria origem. Como a origem é a pasta do app servida
localmente (ou `file://` no Electron), isso não amplia superfície de ataque — é
a mesma origem que já serve scripts e estilos.

---

## Verificação feita

| checagem | resultado |
|---|---|
| typecheck (`tsc --noEmit`) | **sem erros** |
| testes (`vitest run`) | **112 passando**, 19 arquivos |
| build de produção | concluído |
| app carrega no browser | título, botões "Ao vivo"/"Replay", canvas presente |
| contrato do JSON | campos `ts/mid/celulas/compra/venda` presentes em todas as colunas |
| células | `[lado, preco, volume]`, lado ∈ {1,2} — **OK** |
| VP do dia anterior | presente em 17 e 18/11 (16/11 não tem D−1) |

---

## Marcações de trade — segunda rodada

O usuário: *"não consegui visualizar muito bem as entradas e saídas"*.

Estava certo, e o motivo era pior que estética. Três defeitos somados:

| defeito | efeito |
|---|---|
| retângulos com `x="0" width="100"` | faixa atravessava o gráfico inteiro — dizia "houve trade", não **quando** |
| `fillOpacity={0.10}`, `strokeWidth={0.4}` | quase invisível sobre o heatmap |
| sem seta nem marcador de saída | nada indicava onde começa e termina |

E um quarto, que só apareceu ao medir: **o SVG usava `viewBox="0 0 100 faixa"` com
`preserveAspectRatio="none"`**, que estica o `stroke-width` junto com o viewBox —
era a causa das linhas finíssimas.

Ainda: a escala do SVG ia de `0..w` / `0..h`, mas o canvas **não pinta nessa
área**. Ele reserva `mL=8` à esquerda, `mR=68` para o eixo de preço, `mT=8` no
topo, `mB=24` para o eixo de tempo, e separa 18% da altura para o histograma de
volume. As marcações estavam deslocadas e esticadas sobre o histograma.

### O que mudou

- **Coordenadas de tempo reais.** Cada trade ocupa o seu intervalo: `x` vem de
  `ts_entrada`/`ts_saida` mapeados no eixo do bloco. Entrada e saída têm posição.
- **Escalas copiadas do `Bookmap.geometria`** — `mL/mR/mT` e `geo.gh`, importados,
  não recalculados à mão.
- **Escala 1:1 com a tela** (`viewBox` em pixels), sem `preserveAspectRatio="none"`.
- **Marcadores explícitos**: triângulo ▲/▼ na entrada (cor pelo resultado),
  círculo na saída, número do trade e pontuação ao lado.
- **Largura mínima de 3 px** — um trade de 5 s num bloco de 30 min teria 1 px.
- **Legenda** na barra: `▲ compra ▼ venda ● saída`.

Largura de 0,4 passou a 1,2–2,4; opacidade de 0,10 para 0,22–0,95.

### A causa estrutural: o trade dura segundos

Depois da primeira correção, as marcações apareceram (visíveis: `#9`, `#11`,
`+104`, círculos). Mas as caixas continuavam quase invisíveis. Medido no DOM:

```
rects: larguras 4, 15 e 3 px   numa área de plot de 640 px
```

A causa não é desenho — é a escala. Duração real dos 3 trades do bloco
10:30–11:00 de 16/11:

| trade | duração |
|---|---|
| #7 | 12 s |
| #9 | 42 s |
| #11 | **4 s** |

Num bloco de 30 min, 4 s = **1,6 px**. O desenho estava correto; o trade é que
é curto. Esticar a caixa para ficar "bonita" faria ela mentir sobre o horário
de saída.

**Decisão:** posição honesta (`xe`/`xs` reais) + largura mínima de 6 px só para
o contorno não sumir, e a leitura passa a depender dos marcadores — triângulo
de entrada de 14 px, círculo de saída de raio 6, rótulo com halo escuro
(`paintOrder="stroke"`) para ler sobre o heatmap.

**O que isso revela sobre a estratégia:** trades de 4 s num book de snapshot a
101 ms têm 39 snapshots de vida. Qualquer leitura de "absorção" nessa escala
está no limite do dado.

---

## Zoom: as marcações agora acompanham

O usuário: *"se eu dar zoom os trades não acompanham"*.

Certo — e o código tinha um comentário meu declarando isso como limitação
aceita. Não era aceitável: um overlay parado sobre um gráfico que se move é pior
que não ter overlay, porque dá a impressão de que o trade aconteceu ali.

### Por que acontecia

O `Bookmap` guarda o estado de zoom em `refs` (`zoom`, `pan`) e calcula a janela
visível **dentro do desenho** (`pintarAtual`). Nada disso saía do componente. O
overlay, por fora, só tinha a faixa do **bloco inteiro** — então desenhava na
escala antiga enquanto o canvas mostrava outra.

### A correção

Nova prop no `Bookmap`:

```ts
onFaixa?: (f: { tIni: number; tFim: number; pMin: number; pMax: number }) => void
```

Publicada de dentro do `pintarAtual`, onde a janela já é calculada:

```ts
const tIni = visiveis[0].ts;
const tFim = visiveis[visiveis.length - 1].ts;
```

**Só dispara quando a faixa muda.** O desenho roda em rAF com throttle de
`cadenciaMs`; publicar a cada quadro provocaria setState em série. Comparo com a
última antes de chamar.

Do lado do overlay: `faixaVisivel?.tIni ?? bloco.inicio` — a faixa visível manda
quando existe, o bloco é o palpite da primeira pintura.

### Um efeito colateral que precisou de cuidado

Com zoom, trades fora da janela caíam em coordenadas **negativas** ou além da
largura. O contorno aparecia colado na borda, fingindo um trade ali. Filtro
adicionado:

```ts
.filter((t) => ts(t.ts_saida) >= t0 && ts(t.ts_entrada) <= t1)
```

---

## Pan morto: a correção que exigiu duas descobertas

O usuário: *"não consigo mover pro lado com zoom habilitado tbm"*.

### Descoberta 1 — `pan` era anulado pela própria conta

```js
base = total - nJanela
i1   = base + visiveis
i0   = max(base, i1 - visiveis - panCol)
```

`i1 - visiveis` é **sempre** `base`. A conta vira `max(base, base - panCol)` —
que é `base` para qualquer `panCol ≥ 0`. O `- panCol` era anulado pelo limite
inferior que deveria protegê-lo.

Verificado com números: `i0` saía **0 para pan 0, 100 e 1500**. O arrasto nunca
moveu nada, em nenhum caso, desde que o componente existe.

Correção:

```js
const i0 = Math.max(0, Math.min(base, i1Fim - visiveis - Math.max(0, panCol)));
```

Piso `0` (não há coluna antes do começo), teto `base` (não faz sentido mostrar
além do fim). Agora `pan` desloca de verdade.

Também `maxPan` no `useBookmap` estava errado:

```js
// antes: cols.length - (cols.length - nJan) - (jan.i1 - jan.i0)
// depois:
const maxPan = Math.max(0, cols.length - visiveis);
```

### Descoberta 2 — não havia espaço para arrastar

Mesmo com a conta certa, o arrasto continuava sem efeito visível nos blocos
reais. Medido:

| bloco | colunas | duração | janela padrão | `base` |
|---|---|---|---|---|
| `20261116/bloco_00` | 1800 | 30,0 min | 30 min → 1800 col | **0** |
| `20261116/bloco_01` | 1800 | 30,0 min | 30 min → 1800 col | **0** |

Os blocos têm **exatamente** 30 min e a janela padrão era **30 min**. `base = 0`
significa que não sobra coluna fora da tela — pan é matematicamente impossível.

Correção: janela padrão do replay passa a **15 min**. O bloco tem o dobro do
necessário e o arrasto funciona desde o primeiro segundo.

### Descoberta 3 — o sinal do arrasto estava invertido

Com `janela()` corrigida e janela de 15 min, o arrasto **continuava** inerte.
Simulei a conta exata do `noMove` com o bloco real:

```
bloco: 1800 colunas · nJan(15min) = 900 · gwT = 632 px
início: i0=900 i1=1800 pan=0
arrasto de 400 px para a direita:
  dCols = round((antes - agora) * porPixel) = round(-380 * 0.70) = -266
  pan = max(0, min(900, 0 + (-266))) = 0      ← travado
```

`(arrastouX - p.x)` dá o sinal **contrário**. Arrastar para a direita tentava
**diminuir** `pan`, que já era 0 — e o `max(0, ...)` anulava.

Correção: `(p.x - arrastouX.current)`. Arrastar para a direita puxa o passado
(pan aumenta), para a esquerda avança (pan diminui).

O bug anterior (`i0 = max(base, ...)`) mascarava este: com `pan` sempre anulado
em `janela`, ninguém chegava a ver o sinal errado do outro lado.

### Três defeitos em série, um sintoma só

| # | defeito | efeito |
|---|---|---|
| 1 | `i0 = max(base, ...)` anulava `pan` | arrasto nunca moveu, em nenhum caso |
| 2 | janela de 30 min num bloco de 30 min | `base = 0`, sem espaço para arrastar |
| 3 | `(arrastouX - p.x)` invertia o sinal | com 1 e 2 corrigidos, ainda não movia |

Só o terceiro apareceu depois de corrigir os dois primeiros. É o padrão clássico
de bug em camadas: o sintoma visível é o último da fila.

Este bug sobreviveu porque `janela()` **não tinha teste nenhum**. Função pura de
geometria não falha com exceção — devolve o mesmo valor e ninguém nota.

`Bookmap.geometria.test.ts` (11 casos) agora cobre: pan move `i0` para trás, é
monotônico, não sai dos limites, bloco inteiro na janela = pan sem efeito (o
caso real), e `colunasDaJanela` na cadência de 1 s e de 300 ms.

Suíte: **123 testes** (era 112).

---

## Books cruzados: o bug que fazia trade "terminar fora do preço"

O usuário, olhando a tela: *"não entendi pq tem trades que acabam e termina FORA
DO PREÇOS DOS TICKS???????"*.

Estava vendo um defeito real. E a causa estava na **exportação**, não no desenho.

### O sintoma

No segundo de saída do trade #1 (16/11):

```
saída registrada: 173214.5
book no mesmo segundo: bid=173250  ask=173220   ← ask ABAIXO do bid
```

O overlay desenhava a saída em 173214,5 — fora da faixa pintada pelo heatmap.
Por isso o círculo caía abaixo de toda a área verde.

### A causa

A exportação agregava o segundo inteiro:

```sql
select date_trunc('second', ts) s, preco, lado, max(volume) v
from book ... group by 1,2,3
```

Um segundo tem ~10 snapshots. `date_trunc` junta todos, e `max(volume)` pega,
para **cada preço**, o maior volume visto — mas cada preço pode ter vindo de um
**snapshot diferente**. Com o book andando 5–10 pontos entre snapshots, o
resultado era bid e ask de instantes distintos.

**Medido: 92% das colunas saíam com `bid >= ask`.**

No banco, os snapshots estavam perfeitos:

```sql
-- 2870 snapshots, 10:00–10:05 de 16/11
ok | ruim | spread_medio
2870 | 0  | 5.21
```

O defeito era **só** da exportação.

### A correção

Escolher **um** snapshot representativo por segundo — o do meio (por contagem) —
e exportar apenas as células dele:

```sql
row_number() over (partition by date_trunc('second', ts) order by ts) k,
count(*)     over (partition by date_trunc('second', ts)) n
...
where k = (n + 1) / 2
```

O do meio, e não o primeiro nem o último: é o mais próximo do instante
representado. Usar um só snapshot garante bid/ask coerentes entre si.

### Resultado

| métrica | antes | depois |
|---|---|---|
| colunas com `bid >= ask` | **92,0%** | **0,0%** |
| spread mediano | — | **5,00** |
| colunas conferidas | — | 10.595 |

Spread mediano de 5,00 bate com o valor documentado do WIN.

### O que isso NÃO muda

O bug era de **visualização**. Os resultados da pesquisa (M1–M4, A9) foram
calculados direto do banco, em `research/*.py`, sem passar por esta exportação.
Nenhum número de conclusão depende do JSON.

Mas é o tipo de defeito que destrói confiança: se o gráfico mostra trade fora do
preço, o leitor correto é duvidar do gráfico — e a desconfiança não deveria
chegar à análise. Foi o próprio Rui quem pegou, olhando a tela.

---

## Limitações — as honestas

1. **~~O SVG usa a faixa de preço do BLOCO, não a do zoom atual.~~ RESOLVIDO:**
   o `Bookmap.onFaixa` publica a janela visível a cada gesto. Resta o caso da
   primeira pintura, antes do primeiro quadro, em que o overlay usa a faixa do
   bloco por uma fração de segundo.

2. **Uma coluna por segundo.** O app ao vivo usa ~300 ms. Reduzi para 1 s para
   caber em disco sem inflar demais. Eventos abaixo de 1 s somem.

3. **Book de 5 níveis, snapshots de ~101 ms.** O mesmo limite de sempre.

4. **16/11 não tem referência de D−1** — o `refDia` volta `null` e as linhas de
   VP não aparecem nesse dia. É correto: não existia perfil anterior na amostra.

5. **A moldura do trade usa `entrada`/`saida`, e stop/alvo são CALCULADOS**
   (`entrada ± risco_pts`), não os da estratégia real. O JSON do A9 não guarda
   o alvo configurado.

---

## Como usar

```bash
# 1. exportar (uma vez por conjunto de dias)
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/exporta_replay.py \
    --dias 16,17,18 --bloco-min 30

# 2. rodar o app
cd app && bun run build && bun start
# ou, em desenvolvimento:
cd app && bunx vite
```

Na tela: botão **Replay** no topo. Escolha o dia, navegue os blocos com `←`/`→`.

---

## O que isso muda na pesquisa

**Nada.** É ferramenta de leitura, igual ao bookmap em PNG — só muito mais
confortável.

O ganho real é de **velocidade de olhar**: em vez de 59 PNGs estáticos, você
navega 3 dias com zoom e vê os trades no contexto. Isso ajuda a *formular*
hipótese. Não ajuda a *validar* nenhuma.

A validação continua exigindo o protocolo de `market-data-audit`: instante de
observação declarado, controle pareado, bootstrap por dia, comparação contra
custo. Um gráfico bonito e fluido não muda o veredito negativo já registrado.
