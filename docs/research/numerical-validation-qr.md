# Numerical Validation of Quant Math & Indicators

Scope: how to validate the calculations in this codebase (winbooklab) — indicators
(`core/dominio/ifr.py`, `microestrutura.py`, `a9.py`), position/P&L, and costs — against
independent references, golden tests, floating-point/precision controls, and metamorphic
properties. Every claim below is tied to a real source or to a reproduced check.

Evidence levels used:

- **A** — verifiable against a published reference implementation / specification, exact to a stated tolerance.
- **B** — verifiable against a published reference but only up to a stated convention (edge cases, parameterisation differ).
- **C** — self-consistency only (metamorphic / invariant / round-trip); no external oracle exists.
- **D** — convention/parameter choice; no oracle can arbitrate it. Treat as config, not math.

---

## 1. What can be verified by an independent oracle

| Quantity | Oracle | Level | Notes |
|---|---|---|---|
| microprice = `W·ask + (1−W)·bid`, `W=q_bid/(q_bid+q_ask)` | Closed-form algebra; identity checks (`W=0→bid`, `W=1→ask`, `W=.5→mid`); re-implement in Decimal/numpy | **A** | Pure arithmetic, no data assumption. Repo `microprice()` verified: W=1→102.0, W=0→100.0, mid→101.0. |
| book skew = `(Σq_bid−Σq_ask)/(Σq_bid+Σq_ask)` | Same; bounded in [−1,1] | **A** | Repo gives −0.4 for (3,7). Range assertion is exact. |
| OFI step (Cont–Kukanov–Stoikov) | Published definition (Cont, Kukanov & Stoikov 2010/2014) — `dw` per side depends on price move direction | **A/B** | The formula is standard, so an independent re-implementation is an oracle; but the *edge conventions* (price-up ⇒ `+q₁`, price-down ⇒ `−q₀`, equal ⇒ `q₁−q₀`) are a **convention** you must freeze (B). Repo `ofi()` matches the standard on same-book→0, bid replenish→+2, price-up→10. |
| ofi_normalizado = `ofi / profundidade_media` | Re-implementation; guard `prof≤0→0` | **B** | Depends on the *window/convention* for `profundidade_media` (mean of positive L1 depths). |
| recomposicao_bid/ask = `max(0, q₁−q₀)` given price unchanged | Re-implementation | **B** | Same formula is reproducible; "only when price equal" is a design convention. |
| **Wilder RSI / IFR** (`ifr.py`) | Textbook Wilder (1978) RMA – independent `ref_rsi` gives identical 28.40297 on realistic OHLC | **A** when `abre≠fecha`; **B** at flat/gap candles | **Real finding below.** |
| EMA recursion `y_t = αx_t + (1−α)y_{t-1}` (a9 `ema`) | pandas `ewm(adjust=False)` recursion `y_t=(1−α)y_{t-1}+αx_t` | **A** | Verified numerically identical for `[0,1,2,3], α=.5 → [0,.5,1.25,2.125]`. |
| half-life α = `1−0.5^(dt/hl)` = `1−exp(−ln2·dt/hl)` | pandas `ewm(halflife=…)` spec (`α=1−exp(−ln2/halflife)`) | **A** | Repo `alpha_de_meia_vida(25,1)` = `1−exp(−ln2/25)` = 0.02734505258771447 exactly. |
| percentile `pct()` linear interpolation | `numpy.percentile(..., method='linear')` | **A** | Repo `pct([1..10],60)` = 6.3999999999999995 = `np.percentile(arr,60)`. |
| **Costs** `CUSTO = SPREAD+EMOL+CORRETAGEM+SLIPPAGE` | Exact Decimal sum over the four quoted pts values | **A** | 5.00+2.56+2.50+0.00 = 10.06 pts exactly (to 2 dp). |
| Net reward = `(target−entry)−CUSTO` (pts) | Exact arithmetic | **A** | 30−10.06 = 19.94 pts. |
| R multiple `(target−entry)/(entry−stop)` | Exact arithmetic | **A** | 30/10 = 3.0. |
| **Absorption / exhaustion thresholds** (`absorcao`, `exaustao`) | **None** | **D** (logic **C**) | Thresholds are fixed constants (`AGRESSAO_MIN_ABSORCAO=150`, `DESEQUILIBRIO_MIN_ABSORCAO=0.25`, `QUEDA_AGRESSAO_EXAUSTAO=0.5`, `TOLERANCIA_ZONA=15`, etc.). No external oracle can say 150 is "correct". |
| Zone distance, HVN/LVN thresholds (`perfil_volume.VAL_PCT`, `HVN_FATOR`, `LVN_FATOR`) | **None** | **D** | Parameter choices. |

