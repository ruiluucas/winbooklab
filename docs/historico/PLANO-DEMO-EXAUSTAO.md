# Plano de ativação da conta demo — `SessaoExaustao` + telemetria

Documento de projeto. **Nada aqui foi editado no código.** Base de referência:
commit `249c8dc`, inspeção read-only de `adaptadores/mt5.py`, `mt5_cliente.py`,
`aplicacao/sessao.py`, `aplicacao/decidir_entrada.py`, `infra/wiring.py`,
`bridge/server.py`, `core/sql/01-schema.sql`.

---

## 1. `SessaoExaustao` + wiring

### 1.1 Por que uma classe nova e não estender a A9

A `SessaoA9` carrega decisões da A9 — zonas por POC, percentis p60/p30, trava
de pernada. A Exaustão v2 não usa zona nenhuma (medido: `risco_pts=None` nos
trades reais). Enfiar a Exaustão dentro dela faria conviver dois modelos de
entrada com o mesmo `passo()`, e o `_gerencia` de uma contaminaria a outra.

**Classe irmã, com a mesma interface**, e o `wiring` escolhe por config.

### 1.2 `aplicacao/sessao_exaustao.py`

```python
"""Exaustão v2 ao vivo. Sem rede, sem banco, sem relógio real."""

from __future__ import annotations
import datetime as _dt
from dataclasses import dataclass

@dataclass(frozen=True)
class ParametrosExaustao:
    """TODOS os parâmetros vêm daqui. Nenhuma constante do módulo.

    POR QUE DATACLASS E NÃO CONSTANTES DE MÓDULO
        Em `research/` os parâmetros são globais (`M.ALVO_PTS = 50`,
        `COOLDOWN_S = 180`). Isso já causou divergência entre o backtest e o
        código que o usuário lê: a grade de escala parecia rodar 240 s de
        horizonte quando `mede()` lia `HORIZONTE_S` do módulo. Injetar por
        objeto elimina a classe inteira do erro — o valor que a sessão usa é o
        que foi passado, e é o mesmo que o replay viu.
    """
    # ── gatilho (microestrutura)
    desacelera: float = 0.5          # M.DESACELERA
    # ── trava espacial
    cooldown_s: float = 600.0
    cooldown_faixa: float = 80.0
    cooldown_afrouxa: float = 50.0
    # ── geometria de saída (V2-Rev validado em 08/12)
    alvo_pts: float = 150.0
    stop_pts: float = 75.0
    horizonte_s: int = 900
    # ── execução
    latencia_execucao_ms: int = 100
    # ── janela operacional (trava de horário)
    hora_ini: _dt.time = _dt.time(9, 30)
    hora_fim: _dt.time = _dt.time(16, 0)
    # ── proteção nativa (ver §2)
    sl_tp_nativo: bool = True
    folga_nativo_pts: float = 50.0   # margem além do stop local
    # ── custo (só para contabilidade paper)
    custo_pts: float = 5.06


class SessaoExaustao:
    """Estado + decisão da Exaustão v2. Não envia ordem: devolve o evento."""

    def __init__(self, simbolo: str, parametros: ParametrosExaustao,
                 modo: str = "paper", relogio=None) -> None: ...

    # ── entrada de dados
    def ao_tick(self, ts, last: float, volume: float, lado: int) -> None: ...
    def ao_livro(self, snap) -> None: ...

    # ── laço
    def passo(self) -> list[dict]:
        """Devolve 0..1 evento de intenção. NUNCA mais que uma posição.

        EVENTOS
            {"tipo": "entrar", "direcao": +1|-1, "preco_sinal": float,
             "ts_sinal": ts, "stop_pts": float, "alvo_pts": float,
             "horizonte_s": int}
            {"tipo": "sair", "motivo": "alvo"|"stop"|"tempo",
             "preco_sinal": float, "ts_sinal": ts}
        """

    # ── consulta
    @property
    def posicao(self) -> dict | None: ...
    def dentro_da_janela(self, ts) -> bool: ...
```

