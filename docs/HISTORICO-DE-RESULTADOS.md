# HISTÓRICO DE RESULTADOS — o que foi medido e ainda vale

> Documento VIVO. Substitui `ESTRATEGIA.md`, `MANUAL-SECAO-1-2.md`,
> `MANUAL-SECOES-3-4-5.md`, `MANUAL_ESTADO_ATUAL.md`, `FASE1_RELATORIO.md`,
> `FASE2_RELATORIO.md`, `CALIBRACAO_MICROESTRUTURA.md`, `CONTRATO-UI.md` e
> `JANELA_INVALIDA_20261124.md`, removidos em 01/12/2026.
>
> POR QUE CONSOLIDAR: aqueles documentos fotografavam o código de 18–24/11
> com número de linha (`estrategia.py:294`, `coletor.py:88`). O código mudou
> de camada, `estrategia.py` foi apagado, e cada referência virou âncora
> quebrada. O que sobrevive de um documento desses não é a árvore de
> diretórios — é o NÚMERO MEDIDO e a DECISÃO que ele sustenta.
>
> Regra: só entra aqui o que ainda governa uma escolha. Método e resultado de
> pesquisa vivem em `research/*.md`, que continuam no repositório.

## Índice — o estado em uma linha por item

| # | item | status | nível |
|---|---|---|---|
| 1 | A9: referência vs. o que roda | divergência aberta (−1.693 pts) | — |
| 2 | custo real de round trip | **10,06 pts** (corrigido: faltava corretagem) | medido |
| 3 | exaustão | não dispara em produção; na v2 dá alpha 0 | `[PASS]` |
| 3.4 | **A5b — resposta de fluxo** | **candidato, 3/3 sessões, +26 pts líquido** | **`B`** |
| 4 | **A9 — ficha original** | replicada em 2 sessões, custo até 12 pts | **`B`** |
| 5 | 13 hipóteses refutadas | não repetir | `[REFUTADO]` |
| 6 | dados perdidos 23–26/11 | não reprodutível do bruto | — |
| 7 | protocolo de medição | 3 controles obrigatórios | regra |

**Os dois únicos itens nível `B` são A5b e A9** — e nenhum dos dois foi medido
em P&L executável com preenchimento real. Ver §3.4 e §4.

Marcadores: `[MEDIDO]` execução real, `[MEDIDO-n=X]` com amostra, `[INFERIDO]`,
`[HIPOTESE]`, `[REFUTADO]`, `[LITERATURA]`. Nível de evidência:
`backtest → paper → live-small → live-full`.

---

## 1. A estratégia A9: referência vs. o que roda

O achado mais importante do projeto, e ainda aberto.

| sessão | referência (Python original) | core novo (`MotorA9`) | diff |
|---|---:|---:|---:|
| 2026-11-16 | **+1.595 pts** · n=91 · 53% | **−98,5 pts** · n=13 · 38% | **−1.693,5 pts** · −78 trades |
| 2026-11-18 | **+914 pts** · n=48 · 54% | **+155,5 pts** · n=3 · 67% | **−758,5 pts** · −45 trades |

**A estratégia medida não é a que roda.** O número do core não é "o mesmo
sinal com menos amostra" — é outro estimador. Duas causas independentes:
a janela de zonas e a regra de entrada.

Consequência operacional: **não use `stats.total` do app como evidência de
que o A9 funciona.** E `MotorA9` foi apagado em 01/12/2026 — a comparação
acima é histórica; o que existe hoje é `SessaoA9`, e a divergência nunca foi
fechada.

### O que os parâmetros garantem

`ALVO_PCT=60`, `STOP_PCT=30`, `CUSTO=7.5`, `CAMPO=10`, `FILTRO_ZIG=50`,
`FATOR_AGRESSAO=1.5`, `AGRESSAO_MIN=50`, `PERNADAS_MIN=8` — todos batem com
a referência e são travados por `test_constantes_do_a9_nao_mudaram`.

`test_referencia_a9.py` congela pernadas e percentis por dia:

| dia | pernadas | p60 (alvo) | p30 (stop) |
|---|---:|---:|---:|
| 2026-11-16 | 474 | 95,0 | 67,0 |
| 2026-11-18 | 340 | 100,0 | 70,0 |

### Números de referência — reprodutíveis

Grade de 16/11 (linhas stop, colunas alvo), pico em p60/p30:

```
        alvo_p40  alvo_p50  alvo_p60  alvo_p70  alvo_p80
stop 10     +337     +761     +1531     +1362     +1152
stop 20     +296     +880     +1595     +1484     +1291
stop 30     +219     +619     +1454      +964      +364
```

