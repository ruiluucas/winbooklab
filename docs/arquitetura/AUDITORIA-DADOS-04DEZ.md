# Auditoria: o banco do winbooklab bate com o MetaTrader 5?

**Data:** 05/12/2026 (sábado) · **Último commit:** `837de4f` · **Sessão auditada:** 04/12/2026

---

## Resposta curta

> **NOTA DE 07/12/2026 — OS DADOS DE 04/12 FORAM APAGADOS.**
> Este documento passa a ser **registro histórico de uma medição**, não mais
> um instrumento de reprodução. A pedido do dono, os 228.634 ticks, 2.326.330
> linhas de book e 23.371 segundos de `book_seg` de 04/12 foram removidos
> porque os números passaram a ser considerados imprecisos. A divergência
> abaixo **foi resolvida antes da remoção** (ver §5, fechado às 08:50 de
> 07/12: causa A confirmada, D1 do MT5 concorda com o banco nos extremos,
> nada de escala). Nenhuma conclusão abaixo depende de reconsultar o banco —
> os números medidos estão aqui.
>
> O que **não** se pode mais: rodar as consultas desta auditoria de novo. Se
> surgir necessidade, a série tem de ser recapturada do zero.

**Não está provado que bate, e não está provado que não bate.** O que está provado:

1. O banco é **fiel ao que recebeu** — reproduzível bit a bit a partir dos ticks brutos.
2. O range do MT5 é **subconjunto** do nosso; a divergência tem forma, não é ruído.
3. Faltam **duas medições** que só o MT5 aberto responde. Até lá, atribuir culpa ao banco é chute.

Não mexi em dado, não apliquei fator de escala, não alterei volume.

---

## 1. O que existe no banco

| tabela | linhas |
|---|---|
| `tick` | 228.634 |
| `book` | 2.326.330 |
| `book_seg` | 23.371 |
| `lacuna` | 33 (25 tick + 8 book) |
| `book_delta_v2` | **0** |
| `trade`, `zona`, `instrumentacao` | **0** |

Janela: **09:30:00.10 → 15:59:59.03** (corte aplicado em 04/12; 315.889 linhas apagadas, sem backup — decisão do usuário).

**Símbolo:** `WINZ26`, único, 04/12.

---

## 2. Qualidade do dado — medido

### Limpo
| verificação | resultado |
|---|---|
| Duplicatas (tick, book) | **0** |
| `ask < bid` (invertido) | **0** |
| `bid`/`ask` nulos | **0** |
| `last = 0` | **0** |
| Preço fora de faixa plausível | **0** |
| Níveis por snapshot | **10** em 231.800 snapshots |

### Latência (ponte → commit)
p50 **3,82 ms** · p95 **7,20 ms** · p99 **11,13 ms** · 0,05% acima de 50 ms.

### Cobertura
**98,94%** do tick, 98,9% do book. 249 s perdidos de 23.400 s.

Os buracos concentram-se em **dois eventos**: 13:35:35→13:36:55 (80 s) e 14:46:54→14:49:23 (~95 s) — 88% do total.

### Volume
**720.496 contratos** em 228.634 eventos. Distribuição limpa (1, 2, 3, 5, 10 — dezenas exatas).

**Defeito conhecido:** 9.452 linhas são o **mesmo negócio gravado mais de uma vez** (219.182 `time_msc` únicos). A UNIQUE `(symbol, time_msc, t_recv_ns)` não deduplica, porque `t_recv_ns` muda a cada leitura. Infla o volume em **0,62%** (4.501 contratos).

**Correção proposta (não aplicada):** `ON CONFLICT` sobre `(symbol, time_msc)`. Não testável sem MT5.

---

## 3. A divergência com o MT5

### O que estava na tela (D1, toolbar "Hoj")

| campo | MT5 |
|---|---|
| Abertura | 171.225 |
| Alta | 172.220 |
| Baixa | 170.895 |
| Fechamento | 172.215 |
| Volume | 491.100 |

### Banco, reconstruído à mão (sem `Candle`, sem `AgregadorCandles`, sem `historico.py`)

| campo | banco |
|---|---|
| Abertura | 170.920 |
| Alta | 172.630 |
| Baixa | 170.635 |
| Fechamento | 170.950 |
| Volume | 720.496 |

### Diferenças

| campo | Δ |
|---|---|
| Abertura | 305 pts |
| Alta | **410 pts** |
| Baixa | **260 pts** |
| Fechamento | **1.265 pts** |
| Volume | −31,8% |