### 1.3 Regras que a classe precisa garantir (e testar)

| regra | por que importa |
|---|---|
| **1 posição por vez** | medido: somar até 7 posições simultâneas inflou o resultado em 20/11 (+3,01 → +2,65) |
| **`<=` e não `<` na ocupação** | entrar no mesmo tick da saída é sobreposição; já produziu bug neste projeto |
| **trava de horário `09:30–16:00`** | sem ela, o gatilho dispara no leilão e em pré-abertura |
| **relógio do dado, não `time.time()`** | no replay de outro dia, `time.time()` adiou o fill para o futuro (0 execuções medidas) |
| **`modo="paper"` nunca envia** | cadeado documentado da A9 |

### 1.4 `infra/wiring.py` — mudança mínima

```python
# config nova (default preserva o comportamento de hoje)
ESTRATEGIA: str = "a9"        # "a9" | "exaustao"

# em montar(...)
if config.estrategia == "exaustao":
    from ..aplicacao.sessao_exaustao import (ParametrosExaustao,
                                             SessaoExaustao)
    params = ParametrosExaustao(                 # valores do config, não literais
        cooldown_s=config.exa_cooldown_s,
        cooldown_faixa=config.exa_cooldown_faixa,
        alvo_pts=config.exa_alvo_pts,
        stop_pts=config.exa_stop_pts,
        horizonte_s=config.exa_horizonte_s,
        latencia_execucao_ms=config.latencia_execucao_ms,
    )
    sessao = SessaoExaustao(config.simbolo, params, modo=config.modo,
                            relogio=relogio_dado)
else:
    sessao = SessaoA9(config.simbolo, modo=config.modo,
                      latencia_execucao_ms=config.latencia_execucao_ms)
```

A `DecidirEntrada` já consome `executor` e não muda: ela recebe o evento e
chama `executor.enviar(...)`. **Nenhuma alteração nela.**

---

## 2. Proteção nativa no `order_send`

### 2.1 O problema medido

`mt5_cliente.envia_ordem()` monta hoje:

```python
req = {"action": 1, "symbol": sym, "volume": float(volume), "type": tipo,
       "price": float(preco), "deviation": 20, "magic": int(magic or 20261118),
       "comment": ..., "type_time": 0, "type_filling": 2}
```

**Sem `sl`, sem `tp`.** Stop e alvo vivem só em `SessaoA9._gerencia`. Se o
processo morrer ou a ponte cair com posição aberta, **o MT5 fica com posição
sem stop** — não há nada no servidor para socorrer.

### 2.2 Assinatura proposta (retrocompatível)

```python
def envia_ordem(self, etapa, direcao, volume, preco, simbolo=None,
                magic=None, ident=None,
                stop_pts: float | None = None,
                alvo_pts: float | None = None,
                folga_pts: float = 0.0):
    """`sl`/`tp` OPCIONAIS no payload.

    `stop_pts`/`alvo_pts` em PONTOS, convertidos com `point` do símbolo
    (`symbol_info().point`; medido = 1.0 no WIN). Omitidos -> payload igual
    ao de hoje, comportamento idêntico (por isso é retrocompatível).

    `folga_pts` empurra o `sl` nativo ALÉM do stop local. É o que evita a
    corrida: se os dois estão no mesmo preço, o servidor pode fechar antes
    de o gerenciamento local perceber, e o motivo registrado vira "stop do
    servidor" quando era do gerenciamento — contabilidade ambígua.
    """
    pi = self._simbolo_info(simbolo or self.simbolo)
    ponto = float(getattr(pi, "point", 1.0) or 1.0)
    req = {..., }  # os campos de hoje
    if stop_pts is not None:
        d = -1 if direcao > 0 else 1          # sl fica contra a posição
        req["sl"] = round(preco + d * (stop_pts + folga_pts) * ponto, 2)
    if alvo_pts is not None:
        d = 1 if direcao > 0 else -1
        req["tp"] = round(preco + d * alvo_pts * ponto, 2)
    return self.envia_ordem_crua(req)
```

