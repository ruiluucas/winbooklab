# PRÉ-REGISTRO — Etapa 10

**Data:** 20/11/2026 · **Autor da hipótese:** Rui · **Congelado ANTES de ver retorno**

---

## A tese (palavras do Rui, traduzidas)

> "O preço subiu muito forte **com nenhum fluxo de compra**. Chega lá no topo, dá um
> puta fluxo de compra e o preço não sobe mais. Você compra daí — e a operação já
> está bem descolada do preço."

Dois erros do A9, nomeados:

1. **Subida sem participação** — o preço andou muito, a agressão não acompanhou.
   Comprar ali é perseguir. (Medido no #1 de 18/11: **+201 pts em 30 s com 1,23× a
   mediana de agressão**.)
2. **Chegar no pico** — o fluxo de compra explode no topo, o preço para, e a
   entrada acontece **depois** que o fluxo já morreu. (No mesmo caso: pico em
   10:31:11 com 4,7×; A9 comprou em 10:31:14 com 1,5×.)

Além disso, e medido antes de qualquer teste:

3. **Alvo e stop mal calibrados.** #29 de 16/11 fez **MFE de +78 pts** e não saiu
   (alvo estava em 118). Stop de 65 num mercado que anda 29 pts em 3 s.

---

## Definições congeladas

### Unidade de observação
Um **segundo** em que a condição de evento é satisfeita, após cooldown.
Um evento por cooldown, não por segundo.

### Mediana de referência
- **Mediana de agressão por lado**, calculada **cumulativamente** com todos os
  segundos desde o início do dia **até o instante do evento**.
- Recalculada a cada 60 s (custo computacional) — nunca olha o futuro.
- Motivo de ser cumulativa e não por bucket: 3 dias não sustentam bucket de 30 min
  com 20 buckets/dia × 3 dias. Cumulativa é mais estável e não tem look-ahead.

### Variáveis (todas com dado ATÉ o segundo do evento)

```
jan = segundos [t-N+1 .. t]

agr_c(N)      = soma(compra em jan) / N
agr_v(N)      = soma(venda  em jan) / N
r_c(N)        = agr_c(N) / mediana_compra_ate_t
r_v(N)        = agr_v(N) / mediana_venda_ate_t
dp(N)         = mid[t] - mid[t-N]              # deslocamento em pontos
dp_abs(N)     = |dp(N)|
inclinacao    = dp(30) / 30                     # pts por segundo
pico_c(N)     = max(agr_c(5)) nos últimos N s
forca_pico    = agr_c(5) atual / pico_c(60)     # 1.0 = ainda no pico
```

### H3 — SUBIDA SEM PARTICIPAÇÃO (o evento que o Rui quer evitar)

**Evento de BLOQUEIO de compra** (não é sinal de venda; é veto):
```
dp_abs(30) >= D_MIN           # preço andou muito
E r_c(30) <  K_FRAC           # agressão abaixo do normal
E direção do movimento = alta
```

**Evento de BLOQUEIO de venda:** simétrico.

Parâmetros varridos (TODOS reportados):
`D_MIN ∈ {50, 80, 120, 160} pts` · `K_FRAC ∈ {1.0, 1.25, 1.5}`

### H4 — CHEGOU NO PICO (o evento de "comprou no topo")

**Evento de BLOQUEIO de compra:**
```
pico de agressão compradora nos últimos 60 s foi >= 3.0× a mediana
E forca_pico <= 0.5              # o fluxo já caiu pela metade
E dp(10) >= -2                   # o preço não recuou ainda (chegou no topo)
```

Simétrico para venda.

Parâmetros: `K_PICO ∈ {2.5, 3.0, 4.0}` · `FORCA ∈ {0.4, 0.5, 0.6}`

### Horizonte e custo
- Retorno forward em **30 s** (primário) e **60 s** (secundário), medido do fim do
  segundo do evento.
- Custo: **7,6 / 15,0 / 22,6** pts por round trip. Reportar todos.

### Cooldown e independência
- **Cooldown de 60 s** entre eventos (>= maior horizonte).
- Bootstrap em **blocos por dia** (3 dias) para o IC.

### Controle pareado
Para cada evento, **3 segundos aleatórios do mesmo dia**, filtrados pelo mesmo
sentido de movimento (alta/baixa) verificado em `dp(30)`, sem o filtro de agressão.
Mesmo horizonte, mesmo custo. Seed 42.

### Sanidade (NÃO ajustar nada por causa deles)
Três momentos que o Rui apontou como tendo sinal:
- 18/11 **12:31:34** — barra forte de compra, preço voltou à faixa → compra
- 18/11 **12:33:58** — super agressão de compra e o preço CAIU → venda
- 18/11 **10:34:45** — agressão de venda em topo anterior → venda

Reportar se o detector marca cada um. **Se não marcar, o detector falhou** — e isso
vai no relatório, sem ajuste posterior de parâmetro.

### Dados
3 dias (16, 17, 18/11). 19/11 corrompido (book sem lado consistente), 20/11 com 78
ticks. **n insuficiente será declarado, não contornado.**

---

**Congelado em:** 20/11/2026, antes de qualquer retorno ser calculado.
Qualquer mudança depois disso invalida o teste e precisa ser registrada como
tentativa nova.
