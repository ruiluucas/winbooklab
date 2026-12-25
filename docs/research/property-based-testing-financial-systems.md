# Property-Based, Stateful, Differential and Metamorphic Testing for Event-Driven Financial Systems

Research brief · retrieval date 2026-12-24 · citation ledger `/home/rui/.hermes/profiles/quant/cache/scratch/pbt/ledger.json`

**Evidence levels used below** (per this brief):
- **A** — primary artifact observed directly: source code, official docs, paper text, or a bug log tied to a test.
- **B** — secondary description (README claim, Wikipedia summary, survey abstract) that describes a practice but is not itself the primary execution.
- **C** — inference drawn from A/B material; proposed property not yet executed on a system.
- **D** — convention/parameter choice; no oracle can arbitrate it, treated as config.

---

## 0. Answer in one paragraph

For an event-driven trading stack, the highest-value tests are not example-based unit tests over a fixed sequence of events. They are rule-based state machines that generate programs of operations against a model oracle [1]. They are differential tests against a second independent implementation [18]. They are metamorphic relations for calculations that have no oracle at all [24]. Real, observable evidence for all three exists in open financial code and bug logs [13]. Section 4 gives concrete properties for a LOB/session/risk/execution system; each names the failure it catches.

---

## 1. State space and vocabulary

- **System under test (SUT)**: an event-driven engine — limit order book, session timestamp state machine, risk-gate, execution/reporting pipeline, or a replay engine.
- **Random variable**: a sequence of *operations* (add/cancel/reduce/execute/quote/update) and the generated values inside them; under test we quantify over all finite sequences.
- **Information set**: the engine's observable state after each operation (book levels, positions, order statuses, sequence counters); a *model* or *reference implementation* supplies the expected value where an oracle exists.
- **Controls**: the generator's distribution (sizes, price grids, invalid-message rate), the number of examples, and the shrinker.
- **Measure**: deterministic (seeded) generation; a failing generated sequence is a counterexample, not a probability claim.

Sources distinguish three families:
1. **Property-based testing (PBT)**, after QuickCheck: "QuickCheck is a tool which aids the Haskell programmer in formulating and testing properties of programs" [6]; properties are universally quantified and falsified by generated inputs, then reduced to a minimal failing case [26].
2. **Stateful / model-based (MBT)**: generate *action sequences*, not just values [1][27].
3. **Metamorphic testing (MT)** and **differential testing (DT)**: no per-case oracle; compare outputs of transformed inputs or of two implementations [24][25].

---

## 2. Mechanism and evidence per technique

### 2.1 Hypothesis rule-based state machines (stateful / model-based)

**Mechanism (A).** Hypothesis's `RuleBasedStateMachine` "generate not just data but entire tests… a number of primitive actions that can be combined together, and then Hypothesis will try to find sequences of those actions that result in a failure" [1]. Rules can be chained and `Bundle` passes values between them [1]. The `@invariant` decorator "marks a function to be run after every step" [1]. Shrinking is integrated with generation, unlike type-based shrinking [5], and a failing state machine prints a replayable Python program [1].

**Real bug evidence (A).** MacIver's heap example: a deliberately wrong `heappop` is found by a `@given` list test with the shrunk failure `test_pop_in_sorted_order(ls=[0, 1, 0])` [3]. depthforge's `BUGS.md` records defects *found by its own tests* [8][13] — an AVL tree whose heights went wrong after removals, shrunk by Hypothesis to "insert 1, 2, 3, 4, 5, then remove 2"; the author notes that **"comparing book state alone did not reveal it"** because the tree silently lost its O(log L) guarantee [13].

**Limits (A).** BUG-002 in the same log: a nonsense order ID crashed the publisher with `TypeError: unhashable type: 'list'`; the fix rejects non-`int` IDs [13]. The author notes both implementations shared a flaw — **"Both implementations sharing a flaw is why differential testing alone is not enough; a hand-written expectation found this one"** [13]. Also `max_examples` defaults ("The default is not always enough for Hypothesis to find a failing example", [4]).

### 2.2 Differential testing (two implementations)

