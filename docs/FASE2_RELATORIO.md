# Fase 2 — Relatório

**Data:** 21/11/2026 · **Commit:** `c44df10`

## Placar

| tarefa | status |
|---|---|
| Fase 1 · Tarefa 3 (fonte única) | ✅ fechada |
| F2·1 `copy_ticks_from` na ponte | ✅ |
| F2·2 cursor sem perda em rajada | ✅ |
| F2·3 flags nativas de agressão | ✅ |
| F2·4 leilão não silenciado | ✅ |

**Testes:** Python **219 passed** (era 180) / **3 failed** = `pydantic`, pré-existente
· TypeScript **127/127** · `tsc` limpo.

---

## Fase 1 · Tarefa 3 — fonte única

`dominio/a9.py` é a oficial. `estrategia.py` agora só reexporta:

```python
from .dominio.a9 import (
    amplitude_percentual, arredonda_tick, decisao_entrada,
    pct, zigzag, zonas_de,
)
from .dominio.parametros import (
    AGRESSAO_MIN, ALVO_PCT, CAMPO, CUSTO, FILTRO_ZIG, ...
)
```

- `test_paridade_js.py` importa de `winbookcore.dominio.a9`
- JS de referência corrigido: `tend = 0`/`tend >= 0` → `tend = 1`/`tend > 0`
- **4 testes reescritos** — eles fixavam o zigzag defeituoso (ex.: "serra perfeita não gera pivô nenhum")

**Medido no fixture:** JS antigo = 245 pernadas, domínio = 339. Agora os dois dão 339, com p60/p30 idênticos.

---

## F2·1 — `copy_ticks_from` na ponte

```python
def exposed_copy_ticks_from(self, symbol, from_epoch_s, count, flags):
    import MetaTrader5 as mt5
    ticks = mt5.copy_ticks_from(symbol, int(from_epoch_s), int(count), int(flags))
    return _converte_ticks(ticks)
```

O ndarray do numpy **não cruza o RPyC**. Se cruzasse, iterar 2000 trades no Linux custaria 2000×8 ≈ 16 mil round-trips. A conversão acontece dentro do Wine.

---

## F2·2 — cursor sem perda

**O defeito substituído:**
```python
if t.time_msc == ant:   # 2 negócios no mesmo ms -> o segundo some
    continue
```

**Agora** (`dominio/cursor_fita.py`): dedup por `(time_msc, last, volume_real, flags)` com **contador de ocorrências**. Dois negócios genuinamente idênticos no mesmo ms entram os dois.

`desde()` recua 1 s para o último ms conhecido vir na janela.

O `ThreadTick` mantém o caminho de polling como fallback explícito (com warning) para fonte que não tenha `copy_ticks_from`.

**Teste da rajada:** 5 negócios no mesmo `time_msc`, 2 com preço e lote idênticos → captura 100%, zero duplicata no poll seguinte.

---

## F2·3 — flags nativas

```python
if (flags & TICK_FLAG_BUY) and (flags & TICK_FLAG_SELL):  -> 0   # leilão/cross
if flags & TICK_FLAG_BUY:                                 -> +1
if flags & TICK_FLAG_SELL:                                -> -1
# senão -> lado_inferido(last, bid, ask)
```

16 testes, incluindo `flags=56` → +1, `flags=88` → −1, `flags=120` → 0, `flags=0` → fallback.

---

## F2·4 — leilão não silenciado

**Antes:** `if bid >= ask: return None` — apagava abertura e fechamento.

**Agora:** o snapshot passa e carrega `em_leilao`. `aplicar_snapshot` registra no estado, **não** alimenta a sessão:

```python
if em_leilao:
    self.estado.n_leilao += 1
    return False        # mas o snapshot JÁ está em estado.snapshot
```

---

## ACHADO que precisa de atenção

Descobri um caso onde a agressão fica **errada**, e ele está documentado em teste:

> **Book cruzado + tick SEM flags** → o fallback por preço produz lado falso.

Teste concreto: `last=170.000`, `bid=170.010`, `ask=170.005` → o fallback devolve **−1**. Mas não houve agressão nenhuma; é leilão.

**Consequência prática:** no histórico atual (`flags_tick = 0` em tudo) e durante leilão, o `lado` do tick não é confiável. Medir Delta em leilão exige filtrar antes.

Com as flags preenchidas o problema desaparece. **Mas isso só vale a partir da próxima coleta** — os 513 mil ticks existentes têm `flags_tick = 0`.

---

## Validação end-to-end

Coletor real contra `PonteFalsa` por 3 s:

```
TICKS: 6 | SNAPS: 30
erros: []
distribuicao lado: {1: 5, -1: 1}
flags distintos: [32, 64]
```

Flags chegando, lados classificados pela marca do servidor, zero erro.

---

## Pendências

1. **`instrumentacao` sem produtor** — tabela existe, ainda ninguém grava nela.
2. **Histórico com `flags_tick = 0`** — Delta dos 3 dias antigos segue sendo inferência, não medição.
3. **Rajada real não testada no MT5** — a `PonteFalsa` simula; a validação definitiva é a próxima coleta, segunda-feira.
