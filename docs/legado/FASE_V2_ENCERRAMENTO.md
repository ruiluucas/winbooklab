# FASE V2 — ENCERRAMENTO

**Data:** 26/11/2026
**Commit de referência:** `8edde92` + resultado ±100/600
**Dados:** 4 dias com `flags_tick` 100% (23, 24, 25, 26/11), 7,4 M ticks.
**Código:** `research/motor_v2_microestrutura.py` — nada foi promovido para `core/`.

---

## Veredito

**Um gatilho sobreviveu a todos os controles: exaustão.**
Dos três da v2, só a exaustão tem alpha positivo no controle por horário, no
controle de drift e no recorte dia-a-dia (4 de 4 dias).

**Nenhum gatilho paga o custo.** O alpha da exaustão é ~+3 pts contra 7,5 de
round trip. Aumentar a barreira de ±50/240 s para ±100/600 s não mudou nada.

---

## Arquitetura implementada

### Sensores normalizados ao regime

| sensor | definição | por que |
|---|---|---|
| `z_agressao` | volume agressor em 2 s, normalizado por mediana e MAD móvel de 15 min | elimina o limiar fixo de 150 contratos da v1 |
| `reload_rate_l2` | Δ da fila passiva nos 3 níveis + volume agredido | mede reposição, não estoque |
| `impacto_preco` | pontos andados por 100 contratos agredidos | separa vácuo (LVN) de parede (HVN) |
| `ofi_norm` / `delta_microprice` | OFI normalizado pela profundidade L1 / microprice − mid | pressão e desalinhamento do topo |

### Máquinas de estado com confirmação de virada

- **Absorção** — arma com `z_agressao` alto + `impacto_preco` baixo +
  `reload_rate_l2` positivo + perto de estrutura. Dispara quando a agressão
  desacelera **e** o `delta_microprice` vira a favor da defesa.
- **Sweep** — arma no rompimento de VAH/VAL com impacto alto. Dispara na
  devolução do preço para dentro da Value Area.
- **Exaustão** — arma quando a agressão seca no extremo de pernada. Dispara com
  crescimento da fila passiva oposta **e** primeira agressão contrária.

### Trava espacial

Bloqueia disparo dentro de ±35 pts por 180 s, afrouxando se o preço afastar
mais de 50 pts. Efeito medido: corta ~85% dos gatilhos brutos (ex.: 1.896 → 197
no dia 23).

---

## Resultado — ±50 / 240 s

| gatilho | n | acerto | bruto | líquido | ctrl horário | ALPHA | t |
|---|---|---|---|---|---|---|---|
| absorção | 46 | 34,8% | +1,09 | −6,41 | +7,01 | **−5,92** | −1,10 |
| sweep | 23 | 26,1% | −5,43 | −12,93 | +0,34 | **−5,77** | −0,93 |
| **exaustão** | **735** | 37,3% | +2,96 | −4,54 | −0,79 | **+3,75** | **+2,82** |

### Controle de drift

| gatilho | lado | n | bruto | aleatório | **alpha drift** |
|---|---|---|---|---|---|
| absorção | LONG | 23 | +1,09 | +0,82 | +0,27 |
| absorção | SHORT | 27 | +0,00 | +2,36 | −2,36 |
| sweep | LONG | 9 | −16,67 | −2,08 | −14,58 |
| sweep | SHORT | 11 | +2,27 | −3,18 | +5,45 |
| **exaustão** | LONG | 401 | +2,49 | +1,21 | **+1,28** |
| **exaustão** | SHORT | 342 | +3,07 | +0,25 | **+2,82** |

### Recorte por dia — exaustão

| dia | SHORT n | SHORT alpha | LONG n | LONG alpha |
|---|---|---|---|---|
| 23/11 | 74 | **+8,69** | 99 | +4,49 |
| 24/11 | 115 | **+0,33** | 127 | +1,08 |
| 25/11 | 78 | **+7,19** | 65 | +5,24 |
| 26/11 | 75 | **+4,41** | 110 | +1,18 |

**4 de 4 dias positivos nos dois lados.** Não é um dia puxando a média.

---

## Resultado — ±100 / 600 s

| gatilho | n | bruto | líquido | ALPHA | t |
|---|---|---|---|---|---|
| absorção | 49 | +1,33 | −6,17 | −5,44 | −1,07 |
| sweep | 23 | −5,43 | −12,93 | −8,37 | −1,37 |
| **exaustão** | **761** | +2,69 | −4,81 | **+3,26** | **+2,51** |

**Dobrar o alvo e quadruplicar o horizonte não moveu o alpha.** Bater +100 menos
vezes anula o valor dobrado quando bate. Aumentar a barreira não aumenta o
alpha por unidade de risco.

---

## Diagnóstico: por que não paga

```
alpha da exaustão ........ +3,3 a +3,8 pts
custo round trip ......... 7,5 pts
lacuna ................... −4,2 pts
```

A lacuna não é de gatilho — é de **custo**. Três caminhos, nenhum é mais
pesquisa de gatilho:

1. **Reduzir o custo.** 7,5 = spread 5 + corretagem 2,5. Com corretagem zero e
   execução passiva, cairia para ~5. Ainda não paga.
2. **Aumentar a frequência de eventos bons.** Já são 190/dia e a média não muda.
3. **Mudar de instrumento ou horizonte** — em swing de horas, 7,5 pts é ruído.

---

## Bugs corrigidos no caminho (todos silenciosos)

| # | defeito | efeito observado |
|---|---|---|
| 1 | `where` sem parênteses mutilava o lado 1 do book | 0 segundos carregados |
| 2 | `reindex` com microssegundos nunca casava | `agr_2s = 0` em 100% das linhas |
| 3 | VWAP com o mesmo problema de índice | `vwap = nan` |
| 4 | `impacto_preco` = 0 em metade dos segundos | limiar p35 virava 0, nada passava |
| 5 | `TOL_ESTRUTURA = 15` cobria 1,6% do dia | absorção zerada por construção |

O nº 5 é o mais delicado: a tolerância subiu para 50 **depois** de ver que 15
zerava o gatilho. Registrado como decisão de desenho (p5 medido = 45 pts), mas
é honesto dizer que o problema foi visto antes da justificativa.

Também: `mede()` vetorizado com numpy. A versão com laço custava
250 eventos × 20 controles × 240 s = 1,2 M iterações por dia e não terminava.

---

## O que sobreviveu

- **Exaustão como fenômeno.** Fluxo que seca no extremo + fila oposta crescendo
  + primeira agressão contrária. Alpha +3,3 a +3,8, 4/4 dias, dois controles.
- **Sensores normalizados ao regime** funcionam como definição — `z_agressao`
  substituiu com vantagem o limiar fixo de 150 contratos.

## O que morreu

- **Absorção** (o mecanismo clássico de agressão sem deslocamento): alpha
  negativo no controle por horário. Foi a hipótese central da v1 e da v2.
- **Sweep** com n=23: amostra pequena demais para julgar, mas as 9 células LONG
  são todas negativas.

---

## Regra herdada para a v3

Nenhum número entra em conclusão sem os **três** controles:

1. pareado por horário (mesmo bucket de 30 min)
2. drift (instantes aleatórios do mesmo dia, mesma direção)
3. recorte por dia (o alpha sobrevive em cada dia separado?)

Um gatilho que falha em qualquer um dos três não é gatilho.
