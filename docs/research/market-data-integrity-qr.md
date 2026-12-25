# Market-data integrity validation & LOB reconstruction: mechanisms, blind spots, applicability to B3 WIN via MT5

Evidence levels: **A** = verifiable against a published reference implementation/specification with exact code; **B** = verifiable only up to a stated convention/parameterization; **C** = self-consistency/invariant only; **D** = design convention, no external oracle.

Scope: how real systems detect or fail to detect sequence gaps, stale data, out-of-order/duplicate events, timestamp-domain problems, snapshot+incremental inconsistency, recovery after disconnect, and how to reconcile two reconstructions. Every finding carries source URL, mechanism, what it detects, what it cannot, and applicability to a B3 WIN tick-by-tick feed fed via the MT5 Python bridge (`winbooklab`: `bridge/`, `core/adaptadores/mt5.py`, `core/adaptadores/coletor.py`, `core/dominio/cursor_fita.py`, `core/dominio/recuperacao_fita.py`, `core/dominio/mercado.py`).

---

## 0. Headline

- **Transferable today (Level A):** (a) HftBacktest two-clock validation (`exch_ts` vs `local_ts`, monotonicity + positive latency) -> applies to `time_msc` vs receive time; (b) NautilusTrader `BookSync` phase machine + `stale()` + `book_check_integrity` -> "unsynced book must not publish", crossed-book check, monotonic stale deadline; (c) the "verify maintained book against a separate truth/reconstruction" oracle pattern (`BookStreamChecker::verify`, LOBSTER message->book replay, VMS).
- **Not transferable from any of these (no such signal exists in the source):** venue sequence-number gap detection, snapshot+delta seam checks, venue checksums. MT5 provides only `time_msc` + flags on trades and untimed `BookInfo` level snapshots.
- **Repo gaps verified in code (2026-12-24):** `ts` is ingest wall-clock while `time_msc` is venue time; `t_recv_ns` is `perf_counter_ns` mixed into a wall-clock schema; `tick_natural_uidx` cannot catch re-ingested duplicates because `t_recv_ns` changes per write; `confirmar()` advances coverage even on 0-tick backfill; `book_delta_v2` is unwritten dead schema; no checksum/monotonicity check exists in the collector path.

---

## 1. Reference implementations, pinned refs

| # | System | Pinned revision | License |
|---|---|---|---|
| N | NautilusTrader (`live` book sync, `BookStreamChecker`, adapters) | `08931438ebda8f4c1b269ada0b3c7b8b999b0a57` (2026-12-25) | LGPL-3.0 |
| H | HftBacktest (data validation, fusion, collector) | `5f3ec40b2afb764e0fea112f941ed85523ef4e88` (2025-12-23) | MIT |
| A | ABIDES-JPMC (`abides-markets`) | `f9cbe51342b7dedd9587e4e069040d68a5c6477f` (2023-12-13) | Apache-2.0 (repo) |
| L | LOBSTER data specification | live page, retrieved 2026-12-24 | commercial data |
| M | MQL5 / MetaTrader 5 Python integration docs | live pages, retrieved 2026-12-24 | proprietary docs |
| V | Verified Limit Order Book (VMS) | arXiv:2612.29770v2 (2026-12-17) | preprint |

---

## 2. Mechanisms table (what each detects / cannot detect)

### 2.1 Sequence/gap detection

**NautilusTrader `BookSync` lifecycle** — [crates/live/src/book/sync.rs](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/live/src/book/sync.rs) · **Level A**
- Mechanism: per-book phase machine `Waiting -> Synced(position) -> Recovering`; `gap()` is called on a sequence gap, on an incremental while unsynced, or on an invalid snapshot. Output suppressed until an accepted snapshot restores the book. `gap()` returns `Recover` when no running recovery/deadline owns the book, else `Suppress`; `claim()` gives one owner per episode. `accept_snapshot` rejects snapshots while a subscription write is pending. `reset_on_reconnect` restarts sync. Snapshot waits are bounded by deadlines (`arm_deadline`/`take_expired`).
- Detects: gap in venue sequence positions (adapter supplies per-venue rule and position `P`), incremental arriving while unsynced, expired snapshot deadline, initial snapshot missing (report only from a `Synced` state).
- Cannot detect: a venue that sends no sequence number at all; a gap whose missing events leave the book numerically identical (e.g., add + remove of same size between snapshots); a reconnect that silently omits increments when the venue reuses the same sequence window. It assumes the adapter's sequence check is correct — the trait itself has no venue rules.
- WIN/MT5: **not directly applicable** — MT5 ticks carry no venue sequence number (`time_msc`, flags, bid/ask/last/volume only; MQL5 docs list no sequence). Only the *state machine* transfers: "unsynced book must not publish until re-anchored".

