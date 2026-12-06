# HISTÓRICO DE RESULTADOS — tudo que foi medido, com data e condição

> Documento VIVO e **único** registro de medição. Absorve `PLACAR`, `CONTROLE_PAREADO`, `A9_NAO_REPRODUZ`, `ESTADO_CONSOLIDADO`, `ESTADO_REAL_20261120` e `RESUMO_PARA_ANALISTA` (05/12/2026). Estado: `docs/estrategia/ESTADO.md` · doutrina: `METODO-E-BECOS.md` · protocolo: `RESEARCH.md`.
> **Regra de ouro:** nenhum número é apagado; refutada fica refutada; divergência entre fontes fica com **as duas datas** (§E); dado perdido é marcado (§D).
> Marcadores: `[MEDIDO]` `[MEDIDO-n=X]` `[INFERIDO]` `[HIPOTESE]` `[REFUTADO]` `[LITERATURA]`.

## A. A9 — a estratégia e a contradição
Definição congelada: zigzag no mid, filtro 50 pts; **ALVO p60 / STOP p30** das pernadas concluídas (causal); saída por alvo/stop, 1 posição; entrada A7 (borda de zona + lado agressor). Constantes `ALVO_PCT=60 STOP_PCT=30 CUSTO=7.5 CAMPO=10 FILTRO_ZIG=50 FATOR_AGRESSAO=1.5 AGRESSAO_MIN=50 PERNADAS_MIN=8` (travadas por teste).

**Ficha original** `[MEDIDO]` nível **`B`**, 2 sessões independentes, custo 7,5 descontado:

| sessão | n | total | mediana | acerto | condição |
|---|---:|---:|---:|---:|---|
| 16/11/2026 | 91 | **+1.595** | **+52,5** | 53 % | p60/p30 fixo; 24 de 25 células positivas |
| 18/11/2026 | 48 | **+914** | **+45,0** | 54 % | 25 de 25 células positivas |

Sobrevive a custo **até 12 pts**; passo 30/60/120/240 snapshots → +1.618/+1.622/+1.636/+1.643 (sem look-ahead); custo 3/7,5/12 → +2.050/+1.622/+1.195. Grade 16/11 (stop×alvo p40–p80, com `+`): +337/+761/+1531/+1362/+1152 (alvo p40/p50/p60/p70/p80) · +296/+880/+1595/+1484/+1291 · +219/+619/+1454/+964/+364. Pernadas/p60/p30: 16/11 474/95,0/67,0 · 18/11 340/100,0/70,0. Pico muda de sessão (16/11 p60/p20; 18/11 p70/p40); filtro ótimo por hora 16/11 = 55/75/50 → **instável**. `[MEDIDO]` Concentração: 18/11, 5 maiores = **58 %**; sem eles **+512** em 42 trades (**12 pts/trade**). Definição do gatilho: entrada quando a agressão (contagem de negócios) passa de 50; não depende de candle. `[DESCONHECIDO]` persistência em ≥3 sessões.

| A9 como roda (harness, blocos ≥10 min, 10h–17h) | data | n | total | pts/op |
|---|---|---:|---:|---:|
| `a9_validos.json`, 0,15/lado | 20/11 | 51 | **−521,3** (RESUMO: −521; harness: −938,6 em 72) | **−10,22** |
| · 16/11 / 17/11 / 18/11 / 19/11 | 20/11 | 29/7/13/2 | −172,7 (**−173**) / +140,9 (**+141**) / −486,9 (**−487**) / −2,6 | −5,96 / +20,13 / −37,45 / −1,30 |
| grade alvo×stop | 20/11 | — | melhor **90/50 = +4,10 pts/op** | borda, IC cruza zero; stop 75 e 90 negativos nas 6 linhas; MAE 72,7 vs risco 67,0 |
| sem custo (`SessaoA9`) | 20/11 | 41 | +902 | **erro** `[REFUTADO]` |
| baseline 18/11 | 18/11 | 59 | **−0,2714** (**−0,271**) R/op · t=−1,56 | REPROVADO nos 5 critérios |
| 20/11, sessão do dia | 20/11 | 50 | **−703** | compra a **86 %** do range 60 s (mediana 97 %); venda 93 %/95 %. Casos: **#29 de 16/11** MFE **+78** com alvo 118 (não saiu); **#27 e #29** a **2,1 pts** um do outro; pico de agressão **4,7×** às 10:31:11, A9 comprou 10:31:14 com **1,5×** |
| `MotorA9` 16/11 / 18/11 | 01/12 | 13 / 3 | **−98,5** / **+155,5** | acerto 38 % / 67 %; `MotorA9` apagado 01/12 |
| harness integral | 20/11 | 72 | **−938,6** (**−13,04 pts/op**) | não reproduz (§D2); 72/72 do harness estendido idênticos |
| `a9h2` / hoje / mid antigo / mid certo | 20/11 | 29/21/21/16 | −172,7 / **+621,0** / **+621,0** / **+331,0** | ~60–65 / 118–75 / 118–75 / 105–70 |

