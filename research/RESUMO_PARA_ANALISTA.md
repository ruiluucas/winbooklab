# WIN Book Lab — Estado da Pesquisa de Microestrutura

**Data:** 20/11/2026 · **Instrumento:** WIN (mini-índice B3) · **Autor da coleta:** Rui
**Objetivo:** encontrar estratégia intraday de tape reading com alpha líquido defensável.
**Status atual:** nenhum dos 4 mecanismos testados sobreviveu ao custo. Coletor corrigido, aguardando ampliação de amostra.

---

## 1. O problema em uma linha

Testei todas as hipóteses de microestrutura que a literatura e a intuição de tape sugerem.
Todas morreram — três por magnitude insuficiente, uma por significância **negativa**.
A amostra tem **13,3 h em 4 dias**, o que é pouco para qualquer conclusão definitiva.
O gargalo real hoje é **coleta de dados**, não pesquisa.

---

## 2. Dados: o que existe e o que não existe

### Infraestrutura
- Coletor Python → TimescaleDB → app Electron/React de visualização.
- MT5 via Wine + ponte RPyC na porta 18812.
- Book de 5 níveis por lado + fita de negócios com agressor inferido.

### Volume coletado

| tabela | linhas | observação |
|---|---|---|
| `book` | 3.320.435 | 4 dias, snapshots |
| `tick` | 443.758 | 4 dias, fita |
| `book_seg` / `trade` / `zona` | **0** | nunca populados |

### Cobertura — o problema central

| dia | cobertura do pregão | book/hora |
|---|---|---|
| 16/11 | 85% | contínuo |
| 17/11 | 27% | contínuo |
| 18/11 | 44% | contínuo |
| 19/11 | **8%** | 09:00 = 100; **10h–15h = ZERO**; 15:00 = 1.920; 17:00 = 17.130 |

**19/11:** todos os 13 trades caíram entre 16:55 e 19:30 — **after-market**.
Com filtro de bloco válido sobram 2 trades e −3 pts.

### Critério de elegibilidade (definido pelo Rui, não pelo analista)
- Usar **blocos contínuos de captura ≥ 10 min**.
- Descartar blocos menores.
- Evento precisa estar **inteiro** dentro de um bloco válido.
- Janela 10h–17h.
- Ausência de dado exclui; lacuna de preço não.
- **Não** existe critério de "90% de cobertura" — foi erro meu ter inventado.

### Resultado com o filtro de blocos ≥10 min

| dia | horas | trades | pts | pts/op |
|---|---|---|---|---|
| 16/11 | 5,9 | 29 | −173 | −5,96 |
| 17/11 | 2,7 | 7 | **+141** | **+20,13** |
| 18/11 | 2,9 | 13 | −487 | −37,45 |
| 19/11 | 2,6 | 2 | −3 | −1,30 |
| **total** | **14,1** | **51** | **−521** | **−10,22** |

`[RESSALVA]` 17/11 positivo com 7 trades é ruído. Não passa por bootstrap.

---

## 3. Custos — a régua que mata tudo

| componente | valor |
|---|---|
| spread medido | **5,0 pts** |
| spread 1 tick em | 97,1% do tempo |
| custo/round trip **otimista** | **7,6 pts** |
| custo/round trip **realista** | **12,6 pts** |
| custo/round trip **pessimista** | **22,6 pts** |

`[FATO]` O harness A9 já embute latência de 50 ms + 0,15 pts/lado + 0,5 slippage.
`[RETRATAÇÃO]` Eu havia somado spread (5,0) e slippage (2,5) — **dupla contagem**.
Ida-e-volta custa ~5 pts, não 7,5.

**Consequência:** qualquer mecanismo com magnitude bruta < 7,6 pts **não tem chance operacional**,
independentemente de significância estatística.

---

## 4. Estratégia A9 — reprovada

Estratégia anterior: zigzag + zonas de volume + agressão. Foi a base de tudo.

| métrica | valor |
|---|---|
| trades (harness com custo) | 72 |
| resultado | **−938,6 pts** |
| por operação | **−13,04 pts** |
| baseline original (18/11, 59 trades) | −0,271 R/op, t = −1,56 |
| veredito | **REPROVADO nos 5 critérios** |

### Erro de método que cometi
`SessaoA9` sem custo devolveu **+902 pts em 41 trades**.
Não era bug — o harness aplica custos. Sem custo, qualquer estratégia parece lucrativa.

### Grade alvo × stop
Melhor célula: **90/50 = +4,10 pts/op** — na borda da grade, IC cruzando zero.
`[DEFEITO]` MAE médio dos stops = 72,7 vs risco configurado 67,0. O `mae_pts` é medido até
o **fechamento real**, não até o stop — isso **favorece stops apertados artificialmente**.
Mesmo assim, stop 75 e 90 são negativos em todas as 6 linhas.

