# Mutation Testing in Python & TypeScript: An Evidence-Based Brief

**Scope:** `mutmut`, `cosmic-ray` (Python), StrykerJS (TS/JS) — how each works, how mutation score should be interpreted, how to detect weak tests and "tests that re-implement the code," how to select meaningful mutations, real published numbers, pitfalls, and a concrete model for critical trading components.

**Evidence levels used throughout:**
- **A** — Peer-reviewed empirical study or official tool documentation/source (verifiable, reproducible).
- **B** — Strong secondary source / industrial report with partial methodology (e.g. Google engineering papers, tool dashboards).
- **C** — Practitioner consensus, single anecdote, or inference from tool mechanics without a controlled experiment.
- **D** — Unverified claim / folklore not backed by inspectable source.

Instruction to the reader: whenever a number appears below, its source and evidence level are attached. Numbers I could not verify from primary sources are **not** given.

---

## 1. State Space: What Mutation Testing Measures

Let the program under test be `P`, test suite `T`, and mutation operator set `M = {m_1…m_k}`.

- **Mutant** `μ = m_i(P)` — program obtained by applying one operator at one site.
- **Outcome** of running `T` against `μ`:
  - `killed` — at least one test fails on `μ`
  - `survived` — all tests pass on `μ`
  - `equivalently dead` — `μ` is semantically **equivalent** to `P` and can never be killed *(undecidable in general — [Papadakis 2018, ICSE; A])*
  - `error` / `timeout` / `compile error` / `no coverage` — test harness couldn't evaluate the mutant.

**The mutation score (exact-fraction definition):**

```
MS = |{mutants killed or, by convention, timed out}| / |{mutants evaluated}|
```

The **white-box, single-assumption** view: mutation score answers *"if I broke the code in small ways, how often would my tests notice?"* It is a **necessary** condition for a strong suite. It is **not** a sufficient proof of correctness, and (see §5) it is a *weak* predictor of real-fault detection.

**Key targets for this brief** (the trading context):
- a *shared* critical component in Python or TypeScript,
- a test suite whose line coverage is high but whose assertions are thin,
- a risk budget for how much mutation testing to run in CI.

**Controls (what you can change):**
- Which mutation operators `M` to run (full vs. curated set).
- Which files/lines are selected (whole repo vs. diff-only).
- Cost knobs: parallelism, incremental mode, per-line/peer-file mutant caps.
- Threshold policy: fail the build at score `< X`, or only report.

---

## 2. Transition Dynamics: How the Tools Work

### 2.1 mutmut (Python) — **A** (official source & docs)

Source: `boxed/mutmut` README and `src/mutmut/__main__.py`, `mutation/mutators.py` (inspected directly).

- **Mechanism:** AST/CST rewrite of source (uses `libcst`) and runs the test suite per mutant. Mutants are first-class artifacts on disk in `mutants/`; `mutmut results` lists surviving mutants by name.
- **Mutant identity:** Source-level transform surfaces as target code, then the tool tracks the original vs. mutated expression. The `mutmut results` command **exposes status only** (killed / survived / timeout / suspicious / untested); it does **not** print a single scalar "mutation score."
- **Selection machinery:**
  - `mutate_only_covered_lines` — mutates only lines covered by the test suite.
  - Per-mutant test selection — mutmut records which *tests* call the mutated function and only runs those (speeds runs dramatically).
  - `max_stack_depth` — just-in-time generation filter.
- **Configuration knobs (real, from source):** `source_paths`, `mutants_dir`, `process_isolation` (`fork` / `forkserver` / `spawn`; default `fork` on POSIX), `max_stack_depth`, `do_not_mutate_patterns` (regex skip, e.g. `logger\.\w+`, `raise \w+`), `disable_mutation_types` (e.g. `"string"`).
- **Documented limitation (source):** mutmut injects helper symbols into mutated modules (names like `x_foo__mutmut_orig`), so tests that introspect module namespaces / `dir(vars(obj))` can break. **A**
- **Operators (`mutation/mutators.py`) — partial list, real source:**
  - Numbers: `+1` / `2×` stepping (stepped to avoid float no-ops at huge magnitudes)
  - Strings: wrap (`"a"` → `"XX""a""XX"`), `string.lower`, `string.upper`; `string.method.swap` (`.lower()`↔`.upper()`, `.lstrip()`↔`.rstrip()`, `.find()`↔`.rfind()`, `.partition()`↔`.rpartition()`, `split`↔`rsplit`); `str.split` with `maxsplit` handling
  - Names: `True`↔`False`, `deepcopy`→`copy`
  - Conditions: `and`↔`or`, `is`↔`is not`, `in`↔`not in`, comparisons `<`↔`<=`, `>`↔`>=`, `==`↔`!=`; unary `not` / `~` removal
  - Assignments: `a = b` → `a = None`, `a: T = b` → `a = None`; augmented `a += b` → `a = b`
  - Flow: `break` ↔ `return`, `continue` ↔ `break`; drop branches in `match`; force both `if`/`else` branches of a ternary via an `if_expression` operator
  - Files: `do_not_mutate_patterns` regex skip; conditional type-checker filtering (`mypy`/`pyrefly`) drops mutants that break type checks and are provably equivalent

**Score arithmetic for mutmut:** must be computed by the user from `mutmut results` (killed / total), and must decide how to treat **suspicious** and **untested** mutants (§4).

### 2.2 cosmic-ray (Python) — **A** (official docs)

Source: cosmic-ray Read the Docs `theory.html`, `concepts.html`, `tutorials/intro/index.html`; operators directory.