**Mechanism (A/B).** "In differential testing two programs A and B should give the same answer with any randomly chosen input. If their outputs differ this indicates an error or computer bug" [25]. Applied to PBT, a *reference model* is paired with an optimized implementation and both are driven by the same generated stream ([35], [18]).

**Real examples (A).**
- **orderbook-rs** (Rust): a port of a Go matching engine "checked against the Go matching-engine on a recorded 50k-command flow" [17]; ADR 0002 says "the Go implementation is the specification" and that **"Unit tests ported by hand catch the rules someone thought of. They do not catch a difference nobody thought of"** [18]. Its `against_reference.rs` runs `proptest` sequences against a naive `RefBook` — "one unsorted vector, a linear scan for the best order" [18].
- **depthforge**: `optimized` books vs a `ReferenceBook` after *every* message; `test_equivalence.py` compares every query (`best_bid`, `best_ask`, `depth`, `order`, `queue_position`) so "an error in one cannot hide behind a correct `state()`" [11]. A 150k-message stress run compares two optimized indexes against each other when the reference is too slow [11].
- **depthforge**'s `test_feed.py` pins a regression for the nonsense-ID crash (`test_nonsense_ids_are_rejected_not_fatal`) [12].
- **wikycool/orderbook** compares a brute-force scan (`test_depth_matches_ground_truth`) and asserts `maker_fills == taker_fills` [16].
- **Mica** automates observational-equivalence testing of OCaml modules with generated PBT harnesses [35].

### 2.3 Metamorphic testing (oracle-free properties)

**Mechanism (A/B).** "Metamorphic testing (MT) is a property-based software testing technique, which can be an effective approach for addressing the test oracle problem and test case generation problem. Metamorphic relations (MRs) are necessary properties of the intended functionality of the software" [24]. Standard shape: run `f(x)` and `f(T(x))` for a relation-preserving transformation `T`, then assert the relation on the outputs.

**Real examples (A/B).**
- **FHE frameworks (HERTA)**: "HERTA leverages metamorphic testing to uncover deep-seated implementation bugs" in fully-homomorphic-encryption frameworks, where arithmetic outputs are hard to oracle [29].
- **Zero-knowledge pipelines**: a fuzzer for ZK circuit pipelines "uses metamorphic test ora…" to detect logic bugs whose consequences "could be catastrophic" and "cause significant financial and reputational damage" [28].
- **Financial LLM apps (FinMetaTest)**: metamorphic relations such as "MR-01: Transaction Order Invariance" (shuffle transactions, total must be unchanged) and text-noise invariance [31].
- **LLM controls in accounts payable (Plumbline)**: a "metamorphic control-testing harness for LLM agents" that varies inputs while preserving meaning to localise a skipped control [32].

### 2.4 Shrinking is what makes the counterexample usable

The shrunk input is the deliverable. A review of the tests themselves is also possible: depthforge ships a `mutation_check.py` that plants bugs to check the tests catch them [33]. An empirical study compares shrinking across QuickCheck, Hedgehog and Falsify and measures both "effectiveness, using tree edit distance to a ground-truth minimum found by exhaustive search, and cost" [34]; Hypothesis's integrated shrinking contrast with type-based shrinking is argued in [5]. depthforge's bug log gives concrete shrunk sizes ("insert 1, 2, 3, 4, 5, then remove 2") [13].

### 2.5 Protocol / database consistency

Jepsen "has analyzed dozens of databases, coordination services, and queues—revealing replica divergence, data loss, stale reads, read skew, lock conflicts, and much more" [30]. This is the empirical link between linearizability-style properties and failure reporting for stateful, concurrent systems — the same shape a session/replay engine needs (see P-DET/P-IDEM, §4).

---

## 3. What real finance code actually asserts (A)

