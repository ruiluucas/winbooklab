# ESTADO REAL — 20/11/2026 (fim de sessão)

Este documento substitui o `RESUMO_WINBOOKLAB.md` em tudo que contradiz.
Escrito depois de uma sessão que encontrou bugs sérios no próprio pipeline.

---

## 1. Correções de dado que mudam o que já foi publicado

| item | antes | agora |
|---|---|---|
| exportação do visualizador | book cruzado em **92%** das colunas | **0%** (snapshot único por segundo) |
| preço das setas de trade | vinha do `a9h2.json` (mid bugado) | **reancorado no mid real** do book |
| `dur` dos trades no A9 | relógio da parede (0-2 s) | **bugado, não confiável** |
| A9 registrado (−938,6 pts) | tratado como resultado | **NÃO REPRODUZÍVEL** |

### O A9 não reproduz

| fonte | trades | pts | alvo/stop |
|---|---|---|---|
| `a9h2.json` (registro) | 29 | −172,7 | ~63 |
| `roda_a9_dia.py` **hoje** | 21 | **+621,0** | 118/75 |

Três diferenças: janela (registro opera 10:11–16:20; código atual corta em 13:22),
parâmetros (alvo 118 vs 63), volume de trades. **O `+621` não é melhoria** — é
meio dia com alvo maior.

**Regra:** não citar −938,6 em nenhum registro até regenerar com código que rode.

---

## 2. O que está ileso

Os mecanismos da pesquisa vêm de `tick` (bid e ask na mesma linha) ou de `book`
com `group by ts` (snapshot individual). **Nenhum passou pelo bug de agregação.**

| conclusão | status |
|---|---|
| M1 reversão de delta | ileso — significativamente **negativo** |
| M2 absorção POC/HVN | ileso — pior que placebo |
| M3 continuação de fluxo | ileso — instável |
| M4 reposição de book | ileso — encerrado |
| delta = bid-ask bounce (Etapa 5) | ileso |
| Volume Profile sem ganho | ileso |

---

## 3. A estratégia A9: diagnóstico

**Compra no topo.** Medido nos 49 trades reancorados:

| | posição no range dos 60 s anteriores | mediana |
|---|---|---|
| compras (n=33) | **86%** | **97%** |
| vendas (n=16) | 93% | 95% |

Metade das compras entra no **máximo** dos últimos 60 segundos. Isso não é leitura
de fluxo — é perseguição de preço com atraso.

Casos que o Rui apontou, verificados:
- **#1 de 18/11**: preço subiu **+201 pts em 30 s** com **1,23×** a mediana de
  agressão. Subida sem participação.
- Pico de agressão **4,7×** em 10:31:11; A9 comprou em 10:31:14 com **1,5×** —
  depois do fluxo morrer.
- **#29 de 16/11**: MFE de **+78 pts**, alvo em 118, não saiu.
- **#27 e #29**: entradas a 2,1 pts uma da outra.

---

## 4. Tentativas desta sessão (todas registradas)

| etapa | hipótese | resultado |
|---|---|---|
| 7 | stop por velocidade de invalidação | −703 → −128 pts (**−82%**), mas segue negativo e inverte 17/11 |
| 8 | filtro de book na entrada | "parede do lado oposto" **não separa** (+0,4 nos dois lados) |
| 9 | agressão relativa à mediana do horário | **venda** prevê queda (+6,71 bruto, K=3×, n=105); **compra não prevê alta** → assimetria. Bruto +6,71 vs custo 7,6 |
| 10 | H3 subida sem participação / H4 chegou no pico | **sanidade falhou nos 3** — D_MIN congelado em 50 pts, movimentos reais 12–23 |
| 11 | vizinhos em 22 features, 36.601 s | 8 de 8 casos: **~5 vizinhos** (pedido 200) |

### Bug corrigido no caminho
`etapa11` v1: `pico_c` recalculava a janela atual em vez de andar para trás.
Nenhum resultado da v1 é válido. Corrigido em `etapa11b`.

---

## 5. O que sobra de sinal (não é evidência)

1. **Assimetria venda/compra** (etapa 9): agressão de venda acima da mediana
   prevê queda de forma consistente; compra não prevê alta. Coerente com
   "assimetria de ~2–4 pts contra custo".

2. **Dois casos com n=4** (etapa 11): os que acertaram tinham `inc20`, `pos5` e
   `razao_pico` **opostos** ao caso que errou. Anedota.

3. **Stop por velocidade** reduz perda em 82%, com mínimo largo entre 15 e 25 —
   curva suave, não pico isolado. Continua negativo.

---

## 6. O gargalo real

**Não é método. É variedade de dado.**

| temos | falta |
|---|---|
| 36.601 segundos | **3 dias consecutivos** |
| 12,4 h | vários regimes |
| 22 features | ≥200 eventos por célula |

36 mil segundos de três dias seguidos do WIN é **um regime**. Mais segundos dos
mesmos três dias não resolve. Rede neural com 59 exemplos e 3 dias decora e não
generaliza — o LSTM já foi refutado por isso.

**Meta:** 28 h em ≥6 dias válidos, blocos ≥10 min com **tick e book**.

---

## 7. Artefatos

| o quê | onde |
|---|---|
| visualizador interativo | `app/` (modo Replay) — zoom, pan, trades, VP |
| exportador | `research/exporta_replay.py` |
| impacto do bug de mid | `research/IMPACTO_BUG_MID.md` |
| A9 não reproduz | `research/A9_NAO_REPRODUZ.md` |
| stop por velocidade | `research/ETAPA7_STOP_VELOCIDADE.md` |
| vizinhos / 22 features | `research/ETAPA11_VIZINHOS.md` |
| pré-registro etapa 10 | `research/hipoteses_etapa10.md` |

Rodar gráficos sempre com `env -u PYTHONPATH` e o venv do quant-lab.
