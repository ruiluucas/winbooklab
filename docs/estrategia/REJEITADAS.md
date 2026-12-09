# Hipóteses rejeitadas

**Nada aqui se apaga.** O denominador de buscas é o que torna a deflação
possível; esconder as rejeições é o que faz um resultado parecer melhor do
que é.

Fonte de verdade: `research/experimentos/journal.jsonl` (append-only).
Atual: **11 tentativas registradas** → limiar deflacionado **2,19** (era 2,00
com k=1, quando o journal estava vazio e a deflação ficava desligada).

## Custo de referência

Toda medição abaixo usa a fonte única (`dominio/parametros.py`):

| régua | pontos / round trip |
|---|---:|
| passivo (entrada no bid/ask, saída no mid) | **5,06** |
| a mercado | **10,06** |

> Correção de 09/12/2026: durante boa parte da série usou-se 2,56, que é
> **só o emolumento** — faltava a corretagem. Todos os líquidos abaixo já
> estão na régua certa; os de 08/12 e 09/12 caíram de +5,39 para **+2,89** e
> de −14,56 para **−17,06**.

## Rejeitadas

| família | n medidas | por quê |
|---|---|---|
| **A9** | série longa | melhor gatilho +2,65 contra custo. Reprovada; fica como referência histórica, não como base de desenho |
| **fila do topo L1** | 08/12, 09/12 | sem edge líquido; a fila do topo não antecipa o próximo trade |
| **OFI multinível** | 08/12, 09/12 | correlação **+0,29** entre Δ e Δ_esperado, quando assimetria real exigiria negativo — é drift de dia, não estrutura de book |
| **Markov L1** | 08/12, 09/12 | sobreviveu descritivamente, morreu fora da amostra |
| **Hurst / DFA** | 08/12, 09/12 | recalibrado p05/p95 = 0,414/0,700; sem poder preditivo |
| **Fluxo + Volume Profile** | 08/12, 09/12 | aprovado no bruto, reprovado no líquido |
| **trailing ATR** | 08/12, 09/12 | melhora o MFE e piora o líquido — melhora o que não se realiza |
| **estrutura / queda / LVN** | 08/12, 09/12 | entrava em `sem nível` e sem parede (trades #9, #13, #14) |
| **queue-reactive** | 08/12, 09/12 | melhor célula −0,10 líquido. O achado é **estrutural** (lado favorecido repõe ~110-117/s; oposto cancela ~97/s), não de retorno |
| **exaustão v2** | novembro | motor falho (1 coluna/segundo). Novembro descartado como fonte de resultado; só inspeção visual |
| **fluxo estrutural + 4 filtros** | 08/12, 09/12 | caiu para 4 e 2 trades, acerto 0,0%. Grade de 12 células: **nenhuma** com n≥15 e líquido>0 nos dois dias |

## O que sobreviveu (e não é edge)

- **Desacoplamento do coletor** (`cd97a1c`) — o único ganho real da série.
- **Achado estrutural do queue-reactive** — os números de reposição são
  reais; só não viram retorno.

## O padrão que explica todas

Em **todas** as famílias, o resultado positivo de um dia invertia no outro:

| dia | regime | o que acontece |
|---|---|---|
| 08/12 | lateral (+50 pts, range 1.720) | quase tudo positivo |
| 09/12 | alta forte (+610 pts) | quase tudo negativo |

Toda célula positiva em 08/12 foi negativa em 09/12 — nas 12 células da
grade, sem exceção. Isso não é limiar apertado; é ausência de sinal
explorável com dois dias.

## O que mudaria o veredito

Não é código. É **dado**:

- detectar +0,10R com σ≈1R exige **~400 sessões** (`inferencia.sessoes_necessarias`)
- detectar +0,25R exige **~64**
- o portão exige **20** (`portao.MIN_SESSOES`)

Com 2 pregões, nenhuma estratégia pode ser aprovada — nem uma boa.
