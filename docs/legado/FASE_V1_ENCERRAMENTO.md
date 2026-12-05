# FASE V1 — ENCERRAMENTO

**Data:** 26/11/2026
**Commit de referência:** `6f87c2b` + `controle_drift.py`
**Dados:** 4 dias com `flags_tick` 100% (23, 24, 25, 26/11), 7,4 M ticks.

---

## Veredito

A absorção é um **fenômeno real e mensurável**, mas **não foi possível convertê-la
em trade que pague o custo de 7,5 pts round trip**. E o meta-modelo não consegue
separar evento bom de ruim: precisão igual à taxa base em todas as configurações.

---

## O que foi testado

### 1. Barras de informação (23/11)

```
tipo             barras     AC(1)   curtose
relógio 5s        2.810   -0,0515      2,57
volume 500       17.243   -0,0042      2,50
tick 100         25.867   -0,0248      4,16
```

Barras de volume reduzem a autocorrelação em ~12×. Mas **nenhuma das 5 é normal**
(JB p = 0,000). Amostragem por informação resolve dependência serial, não caudas.

### 2. Controle pareado por bucket de 30 min (o dado mais sólido da v1)

`scripts/controle_pareado_microestrutura.py`, 50 controles por evento, semente
20261121, mesmo dia e mesmo bucket.

**Absorção de venda** (único sinal replicado):

| h | 23/11 | 24/11 |
|---|---|---|
| 15 s | −9,2 (t −8,06) | −4,2 (t −6,47) |
| 30 s | −7,6 (t −4,70) | −6,6 (t −6,86) |
| 60 s | −3,7 (t −1,75) | −6,6 (t −4,85) |
| 180 s | +16,7 (t +4,47) | +5,7 (t +2,01) |

**Absorção de compra**: forte em 23/11 (+11,6), ausente em 24/11 (+0,9). Não replica.

O α de venda (−4 a −9 pts em 15–60 s) é menor que o custo de 7,5.

### 3. Meta-labeling com split por dia (treino 23-25, teste 26)

Barreira ±25 / 60 s:

```
compra  p≥0,65  n=27  acerto 55,6%  bruto +4,91  líq −2,59
venda   p≥0,60  n=12  acerto 83,3%  bruto +27,50 líq +20,00  ← n=12
precisão = taxa base nos 4 modelos (0,492 vs 0,493; 0,406 vs 0,389)
```

Barreira ±50 / 180 s:

```
compra  p≥0,55  n=125 acerto 66,4%  bruto +22,12 líq +14,62
venda   p≥0,50  n=219 acerto 39,3%  bruto −12,39 líq −19,89
```

### 4. O controle que derrubou tudo

`research/controle_drift.py` — comprar em 2.000 instantes **aleatórios** do dia 26,
mesma barreira ±50/180 s:

```
COMPRA ALEATÓRIA   bruto +14,93   líquido +7,43   acerto 64,6%
VENDA  ALEATÓRIA   bruto −13,93   líquido −21,43  acerto 36,5%
```

| | absorção | aleatório | diferença |
|---|---|---|---|
| compra bruto | +19,19 | +14,93 | +4,26 |
| compra acerto | **64,6%** | **64,6%** | **0,00** |

**O dia 26 subiu 3.965 pts.** O "achado" de +11,69 líquido era o drift do dia.
Qualquer compra, em qualquer horário, dava 64,6% de acerto.

---

## Erros de método cometidos e corrigidos

Estes viram regra para a v2:

1. **Recorte `11:00–15:00` hardcoded** descartava dias inteiros em silêncio
   ("sem dados completos"). O dia 26 (09:03–10:34) sumiu por isso. Corrigido
   com `--hora-ini/--hora-fim`; precisou de `global` no `main`.

2. **`split_temporal` por fração do relógio** deixava parte do dia de teste
   entrar no treino. O "fora da amostra" era mentira. Corrigido com
   `split_por_dia()`.

3. **Buraco de coleta não excluído** contaminava a rotulagem: uma barreira de
   60 s que pula uma lacuna de 338 s mede o preço de outro momento. No 24/11 os
   eventos caem de **118 para 21** quando o buraco sai — a maioria estava na
   retomada pós-bateria.

4. **Números com n minúsculo** tratados como achado: `+20,00` com n=12,
   `+27,50` com n=3, `+6,71` que era 76% drift. Regra: nenhuma célula entra
   em conclusão sem controle do mesmo dia.

5. **Aceitar resultado sem controle de drift** — o erro mais grave. Comprar num
   dia de alta parece edge. O controle aleatório é obrigatório antes de qualquer
   conclusão sobre barreira assimétrica.

---

## O que sobreviveu

- **O fenômeno existe.** O detector identifica agressão sem deslocamento com
  reposição passiva. O α é consistente em venda entre dias.
- **Barras de volume** amostram melhor que relógio (AC ~12× menor).
- **Features convergentes entre modelos distintos**: `book_skew` (dominante nos
  4 modelos), `profundidade_l1`, `ofi_norm_1s`, `vol_absorvido`.
- **`book_skew` é a feature mais informativa** — mas informativa para nada que
  pague o custo.

## O que a v1 não conseguiu

- **Selecionar eventos.** Precisão = taxa base em todos os cortes. O modelo
  aprendeu a dizer "opera sempre".
- **Pagar o custo.** Melhor α de venda: −9 pts em 15 s contra 7,5 de custo.
- **Superar o acaso** em qualquer barreira testada.

---

## Por que a v2 é necessária

As features da v1 olham o **estado** do book (quantos lotes há no topo, qual o
skew). Nenhuma olha a **dinâmica** de reposição:

- `taxa_recomposicao_l1` conta quanto há no topo — não mede **a que velocidade**
  repôs. Absorção com fôlego curto e absorção com reposição contínua parecem
  iguais hoje.
- **`Sweep`** (varredura de vários níveis) separa agressão que atravessou de
  agressão que bateu e voltou.
- **`Exaustão`** é o complemento: fluxo que morreu depois de empurrar.

A hipótese da v2: o evento que paga é aquele em que a **reposição persiste**.
`ReloadRate` L2 mede isso — a taxa, não o estoque.
