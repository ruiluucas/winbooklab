# research — harness de pesquisa do A9

Máquina de **rejeitar** estratégias com honestidade estatística.

O objetivo aqui não é achar uma curva bonita. É responder, com os dados que
existem, se há evidência de alpha líquido — e dizer "não há evidência" quando
for o caso. Os oito princípios que governam o código estão em
`docs/estrategia/RESEARCH.md`.

```bash
cd research
WBL_RESEARCH_DSN="postgresql://postgres:senha@127.0.0.1:5435/mercado" \
  ../.venv/bin/python -m wbl_research.relatorio
```

O relatório imprime os números e o veredito, e grava um JSON auditável
(hash do plano, hash dos dados, impressão do ambiente) no diretório que
`--saida` indicar (padrão a definir — o antigo `experimentos/` não existe no disco).

Testes: `cd research && ../.venv/bin/python -m pytest testes -q`

---

## O que cada módulo garante

| módulo | garantia | teste que prova |
|---|---|---|
| `experimento.py` | plano sem critérios de ruína/DD/margem **não instancia**; journal sem método de apagar | `test_experimento.py` |
| `wbl_research/mercado/replay.py` | cursor **sem nenhum** caminho para o futuro; tick vence empate contra book | `test_replay.py` |
| `execucao/simulador.py` | sem fluxo negociado **não executa**; endurecer o perfil nunca melhora o resultado | `test_execucao.py` |
| `avaliacao/montecarlo.py` | bootstrap por blocos; modo "isolado" levanta exceção; agrupamento de perdas sobrevive | `test_montecarlo.py` |
| `avaliacao/portao.py` | 12 dos 14 testes provam **reprovação** | `test_portao.py` |
| `zigzag_incremental.py` | igualdade **exata** com `a9.zigzag`, inclusive com deque deslizante | `test_zigzag_incremental.py` |
| `zonas_incremental.py` | igualdade **exata** com `a9.zonas_de` | `test_zonas_incremental.py` |
| `desvio_incremental.py` | igualdade **exata** com `sessao._desvio` (Welford) | `test_desvio_incremental.py` |
| `estrategias/a9.py` | modo rápido produz **os mesmos trades** do modo lento | `test_a9_equivalencia.py` |

---

## Desempenho: o que foi medido, não estimado

O `SessaoA9._recalcula()` é quadrático no tamanho da janela: a cada novo mid
refaz `zonas_de`, `zigzag` e `_desvio` sobre `mids_dia`, que cresce o dia todo.

| | custo |
|---|---|
| original (dia 18, 28 mil mids) | **165 s** |
| + zigzag e zonas incrementais | 23 s |
| + desvio incremental (Welford) | **4,3 s** |

Ganho de **38x** com os mesmos 14 trades e os mesmos −708,2 pts.

Três armadilhas encontradas no caminho, todas pegas por medição:

1. **`zonas_de` era o maior gargalo**, não o zigzag — 5,9x mais caro.
2. **`list(mids_dia)`** a cada passo reintroduzia o custo O(n) mesmo com os
   caches rápidos. Os caches aceitam o deque direto.
3. **`passo()` chama `_recalcula()` internamente.** Somar um recálculo
   incremental "por fora" deixava o quadrático rodando. A solução é substituir
   o método na instância.

O ponto 3 é o mais instrutivo: eu tinha o cache certo e o resultado continuava
lento, porque o caminho antigo continuava ativo. Sem medir componente a
componente, teria concluído que "otimizar não adianta".

---

## Estado do veredito

> Último veredito do portão: **18/11/2026**. Nada aprovado desde então — ver
> `docs/estrategia/HIPOTESES.md` para o estado de cada hipótese e `docs/estrategia/RESEARCH.md` para a
> ressalva sobre o `t` abaixo ser otimista (contagem por trade, não por sessão).

```
REPROVADO
  [amostra_sessoes]  3 sessões; mínimo 20
  [amostra_trades]   59 operações; mínimo 100
  [expectativa]      -0.2714 R por operação
  [significancia]    t = -1.56 < 2.00
  [montecarlo_amostra] 11 blocos; mínimo 30
```

O A9 **não tem evidência de alpha** nos três dias disponíveis. Note que
ruína, drawdown e margem passaram com folga (P(ruína)=0, DD 0,57%, folga
8,3x): o problema não é risco, é expectativa negativa e amostra pequena.

---

## Limite honesto deste harness

Com **3 sessões** não existe walk-forward (1 treino, 1 validação, 1 teste,
zero repetição). O portão reprova por amostra de propósito: aprovar aqui
seria afirmar uma probabilidade de ruína que os dados não sustentam.

O harness está correto para o que os dados permitem. O que falta não é código
— é dado.