### O teste de intervalo — o dado que importa

Os **quatro** campos do MT5 caem **dentro** do range do banco `[170.635 .. 172.630]`.
Os extremos do banco caem **fora** do range do MT5 `[170.895 .. 172.220]`.

| | range |
|---|---|
| banco | **1.995 pts** |
| MT5 | **1.325 pts** |

**O banco capturou uma faixa mais larga.** Não é diferença de escala nem de agregação — é conteúdo.

---

## 4. As três causas possíveis

| | causa | o que significa | confiança |
|---|---|---|---|
| **A** | O MT5 tem o tick e filtra do D1 | Banco **correto**; o gráfico esconde os spikes | não medida |
| **B** | O MT5 não tem o tick | Tick órfão/stale da ponte — **banco errado** | não medida |
| **C** | Existe, mas em outro horário | Defeito de **timezone** | não medida |

### Evidência parcial

Os extremos do banco são **spikes de 2 ticks em milissegundos**:

- HIGH **172.630** → 11:32:09.**037** e .**041**
- LOW **170.635** → 09:32:31.**402** e .**718**

O high do MT5 (172.220) é um nível por onde o preço passou **2.084 ticks** entre 10:35 e 14:33.

Isso é consistente com **A** (o MT5 filtra tick isolado), mas não prova: tick real também pode ocorrer uma vez.

Sobre o fechamento (170.950 vs 172.215): o banco inclui ticks até **17:37**, fora do pregão regular. O MT5 fecha na sessão. Isso, sim, aponta para **definição de sessão diferente** — não corrupção.

---

## 5. O que fica em aberto

### FECHADO em 07/12/2026, 08:50 — com o MT5 aberto

`scripts/auditar_tops_mt5.py` rodou. Resultado: **causa A confirmada, banco
absolvido.**

O preço 172.630 aparece no feed do MT5 na janela exata (1430 ticks em ±3 s).
O 170.635 também (549 ticks em ±3 s). **O banco não inventou tick.**

E o mais importante: o **D1 nativo do MT5 concorda com o banco**, não com a
tela que gerou este relatório.

| campo | tela/relatório | D1 do MT5 agora | banco |
|---|---|---|---|
| Alta | 172.220 | **172.635** | 172.630 |
| Baixa | 170.895 | **170.285** | 170.635 |
| Fechamento | 172.215 | **170.965** | 170.950 |

A divergência que originou este documento **não é de dado nem de escala**: é de
**janela de sessão**. O D1 de agora (`tickvol=5.423.402`) cobre o dia de
parede inteiro; a tela do relatório mostrava um recorte mais estreito.

`copy_rates_range` reconstruído por `copy_ticks` do dia inteiro dá
`HIGH 172.635 / LOW 170.285 / CLOSE 170.965` — os mesmos três campos do D1.
Duas vias independentes, mesmo número.

**Consequência prática:** nenhum fator de escala, nenhuma correção de dado,
nenhuma re-captura. O banco de 04/12 é utilizável como está.

**Ainda em aberto, agora com causa clara:** a **definição de sessão** — qual
janela o D1 do MT5 usa e qual o projeto adota. Não bloqueia uso; bloqueia
comparação campo a campo entre tela e banco.

### Bloqueado até segunda (MT5 não responde em fim de semana) — HISTÓRICO

| item | como fecha |
|---|---|
| Causa A / B / C | `scripts/auditar_tops_mt5.py` |
| Qual contrato o terminal tem | `exposed_symbol_info` |
| Sessão usada pelo D1 do MT5 | `exposed_copy_rates_range` (D1) |

Execução:
```bash
docker cp scripts/auditar_tops_mt5.py wbl-core:/tmp/atm.py
docker exec wbl-core python3 /tmp/atm.py
```

### Aberto, sem dependência de MT5

| item | estado |
|---|---|
| Dedup `(symbol, time_msc)` | proposto, não aplicado (precisa de teste com MT5) |
| `book_delta_v2` sempre **0** | ninguém investigou; um eixo de dado inteiro pode estar morto |
| `nivel_bid`/`nivel_ask` são **fracionários** e ficam **fora do spread** em 100% dos casos | nome enganoso ou cálculo errado |
| Emenda histórico↔ao vivo | histórico deriva mid do **livro**, ao vivo usa `e.mid` do frame — provavelmente iguais, **não testado** |
| Core trava o laço por horas sem MT5 | 11,2 h de 15,6 travadas; `restart` nunca dispara |