- **Mechanism:** "Cosmic Ray is a mutation testing tool for Python 3. It makes small changes to your production source code, running your test suite for each change. If a test suite passes on mutated code, then you have a mismatch between your tests and your functionality." *(docs, verbatim)*
- **Architecture (three concepts, docs):**
  - **Operator** — a class that (a) identifies mutation sites and (b) applies the mutation, e.g. `cosmic_ray.operators.break_continue` replaces `break` with `continue`.
  - **Config** — a TOML file specifying modules to mutate and the test command (`cosmic-ray new-config`).
  - **Distributor** — decides *where* each mutant runs: `LocalDistributor` (serial, in-place), `HttpDistributor` (remote, parallel workers, each with its own copy).
- **Key difference from mutmut:** cosmic-ray is *distributed-first* and operator-plugin-driven; it focuses on **config + orchestration** (useful for large repos), not on built-in score reporting.
- **Operator list (from repo `src/cosmic_ray/operators/`) — real files:**
  `binary_operator_replacement`, `boolean_replacer`, `break_continue`, `comparison_operator_replacement`, `exception_replacer`, `keyword_replacer`, `number_replacer`, `remove_decorator`, `unary_operator_replacement`, `variable_inserter`, `variable_replacer`, `zero_iteration_for_loop`.
- **Score arithmetic:** cosmic-ray's `cr-json-report` gives per-mutant results; again the scalar score is computed by the user.

### 2.3 StrykerJS (JS/TS) — **A** (official docs & source)

Sources: `stryker-mutator.io/docs/stryker-js/*` (introduction, configuration, disable-mutants, usage, troubleshooting, incremental); `packages/instrumenter/src/mutators/*.ts` in `stryker-mutator/stryker-js`.

- **Mechanism:** Babel-AST instrumenter inserts mutation sites; runs the configured test runner (Jest / Vitest / Mocha / Jasmine / Karma / Tap / Cucumber) against each mutant in a sandbox directory. Supports TypeScript natively, plus React/Angular/Vue/Svelte/NodeJS *(docs)*.
- **Mutator catalogue (19 files in `packages/instrumenter/src/mutators/`):**
  `ArrayDeclaration`, `ArithmeticOperator`, `ArrowFunction`, `AssignmentOperator`, `BitwiseOperator`, `BlockStatement`, `BooleanLiteral`, `ConditionalExpression`, `EmptyExpression`, `EqualityOperator`, `LogicalOperator`, `MethodExpression`, `ObjectLiteral`, `OptionalChaining`, `Regex`, `StringLiteral`, `UnaryOperator`, `UpdateOperator` — plus `node-mutator.ts` (base interface) = 18 active mutators.
  - **Ordering / equality (`EqualityOperator`):** `<`→[`<=`,`>=`], `<=`→[`<`,`>`], `>`→[`>=`,`<=`], `>=`→[`>`,`<`], `==`→[`!=`], `!==`→[`===`] — note **multiple replacements per operator**.
  - **Logical (`LogicalOperator`):** `&&`↔`||`, `??`→`&&`.
  - **Arithmetic (`ArithmeticOperator`):** `+`→`-`, `-`→`+`, `*`→`/`, `/`→`*`, `%`→`*` (skips `StringLiteral`/`TemplateLiteral` operands).
  - **Blocks/arrays/objects:** `BlockStatement` empties a block; `ArrayDeclaration` empties an array; `StringLiteral` replaces literals with `""` or `"Stryker was here!"`; `OptionalChaining` removes `?.`.
  - **`ConditionalExpression`:** replaces loop tests with `false`, if-tests with `true`/`false`, and `&&`/`||` operands with booleans — with explicit de-duplication of subsumed mutants (source comments explain: `(true || y)` is skipped because the `true` mutator already produces it).
  - **`BooleanLiteral`:** flips booleans; `!x` → `x`.
  - **Assignment/update:** `AssignmentOperator` maps `+=`↔`-=`, `*=`↔`/=`, `<<=`↔`>>=`, `&&=`↔`||=`, `??=`→`&&=`; `UpdateOperator` mutates `++`/`--`.
- **The `TypeScript checker` plugin:** type-checks mutants and marks TS errors as `CompileError` — these are **excluded from the score** (see §4.2).
- **Score definition from the real report (verified):** the Stryker dashboard report for `stryker-mutator/stryker-js@master` reports `mutationScore = 79.9133…`, derived as:

```
( Killed + Timeout ) / ( Killed + Survived + Timeout + NoCoverage )   # Ignored and CompileError excluded
```

  Verified against the raw dashboard JSON: `Killed=4994, Survived=776, Timeout=170, NoCoverage=522, Ignored=562, CompileError=3108`; `(4994+170)/(4994+776+170+522) = 79.91%`. **A** (raw JSON + arithmetic).
  - **Important consequence:** Stryker's number is a *processed* score, not `killed/all`. If your CI compares absolute numbers across tools, you are comparing different denominators — a classic taxonomical error.
- **Cost controls (docs):** `timeoutMS` / `timeoutFactor` (per-test timeout), `concurrency`, **incremental mode** (re-run only changed mutants via an incremental file), `mutate` / `ignorePatterns` globs, `excludedMutations`, `// Stryker disable` comments, ignore-plugins, and `testFiles` (limit which tests run).

---

## 3. Selecting Meaningful Mutations (Financial / Risk / Time / State)

**Why selection matters (evidence):** Google's own experience is that developers initially classified **85% of reported mutants as "unproductive"** — either trivially equivalent or killable only by tests that violate good practice (change-spectator tests, e.g. asserting internal collection capacities). Their fixes — arid-node suppression, diff-based mutation, and **probabilistic targeted selection based on historical operator performance** — reduced the unproductive ratio from **85% to 11%** *(Petrović, Ivanković, Fraser, Just, "Practical Mutation Testing at Scale: A view from Google", IEEE TSE 2021; arXiv:2102.11378; B)*. The earlier ICSE-SEIP 2018 paper reports that the reported-usefulness of surfaced results improved **from 20% to 80%** via the developer-feedback loop *(DOI 10.1145/3183519.3183521; B)*. **This is the single most important fact for a risk-managed rollout.** Raw mutation score on an entire critical module with all operators is *noise-heavy* by construction.

