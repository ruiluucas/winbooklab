# WINBOOKLAB — Estado consolidado para análise

**Data do documento:** 23/11/2026 · **auditado em 24/11/2026**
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

### 4.1 Controle pareado por bucket de 30 min — dias 23/11 e 24/11

**AUDITADO em 24/11/2026.** Os números que estavam aqui antes (n=2.964, absorção de
compra +14,9 em h60) **não são reproduzíveis** com o código no disco e foram
substituídos. Script: `scripts/controle_pareado_microestrutura.py`, 50 controles
por evento, semente 20261121, mesmo dia e mesmo bucket de 30 min, exclusão ±180 s.

#### Absorção de compra

| horizonte | 23/11 alpha (t, n=2.191) | 24/11 alpha (t, n=3.572) |
|---|---|---|
| 15 s | **+11,6** (10,60) | +0,9 (1,39) |
| 30 s | **+12,3** (8,27) | +1,3 (1,40) |
| 60 s | **+13,7** (6,85) | +0,9 (0,66) |
| 180 s | **+41,3** (11,00) | −1,3 (−0,49) |

```
# 23/11
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \
  scripts/controle_pareado_microestrutura.py --dias 23

# 24/11 — janela do buraco de bateria excluída ANTES da detecção
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \
  scripts/controle_pareado_microestrutura.py --dias 24 --excluir 09:47-10:31
```

**NÃO REPLICA.** Fortíssima em 23/11, ausente em 24/11 até 60 s. Comportamento de
dia, não de mecanismo.

#### Absorção de venda

| horizonte | 23/11 alpha (t, n=2.097) | 24/11 alpha (t, n=3.674) |
|---|---|---|
| 15 s | −9,2 (−8,06) | **−4,2** (−6,47) |
| 30 s | −7,6 (−4,70) | **−6,6** (−6,86) |
| 60 s | −3,7 (−1,75) | **−6,6** (−4,85) |
| 180 s | **+16,7** (+4,47) | +5,7 (+2,01) |

**REPLICA em 15–30 s** nos dois dias com t forte. A inversão em 180 s também aparece
nos dois, mais fraca em 24/11. É o padrão mais consistente encontrado até aqui.

#### Leitura obrigatória

- O alpha de venda (−6,4 a −10,1) é **bruto** e o custo de round trip é **7,5 pts**:
  em 15 s o sinal **não paga** o custo; em 30 s e 60 s a margem é de 2,6 e 1,4 pts.
- A inversão em 180 s aparece nos dois dias: absorção de venda é sinal de queda
  curta e de alta depois.
- O recorte por Value Area (24/11) é o mais forte: venda **dentro da VA** dá
  −6,8 / **−14,7** / −12,1 em 15/30/60 s (t −7,2 a −10,7).
- **Dois dias não são edge.** Nada aqui autoriza operar. Serve para decidir o que
  medir quando houver 10–15 pregões limpos.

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
   consumo de fila? **MEDIDO em 24/11/2026** — ver 9.2.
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

## 9.2 Medições de 24/11/2026 (auditadas)

### `taxa_recomposicao_l1` — medido pela primeira vez

Base: 96.678 snapshots de `book` do dia 24/11 (janela inválida 09:48–10:30 excluída).

**Como se comporta:** em 61,1% dos passos o preço do bid não anda, e nesses a fila
**cresceu** 53.811 vezes contra 4.268 de consumo. Reposição real (fila > 0 com preço
parado) em 9.379 passos no bid. O ask repõe quase o dobro: 19,1% dos passos contra
9,7% do bid. **68,7%** dos passos "sem preço andar" tiveram reposição real.

**Resposta à pergunta 3: SIM, a métrica distingue** recarga de lote de consumo de
fila — a implementação está correta.

**Mas não tem poder preditivo** (Spearman contra deslocamento do mid em 30 s):

| métrica | ρ |
|---|---|
| `rec_bid` | −0,107 |
| `rec_ask` | −0,007 |
| `rec_b − rec_a` | −0,004 |
| baseline (autocorrelação do mid) | −0,142 |

Nenhuma bate o baseline trivial. Ressalva: 1 dia, 282 buckets, book a ~10 Hz é
grosso demais para capturar recarga real de lote. Não enterrar a métrica sem book
mais rápido e mais dias.

### Absorção com `--sem-filtro-zona` no dia 24 — negativo

Base: 802.578 ticks, 54.972 snapshots, janela 11:00–12:31. POC 168.040 / VAH 168.385
/ VAL 167.515. 557 eventos (compra 279 / venda 278).

| lado → trade | modelo | p | n | acerto | líq/trade |
|---|---|---|---|---|---|
| compra → LONG | Logística L1 | 0,50 | 68 | 47,1% | −8,75 |
| compra → LONG | LightGBM | 0,50 | 27 | 48,1% | −8,89 |
| venda → SHORT | Logística L1 | 0,50 | 71 | 47,9% | −7,99 |
| venda → SHORT | LightGBM | 0,55 | 21 | 38,1% | −12,98 |

Acerto ~47–48% = moeda justa. Precisão 0,479 = taxa base 0,479: **o modelo não
filtra nada**, prevê "operar" em 100% dos casos. O +2,04 pts/trade (n=82) do dia
23 **não se replicou**.

---

## 9.3 Pendências e próximos passos (decidido em 24/11)

- **NÃO ajustar parâmetros** (`AGRESSAO_MIN_ABSORCAO`, `JANELA_EVENTO_S`,
  `TOLERANCIA_ZONA`) nem tocar em `core/` até haver 10–15 pregões limpos. Com 2
  dias, qualquer corte fino mascara o comportamento real em vez de revelá-lo.
- **NÃO limitar trades por dia** (ex.: "máx. 10/dia"): com n≈20 eventos o
  erro-padrão (~18 pts) só enxergaria alpha acima de ~36 pts, escondendo efeitos
  reais de ~10 pts.
- **Acumular pregões limpos** na janela 09:00–11:00 (e o resto da sessão, se
  possível), com o notebook **na tomada**.
- Declarar janelas inválidas em documento próprio antes de qualquer análise —
  ver `docs/JANELA_INVALIDA_20261124.md`.

---

## 9.4 Backlog de features — rodada multi-dias (10–15 pregões)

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