---

## 2. Custo — o que qualquer resultado precisa vencer

Spread medido no book (336.915 snapshots de 23–26/11): **p50 = 5,0 pts
(1 tick) em 97,1%** do tempo; 2,8% com 10 pts; cauda até 50 pts.

**RE-MEDIDO 01/12/2026** (a série nova, pós-conserto da ponte): 1.134
snapshots entre 11:26 e 11:57 — **p50 = 5,0 pts em 93,6%**, 6,4% em 10 pts,
desvio 1,23. Confirmado por outra via: `symbol_info.spread = 5`,
`point = 1.0`, `digits = 0`, `ask - bid = 5,0`.

> Cuidado que já custou uma conclusão errada: `symbol_info.spread` reportou
> **10** num instante isolado do dia e eu quase tratei isso como "o spread
> dobrou". Era spread momentaneamente alargado. A medição válida é a
> distribuição no book ao longo do tempo, não um ponto.

```
CUSTO = S + E + C + 2X
S = spread           5,0 pts   [medido no book, 2 séries independentes]
E = emol+registro    2,56 pts  [tabela B3]
C = corretagem       2,50 pts  [R$0,50 / R$0,20 por ponto, RLP BTG]
X = slippage além do toque   [NÃO MEDIDO]
```

> **CORREÇÃO (01/12/2026).** A versão anterior deste documento dizia
> `C = corretagem depende da nota [NÃO VERIFICADO]` e somava só `S + E = 7,56`,
> tratando emolumentos e corretagem como se fossem a mesma parcela. **São duas.**
> O valor de 2,50 pts/round trip estava derivado em `win-book-lab/docs/EXECUCAO.md`
> (R$0,50 ÷ R$0,20 por ponto). O custo real de partida é **10,06 pts**, não 7,56.
> A ressalva original continua: a nota de corretagem que sustentou o R$0,50 era
> de out/2026, de outra série — reapurar com a nota atual.

| cenário | custo round trip |
|---|---|
| piso teórico (execução no mid, sem corretagem) | **5,0 pts** — não acontece a mercado |
| otimista (X=0, E+C integral) | **10,06 pts** |
| realista (X=half-tick) | **15,06 pts** |
| pessimista (X=1 tick + R$1/ordem) | **25,06 pts** |

**Break-even: alpha bruto precisa passar de 10,06 pts.** A exaustão entrega
+2,65 — lacuna de **−7,41 pts**. Não fecha nem no piso teórico de 5,0.

---

## 3. A exaustão: o único gatilho que sobreviveu — e por que não opera
Da v2, só a exaustão passou pelos três controles. Mas a re-medição de
01/12 (`research/remedida_exaustao.py`) refez a conta com o que faltava:

| | publicado (v2) | re-medido |
|---|---|---|
| eventos | 762 (tratados como independentes) | **189** (1 posição por vez) |
| alpha vs controle | +3,01 | **+2,65** |
| t | **+2,82** (por evento) | **1,32** por cluster de dia |
| t crítico (4 dias, 5%) | — | **3,18** |
| por dia | 4/4 positivos | 6,73 · 0,22 · 10,17 · **−2,14** |

Com meio spread por lado: alpha **+0,15**, t 0,44. O **26/11 é negativo**.
Poder: com alpha 2,65 e sd 34,9, são necessários **~2.730 eventos** =
**~58 pregões** a 47 operações/dia. A meta anterior ("28 h em 6 dias") era
insuficiente por um fator de ~10.

**Veredito:** `[PASS]`. Não há evidência de edge na exaustão.
Nível de evidência: `backtest`.

### 3.1 A exaustão não dispara no rastreador real — medido

Os 762 eventos da v2 não saíram do rastreador de produção. Sairam de scripts
de pesquisa com outra janela. Rodando o **`RastreadorMicroestrutura` real**
sobre a série nova (`research/rastreador_na_serie.py`):

```
2026-12-01: 556.544 ticks, 42.000 snapshots de book
DISPAROU_alta  = 0
DISPAROU_baixa = 0
```

Zero em 5 h de pregão. Não é bug: o funil
(`research/diagnostico_funil_exaustao.py`) mostra onde morre:

| etapa | avaliações | % |
|---|---:|---:|
| avaliadas | 3.711 | 100% |
| **reprova distância à zona** (tol 15 pts) | **3.088** | **83,2%** |
| passa a zona | 623 | 16,8% |
| **reprova queda de agressão** (precisa ≤ 0,5) | **607** | **16,4%** |
| passa a queda | **0** | **0,0%** |

