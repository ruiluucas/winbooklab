# MÉTODO — a doutrina que governa qualquer número neste projeto

> Consolidado de `win-estrategia/docs/03-METODO.md` e `06-BECOS-SEM-SAIDA.md`
> em 01/12/2026, quando aquele repositório foi desativado. Os dois documentos
> existiam porque a maior parte do tempo gasto no projeto foi em **corrigir
> erro de método, não em testar hipótese**. Cada regra abaixo custou uma sessão.
>
> Marcadores epistêmicos mantidos: `[MEDIDO]` número de execução real,
> `[MEDIDO-n=X]` com amostra, `[INFERIDO]` conclusão a partir de medição,
> `[HIPOTESE]` não testado, `[REFUTADO]` testado e não se sustentou,
> `[LITERATURA]` paper com DOI.

---

## R1 — Controle obrigatório

Nenhum resultado vale sem comparação contra janelas aleatórias da **mesma
sessão** e do **mesmo horário**. Em dia de tendência qualquer janela de 3 min
mostra o viés do dia; sem controle, o efeito é inventado.

`[MEDIDO]` 17/11: movimento mediano do mid em 180 s foi **+40 pts** numa amostra
aleatória. Qualquer padrão medido naquele dia parece funcionar só por isso.

> No `winbooklab`: `controle_horario()` (direção oposta no mesmo instante) e
> `drift()` (instante aleatório do dia). Ver `research/exaustao_serie_nova.py`.

## R2 — Mediana decide

A distribuição de P&L aqui é bimodal: poucos acertos grandes, muitos erros
pequenos. A média é dominada por um evento.

`[MEDIDO]` Num teste com 24 trades: média +42,9 e mediana −1,7. O maior trade
sozinho respondia por **90 % do P&L**.

**Regra:** se média e mediana divergem, reportar as duas e decidir pela mediana.
Sempre reportar também quanto do P&L vem do maior evento.

## R3 — Normalizar dentro da janela comparada

Percentis calculados sobre a sessão inteira distorcem comparações entre horários.

`[MEDIDO]` O mesmo dado deu 11h como **melhor** hora (3,49 %) com normalização
global e como **pior** (0,00 %) com normalização por hora. As duas são
defensáveis e dão respostas **opostas** — logo nenhuma decide nada com uma
sessão.

## R4 — n declarado e respeitado

`n < 30` não decide nada. `n` entre 30 e 100 só detecta efeito grande.

`[MEDIDO]` Para detectar efeito de magnitude `d` com 80 % de poder e α=5 %:
`n ≈ (2,8/d)²`. Com desvio de 60 pts e efeito de 15 pts, `n ≈ 125`.

## R5 — Direção vem do dado, nunca da ordem da lista

`[MEDIDO]` Um simulador gerou **9 operações todas de compra** num dia de queda
porque a direção vinha de "próxima região na lista", e a lista era ordenada por
preço. A direção tem que vir de onde o preço veio.

## R6 — Congelar antes de testar

Hipótese, alvo, custo, régua de decisão e correção para múltiplas comparações
são definidos **antes** de olhar o resultado. Alterar depois invalida o teste.

## R7 — P&L executável, não mid-to-mid

Toda medição usa entrada e saída que pagam spread e custo. Resultado que só
existe em mid-to-mid não é reportado como sucesso.

| medida | o que é | quando usar |
|---|---|---|
| mid-to-mid | `(mid_saída − mid_entrada) × direção` | mede **sinal** |
| executável | compra no ask, vende no bid, menos custo | mede **lucro** |

Um resultado positivo em mid-to-mid pode ser negativo em executável. **Toda
tabela deve dizer qual das duas é.**

---

## Estrutura de uma hipótese

```
ID, nome
DEFINIÇÃO    condição numérica exata que dispara o gatilho
DIREÇÃO      o que se aposta e por quê
ALVO         horizonte e métrica de desfecho
CONTROLE     o que se compara
N ESPERADO   quantos eventos por sessão (estimativa antes de medir)
STATUS       [HIPOTESE] / [MEDIDO-n=X] / [REFUTADO]
```

## Múltiplas comparações e overfitting

`[LITERATURA]` Holm-Bonferroni com família declarada, α = 0,05. A hipótese
**primária** não entra na família: Holm controla erro tipo I dentro de um
conjunto de comparações, e a primária não é escolha entre alternativas.