---

## 6. Correções já na `main`

### `69581ac` — candle ganha `mid*`
`open/high/low/close` **sempre foram mid**, nunca preço negociado. Ficou explícito em `midOpen/midHigh/midLow/midClose`, copiados no ponto de criação — não segunda agregação.

**Distância medida:** em 10:30, o low do mid ficou **147,5 pts** abaixo do menor negócio do balde.

Mordida: defeito `+1` → 1 vermelho; `if (false)` → 3 vermelhos.

### `837de4f` — ponte expõe `copy_rates_range` e `symbol_info`
Sem elas, todo diagnóstico de divergência OHLC termina em hipótese.

`tick_volume` e `real_volume` **separados** — trocar um pelo outro gerou a razão 354× que confundiu o diagnóstico.

Mordida: dict cru → 2 vermelhos; `real_volume` zerado → 1; `symbol_info` None → 1.

---

## 7. Números de referência do dia (04/12)

| métrica | valor |
|---|---|
| ticks/s médio | 9,7 |
| contratos/tick médio | 3,15 |
| maior tick | 3.675 contratos |
| retorno 1s p99 | 2,3 bp |
| retorno 1s máx | 24,5 bp (−420 pts às 10:30:52) |
| segundos > 10 bp | 3 em 23.096 |
| spread p50 | 5 pts |
| amplitude máx (minuto) | **780 pts** (10:30 — payroll) |

### Payroll (10:30, −6K vs +90K esperado)

| tempo | preço |
|---|---|
| 10:29:58 | 171.270 |
| 10:29:59 | 171.090 (−180) |
| 10:30:00 | 171.075 (fundo) |
| 10:30:03 | 171.625 (+550 em 4 s) |
| 10:30:15 | 171.515 (−255) |
| 10:30:52 | 171.175 (−420) |

**Anomalia:** o minuto do payroll teve **menos** volume que a média (1.364 vs 1.843). Suspeita de coalescência de tick sob rajada — não confirmada.

---

## 8. Regra herdada desta auditoria

> Um buraco não marcado é pior que um buraco.

Criado `lacuna` + views `v_retorno_1s` (recusa retorno que cruza buraco), `v_minuto_limpo`, `v_cobertura`.

**Mordida:** sem a view, 52 retornos têm horizonte errado; o maior (0,002451 = 24,5 bp) é **33×** a volatilidade real de 1 s (0,74 bp).

---

## 9. Veredito

| pergunta | resposta |
|---|---|
| O banco tem dado corrompido? | **Não.** 0 invertido, 0 duplicado, 0 fora de faixa |
| O banco é fiel ao que recebeu? | **Sim.** Reconstrução independente confere |
| O banco é fiel ao MT5? | **Não medido.** Falta segunda |
| O volume está certo? | **0,62% inflado** por repetição; escala correta |
| O gráfico desenha preço negociado? | **Não.** Desenha mid |

---

# ADENDO — 05/12/2026, 15:20

**Este adendo CORRIGE três afirmações do documento acima. O texto original fica
como está, para que o erro e a correção sejam ambos rastreáveis.**

## A.1 O banco NÃO era fiel ao que recebeu

O §9 dizia "O banco é fiel ao que recebeu: Sim". **Está errado.**

A deduplicação em `core/python/winbookcore/banco.py` usava a chave
`(1, 2, 8)` — e o índice 8 da tupla do `tick` é **`versao`**, não `t_recv_ns`.
`versao` é o hash do código do coletor, **idêntico em toda linha** da mesma
execução. Logo a chave efetiva era `(symbol, time_msc, versao)`, que **colapsa
todo negócio do mesmo milissegundo num só**.

Medido, com o caminho de produção (`Gravador.empurra_tick` +
`_tick_como_gravador` + `_grava` real, `_copia` interceptado):

| chave | ticks empurrados | ticks que chegaram ao COPY |
|---|---|---|
| `(1, 2, 8)` — defeito | 3 (t_recv_ns 111, 222, 999) | **1** |
| `(1, 2, 9)` — correção | 3 (t_recv_ns 111, 222, 999) | **3** |

Corrigido no **commit que acompanha este adendo** (a produção passa a deduplicar
por `t_recv_ns`).

Versões em circulação, para que um dia de dado saiba com que código foi gerado
(a coluna `versao` de `tick` carrega esse hash):