Acerto 39,2 % (20 alvo/31 stop; breakeven R:R 1,47 ≈ 41 %); dur. mediana **42 s**; <60 s 63 %. `[INFERIDO]` A **direção** (p60–p70, stop largo) é o único achado a sobreviver a dado novo; como roda é `[REFUTADO]` — **compra no topo**, vício de execução, não de sinal. Decisão: p60/p30 **fixo**, não tocar por 5 sessões; reabrir só com 5+ sessões novas, `SessaoA9` reancorado e custo **10,06**.

## B. Custo — o que qualquer resultado precisa vencer
`[MEDIDO]` Spread no book: 23–26/11, 336.915 snapshots → **p50 = 5,0 pts (1 tick) em 97,1 %**, 2,8 % com 10, cauda 50. Re-medido **01/12** (série nova, 1.134 snapshots 11:26–11:57): **5,0 em 93,6 %**, 6,4 % em 10, desvio **1,23**; `symbol_info` confirma (spread 5, point 1,0, digits 0, ask−bid 5,0). `spread=10` isolado é instante, não medição.
```
CUSTO = S + E + C + 2X S=spread 5,0 · E=emol+registro 2,56 (B3) · C=corretagem 2,50 (R$0,50 ÷ R$0,20/pt, RLP BTG) · X=[NÃO MEDIDO]
```

| cenário | 20/11 (sem corretagem) | **01/12 (corrigido)** |
|---|---:|---:|
| piso teórico (mid, sem C) | 5,0 | **5,0** (não acontece a mercado) |
| otimista (X=0) | **7,6** | **10,06** |
| realista (X=half-tick) | **12,6** | **15,06** |
| pessimista (X=1 tick + R$1/ordem) | **22,6** | **25,06** |

Meia-ponta **2,5 pts**. **Break-even = 10,06 pts**; exaustão +2,65 → lacuna **−7,41** (não fecha nem no piso 5,0). Saídas: 1 ≈ **R$1,01** · 2 ≈ R$1,52 · 3/3 ≈ R$3,04;
**1 contrato não permite parcial** (invalida simulações anteriores); `executa_mercado()` consome o lado certo do book (spread já no fill) + `slippage_pts=0,5`/lado + `custo_por_contrato=0,3`; 72/72 trades do harness estendido idênticos ao original (**−938,6**).

## C. Hipóteses medidas

### C.1 Mecanismos M1–M4 (definições congeladas antes do retorno, 20/11; 60 ticks, bootstrap de dia, **8.000** reamostragens, RNG 42)

| mec | bruto 60t | IC95 | Holm | veredito |
|---|---:|---|---:|---|
| **M1** fade de agressão | **−3,61** | [−7,11; −0,11], p=0,004 | 0,0071 SIM | significativo e **NEGATIVO** → fluxo prevê continuação |
| M1 h20 / h300 | −2,06 / −4,61 | [−3,59;−1,25] / [−7,99;−1,24] | SIM / SIM | idem |
| **M2** absorção | −0,75 | [−2,21; +0,45], p=0,133 | não | **pior que placebo (−4,38 dif)** |
| **M3** continuação de fluxo | +0,58 | [−0,71; +1,91], p=0,159 | não | IC cruza zero; +2,41/−1,18 entre dias |
| **M4** reposição de book | −1,24 | — | — | sinal **inverte**: +3,79 → −8,50 → +2,89 (300t) |

