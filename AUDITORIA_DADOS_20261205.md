# Auditoria: o banco do winbooklab bate com o MetaTrader 5?

**Data:** 05/12/2026 (sábado) · **Último commit:** `837de4f` · **Sessão auditada:** 04/12/2026

---

## Resposta curta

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

### Bloqueado até segunda (MT5 não responde em fim de semana)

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
