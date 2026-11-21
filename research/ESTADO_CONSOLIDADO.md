# WIN Book Lab — estado consolidado do projeto (2026-11-20)

Documento para handoff. Contém o que foi medido, o que foi retratado e o que falta.
Onde há número, há a fonte. Onde não há, está dito "não medido".

---

## 0. Contexto

- **Operador:** Rui, estudante de Ciência da Computação. Opera WIN (mini-índice B3) intraday.
- **Situação da conta:** day trade **encerrado em 06/11/2026** (zerada, −R$ 304 em 20 ops).
- **Projeto:** `~/Projetos/winbooklab` — app Electron + core Python + TimescaleDB + ponte MT5.
- **Objetivo atual:** pesquisar se uma estratégia de tape reading (absorção/exaustão em zonas de volume) tem edge, com rigor estatístico.

---

## 1. Infraestrutura (funcionando)

| componente | estado |
|---|---|
| `wbl-db` (TimescaleDB, porta 5435) | healthy |
| `wbl-core` (container, `network_mode: host`, porta 8765) | healthy |
| Ponte MT5 (Wine + RPyC, `127.0.0.1:18812`) | funcionando |
| App Electron (`app/`) | tsc 0 erros · vitest 112/112 · smoke verde |
| Testes core | `pytest` 150 passed (com DSN) |

Dados no banco: `book` 3.369.155 linhas · `tick` 513.441 linhas.

---

## 2. A estratégia "A9" — resultado medido

**O que é:** entra na borda de zona de preço quando a agressão (contagem de negócios) passa de 50. Não depende de candle.

### Resultado oficial (harness com latência 50 ms, custo 0,15/lado, slippage 0,5)

| dia | trades | pts | pts/op |
|---|---|---|---|
| 16/11 | 29 | −172,7 | −5,96 |
| 17/11 | 7 | +140,9 | +20,13 |
| 18/11 | 13 | −486,9 | −37,45 |
| 19/11 | 2 | −2,6 | −1,30 |
| **total** | **51** | **−521,3** | **−10,22** |

- Acerto: **39,2%** (20 alvo / 31 stop). Breakeven com R:R 1,47 seria **~41%**.
- Duração mediana: **42 s**. Trades <60 s: **32 de 51 (63%)**.
- Arquivo: `research/base/a9_validos.json`

### Filtro de dados aplicado (definido pelo operador)
- Bloco contínuo de captura ≥ **10 min** entra; menor é descartado.
- Trade tem que estar **inteiro** dentro do bloco.
- Janela **10h–17h**.
- **Gap de preço NÃO exclui** (mercado que anda é dado real). Só ausência de dado exclui.

---

## 3. Hipóteses testadas e REFUTADAS (não repetir)

Todas sobre os mesmos 51 trades, todos com IC95 cruzando zero:

| hipótese | resultado | veredito |
|---|---|---|
| Trades curtos são piores | IC95 [−78; +25], p=0,31 | não distinguível de zero **e** é look-ahead (duração só existe depois) |
| Viés long/short | dif −10,3 pts/op, IC95 [−64; +43], p=0,70 | nulo |
| Horário de entrada importa | Kruskal-Wallis p=0,445 | nulo. A janela 10h–11h do operador deu **a pior** média |
| R:R conserta o resultado | falta 2 p.p. de acerto | aritmética, não resultado |
| 18/11 é outlier | sem ele: −34,4 pts em 38 trades | o problema é o **conjunto**, não um dia |

---

## 4. Correções de custo — e por que o diagnóstico mudou

### Spread real (medido no book, 336.915 snapshots)
- **p50 = 5,0 pts** (1 tick) em **97,1%** dos snapshots
- 2,8% têm 10 pts; cauda até 50 pts

### Custo por round trip (1 contrato)

```
CUSTO = S + E + C + 2X
S = spread           5,0 pts   [medido no book]
E = emol+registro    2,56 pts  [tabela B3: R$0,5122 / R$0,20]
C = corretagem       ?         [NÃO VERIFICADO — depende da nota]
X = slippage além do toque     [NÃO MEDIDO]
```

| cenário | custo |
|---|---|
| otimista (X=0, corretagem 0) | **7,6 pts** |
| realista (X=half-tick) | **12,6 pts** |
| pessimista (X=1 tick + R$1/ordem) | **22,6 pts** |

### O que o harness já cobria (verificado no código)
`executa_mercado()` consome o lado certo do book (compra paga ask), soma `slippage_pts=0,5` por lado e `custo_por_contrato=0,3`. **O spread já está embutido no preço de fill.**