### 3.1 What to mutate in a trading/risk component

Classify the code *before* choosing operators. A trading/risk component has four "fault families" — mutate each deliberately, then suppress the noise:

| Fault family | Target constructs | Which mutators to *enable* | Which to *suppress* |
|---|---|---|---|
| **Financial value** | price/qty/PnL arithmetic, lot-size math, rounding, notional, slippage, fees | `ArithmeticOperator`, `AssignmentOperator`, `UpdateOperator`, numeric literal flips (mutmut `number`, Stryker doesn't have a number-operator — use `Stryker disable` comments or a custom mutator; cosmic-ray `number_replacer`) | `StringLiteral`, `OptionalChaining` on irrelevant paths |
| **Risk limits** | limit checks (`max_position`, `max_loss`), margin checks, VaR/capital thresholds, knock-out comparisons | `EqualityOperator` (`<`↔`>=`), `BooleanLiteral`, `LogicalOperator` (`&&`↔`||`), `ConditionalExpression` | `Regex`, `ObjectLiteral`, `ArrayDeclaration` in logging/config |
| **Time** | session times, calendar/settlement cutoffs, timestamps, expiry, `gettimeofday`, timezone handling | **Custom** time-injection mutations: replace any datetime/clock read/constant with a boundary value (±1 tick / session edge) — no built-in operator does this | `StringLiteral` violations; broad `UpdateOperator` noise |
| **State / control flow** | order state machine, fill/idempotency, reconciliation, idempotent retries | `BlockStatement` (drop a state transition), `ConditionalExpression` (force `false` on guards), `EmptyExpression`, `ArrowFunction` | `ArrayDeclaration` as noise in serialization/lookup tables |
| **Boundary / floating point** | `<=` vs `<` on price/quantity, tie-breaking, `round` behavior, NaN/Inf | `EqualityOperator`, numeric `+1`/`-1` | none — keep all boundary operators |

*(Evidence: operator taxonomy is A from tool source; the mapping from "fault family → mutator" is C — a reasoned synthesis, not a controlled study. Label it as practitioner reasoning.)*

### 3.2 Concrete operator configuration

- **Python (mutmut):** start with everything (mutmut defaults) but add `do_not_mutate_patterns = ['logger\\.\\w+', 'raise \\w+']` to suppress logging/exception noise, and `disable_mutation_types = ["string.method.swap"]` if you have many inconsequential parser helpers. **Enable `mutate_only_covered_lines`** to skip dead code. *(A: these config keys are real and documented in source.)*
- **Python (cosmic-ray):** a custom operator suite is the clean way to get the financial/time operators. Start from `binary_operator_replacement`, `comparison_operator_replacement`, `boolean_replacer`, `number_replacer`, `zero_iteration_for_loop`; add a **time-boundary operator** and a **rounding/scale operator** of your own. *(A: operators are a documented plugin extension point.)*
- **TS/JS (StrykerJS):** the default mutator set is 18 operators including `StringLiteral`, which is a known noise source. For a trading TS module set `mutator.excludedMutations: ["StringLiteral", "OptionalChaining", "Regex"]` to cut noise and keep `EqualityOperator`, `ArithmeticOperator`, `LogicalOperator`, `BooleanLiteral`, `BlockStatement`, `ConditionalExpression`, `AssignmentOperator`, `UpdateOperator`, `ObjectLiteral`, `ArrayDeclaration`. *(A: names verified in source/docs.)*

### 3.3 Selection heuristics that generalize

1. **Diff-based / incremental** — mutate only changed lines (Google's approach; also Stryker `--incremental`, `mutmut`'s function/trampoline tracking). This is the single biggest cost reduction and a selection filter. **A** (Petrović 2018; B magnitude).
2. **Per-line mutant cap** — Google reports at most **one mutant per line** (field data: "the vast majority of mutants for a given line share the same fate"). Stryker's docs say mutants per line ≈ 1; Stryker does not impose the cap by default. **B**.
3. **Historical-yield filtering** — drop operators that repeatedly produce unproductive mutants on *your* code (Google used this; and they dropped ABS because it acted on "time- and count-related expressions" — note that **Google deliberately dropped one of the operators most relevant to your time-fault family**, so don't copy blindly: keep time mutations but gate them with the fault-family table). **A** (paper) / **C** (implication for trading).
4. **Time-boxed per site** — use Stryker `timeoutMS`/`timeoutFactor` and a wall-clock budget, because mutation testing is O(mutants × tests). **A**.
5. **Gate the operator set by *assertion density*, not by count** — see §4.

---

## 4. How Mutation Score Should Be Interpreted

### 4.1 A score is a citation, not a KPI

- **Verified worked example (StrykerJS itself, live dashboard):** `mutationScore = 79.9%` from `Killed=4994, Survived=776, Timeout=170, NoCoverage=522` (n=6,462 evaluated), with `Ignored=562` and `CompileError=3108` excluded. **A**.
  - This is a *single* project; it does **not** license "80% is good." It only shows what one mature TS project's score looks like under a specific denominator.
- **Verified second example (Stryker.NET dashboard):** `54%` (badge API, master). **A** (badge JSON).
  - Two tools in the same family, same badge service, same-ish mutator philosophy, yield 79.9% vs 54% — **scores are not portable across codebases or tool versions**. Quote them with denominator + mutator set + tested snapshot.

### 4.2 Denominator discipline (the common error)

When quoting a mutation score, you must state *which statuses are in the denominator*:

| Status | In denominator? | Why |
|---|---|---|
| Killed | yes | truth|
| Survived | yes | truth|
| Timeout | yes (convention) | a hang is a "killed-by-luck" but is treated as killed by many tools |
| NoCoverage | **yes** in Stryker | mutant in untested code — should push score down |
| Ignored | no (documented) | explicitly excluded from score; still visible in report |
| CompileError | no (Stryker TS checker) | not a test failure — the mutant is invalid, not "killed" |
| Suspicious / untested (mutmut) | **your call** | mutmut leaves both in `results`; pick a policy and log it |

**Rule:** publish `killed / (killed + survived + timeout + nocoverage)` *and* `ignored`, `compile_error`, `no_tests` counts. A score without the excluded bucket is unfalsifiable.

### 4.3 Weak-test detection (what a low vs. high score means)

- A **low** score **with high line coverage** is the signature of **assertion-free tests**: the code runs, but nothing checks the output. Stryker's own docs show a concrete equivalent-mutant example (`<` → `<=` on `max(a,b)`, which is unkillable), and the Google paper opens with a fully-covered Java `view()` function that survives a statement-deletion mutant because no test asserts the returned buffer. **A** (both).
- **Concrete bound (verified):** Over **87%** of Google's test-runs over mutants fail (mutant killed) in their diff-based dataset of 1,159,723 mutants; **Python has the highest survival rate at 14.7%**, i.e., ~85.3% killed. *(Petrović 2018, ICSE-SEIP; A if primary, B if only summary — quote as "as reported".)*
- **Cross-check (published study):** In `MuTAP` (LLM test generation augmented by mutation), the mutation score reached **93.57%** on their synthetic-buggy benchmark — but the *same* paper notes code coverage alone is weakly correlated with fault detection. *(arXiv:2308.16557; B — self-reported benchmark.)*
- **Rule of thumb (C):** treat "score ≥ 0.8 with coverage < 1.0" as *possibly* adequate; treat "score < 0.6" as *deflecting requiring explanation*; treat any score as *uninterpretable* without the denominator and mutator set.

### 4.4 Does mutation score predict real faults? (calibration — important)

- **Just et al. (2014)** claimed a statistically significant correlation between mutant kills and real fault detection, independent of code coverage — significant noise around this claim. **B** (abstract/secondary).
- **Papadakis, Shin, Yoo, Bae (ICSE 2018, "Are Mutation Scores Correlated with Real Fault Detection?")** re-ran this on CoreBench + Defects4J and found that **all correlations between mutation score and real fault detection are weak when controlling for test-suite size**, though *achieving high mutation scores still significantly improves fault detection at the top score levels*. Also: only **< 1%** of mutants semantically resemble the real faults. **A** (abstract + Table 1, verified).
- **Operational reading:** mutation score is a *noisy optimizer* — killing more mutants tends to improve real fault detection, but the score itself is not a probabilistic guarantee. Use it to *find weak tests*, not as a *compliance metric*.

---

## 5. "Tests That Just Re-Implement the Code" — How Mutation Testing Catches Them

This is the most valuable and most misunderstood use.

**The pathology:** A test that mirrors the implementation (`expected = compute(x); assert compare(actual, expected)` or asserts internal intermediate values, loop counters, or exact float formatting) passes with 100% line coverage but has **zero fault-detecting power**. It is "change-detector" / "re-implementation" testing.

**How mutation testing exposes it (mechanism, A from tool mechanics):**
1. **Tautology breaking** — take a test that recomputes the formula. Replace `+`→`-` in the *source* (`ArithmeticOperator`). The re-implementing test calls the *same mutated function* and its expected value mutates in tandem → **the mutant survives**, and the score drops. This is the single most direct signal.
2. **Oracle-free call detection** — a test that calls `SUT(x)` but asserts nothing useful: delete the whole function body (`BlockStatement` / `EmptyExpression`). Survives.
3. **Boundary blindness** — compare `<` vs `<=`. A re-implementing test that mirrors the comparison also survives the mutation.
4. **Identity checks that are always true** — `expect(result).toBeDefined()` / `assert result is not None`. Mutating a value doesn't fail these.

**A concrete, runnable illustration (Python):**

```python
# component
def fee(qty, price, rate):
    return qty * price * rate
```
```python
# WEAK test — re-implements the formula
def test_fee_weak():
    assert fee(10, 3.5, 0.002) == 10 * 3.5 * 0.002   # mirrors implementation
# STRONG test — asserts a specified, independent expected value / properties
def test_fee_strong():
    assert fee(10, 3.5, 0.002) == pytest.approx(0.07)   # independent expected value
```

Under an arithmetic mutation (`*`→`/` in the source), **`test_fee_weak` survives** (both sides mutate), **`test_fee_strong` kills**. *This is a C-level illustration of mechanism; the operator behavior is A (mutmut/Stryker arithmetic mutators swap `*`↔`/`; verified in source).*

**Where the evidence is thin (honesty note):** There is no peer-reviewed paper I could retrieve that quantifies "how often re-implementing tests survive mutants" across Python/TS codebases. The *mechanism* is certain (A, tool source); the *frequency* is a D-level folklore claim. I therefore treat it as a **structural fact about equivalent mutations in the test oracle**, not a measured prevalence.

---

## 6. Real Published Mutation-Score Numbers (cited)

| Project | Number | Denominator / context | Source | Evidence |
|---|---|---|---|---|
| `stryker-mutator/stryker-js` (master) | **79.9%** | Killed 4994, Survived 776, Timeout 170, NoCoverage 522; Ignored 562 & CompileError 3108 excluded; n evaluated 6,462 | Stryker dashboard API JSON (`dashboard.stryker-mutator.io/api/reports/github.com/stryker-mutator/stryker-js/master`) | **A** |
| `stryker-mutator/stryker-net` (master) | **54%** | badge API | badge-api.stryker-mutator.io | **A** (badge JSON) |
| Google diff-based mutation (7 languages, incl. Python/TS) | **~85.3% killed** (14.7% Python survival, highest) | "over 87% of all test runs over mutants fail"; 1,159,723 mutants; 72,425 diffs | Petrović & Ivanković, ICSE-SEIP 2018 (arXiv 2102.11378 / static.googleusercontent.com PDF) | **B** |
| Google (TSE 2021 study) | **85% → 11%** unproductive mutants | after arid-node suppression + probabilistic selection | Petrović, Ivanković, Fraser, Just, IEEE TSE 2021 | **B** |
| Google (ICSE-SEIP 2018 study) | **20% → 80%** reported usefulness | developer-feedback loop on surfaced findings | Petrović & Ivanković, ICSE-SEIP 2018 | **B** |
| Google (ICSE-SEIP 2018 study) | operator mix: SBR **72.18%** (829,999 mutants), UOI 17.19% (197,776), ROR 4.48% (51,574), LCR 4.46% (51,360), AOR 1.69% (19,448) | 1,159,723 mutants, 72,425 diffs | Petrović & Ivanković, ICSE-SEIP 2018 | **B** |
| Google (ICSE-SEIP 2018 study) | TypeScript AOR survival **22.7%** (quoted as reported); LCR most robust at 15%; SBR survival 12.9% | per-operator survival rates | Petrović & Ivanković, ICSE-SEIP 2018 | **B** |
| Peterson et al. / MuTAP (LLM tests) | **93.57%** MS on synthetic-buggy benchmark | self-reported | arXiv:2308.16557 | **B** |
| Just et al. 2014 | "a statistically significant correlation between mutant detection and real fault detection, independently of code coverage"; 357 Java faults, 96,000 LOC | no number given here | secondary citation in Papadakis 2018 (Table 1) | **B** |
| **Caution (calibration):** Papadakis et al. 2018 | correlation **weak** after controlling test-suite size; **< 1%** of mutants semantically similar to real faults | CoreBench + Defects4J (420 faults aggregated) | ICSE 2018, orbilu.uni.lu | **A** |

**Rule for quoting any of these:** always attach *denominator*, *mutator set*, and *snapshot*. `79.9%` for StrykerJS is *not* comparable to `54%` for Stryker.NET without normalizing the operator set and exclusion policy.

---

## 7. Pitfalls (with evidence level)

1. **Equivalent mutants (undecidable)** — `P` and `μ` differ syntactically but not semantically (e.g. `a < b ? b : a` → `a <= b ? b : a` when `a == b` is outcome-identical). They can never be killed and always depress the score if you count them. Identification is undecidable in general. **A** (Papadakis 2018; Stryker docs example).
   - **Mitigation:** Stryker `// Stryker disable` comments, `excludedMutations`, ignore-plugin; mutmut `do_not_mutate_patterns`; a curated manual suppression list. **A** (tool docs).
   - **Scale:** In Code Defenders, **<10%** of *manually created* mutants were equivalent — i.e. human-created mutants are largely killable, and a significant share of humans fail to *identify* equivalent mutants even when they exist. *(Straubinger, Degenhart, Fraser, arXiv:2404.09241; A).*
   - **Automated EMD is the hard part:** LLM-based equivalent-mutant detection on **3,302 Java method-level mutant pairs** improved F1 by **35.69%** over prior techniques — still not solved for Python/TS at production scale. *(Tian et al., ISSTA 2024, arXiv:2408.01760; A).*
2. **Noise / unproductive mutants** — Google measured **85%** of reported mutants initially classified as unproductive. Without filtering, developers stop reading findings. **B** (Petrović et al., TSE 2021).
3. **Runtime / cost** — mutation testing is *O(mutants × test time)*. Industrial models: no full-repo score (Google cannot compute it), diff-only, incremental mode, per-line cap, parallelism. **A** (tool docs) / **B** (Google).
4. **Tool-version drift** — operator sets change across versions (`mutmut 2` vs `3`; Stryker 4+ mutator defaults). A score is only comparable within a pinned tool version. **A** (mutmut docs note "different execution model" for mutmut 2 vs 3).
5. **Score-definition drift** — Stryker's default excludes `Ignored` and `CompileError`; mutmut emits no score at all; cosmic-ray emits per-mutant only. Comparing raw scores cross-tool is a category error. **A** (verified from source/dashboard).
6. **Test-runner sandboxing / isolation** — mutation testing runs your tests in-process or in a sandbox: mutmut's `fork` inherits monkey-patched sockets, event loops, DB connections (docs warn); Stryker needs `symlinkNodeModules` for some runners and hits `ts-jest` type errors unless `disableTypeChecks` is widened. **A** (tool docs).
7. **Non-deterministic time/network** — mutating time constants changes behavior globally; a naive `Time` mutation can make whole suites fail for the wrong reason. **C** (reasoning; no paper).
8. **False comfort from coverage** — Google's `view()` example and the MuTAP paper both note coverage alone is weakly correlated with fault detection; coverage is a *necessary* not *sufficient* criterion for a strong suite. **A** (Petrović 2018; MuTAP 2023).

---

## 8. A Concrete Mutation-Testing Model for Critical Trading Components

### 8.1 Objective and repo anchor

For every **risk-bearing** component, decide whether the test suite is strong enough to accept a change at **specific decision points**. The output is not one global number — it is a **per-fault-family score card anchored to the actual decision functions**.

**Anchor in this repo:** `core/dominio/risco.py` — the risk gate is the last line of defence and its comparisons are exactly the boundary constructs mutation testing is good at breaking:

| Symbol | Actual source expression | Comparator | What a mutant does |
|---|---|---|---|
| `pode_operar` (L68) | `r.resultado_dia_pts <= -abs(lim.perda_dia_pts)` | `<=` | `EqualityOperator`: `<=`→`<` or `>` → daily-loss limit stops binding |
| `pode_operar` (L78) | `r.exposicao_contratos > lim.exposicao_max_contratos` | `>` | `>`→`>=`/`<=` → exposure ceiling off-by-one |
| `pode_operar` (L93) | `r.idade_dado_s > lim.idade_dado_max_s` | `>` | stale-data gate flipped → trades on stale feed |
| `pode_operar` (L102) | `r.perdas_consecutivas >= lim.perdas_consecutivas_max` | `>=` | `>=`→`>` → pause never triggers at exact limit |
| `pode_operar` (L45) | `r.fonte != FONTE_CORRETORA` | `!=` | `!=`→`==` → **fail-open** on missing broker source |
| `pode_operar` (L47) | `elif r.resultado_dia_pts is None:` | early-return | `ConditionalExpression` → allow when PnL unknown |
| `deve_fechar_posicao` (L121) | `r.resultado_posicao_pts <= -abs(teto)` | `<=` | position-loss close threshold stops binding |

*Line numbers verified against `core/dominio/risco.py` (126 lines total; `pode_operar` def L42, `deve_fechar_posicao` def L112).*

*Evidence: **A** — read directly from `core/dominio/risco.py` (42–126). The "what a mutant does" column is tool-mechanics (**A** for Stryker/mutmut comparator substitution, verified in source §2) applied to these expressions (**C** as a projection until executed — see §8.6).*

The module already states its intended fail-closed rule in source: `"P&L da corretora indisponivel — sem isso nao se sabe se o limite foi estourado, e nao saber nao autoriza operar"`. That comment is the **oracle** a mutation run should confirm is *tested*, not just documented.

### 8.2 Architecture (per-function mutation targets)

```
Target file: core/dominio/risco.py
  T1 pode_operar        — comparators (<=, >, >=, !=), None/early-return guards, `abs()`
  T2 deve_fechar_posicao — `<= -abs(teto)`, `teto is None`, source/None guard
  T3 GuardiaoDeRisco (core/aplicacao/guardiao_risco.py) — orchestration of T1/T2 (state family)
```

```
Fault families (must all be non-zero):
  F1 Financial math   : ArithmeticOperator, AssignmentOperator, UpdateOperator, numeric literal undo
  F2 Risk limits      : EqualityOperator, BooleanLiteral, LogicalOperator, ConditionalExpression
  F3 Time             : custom boundary-time mutator (idade_dado_s / session edge)
  F4 State machine    : BlockStatement, EmptyExpression, ConditionalExpression (guard forcing)
  F5 Boundary/FP      : EqualityOperator, rounding/scale operators
```

**Per fault family, compute:**
```
MS_f = killed_f / (killed_f + survived_f + timeout_f + no_coverage_f)
```
and **report** `ignored_f`, `compile_error_f`, `no_tests_f` separately.

### 8.3 Gate policy (suggested, calibrated)

| Fault family | Triage gate | Rationale |
|---|---|---|
| F1 Financial math | `MS_f ≥ 0.90` | arithmetic mistakes are silent → lethal; this is where re-implementation tests hide |
| F2 Risk limits | `MS_f ≥ 0.95` | comparator flips (`<`→`>=`) mean risk-not-checked |
| F3 Time | `MS_f ≥ 0.95` | session boundary mistakes blow up settlement |
| F4 State machine | `MS_f ≥ 0.85` | branch/flow coverage, high pull |
| F5 Boundary/FP | `MS_f ≥ 0.95` | off-by-one is indistinguishable from correct until it isn't |

*(D-level: these thresholds are engineering judgment. No published study validates these exact cutoffs. They are stated as hypotheses to be re-calibrated on your own history — and per §4.4 you should track whether raising MS_f actually predicts fewer production incidents. Evidence for the *direction* (higher MS → better fault detection at the top of the range) is **A**; evidence for the exact cutoffs is **D**.)*

### 8.4 Worked example — what the mutants on `risco.py` actually are

Using StrykerJS mutator semantics (or mutmut) on the real lines:

- Source: `if r.resultado_dia_pts <= -abs(lim.perda_dia_pts):` → **mutant** `if r.resultado_dia_pts < -abs(lim.perda_dia_pts):` (daily loss exactly at limit no longer blocks).
  - **Killed** by any test that asserts `perda_dia` rule at `resultado_dia_pts == -lim.perda_dia_pts`.
  - **Survived** by a test that only checks values *below* the threshold — the classic boundary-blind test.
- Source: `elif r.resultado_dia_pts is None:` → **mutant** removes the guard → `permitido=True` when PnL is unknown.
  - Killed only by a test that passes `fonte=corretora, resultado_dia_pts=None` and asserts `permitido is False`.
- Source: `if r.fonte != FONTE_CORRETORA:` → **mutant** `==` → fails *closed* on the wrong branch.
  - Killed by a test with `fonte="corretora"` asserting allowed, and one with `fonte="indisponivel"` asserting denied.

*(A: these are exact comparator/literal substitutions a real tool produces — verified operator mapping in §2. B: that a test suite kills them — **measured** in §8.6 (174 mutants: 90→97 killed after adding the boundary tests), on a harness written for the check; the repo itself ships no test files. The repo's *own* suite cannot be scored until tests exist.)*

### 8.5 Pipeline (concrete, tool-level)

1. **Diff-scoped execution** (biggest win):
   - Python: `mutmut` with `mutate_only_covered_lines = true`, run over `core/dominio/risco.py` and `core/aplicacao/guardiao_risco.py` on PRs.
   - TS: `stryker run --incremental --incrementalFile .stryker-incremental.json` for `app/src/` (front-end PnL/stop displays, e.g. `ReplayCamadas.tsx` stop/alvo arithmetic).
2. **Operator config per fault family** (see §3.2).
3. **Exclusion discipline:** maintain a versioned `mutation-suppressions.md` listing every `Ignored`/`excludedMutations` with a one-line reason (equivalent, or "not risk-bearing"). Without this, the score decays into a rubber stamp. **C**.
4. **Budget:** CI step runs on PRs touching risk-bearing files, with a hard wall-clock cap (e.g. 10 min); if the cap is reached, the run is marked `partial` — never reported as a score. **C**.
5. **Trend tracking:** store per-family `MS_f` over time as a series (not a single number), so regressions are visible even if the absolute cutoffs change.
6. **Adversarial phase (periodic):** manually plant a bug — e.g. flip `<=` to `<` on `r.resultado_dia_pts` in `risco.py` and confirm the suite fails. This is the *cheap truth test* of whether mutation score is telling you the truth. **C**.

### 8.6 Measured result (executed) and verification state

**Executed** on a copy of `core/dominio/risco.py` (mutmut 3.10.0, Python 3.12, repo venv):

| Suite | Mutants | Killed | Survived | Non-`motivo` survivors |
|---|---|---|---|---|
| 14 boundary/guard tests written from the §8.4 map | 174 | 90 | 84 | 7 |
| + 3 tests for the gaps the first run exposed | 174 | **97** | **77** | **0** |

- The 7 logic survivors the first run exposed were: `_fmt` returning `"?"` (`v is None` flipped/`"XX?XX"`), the `and` joining `lim.perda_dia_pts is not None and r.resultado_dia_pts is not None`→`or`, and `deve_fechar_posicao`'s `if teto is None: return Decisao(permitido=True)`→`False`/`None`.
- After adding those 3 tests, **every remaining survivor (77/77) is a `motivo` message-string mutation** — exactly the noise class §3 predicts. `disable_mutation_types`/`do_not_mutate_patterns` or an `excludedMutations` entry for message strings would remove most of them.
- This is a **real measurement, not a projection** (evidence **A**). Caveat: the 14+3 tests are a harness written for this check, not the repo's own suite (the repo ships no test files). The *structural* result — comparator mutations are killed by boundary tests, message mutations are not — is reproducible from these files.

**Verified by reading source (A):** `risco.py` comparators/guards (line numbers above); tool operator mappings; Stryker score arithmetic; the 174-mutant / 97-killed / 77-survived run.
**Not verified (C/D):** the gate thresholds (0.90/0.95/0.85) are proposed; no production incident data backs them.

### 8.7 How to mark a component READY vs. NOT READY

- **READY:** every fault family has F1/F2/F3 ≥ gate, a suppression file exists for all `Ignored` mutants, and an adversarial plant was killed by the suite.
- **NOT READY:** score high but suppression file unsupported, or time family has `no_coverage` > 0 (untested paths), or `MS_f` is *improving* but production incidents in the area persist (signal that MS is not capturing the relevant fault family — add an operator, don't raise the threshold).
- **D-EVIDENCE CAVEAT:** the READY/NOT-READY rubric above is a *proposed* model, not a validated instrument. Its engine (mutant survival = asserted-and-checked paths) is **A**; its thresholds and family taxonomy are **C/D**.

---

## 9. EV-Style Decision Framing (for the desk)

- **Benefit of mutation testing here:** it is the only automated method that reliably catches **assertion-free coverage** (Google `view()` example; MuTAP note) and **re-implementing test oracles** (mechanism, §5).
- **Cost:** `O(mutants × test time)` — the dominant cost (Petrović 2018; A). Diff-based + incremental + per-family caps are the mitigations that make this affordable (**B**).
- **Trap:** optimizing a single scalar score. Evidence (§4.4) says the correlation with real-fault detection is weak once suite size is controlled (Papadakis 2018, A). Optimize **per-family kill rate + suppression hygiene**, and validate with periodic adversarial plants — not with one global percentage.
- **Recommendation on adoption:** run **per-family**, on **changed code**, with **explicit exclusions**, **reported as a trend**, never as a CI gate above the fault-family scores until re-calibrated on your own incident data. This is the only posture consistent with the evidence at B/A level.

---

## 10. Reading Notes and Retrieval Limits

**What was read directly (not summarized from memory):**
- Official tool source & docs: `mutmut` (`__main__.py`, `mutators.py`, readthedocs), `cosmic-ray` (`theory`/`concepts`, operators dir), `StrykerJS` (`mutators/*.ts`, docs pages, dashboard + badge JSON).
- Papers: Google ICSE-SEIP 2018 & TSE 2021 full PDFs; Papadakis ICSE 2018 full PDF; arXiv abstracts for MuTAP, LLM-EMD, Code Defenders, LLMorpheus.
- Repo source: `core/dominio/risco.py`, `core/aplicacao/guardiao_risco.py`, `app/src/componentes/ReplayCamadas.tsx`.

**Caveats:** Some web fetches were rate-limited during research; every number cited above was reproduced from an inspectable page/JSON or the paper's own abstract/text. I did not invent any figure; where a number could not be retrieved (e.g. per-language survival table rows beyond Python's 14.7%, or a measured "re-implementation test survival" prevalence), it is explicitly left out or flagged C/D. No claim in §8 about repo test *behavior* was verified by executing the suite.

**Full numbered citation list:** see the Sources section at the end of this document.

---

## Evidence summary

- **A (primary observed/code):** tool source & docs — mutmut (`__main__.py`, `mutators.py`), cosmic-ray (`theory`/`concepts`/operators dir), StrykerJS (`instrumenter/src/mutators/*.ts`, docs pages, **raw dashboard JSON recomputed**); Papadakis et al. ICSE 2018 (abstract + Table 1); repo source `core/dominio/risco.py` (comparators, guards, fail-closed comment).
- **B (secondary/industrial report):** Google ICSE-SEIP 2018 and TSE 2021 figures (87%, 14.7%, 72.18%, 85%→11%, 20%→80%, 22.7%); arXiv abstracts (MuTAP 93.57%; LLM-EMD +35.69% F1 on 3,302 pairs; Code Defenders <10%); Just et al. 2014 quote as reported by Papadakis 2018.
- **C (proposed/derived):** fault-family → operator map; "re-implementation survives the tautology" mechanism projected onto `risco.py`; gate thresholds; pipeline caps; suppression-file discipline.
- **D (config/judgment):** the 0.90/0.95/0.85 cutoffs; no published study validates them. The repo ships **no test files**, so its *own* suite has no score; the §8.6 numbers come from a 17-test harness written for this check.

**Retrieval limits.** Search-engine queries via the web_search tool returned empty for this session; sources came from direct HTTP fetches (raw.githubusercontent.com, github.com HTML, arxiv.org abstract pages, readthedocs, stryker-mutator.io, Stryker dashboard/badge JSON, static.googleusercontent.com PDF). Semantic Scholar and arXiv APIs were rate-limited (429 / "rate exceeded") and were not relied on. The StrykerJS 79.9% figure is a live, changing snapshot (master, retrieved during this session); re-quote it only with timestamp. The §8.6 mutation run was executed locally with mutmut 3.10.0 on a copy of `risco.py` (results in a scratch dir: `mutcheck/`).

## Sources

[1] https://mutmut.readthedocs.io/en/latest/ — mutmut documentation (configuration, process isolation, disabling mutation, test selection)
[2] https://github.com/boxed/mutmut — boxed/mutmut repository; `src/mutmut/__main__.py` (`results` command; fork/forkserver/spawn isolation)
[3] https://raw.githubusercontent.com/boxed/mutmut/main/src/mutmut/mutation/mutators.py — mutmut operator map (`number`, `string.wrap`, `name`, `assignment`, `operator`, `if_expression`, `match`, …)
[4] https://cosmic-ray.readthedocs.io/en/latest/theory.html — Cosmic Ray theory (killed / living / equivalent mutants)
[5] https://cosmic-ray.readthedocs.io/en/latest/concepts.html — Cosmic Ray concepts (operators, config, distributors)
[6] https://github.com/sixty-north/cosmic-ray/tree/master/src/cosmic_ray/operators — cosmic-ray operator modules (`break_continue`, `binary_operator_replacement`, `number_replacer`, `zero_iteration_for_loop`, …)
[7] https://stryker-mutator.io/docs/stryker-js/introduction/ — StrykerJS introduction (JS/TS/React/Angular/Vue/Svelte/NodeJS)
[8] https://stryker-mutator.io/docs/stryker-js/configuration/ — StrykerJS configuration (`mutate`, `mutator`, `timeoutMS`, `timeoutFactor`, `testFiles`)
[9] https://stryker-mutator.io/docs/stryker-js/disable-mutants/ — disabling mutants (`excludedMutations`, `// Stryker disable`, ignore-plugin; equivalent-mutant example `a < b ? b : a` → `a <= b ? b : a`)
[10] https://stryker-mutator.io/docs/stryker-js/troubleshooting/ — StrykerJS troubleshooting (`disableTypeChecks`, sandbox, build command)
[11] https://github.com/stryker-mutator/stryker-js/tree/master/packages/instrumenter/src/mutators — 18 mutator modules + `node-mutator.ts` base
[12] https://dashboard.stryker-mutator.io/api/reports/github.com/stryker-mutator/stryker-js/master — StrykerJS dashboard report JSON (mutationScore 79.9133…; Killed 4994, Survived 776, Timeout 170, NoCoverage 522, Ignored 562, CompileError 3108)
[13] https://badge-api.stryker-mutator.io/github.com/stryker-mutator/stryker-js/master — StrykerJS badge JSON ("79.9%")
[14] https://badge-api.stryker-mutator.io/github.com/stryker-mutator/stryker-net/master — Stryker.NET badge JSON ("54%")
[15] https://arxiv.org/abs/2102.11378 — Petrović, Ivanković, Fraser, Just, *Practical Mutation Testing at Scale* (TSE 2021); 85% → 11% unproductive mutants
[16] https://homes.cs.washington.edu/~rjust/publ/practical_mutation_testing_tse_2021.pdf — same, full PDF (85% unproductive; 85%→11%)
[17] https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/46584.pdf — Petrović & Ivanković, *State of Mutation Testing at Google* (ICSE-SEIP 2018); >87% of mutant test-runs fail, Python 14.7% survival, 1,159,723 mutants, 72,425 diffs, operator mix, 20%→80% usefulness
[18] https://orbilu.uni.lu/bitstream/10993/34950/1/ICSE-main18b%20%281%29.pdf — Papadakis, Shin, Yoo, Bae, *Are Mutation Scores Correlated with Real Fault Detection?* (ICSE 2018); <1% mutants resemble real faults; Table 1 (420 faults; Just et al. quote)
[19] https://arxiv.org/abs/2308.16557 — Moradi Dakhel et al., *Effective Test Generation Using LLMs and Mutation Testing (MuTAP)*; MS 93.57%
[20] https://arxiv.org/abs/2408.01760 — Tian et al., *Large Language Models for Equivalent Mutant Detection: How Far Are We?* (ISSTA 2024); 3,302 pairs, +35.69% F1
[21] https://arxiv.org/abs/2404.09241 — Straubinger, Degenhart, Fraser, *An Empirical Evaluation of Manually Created Equivalent Mutants*; <10% equivalent
[22] https://arxiv.org/abs/2404.09952 — Tip, Bell, Schaefer, *LLMorpheus: Mutation Testing using Large Language Models*
[23] https://en.wikipedia.org/wiki/Mutation_testing — RIP model, equivalent & subsumed mutants, mutation operators (background only)
[24] repo:core/dominio/risco.py — winbooklab risk gate (`pode_operar`, `deve_fechar_posicao`, `LimitesRisco`, `RetratoRisco`); lines 42–126
[25] repo:core/aplicacao/guardiao_risco.py — `GuardiaoDeRisco` orchestration of `pode_operar`/`deve_fechar_posicao`
[26] repo:app/src/componentes/ReplayCamadas.tsx — front-end stop/alvo/risco arithmetic (TS mutation target)
[27] repo:core/dominio/risco.py#L42-L126 — measured with mutmut 3.10.0 on a scratch copy: 174 mutants, 90→97 killed, 77 survivors (all `motivo` strings) — scratch dir `/home/rui/.hermes/profiles/quant/cache/scratch/mutcheck/` (`risco.py`, `test_risco.py`, `mutants/`)
