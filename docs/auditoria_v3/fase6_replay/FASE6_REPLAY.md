# Fase 6 — Replay/simulação: blueprint de determinismo

Base: HEAD `5d52821`. Nothing in production altered.
Evidência: `core/replay/gerar.py`, `core/replay/wbr.py`, `core/replay/formato.py`, `core/dominio/parametros.py`, `core/aplicacao/publicar_estado.py`, `core/portas/saidas.py`, `docs/research/sim-validation-spec.md`.

## 1. Inventário real do replay

| Componente | Arquivo:linha | Estado real |
|---|---|---|
| Formato `.wbr` | `core/replay/formato.py:6-16` (`MAGIC=0x5752_424B`, `VERSAO=1`, `HEADER` 72 B, `SNAPSHOT` 28 B, `CELULA` 8 B) | existe |
| Escrita/leitura | `core/replay/wbr.py:16-72` (`escrever` atômico via `.tmp` + `os.replace`), `wbr.py:74-135` (`ler`) | existe |
| Geração a partir do banco | `core/replay/gerar.py:27-112` `carregar(dia,...)` (SQL `psycopg`, `date_bin` 1 s, `Snapshot(ts=ts.timestamp())`); `gerar.py:114-125` `_preencher_mid` | existe |
| Relógio injetável | `publicar_estado.py:20,25` `relogio: Relogio | None`, `agora=(relogio or time.time)()`; `core/portas/saidas.py:23` `Relogio = Callable[[], float]` | **existe só em `publicar_estado`**; `gerar.py` usa `dt.datetime.strptime(dia,...).replace(hour=9, minute=0, tzinfo=dt.timezone(dt.timedelta(hours=-3)))` (`gerar.py:34-36`) e não aceita relógio |
| Fake de tempo nos testes | nenhum no repo (`core/tests`, `app/tests` não existem — `PLANO_EXECUCAO.md` Onda 0) | **gap** |
| Fingerprint | **não existe** no repo (sem canonical JSON / hash de replay) | **gap** |

## 2. Blueprint de determinismo (P-DET)

Ambiente declarado (critério de aprovação):
- `PYTHONHASHSEED=0`
- `TZ=UTC`
- relógio injetado (fake) para toda chamada de tempo; proibido `datetime.now`/`time.time` fora do fake
- ordem de dicionário/set normalizada por `json.dumps(..., sort_keys=True, separators=(",",":"))`
- concorrência serializada (sem threads de coleta)

Fingerprint proposto (modelo CanonicalReference):
```
fp = sha256(canonical_json({
    "versao": "wbr-1",
    "snapshots": [ [ts, mid, compra, venda, [[lado,preco,vol], ...]] ... ],
    "trades":    [ [entrada,saida,direcao,pnl,risco,abre,fecha,dur,ordem,motivo] ... ],
    "perfil":    [ ... ],
    "config": { "intervalo_s": 1.0, "max_niveis": 10, "custos": {...} }
}))
```
- Replay 2× no ambiente declarado ⇒ fingerprint idêntico.
- Mudança material em qualquer campo acima ⇒ fingerprint muda (rejeitar golden antigo).
- Fingerprint de `escrever` binário (arquivo `.wbr`) também comparável byte-a-byte (os structs são `<` little-endian com padding fixo já em `formato.py:9-16`).

## 3. Régua de custos (verificada em `core/dominio/parametros.py`)

| Constante | Linha | Valor |
|---|---|---|
| `SPREAD_PTS` | `parametros.py:12` | `5.00` |
| `EMOL_PTS` | `parametros.py:13` | `2.56` |
| `CORRETAGEM_PTS` | `parametros.py:14` | `2.50` |
| `SLIPPAGE_PTS` | `parametros.py:15` | `0.00` |
| `CUSTO` | `parametros.py:17` | `5.00 + 2.56 + 2.50 + 0.00 = 10.06` |
| `CUSTO_SEM_SPREAD` | `parametros.py:18` | `2.56 + 2.50 + 0.00 = 5.06` |

- **Não há dupla contagem de spread na régua**: `CUSTO` soma o spread **uma vez** e `CUSTO_SEM_SPREAD` o exclui completamente (linha 18 não inclui `SPREAD_PTS`).
- Uso real: `core/aplicacao/sessao.py:273` `piso = CUSTO_SEM_SPREAD + MARGEM_ALVO_PTS` e `:426` `pnl = bruto - CUSTO_SEM_SPREAD` — a execução de produção usa a régua **sem** spread (porque `bruto` já poderia embutir o preço; declarar no teste qual das duas métricas está sendo comparada).
- Oráculo de custos: `Decimal` exato (10.06 / 5.06), conforme `docs/research/sim-validation-spec.md` §2.6/§3-F (fee schedule por venue, zero-rate baseline).

