# docs/legado — arquivo morto

**Isto não é documentação de código vivo.** É o resultado medido de pesquisas que
já foram encerradas. Nada aqui descreve o sistema como ele é hoje.

## O que tem

| | |
|---|---|
| `.md` | 43 — relatórios de etapa, resultados, hipóteses |
| `.png` | 47 — gráficos e bookmaps de `visual_v3` |
| `.json`/`.txt` | dados e saídas de experimentos |

Origem: `research/` antes da limpeza de 05/12/2026. O **código** de pesquisa que
não era importado por nada foi apagado; só o resultado ficou.

> O `README.md` que veio junto é o original de `research/` — histórico, não este
> aviso.

## Como ler isto

Não leia como estado atual. Os números aqui são **do dia em que foram medidos** e
não foram atualizados — inclusive os que hoje estão sabidamente errados.

Se precisar de um número para decidir algo, **meça de novo**. Esta pasta serve
para saber que um experimento existiu e o que ele concluiu, não para citar valor.

## O que é vivo e ficou fora daqui

- `research/wbl_research/` — pacote importado por 4 testes de `core/tests`
  (`test_e1_custo_real`, `test_e3_stop_por_ciclo`, `test_e4_latencia_livro`,
  `test_e6_holdout`) e pelos 17 arquivos de `research/testes/`.
- `research/*.py` — 9 módulos que `research/testes/` importa de verdade
  (verificado por análise transitiva de imports).

## Contexto das decisões

O porquê de manter estes resultados e do que foi apagado está em
`docs/DECISOES.md`, ADR-0013.
