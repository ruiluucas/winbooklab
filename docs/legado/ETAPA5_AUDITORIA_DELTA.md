# Etapa 5 — Auditoria do sinal de delta

**Data:** 20/11/2026 · **Instrumento:** WIN (WINZ26) · **Sessões:** 16, 17, 18/11
**Natureza:** auditoria metodológica. Holdout fechado. Nenhum threshold otimizado.

---

## VEREDITO ANTECIPADO

**A "reversão" da Etapa 4 é bid-ask bounce, não sinal.**

| medido em | rho (h=20) | leitura |
|---|---|---|
| `last → last` (Etapa 4) | **−0,1563** | "reversão" |
| `mid → mid` (bounce removido) | **+0,0911** | **inversão de sinal** |
| execução real (ask/bid → bid/ask) | **−0,0140** | **nulo** |

**M1 e Etapa 4 nunca se contradisseram.** Os dois mediam a mesma coisa e chamavam
por nomes diferentes. A Etapa 4 ainda por cima mediu no preço errado.

**Não há sinal para congelar.** O que resta depois de remover o bounce é um efeito
de **+1,24 pts** com R² de ~0,8% — 16% do custo otimista de 7,6 pts, e some quando
se usa execução realista.

---

## 1. Reconciliação matemática entre M1 e Etapa 4

### 1.1 A contradição era aparente

**M1** (`research/mecanismos.py`, linha ~141):
```python
rs.append(-r if s[i]["lado"] > 0 else r)   # aposta CONTRA o agressor
```
Resultado negativo em M1 = a aposta contra **perdeu** = o preço **continuou**.

**Etapa 4** correlaciona `delta_sinal` com `ret_{h}` diretamente.
Correlação negativa = delta alto → retorno baixo = **reversão**.

**Os dois descrevem o mesmo número.** M1 produz um valor negativo ao inverter o
sinal; Etapa 4 produz uma correlação negativa sem inverter. Ambos significam
"delta positivo → retorno negativo". **Não é contradição — é vocabulário.**

Reprodução confirmada:

| experimento | n | rho h20 | rho h60 | rho h300 |
|---|---|---|---|---|
| M1 reproduzido | 1.343 | **+0,1102** | +0,0656 | +0,0786 |
| Etapa 4 reproduzido | 6.716 | **−0,1550** | −0,0848 | −0,0402 |

O rho de M1 é **positivo** porque a inversão de sinal está embutida na conta dele.
Por baixo, os dois medem "delta prevê baixa".

### 1.2 Passo a passo — uma variável por vez

Partindo de M1 e trocando uma coisa de cada vez:

| passo | n | rho h20 | rho h60 | rho h300 |
|---|---|---|---|---|
| M1 base | 1.343 | +0,1102 | +0,0656 | +0,0786 |
| + pregão 10–17h | 1.223 | +0,1040 | +0,0849 | +0,0560 |
| + grade de 5 pts | 1.223 | +0,1040 | +0,0849 | +0,0560 |
| + exclui janela 0,5 pt | 1.223 | +0,1040 | +0,0849 | +0,0560 |
| + cooldown bloco60 | 6.716 | +0,0902 | +0,0636 | +0,0237 |
| **+ preço = last (era mid)** | 6.716 | **−0,1550** | **−0,0848** | **−0,0402** |

**`[ACHADO]` A inversão acontece em UM único passo: a troca de mid para last.**

Nenhum outro filtro move o sinal. Pregão, grade, janela 0,5 pt e cooldown mudam
o `n` ou a magnitude — **não mudam o sinal**. A troca de preço de referência
inverte de +0,0902 para −0,1550.

---

## 2. Definição exata do preditor

O preditor que a Etapa 4 usou, escrito sem ambiguidade:

```
delta_est(i)  = +volume_i   se lado_inferido_i = +1   (last == ask)
                −volume_i   se lado_inferido_i = −1   (last == bid)
                 0          se lado_inferido_i =  0   (last no meio)

sinal(i)      = sign(delta_est(i))
t_obs         = tick i
retorno(h)    = last[i+h] − last[i]        ← AQUI ESTÁ O DEFEITO
cooldown      = 60 ticks
filtros       = pregão 10–17h, last % 5 = 0, janela 0,5 pt excluída
```