| Codebase | Generator | Properties actually asserted | Evidence |
|---|---|---|---|
| wikycool/orderbook (Python, Hypothesis) | `st.lists(operation, max_size=60)`, 300–3000 examples | book never crosses (`bid < ask`); `filled + remaining == quantity`; maker fills == taker fills; trade at maker price, taker price limit respected; depth equals brute-force scan [16] | A |
| depthforge (Python, Hypothesis) | `bodies`, `st.integers`, `st.sampled_from`, 40-step stateful | `while LIVE, state == history[last]`; `check_invariants()`; `Snapshot.from_json` round-trip [10][11][14] | A |
| orderbook-rs (Rust, proptest) | byte vec up to 3000, 300 cases + 20×40k fixed seeds | identical events and resting orders vs Go reference; book invariants; zero allocations [17][18][19] | A |
| jasonpereira518/limit-order-book (OCaml, Quickcheck) | randomized submit/cancel/modify sequences | no crossed book; `submitted = resting + canceled + 2 × traded`; price-time monotonicity [20][21] | A |
| Rishaan-code/limit-order-book (Python) | 4 Hypothesis property tests | book never crosses; qty conservation; no buyer above limit [22][23] | B (README) |
| FinMetaTest (Python, synthetic) | shuffle / noise transforms + mock LLM | total invariant under transaction reorder and text noise; hallucination check [31] | B (README) |

The conservation identity in the OCaml README (`submitted = resting + canceled + 2 × traded`) shows the `2×` factor explicitly because each trade removes quantity from *both* the aggressor and a resting order [21]. That is exactly the kind of relation a hand-written test often gets wrong by a factor of two.

---

## 4. Proposed concrete properties for a LOB / session / risk / execution system

Each property is stated as a testable predicate over a generated sequence of operations. `ops` is any finite list from a generator; fail if the predicate is false for any `ops`. Evidence level is for the property *as proposed here* (**C**) unless the anchor is an observed code fact (**A**).

### P-DET — Determinism / replay identity
**Property.** For the same input stream and config, `run(ops) == run(ops)` field by field across two fresh runs (event list, order IDs, fills, final book snapshot, position). Also: replaying the same recorded tape twice gives byte-identical output.
**Why.** Event-driven engines silently depend on hash-map iteration order, unseeded RNG, or wall-clock. Determinism is the precondition for every differential and golden test.
**Catches.** A tie-break implemented with an unordered map: two same-timestamp events come out in different orders in two runs; the position at end of day differs. Real instance: same-timestamp tie-break is a documented contract in the replay engines studied in the repo spec [37].
**Anchor.** [37] (replay determinism requirements A1–A7).

### P-IDEM — Idempotency of duplicate delivery
**Property.** `apply(apply(s, m), m) == apply(s, m)` for every message `m` when messages carry a sequence number: a duplicate delivery at or below `last_seq` returns `DUPLICATE` and changes no state.
**Why.** Network retries, reconnect floods and duplicate feed delivery are the norm; an execution/report pipeline that applies the same fill message twice double-counts position.
**Catches.** A fill replay that re-applies an `EXECUTE` message after a reconnect, doubling the execution quantity. In depthforge's model, the invariant is that a message with `seq < expected` yields `Outcome.DUPLICATE`; the stateful test asserts this and a duplicate path that mutates the book fails it [10].
**Anchor.** [10] (test_recovery_stateful asserts duplicate handling).

### P-QCONS — Quantity conservation (book)
**Property.** For the whole book and for every order: `submitted == resting + cancelled + 2 * traded` (the `2×` because a trade reduces both aggressor and maker) and `filled + remaining == original` per order; `maker_fills == taker_fills`.
**Why.** It is the accounting identity of a book. Any partial-fill, cancel, modify or self-trade path that loses or invents a share breaks it immediately.
**Catches.** A modify that reduces quantity but rounds the residual wrongly; a FOK that partially fills and forgets to roll back; a self-trade prevention that cancels the maker but leaves the taker's remaining as if it had traded. Real invariant asserted by [16][21], and the OCaml README's `2×` factor is the exact failure mode of getting it wrong [21].
**Anchor.** [16][21] (asserted in real repos), [15] for the shape.

### P-BOOK — No crossed book / price-time priority
**Property.** After every accepted operation, if both sides non-empty then `best_bid < best_ask`; within a price level, fills hit the oldest resting order first; an aggressive order never trades at a price worse than its limit; execution price is the maker's price.
**Why.** A crossed book means the matcher failed to consume available liquidity; skipping an older order at the same price breaks the fairness rule that defines a FIFO book.
**Catches.** A limit order that crosses but is only partially matched and remains resting on the wrong side; a repricing modify that keeps its old queue position and jumps ahead of older orders. Asserted in [16][20][21].
**Anchor.** [16][20][21].