`[LITERATURA]` Mesmo com correção, com 2 sessões e busca de parâmetros, um
resultado aparentemente significativo é esperado **por construção**. Bailey et
al. (DOI 10.21314/jcf.2016.322) mostram que sobre random walk puro, 8.800
configurações produzem Sharpe anualizado de 1,27 com p<1 % de ser falso —
corretamente diagnosticado pelo CSCV.

**Consequência:** antes de acreditar em resultado, rodar diagnóstico de
overfitting (CSCV/PBO) e deflação do Sharpe.

## Validação temporal

`[LITERATURA]` Li (2026, arXiv:2609.29530) mede, em ruído puro com IC verdadeiro
zero: 5-fold embaralhado reporta IC **+0,318**; contíguo **+0,004**; purgado com
gap=H **+0,000**; walk-forward **+0,017**.

**Regra adotada:**
- **Purged K-fold** serve para *tuning* e comparação de modelos.
- **Walk-forward causal** é o único esquema válido para afirmar performance ao
  vivo.
- O gap/embargo deve ser `H + 2·τ`, onde `H` é o horizonte do rótulo e `τ` a
  escala de dependência. Com rótulos de 5 min e clustering de volatilidade,
  **embargo de poucos segundos é insuficiente**.

## Réguas de decisão

| achado | decisão |
|---|---|
| P&L mediano líquido < 0 em todas as configurações | hipótese refutada |
| P&L positivo mas só com 1 evento carregando | não conclusivo, ampliar amostra |
| P&L positivo e estável entre sessões | candidato — testar em amostra nova |
| efeito some ao controlar por viés de sessão | refutado (era o dia) |

---

# BECOS SEM SAÍDA — o que já falhou e por quê

Serve para duas coisas: não repetir, e dar ao revisor a chance de discordar com
base no erro concreto. Cada entrada tem o que foi tentado, o que deu, e por que
falhou.

## 1. OFI de 1 s como preditor

**Tentado:** Cont/Kukanov/Stoikov literal, correlação com retorno futuro em 30 s
a 5 min. **Deu:** correlação entre **−0,022 e +0,014**.
**Por que falhou:** `[INFERIDO]` o efeito que o paper mede é de **explicação
contemporânea** do preço, não de previsão. E o horizonte onde ele é forte está
abaixo do que o polling de 8,5/s alcança.

## 2. Absorção por volume de tick agregado

**Tentado:** janela de 30 s com `volume ≥ p95` **e** `eficiência ≤ p5`.
**Por que falhou:** os dois filtros se cancelam — volume alto costuma vir com
eficiência alta no mesmo instante. Sobram poucos eventos e eles não separam.

## 3. "O dia não permite testar reversão"

**Tentado:** descartar dias de tendência forte para "limpar" a amostra.
**Por que falhou:** o descarte era escolhido **depois** de ver o resultado. É
seleção retroativa, não higiene de dado.

## 4. Rotulagem invertida em A7

**Tentado:** classificar operação pelo sinal do retorno esperado.
**Por que falhou:** o rótulo foi montado com `>` onde precisava `>=`, e
empates viravam classe negativa. A acurácia caía por um erro de sinal, não por
falta de edge.

## 5. Direção derivada da ordem da lista

Ver R5. Nove compras num dia de queda, por causa da ordenação da lista.

## 6. Média em amostra de 9

**Por que falhou:** `n=9` com distribuição bimodal. Um evento decide o
resultado, e a média esconde isso. Ver R2 e R4.

## 7. Normalização global de percentil para comparar horários

Ver R3. Deu a resposta oposta à normalização por hora.

## 8. Doctor de timezone duplo

**Por que falhou:** o offset era aplicado duas vezes (uma na leitura, outra na
gravação), deslocando a série em 6 h. O sintoma parecia "mercado parado".

## 9. Exigir `lado_inferido == 2` para venda

**Por que falhou:** `lado_inferido` é estimativa; exigir igualdade exata a um
código específico descartava venda legítima. Regra de domínio escrita sobre
campo inferido.

## 10. Recuo de janela em gráfico de candles

**Por que falhou:** o recuo era aplicado sobre o índice, não sobre o tempo, e
colapsava em dias com gap.

## 11. "Exaustão invertida" — quatro erros somados

**Por que falhou:** quatro defeitos independentes se cancelavam parcialmente e
produziam um número plausível. Encontrar um não revelava os outros.

> **Lição desta entrada:** quando um resultado parece bom demais para o
> histórico do projeto, procure **mais de um** erro antes de acreditar que
> achou "o" erro. Erros que se cancelam são os mais difíceis de ver, porque o
> sintoma é ausência de sintoma.