### ⚠️ Retratação registrada
Frase **"A9 antes do custo = −0,12 pts/op"** está **RETIRADA**. Ela comparava o resultado (que já continha custo) com um custo total novo — circular. Com 51 trades e SE = 5,6 pts, a amostra **não distingue** edge zero de edge −10 pts/op.

---

## 5. ⚠️ RETRATAÇÕES — números que NÃO devem ser usados

| número retirado | por quê |
|---|---|
| `ρ(lag-1) = 0,934` | medido sobre retorno de 30 ticks com **janela sobreposta** (obs. compartilham 29/30 ticks). Autocorrelação artificial. |
| `fator de inflação 25–28x` | deriva do ρ acima |
| `673 eventos efetivos` | deriva do fator acima |
| `~11.000 eventos necessários` | deriva do fator acima |

**Medição correta** (retorno tick a tick, WINZ26, 219.862 obs):

| série | ρ(1) | ρ(2) | ρ(5) |
|---|---|---|---|
| **retorno tick a tick** | **−0,2284** | −0,0314 | +0,0105 |
| retorno 30 ticks sobreposto | +0,9340 | +0,8982 | +0,8021 |
| nível de preço | +1,0000 | +1,0000 | +0,9999 |

ρ(1) negativo é o esperado por **bid-ask bounce**. Depois do lag 2 é ruído branco.

**Contaminação:** o relatório `~/pesquisa-microestrutura-tape-reading.md` cita ρ=0,93 como se fosse do paper do BankNifty. **Não é** — o subagente adotou o número do briefing do orquestrador. Relatório marcado como contaminado nesse ponto; o resto (tópicos 1–6) permanece válido.

---

## 6. Qualidade dos dados — o gargalo real

| dia | snapshots book | janela | **horas utilizáveis (tick+book)** |
|---|---|---|---|
| 16/11 | 169.183 | 6h40 | **5,9 h** |
| 17/11 | 79.699 | 3h36 | **2,7 h** |
| 18/11 | 83.152 | 4h28 | **2,9 h** |
| 19/11 | **4.882** | 9h37 | **1,8 h** |
| 20/11 | **0** | — | **0** |
| **total** | | | **13,3 h** (de ~28 possíveis) |

⚠️ **19/11:** só **821** snapshots dentro de 10h–17h, com intervalo p50 de **2,1 s** (vs 0,10 s nos outros dias) e p99,9 de **1.140 s**.

### Causa raiz do buraco (medida nos logs)
```
79 ciclos "ponta sem dado: fechando a leitura" em 6 h
cada um seguido de "religando a pedido do operador"
a cada ~62 s
```
O vigia chama `pedir_reabrir()`, e o laço lê como **pedido do operador**.

### Prova de que não é pausa de mercado
| métrica (pregão 10h–17h) | valor |
|---|---|
| p50 intervalo entre ticks | **0,089 s** |
| p99 | 0,22 s |
| **p99,9** | **0,52 s** |
| max | 1.049–2.590 s (quando o coletor está fora) |

**O WIN nunca passa 0,6 s sem tick no pregão.** Timeout deve sair do p99,9, não de um valor arbitrário (60 s ou 300 s).

### Correções aprovadas, ainda NÃO implementadas
| correção | status |
|---|---|
| flag `_pedido_vigia` separada de `_pedido_operador` | aprovado |
| book cai mas tick continua → gravar tick, reassinar book, marcar dia "sem book" | aprovado |
| `ESPERA_SEM_DADO_S = 300` | **não aprovado** — deve derivar do p99,9 |
| versão do coletor gravada em cada arquivo de dados | aprovado |
| testes: queda de book / de tick / de ambos | aprovado |
| não mexer no coletor durante o pregão | aprovado |

---

## 7. Dados disponíveis por trade (novo)

O harness foi estendido e **verificado** (72/72 trades idênticos ao original, −938,6 pts):

| campo | significado |
|---|---|
| `mae_pts` / `mfe_pts` | pior excursão adversa / melhor favorável |
| `ms_ate_mae` / `ms_ate_mfe` | quando cada extremo ocorreu |
| `mfe_antes_da_mae` | ordem dos extremos (desempate para o **pior**) |
| `agressao` | negócios e volume por lado em janelas de 1 s, 5 s, 30 s |
| `estado_a9` | zonas, alvo, stop, pernadas, sigma, spread no instante da entrada |

⚠️ **Limite:** `mae_pts`/`mfe_pts` são medidos **até o fechamento real do trade**, não até um stop hipotético. Isso **favorece stops apertados** em qualquer simulação. Registrado.

---

## 8. Literatura (com avisos)

