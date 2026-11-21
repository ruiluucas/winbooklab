# Building a live microstructure engine in the domain layer

Porting research metrics (Volume Profile, Delta, OFI, absorption) out of one-off
analysis scripts into the running engine. The audit rules say *whether a number
can be trusted*; this file says *how to compute it incrementally without breaking
the hot path*, and which of those numbers you still cannot claim afterwards.

## Accumulate incrementally; never re-scan a window per event

A research script may recompute the profile from the full tick list on every
call, because callers are rare. In the live path events arrive at 20 Hz and the
cost is per event.

Keep a dict `price_bin -> level` that only ever grows, and update 2–3 floats per
print. Anything that says "rolling window" must also decrement on expiry —
`deque` plus a running total per side, not `sum(...)` over the deque.

**Profile the hot path before declaring it fast.** A first version measured
95 µs/tick against a 1 ms budget — technically passing, but 25× slower than it
needed to be. `cProfile` named the culprit in one run: a helper that summed the
whole window to refresh a total, called from inside the expiry loop — O(n²),
invisible from reading the code. Keep running totals per side (total, buy, sell)
and subtract on popleft. Result: 3.75 µs/tick.

**Write the budget as a failing test, not a comment.** A test that times N
events and asserts `us_per_event < 1000` turns the perf claim into something a
future change cannot quietly regress. Print the measurement so the number is in
the transcript, not just the assertion.

## Volume Profile specifics

- **Bin arithmetic is not `round()`.** Python's round is banker's: `round(2.5) == 2`,
  so prices alternate between rounding up and down and the bins stop being
  contiguous. Use `floor(price/bin + 0.5) * bin`.
- **Bin size is a parameter, not a constant.** 1 tick (5 pts on the index) is
  the default; 15 or 25 group ticks and smooth the POC at the cost of a wider
  Value Area.
- **Unknown side counts in the total, not in the Delta.** A print with side 0
  still traded — dropping its volume understates POC/VAH/HVN. Add it to
  `vol_total`, keep it out of `vol_compra - vol_venda`.
- **Value Area expands from the POC, comparing neighbours.** At each step take
  whichever adjacent bin has more volume until 70% is covered. Ties and
  exhausted sides need an explicit tie-break or the loop order decides the
  result and replay diverges from live.
- **Cache the summary and invalidate on write.** POC/VAH/VAL/HVN/LVN are O(bins
  log bins); recomputing them on every state publish made `leitura()` cost more
  than the accumulation itself. A dirty flag dropped it to ~2 µs.
- **D−1 is archived, not recomputed.** On session rollover, snapshot the current
  profile into `perfil_d1` *before* clearing. Guard against an empty session
  overwriting the reference — a day with no prints must not erase yesterday's
  POC. A "has price touched D−1 POC yet" flag is one-way: once touched it stays
  touched for the session.

## Microprice, book skew, OFI

- **Microprice weights by top-of-book queue, not by depth.**
  `I = Qb0/(Qb0+Qa0)`, `micro = I*ask + (1-I)*bid`; zero queue falls back to the
  mid. Book skew is the same imbalance across all five levels and answers a
  different question (depth vs top).
- **OFI is asymmetric across the three price scenarios.** For the bid: price up
  → `+Qb(t)`; price flat → `Qb(t)-Qb(t-1)`; price down → `-Qb(t-1)` (mirrored,
  negated, for the ask). Using the difference in all three cases is the common
  bug and it turns OFI into a price-change echo. Test each branch with a book
  whose *other* side is held constant, then test the combined sign.
- **Keep OFI on raw tuples if the dedupe needs tuples**, but sum it from
  snapshots — it is defined on consecutive book states, not on prints.

## Absorption and exhaustion are different events

Absorption is **volume that did not move the price** (high aggression, `ΔP <= 0`,
and the opposite queue rebuilt). Exhaustion is **flow that died** (aggression
fell versus the prior window, OFI flipped, price at a level). Both require a
structural level nearby — flow high anywhere is just high flow. Guarding only on
volume confuses them; that is why exhaustion reads a drop ratio *and* the OFI
sign.

## What building the engine does not prove

- **Detectors that never fired on real data are untested, not working.** Synthetic
  unit tests prove the formula; they say nothing about whether the thresholds
  ever trigger on the actual tape. Reprocess the stored days through the engine,
  count activations per day, and report that count. Zero activations is a
  calibration finding, not a pass.
- **A payload field with a plausible value can still be degenerate.** A
  `delta_total` of 0.0 in a smoke test looked like a bug and turned out to be
  correct (equal buy and sell volume). Verify with a deliberately unbalanced
  input rather than assuming either way.
- **`null` in the JSON is the honest value for "not measured yet"** — OFI on the
  first snapshot, microprice during an auction. Never substitute 0.0, which the
  app renders as a real reading.