## 4. Testes do blueprint (fase 6)
| ID | Teste | Oráculo |
|---|---|---|
| R1 | replay 2× com `PYTHONHASHSEED=0`, `TZ=UTC`, clock fake | fingerprint idêntico |
| R2 | mudar 1 campo (mid/vol/side) | fingerprint diverge |
| R3 | `gerar.carregar` com dia fixo e TZ fixa -3 | `ts` determinístico (não usa `time.time()`) — confirmar que `gerar.py:34-36` é determinístico |
| R4 | custo | `Decimal("5.00")+Decimal("2.56")+Decimal("2.50")+Decimal("0.00") == Decimal("10.06")`, `CUSTO_SEM_SPREAD == 5.06` |
| R5 | sem dupla contagem | `CUSTO - CUSTO_SEM_SPREAD == SPREAD_PTS` |
| R6 | `ler(escrever(replay)) == replay` (exceto truncamento de `motivo` e `MAX_NIVEIS=10` em `gerar.py:12,76`) | round-trip |
| R7 | relógio injetável em `montar_estado` | com `relogio=lambda: 100.0`, `sem_dado_s` determinístico (`publicar_estado.py:25,68`) |
| R8 | `PYTHONHASHSEED` diferente (se rodado) | detectar uso de set/dict sem ordenação no caminho do replay (hoje nenhum em `gerar.py`/`wbr.py`) |

## 5. Gaps reais
- **Sem fingerprint no repo** — o blueprint especifica; a implementação é nova.
- **Sem relógio injetável no `replay/gerar.py`** — só `publicar_estado.py`/`portas/saidas.py:23` possuem `Relogio`.
- `gerar.py` usa constantes hardcoded `INTERVALO_S=1.0`, `MAX_NIVEIS=10` (`:10,:12`) que devem entrar no fingerprint de config.
- `motivo` é truncado a `_MOTIVO_MAX=24` (`wbr.py:10`) e `nivel` a 10 (`gerar.py:76`) ⇒ fingerprint deve usar o valor pós-truncamento.

## 6. Veredito da frente
| Critério | Status |
|---|---|
| Blueprint de determinismo (clock fake, PYTHONHASHSEED=0, TZ=UTC, fingerprint) | OK (especificado; implementação ausente = gap declarado) |
| Régua de custos alinhada às constantes reais | OK — 10.06 / 5.06 verificado em `parametros.py:12-18` |
| Dupla contagem de spread | **não há** — `CUSTO_SEM_SPREAD` exclui |
| Produção intocada | OK |

## 6. Origem do `+2.50` em `5.00+2.56+2.50+0.00=10.06` frente à régua 2.56/7.56 (esclarecimento)

- O `2.50` **não é resíduo legado nem slippage**: é `CORRETAGEM_PTS = 2.50` em `core/dominio/parametros.py:14`;
  `SLIPPAGE_PTS` é `0.00` (`parametros.py:15`). `CUSTO = SPREAD_PTS(5.00) + EMOL_PTS(2.56) + CORRETAGEM_PTS(2.50) + SLIPPAGE_PTS(0.00)` (`parametros.py:17`) = **10.06 pts**; `CUSTO_SEM_SPREAD` (`parametros.py:18`) = **5.06 pts**.
- A régua `2.56 / 7.56` do material de pesquisa (congelado `4af135a:research/pre_registro_H1.md:62,132` e `research/paralelo_teoria/area_1/notas_lacunas_area1.md:65`) é **tarifa B3**: `CUSTO_PASSIVO = 2.56` (só emolumentos/floor para ordem passiva) e `CUSTO_ATIVO = 7.56` (ativo = passivo + spread/custo de cruzar); vem de `sanitizacao.py` da pesquisa e serve de régua **de alpha** (passivo vs ativo), não como valor do `CUSTO` do core.
- Portanto não há conflito: `2.56` helo mesmo emolumento B3 considerado nas duas rég.comum; `10.06` do core = 5.00 spread + 2.56 emol + 2.50 corretagem (retail broker, não a régua B3 self-clearing) + 0 slippage; a régua de pesquisa 2.56/7.56 omite spread e corretagem de retail. `CUSTO_SEM_SPREAD = 5.06` ≠ 2.56/7.56.
- Cuidado para Fase 6: ao alinhar a régua de custos do experimento com a régua de alpha, **não usar 10.06 e 7.56 juntos** (dupla contagem). Escolher uma: (a) retail = 10.06 bruto (spread+emol+corretagem, slippage 0); ou (b) B3 passivo=2.56/ativo=7.56 com spread já embutido. O documento v3 exige Registrar qual regime.