### P-TEMPORAL — Temporal consistency of the tape
**Property.** Sequence numbers strictly increase by 1 across applied messages with no gaps; for each record, exchange timestamp ≤ local timestamp (non-negative feed latency); `last_seq` only advances on an applied message; replaying a snapshot at `seq` then applying `seq+1..` reproduces the live state.
**Why.** Event order is the system's definition of "what happened". Out-of-order events from a buffered feed produce state that was never true.
**Catches.** A feed that delivers event 41 before 40 under jitter; a replay engine that treats the local receipt time as the event time. depthforge's design makes `LIVE` mean "state equals applying every message `1..last_seq` in order" [9][14]; the repo spec's B1/B2/A5 test this for replay engines [37].
**Anchor.** [14] (invariant I11), [37].

### P-POS — Position invariants
**Property.** After any prefix of operations: `position == sum(trade delta)`; a buy fills increases position by the filled quantity and reduces cash by `price*qty + fee`; a sell does the reverse; `position == 0` when all orders are closed; unrealized + realized PnL reconciles to the cash change.
**Why.** Position is the number that drives risk limits and PnL. A single missed fill or a sign error shows up only here.
**Catches.** A partial fill whose remaining is re-submitted by the engine (duplicate position); a sell that increases position because the side enum was mapped wrong. In winbooklab's execution classifier, the code explicitly refuses to resend the remainder on partial execution because "o restante NAO e reenviado (pode ser preenchido pelo broker, e reenviar duplicaria)" [38] — the property is that a partial fill never silently becomes a new order.
**Anchor.** repo code [38] (partial-execution semantics), proposal C.

### P-RISK — Risk limits are never exceeded
**Property.** A decision function `pode_operar(retrato, limites)` returns `permitido=False` whenever any of: daily loss ≥ limit, position loss ≥ limit, exposure > max contracts, consecutive losses ≥ cap, data age > max, price deviation > max; and never returns `permitido=True` when the source is unavailable (`fonte != corretora`) or the PnL is `None`.
**Why.** The risk gate is the last line of defence; a fail-open branch on missing data is the classic catastrophic bug.
**Catches.** `if fonte == "corretora"` guard that lets `fonte == "indisponivel"` fall through to "allowed" when PnL is unknown — the code comment in `risco.py` states the rule: "P&L da corretora indisponivel — sem isso nao se sabe se o limite foi estourado, e nao saber nao autoriza operar" [38]. A generated test over arbitrary `RetratoRisco` (including `None` fields) catches any fall-through.
**Anchor.** [38] (code states the intended rule).

### P-RECOVERY — Persistence and recovery round-trip
**Property.** `Snapshot.from_json(snapshot.to_json()) == snapshot` for every valid snapshot; recovering from a snapshot at `seq` and replaying `seq+1..` yields exactly the state obtained by applying `1..` to a fresh book; a failed recovery leaves the previous state untouched.
**Why.** Recovery is where the book and the tape re-join; if the snapshot round-trip is not exact, restart silently loses or invents resting orders.
**Catches.** A snapshot serializer that drops the per-level FIFO ordering, so after restart an older order is now behind a newer one; or accepts `"version": true` as version 1 because `True == 1` in Python — exactly depthforge's BUG-003 [13]. Their "I12 | Failed recovery changes nothing" is the no-change-on-failure clause [14].
**Anchor.** [13][14].

### P-VALID — Valid state transitions only
**Property.** Every state transition is legal per the lifecycle graph (absent → active → removed; no zero-quantity state; a completed order leaves nothing); an operation that is invalid (bad field, unknown ID, quantity exceeding remaining) is rejected *without* mutating state, and the rejection has a reason.
**Why.** An invalid operation that partially mutates state corrupts the book in a way no later operation can undo.
**Catches.** A reduce exceeding remaining that clamps silently instead of rejecting — depthforge's design says oversized reductions "are rejected, never clamped: clamping would hide the fact that our book and the publisher's disagree" [14]. Also a `CANCEL` on an unknown ID that deletes a live order because of a bad dict lookup. Their invariant I1–I5 are the per-step legality checks [14].
**Anchor.** [14].