**Rule of thumb:** arithmetic identities (microprice, skew, OFI step, EMA, percentile, cost sum)
→ oracle exists → **A/B**. Decision gates built from tuned constants (absorption, exhaustion,
filters, zone tolerances) → **D**; validate them by property/metamorphic tests, never by asserting
a "correct" threshold.

---

## 2. Concrete finding in this repo (reproduced)

`core/dominio/ifr.py::_ganho_perda` computes gain/loss from **candle direction** (`abre` vs `fecha`):

```python
lado = _lado_do_candle(c.abre, c.fecha)   # +1 if fecha>abre, -1 if fecha<abre, 0 if equal
```

- **Case A — realistic candles (`abre≠fecha`)**: repo IFR = `28.40297256293212`, independent
  Wilder RSI on the same closes = `28.40297256293212` → **exact match (A)**.
- **Case B — flat candles (`abre==fecha`, e.g. one tick per minute)**: `lado==0` ⇒ both
  gain and loss are 0 ⇒ `media_g=media_p=0` ⇒ `_ifr_de` returns **50.0**, discarding the actual
  close-to-close move (`|fecha_i − fecha_{i−1}|`). The textbook Wilder RSI uses the *close-to-close*
  change sign, so on the same series it returns **28.40** while the repo returns **50.0**.

This is a **level-B convention defect**, not a crash: for any series where candles are flat
(single tick per bar, common on a 1-minute feed), the repo IFR collapses to 50 (neutral) and the
`bloqueia_por_ifr` gate stops firing. The independent oracle (Wilder) exposes it. **Fix/verify
recommendation:** either (a) derive side from `fecha_i − fecha_{i−1}` (true Wilder convention), or
(b) document that `_lado_do_candle` is an intentional "body direction" variant and add a golden test
pinning the flat-candle behavior to 50.

**Verification snippet (reproducible):**

```python
# realistic OHLC -> matches Wilder RSI exactly
prices = [100+i for i in range(15)] + [114-(i-14) for i in range(15)] + [100]*15
ag = AgregadorIFR(14)
for i, close in enumerate(prices):
    ag.empurra(i*60+1, prices[i-1] if i else close)   # open
    ag.empurra(i*60+30, close)                        # close
assert abs(ag.ifr_fechado() - ref_wilder_rsi(prices, 14)) < 1e-9  # OK
```

---

## 3. Floating-point, decimal, fixed point