p do Holm: 0,000/0,000/0,004/0,133/0,159; críticos 0,0056/0,0063/0,0071/0,0083/0,0100.
M2 por dia (h60): 16/11 −0,30/−0,76/**+0,46** · 17/11 +0,82/+0,94/−0,12 · 18/11 −2,84/−1,29/−1,56 (placebo **+3,50** > evento **−2,34**) · 19/11 −0,68/+3,63/**−4,31** (pior) — **perde em 3 de 4**. M4 por dia (20t/60t/300t/placebo): 16/11 +0,34/−0,03/+3,79/+0,09 · 17/11 −0,43/−1,28/−8,50/−0,81 · 18/11 +0,16/−2,39/+2,89/**+3,50**; 3.620 eventos; médias +0,02/−1,24/−0,61. **Encerrado.** Líquido otimista/realista/pessimista: M1 −11,21/−16,21/−26,21 · M2 −8,35/−13,35/−23,35 · M3 −7,02/−12,02/−22,02 · M4 −8,84/−13,84/−23,84. **Todos negativos.** M1 passou no Holm mas com 4 dias-cluster o IC encosta em zero — não é "robusto". Ticks fora do pregão (M1–M3 sem filtro): 17/11 **36 %**, 19/11 **74 %**, 16 e 18/11 **0 %**. M1 h60: **−3,61** simples ·
**−2,36** ponderado · **−1,34** IC [−5,33;+0,01] sem 19/11 · **−1,06** IC [−2,42;−0,18] só pregão+blocos; doc de 4 dias dá IC **[−6,72;−0,07]**.

### C.2 Exaustão (v2) — único gatilho a passar nos 3 controles, e por que não opera

| | publicado v2 (20/11) | **re-medido 01/12** |
|---|---|---|
| eventos | 762 (tratados como independentes) | **189** (1 posição por vez) |
| alpha vs controle | +3,01 | **+2,65** |
| t | **+2,82** (por evento) | **1,32** (cluster de dia) · crítico 4 dias **3,18** |
| por dia | 4/4 positivos | 6,73 · 0,22 · 10,17 · **−2,14** |

Meio spread por lado: alpha **+0,15**, t 0,44 (vs drift **+0,62**). Poder: sd **34,9** → **~2.730 eventos ≈ 58 pregões** a 47 ops/dia ("28 h em 6 dias" era ~10× insuficiente). **Veredito `[PASS]`.** `[MEDIDO]` **Não dispara em produção** (01/12): 556.544 ticks/42.000 snapshots → `DISPAROU_alta=0`, `DISPAROU_baixa=0`. Funil: 3.711 avaliadas; reprova zona (tol 15)
**3.088 (83,2 %)** (`dist_zona` p50 = **65**; perto de POC/VAH/VAL 15,8 % do dia); passa a zona **623 (16,8 %)**; queda de agressão ≤0,5 reprova **607 (16,4 %)** → passa **0 (0,0 %)**. "Agora"/"antes" diferem por poucos ticks em ~**3.950**; queda discreta devolve razão **0,5033** e dispara (teste ok). Razão de agressão 516.420 amostras: p01 **0,58** · p05 **0,94** · p50 **0,99**; só **0,84 %** ≤0,5. Regra v2 vs produção: `agr_2s` de 5 passos vs 30 s; 2 s vs 30 s; sem zona vs zona obrigatória; arma/desarma 300 s vs sem memória; disparos **89** (16 após uma por vez) vs **0**. **Regra v2 na série nova:** n=16, ±50/240 s: bruto **−6,25**, **alpha vs ctrl +0,00 (t=0,00)**, vs drift +12,50 (t=0,62), sd 51,23, −2,50 líquido de meio spread, −7,56 do custo.

### C.3 Absorção/exaustão com controle pareado (21/11) → tabela completa em `METODO-E-BECOS.md` §R1
Melhor candidato: absorção compra **fora da VA**, 30 s: +53,8 vs +10,3 = **+43,5, t=3,00** (60 s +51,4, t=2,42); 5 maiores +110/+95/+85/+80/+75; leave-3-out 30 s **+25,5** IC [−1,8;+52,9] · 60 s **+29,1** [−16,5;+74,7] — **cruzam zero**. Por dia n=5/2/6 (+10,3/+59,6/+65,8). Não é edge: n=13, 3 dias, `flags_tick=0` (lado inferido), alpha @180 s negativo em todos os cortes. Demais (60 s): absorção compra **+11,6** t=2,12 (+8,5 @30 s);
**dentro da VA +1,9** t=0,54 (zero); **+confluência +9,8** t=1,07 (não ajuda — era +8,5);
**venda −4,4** t=−0,45 (inverte: +6,7 @30 s, −7,0 @180 s); **venda fora da VA +26,2** t=2,57 @15 s e +22,7 t=2,07 @30 s (n=27); **venda+confluência −70,7** t=−2,32 @180 s;
**exaustão alta +52,1** t=2,69 (n=11, inconclusivo); **baixa +10,9** t=0,32 (+72,8 @180 s).

### C.4 Conclusões sobre a A9 (20/11, 51 trades, IC95) + números de método da rodada
`[MEDIDO]` Cobertura/tamanho por dia: 16/11 **85 %** cobertura, **169.183** snapshots, janela 6h40, **5,9 h** úteis · 17/11 **27 %**, **79.699**, 3h36, **2,7 h** · 18/11 **44 %**, **83.152**, 4h28, **2,9 h** · 19/11 **8 %**, **4.882**, 9h37, **1,8 h** (só 0,36 h de pregão) · 20/11 **0**, **0 h**; total **13,3 h** de ~28 possíveis. A9 com filtro de blocos: 5,9/2,7/2,9/2,6 h → **14,1 h**, 51 trades (29/7/13/2). `[MEDIDO]` Retorno de 60 s: **sd 69,6 pts**; **rho = +0,989** nos retornos de 60 s (≠ ρ(1) tick a tick −0,228, §D7); n_eff de **20.653 s = 116** (fator **0,006**, ~166×); poder 7,6 pts → **21 dias** (15 pts → 5,4). No M1: dia com **666 vs 210** obs pesa igual (A3, §DT-6); 19/11 **sd 109,9** vs 25–36.
Trades curtos piores: [−78;+25], p=0,31 — nulo **e** look-ahead · viés long/short: −10,3 pts/op [−64;+43], p=0,70 · horário: Kruskal-Wallis **p=0,445** (10h–11h = pior média) · R:R: falta **2 p.p.** de acerto · 18/11 outlier: sem ele **−34,4 pts em 38 trades** (problema é o conjunto) · parciais: **55 %** dos stops chegaram a **+20 pts** a favor (simulador não escrito).

### C.5 Etapas (…–20/11)

| etapa | hipótese | resultado | veredito |
|---|---|---|---|
| 7 | stop por velocidade | **−703 → −128** (**−82 %**), mínimo largo 15–25, segue negativo, inverte 17/11 | refutado |
| 8 | filtro de book na entrada | "parede oposta" não separa: **+0,4 nos dois lados** | refutado |
| 9 | agressão rel. à mediana do horário | melhor de **24** = **+6,71**; **76 % drift** (vender qualquer segundo: +3,4 a +4,2); n=105 | refutado |
| 10 | H3 subida sem participação / H4 pico | sanidade falhou nos **3** (D_MIN 50 vs movimentos 12–23) | refutado |
| 11 | vizinhos em 22 features (36.601 s) | **8 de 8: ~5 vizinhos** (pedido 200) | refutado |
| 12 | teto de previsibilidade | **R² negativo** h30/h60 (−0,003 a −0,016) | refutado |
| 13 | toque / Volume Profile | sem ganho incremental | refutado |

#1 de 18/11 (verificado): subiu **+201 pts em 30 s** com **1,23×** a agressão mediana.

### C.6 v3 — 23–26/11 (dado perdido; hipótese **post-hoc**)
Custo passivo 2,5: A passiva-todos n=828, fill 78,3 %, bruto +1,89, líq −0,61,
**alpha +2,51** (3/4 dias) · B +tarde n=384, 72,9 %, +1,60/−0,90/**+3,71** (3/4) · C +pernada fraca n=279, 68,5 %, **+4,45/+1,95/+6,63** (2/4) · D +tarde+fraca n=174, 63,8 %, +2,70/+0,20/**+5,01** (2/4). **Nenhum é achado** — o "4 de 4 positivos" da opção A cobre o drift.

### C.7 Refutadas fora do WIN — não retestar
Reversão de delta / delta prevê reversão (= bid-ask bounce, ~0 executável) · HVN/LVN, rejeição de POC, exaustão por eficiência de fluxo (sem evidência) · Volume Profile (sem ganho) · BB re-entry, RSI, volume como filtro, BB60, BB20+toque (sem edge) · gap de abertura · LSTM (gate 0,626 = moeda) · arquitetura gate+direção (0,626/0,508) · opção como veículo (spread **35,2 %**) · straddle vendido do dólar (só sobreposição, t=−0,32) · dispersão do Focus (corr **+0,07**) · zigzag tend 0/1 (**245 vs 339** pernadas, 26 pts).

`[LITERATURA]` Howard (SSRN 6350238, **6.284** eventos ES, 13 meses): value-area breakout **−2,20 ticks, t=−1,37, p=0,17**; sem 1 mês de regime −0,19 ticks, p=0,74; stop por preço **destrói valor** (12 distâncias); saída por tempo vence stop em 11/13 meses (p=0,02); seletividade máx 69 % vs ~75 % necessária. BankNifty 2507.22712: filtro de tempo de vida do book não melhora OBI. Tao 2009.14818: spoofing maior mais fundo. Xu/Gould/Howison: OLS piora acima de ~5 níveis.
**Nenhum estudo com controle mostra POC/VA retendo preço** — lacuna, não resultado.

### C.8 Alvos abertos (não é achado)

1. **Assimetria venda/compra** (etapa 9): venda > mediana precede queda, compra não precede alta; falta regressão contra o retorno do dia.
2. **Stop por velocidade** (etapa 7): reduz perda 82 %, mínimo largo 15–25.
3. **Timing de entrada** (A9): entrar no topo é vício de execução, testável como filtro.
4. **Absorção fora da VA em rompimento**: ≥10 dias, `flags_tick`, split por dia.

## D. Dados — perdidos, corrompidos, não reproduzíveis

1. **23–26/11 perdidos (01/12):** volume apagado, sem dump; sobra `eventos_validos.json` (762). **v2/v3 não reproduzem do bruto.**

2. **A9 não reproduz** (20/11, 16/11): registro 29 trades **−172,7** (alvo ~60–65, `risco_pts` **60,0–68,75**, alvo implícito 89–104) vs hoje 21 **+621,0** (118/75, corta 13:22 via `len(mids)//2` de **21.118 s**, mid 171.543) vs mid certo 16 **+331,0** (105/70). Divergência é código-vs-registro (janela, parâmetros, volume); o mid não explica; **+621 não é melhoria**. `dur` = `time.time()`: 21 trades duram 0/1/2 s, metade **0 s** (bruto +124,5); inútil, não afeta PnL; fix `abre = self._ts`. `−938,6` não se cita até regenerar.
3. **19/11 book corrompido:** só lado 1 nos níveis 5–9, lado 2 nos 0–4 — **4.882 snapshots, 4.882 sem topo**. Nunca usar (13 trades de ±100 pts atravessando lacuna). O WIN não passa **0,6 s** sem tick no pregão. Sem 19/11 a A9 é **mais negativa que −938,6**. Em amostra integral (`/tmp/a9h.json`) 19/11 contribui **13 trades e +143,1 pts** vs os 2 trades/−3 pts da versão filtrada — populações diferentes; em 19/11 valem **±100 pts** com `risco_pts` 70. Mediana entre snapshots 0,100/0,104/0,105 s (16/17/18/11) vs **2,102 s** (19/11).

4. **24/11** bateria (buraco 09:47–10:31) · **26/11** 5 lacunas (maior 09:27–09:35).
5. **Bugs:** exportação agregava `max(volume)` → **92 %** das colunas com book cruzado; setas liam `a9h2.json` (mid bugado, entrada **34 pts** fora); `pico_c` v1 recalculava a janela (etapas 11/11b); `dur` (§D2).

6. **Coleta 19/11, causa raiz:** `leitura_muda()` olhava **só o book**; book parado fechava a ponta inteira → **821** snapshots em 7 h com **18 mil** ticks chegando (**1.920** às 15h, **17.130** às 17h; 10h–15h zero); p50 2,1 s (vs 0,10 s), p99,9 **1.140 s**; **79** religamentos em 6 h (~62 s) por vigia lido como operador. Não é pausa: p50 entre ticks **0,089 s**, p99 0,22 s, p99,9 **0,52 s** (timeout 10 s = 20×; era 60 s = **115×**; p99,9 medido **0,481 s**); max 1.049–2.590 s fora do coletor. **4 correções (`81fe6b4`):** book/tick separados, reassinar só o lado caído; VIGIA ≠ OPERADOR; timeout do p99,9; versão em cada linha (`5c5c60e8e5dc`). Testes **10/10** novos, **151** sem DSN, **154** com. 7 blocos, **2** >10 min, só **0,36 h** de pregão. Auditoria: **0** nulos, **0** duplicatas, **0** book cruzado em 16–18/11; spread 5,0 em **96,5–97,5 %**.
7. **Retratações:** ρ(1)=+0,934 (janela sobreposta) → **−0,2284** (ρ2 −0,0314, ρ5 +0,0105; 219.862 obs) e derivados ("673 eventos", "fator 25–28×", "~11.000 eventos"); "A9 pré-custo −0,12 pts/op" (circular; SE 5,6); poder 20/29/83/201 (~**3,2×** baixos) → **63/92/268/644** (σ 16,9/20,4/34,8/54,0, δ=5); parcial com 1 contrato. `[MEDIDO]` ρ por série (ρ1/ρ2/ρ5): tick a tick **−0,2284**/−0,0314/+0,0105 · 30 ticks sobreposto **+0,9340**/+0,8982/+0,8021 · nível **+1,0000**/+1,0000/+0,9999. `tape-reading.md` cita ρ=0,93 como do BankNifty — **não é** (contaminado; tópicos 1–6 válidos). Custo antigo `S+E` = **7,56** (E = R$0,5122 / R$0,20/pt). A5b (02/12): sinal errado C→V **−47,4**, V→C **+56,4** (o "+26 líquidos"); pós-confirmação C→V −3,3/**alpha −34,4**, V→C +18,6/**alpha +26,4**; medianas **+0,0**/**+37,5** não acompanham; n=18 e 14.

