# Impacto do bug de mid — mapa completo

**Data:** 20/11/2026 · **Pergunta do Rui:** *"tem noção que isso pode na verdade impactar tudo o que vimos sobre resultado de estratégias?"*

Resposta curta: **parcialmente.** Um componente está afetado, os principais
mecanismos não. Abaixo, o mapa verificado linha por linha.

---

## O bug

```sql
select date_trunc('second', ts) s,
       max(case when lado=2 then preco end) bid,
       min(case when lado=1 then preco end) ask
from book ... group by 1
```

Um segundo tem ~10 snapshots. `date_trunc` junta todos e `max`/`min` pegam, cada
um, o extremo do segundo — de **snapshots diferentes**. Quando o book anda entre
snapshots, o mid sai de pedaços que nunca coexistiram.

**Medido no dia 16/11:**

| métrica | valor |
|---|---|
| segundos com mid errado | **14.305 / 21.118 (67,7%)** |
| erro médio | 2,47 pts |
| desvio-padrão do erro | 3,52 pts |
| erro máximo | 40 pts |

---

## Mapa de impacto

| componente | fonte do mid | status |
|---|---|---|
| **A9** (`roda_a9_dia.py`) | `book` + `date_trunc` + `max/min` | **AFETADO** |
| M1/M2/M3 (`mecanismos.py`) | `tick` (bid e ask na mesma linha) | **ileso** |
| M4 (`mecanismos.py`) | `book` com `group by ts` (snapshot) | **ileso** |
| Volume Profile (`etapa2`) | `tick` | **ilso** |
| Etapa 5 bounce | `tick` | **ilso** |
| Exportação do replay | `book` + `date_trunc` | **corrigido** |
| `bookmap_trade.py` (PNGs) | `book` + `date_trunc` | **afetado, grau menor** |

### Por que M1–M4 estão a salvo

A tabela `tick` guarda **bid e ask na mesma linha**, do mesmo instante:

```sql
select ts, last, bid, ask, volume, lado_inferido from tick ...
```

Não há agregação. E `mecanismos.py` ainda filtra explicitamente:

```python
if ask <= bid:
    continue
```

M4 lê o book mas agrupa por `ts` (**snapshot individual**), não por segundo:

```sql
from book where ... group by ts
```

Bid e ask vêm sempre do mesmo snapshot.

### O grau menor no `bookmap_trade.py`

Ele faz `date_trunc('second')` + `max(volume)`, mas agrupa por `(segundo, preco,
lado)` — então não mistura ask com bid. O defeito é só **superestimar volume** de
um preço que mudou dentro do segundo. Não afeta preço nem sinal.

---

## O que precisa ser refeito

**A9.** É o único resultado de estratégia no caminho afetado.

O que muda com o mid certo:
- o **zigzag** (usa `mid` para achar pernas) — 2,47 pts de ruído médio num
  limiar de filtro pode criar ou apagar pernas
- as **zonas** derivadas do zigzag
- **entrada e saída** de cada trade

O que **não** muda: os custos (spread 5,0, slippage, harness) — esses vêm de
outra fonte.

### O que já dá para afirmar sem rodar

O A9 foi reprovado **nos 5 critérios**, com −938,6 pts em 72 trades e −13,04
pts/op. Um erro de mid de 2,5 pts de média, simétrico, **não** transforma −13,04
em positivo. Não existe cenário em que esse ruído crie +13 pts/op de alpha.

Então: **o veredito "A9 reprovado" sobrevive.** Mas o *número exato* (−938,6) e a
grade alvo×stop precisam ser recalculados antes de irem para qualquer registro.

---

## O que NÃO está em dúvida

| conclusão | por quê |
|---|---|
| M1 significativo e **negativo** | vem de `tick`, sem agregação |
| M2 pior que placebo | idem |
| M3 IC cruza zero | idem |
| M4 encerrado | book por snapshot |
| absorção/exaustão sem evidência | idem |
| delta = bid-ask bounce | Etapa 5 usou `tick` |
| Volume Profile sem ganho | `tick` |

As conclusões da pesquisa **continuam de pé**. O que muda é o número da A9.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"
PYTHONPATH="$PWD/core/python" ~/Projetos/quant-lab/.venv/bin/python \
    research/roda_a9_comparativo.py --dia 16
```

Sai `/tmp/a9_comparativo.json` com os dois estados lado a lado.
