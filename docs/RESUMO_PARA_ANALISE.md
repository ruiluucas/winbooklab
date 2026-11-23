# WINBOOKLAB — Estado consolidado para análise

**Data do documento:** 23/11/2026
**Repositório:** `~/Projetos/winbooklab`
**Commit:** `8cdfbe4`
**Objetivo do projeto:** descobrir se volume executado, delta estimado, localização no
Volume Profile (POC/HVN/LVN) e liquidez passiva contêm informação preditiva
incremental sobre o deslocamento futuro do WIN (mini-índice B3).

---

## 1. O que é o sistema

Três camadas, rodando localmente:

```
MT5 (Wine/Proton) ──RPyC :18812──> wbl-core (Python, Docker) ──WS :8765──> Electron (React)
                                            │
                                            └──> TimescaleDB :5435
```

- **Ponte RPyC** (`bridge/server.py`): processo Python dentro do Wine, repassa
  chamadas ao MT5.
- **Core** (`core/python/winbookcore/`, arquitetura hexagonal): coleta book L2
  (~10 Hz) e fita de negócios, calcula microestrutura, persiste e publica estado.
- **App** (`app/`, Electron + React): bookmap com heatmap, histograma de volume
  agressivo, painel de microestrutura e captura.
- **Banco**: TimescaleDB com hypertables `tick`, `book`, `book_delta_v2`, `book_seg`.

---

## 2. Dados disponíveis no banco

| data | ticks | book (linhas) | observação |
|---|---|---|---|
| 2026-11-16 | 219.863 | 3.369.215 | dia completo, **flags_tick = 0** |
| 2026-11-17 | 107.450 | 3.369.155 | idem |
| 2026-11-18 | 116.421 | — | idem |
| 2026-11-19 | 69.629 | — | book corrompido (8% sem topo) |
| 2026-11-20 | 78 | — | praticamente vazio |
| **2026-11-23** | **2.659.663** | **1.428.190** | **único dia com flags nativas 100%** |

### 2.1 O dia 23/11 (o único utilizável para agressão)

Janela contínua única, após limpeza: **11:00:29 → 15:07:54** (4h08min).

```
ticks ............ 2.659.663
flags_tick > 0 ... 100,0%
BUY (flag 32) .... 1.318.617
SELL (flag 64) ... 1.341.046
cross/neutro ..... 0
volume total ..... 8.902.657 contratos
book ............. 1.428.190 linhas / 14.415 segundos distintos
cobertura book/tick  93,1%
spread mediano ... 5,0 pts (p95 = 5,0; máx = 50)
mid .............. 165.420 → 167.270 (amplitude 1.850 pts)
buracos > 30 s ... 5 (pior: 70 s)
```

**Por que os dias 16–19 não servem para medir agressão:** `flags_tick` é zero em
todas as linhas. A agressão nesses dias é *inferida* comparando o preço do negócio
com o book do instante (`lado_inferido`), o que é uma aproximação, não uma medição.
Eles servem para estudo de Volume Profile e de estrutura de preço, não de fluxo.

O bloco 11:00–15:00 do dia 23/11 é o primeiro dado do projeto com agressão
nativa em todos os negócios.

---

## 3. Regra A9 — o que ela faz

Parâmetros congelados (`dominio/parametros.py`):

```
TICK          = 5        # tamanho do tick do WIN, em pontos
FILTRO_ZIG    = 50       # amplitude mínima para contar pernada
ALVO_PCT      = 60       # alvo = percentil 60 das pernadas
STOP_PCT      = 30       # stop = percentil 30 das pernadas
PERNADAS_MIN  = 8        # sem histórico de pernada não se arrisca
CUSTO         = 7.5      # pts por round trip (spread + corretagem)
JANELA_AGRESSAO = 30.0   # segundos da janela de agressão
CAMPO         = 10       # distância da borda para "no nível"
```

Fluxo: `zigzag(mids_do_dia)` → lista de amplitudes de pernada → percentis p60/p30
viram alvo/stop → entrada disparada quando agressão na janela de 30 s passa de
`AGRESSAO_MIN` e o preço está na estrutura.

### 3.1 Defeito conhecido e CONGELADO no zigzag

O `zigzag` é porte literal do `estrategia.js` v5 e carrega um defeito de origem:
`tend` começava em `0`, e `0` satisfaz tanto `>= 0` quanto `<= 0`, então as duas
seções rodavam na mesma barra. Efeito medido: 245 pernadas contra 339 de uma
versão corrigida (−28%).

