# ETAPA 11 — Vizinhos no espaço de contexto

**Data:** 20/11/2026 · **Hipótese:** os momentos que o Rui lê como sinal têm
contexto reconhecível e repetível.

---

## O que foi testado

Em vez de testar nos 59 trades do A9 (poucos e enviesados), rotulei **todos os
segundos** de book+tick e procurei os vizinhos mais próximos de 8 casos que o Rui
marcou à mão, sem look-ahead.

**36.601 segundos rotulados**, 22 features:

| família | features |
|---|---|
| agressão relativa | `r_c5`, `r_v5`, `r_c30`, `r_v30` |
| pico vs atual | `pico_c`, `pico_v`, `razao_pico` |
| deslocamento | `dp10`, `dp30`, `dp60` |
| estrutura | `pos5`, `rng5`, `dist_topo5`, `dist_fundo5` |
| book | `simb_book` |
| **médias móveis** | `inc20`, `inc60`, `mm_disp`, `empilhado_up/dn`, `mid_m20`, `mid_m60` |

---

## Bug encontrado e corrigido no caminho

A v1 tinha erro no cálculo do pico:

```python
for k in range(0, 60, 5):
    a = soma_campo(5, "compra")        # sempre em `seg`, ignorando k
    if k:
        v = [...seg - k - j...]        # sobrescrevia
```

Todos os valores de `pico_c` e `razao_pico` da v1 estão errados. Corrigido na v2
(`off=k` no `campo_medio`). **Nenhum resultado da v1 deve ser usado.**

---

## Resultado: 8 de 8 casos com amostra insuficiente

```
vizinhos encontrados: 4, 5, 5, 6, 4, 5, 4, 5      (pedido: 200)
distância média: 4 a 17 unidades z
```

Com 22 features e 36 mil segundos, cada caso marcado encontra **~5 segundos
parecidos no dia inteiro**. O limiar de interpretação era n ≥ 30.

### Interpretação

Isso admite três leituras, e não é possível separá-las com este dado:

1. O contexto é genuinamente raro (evento de exceção, não rotina).
2. As 22 features ainda não capturam o que o Rui vê — a "distância" é ruído.
3. Três dias não contêm repetição suficiente.

**A leitura (3) é a mais provável, e a mais limitante.** 36 mil segundos de
**três dias consecutivos** é um único regime de mercado. Volume de segundos não
compra variedade de dias.

---

## O sinal que sobrou (não é evidência)

Os dois casos com n≥4 e acerto:

| caso | inc20 | pos5 | razão pico | resultado |
|---|---|---|---|---|
| 18/11 12:33:58 (venda) | **−0,97 pts/s** | **16%** | **0,26** | acertou |
| 18/11 12:31:34 (compra) | **+0,97 pts/s** | **49%** | **0,94** | acertou |

Inclinação oposta, posição no range oposta, razão de pico oposta. **Coerente com
a tese** (vender em cima de fluxo que já morreu, comprar quando o fluxo se
mantém) — mas **n = 4 não sustenta nada.**

Registrado para pré-registro futuro, **não** como achado.

---

## O que este experimento provou

**Que o gargalo é coleta, não método.** Toda a família de abordagens foi testada:

| abordagem | resultado |
|---|---|
| instante isolado (mediana de agressão) | assimétrico, mas não paga custo |
| sequência (H3/H4 pré-registrado) | sanidade falhou nos 3 casos |
| vizinhos em 22 features | 8/8 amostra insuficiente |
| rede neural | 59 exemplos, 3 dias — inviável |
| A9 original | compra topo (86% do range), −703 pts |

Nenhuma delas falhou por falta de engenho. Todas falharam pelo mesmo motivo:
**3 dias de um regime**.

---

## Próximo passo único

Coletar. Meta original: **28 h em ≥6 dias válidos**, com blocos ≥10 min que
tenham **tick E book**.

Critérios objetivos para retomar a modelagem:
- ≥6 dias com regime diferente (alta, baixa, lateral) — verificado pelo range diário
- ≥200 eventos por célula de feature
- Só então: pré-registro, split temporal, teste final

Até lá, qualquer modelo treinado nestes 3 dias vai decorar e não generalizar.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/etapa11b_vizinhos_mm.py
# -> /tmp/etapa11b.json
```