- Python `float` is IEEE-754 binary64. `0.1+0.2 != 0.3` (gives `0.30000000000000004`) — verified.
- Python `decimal` gives **exact decimal** arithmetic; `Decimal('0.1')+Decimal('0.2') == Decimal('0.3')`
  is `True` (docs: "Decimal numbers can be represented exactly … full control over rounding and
  signal handling", incl. `ROUND_HALF_EVEN`, and a trap to forbid inexact ops).
- **Where float is fine:** prices/volumes compared inside a tolerance (`rtol/atol`), running
  indicators (EMA/RSI) where the reference also uses float64 — expected error grows as O(n·eps).
- **Where exactness matters:** money/cost accounting and P&L. Here costs are fixed-decimal pts
  (`2.56`, `2.50`), so represent them in **integer cents/points** (or `Decimal`) and sum as ints;
  `5.00+2.56+2.50 == 10.06` is exact in Decimal and in cents (`500+256+250==1006`). Never compare
  cumulative P&L with `==` on floats.
- **Fixed-point pattern:** `TICK=5`, `CAMPO=2*TICK`, `arredonda_tick(v)=floor(v/TICK+0.5)*TICK`
  and `arredonda_bin` are effectively integer-grid rounding — validate them against
  `Decimal`/integer arithmetic, not float, and test half-way boundaries (`+0.5` rounding direction).
- **Epsilon guards already in code:** `execucao.classifica` uses `_EPS=1e-9` to classify
  fill vs order (`exe < ped−_EPS → parcial`, `exe > ped+_EPS → excesso`). These are tolerance
  choices — pin them with golden tests at `ped`, `ped±1e-10`, `ped±1e-3`.

---

## 4. NumPy / SciPy / pandas testing utilities (real sources)

- `numpy.testing.assert_allclose(actual, desired, rtol=1e-07, atol=0, equal_nan=True, strict=False)`
  — asserts `|actual−desired| <= atol + rtol*|desired|`, **no broadcasting**, tighter defaults than
  `np.allclose`, `strict=True` also checks shape+dtype.  → use for every float-array indicator test.
- `numpy.testing.assert_array_equal` — exact equality (use for integer/cents/fixed-point grids).
- `pandas.testing.assert_series_equal(left, right, rtol=1e-5, atol=1e-8, check_dtype=True, …)`
  — for golden series comparisons of an indicator (e.g. EMA vs `ewm(adjust=False)`).
- `pytest.approx` — `assert (0.1+0.2) == pytest.approx(0.3)`; cleanest for scalar identities.

**Golden-test recipe (fits this repo, `pytest`):**

```python
import numpy as np, pytest
from core.dominio.ifr import AgregadorIFR

GOLD = np.load("tests/golden/ifr_14.npy")          # frozen from a Wilder reference
def test_ifr_matches_wilder():
    got = run_ifr(prices, 14)
    np.testing.assert_allclose(got, GOLD, rtol=1e-9, atol=1e-12)

def test_microprice_bounds():
    for W in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert W*ask + (1-W)*bid == pytest.approx(microprice_f(W, bid, ask))
```

- Freeze golden vectors from an **independent implementation** (Wilder RSI, pandas `ewm`,
  `numpy.percentile`), not from the repo itself, or you're just snapshotting your own bug.
- `assert_allclose` default `rtol=1e-7`: fine for indicator arrays, **too loose** for exact cost
  sums and integer grids — use `assert_array_equal` or `Decimal` there.

---

## 5. Numerical stability

- EMA/RSI are **recursive** (IIR): error accumulates as O(n·eps). Initialisation matters:
  pandas `ewm(adjust=True)` (default) **divides by the decaying weight sum** to correct startup bias,
  `adjust=False` uses the bare recursion `y_t=(1−α)y_{t−1}+αx_t` (the form `a9.ema` uses). Comparing a
  repo EMA to pandas without matching `adjust` will mismatch at the start — pin `adjust=False`.
- Quantisation: `int(t)//60*60` minute bucketing (ifr) and tick-bin `floor(p/TICK+0.5)*TICK` are
  exact only within float's 53-bit mantissa; timestamps near 1e9 s and prices near 1e4 are safe, but
  test boundary values (minute rollover, exact tick halfway points).
- Degenerate inputs to make explicit: empty ladder, `q_bid+q_ask==0`, `profundidade_media<=0`,
  `vol==0`, duplicate timestamps — the code already guards several (`soma<=0`, `profundidade_media<=0`),
  but each guard is a **test case**, not an afterthought.
- `np.std` vs MAD contrast (SciPy docs): `std` is sensitive to one outlier, `median_abs_deviation`
  is robust — if any filter uses dispersion, choose deliberately and test that choice.

---

## 6. Metamorphic testing (where there is no oracle)

Metamorphic testing addresses the **oracle problem** (Chen, 1998; Wikipedia): when you can't know
`f(x)`'s right answer, you assert relations between `f(x)` and `f(T(x))`. This is exactly the right
tool for the **D-level** gates (absorption/exhaustion, zones, direction filters).

Metamorphic relations applicable to this repo:

| Property | Signature | Fol­der |
|---|---|---|
| **Order preservation** | `IFR` in `[0,100]`; `book_skew` in `[−1,1]`; `microprice` in `[bid,ask]`; `of` normalized depth ≥ 0 | exact bounds, always testable |
| **HT/scale** | scaling all quantities by a constant leaves index/ratio unchanged (EMA, skew) | `ema(c·x)=c·ema(x)`, `skew(c·q)=skew(q)` |
| **Shift invariance** | `microprice`/`mid` shift by `c` when all prices shift by `c` | `mid(p+c)=mid(p)+c` |
| **Empty / null** | `microprice(None)`, `ofi(None,s)`, `book_skew(None)` → sentinel (`None`/0.0) | guard consistency |
| **Monotonicity** | increasing bid qty ⇒ `book_skew` non-decreasing; increasing `q_bid` ⇒ `microprice` moves toward `ask` | direction test |
| **Fixed-point preserve** | `arredonda_tick(v)` idempotent: `arredonda_tick(arredonda_tick(v)) == arredonda_tick(v)` | rounding idempotence |
| **Money conservation** | `cost + net_reward == gross_reward` (Decimal) | accounting invariant |
| **OFI cancellation** | equal opposing bid/ask changes sum to antisymmetric/finite response | `ofi` symmetry test |

These catch implementation regressions even with no external answer, and are the correct validation
for the threshold-driven logic where an oracle doesn't exist.

---

## 7. Independent implementations to use as oracles

- **Wilder RSI**: implement the textbook RMA directly (14-period, close-to-close, `avg_gain/avg_loss`,
  `100−100/(1+RS)`; edges: all-up→100, all-down→0, flat→50). Confirmed matches repo IFR (OHLC path)
  to 1e-12 and exposed the flat-candle case.
- **pandas** `ewm(adjust=False)` (EMA) / `ewm(halflife=…)` (half-life α) — docs formulas verified;
  but note pandas isn't installed in this venv, so in practice re-derive via `numpy` or install for
  golden generation.
- **numpy** `percentile(method='linear')` for `pct()`.
- **Decimal** as the oracle for all money/cost/P&L arithmetic (exactness guarantee, no reliance on
  float tolerance).
- **Cont–Kukanov–Stoikov** for OFI: re-implement `dw` per side and compare step-by-step; assert
  same-book step is 0 and direction of price move flips the sign correctly. Verified: repo matches.

---

## 8. Summary of verifiability

| Formula | Verdict |
|---|---|
| microprice | **A** — closed-form, oracle + identity checks |
| book_skew | **A** — closed-form, bounded [−1,1] |
| OFI step / ofi_normalizado | **B** — standard formula (A), edge/window conventions fixed by spec (B) |
| recomposicao | **B** — formula reproducible, "price unchanged" condition is a convention |
| IFR / RSI | **A** on realistic OHLC; **B** at flat/gap candles → **reproduced mismatch 50 vs 28.40**; fix or pin |
| EMA / half-life | **A** — matches pandas `ewm(adjust=False)` and `α=1−exp(−ln2/hl)` |
| percentile `pct` | **A** — matches `numpy.percentile` linear |
| Costs (SPREAD+EMOL+CORRETAGEM+SLIPPAGE) | **A** — exact Decimal sum = 10.06 pts |
| Reward / R multiple | **A** — exact arithmetic |
| absorption / exhaustion thresholds | **D** — tuned constants; validate via metamorphic/invariant tests, not an oracle |
| zones, HVN/LVN constants, filters | **D** — parameter choices |

---

### Sources

- NumPy `assert_allclose` / `assert_array_equal` docs — numpy.org (rtol=1e-07, atol=0, no broadcast, strict).
- pandas `assert_series_equal` docs (rtol=1e-5, atol=1e-8), `DataFrame.ewm` docs
  (`adjust=False` recursion `y_t=(1−α)y_{t−1}+αx_t`; `halflife` α=1−exp(−ln2/halflife)).
- Python `decimal` docs — exact decimal arithmetic, rounding modes, traps.
- SciPy `median_abs_deviation` docs (robustness vs `np.std`).
- Metamorphic testing — Wikipedia / Chen (1998) (oracle problem; relations across multiple executions).
- Wilder (1978) RSI — textbook reference used for the independent oracle.
- Cont, Kukanov & Stoikov (2010/2014) — OFI step definition.