**A decisão foi manter o defeito**, porque o A9 histórico foi validado com ele.
`test_referencia_a9.py` congela: 16/11 → 474 pernadas, p60 = 95,0, p30 = 67,0.
"Consertar" muda o histórico de pernadas em silêncio.

Isso é uma dívida registrada, não um bug esquecido.

---

## 4. Resultados já medidos (para não refazer)

### 4.1 Controle pareado por bucket de 30 min — dia 23/11, janela 11:00–15:00

Eventos de microestrutura, com controle pareado por dia + bucket de horário
(50 amostras aleatórias por evento, semente fixa), medindo deslocamento
favorável ao sinal:

| tipo | n | h15 | h30 | h60 | h180 |
|---|---|---|---|---|---|
| absorção de compra | 2.964 | +11,7 | +13,6 | +14,9 | **+37,5** |
| absorção de venda | 2.740 | −10,3 | −11,5 | −8,7 | +9,6 |
| exaustão alta | 11 | −7,2 | −1,9 | −11,4 | −17,3 |
| exaustão baixa | 8 | −4,4 | −25,0 | −42,4 | −45,6 |

**Leitura cautelosa:** absorção de compra → preço sobe; absorção de venda → preço
cai. Sinais opostos e monotônicos no horizonte, n ≈ 3.000 cada. Mas:

- absorção de venda **inverte** o sinal em h180 (+9,6);
- é **um dia só** — não há replicação;
- o controle é pareado por horário, não por volatilidade;
- os valores são pontos do WIN, não retorno normalizado.

**Não chamar isso de edge.** É uma hipótese com n grande em um dia.

### 4.2 O que já foi descartado

- **Volume Profile plano** (`ETAPA1_2`): POC = 0,7–1,0% do volume; Value Area 70%
  cobre 354 de 686 preços. Perfil muito achatado para uso operacional.
- **Delta de agressão**: sofre com bid-ask bounce. T1 −0,155; T2 +0,090; T3 −0,014.
  Sem informação direcional utilizável na forma atual.
- **"+6,71 pts"** como melhor célula de 24 combinações (n = 105): **76% era drift**.
  Descontado o drift diário (16/11 −2.891, 17/11 +2.010, 18/11 −2.308), sobra ruído.
- **Teto estatístico** (`ETAPA12_TETO`): R² de h30 = −0,0060; h60 = −0,0158;
  autocorrelação lag-1 em 60 s = +0,989. `n_eff` cai de 20.653 para 116.
  Para detectar um efeito de 7,6 pts são necessários **21 dias**.
- **book_delta_v2** não separa execução de cancelamento: `vol_down` é consumo OU
  cancelamento, indistinguíveis.

### 4.3 Resultado negativo preservado

O A9 documentado (−938,6 pts / 29 trades em 16/11) **não é reproduzível** com o
código no disco. A `SessaoA9` dá 16 trades / +331,0 pts. Causa raiz não isolada.
Ver `research/A9_NAO_REPRODUZ.md`.

---

## 5. Microestrutura — definições exatas

Para quem for analisar, é importante saber o que cada número significa:

| campo | definição |
|---|---|
| `microprice` | `I*ask + (1−I)*bid`, com `I = Q_bid0/(Q_bid0+Q_ask0)` |
| `book_skew` | `(ΣQ_bid − ΣQ_ask)/(ΣQ_bid + ΣQ_ask)` nos 5 níveis, ∈ [−1, +1] |
| `ofi_1s` / `ofi_5s` | Order Flow Imbalance (Cont/Kukanov/Stoikov) em janela rolante |
| `ofi_norm_1s` | `ofi_1s` dividido pela profundidade média L1 `(Q_bid0+Q_ask0)/2` |
| `taxa_recomposicao_l1` | volume reposto no topo SEM o preço andar |
| `absorcao` | agressão forte sem deslocamento de preço. Limiar calibrado em p99 = **150** |
| `exaustao` | agressão cai a < 50% depois de pico |
| `delta_total` | soma de compra agressiva − venda agressiva na sessão |

**Atenção:** `absorcao` e `exaustao` foram calibrados sobre os dias 16–18, onde
`flags_tick = 0`. A calibração é descritiva, com limiar em p99 do volume de 3 s.
Não foi validada contra agressão nativa.

