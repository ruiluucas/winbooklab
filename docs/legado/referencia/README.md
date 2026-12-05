# referencia/ — artefatos dos repos que foram arquivados

Esta pasta guarda, com **hash conferido**, os artefatos que davam origem aos
números deste laboratório. Os repos `win-book-lab` e `win-estrategia` foram
arquivados em 19/11/2026 e movidos para `~/Projetos/_arquivo/`; **daqui em
diante só o `winbooklab` é mexido.**

Nada aqui é executado pelo `core`. É **documento de origem**: existe para que
qualquer número publicado possa ser reproduzido, e para que a paridade seja
testável sem depender de um repo que não é mais tocado.

---

## `win-estrategia/` — a especificação validada

É o repo de pesquisa original. Os números de referência do A9 saem daqui:

| sessão | n | total | acerto | script |
|---|---:|---:|---:|---|
| 2026-11-16 | 91 | **+1.595 pts** | 53 % | `scripts/grade_frequencia.py` |
| 2026-11-18 | 48 | **+914 pts** | 54 % | `scripts/grade_frequencia.py` |

- `docs/04-HIPOTESES.md` §A9 — **a definição formal** da estratégia.
- `docs/05-RESULTADOS.md` — os resultados brutos.
- `scripts/grade_frequencia.py` — o script que produziu +1.595 / +914.
- `scripts/paper_a9.py` — paper trader ao vivo pela ponte RPyC. **Nunca envia
  ordem.** Tem `tend = 0` (zigzag literal) e `FATOR_AGRESSAO = 1.2`, ou seja:
  `1.2×` e não `1.5×` — divergência registrada em `docs/HISTORICO-DE-RESULTADOS.md` §1.

> **Atenção:** `paper_a9.py` abre conexão em `port: 5434`. O banco do
> `winbooklab` hoje está em **5435**. Se for rodar, ajuste a porta.

## `win-book-lab/app-lib/estrategia.js` — o gabarito da paridade

O A9 em JavaScript, `tend = 0` (zigzag literal, defeito preservado). É o
arquivo contra o qual `core/tests/test_paridade_js.py` compara o porte Python.

**Este arquivo nunca foi commitado no repo de origem** (`?? app/lib/estrategia.js`).
Esta cópia é a única sobrevivente — o repo arquivado ainda tem o original, mas
ele estava fora do git.

### O que o `test_paridade_js.py` deve apontar

```python
JS = "/home/rui/Projetos/winbooklab/research/referencia/win-book-lab/app-lib/estrategia.js"
```

Hoje ele aponta para `~/Projetos/win-book-lab/app/lib/estrategia.js` — caminho
que existe, mas que pertence a um repo arquivado. A troca é de uma linha e é o
primeiro item a fazer.

---

## O que NÃO foi copiado, e por quê

| origem | motivo |
|---|---|
| `win-book-lab/app/` (resto) | app Electron substituído por `winbooklab/app/`; sem valor de referência |
| `win-book-lab/sql/schema_v2.sql` | schema velho; o canônico é `core/sql/01-schema.sql` |
| `win-book-lab/scripts/*.py` | experimentos soltos, sem resultado publicado |
| `win-estrategia/scripts/__pycache__/` | bytecode |
| `win-estrategia/.git/` | histórico — preservado no repo arquivado |

Os repos originais continuam intactos em `~/Projetos/_arquivo/`. Esta pasta é a
cópia de **trabalho**, não um backup: o backup é o repo.

---

## Régua de origem (para não inventar número)

| número | vem de | arquivo |
|---|---|---|
| +1.595 pts · n=91 (16/11) | referência Python | `win-estrategia/scripts/grade_frequencia.py` |
| +914 pts · n=48 (18/11) | referência Python | idem |
| −0,271 R/op (baseline core) | `research/` deste repo | `research/experimentos/a9-baseline-*.json` |
| 245 vs 339 pernadas | zigzag literal vs corrigido | `docs/HISTORICO-DE-RESULTADOS.md` §1 |

Se um número não estiver nesta lista, ele não foi medido — é inferência.
