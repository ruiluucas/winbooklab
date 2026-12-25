# Validation Specification for a Replay / Trading-Simulation Engine

Evidence-based research brief · Retrieval date: 2026-12-25 · Source paths: official docs, GitHub source, arXiv papers listed in the Sources block.

**Evidence grading used below**
- **A** — Open source code or official engine documentation directly observed; or peer-level primary paper text.
- **B** — Official tutorial/example or README describing a practice or limitation (secondary, non-normative).
- **C** — Inference drawn from A/B material, not itself asserted by a source.
- **D** — Unverified / model knowledge or [unverified].

---

## 0. Decision summary

Trading-simulator "realism" is not one property; it factors into **observable, testable invariants**: deterministic replay, event-order validity, order-book accounting, exchange-priority rules, latency application, fill/price/slippage logic, fee accounting, rejection/cancellation, reconciliation with live, and oracle agreement between implementations. The mature open-source engines document each of these as configuration-dependent behavior with explicit assumptions — the spec below turns those into tests, oracles, and failure modes.

**Why it matters (HftBacktest's own framing):** a replay-based simulator cannot let your order change the market (no market impact), so execution realism must be *assumed* and *validated*:[7]
> "HftBacktest is a market-data replay-based backtesting tool, which means your order cannot make any changes to the simulated market, no market impact is considered. Therefore, one of the most important assumptions is that your order is small enough not to make any market impact. In the end, you must test it in a live market with real market participants and adjust your backtesting based on the discrepancies between the backtesting results and the live outcomes."[7]

The same source says queue position must be guessed when only Market-By-Price is available and models must be chosen by comparing backtest to real results.[7][10]

---

## 1. Reference systems studied

| System | What it is | What is documented | License | Pin observed |
|---|---|---|---|---|
| **HftBacktest** (`nkaz001/hftbacktest`) | Market-data replay backtester with full order-book reconstruction; feed + order latency; queue-position fill models; Level-2/3 depth; live bot in Rust | Latency model types (feed, order entry, order response); `NoPartialFillExchange` vs `PartialFillExchange`; `RiskAverseQueueModel` / `ProbQueueModel`; data validation utilities | MIT[13] | `master` branch read; docs readthedocs "latest", site footer © 2024[7] |
| **NautilusTrader** (`nautechsystems/nautilus_trader`) | Rust-native deterministic event-driven engine; same strategy code backtest & live | Backtest loop phases; immutable recorded book; `liquidity_consumption`; `prob_fill_on_limit` / `prob_slippage`; `queue_position`; bar OHLC sequencing; deterministic `TradeId`; reconciliation docs; live-vs-backtest difference list | LGPL-3.0[13] | `develop` branch docs read 2026-12-25[3][4][5][6][11][15] |
| **ABIDES** (`jpmorganchase/abides-jpmc-public`) | Agent-based interactive discrete-event market simulator modeled after NASDAQ ITCH/OUCH; nanosecond resolution; pairwise network latencies | Deterministic single-thread PRNG seeding; message-based kernel; exchange agent with price-time priority & partial fills; cubic vs deterministic latency model | BSD 3-Clause[13] | `main` branch code read[1][2][8][9][14] |
| **OrderBook-rs** (`joaquinbejar/OrderBook-rs`) | Open-source Rust limit-order-book matching engine (MIT per README badge) | Price-time priority; order types incl. iceberg/post-only/FOK/IOC/trailing stop; replay book; conservation property test; replay outcome comparison | MIT[12] | `main` branch README read 2026-12-25[12] |

**Key architectural difference (C):** ABIDES is a *generative* discrete-event market (its agents create market impact, order book responds);[1] HftBacktest is a *replay* engine (market immutable, order cannot alter depth);[7] NautilusTrader treats recorded book as immutable and adds explicit controls for whether displayed size can be reused.[4] Gyms/RL wrappers exist on ABIDES (ABIDES-Gym) but that is outside the replay scope here.[2]

---

## 2. Mechanisms observed that a validator must exercise

### 2.1 Determinism and reproducibility
- **ABIDES**: single PRNG seed; each agent gets its own derived PRNG; single-threaded execution means "the entire simulation is guaranteed identical when the same seed is initialized within the same experimental configuration". It further states an "agent of change" consuming extra PRNG numbers will not change other agents' random streams.[1]
- **NautilusTrader**: deterministic trade IDs, format `T-{hash:016x}-{count:03d}` where hash is FNV-1a of `(venue, raw_id, ts_init)`; documented properties include deterministic across runs and collision-safe across resets.[6]
- **NautilusTrader**: `BacktestEngine.reset()` clears orders, positions, balances, timers, sequential order-ID counters; resets explicitly seeded built-in fill models to their seed; retained data/registrations stay.[6]
- **NautilusTrader**: equal-timestamp replay ordering — across streams the earlier `add_data()` registration takes priority; within a stream input list order is retained.[11]
- **NautilusTrader**: fixed fill-model `random_seed` makes only that model's probabilistic decisions repeatable; it "does not configure randomness or execution ordering outside that model."[4]

### 2.2 Event/market-data ordering (replay clock)
- **HftBacktest data validation**: timestamp order must be chronological; `EXCH_EVENT` and `LOCAL_EVENT` flags handle cases where events are out of order; exchange timestamp must precede local timestamp (positive feed latency); negative latency corrected via `correct_local_timestamp()` or timestamp offsetting; `correct_event_order()` splits rows so both exchange- and local-timestamp orderings are respected; `validate_event_order()` raises `ValueError` on bad order.[9]
- **NautilusTrader**: processes market data for order execution before dispatching to strategy callbacks; three phases (exchange processing → strategy callbacks → venue settling), repeating until no command eligible; resting orders see incoming market before newly submitted orders.[5]
- **NautilusTrader** order-book delta batching: batches replay per complete event closed by `F_LAST`; a partial event that never closes at end of query fails with an error naming the instrument; time bounds that cut the start of an event are undetected.[11]
- **NautilusTrader barred look-ahead**: engine processes next bar's open before dispatching that bar; strategy using current bar's open in `on_bar` introduces look-ahead.[11]

### 2.3 Latency models
- **HftBacktest**: three latencies — feed latency (exchange send → local receipt), order entry latency (send → exchange matching), order response latency (match → local receipt); models: `ConstantLatency`, `IntpOrderLatency` (interpolates actual latency data; "most accurate … if you have the data with a fine time interval"), `FeedLatency`, or custom Rust trait `LatencyModel`.[8]
- **ABIDES**: pairwise network latency matrix with `cubic` or `deterministic` model; cubic formula `min_latency + (a / x^3)`, `x` drawn uniformly from `(jitter_clip,1]` with per-pair jitter unit as a fraction of `min_latency`.[14]
- **NautilusTrader**: `LatencyModel` places commands in venue inflight queue with arrival timestamp; release rules differ by settlement point (market data releases same-timestamp + older commands for that instrument; timer/funding/shutdown behavior specified); market data for another instrument does not activate an older command against stale state;[5] `StaticLatencyModel(base_latency_nanos=...)` exists for sandbox/backtest.[5]

### 2.4 Order-book matching and fills (exchange priority)
- **HftBacktest** exchange models — explicit fill conditions:[7]
  - `NoPartialFillExchange` (default): buy fills if `order_price >= best_ask`, or `order_price > sell_trade_price`, or `order at front of queue && order_price == sell_trade_price`; liquidity-taking orders fully execute at best regardless of displayed qty.
  - `PartialFillExchange`: full-fill conditions above; partial fills when front-of-queue and counterparty trade quantity is insufficient; liquidity-taking executes against displayed book quantity.
  - Queue models: `RiskAverseQueueModel` most conservative — cancellations/modifications occur only at tail, queue advances only on trades; `ProbQueueModel` probabilistic — decrease happens probabilistically before and after queue position, with variants `PowerProbQueueFunc*`, `LogProbQueueFunc*`; defaults "three variations" of each.[7]
- **NautilusTrader**: L2/L3 — market-style orders walk crossed levels; limit receives crossed prices as taker, limit price as maker; partial fills allowed when available size < remaining qty.[4]
  - L1 residual rule: after eligible market-style orders exhaust displayed L1 size, fill residual one tick worse unless that would cross price-protection boundary, min/max price, or zero/negative price.[4]
  - `price_protection_points`: boundary computed at fill time `BUY: ask + points*increment`, `SELL: bid - points*increment`; levels beyond excluded, may leave partial fill.[4]
  - `liquidity_consumption=True`: available = displayed − simulated consumed; changes to displayed size reset consumption at a price for L1/L2; Delete with specified side resets even if same size returns; L3 tracks per-order consumption; snapshots carry consumption under stated rules.[4]
  - `queue_position=True` with trade_execution L2/L3: snaps same-side displayed size ahead at acceptance, correct-side trades reduce qty ahead, order fill-eligible when ahead reaches zero; order modifications reset priority per configured `OrderPriorityResetPolicy` (`PRICE_CHANGE` default preserves on qty decrease/increase, `PRICE_OR_QUANTITY_INCREASE`, `ANY_MODIFY`).[16]
  - Known limitation: `NO_AGGRESSOR` trades reduce both sides and can clear a queue earlier than reality, "so it is optimistic from the strategy's execution perspective."[16]
- **ABIDES**: exchange matches best price then FIFO/oldest[1]; `execute_order` partially consumes resting order or consults oldest at best price[2]; price level `add_order` appends to back of queue (or inserts by ID when `insert_by_id`), qty increase in `update_order_quantity` moves order to back of queue, decrease preserves position.[14]
- **OrderBook-rs**: price-time priority, explicit rejection on insufficient balance/quantity overflow; conservation `executed + resting == submitted` property-tested; replay compares every level's order vector and deterministic counters; `ReplayError::OutcomeMismatch` on divergence.[12]

### 2.5 Fill models, slippage, and randomness
- **NautilusTrader `FillModel`** controls limit-order eligibility (`prob_fill_on_limit`), one-tick slippage (`prob_slippage`), optional synthetic liquidity. Defaults: `prob_fill_on_limit=1.0`, `prob_slippage=0.0`; with L1 books `prob_slippage` applies to every fill, moves fill one tick against order direction, never past limit price or protection boundary; with L2/L3 data `prob_slippage` does not apply; slippage draw is per fill; `random_seed` sets repeatability. Built-in synthetic book models: `BestPriceFillModel`, `OneTickSlippageFillModel`, `ProbabilisticFillModel`, `TwoTierFillModel`, `ThreeTierFillModel`, etc. — with explicit constants such as tiers 10 units, 50/30/20 units, 5 units, "instrument scale" warning.[3]
- **NautilusTrader `trade_execution`** trade-driven fill proof vs no-proof: trade ticks can fill resting passive orders; `trade_execution=False` makes trades data only; fill cap `min(order.leaves_qty, trade.size)`; `liquidity_consumption=True` shares a trade budget; `NO_AGGRESSOR` optimistic.[16]

### 2.6 Fees and accounting
- **NautilusTrader**: "Fees belong to the venue configuration, not to instruments. Each venue needs an explicit fee_model, including an explicit zero-rate model for a frictionless baseline."[11] `MakerTakerFeeModel` with `maker_rate` / `taker_rate`; funding settlement rules (rate applied only at `next_funding_ns` boundary, adjusts open position and balance).[15]
- **HftBacktest**: `trading_value_fee_model` configured on assets; tutorial example uses 0.005% rebate for Binance Futures market-making analysis.[10]
- **OrderBook-rs**: checked fee and notional arithmetic; overflow rejects before book mutation with `FeeOverflow` / `NotionalOverflow`; replay requires same fee schedule as source.[12]
- **ABIDES**: no fee model observed in exchange agent source snippet (fees appear absent from ExchangeAgent), but not established as globally absent (C).

### 2.7 Rejection, cancellation, modification, unknown outcomes
- **NautilusTrader**: unknown live command outcome "stays in flight for stream updates, polling, queries, or reconciliation"; simulated venue never emits fill voids, so backtests take bounded default; backtest variant `OrderFillVoided` only resolvable where replay log carried.[17]
- **NautilusTrader** backtest endpoints: backtest loop "does not configure randomness or execution ordering outside that model" — separate concern from model randomness.[4][5]
- **NautilusTrader** precision validation: invalid market-data precision skips quote/trade/bar (warning); invalid new-order precision rejects order; invalid update rejects modification; `execution.skipped_precision_mismatch` summary counter exists; engine logs error after 20 consecutive market-data precision mismatches.[4]
- **ABIDES exchange agent**: unknown-symbol limit/market/cancel/modify/replace requests are discarded with warnings, not priced errors;[14] replacement/reduce rules exist in order-book methods.
- **OrderBook-rs**: explicit `OrderBookError` rejects, cancel reasons, modify rollback on failure (`ModifyRolledBack`, `ModifyOrderLost`), match aborted mid-sweep leaves committed prefix.[12]

### 2.8 Reconciliation and live-vs-backtest calibration
- **NautilusTrader live docs** list backtest-vs-live differences: venue rules/adapter capabilities; transport failures can leave command outcome unknown; timing interleavings are not one global FIFO; live callback delivery up to 1,024 per loop turn vs backtest delivering "every pending callback before simulated time advances"; persistence independent of venue transport; external orders can appear; reconciliation aligns state at startup/runtime.[6][18]
- **NautilusTrader reconciliation model**: live aligns local state with venue reports; backtesting controls both order execution and resulting state so it does not need venue reconciliation; cached vs no-cached scenarios; snapshot freshness / fill corrections; in-flight checks and full-history missing-order checks.[18]
- **HftBacktest live-discrepancy guidance**: plot live & backtest equity curve and position on one chart first; two significant discrepancy factors: (1) latency — collect your own feed latency, order latency via logging order actions or regularly submitting unexecutable orders; (2) queue model — choose queue model aligned with live; no market impact assumption means large orders or liquidity-taking limit orders can produce discrepancies; start small size and align before increasing size.[19]

### 2.9 Replay data hygiene / input validation
- **HftBacktest** `Data` format: numpy structured array fields; flags `BUY_EVENT/SELL_EVENT`, `DEPTH_EVENT`, `TRADE_EVENT`, `EXCH_EVENT`, `LOCAL_EVENT`; validation: timestamps chronological, exchange before local (positive feed latency), negative latency handling by offset.[9][20]
- **HftBacktest** `FuseMarketDepth` combines Level-1 ticker with conflated Level-2 depth to create most-frequent depth events; `FeatherMarketDepth` etc. are in data utils.[9]
- **NautilusTrader**: L2/L3 book config ignores quote updates; if venue `book_type=L2_MBP` but only quotes supplied, orders "may appear as though they are never filled"; data granularity must match order book type; cannot generate higher granularity from lower-level data.[12? actually 11]
- **NautilusTrader**: precision mismatch on generated fill normalizes when compatible else warn+skip; after 20 consecutive mismatches logs error.[4]

---

## 3. Specification: test suite for a replay/simulation engine

Each requirement below: **ID | What to test | Oracle / test method | Failure mode caught | Evidence anchor | Level**.

### A. Determinism & reproducibility

**A1. Same seed, identical run.** Run same config, same seed (and same component registration order) twice; compare trade list, order IDs, timestamps, final positions/balances. Oracle: byte-identical (or field-exact) event log; deterministic trade ID scheme gives exact expected IDs. Fails on: unseeded RNG in fill model, hash-map iteration order, hidden state carry-over. Evidence: ABIDES guarantees identical simulation under same seed/config;[1] Nautilus deterministic TradeId across runs.[6] **Level A (for those systems); spec requirement A.**

**A2. Cross-config independence.** Change one agent/strategy parameter that consumes randomness; verify other agents' random streams unchanged. Oracle: per-agent PRNG isolation; A/B difference only in modified component. Evidence: ABIDES per-agent derived PRNG statement.[1] **Level A.**

**A3. Reset semantics.** After `reset()`, re-run; verify orders/positions/balances/timers/sequential IDs cleared and filled models restart from seed; verify data and registrations retained. Oracle: `BacktestEngine.reset()` documented contract.[6] **Level A.**

**A4. Seed scope isolation.** Change replay data or strategy while keeping fill-model seed; verify model draws unchanged; and change a non-fill component; verify it does not silently reset/alter fill-model stream unless documented. Oracle: seeded fill model separate from data/ordering.[4] **Level A.**

**A5. Equal-timestamp ordering.** Construct inputs with identical `ts_init` across streams and within stream; verify documented tie-break (stream registration order; within-stream input order). Oracle: documented contract.[11] **Level A.**

**A6. Multi-stream merge determinism.** Add data in different batch registrations (same total order); verify identical replay sequence where documented order preserved; detect unstable merge sort on timestamp ties. Oracle: sorted-by-ts_init replay with documented tie-break.[11] **Level A/C.**

**A7. Deterministic trade ID across reset.** Verify `TradeId` never collides with a previously minted one across engine resets and bounded length. Oracle: FNV-1a hash + counter + ts monotonicity contract.[6] **Level A.**

### B. Data/input validation (replay clock and feed)

**B1. Timestamp monotonicity/event order.** Feed intentionally reversed exchange timestamps and negative feed latency; validator must reject (`validate_event_order` ValueError) or repair via documented correction; re-validate passes. Oracle: HftBacktest `validate_event_order`, `correct_event_order`, `correct_local_timestamp`.[9] **Level A.**

**B2. Event flag correctness.** Each row carries valid event-type flags; `EXCH_EVENT` sequence monotonic in exchange ts; `LOCAL_EVENT` monotonic in local ts; exchange ts ≤ local ts after correction. Oracle: same doc rules.[9] **Level A.**

**B3. Partial snapshot/event completeness.** Truncate an order-book delta batch so `F_LAST` missing at boundary; engine must fail with named instrument (or document behavior). Oracle: Nautilus batch rules.[11] **Level A.**

**B4. Granularity mismatch detection.** Configure L2/L3 venue but supply quotes/bars only; must reject or fail loudly (or documented "never filled" outcome); test L1 venue ignoring deltas. Oracle: data/venue table.[11] **Level A.**

**B5. Precision/units validation.** Supply quote with incompatible precision; expect warning+skip + summary counter; supply new order with incompatible precision; expect reject; verify counter after 20 consecutive mismatches escalates.[4] **Level A.**

**B6. Snapshot completeness & rebuild equivalence.** Compare book state from incremental replay vs from snapshot + replay; oracle: equal top-N levels and visible depth at checkpoints. Evidence: HftBacktest requires initial snapshot for complete depth; snapshot reconstruction utilities exist.[9][20] **Level B/C.**

**B7. Hidden/corrupt data patterns.** Negative prices/zero quantity; crossed book after every event; gaps beyond documented tolerance; assert documented handling (skip/warn/fail) rather than silent acceptance. [C, derived from Nautilus validation behavior][4] **Level C.**

### C. Matching-engine invariants (book & priority)

**C1. Best-price / FIFO priority.** Construct book with multiple orders at same level and across levels; submit aggressive orders; assert fills hit best price first, then oldest order at level. Oracle: ABIDES FIFO "oldest order selected" and price-time rules;[1][2] OrderBook-rs price-time priority property.[12] **Level A.**

**C2. Quantity conservation.** For each order: `submitted = executed + resting + cancelled` and per-book `sum(visible) + executed` matches; property-test over randomized order/flow. Oracle: OrderBook-rs explicit conservation (`executed + resting == submitted`);[12] own invariant. **Level A (anchor) / C (general spec).**

**C3. Price-time modify rule.** Decrease qty preserves priority; increase moves to back; price change resets priority; cancelled/rejected modify does not truncate state. Oracle: ABIDES `update_order_quantity` doc (decrease preserves, increase moves back, insert by ID for priority restore);[14] Nautilus `OrderPriorityResetPolicy` (`PRICE_CHANGE` preserves on qty change; `ANY_MODIFY` resets);[16] ABIDES `insert_by_id` supports priority insertion.[14] **Level A.**

**C4. Rejection accounting.** Invalid order (unknown symbol, bad precision, nonpositive qty, insufficient balance/margin) must be rejected with reason; book unchanged; no state leak. Oracle: ABIDES warning-discard; Nautilus reject with reason; OrderBook-rs explicit error.[12][14] **Level A.**

**C5. Cancel/partial-cancel semantics.** Cancel of absent order returns error; partial cancel reduces leaves without priority loss (or per policy); replace semantics defined. Oracle: ABIDES `cancel_order`, `partial_cancel_order`, `replace_order`; Nautilus cancel rules.[14][15][16] **Level A/B.**

**C6. Self-trade prevention / STP.** Verify STP action (cancel/reject) per venue; custom policy tested. [Not observed in primary sources except OrderBook-rs mention of self-trade-prevention maker cancel? README mentions "failed self-trade-prevention maker cancel aborts the sweep"][12] **Level B/C.**

### D. Fill models, queue & slippage

**D1. Queue-model monotonicity/bounds.** With `RiskAverseQueueModel`, cancellations cannot advance queue; only trades at price advance; with `ProbQueueModel`, probability at head = 0 (all decreases after order) and at tail = 1 (all before), per docs' stated endpoint constraints. Oracle: HftBacktest statement; custom implementation assertions. **Level A/B.**

**D2. Partial fill sizing rule.** When counterparty trade quantity < resting qty and order at front, fill ≤ trade size; `PartialFillExchange` partial-fill path; `NoPartialFillExchange` full-fill condition table. Oracle: HftBacktest explicit condition tables.[7] **Level A.**

**D3. Liquidity-taking fill realism guard.** Taking order larger than displayed best size: documented behavior (HftBacktest warns unrealistic; Nautilus walks levels and partial fills, L1 residual one tick worse subject to protection). Test exact boundary cases (qty exactly = displayed; > displayed; missing depth). Oracle: tables in docs.[4][7] **Level A.**

**D4. Slippage probability distribution.** With `prob_slippage=0.5`, run ≥10k independent fills on identical eligible states; empirical slip frequency ≈ 0.5; with 0.0/1.0 verify exact; with L2/L3 data verify no model slippage applied. Oracle: documented parameter semantics + binomial CI. **Level A (semantics), C (statistical threshold).**

**D5. `prob_fill_on_limit` empirical rate.** Similar Monte Carlo; verify touched-but-not-crossed limit fills at rate; crossing rule independent. Oracle: doc parameter definitions.[3] **Level A/C.

**D6. Residual L1 fill rule & price protection.** Verify market-style residual fills one tick worse after displayed size exhausted; verify boundary exclusion at `ask + points*increment` / `bid - points*increment`, min/max price, zero/negative price; verify `price_protection_points=0` disables. Oracle: exact formulas in doc.[4] **Level A.**

**D7. Liquidity consumption toggle.** With `liquidity_consumption=True`, two orders consuming same displayed size: total fills ≤ displayed size; toggle off allows reuse; consumption reset on displayed size change / Delete side / snapshot rules; L3 per-order; synthetic book consumption caveat. Oracle: doc rules.[4] **Level A.**

**D8. Queue-position tracking & reset policies.** With `queue_position=True`, verify ahead quantity snapshots on acceptance, reductions on same-side trades at price, fill-eligible at zero ahead; verify modify resets priority per `PRICE_CHANGE`/`PRICE_OR_QUANTITY_INCREASE`/`ANY_MODIFY`; verify `NO_AGGRESSOR` optimistic behavior flagged/expected. Oracle: detailed lifecycle text.[16] **Level A.**

### E. Latency and timing

**E1. Latency application points.** Inject deterministic latency model with known values; verify feed latency shifts local receipt timestamps, order-entry delays arrival at matching engine, order-response delays local receipt; verify release semantics for delayed commands per settlement-point table. Oracle: HftBacktest three latency categories;[8] Nautilus settlement-point rules.[5] **Level A.**

**E2. Latency distribution sampling.** With cubic/random latency model, empirical distribution of `min + a/x^3` matches analytic; deterministic mode exact. Oracle: ABIDES formula & jitter doc; MLE/KS check. **Level A/C.**

**E3. Same-timestamp & causality.** Event at exact boundary: market update and command at same timestamp; verify documented precedence (resting orders see incoming market before new orders; zero latency commands settle within cycle); no command executed against stale book. Oracle: Nautilus three-phase loop.[5] **Level A.**

**E4. Latency model data interpolation.** With `IntpOrderLatency`, boundary/interpolation values match piecewise linear formula given in example; missing/negative latency documented behavior. Oracle: HftBacktest interpolation code; negative-latency TODO in code notes.[5? actually accelerated tutorial] **Level A/B.**

### F. Fees, PnL, accounting

**F1. Fee schedule arithmetic.** Maker vs taker rates applied to correct side/qty/price; zero-rate baseline; rebates (negative rate) supported; per-venue explicit config required. Oracle: Nautilus `MakerTakerFeeModel` and venue-config rule;[11] HftBacktest fee model config;[10] OrderBook-rs fee overflow reject.[12] **Level A/B.**

**F2. Rounding/precision of fees & notionals.** Check exact arithmetic and overflow rejection rather than clamping/dropping. Oracle: OrderBook-rs checked fee/notional rules.[12] **Level B.**

**F3. Realized PnL / position consistency.** Sum of fills × price − fees = position cash flows; verify across resets, partial fills, funding settlements. Oracle: algebraic invariant + Nautilus funding rules.[15] **Level A/C.**

**F4. Funding settlement timing.** With `FundingRateUpdate`, payment only when `ts_event` lands on `next_funding_ns` boundary; balance and position adjustment signs; missing boundary behavior. Oracle: Nautilus funding doc.[15] **Level A.**

### G. Reconciliation with live

**G1. Live-state divergence model.** For a live run, reconcile local cache vs venue reports at startup (cached state vs no cached state paths); generate missing events; external orders claimed/unclaimed; verify order/position matches venue. Oracle: Nautilus reconciliation model/scenarios.[18] **Level A/B.**

**G2. Unknown/in-flight command handling.** Simulate command unknown outcome (timeout, disconnect); verify it stays in-flight, retries, resolves via stream/poll/reconciliation; no silent conversion to definitive failure; provenance of terminal reconciliation event. Oracle: live docs and reconciliation doc.[18] **Level A.**

**G3. Backtest-live difference checklist.** Explicitly set and document: venue rules; transport failure policy; callback delivery throughput (backtest delivers all pending callbacks per time advance vs live up to 1,024 per loop turn); persistence boundary; external activity; reconciliation presence. Test that every difference is visible or suppressed deliberately, not defaulted. Oracle: Nautilus list of differences.[6] **Level A.**

**G4. Backtest lacks reconciliation — assert.** In backtest mode, venue reports/reconciliation absent; confirm no hidden dependency on venue reconciliation or fill-void events. Oracle: "Backtesting controls both order execution and the resulting state, so it does not need venue reconciliation"; "simulated venue never emits fill voids."[18][17] **Level A.**

**G5. Live calibration loop.** Compare live vs backtest equity curve and position on one chart; identify latency and queue-model discrepancies; collect own feed latency & order latency (via unexecutable probe orders); adjust model; re-run at increasing size checking discrepancy growth. Oracle: HftBacktest guidance checklist.[19] **Level B.**

### H. Bar-driven execution

**H1. OHLC path ordering.** For bar with known OHLC, test deterministic intrabar sequence: default Open→High→Low→Close or adaptive (open closer to extreme first); equal volume split across four points with remainder at close; verify stop/target fill order depends on path. Oracle: Nautilus bar execution doc.[11] **Level A.**

**H2. Bar timestamp convention.** Bar `ts_init` must represent close; wrong convention makes bar visible before formed. Test sample data. Oracle: doc.[11] **Level A.**

**H3. No look-ahead.** Strategy using current bar open in `on_bar` must be flagged as look-ahead; engine processing next bar's open before dispatch documented. Test harness must not encourage it. Oracle: doc.[11] **Level A.**

### I. Cross-implementation / oracle validation

**I1. Differential testing against an independent engine.** Replay identical event stream through two implementations (e.g., own engine vs OrderBook-rs reference vs ABIDES-like exchange); compare per-step book snapshots and fills; any divergence is a test failure. Oracle: OrderBook-rs replay compares full maker state and raises `OutcomeMismatch`;[12] differential fuzzing practice. **Level B/C.**

**I2. Property-based tests.** Conservation output = f(input), non-negative prices, no negative qty, no crossed book left un-crossed after event, timestamps monotonic. Oracle: properties. **Level C (practice inferred from OrderBook-rs explicit conservation and replay checks).[12]**

**I3. Golden-run regression.** Fixed seed + fixed data + fixed strategy ⇒ stored golden event log; diff must be empty or explainable by versioned config change. **Level C (standard practice inferred from determinism contracts).**

**I4. Synthetic limit cases.** Empty book, one-level book, equal bid/ask, tick-size 1 vs large tick queue effects, full queue, zero fee vs high fee; behavior matches documented edge rules. **Level C.**

**I5. Adversarial data replay.** Out-of-order exchange/local timestamps, missing snapshots, duplicate events, precision-truncated feeds, extreme spreads. Expected: validator/corrector rejects or corrects; no silent success. Evidence anchors: HftB validation utilities; Nautilus precision/partial-batch behavior.[4][9][11] **Level B.**

---

## 4. Failure modes catalogue (symptoms → likely cause → test that catches it)

| Failure mode | Symptom | Likely cause | Catch with |
|---|---|---|---|
| Hidden non-determinism | Same seed/config gives different fills after unrelated code change | Unseeded RNG or shared state; model seed used for other randomness | A1, A4 |
| Hash iteration nondeterminism | Order of equal-timestamp events depends on run | Unstable tie-break or unordered map | A5, A6 |
| State leakage across runs | Second run differs when reset used | Reset doesn't clear component state; PRNG not reseeded | A3 |
| Look-ahead in bars | Backtest fantastic vs live | Next bar open processed before dispatch; strategy reads current open | H3 |
| Queue optimism | Passive fills too good vs live | `NO_AGGRESSOR` clearing queue; wrong queue model; `RiskAverse` vs `Prob` mismatch | D1, D8, G5 |
| Liquidity double-counting | Two simulated orders fill from same displayed size | `liquidity_consumption=False` (default) reuses size | D7 |
| Queue position rushes forward | Fill before actual queue depleted | Queue update on cancellation/modification instead of only trades (or model wrong) | D1, D8 |
| Unrealistic large taker fills | Market order fills huge size at top of book | HftBacktest no-impact assumption; insufficient `PartialFillExchange`/depth walk | D2, D3 |
| Slippage never/always applied | Return bias | `prob_slippage` default 0; L2/L3 ignores it; L1 moving tick logic | D4, D5 |
| Price protection ignored | Market order fills beyond boundary | Boundary not enforced or computed from wrong side | D6 |
| Bar path bias | Stops always hit before targets | Intrabar ordering heuristic mistaken for real sequence | H1 |
| Fill at missing trade price | Wrong price basis | Trade-driven fill not bounded to limit price | D3, D8 |
| Fee accounting double-count or omission | Equity differs by fee | Fee not applied per venue; rebates sign; overflow clamp | F1, F2 |
| Snapshot/event boundary miss | Book state gap at start | Missing/truncated snapshot; unclosed delta batch | B3, B6 |
| Precision truncation | Silent size/price mismatch | Feed precision ≠ instrument precision; mismatches skipped | B5 |
| Event-order reversal | Wrong sequencing of exchange vs local | Exchange/local timestamps out of order; negative feed latency unhandled | B1, B2 |
| Unknown outcome treated as failed/succeeded | Order lost or phantom after disconnect | Missing in-flight/reconciliation handling | G2 |
| Backtest/live semantics drift | Live results diverge despite same strategy | Callback throughput, venue rules, latency, no reconciliation in backtest | G3, G4, G5 |
| Optimism from synthetic book | Edge only in simulation | Synthetic fill models with arbitrary unit constants not scaled | D4, F1; model config audit |
| Overfitting to simulator bug | Strategy tuned to fill quirk | Validation missing/only one oracle | I1, I2, I3, I5 |

---

## 5. Avoiding strategy overfitting to simulator bugs

**Evidence-backed practices (A/B):**
1. **Validate simulator before strategy research.** HftBacktest explicitly places execution realism before overfitting concerns: "before you even consider issues like overfitting, you need confidence that your backtesting truly reflects real-world execution. For example, if you run a live trading strategy in January 2025, the backtest for that exact period should produce results that closely align with the actual results. Once you've validated that your backtesting can accurately reproduce live trading results, then you can proceed to deeper research, optimization, and considerations around overfitting."[13]
2. **Choose queue model by live alignment**, not by which yields best backtest P&L. HftBacktest's probability queue tutorial: "to determine the appropriate queue position model that aligns with the backtesting and real trading results"; "essential for accurate backtesting to find the proper queue position modeling by comparing backtest and real trading results."[10]
3. **Plot live and backtest equity curve + position together** as first diagnostic; check alpha, order prices; latency/queue are primary discrepancy drivers; start at small size and increase only while aligned.[19]
4. **Be conservative with queue model:** HftBacktest calls `RiskAverseQueueModel` "the most conservative model in terms of the chance of fill in the queue" (decreases only at tail; advance only on trades).[7]
5. **Recognize no-impact assumption:** large limit orders, partial fills, and market orders introduce discrepancies in replay-based backtests; align small size first.[19]

**Derived practices (C):**
- Run a **null-strategy** (no trading) baseline through the engine; any non-zero PnL, fees, or positions indicates accounting bug.
- **Parameter-stability sweep** across simulator settings (queue model, slippage probability, latency model): a strategy whose edge survives only one simulator configuration is an artifact; report parameter sensitivity surface like a robustness check.
- **Cross-simulator replication**: run same strategy/data on two engines; edge must survive both or be explained.
- **Hold-out validation on live or paper-traded sample** after simulator validation; calibrate simulator parameters on one period, verify on another.
- **Log every simulator assumption** used in a backtest (no-impact, queue model, fill probability, residual rule); attach to strategy report so the parent knows which assumptions carry the edge.

---

## 6. Practical acceptance checklist (concise)

- [ ] Determinism: same config + seed reproduces identical event stream (A1–A7)
- [ ] Reset and reuse of loaded data leaves no state leak (A3)
- [ ] Input validation rejects/corrects bad timestamp order, negative latency, partial delta batches, precision mismatch (B1–B5)
- [ ] Book invariants: best-price/FIFO, qty conservation, modify priority rules (C1–C5)
- [ ] Fill layer matches documented condition tables: partial vs full, liquidity consumption, price protection, trade-driven caps (D1–D8)
- [ ] Latency categories correctly separated and applied; distribution sampling verified (E1–E4)
- [ ] Fee/funding/PnL arithmetic exact; zero-rate baseline supported (F1–F4)
- [ ] Live reconciliation and unknown-outcome handling tested; backtest-vs-live difference list documented (G1–G5)
- [ ] Bar execution deterministic path, timestamp convention, no look-ahead (H1–H3)
- [ ] Differential testing vs second implementation or oracle; golden regression; adversarial data tests (I1–I5)
- [ ] Live calibration loop used before optimizing strategy; edge robustness reported across simulator settings (Section 5)

---

## 7. Open gaps / unverified (Level D or unobserved)

- No numeric "accuracy rate" or empirical validation statistic was found in the read docs for HftBacktest/Nautilus against live data; both prescribe qualitative calibration. Any percentage would be invented → leave unstated.
- The ABIDES paper's case studies (reproducing historical trades, market impact) compare visually; no formal numeric correctness benchmark extracted here.
- OrderBook-rs README used as source for engine invariants; its star count/popularity from GitHub search was observed but not needed.
- Whether ABIDES ExchangeAgent has fee handling was not exhaustively established (absence observed in inspected source sections only).
- Simulator-bug overfitting has no direct published incident in the read sources; the risk statement is derived from the documented assumptions (no market impact, queue model selection via live alignment) and is Level C.

---

## Sources

[1] arXiv 1904.12066 — *ABIDES: Towards High-Fidelity Market Simulation for AI Research* (abstract + full PDF text read) — https://arxiv.org/abs/1904.12066
[2] GitHub jpmorganchase/abides-jpmc-public — README + `abides-markets/abides_markets/order_book.py` (read raw, `main`) — https://github.com/jpmorganchase/abides-jpmc-public
[3] NautilusTrader docs — Backtesting › Fill Models — https://nautilustrader.io/docs/latest/concepts/backtesting/fill-models/
[4] NautilusTrader docs — Backtesting › Fill Prices and Matching — https://nautilustrader.io/docs/latest/concepts/backtesting/fill-prices-and-matching/
[5] NautilusTrader docs — Backtesting › Execution Flow — https://nautilustrader.io/docs/latest/concepts/backtesting/execution-flow/
[6] NautilusTrader docs — Backtesting › Backtest APIs and Repeated Runs — https://nautilustrader.io/docs/latest/concepts/backtesting/apis-and-runs/
[7] HftBacktest docs — Order Fill — https://hftbacktest.readthedocs.io/en/latest/order_fill.html
[8] HftBacktest docs — Latency Models — https://hftbacktest.readthedocs.io/en/latest/latency_models.html
[9] HftBacktest docs — Reference: Data Validation — https://hftbacktest.readthedocs.io/en/latest/reference/data_validation.html
[10] HftBacktest docs — Tutorials: Probability Queue Position Models — https://hftbacktest.readthedocs.io/en/latest/tutorials/Probability%20Queue%20Models.html
[11] NautilusTrader docs — Backtesting › Bar-Based Execution (also backs API notes? see [4]) — https://nautilustrader.io/docs/latest/concepts/backtesting/bar-execution/ ; Backtesting › Backtest Data and Venues — https://nautilustrader.io/docs/latest/concepts/backtesting/data-and-venues/
[12] GitHub joaquinbejar/OrderBook-rs — README (raw `main`) — https://github.com/joaquinbejar/OrderBook-rs
[13] Raw license files + README: https://raw.githubusercontent.com/nkaz001/hftbacktest/master/LICENSE (MIT), https://raw.githubusercontent.com/nautechsystems/nautilus_trader/develop/LICENSE (LGPL-3.0), https://raw.githubusercontent.com/jpmorganchase/abides-jpmc-public/main/LICENSE (BSD 3-Clause); HftBacktest README https://github.com/nkaz001/hftbacktest (quoted "Why Accurate Backtesting Matters" section)
[14] GitHub jpmorganchase/abides-jpmc-public — `abides-core/abides_core/latency_model.py`, `abides-core/abides_core/kernel.py`, `abides-markets/abides_markets/price_level.py` (raw `main`)
[15] NautilusTrader docs — Backtesting › Backtest Accounts and Margin — https://nautilustrader.io/docs/latest/concepts/backtesting/accounts-and-margin/
[16] NautilusTrader docs — Backtesting › Trade-Based Execution — https://nautilustrader.io/docs/latest/concepts/backtesting/trade-execution/
[17] NautilusTrader docs — Execution — https://nautilustrader.io/docs/latest/concepts/execution/
[18] NautilusTrader docs — Execution Reconciliation — https://nautilustrader.io/docs/latest/concepts/execution/reconciliation/ ; Live Trading — https://nautilustrader.io/docs/latest/concepts/live/
[19] HftBacktest docs — Debugging Backtesting and Live Discrepancies — https://hftbacktest.readthedocs.io/en/latest/debugging_backtesting_and_live_discrepancies.html
[20] HftBacktest docs — Data — https://hftbacktest.readthedocs.io/en/latest/data.html
[21] NautilusTrader docs — Backtesting › Backtest APIs and Repeated Runs (equal-timestamp ordering, reset) — https://nautilustrader.io/docs/latest/concepts/backtesting/apis-and-runs/
[22] arXiv 2110.14771 — *ABIDES-Gym: Gym Environments for Multi-Agent Discrete Event Simulation and Application to Financial Markets* — https://arxiv.org/abs/2110.14771
