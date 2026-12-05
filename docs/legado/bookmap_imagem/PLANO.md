# Desalinhamento entre leitura visual de bookmap e features numericas fixas

Medido sobre `app/data/replay/<dia>/bloco_*.json` (3 dias: 21.018 s, 6.409 s e
10.778 s de segundos validos; ~38.200 s no total). Scripts nesta pasta:

- `mede_compressao.py` — redundancia de descritores e informacao perdida
- `teste_aprendivel.py` — rotulo sintetico: escalares x imagem (calibracao)
- `densidade_eventos.py` — quantos eventos independentes o dia tem

`app/.venv` esta com numpy quebrado na maquina; rodar com
`env -u PYTHONPATH /home/rui/Projetos/quant-lab/.venv/bin/python`.

## 1. O que exatamente se perde ao reduzir a imagem a um numero por segundo

Cada segundo do bookmap e' um vetor de ~24-51 volumes por nivel de preco, mais
a posicao do mid dentro dele. Uma feature fixa (OBI, volume quente, inclinacao)
disso tira **um** numero. O que morre nessa reducao, medido:

| O que o humano ve | Por que escalar nao ve | Medida |
|---|---|---|
| geometria (distancia do mid, espessura do bloco, simetria) | somar/max/average apaga a coordenada | perfil de 10 niveis: **95% da variancia nao e' explicada pelo preco** — a informacao existe e e' so forma |
| simultaneidade ("barra" x "rampa") | 1 numero/sec nao tem par de coordenadas | dois patches com o mesmo volume total e o mesmo desequilibrio, um em bloco vertical e outro em rampa diagonal, tem feature identica |
| topologia (1 pico vs 2 picos, buraco no meio) | variaveis de saida sao invariantes a permutacao da coluna | rotulo `duplo_pico` (puro 2D): escalares AUC 0,57 / imagem 0,55 — **nem a imagem perfil aprende**, porque compreender pico e' INTEGRAR no tempo, nao tirar foto |
| nivel 1 vs profundidade | o humano olha a regiao, o bot olha o topo | corr volume nivel1 x total = **0,74-0,82**; corr do *delta* = **0,48-0,66** -> metade do fluxo que importa nao esta no topo |
| contexto ("descolado", "chegou no topo e nao subiu") | a feature e' do instante; o rotulo e' uma RELACAO entre duas coisas separadas no tempo | o `residuo` do book tem autocorrelacao longa (bloco dura >=15 s), a feature e' iid por segundo |

O ponto duro: **redundancia medida**. Em 10.778 s de 18/11, o descritor OBI de
5 niveis cai em 10 bins e **todos os 10 bins tem >= 200 segundos** (mediana
1.078). A combinacao OBI x velocidade 60 s ocupa 100 de 100 celulas. Ou seja, o
"vizinho em 22 features" nao falhou por falta de dado: ele funcionou
corretamente ao dizer *"existem milhares de segundos com o mesmo resumo
escalar"* — e' a pergunta que estava errada. O humano nao esta procurando
segundos parecidos por resumo; ele esta procurando **um objeto com forma** num
campo de visao.

Segundo ponto duro: o sinal bruto e' fraco. corr(fluxo de delta em 5 niveis,
retorno 60 s) = **+0,023 / +0,015 / -0,004** nos tres dias. Nao existe atalho
linear de "comprou forte -> sobe". O valor do humano esta' em reconhecer
QUANDO esse fluxo nao se traduz em preco — o que e' uma comparacao entre dois
campos, nao um limiar de um campo.

## 2. Representacoes que preservam o que o humano ve

Ordenadas por custo crescente e por quanto dependem do rotulo humano.