| achado | status |
|---|---|
| Howard (SSRN 6350238), 6.284 eventos ES, 13 meses: value area breakout = **−2,20 ticks, t=−1,37, p=0,17**; sem 1 mês de regime, −0,19 ticks, p=0,74 | `[FATO]` **nulo sensível a regime**, não prova que zona não funciona |
| Howard: stop por preço **destrói valor** nas 12 distâncias testadas; seletividade máx 69% vs ~75% necessário | `[FATO]` |
| Howard: saída por **tempo** bate stop por preço em 11/13 meses (p=0,02) | `[FATO]` — hipótese secundária a testar em dados novos |
| arXiv 2507.22712 (BankNifty): filtros de tempo de vida no **book exibido** não melhoram OBI→retorno | `[FATO]` — persistência de nível **não é premissa** |
| Tao et al. arXiv 2009.14818: spoofing é mais provável **e aumenta mais fundo** no book | `[FATO]` — priorizar volume **executado** sobre liquidez exibida |
| Xu, Gould & Howison: R² melhora por nível, mas com OLS piora acima de ~5 níveis (overfitting) | `[FATO]` — relação **contemporânea**, não preditiva |
| **Não existe** estudo com grupo de controle mostrando que HVN/POC/value area retêm preço | `[FATO]` — lacuna da literatura |

---

## 9. Com "1 contrato não existe parcial" — `[FATO]`

Fonte: atmeducacional.com.br. Parcial exige ≥2 contratos.
Isso **invalida** todas as simulações de parcial feitas antes.

Custos de saída múltipla (B3): 1 saída ≈ R$1,01 · 2 saídas ≈ R$1,52 · 3 contratos/3 saídas ≈ R$3,04.

---

## 10. Estado da Fase 1 (pré-registro) — **NÃO CONGELADA**

Bloqueio: o custo ainda tem **3 cenários** (7,6 / 12,6 / 22,6 pts) e o desfecho líquido depende de qual entra.

Já decidido: evento independente = separados por ≥ H + resfriamento declarado, IC por bootstrap de dia; dia válido = bloco ≥10 min com tick **e** book; mínimo de dias **além** do mínimo de eventos; desfecho líquido de custo.

Poder (fórmula explícita, corrigida):
```
n = 2 × (z_{α/2} + z_β)² × (σ/δ)²
α=0,05 bilateral, poder 80%, δ=5 pts líquidos
```
| σ | n necessário |
|---|---|
| 16,9 | 63 |
| 20,4 | 92 |
| 34,8 | 268 |
| 54,0 | 644 |

(Os números anteriores — 20, 29, 83, 201 — estavam ~3,2× menores. Retirados.)

---

## 11. O que fazer a seguir, em ordem

1. **Implementar as correções do coletor** (aprovadas acima), com testes e versão gravada nos dados.
2. **Coletar até ~28 h em ≥6 dias** — hoje são 13,3 h em 4 dias.
3. **Decidir o cenário de custo** do desfecho líquido.
4. **Congelar Fase 1** (hash + data).
5. **Piloto** (não veredito): event study com placebo obrigatório, com 3–4 dias, só para estimar taxa de eventos e variância.

---

## 12. Arquivos

```
~/Projetos/winbooklab/research/
  base/a9_validos.json          51 trades da base válida
  FASE0.md                      inventário e poder (contém números retratados)
  experimentos/journal.jsonl    toda tentativa, inclusive as retratadas
  mede_a9_relogio.py            harness com timestamp
  mede_a9_experiencia.py        harness com MAE/MFE + agressão + estado
  blocos_captura.py             filtro de blocos ≥10 min
  dias_utilizaveis.py           horas utilizáveis por dia
  fase0_poder.py                análise de poder
  custo_decomposto.py           decomposição do custo
  simula_parcial.py             parcial (INAPLICÁVEL com 1 contrato)
  bookmap_mpl.py                bookmap PNG (matplotlib)
  bookmap_zoom.py               zoom de 5 min por entrada

~/Projetos/quant-lab/PLACAR.md   fonte de verdade dos vereditos
~/pesquisa-microestrutura-tape-reading.md  (marcado como contaminado)
```

---

## 12. Auditoria de dado independente (20/11/2026, perfil `dados`)

Releitura do banco linha a linha. Script: `research/auditoria_dados_20261120.py`.
Gráfico: `app/auditoria_cobertura.png`. **Cinco achados que mudam a leitura do doc.**

### O que está sólido
| checagem | resultado |
|---|---|
| nulo em book (3.369.215 linhas) | 0 em preço e volume |
| nulo em tick (513.441 linhas) | 0 em bid, last, volume |
| duplicata de chave | 0 em ambas |
| preço ≤ 0 / volume 0 | 0 |
| spread mediano | 5,0 pts · 96,5–97,5% do tempo (confirma o doc) |
| book cruzado (ask ≤ bid) | 0 em 16, 17, 18/11 |