**`[DEFEITO]` O retorno é medido no `last`, que é o próprio preço que define
o sinal.** Isso é circular: a compra ocorre no ask (preço alto) e o `last`
seguinte tende a voltar ao meio. O "retorno" captura o retorno do last ao centro,
não movimento de mercado.

### 2.1 O mecanismo do bounce

| dia | compra: last − mid | venda: last − mid | delta zero: last − mid |
|---|---|---|---|
| 16/11 | **+3,07** (n=113.151) | **−3,12** (n=102.399) | +0,00 (n=3.249) |
| 17/11 | **+3,75** (n=32.953) | **−3,38** (n=34.499) | +0,00 (n=1.290) |
| 18/11 | **+3,25** (n=58.858) | **−3,29** (n=55.554) | −0,01 (n=1.840) |

Compra no ask fica **+3,2 pts acima do mid**; venda no bid fica **−3,3 abaixo**.
É metade do spread (2,5) mais meio tick. **Toda "reversão" medida no last começa
3,2 pts deslocada contra si mesma.**

---

## 3. O teste definitivo — mesmo conjunto de eventos

Mesmos 6.595 eventos, mudando **só o preço de referência**:

| variante | rho h20 | rho h60 | rho h300 | n |
|---|---|---|---|---|
| T1 `last → last` (Etapa 4) | **−0,1550** | −0,0848 | −0,0402 | 6.716 |
| T2 `mid → mid` | **+0,0902** | +0,0636 | +0,0237 | 6.716 |
| **T3 execução real** (ask→bid / bid→ask) | **−0,0140** | **−0,0186** | −0,0341 | 6.595 |
| T4 `last → mid` (só a entrada no last) | −0,1742 | −0,0914 | −0,0411 | 6.716 |

**`[VEREDITO]`**

- **T2 vs T1:** remover o bounce **inverte o sinal**. O "sinal" da Etapa 4 era o bounce.
- **T3:** quando se paga o spread para entrar e sair — como na vida real — o efeito
  fica em **−0,014**, indistinguível de zero.
- **T4:** confirma que o defeito está na **entrada** (last), não na saída.

---

## 4. O que sobra: `mid → mid`

Depois de remover o bounce, o efeito **muda de direção** e fica fraco:

| h | rho | n |
|---|---|---|
| 20 | **+0,0911** | 6.595 |
| 60 | +0,0643 | 6.595 |
| 300 | +0,0241 | 6.595 |

Correlação **positiva** = delta alto → retorno alto = **continuação**, não reversão.
Ou seja: descontado o bounce, o fluxo agressivo aponta na direção da própria agressão,
coerentemente com o que M1 dizia no começo.

### 4.1 Por sessão

| dia | n | rho h20 | IC95 (bloco 50) | mean(s·r) |
|---|---|---|---|---|
| 16/11 | 3.579 | +0,0820 | [+0,044; +0,115] | +1,00 |
| 17/11 | 1.111 | +0,0604 | **[−0,008; +0,113]** | +1,05 |
| 18/11 | 1.905 | +0,1274 | [+0,078; +0,175] | +1,80 |
| **geral** | 6.595 | **+0,0911** | [+0,064; +0,115] | **+1,24** |

Sinal positivo nos 3 dias, mas **17/11 cruza zero** (n=1.111).

### 4.2 Dependência temporal

| série | lag1 | lag2 | lag3 | n_eff |
|---|---|---|---|---|
| `ret_20` | +0,010 | +0,010 | −0,008 | 6.467 (98%) |
| `ret_60` | +0,015 | +0,022 | +0,009 | 6.396 (97%) |
| **`ret_300`** | **+0,805** | +0,604 | +0,396 | **711 (11%)** |
| `sinal` | +0,026 | +0,000 | +0,003 | — |