---

## 6. O que foi corrigido hoje (23/11) — três bugs que custaram o dia

Registrado para que ninguém os reintroduza:

1. **Fuso do servidor MT5.** O servidor roda 3 h atrás do relógio local (UTC vs BRT).
   O cursor pedia um segundo no futuro e `copy_ticks_from` devolvia 0 negócios —
   indistinguível de "mercado parado". Causou 3 dias sem coleta (20–23/11).
2. **Vazamento de conexões RPyC.** `_trata_falha` reconectava a cada 3 falhas sem
   espera: ~6 reconexões/s. Cada uma abria socket que ninguém fechava. Medido:
   **+107 fds/s** no `mt5server.exe`, chegando a 4.179 fds e 1.374 conexões
   (603 com dados pendentes). O servidor passou a levar 2.300 ms por chamada
   (contra 10 ms saudável) e a coleta morreu em 10:04.
3. **Motor recalculando o dia inteiro a 10 Hz.** `_recalcula` varria 150 mil mids
   a cada mudança de preço: ~156 ms por chamada num laço de 100 ms. O motor gastava
   **100% de um núcleo**. Agora é incremental O(1): **0,38 ms**.

Detalhe de método: a decomposição mostrou que o gargalo **não era o zigzag** (29 ms)
mas `zonas_de`, que chamava `arredonda_tick` 150 mil vezes (159 ms). Medir antes de
otimizar evitou otimizar a coisa errada.

---

## 7. Limitações conhecidas do dado atual

- **Um dia utilizável** (23/11). Sem replicação, nada é conclusivo.
- **A ponte ainda é o binário antigo.** O `rpyc.Service` restrito está no código,
  mas o que roda é um `SlaveService` de outro projeto. Proteção real: bind em 127.0.0.1.
- **`ler_ticks_janela` custa 113 ms** para 500 ticks. A ponte nova
  (`exposed_copy_ticks_from`) reduziria a ~5 ms, mas exige recompilar o
  `mt5server.exe` com PyInstaller no Wine, e não há Python no prefixo.
- **O book grava ~9,6 Hz**, não 10 Hz. Com 100 ms de alvo e 48 ms de custo por
  leitura, sobra pouca margem.
- **Poder estatístico:** `n_eff` manda no desenho. Um dia não dá para nada; o alvo
  são 21–28 pregões de 1–2 h (menos horas/dia, mais dias).

---

## 8. Critério de APTO (congelado)

Um dia entra na amostra estatística apenas se cumprir **todos**:

```
flags_tick > 0 em ≥ 90% dos negócios
cobertura book/tick ≥ 80%
rtt p99 < 500 ms
≥ 100 eventos de absorção + exaustão
```

O dia 23/11, na janela 11–15, cumpre os três primeiros e tem 5.723 eventos —
**reprovou só por rtt p99 = 754 ms**, que é sintoma do poll saturado corrigido
depois. Não foi anexado ao `historico_pareado.jsonl`.

---

## 9. Perguntas abertas para a análise

1. O α de absorção (+11,7 / −10,3) sobrevive a **leave-one-day-out** quando houver
   mais dias? Um dia não permite teste.
2. A separação **dentro vs. fora da Value Area** muda o sinal? (Regime de rotação
   vs. rompimento — mecanismos diferentes, não devem ser misturados.)
3. `taxa_recomposicao_l1` distingue absorção real (recarga de lote) de simples
   consumo de fila? Implementado, **nunca medido com dado real**.
4. O zigzag com defeito congelado distorce o alvo/stop para o WIN atual? Os
   percentis p60/p30 vieram de dados de novembro; o mercado mudou.
5. Qual o horizonte mínimo em que o efeito bate o custo (7,5 pts round trip)?
6. O detector de absorção de produção (`dist_zona <= 15`) gera só **163 eventos
   num bloco de 4 h** — o filtro de zona descarta 94% dos snapshots (dist_zona
   p10 = 27,5 / p50 = 127,5 / p90 = 557,5 pts, porque o perfil do dia é
   achatado). Relaxar para `--sem-filtro-zona` gera 1.483 eventos e já produziu
   a primeira célula OOS positiva do projeto (absorção de venda, p ≥ 0,60,
   n = 82, líquido **+2,04 pts/trade**, acerto 64,6%). **Mas essa rodada usa um
   detector afrouxado, não o de produção** — não vale como validação da regra,
   só como indicação de que a direção merece ser testada com n adequado.