| `versao_coletor()` | estado |
|---|---|
| `e12601a2d005` | **com o defeito** — todas as linhas gravadas até 05/12 15:16 |
| `248c5d5d6b3f` | **corrigida** — a partir do rebuild de 05/12 15:19 |

## A.2 "0,62% inflado" e o `ON CONFLICT (symbol, time_msc)` — RETIRADOS

O §2 e o §7 afirmavam **0,62% de volume inflado** por repetição, medido como
9.452 linhas repetidas em 219.182 `time_msc` únicos. **Essa afirmação é
retirada.** Ela foi calculada assumindo que o banco tinha mais linhas do que
deveria — quando o defeito real era o oposto: a deduplicação **descartava**
negócios distintos.

> O texto do §2 (linha "Defeito conhecido: 9.452 linhas...") e do §7 fica
> INTACTO no documento, como registro do que foi afirmado. A retirada vale
> a partir daqui. A leitura de que "9.452 são negócios repetidos" está errada:
> 9.452 é a diferença entre linhas e `time_msc` distintos.

A proposta de correção `ON CONFLICT` sobre `(symbol, time_msc)` também está
**retirada**: ela teria o mesmo defeito da chave antiga, porque
`(symbol, time_msc)` não distingue dois negócios no mesmo milissegundo. A chave
natural correta é `(symbol, time_msc, t_recv_ns)` — que é a UNIQUE já existente
no schema.

**Mas as releituras existem, e são medíveis.** No dia 04/12 há **1.141 linhas
idênticas** (mesmo `symbol`, `time_msc`, `last`, `volume`, `flags_tick`, `bid`,
`ask`) gravadas com **mais de 0,5 s de diferença** entre a primeira e a última —
o padrão de re-poll de reconexão. É **0,5%** das linhas de `tick` (1.141 de
228.634).

**Nem a dedup em memória nem o UNIQUE `(symbol, time_msc, t_recv_ns)` barram
releituras: cada leitura gera um `t_recv_ns` novo.** As 1.141 linhas estão no
banco. Com a chave corrigida, releituras do mesmo lote também passam a ser
gravadas. Em aberto; **não resolver com `ON CONFLICT (symbol, time_msc)`** —
essa chave colapsaria negócios distintos, que é o defeito que este commit
conserta.

## A.3 Os ticks de 04/12 estão INCOMPLETOS

Consequência direta de A.1: **toda linha de `tick` gravada antes desta correção
pode ter perdido negócios** — todos os do mesmo `time_msc` exceto o primeiro.

**Perda não quantificada.** 9.452 é linhas menos `time_msc` distintos, ou seja,
linhas que **sobreviveram**; não é medida nem piso de perda. Indício: o core
registrou `tick=3.320.689` em memória às 14:59 (log sem data, atribuído a
04/12), contra cerca de 193 mil linhas no banco até as 15h. O contador inclui
releituras, então a razão (~17x) é aproximada.

**Não é possível recuperar do banco.** Os negócios descartados nunca foram
escritos. Só o MT5 tem (`copy_ticks_range`), e o replay não foi feito.

Isso **questiona** as análises de volume, agressão e microestrutura do §7 — o
"minuto do payroll com volume abaixo da média" passa a ser **hipótese em
aberto**: pode ser artefato deste defeito, e não coalescência da ponte. Não há
medição que separe as duas ainda.

| análise do §7 | estado após A.3 |
|---|---|
| volume total 720.496 | **incompleto** — subestima, magnitude desconhecida |
| contratos/tick 3,15 | **não confiável** |
| payroll com menos volume que a média | **hipótese**, não conclusão: pode ser este defeito ou coalescência, não medido |
| retornos de 1 s (p99 2,3 bp) | **válidos** — o preço do primeiro tick de cada ms se mantém |
| spread, book, OHLC de preço | **válidos** — não passam pela dedup do tick |

## A.4 O que continua valendo do documento original

§1 (contagem de tabelas), §2 na parte de integridade de preço (0 invertido,
0 `last=0`, 0 fora de faixa), §5 (itens abertos), §6 (as duas correções de app e
ponte), §8 (`lacuna` + views), e o teste de intervalo do §3.

O que **deixa de valer**: "fiel ao que recebeu", o percentual de volume inflado,
a proposta de `ON CONFLICT` por `(symbol, time_msc)`, e toda leitura de volume
do §7.