### 2.3 A decisão que eu recomendo: contingência, não espelho

Duas opções, e elas não são equivalentes:

| opção | `sl` no servidor | risco |
|---|---|---|
| **A. espelho** | igual ao stop local (75 pts) | corrida: servidor fecha o mesmo nível que o gerenciamento faria; o motivo registrado fica ambíguo |
| **B. contingência** | stop local **+ folga** (75 + 50 = 125) | a perda máxima sobe para 125 pts **apenas quando o gerenciamento falha** |

**Recomendo B.** O `sl` nativo nunca deveria ser o mecanismo normal de saída —
ele existe para o cenário em que o gerenciamento local *não roda*. Com folga
de 50 pts, o pior caso é −125 pts numa situação que hoje seria **posição
descoberta até o fim do pregão**.

O número que decide a folga: **quanto tempo o core leva para perceber uma
queda de 50 pts**. Se o `passo()` roda a cada 100 ms e o WIN move 50 pts em
< 100 ms raramente, folga de 50 é folgada. **Não medido ainda** — sai da
telemetria de §3 nos primeiros dias de demo.

### 2.4 Validar `type_filling` na Clear demo — **não presumir**

Hoje é `2` (IOC). A Clear pode exigir `FOK` (0) ou `RETURN` (1).

```python
# teste de uma vez, na demo, sem posição útil em jogo:
for filling, nome in ((0, "FOK"), (1, "RETURN"), (2, "IOC")):
    r = cliente.envia_ordem_crua({... volume=0.01, type_filling=filling ...})
    print(nome, r.get("retcode"), r.get("comment"))
```

| retcode | leitura |
|---|---|
| 10009 | aceito |
| 10030 | `Unsupported filling mode` — este não serve |
| 10004/10006 | rejeição de preço, não de filling |

**O que decide:** o primeiro `retcode == 10009`. Se todos derem 10009, manter
IOC (já é o histórico) e registrar os três. **Isto é medição, não escolha.**

---

## 3. Tabela `execucao` no TimescaleDB

### 3.1 DDL

```sql
-- EXECUCAO: o que a estrategia pediu x o que a corretora entregou
--
-- POR QUE UMA TABELA E NAO COLUNAS EM `trade`
--   `trade` guarda o resultado do BACKTEST. Aqui e o que aconteceu no
--   MUNDO: o preco do sinal (mid no instante da decisao) e o preco de fill
--   (o que o servidor devolveu em `order_send`). A diferenca entre os dois e
--   o SLIPPAGE REAL, que nunca foi medido neste projeto — todos os custos
--   usados ate hoje sao modelados (5,06 pts), nao observados.
--
--   Guardar separado permite reprocessar o backtest com o custo MEDIDO em
--   vez do modelado, sem tocar no historico.
CREATE TABLE IF NOT EXISTS execucao (
    ts              timestamptz  NOT NULL,   -- instante do SINAL
    symbol          text         NOT NULL,
    estrategia      text         NOT NULL,   -- 'exaustao' | 'a9'
    direcao         smallint     NOT NULL,   -- +1 compra, -1 venda
    etapa           text         NOT NULL,   -- 'entrada' | 'saida'
    motivo          text,                    -- 'alvo'|'stop'|'tempo'|NULL

    sinal_ts        timestamptz  NOT NULL,
    fill_ts         timestamptz,
    latencia_ms     integer,                 -- fill_ts - sinal_ts

    preco_sinal     double precision NOT NULL,
    preco_fill      double precision,
    slippage_pts    double precision,        -- (fill - sinal) * direcao

    volume          numeric(10,2),
    retcode         integer,
    comment         text,
    ticket          bigint,
    ident           text,                    -- client-side order id (idempotencia)

    -- gap no coletor durante a ordem (§3.3)
    gap_ticks_max_s double precision,
    servidor_ocupado boolean
);

SELECT create_hypertable('execucao', 'ts', if_not_exists => TRUE,
                         chunk_time_interval => INTERVAL '7 days');

CREATE INDEX IF NOT EXISTS execucao_ts_idx ON execucao (ts DESC);
CREATE INDEX IF NOT EXISTS execucao_estrategia_idx
    ON execucao (estrategia, ts DESC);
-- idempotencia: o mesmo `ident` nao pode gravar duas vezes
CREATE UNIQUE INDEX IF NOT EXISTS execucao_ident_uidx
    ON execucao (ident) WHERE ident IS NOT NULL;
```

