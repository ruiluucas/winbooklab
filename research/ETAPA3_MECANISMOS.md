# Etapa 3 — Investigação dos mecanismos (fase descritiva)

**Data:** 20/11/2026 · **Instrumento:** WIN (WINZ26) · **Dias:** 17 e 18/11/2026
**Natureza:** **descritiva**. Nenhum mecanismo foi aprovado. Nenhum threshold escolhido por resultado.

---

## 0. As três salvaguardas pedidas

### 0.1 Semântica do volume — **validada por evidência independente**

Você estava certo: `volume >= 1` não prova nada. Fui atrás da cadeia e de um teste cruzado.

**Origem no código:** `core/python/winbookcore/adaptadores/mt5.py:98`
```python
volume=float(getattr(t, "volume_real", 0.0))
```
O campo gravado é `volume_real` do MT5 — volume **real executado**, não o `volume`
(mínimo teórico).

**Teste cruzado contra o book** (independente do coletor):

| evidência | resultado | o que prova |
|---|---|---|
| valores distintos de volume | **108** | lote fixo daria 1–2 |
| CV do volume | **1,59 · 1,61 · 1,66** | lote fixo daria ~0 |
| faixa | 1 a 673 | tamanho de negócio real |
| negócio excede a liquidez do topo | 1,2% dos ticks | varredura de níveis, comportamento de negócio real |
| razão vol/liquidez no topo | p50 = 0,02 | negócio grande consome fração do que existe |

**`[VEREDITO]` O volume é negociado.** Não é lote teórico, não é atualização de book.
Há 100% de tick de negócio — não existe tick de cotação neste feed.

### 0.2 Agressão é ESTIMADA — circularidade declarada

**`[RETRATAÇÃO DA ETAPA 1]`** Eu escrevi "inferência perfeita, zero contradição — 100%".
Isso era **tautológico**. O lado é gerado pela regra:

```python
last == ask -> +1 ; last == bid -> -1 ; outro -> 0
```

Comparar `lado_inferido` com "last está no ask" é comparar a regra com ela mesma.

**`[O QUE A REGRA NÃO PROVA]`** Assume que todo negócio no ask é comprador. Isso é
Lee-Ready simplificado e **erra** em:
- negócios grandes que varrem vários níveis (o last pode ficar no meio);
- ordens ocultas e icebergs;
- leilões e cruzamentos.

**`[CLASSIFICAÇÃO CORRETA]`** Agressão **ESTIMADA**. Nunca "medida".
Nos relatórios: "delta estimado", "agressão estimada".

### 0.3 Os 128 ticks fora da grade — preservados e excluídos

**`[DIAGNÓSTICO CORRIGIDO]`** Não são 128 ticks pontuais. É a **janela inteira**:

| | valor |
|---|---|
| janela | 18/11 **14:45:03 → 14:46:10** (67,2 s) |
| linhas na janela | 169 |
| **bid com meio ponto** | **169 (100%)** |
| **ask com meio ponto** | **169 (100%)** |
| last com meio ponto | 117 (69%) |
| last fora da grade de 5 | 128 |

O feed reportou em **resolução de 0,5 ponto** por ~67 s. Os 128 são consequência.

**Tratamento:** `last % 5 = 0` exclui os 128 da análise; a **janela inteira** é
descartada no motor de eventos. CSV: `research/anomalias_20261120.csv`.
Impacto: 0,029% dos ticks, 0,10% do volume. Desprezível para o perfil,
**não** desprezível se o evento for intraday naquele horário.

---

## 1. Desenho

### Referências (aprovadas)

- **POC e HVN** — referências principais.
- **LVN** — investigado para deslocamento acelerado.
- **VAH/VAL** — apenas contexto, nunca zona operacional presumida.
- **Referências históricas:** perfil de **D−1 congelado**. Nunca o perfil do próprio dia.

| dia | referência usada | POC | HVN | LVN | VA |
|---|---|---|---|---|---|
| 17/11 | 16/11 | 171.040 | 8 | 22 | 170.300–172.065 |
| 18/11 | 17/11 | 171.100 | 10 | 15 | 170.390–172.045 |

16/11 não entra: não tem D−1. **Sobram 2 dias.**

### Instante de observação `t_obs`

| mecanismo | `t_obs` | o que NÃO entra |
|---|---|---|
| **absorção** | tick `i` | retorno futuro |
| **exaustão** | tick `i`, após comparar 2 janelas | retorno futuro |
| **rompimento** | tick `i`, com preço `i-1` e `i` | confirmação posterior |
| **rejeicao** | tick `i` (o retorno) | toque futuro |

Todas as features (volume, delta, eficiência, distâncias) usam **apenas**
`ticks[0..i]`. Retorno é medido depois, e **nunca** alimenta a classificação.

### Critérios — em percentil da distribuição do próprio dia

Não são "thresholds vencedores": são quantis declarados e únicos.