## E. DIVERGÊNCIAS entre fontes — as duas ficam, com data

| # | número | fonte 1 (data) | fonte 2 (data) | leitura |
|---|---|---|---|---|
| DT-1 | A9 ref. 16/11 | **+1.595** n=91 (`win-estrategia`) | **+621,0** n=21 / **+331,0** n=16 (20/11) | experimentos diferentes |
| DT-2 | core novo 16/11 | **−98,5** n=13, 38 % (01/12) | **−172,7** n=29 (20/11, `a9h2`) | diff vs +1.595 = **−1.693,5**, **−78 trades** |
| DT-2b | idem 18/11 | **+155,5** n=3, 67 % (01/12) | **−486,9** n=13 (20/11) | diff vs +914 = **−758,5**, **−45 trades** |
| DT-3 | A9 total | **−521,3** n=51 (blocos ≥10 min) | **−938,6** n=72 (harness integral, não reproduz) | −938,6 não citar |
| DT-4 | custo | **7,6/12,6/22,6** (20/11) | **10,06/15,06/25,06** (01/12) | corrigido; 20/11 fica histórico |
| DT-5 | spread | **97,1 %** (336.915 snapshots) | **93,6 %** (1.134 snapshots, 01/12) | duas séries válidas |
| DT-6 | M1 h60 | **−3,61** simples (publicado) | **−2,36** ponderado · **−1,34** sem 19/11 · **−1,06** só pregão | conclusão fica mais forte |
| DT-7 | horário | **13,3 h/4 dias** · **12,4 h** (20/11) | **14,1 h** com blocos · **10,8 h** pregão real | 19/11 é lixo |
| DT-8 | 19/11 | cobertura **8 %** | **book corrompido** (auditoria) | a 2ª corrige |
| DT-9 | linhas | book **3.320.435**/tick **443.758** (RESUMO) | book **3.369.155**/tick **513.441** · audit. 3.369.215 | mesmo dia |
| DT-10 | 16/11 pts | **−173** (RESUMO) | **−172,7** (a9h2) | arredondamento |
| DT-11 | M2 placebo | dif **−4,38** (publicado) | perde **3 de 4 dias**; 19/11 dif **−4,31** | 18/11 é o dia limpo |
| DT-12 | n A9 20/11 | **50** (PLACAR) | **49** reancorados (33 compras+16 vendas) | 49 é a base |
| DT-13 | poder 15 pts | **5,4 dias** (PLACAR) | **n≈125** = 5,3 dias (METODO) | 5,3 vs 5,4 | 