### P-METAMORPHIC — A small set of MRs for oracle-free quantities
For formulas with no per-case oracle (PnL, fees, indicators, LLM outputs), assert relations instead:
- **Scale invariance**: multiplying all prices and quantities by `k` (within tick rules) scales notional and fees by `k`/`k²` per their definition; and a zero-cost "null strategy" yields zero PnL.
- **Reorder invariance**: the final book state and total volume are invariant under permuting orders that do not cross (as FinMetaTest does for transaction totals [31]).
- **Monotonicity**: raising a bid limit cannot decrease the fill quantity; tightening a risk limit cannot increase `permitido`; increasing slippage cannot improve net reward.
- **Idempotent aggregate**: recomputing a candle from the same ticks twice gives the same OHLC.

These are **C** (proposed), with the relation *idea* anchored at [24] and the financial-instance pattern at [31].

---

## 5. Failure catalogue mapped to properties

| Failure | Property that catches it | Observed anchor |
|---|---|---|
| Duplicate fill applied on reconnect | P-IDEM | [10] |
| Partial fill re-sent as a new order | P-POS | [38] |
| Wrong shrinking factor in conservation identity (missing `2×`) | P-QCONS | [21] |
| Limit order left resting on wrong side after partial match | P-BOOK | [16][20] |
| Out-of-order / reversed timestamps in replay | P-TEMPORAL | [14][37] |
| Risk gate allows trade when PnL is unknown | P-RISK | [38] |
| Restart loses FIFO ordering at a price level | P-RECOVERY | [13][14] |
| Oversized reduce clamped instead of rejected | P-VALID | [14] |
| Two runs of the same tape differ | P-DET, differential | [11][18] |
| Both impls share a flaw | P-METAMORPHIC / hand-written expectation | [13] |
| Nonsense field crashes the publisher (unhashable list as ID) | P-VALID (+ robust generator) | [13] |

---

## 6. Evidence ledger (what was actually read, and its limits)

**A (primary observed):** Hypothesis docs [1][2]. MacIver articles [3][5]. QuickCheck paper [6]. depthforge repository, bug log, design and tests [7][13][14]. wikycool/orderbook [15][16]. orderbook-rs [17][18][19]. jasonpereira518 README [20][21]. FinMetaTest [31]. Plumbline [32]. HERTA abstract [29]. ZK-pipeline abstract [28]. Jepsen [30]. Shrinking eval [34]. Mica [35]. Chin & Pearce [36]. winbooklab repo-local specs [37][38].

**B (secondary claim):** Rishaan README [22][23]. Wikipedia summaries of MT [24] and DT [25].