**Por que `chunk_time_interval` de 7 dias** e não 1: são ~100 linhas/mês
contra milhões de ticks. Compressão por chunk de 1 dia fragmentaria à toa.

### 3.2 O que cada campo responde

| campo | pergunta que fecha |
|---|---|
| `latencia_ms` | o `order_send` cabe na janela de decisão? |
| `slippage_pts` | **o custo de 5,06 subestima ou superestima?** — nunca medido |
| `retcode` | IOC/FOK/RETURN: qual a Clear aceita? rejeição por preço? |
| `gap_ticks_max_s` | a ordem na mesma conexão travou o coletor? |
| `servidor_ocupado` | quanto o gate TRABALHO recusou? |

### 3.3 Medir o gap do coletor — a parte difícil

O risco é real: `order_send` e `copy_ticks_from` **compartilham a conexão RPyC**
(`ExecutorMT5(app.fonte_tick)`) e o `order_send` é classe TRABALHO no gate da
ponte (teto 40 s).

```sql
-- Para cada execucao, o maior buraco de ticks nos 10 min ao redor dela:
--   se o order_send travou o coletor, o buraco aparece AQUI.
SELECT e.ident, e.latencia_ms, e.gap_ticks_max_s
FROM execucao e
WHERE e.ts >= now() - interval '1 day'
ORDER BY e.gap_ticks_max_s DESC;
```

```sql
-- controle: o buraco existe em horários SEM execução? (senão não é culpa da ordem)
SELECT date_trunc('minute', ts) AS min,
       max(ts) - min(ts)        AS janela,
       count(*)                 AS ticks
FROM tick
WHERE symbol = 'WINZ26' AND ts::date = current_date
GROUP BY 1 ORDER BY 3 ASC LIMIT 20;
```

**O teste que decide** é pareado: buraco médio nas janelas *com* `order_send`
contra janelas *sem*, na mesma hora. Buraco grande nas duas = é o MT5, não a
ordem (já observado: o MT5 trava em varredura, e é ele, não a ponte).

---

## 4. Ordem de execução

| # | passo | bloqueia o quê |
|---|---|---|
| 1 | `ParametrosExaustao` + `SessaoExaustao` + testes (1 posição, janela) | nada — puro, sem rede |
| 2 | `--estrategia exaustao` no wiring | passo 1 |
| 3 | `sl`/`tp` opcionais em `envia_ordem` + teste de payload | nada |
| 4 | Tabela `execucao` (migration) | nada |
| 5 | Teste de `type_filling` na demo (**medir**, não presumir) | demo ligada |
| 6 | Demo com `MT5_ALLOW_TRADING=1`, volume mínimo, `sl_tp_nativo=True` | 1–5 |
| 7 | 5 pregões de demo medindo `slippage_pts` e `gap_ticks_max_s` | 6 |
| 8 | Recalcular o backtest com o custo **medido** | 7 |

O passo 7 é o que decide se os +28,37/op do fixo sobrevivem: **ele foi medido
com custo modelado de 5,06.** Se o slippage real for 8 pts, o resultado cai
para +25,4 e ainda sobra. Se for 30, morre.