Duas causas independentes:

1. **A zona estrutural reprova 83%.** `dist_zona` p50 = 65 pts contra
   tolerância de 15. Só 15,8% do dia o preço está perto de POC/VAH/VAL — é
   o esperado: a value area é o centro do volume e o preço visita as bordas
   de passagem.
2. **A razão de agressão não cai a 0,5.** Medido em 516.420 amostras:
   p01 = 0,58 · p05 = 0,94 · p50 = 0,99. Só **0,84%** dos ticks têm razão
   ≤ 0,5. Com janela deslizante de 30 s, "agora" e "antes" diferem por
   poucos ticks em ~3.950.

**Consequência:** o número +2,65 de alpha medido sobre `eventos_validos.json`
descreve uma regra que o código em produção **não executa**. Antes de
perguntar se a exaustão paga custo, é preciso decidir qual das duas janelas
é a regra — a dos scripts de pesquisa ou a do rastreador.

O rastreador está correto no que se propõe: com volume caindo à metade em
blocos discretos, devolve razão 0,5033 e dispara
(`core/tests/test_exaustao_rastreador.py`). O que não acontece é a queda
discreta no fluxo contínuo.

### 3.2 As duas regras são diferentes — não é só a janela

Os 762 eventos da v2 saíram de `motor_v2_microestrutura.gatilho_exaustao`.
Comparando as duas implementações sobre o MESMO dia:

| | produção (`microestrutura.exaustao`) | v2 (`motor_v2…gatilho_exaustao`) |
|---|---|---|
| base da queda | janela de **30 s** antes de expirar | máx do `agr_2s` nos **5 passos** anteriores |
| janela curta | 30 s | **2 s** |
| limiar | queda ≤ 50% | queda ≤ 50% (igual) |
| zona estrutural | **obrigatória**, 15 pts | **não existe** |
| confirmação | OFI contra | fila oposta cresce **e** agressão contrária |
| estado | sem memória | **arma**, dispara depois, desarma em 300 s |
| **disparos em 01/12** | **0** | **89** (16 após uma-posição-por-vez) |

O limiar de 50% é o único parâmetro em comum. Zona obrigatória e máquina de
estados explicam praticamente toda a diferença.

### 3.3 A regra da v2 medida na série nova: alpha zero

`research/exaustao_regra_v2.py`, 1 dia, uma posição por vez, barreira ±50/240 s:

```
n = 16 operações
retorno bruto  : -6,25 pts
alpha vs ctrl  : +0,00 pts   (t = +0,00)
alpha vs drift : +12,50 pts  (t = +0,62)
sd             : 51,23 pts
alpha_ctrl - meio spread (2,5)  = -2,50 pts
alpha_ctrl - custo total (7,56) = -7,56 pts
```

**Alpha idêntico ao controle.** Com 16 operações de desvio 51 pts, isso não
distingue nada — mas também não há sinal a favor. O número publicado da v2
(+2,65) não se reproduz no dado novo.

Não há como calcular t por cluster com 1 dia. Isso é diagnóstico, não
evidência. Para decidir seria preciso repetir em ~58 pregões.

---

### 3.4 A5b — RESPOSTA DE FLUXO: o único resultado nível B

**Status: candidato.** Replicou em 3 sessões independentes, com direções de
mercado diferentes, e sobrevive ao custo. Era o resultado mais forte do
`win-estrategia` e **não estava registrado no `winbooklab`**.

### A hipótese

Quando um lado ataca forte (≥ 1,5× o outro em janela de 10 s) e o lado oposto
**responde com força maior** na janela seguinte, o preço vai na direção de
**quem respondeu**, não de quem atacou.

### Medições

| sessão | C→V (compra ataca, venda responde) | V→C (venda ataca, compra responde) |
|---|---:|---:|
| 16/11 | **−29,5** | **+21,5** |
| 17/11 | **−17,8** | **+24,9** |
| **01/12** | **−47,4** | **+56,4** |

Sinal **3/3** nos dois lados. 16/11 caiu e 17/11 subiu — o sinal é o mesmo, o
que **descarta viés de sessão**.

### 01/12 — com controle pareado por horário

Janelas aleatórias do **mesmo bloco de 30 min**, não do dia inteiro:

```
C->V  n=19  mov=-47,4  mediana=-40,0  ctrl=-10,8  EXCESSO=-36,6 pts
V->C  n=14  mov=+56,4  mediana=+53,8  ctrl=+20,4  EXCESSO=+36,1 pts
janelas totais: n=328  media=+0,0
```

