# Etapas 1 e 2 — Auditoria de schema e Volume at Price

**Data:** 20/11/2026 · **Instrumento:** WIN (WINZ26) · **Fonte:** TimescaleDB `wbl-db`, portas 5435
**Autor da medição:** perfil `dados`

> Este documento registra o que foi **medido** antes de qualquer indicador ser construído.
> Onde não há número, está escrito "não medido". Nenhuma hipótese foi testada ainda.

---

## ETAPA 1 — Schema real de `tick` e `book`

Script: `research/etapa1_auditoria_schema.py`

### 1.1 Volume: negociado ou de atualização?

| dia | ticks | vol = 0 | vol > 0 | min | max | média |
|---|---|---|---|---|---|---|
| 16/11 | 219.863 | **0** | 219.863 | 1 | 202 | 2,975 |
| 17/11 | 107.450 | **0** | 107.450 | 1 | 414 | 2,814 |
| 18/11 | 116.421 | **0** | 116.421 | 1 | 673 | 3,022 |
| 19/11 | 69.629 | **0** | 69.629 | 1 | 2.500 | 2,639 |

**`[FATO]` Não existe tick de cotação neste banco.** 100% das linhas têm `volume >= 1`.
Este feed entrega **somente negócios**. A distinção "volume de atualização vs volume negociado"
que o pedido alerta **não se aplica aqui** — todo volume é executado.

**`[CONSEQUÊNCIA]`** O Volume at Price pode ser construído direto do `tick`, sem risco de
inflar volume com atualização de book.

**`[PERDA]`** Não é possível medir pressão de cotação (quote stuffing, etc.) — não temos a
série de cotações sem negócio.

Distribuição do volume por negócio (todos os dias):

| faixa | n | % | volume total |
|---|---|---|---|
| 1 | 299.906 | 58,4% | 299.906 |
| 2 | 67.215 | 13,1% | 134.430 |
| 3 | 37.664 | 7,3% | 112.992 |
| 5 | 36.212 | 7,1% | 181.060 |
| 10 | 17.233 | 3,4% | 172.330 |
| 4 | 15.395 | 3,0% | 61.580 |

### 1.2 Agressor inferido

| lado | n | last >= ask | last <= bid | no meio do spread |
|---|---|---|---|---|
| −1 (vendedor) | 246.756 | 0 | **246.756** | 0 |
| 0 (indeterminado) | 8.555 | 0 | 0 | **8.555** |
| +1 (comprador) | 257.839 | **257.839** | 0 | 0 |

**`[FATO]` Inferência perfeita, zero contradição.** Todo tick com `lado_inferido=1` tem
`last` no ask; todo `-1` tem no bid.

| dia | % ticks sem lado | % volume sem lado |
|---|---|---|
| 16/11 | 1,49% | 1,47% |
| 17/11 | 1,61% | 1,61% |
| 18/11 | 1,63% | 1,66% |
| 19/11 | 2,20% | 1,97% |

**`[RESSALVA]`** Os 1,5–2,2% com `lado=0` caíram **dentro do spread**. Não é erro de
inferência — é ambiguidade real. **Não imputar direção**; tratar como "sem lado".

### 1.3 Timestamps

- `time_msc` presente em 100% dos ticks.
- `t_recv_ns` **100% NULO** — não há latência de rede medida.

| dia | (ts − time_msc) mín | máx | leitura |
|---|---|---|---|
| 16/11 | 180,0 min | 180,6 min | fuso |
| 17/11 | 180,0 min | 275,1 min | fuso + gaps |
| 18/11 | 0,0 min | 180,0 min | fuso (0 nos corrompidos) |
| 19/11 | 180,0 min | 201,9 min | fuso |

**`[DEFEITO]`** `time_msc` é o horário do **servidor MT5** (GMT+0); `ts` já está em BRT (UTC−3).
Os 180 min são diferença de fuso, não erro de gravação.

**`[REGRA]`** Usar **sempre `ts`** para análise intraday. Nunca misturar com `time_msc`.
Como `t_recv_ns` é nulo, **não é possível medir atraso real** broker→banco.

Intervalo entre ticks (18/11): média 0,138 s · p50 0,090 s · p99 0,185 s · máx 2.590 s · 6 gaps > 5 s.

### 1.4 Grade de preço — **defeito crítico**

| dia | preços distintos | fora da grade de 5 | meio ponto | faixa corrompida |
|---|---|---|---|---|
| 16/11 | 686 | **0** | 0 | — |
| 17/11 | 605 | **0** | 0 | — |
| **18/11** | 659 | **128** | 56 | **171.918,5 .. 171.988,5** |
| 19/11 | 137 | 0 | 0 | — |

**`[FATO]` 128 ticks têm preço fora da grade de 5 pontos**, 56 com **meio ponto**
(ex.: `171934.5`). O WIN negocia em múltiplos de 5.

**Janela exata:** 18/11, **14:45:03 → 14:46:10** — 2 minutos, faixa 171.918–171.990,
enquanto o mercado negociava em ~171.1xx. **Bloco órfão de proveniência errada.**