| mecanismo | regra |
|---|---|
| **absorção** | em POC/HVN **e** `\|delta\| ≥ p95` **e** `eff ≤ p40` **e** `vol ≥ p75` |
| **exaustão** | `eff ≤ 30% da anterior` **e** `vol ≥ p75` nas duas janelas **e** `movimento ≥ 30 pts` |
| **rompimento** | cruza HVN/LVN **e** `\|delta\| ≥ p90` |
| **rejeição** | toca ref **e** avança **e** volta **e** delta oposto ao avanço |

Cooldown de **60 ticks** dentro do mesmo mecanismo (aplicado — na v1 eu só declarei).

**Por que absorção ≠ exaustão:** absorção exige **referência** e **delta alto**;
exaustão **não** exige referência e mede **queda de eficiência**. Uma é sobre onde;
a outra, sobre como o movimento perde força.

---

## 2. Frequência

| mecanismo | 17/11 | 18/11 | total |
|---|---|---|---|
| absorção | 8 | 15 | **23** |
| exaustão | 221 | 329 | 550 |
| rompimento | 63 | 37 | 100 |
| rejeição | 66 | 147 | 213 |
| controle | 68.731 | 116.241 | 184.972 |

**`[LIMITAÇÃO DURA]`** Absorção com **n=23** não permite nada além de descrição.
A cauda conjunta (em ref ∧ p95 ∧ p40 ∧ p75) é estreita por construção: só 4–5%
dos instantes estão em POC/HVN, e três filtros de cauda multiplicam.

---

## 3. Resultados descritivos

**Comparação válida é evento − controle do MESMO dia.** Comparar contra zero
mistura o mecanismo com a tendência da sessão.

### O controle carrega a tendência do dia

| dia | ret20 | ret60 | ret300 | leitura |
|---|---|---|---|---|
| 17/11 | +0,58 | **+1,73** | **+8,88** | mercado subiu |
| 18/11 | −0,40 | **−1,18** | **−5,94** | mercado caiu |

### Excesso sobre o controle do dia

| mecanismo | h | 17/11 | 18/11 | **sinal consistente?** |
|---|---|---|---|---|
| **absorção** | 20 | −2,46 | −5,93 | **SIM** |
| | 60 | −6,11 | −9,82 | **SIM** |
| | 300 | −15,13 | −14,39 | **SIM** |
| **exaustão** | 20 | +0,62 | −1,96 | **NÃO** |
| | 60 | +0,24 | −3,09 | **NÃO** |
| | 300 | +7,98 | −3,78 | **NÃO** |
| **rompimento** | 20 | −3,60 | −5,28 | **SIM** |
| | 60 | −5,14 | −13,68 | **SIM** |
| | 300 | +0,49 | −21,49 | **NÃO** |
| **rejeição** | 20 | +0,94 | +0,06 | **SIM** |
| | 60 | +2,59 | −2,90 | **NÃO** |
| | 300 | +6,80 | −3,62 | **NÃO** |

### O que isso diz, e o que não diz

**Absorção** e **rompimento** têm sinal **consistente nos 2 dias** e nos 2 horizontes
curtos. Ambos **negativos** — o preço vai **contra** a leitura ingênua:
- na absorção (agressão forte sem deslocamento em POC/HVN), o preço **continua**
  na direção da agressão ou além;
- no rompimento, o preço **volta** depois de cruzar.

Isso é a **mesma direção** do achado do documento anterior: fluxo agressivo
prevê continuação, não reversão.

**Exaustão**, com n=550, tem sinal **trocado** entre os dias. É o mecanismo mais
numeroso e o menos estável. Não sustenta nada.

**Rejeição** inverte entre 20 e 60 ticks. Instável.

### Magnitude contra custo

Nenhum dos números chega perto do custo. Custo otimista medido anteriormente:
**7,6 pts/round trip**. O maior excesso absoluto é rompimento em 18/11 h60:
**−13,68 pts** — mas **negativo**, e num único dia.

**Nada aqui é operável.** Nem na direção que apareceu.

---

## 4. A pergunta central: o Volume Profile acrescenta?

### Desenho

Dentro do **controle**, separar instantes em POC/HVN dos que estão fora, e comparar
o retorno com o **mesmo sinal de delta**.

### 17/11

| grupo | n | ret60 médio |
|---|---|---|
| em POC/HVN, delta > 0 | 1.322 | **+4,82** |
| em POC/HVN, delta < 0 | 1.407 | **+1,84** |
| fora de ref, delta > 0 | 30.511 | +2,76 |
| fora de ref, delta < 0 | 34.657 | +0,67 |

### 18/11

| grupo | n | ret60 médio |
|---|---|---|
| em POC/HVN, delta > 0 | 3.013 | **+0,14** |
| em POC/HVN, delta < 0 | 3.123 | **−7,37** |
| fora de ref, delta > 0 | 58.356 | −0,76 |
| fora de ref, delta < 0 | 50.329 | −1,37 |

