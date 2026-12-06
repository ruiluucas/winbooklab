# RESEARCH — protocolo de pesquisa do winbooklab

> O objetivo é **gerar alpha líquido**, não métricas bonitas. Este documento
> fixa as regras que o `research/` obedece e que o `core/` não pode violar.

---

## Os oito princípios (invioláveis)

| # | princípio | onde é garantido |
|---|---|---|
| 1 | **Profitability first** — lucro líquido executável, nunca bruto | `execucao/simulador.py` cobra custo nos dois lados; `portao.py` olha R, não win rate |
| 2 | **Robustness over optimization** — região, não pico | `experimento.py` sonda por distribuição; `max_combinacoes` declarado |
| 3 | **Survival before scale** — ruína/DD/margem obrigatórios | `experimento.py::_exige_risco_declarado` (plano sem eles não instancia) |
| 4 | **No lookahead** — nenhuma informação futura | `mercado/replay.py`: cursor sem acesso ao futuro, testado por `hasattr` |
| 5 | **Realistic execution** — limitações reais do WINFUT | `execucao/simulador.py`: latência, fila, parcial; "o preço tocou" rejeitado |
| 6 | **Statistical evidence** — não basear em lucro/win rate/PF | `portao.py`: t, deflação, amostra mínima |
| 7 | **Incremental alpha** — cada componente prova contribuição | `portao.py` exige `resultado_vs_baseline` |
| 8 | **Reproducibility** — versionado e auditável | hash de plano + hash de dados + impressão do ambiente + journal |

---

## O que impede "otimizar até a curva ficar bonita"

Um otimizador livre **sempre** acha um pico — não é falta de poder
computacional, é a natureza da busca. O que segura é o **pré-registro**:

1. **Critérios selados.** `PlanoDeExperimento` exige ruína, drawdown e margem
   na construção. Não há `--limite-ruina` de linha de comando para afrouxar.
   O hash do plano entra no relatório: mudar o portão invalida a comparação.
2. **Journal sem apagar.** `Journal` não tem `remover()`/`limpar()` — testado
   por `assert not hasattr`. O denominador da deflação inclui as tentativas
   que deram errado, que é justamente o que se esconde.
3. **Deflação pelo total.** `limiar_deflacionado()` sobe com o número de
   tentativas. Buscar 10.000 combinações exige t > 4,3; t=3.0 que "passava"
   com uma tentativa morre aqui.
4. **Amostra mínima dura.** 20 sessões e 100 trades. Abaixo disso **reprova**,
   mesmo com lucro grande — lucro grande em amostra pequena é o ruído que o
   protocolo existe para impedir.

---

## Calibragem do WINFUT (pessimista de propósito)

| premissa | padrão | por quê |
|---|---|---|
| latência observação → ordem | 50 ms | replay a 10 Hz de book + decisão |
| fração do fluxo disponível | 25 % | você não é o primeiro da fila |
| custo transacional por lado | **2,53 pts** | `(EMOL + CORRETAGEM) / 2` — **não** é constante livre |
| spread | **5,00 pts** | já embutido no preço de cruzamento: compra no ASK, vende no BID |
| slippage adicional | **0,00 pts** | `SLIPPAGE_PTS` não medido; cenário pessimista explícito = 2,5/lado |
| **round trip** | **10,06 pts** | spread 5,00 + taxas 2 × 2,53 |
| volume do ponto | R$ 0,20 | contrato do WIN |
| margem | R$ 12.000 | ordem de grandeza |

**Decomposição corrigida em 06/12/2026 (achado E2).** Até então esta tabela
trazia `slippage 2,5 pts` e fechava com `(2,53 + 2,50) × 2 = 10,06` — total
certo, composição **errada**: o `slippage_pts` default é **0,0**, e o spread
de 5,00 não aparecia como parcela. A conta fechava por coincidência numérica.

O E2 mostrou que o `slippage_pts = 2,5` de então duplicava o spread: o
`executa_mercado` já cruza ASK/BID, e somar o spread de novo no slippage
cobrava os 5 pts duas vezes — round trip medido **15,06** contra os 10,06
declarados. O valor 2,5 sobrevive só como cenário de **estresse explícito**
(`PerfilDeExecucao(slippage_pts=2.5)`), nunca como default.

**Corrigido em 05/12/2026.** Antes disso a tabela dizia `custo por lado 0,15`
e `slippage 0,5` — **1,3 pts de round trip**. O erro era **a favor da
estratégia**: custo menor faz resultado ruim parecer bom. Histórico no
`HISTORICO §B`.

`PerfilDeExecucao(estresse=0.8)` **levanta exceção**: afrouxar a premissa é
overfitting de execução. Só se ajusta para pior.

---

## Estado atual

> **Último veredito do portão: 18/11/2026 — REPROVADO.** Não houve estratégia
> aprovada desde então (`HIPOTESES.md` tem o estado de cada hipótese).

3 sessões, 59 trades, −0,2714 R/operação.

```
[amostra_sessoes]  3 sessões; mínimo 20
[amostra_trades]   59 operações; mínimo 100
[expectativa]      -0.2714 R por operação
[significancia]    t = -1.56 < 2.00
[montecarlo_amostra] 11 blocos; mínimo 30
```

**RESSALVA ESTATÍSTICA (05/12/2026): esse `t` é otimista.** `portao._t_estatistica`
recebe `ev.n_trades` (59) e trata cada operação como observação independente. Não
são: `n_sessoes` está na mesma `Evidencia` e não entra no cálculo. Com rho(60 s)
≈ 0,989 e 4 clusters de dia, o `t` agrupado por sessão cai para a ordem de
**−0,41**, não −1,56. O veredito **não muda** (reprova por amostra de qualquer
forma), mas a estatística está inflada a favor — corrigir isso é P1 no roadmap.

Ruína, drawdown e folga de margem **passam com folga** (P=0 %, DD 0,57 %,
8,3x). O problema não é risco — é ausência de evidência.

---

## O que falta (e não é código)

Com **3 sessões** não existe walk-forward: sobra treino, validação e teste com
zero repetição. O harness está correto para o que os dados permitem; o que
falta é **dado**. Coletar mais sessões é pré-requisito de qualquer conclusão
estatística — não uma otimização posterior.

Ordem sugerida quando houver mais dados:

1. walk-forward com janelas rolantes (treino → validação → teste intocado)
2. ablação das três features de microestrutura (absorção, exaustão, volume
   por preço normalizado por horário) contra esta baseline
3. só então: busca em espaço de parâmetros, com o journal contando tudo
