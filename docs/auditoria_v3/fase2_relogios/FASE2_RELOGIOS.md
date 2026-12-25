# Fase 2 — Relógios (WBL-005): tabela canônica + matriz de testes determinísticos

Base: HEAD `5d52821`. Evidência lida no código real; nada de produção alterado.
Status do defeito: **confirmado no código** (WBL-005).

## 1. Tabela canônica de relógios (verificada)

| Campo (repo) | Onde é produzido (linha real) | Relógio / origem | Semântica | Garantia esperada | Comparabilidade |
|---|---|---|---|---|---|
| `time_msc` (Tick); `Snapshot.ledge` não tem timestamp — o book usa `ts` | `core/dominio/mercado.py:51` (campo); `core/adaptadores/mt5.py:202` `time_msc=msc`; `core/mt5_cliente.py:384,391,408` `int(t["time_msc"])` | **venue (origem)** | horário do evento informado pela corretora (ms) | **pode chegar fora de ordem**; ordenação de eventos pela origem usa este campo | comparável entre dias/sessões (epoch ms) |
| `ts` | `core/dominio/mercado.py:11` (Snapshot) / `:49` (Tick); `core/adaptadores/mt5.py:98` (snapshot) e `:201` (tick): `ts=datetime.now(BRT)` com `BRT = timezone(timedelta(hours=-3))` (`mt5.py:10`) | **ingestão (wall-clock do processo)** | momento em que o adapter recebeu/leu o dado | não retrocede *se* o relógio de parede do host for monotônico no intervalo; **não é** horário do evento | comparável só dentro da máquina (sujeito a NTP/ajuste) — **mistura wall-clock com dado de venue** se usado como `event_time` |
| `t_recv_ns` (Snapshot/Tick) | `core/dominio/mercado.py:12,57`; `core/adaptadores/mt5.py:199-200` `agora_ns=time.perf_counter_ns(); recv=agora_ns + (int(seq) if seq else 0)` | **monotônico local** (`perf_counter_ns`) | tempo de recepção no domínio monotônico do processo | ordena duração dentro do **mesmo processo/boot**; **NÃO é timestamp absoluto** | **NÃO comparável entre processos nem após reinício**; gravado em schema de wall-clock `core/banco.py:49,62,71` e `core/sql/01-schema.sql:12` (sem conversão) |
| `t_ponte_ns` | `mercado.py:13,58`; `mt5.py:100` (snapshot) e `:206` `t_ponte_ns=agora_ns` | `perf_counter_ns` da chamada à ponte | instante da ponte no mesmo domínio monotônico | idem `t_recv_ns`: só diferença para RTT no mesmo processo | não comparável entre processos |
| `t_commit_ns` | `mercado.py:14,59`; `mt5.py:100` (snapshot) `t_commit_ns=t1`; `mt5.py:206` (tick) `t_commit_ns=recv` | monotônico local | commit local (no adapter) | idem | não comparável entre processos |
| `rtt_ponte_ns` | `mercado.py:15,60`; `mt5.py:100` `t1-t0`; `mt5.py:207` `self.ultimo_rtt_ns` (calculado em `mt5.py:122` `perf_counter_ns()-t0`) | duração monotônica | latência local ponte | só diferença entre dois `perf_counter_ns` do mesmo processo | duração, não timestamp |
| `server_time` | **não existe campo no schema/domínio**; função `FonteMT5.agora_servidor()` (`mt5.py:210-218`) chama `ClienteMT5.agora_servidor()` (`mt5_cliente.py:273-274`, `self._chama("agora_servidor", self.simbolo)`); único chamador: `core/adaptadores/coletor.py:225` | relógio do servidor | referência operacional, sujeita a ajuste | **não é persistido** como coluna; sem contrato de monotonicidade | não usar como event_time |
| `recovery_time` / `backfill` | **não existe campo dedicado**; o backfill reusa `Tick.ts` (ingestão de agora, `mt5.py:201`) e `time_msc` original; `core/adaptadores/mt5.py:182-195` `ler_ticks_range` → `_normaliza_linha`; `mt5.py:197-208` `tick_de_linha` | marcação de recuperação | recuperação não substitui o horário original | `time_msc` preserva o evento; `ts` volta a ser ingestão corrente | produto: `ts` de backfill fica "do agora" e **não** do evento |
| `relogio` injetável | `core/replay/gerar.py:34-36` usa `dt.datetime.strptime(...).replace(hour=9, minute=0, tzinfo=dt.timezone(-3))` (TZ fixa) e `core/aplicacao/publicar_estado.py:25` `agora=(relogio or time.time)()` | fakes de teste | no replay/fixtures | injeção existe só nesses pontos | adapter MT5 chama `datetime.now(BRT)` direto (`mt5.py:98,201`) — **sem relógio injetado** |