**NautilusTrader per-adapter verification** — e.g. [binance/src/book/sync.rs](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/adapters/binance/src/book/sync.rs) (`last_update_id` chain, buffer diffs while unsynced, buffer-size cap `MAX_BUFFERED_DEPTH_UPDATES = 10_000`, snapshot must "bridge buffered diff"), [coinbase/src/data/mod.rs](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/adapters/coinbase/src/data/mod.rs) `handle_sequence_gap` marks every subscribed book out of sync after a connection-wide gap and requests fresh snapshots; Kraken spot v2 [level_2.rs](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/adapters/kraken/src/websocket/spot_v2/level_2.rs) adds an explicit **checksum** over top-10 levels ("Kraken's documented `book` checksum example: BTC/USD, ten levels a side, 3310070434"), quarantining updates until a valid snapshot. · **Level A for the adapter tested; B for transferability**
- Detects: venue sequence gaps, snapshot-vs-delta seam mismatch, state corruption that a sequence check alone misses (checksum).
- Cannot detect: checksum only covers top-10; BTC symbol examples are crypto-specific; nothing here is about a 5-level B3 book.

**HftBacktest event-order validation** — [docs/data.rst](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/docs/data.rst), [py-hftbacktest/hftbacktest/data/validation.py](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/py-hftbacktest/hftbacktest/data/validation.py) · **Level A**
- Mechanism: two-timestamp event model: `exch_ts` (venue time) and `local_ts` (receive time), with `EXCH_EVENT`/`LOCAL_EVENT` flags. Validation explicitly says "This reverses the chronological order of exchange and local timestamps." `validate_event_order` raises `ValueError('exchange events are out of order.')` when the `exch_ts` sequence of `EXCH_EVENT` rows or `local_ts` sequence of `LOCAL_EVENT` rows is non-monotonic. `correct_event_order` repairs reversed pairs by splitting the row into two flagged events. `correct_local_timestamp` handles clock skew where `local_ts - exch_ts < 0` (i.e., local clock ahead of venue clock).
- Detects: intra-stream out-of-order by exchange clock, out-of-order by local clock, negative feed latency from clock skew.
- Cannot detect: missing events (no gap concept; a dropped row is just absent), duplicate rows (no dedup), a consistent clock offset (only negative-latency symptom appears), semantic corruption of a row's fields.
- WIN/MT5: **high applicability for the timestamp domain**, with one caveat: MT5's `time_msc` is exchange-side in ms (see §2.4); local receive time is `perf_counter_ns()`/wall time in `core/adaptadores/mt5.py` and must be bounded. `validate_event_order`-style monotonicity check on `time_msc` and on `t_recv_ns` is directly implementable.

**HftBacktest collector — known gap** — [connector/src/binancespot/market_data_stream.rs](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/connector/src/binancespot/market_data_stream.rs) at `exposed process_message` · **Level A (as code evidence)**
- Mechanism: the live connector tracks only `prev_u` (last update id) and starts a REST snapshot when `prev_u` is absent; its sequence-link check is commented out: `/* fixme: || data.prev_update_id != **prev_u_val.as_ref().unwrap()*/` and the code states "fixme: currently supports natural refresh only." Rest-depth bridging logic is disabled in comments.
- Detects: nothing beyond "first message per symbol"; gaps in a live session are not detected by the connector (HftBacktest handles gaps only offline via recorded data/dedup).
- Applicability: a cautionary precedent — a working backtester can ship with live gap detection disabled. The same failure mode exists in any MT5 poller that only advances a cursor.

**Coinbase/Kraken checksum + gap recovery tests** prove both branches: a gap triggers a fresh snapshot; checksum mismatch quarantines updates until a new snapshot (`test_checksum_gap_quarantines_updates_until_a_valid_snapshot`). · **Level A**

### 2.2 Stale data (dead feed while connection is alive)

- **NautilusTrader `BookSync::stale(threshold, now)`** — returns elapsed time once `now - last_update > threshold`, but *"re-arming the window so a dead feed is reported once per threshold"*; running recovery suppresses stale reports. · **Level A**
  - Detects: no accepted frame for a threshold in a `Synced` book (dead feed, stuck socket, silent venue).
  - Cannot detect: a feed that keeps sending identical updates (reports "fresh" though the book never changes); staleness while in `Recovering` (owned by recovery, logged separately); wrong threshold — it is a chosen parameter (Level B for values).
- **WIN/MT5**: direct model for `core/aplicacao/coletar_snapshot.py` `idade_tick_s`/`idade_book_s` and `LIMITE_S = 5.0`; current `saudavel()`/`stats()` already compare wall-clock age against 5 s. Key difference: the repo measures against `int(snap.ts)`/`int(tick.ts)` (wall clock, `time.time()`), so NTP/clock jumps can cause false positives/negatives; a monotonic `perf_counter` deadline per stream is safer.

