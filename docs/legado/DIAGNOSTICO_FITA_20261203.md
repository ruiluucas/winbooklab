# Diagnóstico da fita — 03/12/2026, mercado aberto

Os 7 achados da revisão foram verificados no código atual. Cinco são
verdadeiros como escritos; dois citam nomes de outra versão mas o problema
existe. Este arquivo guarda o MEDIDO, não o suposto.

## A. Saturação de COUNT_TICKS — CONFIRMADO, e é o padrão, não a exceção

MEDIDO ao vivo (WINZ26, 03/12/2026 ~09:10, mercado aberto), 60 s de fita:

```
total ticks na janela : 20.000 (tetô da consulta, truncou)
segundos distintos    : 26
por segundo           : p50 = 544 | p95 = 1827 | max = 2318
segundos acima de 150 : 24 de 26  (92%)
segundos acima de 500 : 16 de 26
maior rajada          : 2.318 ticks num único segundo
```

E o efeito direto, medido:

```
count=150  -> 150 ticks, msc únicos = 5, repetidos = 145
count=2000 -> 993 ticks no mesmo segundo
perda      -> 15,3% num único segundo saturado
```

O cursor pede `agora - 1 s`. Com o lote cheio, `novos()` filtra por
assinatura+contagem, então não DUPLICA — mas o lote é re-lido e os
negócios além do 150º não chegam. Quando a janela avança, ficam para trás.

Conclusão: `COUNT_TICKS = 150` está abaixo do p50 (544). Não é borda.

## B. Reconexão com `esquecer()` — CONFIRMADO no código

`coletor.py:363`, ramo `except ErroDeFonte`: `self.cursor.esquecer()`
zera o cursor; a consulta seguinte começa em `agora - 1 s`. Negócios do
intervalo em que a ponte esteve fora NÃO são recuperados, e nada registra
o buraco. `tick_ok` volta a `True`.

## C. `ts` = horário de recebimento — CONFIRMADO

`adaptadores/mt5.py:219` e `:321`: `Tick(ts=datetime.now(BRT), ...)`.
A tupla do MT5 TEM `t_time` e `time_msc`; o código usa o relógio local.
Afeta agrupamento por segundo, agressão, volume agressivo e alinhamento
com o book.

## D. Ausência de negócio confundida com falha — CONFIRMADO no código

`COPY_TICKS_TRADE` só traz negócios. Lote vazio pode ser mercado parado.
O mecanismo já incrementa `_silencioso_junto` em lote vazio e lança
`ErroDeFonte` acima de `SILENCIO_MAX_LOTES` (120). Mas `_sucesso()` zera
`self.falhas` a cada poll, então o contador de 3 falhas não acumula com
respostas vazias — a inconsistência que a revisão aponta.

## E. Assinatura do book não validada — CONFIRMADO

`mt5_cliente.py:159-161`: `symbol_select` e `market_book_add` são chamados
e o retorno é IGNORADO. Ponte devolve `[]` quando `market_book_get` dá
`None`, e `vivo()` considera `[]` resposta válida. Conexão "viva" sem
assinatura.

## F. Book unilateral descartado — CONFIRMADO

`mt5_cliente.py:603`: `if not bids or not asks: return None`.
O adaptador tem intenção explícita de aceitar um lado (leilão), mas nunca
recebe: o cliente já descartou antes.

## G. Âncora do relógio do servidor — CONFIRMADO, e explica fita vazia

`bridge/server.py:428`, `exposed_agora_servidor`:

```python
t = mt5.symbol_info_tick(symbol)
if t is not None and t.time:
    return int(t.time)
return int(time.time())
```

Devolve o timestamp do ÚLTIMO TICK, não o relógio atual.

MEDIDO: `symbol_info_tick.time` = 06:07:45; relógio local = 09:08.
Defasagem 10.800 s = 3 h exatas. `copy_ticks_from(agora-1s)` buscava um
instante 3 h no futuro em relação aos ticks -> **0 ticks**.

Prova: `local-3h-2s` -> 150 ticks (lote cheio); `local-2s` -> 0.

Ou seja: a fita parou de chegar, e a causa NÃO era o mercado.

## Ordem de correção proposta

1. **G** (âncora) — sem âncora correta, tudo o mais mede errado.
2. **A** (saturação) — com número: p50 544 vs teto 150.
3. **B** (buraco na reconexão) — perda histórica silenciosa.
4. **C** (ts evento vs recebimento) — distorção temporal.
5. **D** (heartbeat vs atividade) — reconexão falsa.
6. **E** (assinatura do book) — coleta "conectada" sem dado.
7. **F** (book unilateral) — leilão.
8. Métricas de descarte/conversão — torna perda observável.

## Pendente por decisão do usuário

`AutoTrading` no terminal MT5: ligar apenas quando a estratégia estiver
validada. Até lá, a medição do `comment` preservado fica bloqueada —
o script `research/mede_comment_mt5.py` está pronto e espera.