### A1 — 19/11 não tem book utilizável
O book desse dia tem **só lado 1 nos níveis 5–9 e lado 2 nos níveis 0–4**.
Nunca existe par bid/ask no topo: 4.882 snapshots, **4.882 sem topo**.
Não é "cobertura 8%". É **book corrompido** — os lados nunca se encontraram.
Consequência: de 7 blocos, 2 passam de 10 min, mas só **0,36 h dentro do pregão**.

### A2 — M1/M2/M3 não filtram pregão
`mecanismos.py` carrega todo tick do dia. Só o M4 tem `10:00–17:00`.
Ticks fora do pregão: 17/11 = **36%** · 19/11 = **74%** · 16 e 18/11 = 0%.
O M1 é dominado por 19/11, que é **after-market com sd 109,9** contra 25–36 nos outros dias.

M1 h60 recalculado, todos os cenários (`research/auditoria_dados_20261120.py`):

| amostra | média | IC95 (bootstrap por dia) |
|---|---|---|
| 4 dias, como está no doc | −2,36 | [−6,72 ; −0,07] |
| sem 19/11 | −1,34 | [−5,33 ; +0,01] ← **cruza zero** |
| só pregão, só blocos ≥10 min | **−1,06** | **[−2,42 ; −0,18]** |

O sinal sobrevive (negativo e significativo), mas a magnitude cai de −3,61 para **−1,06**.
Fica ainda mais longe do custo de 7,6 pts. **A conclusão "não operável" continua válida — por margem maior.**

### A3 — `consolida_mecanismos.py` usa média simples dos dias
Linha 61: `m = sum(medias) / len(medias)`. Dia com n=666 pesa igual a dia com n=210.
Diferença medida: M1 h60 **−3,61 (simples) vs −2,36 (ponderado)**. O doc publica o simples.

### A4 — A9 inclui trades impossíveis de 19/11
`/tmp/a9h.json`: 19/11 contribui **13 trades e +143,1 pts**. O doc relata "2 trades, −3 pts"
(que é o resultado *depois* do filtro de blocos). São populações diferentes.
Pior: os trades de 19/11 valem **±100 pts** com `risco_pts=70` — saída em alvo/stop a 100+ pts
de distância. Isso é trade atravessando lacuna de captura, não operação real.
**Sem 19/11 o A9 é mais negativo que −938,6.**

### A5 — Artefatos citados não rodam neste venv
`consolida_mecanismos.py` importa `numpy`; o `.venv` do projeto **não tem numpy nem scipy**.
Toda a consolidação/Holm do doc veio de outra sessão ou outro ambiente.
`/tmp/holm.json` e `/tmp/m4.json` existem, mas são de `/tmp` — não versionados.

### Recomendação
1. **Não usar 19/11 em nada.** Book corrompido. Excluir no código, não na leitura.
2. Adicionar filtro de pregão em M1/M2/M3 (hoje só o M4 tem).
3. Trocar média simples por ponderada em `consolida_mecanismos.py`, ou reportar as duas.
4. Fixar `numpy` no `.venv` (`requirements` ou `pyproject`) para a consolidação rodar aqui.
5. Refazer o A9 sem 19/11 antes de qualquer conclusão sobre a grade alvo×stop.

`[VEREDITO]` A tese central do doc — **"nenhum dos 4 mecanismos sobrevive ao custo"** — está
**correta e fica mais forte** depois da auditoria: limpar o dado só piora os números.
O que não se sustenta é a **contagem de coleta** (13,3 h viram 10,8 h de pregão real, e 19/11 é lixo).

### A6 — M2 perde do placebo em 3 dos 4 dias (não só em 1)

O doc registra a inversão do placebo apenas em 18/11 (placebo +3,50 > evento −2,34).
A leitura completa dos 4 dias mostra que **a derrota é a regra, não a exceção**:

| dia | evento h60 | placebo h60 | evento − placebo |
|---|---|---|---|
| 16/11 | −0,30 | −0,76 | **+0,46** (único dia em que ganha) |
| 17/11 | +0,82 | +0,94 | −0,12 |
| 18/11 | −2,84 | −1,29 | −1,56 |
| **19/11** | **−0,68** | **+3,63** | **−4,31** (pior do conjunto) |

M2 é o mecanismo de **absorção**. Ele deveria bater um placebo por construção; perder em 3 de 4
dias — e por 4,31 pts no dia mais extremo — é evidência de que **não há mecanismo ali**, só ruído
com sinal trocado. Reforça o `[FATO]` do doc: o preço continua, não reverte.

Ressalva: 19/11 é o dia contaminado (A1/A2). A conclusão forte vem de **18/11**, que é dia limpo.