### 2.3 Duplicate events & snapshot-axis duplicates

- **NautilusTrader `BookStreamChecker` / `book_check_integrity`** — [conformance.rs](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/live/src/book/conformance.rs), [model/src/orderbook/analysis.rs](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/model/src/orderbook/analysis.rs) · **Level A**
  - Invariants: batch ends with `F_LAST`; snapshot group = `Clear` then only `Add`; incremental group carries no `F_SNAPSHOT`/`Clear` and follows a snapshot; sequences strictly increase within an episode; *"The maintained book stays consistent, and a closed book emits nothing."* Integrity check: L1 ≤ 1 level, L2 ≤ 1 order per level, *"Only strictly crossed books (bid > ask) are invalid; locked markets (bid == ask) are valid."* `verify()` compares maintained book to venue truth and counts verified episodes.
  - Detects: event-grammar violations, book integrity (crossed), divergence from an authoritative reconstruction; duplicate application shows as crossed or truth mismatch.
  - Cannot detect: a duplicate that leaves the book unchanged (e.g., re-apply of "set qty to same value" delta); a lock (bid == ask) treated as valid; missing events that do not break the grammar.
- **LOBSTER** — [lobsterdata.com/info/DataStructure.php](https://lobsterdata.com/info/DataStructure.php) · **Level B (vendor spec)**
  - Data model: one `message` row (Time, Event Type, Order ID, Size, Price, Direction) per change in the `orderbook` file, i.e. the message file is an exact reconstruction ledger: *"The k-th row in the 'message' file describes the limit order event causing the change in the limit order book from line k-1 to line k in the 'orderbook' file."* Trade-halt type 7 rows *duplicate the preceding order book state* (a documented out-of-band duplicate snapshot state).
  - Detects (as an oracle): by replaying the message file you can independently reconstruct the orderbook file and diff row-by-row (a kill-two-birds cross-check). Cannot detect: the vendor's own raw-data errors (no checksums, no sequence numbers exposed in the public schema; time stamps are seconds after midnight with ms–ns precision, no venue sequence). Empty levels are sentinel-padded (`-9999999999`/`9999999999`, size 0) rather than absent — a parser must treat sentinels as "no level", not as a price of 1e10.
  - WIN/MT5 applicability: the *oracle pattern* (reconstruct from events, diff against a separately produced snapshot) is transferable even though the vendor data is NASDAQ-only; the sentinel convention is a warning for WIN's 5+5 book where empty levels may be missing or zero-filled.
- **ABIDES** — [order_book.py (JPMC)](https://github.com/jpmorganchase/abides-jpmc-public/blob/f9cbe51342b7dedd9587e4e069040d68a5c6477f/abides-markets/abides_markets/order_book.py), [exchange_agent.py](https://github.com/jpmorganchase/abides-jpmc-public/blob/f9cbe51342b7dedd9587e4e069040d68a5c6477f/abides-markets/abides_markets/agents/exchange_agent.py) · **Level A (as code)**
  - Mechanism: exchange is the sole ground truth; book changes append `book_log2` snapshots (`append_book_log2`) used to build L1/L2/L3 snapshots and to compute `get_time_dropout` (time with zero bids/asks). Subscription delivery is frequency-based (`last_update_ts` delta) or event-based; `publish_order_book_data` only sends when the book timestamp advanced — i.e. **delivery is a sampling of truth, not a gap-free feed**. ABA (older) had the same in `util/OrderBook.py` with `quotes_seen` / `book_log` and even a warning: *"WARNING: THIS IS A REAL PROBLEM: an order book contains bids and asks at the same quote price!"* (a crossed-book alarm).
  - Detects (as an oracle): it is a simulator, so it does not *detect* integrity errors in live data; it defines a reference reconstruction (snapshot log) for comparing consumer state and measures illiquidity/dropout.
  - WIN/MT5 applicability: `get_time_dropout` is a useful diagnostic (time with no bid or no ask — e.g. during leilão/auction at open in B3); `book_log2` timestamp-based dedup is the same "last-write-wins per timestamp" pattern the repo uses in Postgres (`dedup_historico.sql`).

### 2.4 Timestamp domains

- **MT5 API (MQL5 docs)** — [copy_ticks_from](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksfrom_py), [market_book_get](https://www.mql5.com/en/docs/python_metatrader5/mt5marketbookget_py) · **Level A (API spec)**
  - `copy_ticks_from/range` returns columns `time` (seconds), `bid, ask, last, volume, time_msc (ms), flags, volume_real`. `flags` ∈ `COPY_TICKS_ALL/INFO/TRADE`; `TICK_FLAG` = BID/ASK/LAST/VOLUME/BUY/SELL. The docs explicitly warn: *"Data received from the MetaTrader 5 terminal has UTC time"* and `datetime` objects are interpreted in local time by Python — a real trap when passing `datetime.now()` (local BRT) as `date_from` to `copy_ticks_from`.
  - `market_book_get` returns `BookInfo(type, price, volume)` where `type` is an `ENUM_BOOK_TYPE` (`BOOK_TYPE_SELL`, `BOOK_TYPE_BUY`, …), volume in *lots*; the docs return no timestamp for the snapshot itself (the tuple has no time field, unlike ticks).
  - `market_book_get` documents no sequence number and no timestamp field → a book snapshot cannot be proven fresh or matched to a tick stream by a venue id (the docs' field list has none). This is the single largest detection gap for a MT5-fed WIN book.
- **Repo's timestamp columns** (`core/sql/01-schema.sql`): `tick` has `ts timestamptz`, `time_msc bigint`, `t_recv_ns`, `t_ponte_ns`, `t_commit_ns`, `rtt_ponte_ns`. Code (`core/adaptadores/mt5.py::tick_de_linha`) sets `recv = agora_ns + (seq if seq else 0)`, `t_recv_ns=recv`, `t_ponte_ns=agora_ns`, `t_commit_ns=recv`, `rtt_ponte_ns=self.ultimo_rtt_ns` where `agora_ns = time.perf_counter_ns()`. **Finding:** `t_recv_ns`/`t_ponte_ns` are **monotonic-clock** values (perf_counter ns, arbitrary epoch), while `ts`/`coverage.ultimo_s` compare to `time.time()` (wall) — the ledger mixes clock domains. `rtt_ponte_ns` is a *last sample* (`self.ultimo_rtt_ns` from ping/round-trip), not a per-tick latency measurement. The `book` snapshot sets `t_ponte_ns=t_commit_ns=t1` and `rtt_ponte_ns=t1 - t0`, i.e. it is the local handler time, not a venue timestamp. · **Level A (code facts), B (interpretation)**
- **HftBacktest** `exch_ts` vs `local_ts` + `correct_local_timestamp` (above): direct template for two domains; the WIN analogue is `time_msc` (exchange) vs `perf_counter_ns()`/`time.time_ns()` (local), with a guard that `local - exch > 0` after domain reconciliation.
- **VMS (Verified Limit Order Book)** — [arXiv:2612.29770](https://arxiv.org/abs/2612.29770) · **Level B (preprint, peer-review status not verified)**
  - Formal (Rocq) proof that a size-augmented AVL queue implementation refines a functional list specification over whole **message traces** (book invariants + price-level time priority), extracted to OCaml, *"A verified runtime guard rejects invalid messages."* On 5.58 M-message AAPL trace the verified engine is bit-for-bit identical to a hand-written OCaml engine.
  - Relevance: the *validated re-implementation* pattern (prove invariants over traces; reject invalid messages) is the strongest theoretical statement found for LOB reconstruction correctness; it does not define market-data gap semantics and is exchange-order-by-order (L3), which WIN's 5-level book is not.

### 2.5 Snapshot + incremental consistency

- **NautilusTrader**: Binance `accept_snapshot` requires the snapshot to *bridge* the buffered diffs (a *"does not bridge buffered diff"* warning exists); Kraken checksum quarantines updates until a valid snapshot; Coinbase requests one recovery per book per connection gap and suppresses each book until its own snapshot (`gap_suppresses_each_book_until_its_own_snapshot`). · **Level A**
- **WIN/MT5**: there are **no incremental book deltas at all** in the repo: `ler_book()` calls `mt5.market_book_get` (a full 5+5 ladder snapshot, no timestamp/seq) and `ler_ticks_janela()` calls `copy_ticks_*` with `COPY_TICKS_TRADE` (only trades, not quote changes). So the classic "snapshot + incremental seam" class of bug **does not exist** here — instead, the system has a *sampling* problem: book snapshots every loop vs tick events; no cross-consistency check ties a book snapshot to the trades that happened between two snapshots. Applicable checks: (a) monotone book time, (b) book sanity (bid < ask, positive volumes, quantized ticks), (c) last trade price inside/at recent book (a trade outside `[bid, ask]` is normal on a moved market, so only a tolerance flag, not an error), (d) reconciliation of 1 s bars from ticks vs recorded `book_seg`. · **Level C** (self-consistency; no external oracle exists for MT5 book snapshots).
  - Oracle gap: the repo's `book_delta_v2` table exists in `core/sql/01-schema.sql` but nothing writes it (no `book_delta` writer in `core/` or `bridge/`) and its comment admits *"vol_down não distingue execução de cancelamento"* — so a delta-based reconstruction cannot distinguish a cancellation from a fill, and the delta route is currently dead code. This matters because a true LOB reconstruction from MT5 is impossible (no per-order ids/cancels), so **only price-level L2 snapshots** are reconstructible.

### 2.6 Duplicate events in the repo's tick path

- **`core/dominio/cursor_fita.py::CursorFita.novos`** — dedup by `(msc, last, vol_real, flags)` signature with a per-msc multiset count; re-requests overlap a 1-s lookback (`JANELA_PEDIDO_S = 1`) and drops already-seen signatures; closes ms buckets older than the previous poll minus `MARGEM_FECHAMENTO_NS = 120 ms`; sorts the batch by `time_msc`.
  - Detects/removes: re-delivered ticks from overlapping `copy_ticks_from` windows (the natural duplicate source when polling from `ultimo_msc`), and partial ms-bucket flushes.
  - Cannot detect: two *genuinely distinct* ticks with identical `(msc, last, vol_real, flags)` in the same millisecond — the multiset count would accept only as many as first seen (if the first poll saw 1 and the second brings the 2nd, it is accepted; if the first poll saw 1 and the second re-sends 1 plus a new identical one, they are indistinguishable *by signature*). B3 WIN trades in the same ms at the same price/size do occur.
  - Also: `novos()` sorts by `msc` but `tick_de_linha` builds `ts=datetime.now(BRT)` (wall clock, ingest time) — **so `tick.ts` is not the event time**; any `ts`-ordered aggregation (1-s bars, `agregado[int(ts)]`, `ifr.empurra(ts,...)`) is keyed by ingest time, and late-arriving backfilled ticks are attributed to *now*, not to `time_msc`. That is a concrete timestamp-domain inconsistency (`ts` vs `time_msc`) with detectable consequences: recovered gaps (`_recupera_buraco`) insert ticks whose `time_msc` is old but whose `ts` is fresh.
  - Postgres `tick` has `UNIQUE (symbol, time_msc, t_recv_ns)` (`tick_natural_uidx`) and `core/sql/dedup_historico.sql` deletes duplicates by `(symbol, time_msc, t_recv_ns)` — since `t_recv_ns` is assigned locally per ingest (`agora_ns + seq`), **a re-ingested duplicate always gets a new `t_recv_ns` and therefore passes the unique index**; the index does not deduplicate across polls. It only deduplicates double-emits of the same in-memory object. · **Level A (code facts)**

### 2.7 Recovery after disconnect / gap fill

- **NautilusTrader**: `BookRecovery` with start/reject/reset_on_reconnect; reconnect resets books to `Recovering` and seeds pending snapshots; running recovery keeps budget. · **Level A**
- **HftBacktest collector**: `stale_ts = now - 300_000_000_000` for order expiry (a 5-min staleness for orders, not market data); ping timeout 300 s → `ConnectionInterrupted` (so a dead feed is detected only after 5 min of silence in that connector). · **Level A**
- **Repo (WIN/MT5)**: `CursorDeRecuperacao.planejar` computes uncovered seconds between `ultimo_coberto_s` and server time, caps at `JANELA_MAX_RECUPERACAO_S = 3600` (older holes declared irrecoverable "MT5 pode ter rotacionado a fita"), chunks (`PEDACO_RECUPERACAO_S = 4`) and backfills via `copy_ticks_range`, with a 5 s budget (`ORCAMENTO_RECUPERACAO_S = 5`). `coletor._recupera_buraco` records `LACUNA` messages when it cannot fill; `semear_cobertura` reads `cobertura.ultimo_s` at boot and refuses future timestamps.
  - Detects: time holes relative to the server clock (`_relogio_servidor()`), including across restarts (persisted `cobertura.ultimo_s`).
  - Cannot detect: a hole *within* an already-marked-covered second (forced refresh); a silent MT5 terminal that returns an empty list rather than an error (the collector treats empty as "no new ticks" and only reconnects after `SILENCIO_MAX_LOTES` consecutive empties — a *count*-based, not *time*-based, stall detector); a `confirmar(intervalo.ate_s)` that advances coverage even when `copy_ticks_range` returned **0 ticks** for a period that should have had trades (the code logs "o MT5 devolveu 0 tick" but still confirms coverage for the chunk). · **Level A (code), B (whether MT5 can legitimately return 0 for an active WIN window)**
- **Postgres/schema**: the clock `ts` is `timestamptz` with a `date_bin` on `2026-01-01 00:00:00+00` (UTC anchor) in `core/replay/gerar.py`, while `calendario_sessao.py` uses `TZ_B3 = UTC-3` and session 09:00–18:25; the 1-s bars are keyed by epoch-second, so timezone is only a rendering convention — safe, but a UTC vs BRT confusion in `cobertura.ultimo_s` (epoch s, TZ-free) vs server `agora_s` would silently shift by 10800 s; `semear_cobertura` checks `lido > agora_s` and declares "FUTURO".

### 2.8 Reconciliation / oracles for comparing two reconstructions

- **Oracle 1 — LOBSTER message→book replay** (vendor itself states the mapping) — replay events, compare to the book file; detects any parsing or reconstruction drift. · **Level B for the pattern, A for the vendor statement**
- **Oracle 2 — NautilusTrader `BookStreamChecker::verify`, `book_check_integrity`** — maintained book vs "venue truth" snapshots; counts verified recovery episodes so every recovery must be checked; integrity check catches crossed books. · **Level A (in-repo harness)**
- **Oracle 3 — HftBacktest offline re-validation** (`validate_event_order` / `correct_event_order`) on recorded `.npz`; then record-and-replay through the same engine. · **Level A**
- **Oracle 4 — VMS (formal)**: a second, independently verified implementation of the LOB spec over the same trace, checked bit-for-bit. · **Level B (preprint)**
- **Repo-specific oracles that already exist**:
  - `book` snapshot rows vs `book_seg` aggregates (`core/sql/01-schema.sql`; `core/aplicacao/coletar_snapshot.py::_agrega_snapshot`) — a snapshot→aggregate consistency check (sum of bid/ask levels vs recorded level-1 quantities); **C**.
  - `cobertura.ultimo_s` vs `max(time_msc)/1000` in `tick` — detects declared coverage ahead of actual data; **A** as a SQL check once clock domains are normalized.
  - `core/sql/dedup_historico.sql` — duplicate-group counts before/after, with unique indexes created afterwards; **C** (self-consistency; but note the `t_recv_ns` gap above).
  - `watchdog.py` (35 s heartbeat) + `LIMITE_S = 5.0` (`tick_ok`/`book_ok`) — liveness, not correctness; **C/D**.

---

## 3. Applicability to B3 WIN tick-by-tick via MT5 — bottom line per mechanism

| Mechanism | Source | Level | WIN/MT5 applicability |
|---|---|---|---|
| Venue sequence number gap detection | Nautilus, HftBacktest | A | **Not applicable directly** — MT5 exposes no sequence id on ticks or book |
| Snapshot+delta seam check (bridge buffered diff) | Nautilus Binance | A | **Not applicable** — no deltas; book is a full 5+5 resample |
| Checksum over top levels | Nautilus Kraken | A | **Not applicable** — MT5 gives no checksum; you could only checksum your own serialization |
| `exch_ts` vs `local_ts`, order validation, clock skew | HftBacktest | A | **Applicable** — `time_msc` vs monotonic receive ns; fix `ts` (wall) misuse in aggregation |
| `BookSync` phase machine + stale threshold | Nautilus | A | **Applicable in structure** — unsynced book must not publish; stale measured on monotonic clock, not wall `ts` |
| Integrity invariants (bid<ask, L1 levels, closed book) | Nautilus `book_check_integrity` | A | **Applicable** — cheap post-snapshot checks on `ler_book()` |
| Cross-check of two reconstructions / episode coverage counters | Nautilus `BookStreamChecker::verify`, VMS | A/B | **Applicable** — reconcile `book` vs `book_seg` vs `tick` aggregates; count verified episodes |
| LOBSTER message→book replay oracle | LOBSTER spec | B | **Pattern applicable** — but WIN has no order-level (L3) messages from MT5; only an L2 5-level snapshot stream, so the replay is snapshot-to-aggregate, not order-by-order |
| Time-dropout / illiquidity metric | ABIDES `get_time_dropout` | A | **Applicable** — detect windows with empty side, esp. B3 auction/halt windows |
| Duplicate signature multiset + 1 s overlap | repo `cursor_fita.py` | C | **Applicable with known hole** — identical ms/px/qty/flags distinct ticks are conflated; `t_recv_ns` breaks the DB unique key across polls |
| Coverage/backfill with irrecoverable-window declaration | repo `recuperacao_fita.py` | B | **Applicable** — but empty result from MT5 still confirms coverage; a time-based stall detector should replace the count-based one |

### Concrete defect list in the repo's data path (verified against code, 2026-12-24)

1. `core/adaptadores/mt5.py::tick_de_linha` sets `ts=datetime.now(BRT)` (ingest), while `time_msc` is the venue event time — all 1-s aggregation and replay (`replay/gerar.py` uses `date_bin`, aggregation uses `int(ts)`) key on ingest time. Backfilled ticks are attributed to the recovery moment. **Timestamp-domain mixing, Level A.**
2. `t_recv_ns` = `perf_counter_ns()+seq` (monotonic) stored next to `ts timestamptz` (wall); `t_ponte_ns` same domain; mixing them in SQL (`now() - t_recv_ns`) or across restarts (perf_counter epoch is boot-relative) is unsafe. **Level A.**
3. `tick_natural_uidx (symbol, time_msc, t_recv_ns)` cannot catch re-ingested duplicates because `t_recv_ns` is assigned at ingest. **Level A.**
4. `book` has no venue timestamp or sequence; `ler_book()` stamps `ts=datetime.now(BRT)`; `t_ponte_ns=t_commit_ns=t1`, `rtt_ponte_ns=t1 - t0` are local handler times, not venue. **Level A.**
5. `CursorDeRecuperacao.confirmar(intervalo.ate_s)` is called after `copy_ticks_range` even when the chunk returns zero ticks — the code logs "0 tick — verifique cobertura" but still marks the interval covered (`confirmar` runs before the zero-tick check). **Level A (code), B (impact depends on whether 0-tick windows are legitimate for WIN).**
6. `book_delta_v2` exists in the schema but has no writer and its own comment admits events cannot distinguish execution from cancellation (`vol_down não distingue execução de cancelamento`) — a delta reconstruction is impossible with MT5 data. **Level A.**
7. `CursorFita.novos` dedup signature `(msc, last, vol_real, flags)` collapses legitimately identical same-ms prints; the multiset counts only tracks what one poll has seen; and `pass` for `msc < ultimo_msc and not fechado` leaves the branch's ordering outcome to the `elif` — code path worth a property test. **Level B/C.**
8. `stale` measured on wall `ts`: `saudavel()`/`stats()` compare `time.time() - ultimo_book_ts` where `ultimo_book_ts = snap.ts.timestamp()` (local wall clock at ingest); a backwards NTP step or wall↔`time_msc` confusion flips the verdict. **Level A.**

---

## 4. What an external oracle cannot settle for WIN/MT5 (Level D)

- The staleness threshold (5 s in `LIMITE_S`, 35 s watchdog) — a parameter, not a fact; must be calibrated against observed MT5 poll latency and B3 inter-trade silence (auctions/halts).
- `JANELA_MAX_RECUPERACAO_S = 3600` ("MT5 pode ter rotacionado a fita") — depends on the broker's tick history retention, unknown without a broker-side test.
- Which of two identical same-ms/same-size prints is "real" — no sequence id from MT5; only cross-check against an independent source (e.g. B3 market-data license feed) could arbitrate.
- Whether a 0-tick `copy_ticks_range` window is legitimately empty vs data loss — requires an independent trade-count oracle per minute.

---

## 5. Limitations of this research

- No independent third-party literature survey on LOB validation was retrieved beyond arXiv:2612.29770v2 (preprint, peer-review status unverified).
- LOBSTER and MQL5 are vendor/proprietary docs; statements are Level B/A-doc respectively.
- Public repos contain no B3/WIN adapter; transferability claims are inferred from mechanism structure, not from a published B3 integration.
- The repo was inspected read-only; no code was executed against live MT5.
- Retrieval during this run: `web_search` returned empty results and `firecrawl_search` MCP calls returned "Invalid request body"; sources came via `git clone --depth 1`, `web_extract`, the arXiv API and MQL5/LOBSTER doc pages. Verbatim quotes supporting key claims live in `~/.hermes/profiles/quant/cache/scratch/mktdata_qr_ledger.json` (`sources.py quote`).


---

## Sources

- [NautilusTrader `live/book/sync.rs`](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/live/src/book/sync.rs) — `BookSync` phase machine, `gap()`, `claim()`, `advance()`, `reset_on_reconnect()`, `stale()`; pinned `08931438…` (2026-12-25), LGPL-3.0.
- [NautilusTrader `live/book/conformance.rs`](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/live/src/book/conformance.rs) — `BookStreamChecker`, `BookContractViolation`, `verify()`.
- [NautilusTrader `model/src/orderbook/analysis.rs`](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/model/src/orderbook/analysis.rs) — `book_check_integrity`: L1/L2 cardinality, `OrdersCrossed` iff bid > ask.
- [NautilusTrader `adapters/binance/src/book/sync.rs`](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/adapters/binance/src/book/sync.rs) — `last_update_id` sequencing, 10 000-update buffer, "does not bridge buffered diff", reconnect reset.
- [NautilusTrader `adapters/coinbase/src/data/mod.rs`](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/adapters/coinbase/src/data/mod.rs) — `handle_sequence_gap` (connection-wide gap → per-book recovery), `resync`.
- [NautilusTrader `adapters/kraken/src/websocket/spot_v2/level_2.rs`](https://github.com/nautechsystems/nautilus_trader/blob/08931438ebda8f4c1b269ada0b3c7b8b999b0a57/crates/adapters/kraken/src/websocket/spot_v2/level_2.rs) — top-10 book checksum (documented example `3310070434`), mismatch quarantine, `test_checksum_gap_quarantines_updates_until_a_valid_snapshot`.
- [HftBacktest `docs/data.rst`](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/docs/data.rst) — `ev`/`exch_ts`/`local_ts` format, validation rule 1–2 step-by-step, worked example of reversed timestamps; pinned `5f3ec40b…` (2025-12-23), MIT.
- [HftBacktest `data/validation.py`](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/py-hftbacktest/hftbacktest/data/validation.py) — `correct_local_timestamp`, `correct_event_order`, `validate_event_order` (`ValueError('exchange events are out of order.')`).
- [HftBacktest `connector/.../binancespot/market_data_stream.rs`](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/connector/src/binancespot/market_data_stream.rs) — `prev_u` only, commented-out `prev_update_id` check, "fixme: currently supports natural refresh only", ping timeout 300 s.
- [HftBacktest `depth/fuse.rs`](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/hftbacktest/src/depth/fuse.rs) — `QtyTimestamp`, exchange-timestamp-ordered fusion; stale BBO removal only when `ev.exch_ts < best_*_timestamp`.
- [HftBacktest docs — Fusing Depth Data](https://hftbacktest.readthedocs.io/en/latest/tutorials/Fusing%20Depth%20Data.html) — L2 vs bookTicker frequency divergence; backtest P&L changes when depth is fused; fetched 2026-12-24.
- [HftBacktest docs — Data](https://hftbacktest.readthedocs.io/en/latest/data.html) — 8-field event struct, timestamp rules.
- [LOBSTER — data structure](https://lobsterdata.com/info/DataStructure.php) — message/orderbook row correspondence, time precision ms–ns as seconds after midnight, type-7 halt duplicates prior book, empty-level sentinels ±9999999999; fetched 2026-12-24.
- [ABIDES-JPMC `abides_markets/order_book.py`](https://github.com/jpmorganchase/abides-jpmc-public/blob/f9cbe51342b7dedd9587e4e069040d68a5c6477f/abides-markets/abides_markets/order_book.py) — `book_log2`, `append_book_log2`, `last_update_ts`, ABA-style `quotes_seen`/`book_log` in `abides-sim/abides/util/OrderBook.py`.
- [ABIDES-JPMC `abides_markets/agents/exchange_agent.py`](https://github.com/jpmorganchase/abides-jpmc-public/blob/f9cbe51342b7dedd9587e4e069040d68a5c6477f/abides-markets/abides_markets/agents/exchange_agent.py) — `publish_order_book_data`, `handle_frequency_based_data_subscription`, `get_time_dropout`; pinned `f9cbe513…` (2023-12-13).
- [ABIDES `agent/ExchangeAgent.py`](https://github.com/abides-sim/abides/blob/master/agent/ExchangeAgent.py) / [ABIDES `util/OrderBook.py`](https://github.com/abides-sim/abides/blob/master/util/OrderBook.py) — original snapshot logging and `quote_range_iterator`.
- [VMS — The Verified Limit Order Book (arXiv:2612.29770v2)](https://arxiv.org/abs/2612.29770) — Rocq proofs, extracted OCaml, runtime guard rejects invalid messages, 5.58 M-message AAPL trace bit-for-bit comparison; fetched 2026-12-24; not verified peer-reviewed.
- [MQL5 Python `copy_ticks_from`](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksfrom_py) — columns and flags, UTC note; [MQL5 Python `market_book_get`](https://www.mql5.com/en/docs/python_metatrader5/mt5marketbookget_py) — `BookInfo(type, price, volume)` in lots, no timestamp; [ENUM_BOOK_TYPE](https://www.mql5.com/en/docs/constants/tradingconstants/enum_book_type) — `BOOK_TYPE_SELL`/`BOOK_TYPE_BUY`; fetched 2026-12-24.
- Local repo evidence — `core/adaptadores/mt5.py`, `core/adaptadores/coletor.py`, `core/dominio/cursor_fita.py`, `core/dominio/recuperacao_fita.py`, `core/aplicacao/coletar_snapshot.py`, `core/sql/01-schema.sql`, `core/sql/dedup_historico.sql`, `core/replay/gerar.py`, `core/infra/watchdog.py`, `bridge/servico.py` (all in `/home/rui/Projetos/winbooklab`, inspected 2026-12-24).