### Confirmações de código relevantes
- `core/adaptadores/mt5.py:98`: `Snapshot(ts=datetime.now(BRT), t_recv_ns=t1, ...)`.
- `core/adaptadores/mt5.py:201`: `Tick(ts=datetime.now(BRT), symbol=self.simbolo, time_msc=msc, ...)`.
- `core/adaptadores/mt5.py:199-200`: `perf_counter_ns()` e `recv=agora_ns + (int(seq) if seq else 0)` (offset por seq dentro do mesmo lote).
- `core/dominio/mercado.py:49-61`: `Tick` has `ts`, `time_msc`, `t_recv_ns`, `t_ponte_ns`, `t_commit_ns`, `rtt_ponte_ns`, `flags_tick` — nenhum campo `recovery_time`/`server_time`.
- `core/banco.py:48-51,67-82`: colunas `ts timestamptz`, `time_msc bigint`, `t_recv_ns bigint` etc.; `DDL_INDICES_UNICOS` `tick_natural_uidx ON tick (symbol, time_msc, t_recv_ns, ts)` (`banco.py:146-147`); `core/sql/01-schema.sql:27-28` sem `ts` na chave única.
- `core/adaptadores/coletor.py:225`: `ler = getattr(self.fonte, "agora_servidor", None)` — única leitura de `server_time`.
- Uso de `snap.ts.timestamp()` como chave de agregado (`core/aplicacao/coletar_snapshot.py:139-140`) e base de "agora" (`:179-181`) — mostra por que `ts` de ingestão precisa ser monotônico na ordenação.
- `core/portas/fonte_mercado.py`: `FonteDeMercado` só expõe `abrir/fechar/ler_book` (não declara `agora_servidor`); a porta não tem contrato de relógio.

## 2. Matriz de testes determinísticos (P-TEMPORAL)

| Caso | Entrada controlada | Assertiva falsificável | Oráculo | Observação |
|---|---|---|---|---|
| T1 atraso de entrega | dois ticks com mesmo `time_msc` e `ts` de ingestão crescente | ordenação do feed usa `time_msc`, não `ts`; `ts` não retrocede | ordem por `time_msc` ↔ linha lida | `ts` é ingestão |
| T2 atraso com relógio de ingestão ajustado | `ts` não monotônico (fake clock para trás) | detectar violação de `ts` monotônico no mesmo domínio | presença de quebra explicitada (não silenciosa) | adapter hoje não injeta clock |
| T3 backfill | `time_msc` antigo, `ts` = agora; chamada `ler_ticks_range` | `time_msc` original preservado; `ts` marcado como ingestão | diferir de atual (event_time ≠ ingest_time) | `mt5.py:182-208` |
| T4 `t_recv_ns` entre processos/reinício | `t_recv_ns` de duas execuções/fakes | **não ordenar nem comparar** `t_recv_ns` entre processos; só diferença no mesmo processo | `perf_counter_ns` é domain local | campo persiste em schema wall-clock — documentar |
| T5 `server_time` | `agora_servidor()` retorna 0/ajuste | não usar `server_time` como `event_time` | função é opcional e 0 em erro (`mt5.py:210-218`) | não persistido |
| T6 recovery | ticks recuperados com `ts` de backfill | `recovery_time` não substitui `time_msc`; estado não perde marca de recuperado vs observado | distinguir observado/recuperado | relacionado a WBL-001/002 (P-RECOVERY) |
| T7 relógio injetável no adapter | monkeypatch/fake `datetime.now(BRT)` | `ts` determinístico nas fixtures | injeção inexistente hoje → gap declarado | futura fase; não afirmar cobertura |
| T8 ordenação por relógio apropriado | feed com `time_msc` fora de ordem | zero inversão na ordenação por `time_msc`; nenhum uso de `ts` como chave de evento | `time_msc` campo `mercado.py:51` | P-TEMPORAL |

## 3. Divergências/gaps reais (não inventar)
- **`server_time` e `recovery_time` não têm coluna/campo no domínio** — o schema (`core/sql/01-schema.sql`) e `Tick`/`Snapshot` não os carregam; `server_time` só existe como função consultada em `coletor.py:225`.
- Adapter MT5 usa `datetime.now(BRT)` **direto** (`mt5.py:98,201`), sem relógio injetável; é requisito de teste (T7) ainda não implementado.
- `t_recv_ns` (`perf_counter_ns`) é gravado em colunas `bigint` ao lado de `ts timestamptz` em `core/banco.py`/`core/sql/01-schema.sql` sem conversão nem marca de domínio → mistura de relógio (WBL-005 já registra).
- Chave única de tick diverge entre `core/sql/01-schema.sql:27-28` (`symbol,time_msc,t_recv_ns`) e `core/banco.py:146-147` (`+ ts`) — relevante para dedup/replay determinístico.

## 4. Veredito da frente
| Critério | Status |
|---|---|
| Tabela canônica de relógios verificada em código | OK (com campos reais e linhas) |
| Matriz de testes determinísticos | OK (8 casos, com oráculo e lacunas declaradas) |
| Campos `server_time`/`recovery_time` existem no domínio? | **NÃO** — gap declarado |
| Relógio fake injetável no adapter MT5 | **NÃO existe hoje** — gap declarado |
| Produção intocada | OK |