**`[AÇÃO]`** Filtrar `preco % 5 = 0` em toda análise. **Descartar, não corrigir.**

### 1.5 Book

**`[FATO]`** `lado 1 = ASK` (preços crescentes) · `lado 2 = BID` (decrescentes) · `nivel 0 = topo`.

| dia | lado | níveis | status |
|---|---|---|---|
| 16/11 | ask | 0–4 | ok |
| 16/11 | bid | 0–4 | ok |
| 17/11 | ask | 0–4 | ok |
| 17/11 | bid | 0–4 | ok |
| 18/11 | ask | **0–9** | **anormal** (38 snapshots com 5–9) |
| 18/11 | bid | 0–4 | ok |
| **19/11** | **ask** | **5–9** | **book inutilizável** |
| **19/11** | **bid** | **0–4** | **nunca encontra com o ask** |

| dia | snapshots | sem topo válido | cruzado | spread mediano | % spread = 5 |
|---|---|---|---|---|---|
| 16/11 | 169.183 | 0 | 0 | **5,00** | 97,5 |
| 17/11 | 79.699 | 1 | 0 | **5,00** | 96,5 |
| 18/11 | 83.152 | 38 | 0 | **5,00** | 97,0 |
| 19/11 | 4.882 | **4.882** | 0 | — | 0,0 |

**`[VEREDITO 19/11]`** Book corrompido. Ask começa no nível 5, bid termina no 4 — **os lados
nunca se encontram**. Todos os 4.882 snapshots sem topo válido.

### 1.6 Alinhamento tick × book

| dia | ticks | snapshots | ticks com book ≤5 s antes |
|---|---|---|---|
| 16/11 | 219.863 | 169.183 | 219.840 (100,0%) |
| 17/11 | 107.450 | 79.699 | 107.389 (99,9%) |
| 18/11 | 116.421 | 83.152 | 114.343 (98,2%) |
| 19/11 | 69.629 | 4.882 | 69.431 (99,7%) |

**`[REGRA]`** Ligar negócio ao book usando o **último snapshot com `ts <= ts_negocio`**.
Nunca o próximo — isso é look-ahead.

### 1.7 Tabelas auxiliares descobertas

O documento anterior dizia que `book_seg` e `trade` estavam vazias. **Não é o caso:**

| tabela | linhas | conteúdo |
|---|---|---|
| `book_seg` | 10.346 | bid/ask/mid/vol_bid/vol_ask/obi por segmento — **tem lixo** (bid=0, ask=0 em 20/11) |
| `book_delta_v2` | **1.946.778** | mudança de volume por nível: `vol_antes`, `vol_agora`, `delta`, `evento` |
| `trade` | 11 | praticamente vazia, inútil |
| `zona` | 0 | vazia |

**`[DESCOBERTA]`** `book_delta_v2` é a base para **consumo e reposição de liquidez** (Etapa 4):
1,9 M eventos com delta por preço. Cobre 16, 17 e 18/11. Eventos:
`vol_up` 885.250 · `vol_down` 612.786 · `entrou_janela` 224.371 · `saiu_janela` 224.371.

**`[ATENÇÃO]`** `entrou_janela`/`saiu_janela` são níveis entrando/saindo **da janela de 5
níveis** — não são eventos de topo nem consumo.

### Veredito da Etapa 1

| pergunta | resposta |
|---|---|
| volume é negociado? | **SIM** — não há tick de cotação |
| agressor é confiável? | **SIM** — 100% coerente; 1,6% indeterminado |
| timestamps servem? | **com ressalva** — usar `ts`, ignorar `time_msc`, sem latência medida |
| grade é de 5 pts? | **SIM, com 128 exceções** em 18/11 (descartar) |
| book serve? | **16, 17, 18 sim; 19 NÃO** |
| dá para alinhar tick↔book? | **SIM** — ≥98,2% dos ticks têm book anterior |

---

## ETAPA 2 — Volume at Price

Script: `research/etapa2_volume_profile.py` · Gráfico: `app/volume_profile.png`

**Princípio:** cada negócio carrega o volume inteiro para o preço onde ocorreu.
**Nenhum rateio, nenhuma interpolação.** Grade real de 5 pontos.

### 2.1 Perfis por sessão

| | 16/11 | 17/11 | 18/11 |
|---|---|---|---|
| negócios | 219.863 | 107.450 | 116.293 |
| volume | 654.181 | 302.336 | 350.757 |
| compra | 334.331 (51,1%) | 145.639 (48,2%) | 178.663 (50,9%) |
| venda | 310.206 (47,4%) | 151.841 (50,2%) | 166.622 (47,5%) |
| sem lado | 9.644 (1,5%) | 4.856 (1,6%) | 5.472 (1,6%) |
| **delta** | **+24.125** | **−6.202** | **+12.041** |
| preços tocados | 686 | 605 | 591 |
| POC | 171.040 | 171.100 | 169.270 |
| VAH | 172.065 | 172.045 | 170.800 |
| VAL | 170.300 | 170.390 | 168.585 |