**C (this brief's proposals):** P-DET through P-METAMORPHIC are proposed predicates; the anchors show they are shaped after real invariants but were not executed here against winbooklab.

**D (config):** thresholds in risk gates and indicator tolerances are parameter choices with no oracle.

**Retrieval limits.** The web-search backend returned empty results for the session; all sources came from direct HTTP fetches (github.com HTML, raw.githubusercontent.com, arxiv.org HTML/API, Wikipedia, hypothesis.readthedocs.io, hypothesis.works, cs.tufts.edu PDF). GitHub code search required sign-in and was not used; repo files were read directly from `raw.githubusercontent.com` at `main`. Two attempted URLs returned 403 (`cs.ubc.ca`, `sec.gov`) and were not cited. No claim here was verified by executing the cited test suites; bug-log quotes are the repositories' own reports, not re-runs.

## Sources

[1] https://hypothesis.readthedocs.io/en/latest/stateful.html — Stateful tests - Hypothesis 6.178.0 documentation
[2] https://hypothesis.readthedocs.io/en/latest — Hypothesis documentation (home)
[3] https://hypothesis.works/articles/rule-based-stateful-testing — Rule Based Stateful Testing (MacIver, hypothesis.works)
[4] https://hypothesis.works/articles/how-not-to-die-hard-with-hypothesis — How not to Die Hard with Hypothesis (Chammas)
[5] https://hypothesis.works/articles/integrated-shrinking — Integrated vs type based shrinking (MacIver)
[6] https://www.cs.tufts.edu/~nr/cs257/archive/john-hughes/quick.pdf — QuickCheck: A Lightweight Tool for Random Testing of Haskell Programs
[7] https://github.com/SonsoriIssah/depthforge — SonsoriIssah/depthforge repository
[8] https://github.com/SonsoriIssah/depthforge/blob/main/BUGS.md — depthforge BUGS.md
[9] https://github.com/SonsoriIssah/depthforge/blob/main/DESIGN.md — depthforge DESIGN.md
[10] https://raw.githubusercontent.com/SonsoriIssah/depthforge/main/tests/test_recovery_stateful.py — depthforge tests/test_recovery_stateful.py
[11] https://raw.githubusercontent.com/SonsoriIssah/depthforge/main/tests/test_equivalence.py — depthforge tests/test_equivalence.py
[12] https://raw.githubusercontent.com/SonsoriIssah/depthforge/main/tests/test_feed.py — depthforge tests/test_feed.py
[13] https://raw.githubusercontent.com/SonsoriIssah/depthforge/main/BUGS.md — depthforge BUGS.md (raw)
[14] https://raw.githubusercontent.com/SonsoriIssah/depthforge/main/DESIGN.md — depthforge DESIGN.md (raw)
[15] https://github.com/wikycool/orderbook — wikycool/orderbook repository
[16] https://raw.githubusercontent.com/wikycool/orderbook/main/tests/test_properties.py — wikycool/orderbook tests/test_properties.py
[17] https://github.com/davifmn/orderbook-rs — davifmn/orderbook-rs repository
[18] https://raw.githubusercontent.com/davifmn/orderbook-rs/main/docs/adr/0002-conformance-with-go.md — orderbook-rs ADR 0002 conformance with Go (raw)
[19] https://raw.githubusercontent.com/davifmn/orderbook-rs/main/tests/against_reference.rs — orderbook-rs tests/against_reference.rs (raw)
[20] https://github.com/jasonpereira518/limit-order-book — jasonpereira518/limit-order-book repository
[21] https://raw.githubusercontent.com/jasonpereira518/limit-order-book/main/README.md — jasonpereira518 limit-order-book README (raw)
[22] https://github.com/Rishaan-code/limit-order-book — Rishaan-code/limit-order-book repository
[23] https://raw.githubusercontent.com/Rishaan-code/limit-order-book/main/README.md — Rishaan-code limit-order-book README (raw)
[24] https://en.wikipedia.org/wiki/Metamorphic_testing — Metamorphic testing - Wikipedia
[25] https://en.wikipedia.org/wiki/Differential_testing — Differential testing - Wikipedia
[26] https://en.wikipedia.org/wiki/QuickCheck — QuickCheck - Wikipedia
[27] https://en.wikipedia.org/wiki/Model-based_testing — Model-based testing - Wikipedia
[28] https://arxiv.org/abs/2411.02077 — Fuzzing Processing Pipelines for Zero-Knowledge Circuits (arXiv 2411.02077)
[29] https://arxiv.org/abs/2501.00655 — Detecting and Understanding Vulnerabilities in FHE Frameworks (arXiv 2606.22519)
[30] https://www.jepsen.io/analyses — Jepsen analyses index
[31] https://github.com/Priyapajany/FinMetaTest — Priyapajany/FinMetaTest repository
[32] https://github.com/Bhargs24/plumbline — Bhargs24/plumbline repository
[33] https://github.com/SonsoriIssah/depthforge/blob/main/tools/mutation_check.py — depthforge tools/mutation_check.py
[34] https://arxiv.org/abs/2608.09935 — Evaluating Shrinking (Experience Report), arXiv 2608.09935
[35] https://arxiv.org/abs/2408.14561 — Mica: Automated Differential Testing for OCaml Modules, arXiv 2408.14561
[36] https://arxiv.org/abs/2103.00032 — Finding Bugs with Specification-Based Testing is Easy! (Chin & Pearce), arXiv 2103.00032
[37] private:a4c27a2e385e — winbooklab sim-validation-spec.md (repo-local) (private input)
[38] private:653ca7f8c756 — winbooklab docs/numerical-validation-qr.md (repo-local) (private input)