**`[ACHADO]` h=300 tem autocorrelação de lag1 = 0,805.** Com cooldown de 60 ticks
e horizonte de 300, as janelas de retorno **se sobrepõem 80%**. O n efetivo é 711,
não 6.595. **Qualquer IC em h=300 calculado como independente está errado por 3×.**

Em h=20 e h=60 a sobreposição é pequena (n_eff 97–98%) — o cooldown de 60 cobre
esses horizontes.

### 4.3 Bootstrap em blocos temporais

| h | bloco | rho | IC95 | veredito |
|---|---|---|---|---|
| 20 | 50 | +0,0911 | [+0,064; +0,115] | não cruza zero |
| 20 | 200 | +0,0911 | [+0,059; +0,115] | não cruza zero |
| 60 | 50 | +0,0643 | [+0,039; +0,088] | não cruza zero |
| 60 | 200 | +0,0643 | [+0,036; +0,089] | não cruza zero |
| **300** | 50 | +0,0241 | **[−0,003; +0,048]** | **cruza zero** |
| **300** | 200 | +0,0241 | **[−0,003; +0,048]** | **cruza zero** |

O efeito em h=20 e h=60 é **estatisticamente distinto de zero** mesmo com
bootstrap em blocos. Mas distinto de zero ≠ grande o bastante.

---

## 5. Distribuição condicional — não é linear

### 5.1 Por intensidade de delta (decis)

| decil | n | vol min | vol max | retorno na direção |
|---|---|---|---|---|
| 5 | 3.791 | 1 | 2 | +1,295 |
| 7 | 1.423 | 2 | 4 | +1,298 |
| 8 | 716 | 4 | 7 | +1,435 |
| 9 | 665 | 7 | 100 | **+0,605** |

**`[FATO]` O efeito NÃO cresce com a intensidade.** Decil 8 (+1,435) é o máximo;
decil 9 (**+0,605**) é **metade**. Negócios grandes não preveem melhor — preveem pior.

**`[LIMITAÇÃO]` O volume do tick é discreto demais para decis úteis:**
57,5% dos ticks têm volume 1, 70,8% têm volume ≤ 2. Os quantis colapsam em ~4 faixas.
Intensidade por volume do tick **não discrimina**.

### 5.2 O efeito é concentrado na cauda

| filtro | n | retorno médio na direção |
|---|---|---|
| todos | 6.595 | **+1,241** |
| sem as 1% maiores | 6.530 | **+0,708** |
| sem as 5% maiores | 6.266 | **−0,516** |
| sem as 10% maiores | 5.936 | **−1,658** |

**`[ACHADO CRÍTICO]` O efeito positivo vem INTEIRO da cauda.** Removendo os 5%
maiores retornos, a média **vira negativa**. O sinal não é um fenômeno difuso —
é punhado de eventos extremos.

Por faixa de |retorno|:
- |ret| ≤ 5 pts (metade): média **+0,144**
- |ret| > 30 pts (5%): média **+9,924**

**O efeito é 8× maior na cauda do que no corpo.** Numa amostra de 3 dias, isso
é indistinguível de sorte em poucos eventos.

### 5.3 Simetria

A covariância por dia decompõe o efeito quase inteiramente em `cov(s, r)`:

| dia | ret bruto | mean(s) | cov(s,r) | termo de viés |
|---|---|---|---|---|
| 16/11 | −0,191 | +0,068 | −2,179 | −0,013 |
| 17/11 | +0,609 | −0,054 | −1,226 | −0,033 |
| 18/11 | −0,163 | +0,006 | −1,532 | −0,001 |

O termo de viés é desprezível — **o efeito não é o mercado do dia**. Mas isso se
refere ao `last` (bounce). No `mid`, o efeito é positivo e menor.

---

## 6. Magnitude efetivamente disponível

O número correto, **no mid**, é **+1,241 pts** em h=20.

| comparação | pts | razão |
|---|---|---|
| efeito disponível (mid, h20) | **+1,24** | — |
| spread (1 cruzamento) | 5,00 | **24,8%** |
| round trip mínimo (2 cruzamentos) | 10,00 | **12,4%** |
| harness otimista declarado | 7,60 | **16,3%** |
| execução realista (T3) | **−0,014** | **≈0** |