### 2.2 O perfil é MUITO plano — achado metodológico

| dia | top 1 preço | top 10 | top 50 | top 200 |
|---|---|---|---|---|
| 16/11 | 0,7% do volume | 5,7% | 23,1% | 64,1% |
| 17/11 | 1,0% | 7,3% | 25,3% | 69,0% |
| 18/11 | 0,9% | 7,8% | 28,2% | 69,0% |

**`[FATO]` Nenhum preço concentra mais de 1% do volume diário.** São necessários
**~200 preços** para cobrir 65% do volume.

**`[CONSEQUÊNCIA]`** A Value Area de 70% cobre **51–65% de todo o range do dia**
(1.655 a 2.215 pontos). Como "zona de referência" para tape reading, ela é **larga demais
para ser operável** — qualquer stop de 50–90 pts fica dentro dela.

**`[NÃO É ERRO]`** O range de 3.430 pts em 16/11 é real: o preço caiu de 173.550 para
170.120 ao longo do dia, numa tendência de baixa. Não é dado corrompido.

**`[RECOMENDAÇÃO]`** Se o objetivo é "região de referência" para absorção/exaustão,
**usar HVN e o POC**, não a Value Area. A VA deste instrumento, em dia de tendência,
não delimita área de equilíbrio.

### 2.3 HVN / LVN

Critério endurecido: HVN exige volume ≥ 2× a média **e** vizinhança de ±3 preços
monotônica em direção ao pico. Isso reduz o número a regiões, não a picos isolados.

| dia | HVN | LVN |
|---|---|---|
| 16/11 | 170330, 170520, 170955, 171010, 171040, **171380**, **171420**, 172305 | 22 preços |
| 17/11 | 170940, 171075, 171100, 171175, 171520, 171540, 171595, 171615, 172945, 173090 | 15 preços |
| 18/11 | 169080, **169270**, 169295, 169325, 169565, 171095 | 20 preços |

### 2.4 Perfil congelado × dia seguinte

| perfil de | aplicado a | POC | VAH | VAL | % tempo na VA | abriu na VA? |
|---|---|---|---|---|---|---|
| 16/11 | 17/11 | 171.040 | 172.065 | 170.300 | 72,4% | sim |
| 17/11 | 18/11 | 171.100 | 172.045 | 170.390 | 37,7% | sim |
| 18/11 | 19/11 | — | — | — | — | inelegível |

**`[OBSERVAÇÃO]`** O dia abre dentro da VA de ontem (2 de 2 casos), mas o tempo na VA
varia de 37,7% a 72,4%. Com n=2 não há conclusão — só a descrição.

### 2.5 Developing profile — sem look-ahead

Calculado a cada 2 h usando **somente** ticks com `ts <= instante`.

| dia | hora | POC | VAH | VAL | vol acum | preço | preço dentro da VA? |
|---|---|---|---|---|---|---|---|
| 16/11 | 11:00 | 172.305 | 173.045 | 171.835 | 195.488 | 171.590 | **NÃO** |
| 16/11 | 13:00 | 171.380 | 172.330 | 170.890 | 387.825 | 171.070 | sim |
| 16/11 | 15:00 | 171.040 | 172.305 | 170.445 | 612.951 | 170.255 | **NÃO** |
| 17/11 | 10:00 | 171.100 | 171.560 | 170.390 | 218.180 | 172.405 | **NÃO** |
| 17/11 | 12:00 | 171.100 | 172.045 | 170.390 | 302.336 | 173.100 | **NÃO** |
| 18/11 | 12:00 | 169.565 | 170.940 | 169.415 | 226.312 | 169.550 | sim |

**`[FATO]` O POC developing é estável, mas o preço o abandona na maior parte do tempo.**
Nos 6 instantes medidos, o preço estava fora da VA em 4. Em dia de tendência o POC fica
para trás — o que é esperado e **não** é sinal.

---

## O que ainda NÃO foi feito

- Nenhuma hipótese foi testada. Nenhum threshold foi escolhido.
- Absorção e exaustão (Etapa 3) não foram medidas.
- OFI, queue imbalance e consumo/reposição (Etapa 4) não foram calculados —
  `book_delta_v2` está identificado como a fonte, mas não foi usado ainda.
- Nenhum custo foi aplicado a nada (não há retorno para custear ainda).

## Correções que valem para qualquer etapa seguinte

1. Filtrar `last % 5 = 0` — descarta 128 ticks corrompidos de 18/11.
2. Excluir 19/11 por inteiro (book corrompido + after-market).
3. Usar `ts`, nunca `time_msc`.
4. Book ao negócio: último snapshot com `ts <= ts_negocio`.
5. Não usar Value Area como "zona de referência" neste instrumento — usar POC/HVN.
6. Tratar `lado=0` como ausente, não imputar.
7. `t_recv_ns` nulo impede medir latência real — declarar isso em qualquer conclusão
   sobre custo de execução.