### Parciais (MFE dos stops)
`[FATO]` **55%** dos trades que morreram no stop chegaram a **+20 pts a favor** antes.
Isso justifica investigar parcial — mas o simulador de parcial **ainda não foi escrito**.

---

## 5. Os 4 mecanismos — todos refutados

Definições congeladas em 20/11 **antes de ver retorno**. Horizonte primário declarado: 60 ticks.
Bootstrap por dia (8.000 reamostragens, RNG 42). Holm para 12 comparações.

### Tabela consolidada

| mecanismo | bruto 60t | veredito | motivo |
|---|---|---|---|
| **M1** fade de agressão | **−3,61** | significativo e **negativo** | Holm passa, sinal invertido |
| **M2** absorção | −0,75 | **pior que placebo** (−4,38 dif) | preço continua, não reverte |
| **M3** continuação de fluxo | +0,58 | IC cruza zero | instável: +2,41 / −1,18 entre dias |
| **M4** reposição do book | −1,24 | **inversão de sinal** | +3,79 → −8,50 → +2,89 em 300t |

### Holm sobre as 12 comparações

| mec | H | média | IC95 | p | Holm | passa |
|---|---|---|---|---|---|---|
| M1 | 20 | −2,06 | [−3,59; −1,25] | 0,000 | 0,0056 | **SIM** |
| M1 | 300 | −4,61 | [−7,99; −1,24] | 0,000 | 0,0063 | **SIM** |
| M1 | 60 | −3,61 | [−7,11; −0,11] | 0,004 | 0,0071 | **SIM** |
| M2 | 60 | −0,75 | [−2,21; +0,45] | 0,133 | 0,0083 | não |
| M3 | 60 | +0,58 | [−0,71; +1,91] | 0,159 | 0,0100 | não |

`[RESSALVA CRÍTICA]` **M1 não é "robusto" só porque passou no Holm.**
Com 4 dias-cluster, o IC por dia continua enorme: M1 60t tem IC [−7,11; −0,11] — encosta em zero.
Bootstrap com 4 clusters é insuficiente para inferência forte.

### Líquido nos 3 cenários — todos negativos

| mec | bruto | otimista | realista | pessimista |
|---|---|---|---|---|
| M1 h60 | −3,61 | −11,21 | −16,21 | −26,21 |
| M2 h60 | −0,75 | −8,35 | −13,35 | −23,35 |
| M3 h60 | +0,58 | −7,02 | −12,02 | −22,02 |
| M4 h60 | −1,24 | −8,84 | −13,84 | −23,84 |

### O achado que sobra
`[INFERÊNCIA]` M1 significativamente **negativo** + M2 **pior que placebo** apontam na **mesma direção**:
**o fluxo agressivo prevê continuação, não reversão.**

Isso não é estratégia — é assimetria de ~2–4 pts contra custo de 7,6 a 22,6. **Não operável.**

---

## 6. M4 em detalhe (o último a cair)

### Definições congeladas
- **Consumo:** volume do nível 1 cai a ≤30% do snapshot anterior, **com mesmo preço**.
- **Reposição:** volume volta a ≥50% do original em ≤200 ms.
- **Instante observável:** `T_obs` = ts do snapshot **que mostra a reposição** — nunca o do consumo.
- Não é iceberg. É reposição aparente, sem identificação de ordens.

### O ponto crítico que evita look-ahead
A reposição só existe no dado quando o snapshot que a revela chega.
Medir a partir do consumo incluiria o período da própria reposição no retorno — **look-ahead puro**.
**Preço pago:** perdemos os primeiros ~200 ms do movimento.

### Elegibilidade
| dia | intervalo mediano entre snapshots | status |
|---|---|---|
| 16/11 | 0,100 s | elegível |
| 17/11 | 0,104 s | elegível |
| 18/11 | 0,105 s | elegível |
| 19/11 | **2,102 s** | **excluído** — não resolve 200 ms |

### Resultado
| dia | 20t | 60t | 300t | placebo 60t |
|---|---|---|---|---|
| 16/11 | +0,34 | −0,03 | +3,79 | +0,09 |
| 17/11 | −0,43 | −1,28 | −8,50 | −0,81 |
| 18/11 | +0,16 | −2,39 | +2,89 | **+3,50** |

3.620 eventos independentes. Média 20t = +0,02 · 60t = −1,24 · 300t = −0,61.
Em 18/11 o **placebo (+3,50) supera o evento (−2,34)**.

**Veredito: encerrado.**

---

## 7. Hipóteses já refutadas — NÃO retestar

| hipótese | motivo da morte |
|---|---|
| BB re-entry | sem edge significativo |
| RSI como sinal | sem edge |
| Volume como filtro | não adiciona |
| Gap de abertura | refutado |
| LSTM | refutado |
| Opção como veículo | spread **35,2%** |
| Straddle vendido do dólar | lucrativo **apenas por sobreposição**; t = −0,32 na subamostra limpa |
| Dispersão do Focus | corr +0,07, não antecipa |
| BB60 em M1 | refutado |
| BB20 + filtro de toque | refutado |
| Arquitetura 2 modelos (gate + direção) | gate AUC 0,626, direção 0,508 = **moeda** |
| Zigzag `tend=0` vs `tend=1` | 245 vs 339 pernadas, mas só 26 pts de diferença |