1. **Patch binario 2D (imagem crua).** Grade fixa: eixo x = -150..+150 pts em
   passo de 1 tick, eixo y = 60-120 s ate o instante da decisao. Canal 1 =
   volume por nivel (log), canal 2 = volume **assentado** (interseccao de series
   >50% do tempo -> e' o que o olho chama de parede), canal 3 = posicao do mid.
   Normalizado pelo percentil **do dia**, nunca por coluna (normalizar por
   coluna destroi justamente a intensidade que o humano usa: foi o erro da
   primeira versao do teste sintetico, AUC caiu para 0,47 nos dois lados).
   Isso e' o que permite o rotulo `duplo_pico` virar aprendivel: a CNN aplica
   filtro em 2D e ve o pico como objeto.

2. **Descritores de forma explicitos (sem treino).** Calculados por episodio:
   area, espessura perpendicular a linha do preco, inclinacao (angulo que o
   humano cita), simetria, distorcao (desvio do retangulo perfeito), distancia
   mid-bloco em ticks, tempo de vida, taxa de erosao do bloco. Sao 8 numeros —
   mas de forma, nao de intensidade. Servem de *baseline auditavel*: se a CNN
   nao vencer esses 8 numeros, nao ha aprendizado de imagem.

3. **Convolucao temporal causal.** Features tipo Matriz de Motivos / Shapelet
   (ROCKET, MiniRocket: 10k kernels convolucionais aleatorios sobre a serie 2D,
   classificador linear em cima). Treina em segundos num CPU, e' o melhor
   baseline de custo-beneficio para 36k segundos; nao precisa de GPU nem de
   arquitetura escolhida a dedo.

4. **Perfil de persistencia (HFT-style, sem treino).** Para cada nivel relativo
   ao mid, a fracao do tempo em que o volume ficou acima de k x a mediana.
   Um heatmap de 41 x 60 que e' exatamente a intuicao "parede de pe" versus
   "liquidez que aparece e sai" — a diferenca entre parede e spoof que o olho
   pega e nenhuma media pega.

5. **Eventos de book (o dado que falta).** Com 5 niveis por lado e snapshot de
   100 ms, o bookmap do dono tem 20-30 niveis e eventos intradiarios. O que o
   humano ve como "barra fortissima de agressao" **pode nao estar nos 5 niveis**
   — nao ha como saber com este dado. Reportar isso como limite, nao contornar.

## 3. Viabilidade com 36.600 s

- Volume: 36.600 s x 60 colunas = 2,2 M celulas por dia util de 1s; patch de
  60x60 com stride 5 -> ~7.000 patches/dia, ~21.000 nos 3 dias. Isso e' pequeno
  para uma CNN de ~50-300k parametros **se** houver rotulo; e' grande demais
  para treinar sem rotulo.
- Menor numero de rotulos defensavel: **60-80 positivos por classe de padrao**,
  com validacao por 3 folds temporais (2 blocos de treino, 1 de teste, rotativo
  pelos 3 dias) e AUC/PR-AUC como metrica (nao lucro, ver `docs/RESEARCH.md`).
  Abaixo de 50 positivos o intervalo de confianca de AUC atravessa 0,6 e nada
  se conclui.
- Densidade medida: blocos persistentes -> **38-45 episodios independentes por
  dia (~8-13/h)** e ~145 s/dia "com bloco". Se o padrao do humano for dessa
  familia, 3 dias rendem ~120 episodios -> **atingivel na fronteira**, com
  rotulo de episodio, nao de segundo. Alternativa "topo" (>= 90% do range de
  120 s) rende 156-408 episodios: se o alvo for "comprou no topo com fluxo
  morto", o alvo e' abundante e o problema e' discriminar, nao achar.
- Honesto: os dois rotulos sinteticos que eu consegui forma medir tiveram
  resultado **misto** (parede: escalar 0,66-0,79 x imagem 0,39-0,62;
  duplo_pico: 0,57 x 0,55). Isso nao mostra que imagem ganha; mostra que
  rotulo sintetico nao substitui o humano e que a comparacao so vale com o
  rotulo dele. O que o teste sintetico **de fato** estabeleceu: o vocabulario
  escalar e' altamente redundante (item 1) e a representacao por patch e'
  barata de gerar. Nao estabeleceu aprendibilidade de nada.

## 4. Experimento mais barato — desenho concreto

**Passo 0 (2 h, sem humano).** Script `extrai_patches.py` para gerar o patch
2D de cada episodio candidato, e um player Electron/web que reusa o replay ja
existente (`app/data/replay`). Nada de anotacao antes de o player funcionar e
mostrar as duas views: bookmap cru e patch normalizado pelo dia.

**Passo 1 (1 sessao de 2 h, 1 rotulo/sec).** Anotacao do tipo **classificar
em evento, nao clicar em pixel**: o player toca o replay a 4x, pausa em cada
candidato gerado por tres geradores (bloco persistente, topo de range,
pico de fluxo) e mostra dois botoes: **"aqui eu entraria" / "aqui nao"** +
um campo curto de motivo (agressao | absorcao | sem fluxo | parede | outro).
Razao: anotar 200 eventos binarios leva ~40 min; desenhar mascara 2D leva ~3 h
e nao da amostra. Alvo: **120 positivos + 120 negativos por dia de anotacao**
— metade marcando o que ele QUERIA, metade o que o bot marcou e ele recusa
(rotulo de rejeicao e' o mais informativo: e' onde o desacordo treina).

**Passo 2 (1 tarde, CPU).** Tres modelos no mesmo split temporal:
baseline de 8 descritores de forma (sem treino), matiz de motivos
(MiniRocket, CPU), e CNN pequena no patch 2D. Metrica **PR-AUC** e **taxa de
precisao no decil de cima** (o bot so executa o decil de cima — e' o que o
trader usa). Sucesso pre-registrado: **precision >= 60% no topo do decil com
n >= 40 execucoes por classe**, e o descritor de forma NAO pode empatar com a
CNN (se empatar, o ganho e' a feature, nao a imagem — e' aceitavel, mas muda o
que se implementa).

**Passo 3 (controle mais importante).** Rotulos **embaralhados no tempo**
mesmo numero, mesmas features: AUC tem que cair para ~0,5. E o split
**por dia** (treina em 16 e 17, testa em 18): o modelo tem que manter. Se
precisar de split aleatorio, nao generaliza entre dias — dizer isso e parar.

**Critério de morte.** Se em 120 positivos o melhor modelo (incluindo CNN) nao
passar de 0,65 de PR-AUC no teste por dia, e o humano nao concordar consigo
mesmo>0,8 voltando aos mesmos episodios 2 dias depois (teste de consistencia:
o mesmo video anotado duas vezes), entao o que ele chama de "feeling" nao e'
um alvo estavel e **nao da' com esse dado** — o dado tem 5 niveis e o bookmap
dele tem 20-30; a resposta honesta e' coletar book completo, nao treinar mais
rede.