### Contra o custo

| | excesso | custo (S+E+C) | líquido |
|---|---:|---:|---:|
| C→V | 36,6 | 10,06 | **+26,5 pts** |
| V→C | 36,1 | 10,06 | **+26,0 pts** |

**É o primeiro resultado do projeto que paga o custo.**

### O que ainda falta para virar `[TAKE]`

1. **Medido em mid, não em P&L executável.** O desfecho é deslocamento do mid;
   falta a taxa de acerto por evento com entrada no ask e saída no bid (R7).
   O pedágio de ~5 pts por lado já está descontado no líquido acima, mas o
   **preenchimento** não foi modelado — ordem a mercado pode pegar pior.
2. **n = 19 e 14 por sessão.** R4 exige n ≥ 30 para detectar efeito grande.
   Três sessões dão n ≈ 50 — no limite baixo.
3. **Falta walk-forward** com purged K-fold e embargo `H + 2τ` (ver
   `METODO-E-BECOS.md`). Purged K-fold só para tuning; walk-forward causal é o
   único válido para afirmar performance ao vivo.
4. **Custo de corretagem não reapurado** — o R$0,50 é de nota de out/2026.

**Nível de evidência: `backtest`, 3 sessões.** Não é `[TAKE]` ainda, mas é o
único candidato que já existe neste projeto.

---

## 4. A9 — a contradição que o projeto carrega

**Duas fontes deste projeto dizem coisas opostas sobre a mesma hipótese.**

- `win-estrategia/docs/04-HIPOTESES.md`: *"A9 — PRIMEIRA HIPÓTESE REPLICADA,
  nível B, sobrevive a custo até 12 pts"*.
- `winbooklab` (medição de 01/12, `docs/HISTORICO-DE-RESULTADOS.md` §1):
  *"a estratégia medida não é a que roda"* — referência +1.595/−98,5.

A conciliação é que **as duas estão certas sobre coisas diferentes**: a A9 dos
scripts de pesquisa produziu +1.595 em 16/11; o `MotorA9` do core produzia
−98,5 no mesmo dia. O código de produção nunca foi a regra que gerou o número.

Abaixo, a ficha original da A9 preservada inteira, porque é o único resultado
do projeto que passou por testes de robustez antes de ser contestado.

### 4.1 Ficha original da A9 (preservada do `win-estrategia`)

`[MEDIDO — replicado em 2 sessões independentes]` **Nível B.**

Origem: intuição do pesquisador de que "o preço anda em pernadas de tamanho
parecido". Testada em 18/11.

### Definição

```
1. Zigzag no mid, filtro = 50 pts (oscilação mínima para contar pernada)
2. Amplitudes das pernadas já concluídas (causal: só até o instante t)
3. ALVO = percentil 60 dessas amplitudes
4. STOP = percentil 30 dessas amplitudes
5. Saída por alvo ou stop. Uma posição por vez. Sem tempo fixo.
```

Entrada: episódio A7 (mid na beirada de zona + lado agressor medido pela fita).

### Medição

`[MEDIDO]` Configuração fixa **alvo p60 / stop p30**, sem otimização por sessão:

| sessão | n | total | mediana | acerto |
|---|---:|---:|---:|---:|
| 2026-11-16 | 91 | **+1.595** | **+52,5** | 53 % |
| 2026-11-18 | 48 | **+914** | **+45,0** | 54 % |

`[MEDIDO]` Em 18/11, **as 25 células da grade (alvo p40-p80 × stop p10-p40)
foram positivas**. Em 16/11, 24 de 25.

`[MEDIDO]` Custo de 7,5 pts/trade já descontado. Sensibilidade: resultado
permanece positivo até 12 pts de custo.

### Robustez verificada

| teste | resultado |
|---|---|
| passo de recálculo 30/60/120/240 snapshots | +1.618 / +1.622 / +1.636 / +1.643 → **não depende de look-ahead** |
| custo 3 / 7,5 / 12 pts | +2.050 / +1.622 / +1.195 → **sobrevive** |
| duas sessões independentes | positivo nas duas |

### O que NÃO é robusto

`[MEDIDO]` **O filtro do zigzag é instável.** Análise por hora em 16/11:

| hora | melhor filtro | 
|---|---|
| 10h | 55 |
| 11h | 75 |
| 12h | 50 |

`[MEDIDO]` O pico da grade muda de sessão para sessão (16/11: p60/p20;
18/11: p70/p40). Escolher o melhor de cada dia **é overfitting retroativo**.

