# ETAPA 7 — Stop por velocidade de invalidação

**Data:** 20/11/2026 · **Hipótese:** Rui · **Dados:** 50 trades reancorados, 3 dias

---

## A hipótese

> *"Essa estratégia de acumulação e absorção precisa seguir um fluxo que mostre
> que está indo na direção certa. Se o preço teve força pra ir na direção
> contrária, a análise já estava incorreta."*

A formulação é melhor que "proteger a perda". **A invalidação É a informação** —
se a absorção era real, o preço não deveria andar 20 pts contra em 3 segundos.
O stop fixo só confirma uma leitura que já morreu.

---

## O que motivou: a medição que originou a hipótese

30 stops com dado. Queda nos **3 segundos antes** do stop:

| métrica | valor |
|---|---|
| queda média | **+29,3 pts** |
| mediana | +25,1 pts |
| stops com queda > 10 pts em 3 s | **28/30 (93%)** |
| stops com queda > 20 pts em 3 s | **19/30 (63%)** |

Casos extremos: #43 caiu **96 pts em 3 s**; #47, 59 pts.

**O stop fixo não protege — ele confirma.** Em 63% dos casos, mais de 20 pontos
já se moveram antes de ele ser tocado.

---

## O teste (sem look-ahead)

O gatilho é avaliado **durante a posição**, olhando só para trás:

> "do instante t−3s até agora, o preço andou ≥ X pts contra a posição?"

Em nenhum momento consulta quando o stop fixo seria tocado, nem o futuro.
A comparação com o stop fixo é feita **depois**, só para medir.

Janela congelada em 3 s. Threshold varrido de 10 a 40 — **todos reportados**,
nenhum escolhido como "o melhor".

---

## Resultado

| thr | saídas por vel. | pts | pts/op | salvos | perdidos | líquido |
|---|---|---|---|---|---|---|
| **base (stop fixo só)** | — | **−703,2** | **−14,06** | — | — | — |
| 10 | 48 | −404,2 | −8,08 | 31 | 17 | +299,0 |
| 15 | 45 | −207,2 | −4,14 | 31 | 14 | +496,0 |
| **20** | 43 | **−128,3** | **−2,57** | 30 | 12 | **+574,9** |
| 25 | 36 | −167,0 | −3,34 | 26 | 8 | +536,3 |
| 30 | 28 | −287,5 | −5,75 | 20 | 6 | +415,8 |
| 40 | 13 | −554,4 | −11,09 | 11 | 2 | +148,8 |

### A hipótese reduz a perda em 82%, e não vira lucro

De **−703,2** para **−128,3** pts no melhor ponto. **−14,06 → −2,57 pts/op.**

A curva é suave e tem mínimo largo entre 15 e 25 — **não é um pico isolado**,
que seria sinal de sobreajuste. Isso é o argumento mais forte a favor da hipótese.

**Mas continua negativo.** E −2,57 pts/op ainda está longe de pagar custo.

---

## Por dia — e aqui a hipótese falha

| dia | trades | base | base pts/op |
|---|---|---|---|
| 16/11 | 29 | −177,0 | −6,10 |
| 17/11 | 7 | **+160,3** | **+22,90** |
| 18/11 | 14 | −686,5 | −49,04 |

Com thr=20:

| dia | resultado | pts/op |
|---|---|---|
| 16/11 | **+120,1** | +4,14 |
| 17/11 | −43,2 | −6,17 |
| 18/11 | −205,3 | −14,66 |

**O stop por velocidade INVERTE o sinal do dia 17** — o único dia positivo da
amostra (+160,3 → −43,2). Ele corta trades que iam bem.

Isso é o custo esperado: o gatilho não distingue "invalidação real" de "ruído
antes de o movimento acontecer". Em mercado que reverte rápido, ele sai no pior
ponto.

---

## O que isso significa

**A favor da hipótese:**
- Reduz a perda em 82% no melhor ponto
- Curva suave e mínima larga (15–25), não pico isolado
- Mecanismo coerente: o stop fixo chega tarde

**Contra:**
- **Ainda é negativo**: −2,57 pts/op não paga 7,5 de custo
- **Inverte o único dia positivo**
- **n = 50 em 3 dias** não sustenta escolha de threshold

### O threshold de 20 NÃO está escolhido

Foi o mínimo da varredura — escolhê-lo agora é exatamente o que o projeto proíbe.
Se a hipótese for pré-registrada, o valor precisa vir da distribuição dos eventos
(p95 da queda em 3 s), não do resultado.

---

## O que a hipótese NÃO resolve

Ela melhora a **saída**. Ela não conserta a **entrada**.

Se 43 de 50 trades são cortados por velocidade, isso quer dizer que **86% das
entradas nunca estiveram certas**. Um stop melhor num sinal ruim produz perda
menor, não lucro.

A frase do Rui tem uma segunda parte que a análise confirma:
> *"se o preço teve força pra ir na direção contrária, a análise já estava
> incorreta"*

**A análise estava incorreta em 86% dos casos.** O problema está na entrada.

---

## Veredito

`INCONCLUSIVO COM SINAL PROMISSOR` — não é achado, é hipótese que merece
pré-registro.

O que fazer:
1. **Não adotar threshold 20.** É o mínimo pós-hoc.
2. Extrair o threshold da distribuição de quedas (p95), congelar.
3. Testar em amostra nova — 7 dias, não 3.
4. E, mais importante: **atacar a entrada**. Salvar 82% de uma perda de 100%
   ainda é perda.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \
    research/etapa7_stop_velocidade.py
# -> /tmp/etapa7.json
```