**`[VEREDITO]` Mesmo o efeito real (mid) é 12–25% do custo.** E medido em
execução realista, **desaparece**.

Ressalva mantida: **o custo de 7,6 pts é assumido, não medido** — `t_recv_ns` é
100% nulo desde a Etapa 1. Não há latência real neste banco.

---

## 7. Robustez por sessão

| critério | 16/11 | 17/11 | 18/11 | veredito |
|---|---|---|---|---|
| sinal no mid (h20) | +0,082 | +0,060 | +0,127 | positivo nos 3 |
| IC95 cruza zero? | não | **sim** | não | 17/11 frágil |
| n | 3.579 | 1.111 | 1.905 | 17/11 = 17% do total |
| efeito concentrado na cauda? | sim | — | — | não verificado por dia |

**3 pregões não são robustez generalizável.** São descrição de 3 sessões de um
instrumento. O período inclui 2 dias de tendência e 1 de... a caracterizar.

---

## 8. Onde eu errei no caminho

Registro para não se repetir:

1. **Rotulei uma análise do parquet como "mid" quando o parquet guarda `last`.**
   O primeiro cálculo de magnitude (−1,845) era o bounce, não o mid. Corrigido
   para **+1,241**. O gráfico já estava certo; meu texto estava errado.
2. **A declaração inicial de que "M1 e Etapa 4 se contradizem"** era prematura.
   Os dois mediam a mesma direção desde o começo.

---

## 9. Veredito final

### O sinal de "reversão" da Etapa 4: **ARTEFATO METODOLÓGICO**

Duas falhas independentes:

1. **Medir o retorno no `last`** quando o próprio `last` define o sinal →
   bid-ask bounce de ±3,2 pts, que domina completamente.
2. **Descrever como "reversão"** o que M1 já descrevia como "continuação" — a
   contradição era de vocabulário, não de dado.

### O sinal de "continuação" no mid: **INCONCLUSIVO, e provavelmente inútil**

- Direção coerente nos 3 dias, rho +0,091 em h20.
- IC em blocos não cruza zero em h20/h60.
- **Mas:** concentrado na cauda (vira negativo sem os 5% maiores), e não
  sobrevive à execução realista.
- Magnitude +1,24 pts contra custo ≥ 7,6 pts.

### O que fazer

**Não congelar definição nenhuma.** Congelar o `mid→mid` seria congelar um efeito
de 12% do custo que morre em execução real.

**O que vale registrar como negativo, permanentemente:**

| item | status |
|---|---|
| delta prevê reversão (medido no last) | **artefato — bid-ask bounce** |
| delta prevê continuação (medido no mid) | fraco, concentrado na cauda, não sobrevive a custo |
| M1 vs Etapa 4 são contraditórios | **falso** — mesmo sinal, vocabulário diferente |
| intensidade do delta aumenta o efeito | **falso** — decil 9 é metade do decil 8 |

**O que a próxima fase precisaria antes de qualquer coisa:**

1. **Custo medido**, não assumido. `t_recv_ns` nulo impede medir latência.
2. **≥ 10 sessões** — 3 não sustentam nada, como o próprio resultado demonstrou.
3. **Regra permanente:** retorno sempre no **mid**, nunca no `last`, quando o
   `last` participa da definição do sinal. Adicionar ao checklist de auditoria.

---

## 10. Artefatos

| arquivo | conteúdo |
|---|---|
| `research/etapa5_1_reconciliacao.py` | passo a passo M1 → Etapa 4 |
| `research/etapa5_2_bounce.py` | teste T1–T4, magnitude do bounce |
| `research/etapa5_3_estabilidade.py` | autocorrelação, bootstrap em blocos, decis |
| `research/grafico_etapa5.py` | figura |
| `app/etapa5_sintese.png` | gráfico |

```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"
Q=~/Projetos/quant-lab/.venv/bin/python
$Q research/etapa5_1_reconciliacao.py
$Q research/etapa5_2_bounce.py
$Q research/etapa5_3_estabilidade.py
$Q research/grafico_etapa5.py
```