### Leitura

**O sinal do delta é o que carrega a informação, não o contexto.** Em ambos os dias:

- delta > 0 prevê retorno **maior** que delta < 0 — dentro **e** fora das referências;
- dentro da referência o espalhamento (diferença entre delta+ e delta−) é
  **maior**: 2,98 pts em 17/11 (4,82−1,84) e 7,51 pts em 18/11 (0,14−(−7,37));
- fora da referência: 2,09 pts e 0,62 pts.

**`[OBSERVAÇÃO]`** O contexto **amplifica** o efeito do delta — 7,51 vs 0,62 no
18/11 é 12×. Mas:

**`[POR QUE ISSO NÃO É AINDA UM ACHADO]`**
1. São **2 dias**. Um dia de cada sinal de tendência.
2. Esse teste **não usa `t_obs`** igual aos mecanismos — é o controle inteiro,
   sem cooldown. Os n são grandes mas sobrepostos.
3. Não passou por nenhum controle de volatilidade, horário ou spread — que você
   pediu explicitamente.
4. A "amplificação" pode ser só o dia 18/11 tendo mais volume nas referências.

**`[VEREDITO]`** Há uma **pista** de ganho incremental do contexto de volume.
Não é achado. Precisa de: mais dias, controle pareado por volatilidade/hora/spread,
e cooldown. **Sem holdout.**

---

## 5. O que NÃO foi feito

- **Profundidade do book e alteração de liquidez passiva** não entraram nos eventos.
  O motor v2 não carregou o book (só o v1 tentou, e não foi usado na análise).
- **OFI, queue imbalance** (Etapa 4) não foram calculados. `book_delta_v2` está
  identificado como fonte (1,95 M eventos com `vol_antes`/`vol_agora`/`delta`).
- **Custos** não foram aplicados — não há estratégia, então não há round trip a custear.
- **Controle por volatilidade/horário/spread** não foi implementado.
- **Nenhum holdout foi aberto.**

---

## 6. Pré-registro recomendado para a próxima fase

**Não recomendo pré-registrar exaustão nem rejeição.** Exaustão tem 550 eventos e
sinal trocado entre dias; rejeição inverte entre horizontes. Ambas precisam de
redefinição antes de qualquer pré-registro.

### Candidatos a pré-registro (2)

**P1 — Absorção em referência (continuação, não reversão)**
- Hipótese: agressão ≥ p95 em POC/HVN com eficiência ≤ p40 → preço **continua**
  na direção da agressão em h=60.
- Direção esperada: **a favor** do delta estimado.
- n atual: 23 (2 dias). **Insuficiente.** Meta: ≥ 60 eventos em ≥ 5 dias.
- Controle: instantes em POC/HVN sem os filtros de agressão/eficiência.
- Por que merece: sinal consistente nos 2 dias e nos 2 horizontes, e coerente
  com o achado anterior (fluxo prevê continuação).

**P2 — Rompimento de HVN/LVN com reverão**
- Hipótese: cruzar HVN/LVN com `|delta| ≥ p90` tende a **voltar** ao nível em h=20–60.
- Direção esperada: **contra** o rompimento.
- n atual: 100 (2 dias). Meta: ≥ 50/dia em ≥ 5 dias.
- Controle: toques no nível **sem** cruzar, e cruzes **sem** delta p90.
- Por que merece: sinal consistente nos 2 dias, magnitude maior que absorção.

### O que qualquer um dos dois ainda precisa provar
1. Sobreviver ao custo de **7,6 pts** no cenário otimista.
2. Manter sinal em **≥ 5 dias** com dias de tendência de ambos os sinais.
3. Bater controle pareado por **volatilidade, horário e spread**.
4. Não depender de um único dia.

**Nenhum dos dois está perto disso.** Com 2 dias, ambos são hipótese, não achado.

---

## 7. Artefatos

| arquivo | conteúdo |
|---|---|
| `research/etapa3_0_validacao_volume.py` | validação cruzada do volume |
| `research/etapa3_relatorio_anomalias.py` | relatório da janela 0,5 pt |
| `research/anomalias_20261120.csv` | os 128 ticks, linha a linha |
| `research/etapa3_mecanismos_v2.py` | motor de eventos (critérios em percentil) |
| `research/etapa3_analise.py` | descritivo evento vs controle |
| `/tmp/etapa3_v2.json` | eventos + controle (107 MB) |
| `research/etapa3_mecanismos.py` | **v1 — descartada**, mantida como registro do erro |

### Como reproduzir
```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"

./.venv/bin/python research/etapa3_relatorio_anomalias.py
~/Projetos/quant-lab/.venv/bin/python research/etapa3_0_validacao_volume.py
./.venv/bin/python research/etapa3_mecanismos_v2.py
~/Projetos/quant-lab/.venv/bin/python research/etapa3_analise.py
```