`[MEDIDO]` **Concentração alta:** em 18/11, os 5 maiores trades responderam por
58 % do resultado. Sem eles: +512 em 42 trades = 12 pts/trade.

### Veredito

`[INFERIDO]` A **direção** é sólida: alvo em p60-p70 das pernadas com stop largo
(p30-p40) foi positivo nas duas sessões, com acerto 53-54 % e mediana positiva.
Isso sobreviveu a dados novos — é o primeiro achado do projeto a fazer isso.

`[DESCONHECIDO]` Não se sabe se o efeito persiste em outras 3+ sessões, nem se
sobrevive a um regime de mercado diferente (dia lateral, abertura com gap).

**Decisão de método:** usar **alvo p60 / stop p30** fixo — ponto do meio do
plato, não o melhor de nenhuma sessão — e **não tocar** por 5 sessões.

Reproduzir:
```bash
python scripts/grade_frequencia.py 2026-11-16
python scripts/grade_frequencia.py 2026-11-18
python scripts/estuda_frequencia.py 2026-11-16
python scripts/estuda_zigzag.py 2026-11-16
```

---

### O que a ficha original NÃO resolve (e por isso não é `[TAKE]`)

1. **Concentração:** em 18/11 os 5 maiores trades deram 58 % do resultado. Sem
   eles: +512 em 42 trades = 12 pts/trade — que é a margem do custo.
2. **Filtro do zigzag instável** entre horas (50/55/75) e o pico da grade muda
   de sessão para sessão. Escolher o melhor de cada dia é overfitting.
3. **n = 91 e 48.** Perto do mínimo, com acerto de 53-54 %.
4. **Custo usado: 7,5 pts.** A decomposição corrigida é **10,06** (ver §2).

**Veredito:** `[PASS]` como está — mas é o item com maior prioridade de
reteste, porque é o único que já mostrou robustez a custo. Retestar com o alvo
p60/stop p30 **fixo** (não otimizado por sessão) em 5+ sessões novas.

---

## 5. Hipóteses REFUTADAS — não repetir
| hipótese | resultado |
|---|---|
| Reversão de delta (M1) | **significativamente NEGATIVO** — fluxo prevê continuação |
| Absorção em POC/HVN (M2) | **pior que placebo** (−4,38 dif) |
| Continuação de fluxo (M3) | IC cruza zero, instável entre dias |
| Reposição de book / iceberg (M4) | sinal **inverte** entre dias; placebo supera |
| Delta prevê reversão | efeito é **bid-ask bounce**; ~0 na execução real |
| Rompimento de HVN, rejeição de POC | sem evidência |
| Volume Profile acrescenta informação | não demonstrado |
| BB re-entry, RSI, volume como filtro | sem edge |
| LSTM / arquitetura gate+direção | AUC 0,626 = moeda |
| Trades curtos são piores | IC95 cruza zero **e** é look-ahead |
| Horário de entrada importa | Kruskal-Wallis p=0,445 |
| 18/11 é outlier | sem ele: −34,4 pts em 38 trades — o problema é o conjunto |

---

## 6. Dados perdidos (01/12/2026)

O volume do TimescaleDB com 23–26/11 **foi perdido**. O volume atual
(`winbooklab_pgdata`) foi criado do zero e tinha 0 linhas; não há dump, CSV
nem outro volume com os dados.

O que sobrou: `research/visual_v3/eventos_validos.json` (762 eventos
derivados) e os artefatos em `research/`. **Os números da v2/v3 não são
reproduzíveis a partir do bruto.**

Dias com problema conhecido, registrados antes da perda:

- **19/11** — book corrompido (só lado 1 nos níveis 5–9, lado 2 nos 0–4;
  4.882 snapshots sem topo). Nunca usar.
- **24/11** — bateria acabou, MT5 caiu; buraco de 09:47–10:31.
- **26/11** — 5 lacunas, sendo 09:27–09:35 a maior.

---

## 7. Como medir qualquer coisa daqui pra frente

Nenhum número entra em conclusão sem os três controles:

1. **pareado por horário** — mesmo bucket de 30 min (e não ±2 min, que é o
   que a v3 fazia e não captura regime)
2. **drift** — instantes aleatórios do mesmo dia, mesma direção
3. **recorte por dia** — o alpha sobrevive em cada dia separado?

E o portão estatístico: eventos sobrepostos não são independentes. Uma
posição por vez (a regra da conta real) ou cluster por dia. `t` por evento
com 762 disparos sobrepostos infla o número em ~1 ordem de grandeza.

Ver `PLACAR.md` (vereditos) e `RESEARCH.md` (protocolo).