---

## 8. Erros de método que cometi (para não repetirem)

| erro | consequência |
|---|---|
| ρ(1) = **+0,934** reportado como autocorrelação | **REDIRADO: correto é −0,228** (janela sobreposta) |
| "673 eventos efetivos" e "fator 25–28x" | **REDIRADOS** — derivados do ρ errado |
| Somar spread 5,0 + slippage 2,5 | dupla contagem; ida-e-volta = ~5 pts |
| Inventar critério "90% de cobertura" | o Rui nunca pediu; substituído por blocos ≥10 min |
| `SessaoA9` "lucrativa" +902 pts | sem custos; com harness = −938 |
| Gráfico com 1 ponto/minuto | 10,5 pts/pixel; stop de 75 pts = 7 pixels |
| MAE medido até fechamento real | favorece stops apertados artificialmente |

**Regra nova:** antes de aceitar R$/op, plotar 10 trades e provar que o sinal existe **antes** da entrada.

---

## 9. Correções do coletor — implementadas hoje (commit `81fe6b4`)

### Bug raiz
`leitura_muda()` olhava **só o book**. Se o book parasse e o tick continuasse, devolvia `True`
e o `main` fechava a ponta **inteira** — matando a fita que funcionava.

Foi o que produziu 19/11: **821 snapshots de book em 7 h** com **18 mil ticks** chegando.

### As 4 correções

1. **Book e tick separados.** `leitura_muda` → `{book, tick, qualquer, algum}`.
   Fecha só com `algum`; com `qualquer` marca degradado e **reassina só o lado caído** (novo `Coletor.reassinar`).
2. **Canal do VIGIA separado do OPERADOR.** `_reabrir_vigia` ≠ `_reabrir_depois`.
   Antes o laço lia os dois como intenção do operador — 79 religamentos em 6 h.
3. **Timeout derivado do empírico.** p99,9 medido = **0,481 s** → timeout = 20× = **10 s**.
   Era 60 s sem justificativa (115× o p99,9, mascarava feed morto).
4. **Versão do coletor** (hash do código) gravada em **cada linha** de book/tick.
   Versão atual: `5c5c60e8e5dc`.

### Testes
| suíte | resultado |
|---|---|
| `test_queda_fluxo.py` (novo, 10 testes) | 10/10 |
| completa sem DSN | **151 passed, 0 failed** |
| completa com DSN (Postgres real) | **154 passed, 0 failed** |

Os 3 cenários: book cai → **não fecha**, reassina book · tick cai → **não fecha**, reassina tick ·
os dois caem → **fecha**, canal do vigia.

### Pendências da Etapa 2 (validação ao vivo)
MT5 estava fechado — a ponte não sobe sem `terminal64.exe`. A prova de campo
(book morto com tick vivo em dado real) fica para a abertura do mercado.

---

## 10. Próximos passos

### Bloqueadores
1. **MT5 aberto no Lutris** — sem ele, zero coleta.
2. Hoje (20/11) é feriado. Próximo pregão: **segunda 23/11**.

### Meta de dados
**28 h em ≥6 dias válidos** (hoje: 13,3 h em 4 dias).
Critério: blocos contínuos ≥10 min com **tick E book**.

### Depois de coletar
1. Re-medir os 4 mecanismos com amostra maior nas **definições já congeladas** (sem reotimizar).
2. Só então falar em holdout.
3. Investigar parciais (55% dos stops chegaram a +20 pts) — **com simulador testado primeiro**.

### O que NÃO fazer
- Não otimizar parâmetros sobre amostra pequena.
- Não abrir holdout antes de 6 dias.
- Não chamar M1 de "robusto" por um Holm com 4 clusters.
- Não confundir significância com rentabilidade.

---

## 11. Como verificar tudo isso

| artefato | caminho |
|---|---|
| estado consolidado | `~/Projetos/winbooklab/research/ESTADO_CONSOLIDADO.md` |
| mecanismos (definições congeladas) | `research/mecanismos.py` |
| consolidação + Holm | `research/consolida_mecanismos.py` · `/tmp/holm.json` |
| M4 | `research/m4_reposicao.py` · `/tmp/m4.json` |
| filtro de blocos | `research/blocos_captura.py` |
| grade alvo×stop | `research/simula_alvo_stop.py` |
| gráficos (PNG matplotlib) | `research/grafico_mecanismos.py`, `grafico_m4.py`, `bookmap_mpl.py` |
| testes do coletor | `core/tests/test_queda_fluxo.py` |
| commit das correções | `81fe6b4` |