---

## 9.1 Backlog de features — rodada multi-dias (10–15 pregões)

A acumular antes de treinar qualquer meta-modelo. Nenhuma destas está
implementada; entram no `--dias` quando houver amostra.

### Níveis âncora institucionais e psicológicos

O preço do WIN não se move num vácuo: ele reage a referências que todo
participante vê ao mesmo tempo. Ausentes das features atuais — que olham só
microestrutura do instante.

| feature | definição | por que importa |
|---|---|---|
| `pa_d1` | Ajuste Diário de D−1 | referência de abertura e de stop institucional |
| `fech_d1` | Fechamento de D−1 | base de cálculo de variação do dia |
| `dist_pa` | `mid − pa_d1` em pts | distância ao ajuste, contínua |
| `dist_fech` | `mid − fech_d1` em pts | idem para o fechamento |

### Bandas de variação percentual

Sobre **Ajuste** e sobre **Fechamento D−1**, ambas as bases — porque o mercado
usa as duas em momentos diferentes (abertura usa o ajuste, intradiário usa o
fechamento):

```
±0,5%   ±1,0%   ±1,5%   ±2,0%
```

Para cada banda: `dist_banda` (pts até a borda mais próxima) e `dentro_da_banda`
(booleano). São 16 features se cruzadas as duas bases com as 4 bandas — candidatas
naturais a seleção L1.

### Números redondos / psicológicos

Múltiplos de **500** e **1.000 pontos** no WIN (166.500, 167.000, 167.500…).
Mecanismo: ordens limitadas e stops se aglomeram em número redondo. Features:

- `dist_redondo_500` e `dist_redondo_1000` (pts até o múltiplo mais próximo);
- `no_redondo` (booleano, `dist <= 5`, um tick).

Atenção ao testar: com o WIN a ~167.000 pontos, múltiplos de 500 ficam a cada
500 pts — no bloco de 4 h do dia 23 (amplitude 1.850 pts) haveria ~4 níveis
ativos. Isso é pouco para estimar efeito por nível; tratar como distância
contínua, não como categoria.

### Volume Profile de D−1

`POC_d1`, `VAH_d1`, `VAL_d1` — fixos durante todo o dia, calculados com o dado
do pregão anterior. Complementam o `perfil_dev` móvel, que muda de valor
conforme o dia avança.

**Cuidado de vazamento:** `POC_d1`/`VAH_d1`/`VAL_d1` só podem existir a partir do
segundo pregão da amostra, e precisam ser calculados com o dia **imediatamente
anterior na amostra** — não com um dia aleatório.

### Nota de método

Todas as features acima dependem de dado que o sistema **não coleta hoje**:
Ajuste Diário e Fechamento D−1 precisam ser lidos do MT5 (`symbol_info`) e
persistidos por dia. Sem isso, o backlog fica bloqueado — é pré-requisito da
rodada multi-dias, não consequência dela.

---

## 10. Material de referência no repositório

```
research/PLACAR.md                    balanço de tudo que foi tentado
research/ETAPA12_TETO.md              teto estatístico (R², n_eff, autocorrelação)
research/ETAPA5_AUDITORIA_DELTA.md    por que o delta não funciona como está
research/CONTROLE_PAREADO.md           método de controle por bucket
research/A9_NAO_REPRODUZ.md           a divergência não explicada
research/CHECKLIST_COLETA.md          protocolo de coleta
research/EXPERIMENTO_ML.md            resultado do experimento de barras + TB
research/meta_labeling_absorcao.py    meta-labeling sobre eventos de absorção
docs/MANUAL_ESTADO_ATUAL.md           mapa do código (633 linhas)
docs/historico_pareado.jsonl          série incremental (vazia até hoje)
```

---

## 11. Resumo em uma frase

Existe um dia de dado com agressão nativa confiável (23/11, 11:00–15:07, 2,66 M
ticks, 100% de flags, 93% de cobertura) que sugere — sem provar — que absorção de
compra precede alta e absorção de venda precede queda, com α de ~±11 pts em 15 s;
todo o resto do histórico não tem flags nativas e serve apenas para estrutura de
preço. O próximo passo é coletar 21+ pregões limpos na janela de 2 h matinais.
