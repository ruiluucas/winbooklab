# How Real Trading/Backtesting Platforms Actually Test Themselves

Evidence fetched live from GitHub (raw files + git-tree API), 2026-12-24. No marketing claims; every number below comes from a counted tree or a quoted file. Evidence grades: **A** = code/test/benchmark/CI file read directly, **B** = official doc in repo, **C** = issue/discussion (none retrieved — search returned empty), **D** = hypothesis/unverified.

Legend for columns: TF = test files counted in the git tree (blob paths matching `/tests?/`, `/benches/`, `proptest-regressions/`, `fuzz/`).

---

## 1. NautilusTrader — the only project with a written testing philosophy and it executes on it

- **Repo**: https://github.com/nautechsystems/nautilus_trader (default branch `develop`; 32,773 stars, 6,043 blobs, 12 GitHub workflows)
- **Test dirs** (TF ≈ 2,248 test-ish blobs, counted):
  - `crates/*/src/**/tests.rs` + `crates/*/tests/integration/` + `crates/*/tests/stress/` — 413 Rust `*test*.rs` files, 129 distinct rust test dirs
  - `python/tests/{unit,integration,acceptance,memleak,persistence,strategies}` — 218 Python test files, 183 of them under `python/tests/unit/`
  - `crates/*/benches/` + `*_criterion.rs` — 147 benchmark `.rs` files
  - `crates/{adapters}/fuzz/fuzz_targets/` — 25 `fuzz_*.rs` cargo-fuzz targets
  - `*/proptest-regressions/` — 14 proptest regression corpora (e.g. `crates/execution/proptest-regressions/matching_engine/engine.txt`, `crates/model/proptest-regressions/orderbook/tests.txt`)
- **What is actually there (A, each verified as a file)**:
  - **Unit/integration/matching-engine**: `crates/execution/tests/integration/matching_engine.rs` (1,099,868 bytes — the largest test file in the repo), sub-cases `cancellation.rs`, `expiration.rs`, `fill_models.rs`, `order_submission.rs`, `position_sync.rs`, `spread.rs`, `trailing.rs`, `cache_database.rs`.
  - **Risk engine**: `crates/risk/tests/risk_engine.rs` (616,951 bytes, 209 `#[rstest]` cases) — names include `test_deny_order_on_price_precision_exceeded`, `test_deny_order_exceeding_max_notional`, `test_submit_reduce_only_order_when_position_would_be_increased_then_denies`, `test_deferred_risk_command_is_checked_before_execution`, `test_counters_increment_and_reset`, trading-state gating (`test_set_trading_state_changes_value_and_publishes_event`).
  - **Property-based**: `proptest` v1.12 in `Cargo.toml` (A); `crates/execution/src/reconciliation/proptests.rs`; `crates/network/tests/integration/property_backoff.rs`, `property_ratelimiter.rs`; 14 `proptest-regressions/` corpora.
  - **Fuzzing**: 25 cargo-fuzz targets on wire decoders/book parsers, e.g. `crates/adapters/kalshi/fuzz/fuzz_targets/fuzz_order_wire.rs`, `fuzz_book.rs`, `fuzz_ws_decode.rs`, `fuzz_fixed_point.rs`; plus `.cargo/deny-fuzz.toml` (A).
  - **Determinism / exact-fingerprint regression**: `crates/backtest/tests/integration/canonical_reference.rs` builds a `CanonicalReference` from a backtest JSON result, stores a **`fingerprint`** over the full state and a `numerical_values` map with hex-encoded floats + `NUMERICAL_ABSOLUTE_TOLERANCE`. Tests: `test_numerical_roundoff_preserves_exact_fingerprint`, `test_material_numerical_change_is_rejected` (+0.001 rejected), `test_exact_state_change_is_rejected`, `test_order_event_sequence_is_exact`, `test_exact_state_change_is_rejected`. Workloads: `canonical_backtest_workloads.rs` (`CanonicalScenario::BarEmaCross`), `canonical_reference`.
  - **Gherkin/BDD acceptance**: only 2 `.feature` files exist — `crates/live/tests/spec/features/reconciliation_runtime.feature`, `reconciliation_startup.feature` (A, counted). The policy doc is preachy relative to the actual count.
  - **DST (deterministic simulation testing)**: `make cargo-test-sim` runs with `RUSTFLAGS` including `madsim`; `madsim`, `turmoil` in `Cargo.toml`; `crates/live/tests/integration/node/serial_tests/replay.rs`; nightly CI job "dst smoke (cfg madsim)", "turmoil network tests (tungstenite/sockudo)".
  - **Memory safety**: Miri CI matrix (`make cargo-miri-core`, `cargo-miri-model`, `cargo-miri-plugin`, `cargo-miri-core-ffi`, with `MIRIFLAGS`); `python/tests/memleak/` + `make pytest-memray` job.
  - **Benchmarks**: Criterion via `codspeed-criterion-compat` + `iai` 0.1.1 + CodSpeed (`performance.yml`: `make cargo-ci-benches`, `make cargo-codspeed-build/run`, CodSpeed action `mode: simulation`). Examples: `crates/execution/benches/matching_engine.rs`, `crates/model/benches/position_replay_criterion.rs`, `crates/adapters/*/benches/`.
  - **CI**: `.github/workflows/test.yml` (jobs: test-scripts → pre-commit → python-tests-linux-x86 matrix {3.14, 3.15} → rust-tests-linux-x86 with **redis + postgres service containers**, `make cargo-test NEXTEST_PROFILE=ci EXTRA_FEATURES="hypersync,nautilus-common/sbe,nautilus-infrastructure/postgres"`); `performance.yml`; `nightly-tests.yml` (cron `0 12 * * *`: cbindgen ABI check, Miri matrix, doctests, pytest-memray, madsim DST smoke, turmoil, docs, features); `codeql-analysis.yml`, `security-audit.yml`.
  - **Test data governance**: `docs/developer_guide/test_datasets.md` — small (<1MB) checked in with `metadata.json`; large data as Parquet in R2 bucket with `sha256` in `test_data/large/checksums.json`; `nautilus-testkit` `prepare-test-data` verifies and deletes mismatched downloads; user-fetched vendor-restricted sets store only a manifest. Read as (B) with (A) implementation files (`crates/testkit/bin/prepare_test_data.rs`, `crates/adapters/*/test_data/README.md`, `crates/adapters/kalshi/test_data/*_provenance.md`).
- **Docs (B)**: `docs/developer_guide/testing.md` 38 KB defines the ladder unit → parametrized → property → integration → fuzz → spec-acceptance → deterministic simulation → formal verification, and says explicitly **"The formal verification rung is aspirational: no Kani or Prusti harness has landed"**. It also sets the DST readiness rule (route time through `nautilus_common::live::dst`, `IndexMap`, `biased` select, pure-function IDs) and flags itself: *"The `surface` probe in `crates/common/src/live/dst.rs` only pins the re-export shape. It does not check that callers actually use the seam. Enforcement is by review."*
- **What is MISSING**:
  - Formal verification: none (doc says so).
  - DST rules enforced only by review, not a test (`check_dst_conventions.sh` exists as a pre-commit hook, not verified as a full seam checker — D).
  - No mutation testing found anywhere (`cargo-mutants`/`mutmut` absent from Makefile, Cargo.toml, workflows).
  - Gherkin coverage is 2 files only, docs claim far broader intent.
  - No issue/discussion evidence retrieved (web search returned empty).

---

## 2. QuantConnect LEAN — thickest suite by volume; regression tests are the backbone but have a nondeterminism escape hatch

- **Repo**: https://github.com/QuantConnect/Lean (default `master`; 23,163 stars; 6,565 blobs; 9 workflows)
- **Test dir**: `Tests/` — 852 `.cs` files + `Tests/Python` (3 `.py` extras + Python regression algorithms under `Algorithm.CSharp/` and `Algorithm.Python/`). Counted by subdir: `Tests/Common` 349, `Tests/Indicators` 164, `Tests/Engine` 112, `Tests/Algorithm` 77, `Tests/Brokerages` 37, `Tests/Python` 24, `Tests/Optimizer` 17, `Tests/Api` 16, `Tests/ToolBox` 16, `Tests/Research` 10, `Tests/Report` 7, `Tests/TestData` 187 data files. Framework: NUnit 4.2.2, Moq 4.16.1, Microsoft.NET.Test.Sdk 16.9.4 (A: `Tests/QuantConnect.Tests.csproj`).
- **Regression harness (A, `Tests/RegressionTests.cs`)**:
  - `RegressionTests.cs` is `[TestFixture, Category("TravisExclude"), Category("RegressionTests")]`; `AlgorithmStatisticsRegression` uses `TestCaseSource(GetLocalRegressionTestParameters)` draining `IRegressionAlgorithmDefinition` types via reflection (sharding via `regression-shard`/`regression-shard-count` parameters).
  - Each regression algorithm embeds **`ExpectedStatistics`** — a `Dictionary<string,string>` compared via `Assert.AreEqual(expected, result, "Failed on " + key)` in `Tests/AlgorithmRunner.cs::AssertAlgorithmState`. Example (`Algorithm.CSharp/BacktestingBrokerageRegressionAlgorithm.cs`): `"Total Orders":"3"`, `"Compounding Annual Return":"119.386%"`, `"Sharpe Ratio":"12.594"`, `"End Equity":"101082.06"`, `"Total Fees":"$2.00"`, `"OrderListHash":"1be5073f2cf8802ffa163f7dab7d040e"` (A, quoted verbatim).
  - **Escape hatch**: `if (parameters.DataPoints != -1) Assert.AreEqual(...)` and `if (parameters.AlgorithmHistoryDataPoints != -1) ...` with the comment *"Skip non-deterministic data points regression algorithms"* — i.e. some algorithms opt out of determinism checks (A, in `RegressionTests.cs`).
  - Scale: 903 `Algorithm.CSharp/*.cs` algorithms, 475 `Algorithm.Python/*.py` algorithms in the tree.
- **CI**:
  - `regression-tests.yml`: runs in Docker `quantconnect/lean:foundation`, `--cpus 12 --memory 12g`; **shards tests 4 ways** by copying `Tests/bin/Release` into `RegressionShard$shard` (comment: "so the files a backtest writes next to them, such as the object store, aren't shared between shards").
  - `gh-actions.yml`: `dotnet test ./Tests/bin/Release/QuantConnect.Tests.dll --blame-hang-timeout 300seconds --blame-crash --filter "TestCategory!=TravisExclude&TestCategory!=ResearchRegressionTests"`.
  - `benchmarks.yml`: `runs-on: [self-hosted, benchmark]`, reads `/nas:/Data:ro`, runs `python run_benchmarks.py /Data`, saves `benchmark_results.json` as an artifact on master, on PRs downloads master's artifact, runs `compare_benchmarks.py`, then **re-runs failing benchmarks on the same machine** and only fails if the regression repeats (comment: "a single sample per side, maybe from another run and machine, is noisy").
  - Also `api-tests.yml`, `research-regression-tests.yml`, `syntax-tests.yml`, `virtual-environments.yml`, `report-generator.yml`.
  - 13 Benchmark algorithms under `Algorithm.CSharp/Benchmarks/` + 6 `BenchmarkRegressionAlgorithm`s.
- **What is MISSING**:
  - No property-based testing, no fuzzing framework (one file `Algorithm.CSharp/FuzzyInferenceAlgorithm.cs` is a strategy, not a fuzzer), no mutation testing, no formal methods.
  - No Miri-style memory-safety harness (C# managed, but no `dotnet` analyzers detected beyond CodeQL absence).
  - Determinism is per-algorithm opt-in (`DataPoints != -1`), not an exact-fingerprint over the full result set the way Nautilus does it; statistics compared as strings, so a precision change regresses the whole dict at once.
  - No coverage gate visible in the workflows read.

---

## 3. Backtrader — 83 script files, no pytest, no CI, no assertions beyond golden-value tables

- **Repo**: https://github.com/mementum/backtrader (default `master`; 23,972 stars; 378 blobs; **0 GitHub workflows**; only `.travis.yml` and `.github/FUNDING.yml`)
- **Test dir**: `tests/` — 83 `.py` files, **82 `def test_run` functions total** (counted file-by-file); plus `datas/` CSVs and `samples/` demo scripts.
- **Test pattern (A, read verbatim)**:
  - `tests/testcommon.py`: a `TestStrategy(bt.Strategy)` base that in `stop()` asserts `l == len(self)`, `chknext == nextcalls`, `mp == chkmin`, and for each `chkvals` line compares `'%f' % self.ind.lines[lidx][chkpt]` at 3 check points `[0, -l+mp, (-l+mp)//2]`. `runtest()` loops over `runonce in [True, False]`, `preload in [True, False]`, `exbar in [-2, -1, False]` — i.e. a small cross-product that at least exercises the engine's two execution modes.
  - `tests/test_ind_sma.py` is a 30-line data table: `chkdatas=1`, `chkvals=[['4063.463000','3644.444667','3554.693333']]`, `chkmin=30`, `chkind=btind.SMA` → handed to `testcommon.runtest`. **Golden-number indicator tests, no independent reference math.**
  - `tests/test_data_replay.py` is the only replay test: `data.replay(timeframe=bt.TimeFrame.Weeks, compression=1)` then golden SMA values; run with `exbar in [False,-1,-2]`, `runonce=False`, `preload=False`.
  - `tests/test_order.py` is the only test file with hand-written asserts: builds `FakeCommInfo` + `FakeData` fakes, executes partial fills, then `assert len(pending) == 2`, `assert pending[0].size == 30`, `assert pending[1].price == 1.3` after clone — verifies partial-fill pending-bit ordering on `Order.clone()`.
  - Everything is invoked as `nosetests` per `.travis.yml` (`script: cd tests && nosetests -v -v`), against Python 3.6–3.8 + nightly + pypy on Travis `dist: xenial`.
- **What is MISSING**:
  - **No CI at all** (no `.github/workflows`; `.travis.yml` targets Python 3.6-3.8 + pypy with `allow_failures` for 3.8-dev/nightly; Travis CI's free tier is gone — D).
  - No `pytest.ini`/`conftest.py`; tests use `nosetests`; no parametrization, no fixtures, no coverage config.
  - No tests of risk/position sizing/commission models beyond `FakeCommInfo` returning zeros; no slippage tests; no broker/gateway integration; no benchmarks; no property tests; no fuzzing; no determinism claim beyond golden values.
  - `tests/test_strategy_optimized.py` exists but there is no acceptance or regression harness and no per-test isolation (sys.path hack in `testcommon.py`).
  - Maintenance: `changelog.txt` is the release record, no test gate.

---

## 4. Freqtrade — pragmatic pytest suite; the distinguishing feature is *methodological* tests (lookahead / recursive bias)

- **Repo**: https://github.com/freqtrade/freqtrade (default `develop`; 58,324 stars; 777 blobs; 10 workflows)
- **Test dir**: `tests/` — 143 `.py` test files + `tests/testdata/` (59 files); plus `ft_client/test_client/test_rest_client.py`; 0 Rust.
  - Layout counted: `tests/strategy` 26, `tests/exchange` 16, `tests/data` 13, `tests/optimize` 12, `tests/util` 10, `tests/persistence` 8, `tests/rpc` 8, `tests/freqai` 7, `tests/plugins` 7, `tests/freqtradebot` 6, `tests/commands` 4, `tests/exchange_online` 4, `tests/leverage` 3. (Some top-level files `tests/test_*.py` full list: `test_arguments.py`, `test_configuration.py`, `test_main.py`, `test_misc.py`, `test_plotting.py`, `test_wallets.py`, `test_persistence.py` etc. — 20 top-level `test_*.py` in the count above.)
  - Plugin stack (`pyproject.toml` A): `pytest`, `pytest-asyncio`, `pytest-cov`, `pytest-mock`, `pytest-random-order`, `pytest-timeout`, `pytest-xdist`; `addopts = ["--dist","loadscope"]`, `asyncio_mode = "auto"`.
- **Notable patterns (A, counts from fetched files)**:
  - `tests/exchange/test_exchange.py`: **173 `def test_` functions**, 243 `MagicMock` uses, 995 `assert`s, `@pytest.mark.parametrize` over `EXCHANGES` (all exchange ids) — the whole exchange layer is mocked via `patch_exchange`, parametrized by exchange name.
  - `tests/exchange_online/test_ccxt_compat.py`: 32 tests marked `@pytest.mark.longrun` — live ccxt compat checks, run in a separate CI job (`pytest --random-order --longrun` with `CI_WEB_PROXY`).
  - `tests/optimize/test_backtesting.py`: 51 `def test_`, 113 KB, uses `random.random() > 0.5` in one strategy to produce buy/sell at the same bar ("Both buy and sell signals at same timeframe"), `@pytest.mark.parametrize`, `@pytest.mark.filterwarnings`.
  - **Bias-detection tested as a feature**: `tests/optimize/test_lookahead_analysis.py` (11 tests, parametrized `scenario in ["no_bias","bias1"]`) asserts `instance.current_analysis.has_bias` on a strategy in `tests/strategy/strats/lookahead_bias/strategy_test_v3_with_lookahead_bias.py`; `tests/optimize/test_recursive_analysis.py` (6 tests, `test_recursive_biased_strategy`). This is unusual: the platform tests that its own bias detector detects bias.
  - `tests/optimize/test_hyperopt.py`, `test_hyperoptloss.py`, `test_backtest_detail.py`, `test_backtesting_adjust_position.py`; `tests/leverage/test_interest.py`, `test_update_liquidation_price.py`, `test_candletype.py`; `tests/plugins/test_protections.py`, `test_pairlist.py`, `test_remotepairlist.py`; `tests/persistence/test_migrations.py`, `test_db_migration.py`; `tests/rpc/test_rpc_apiserver.py`, `test_rpc_telegram.py`, `test_rpc_webhook.py`; `tests/strategy/strats/broken_strats/` (`failing_strategy.py`, `legacy_strategy_v1.py`) as negative fixtures.
  - `tests/exchange_online/conftest.py`, `tests/freqai/conftest.py`, `tests/optimize/conftest.py`, `tests/conftest.py` (106 KB of fixtures — `patch_exchange`, `default_conf_usdt`, `get_args`, `log_has_re`).
- **CI (A, `ci.yml`)**:
  - Job "Tests and Linting": OS×Python matrix (ubuntu/win/mac × 3.12/3.13/3.14/3.15), `pytest --random-order --durations 20 -n auto`, one Linux 3.14 cell adds `--cov=freqtrade --cov=freqtrade_client --cov-config=.coveragerc` and codecov (`fail_ci_if_error: true`).
  - Separate "Online / live tests" job: `pytest --random-order --longrun --durations 20 -n auto` behind `CI_WEB_PROXY`.
  - "Mypy Version Check", "Pre-commit checks", "Documentation build", "Build" (testpypi/pypi), "Docker Build and Deploy", plus `schedule: cron "0 3 * * 4"` (weekly).
- **What is MISSING**:
  - No coverage threshold gate (`--cov` without `--cov-fail-under`, not found in pyproject).
  - No benchmarks, no property-based testing (`hypothesis` absent), no fuzzing, no mutation testing.
  - No determinism guarantee: `--random-order` is used precisely because order is not assumed; no exact-fingerprint backtest regression — backtests are asserted against hand-computed expected values inside `test_backtesting.py`.
  - No acceptance/replay corpus of recorded exchange streams; exchange behavior is all mocks except the `longrun` online job.
  - `mypy` config has `module = "tests.*" -> ignore_errors = true` (types not checked on tests).

---

## 5. Zipline-reloaded — fixture-heavy, markered, repeat-tolerant pytest; risk/finance tests exist but no determinism or property layer

- **Repo**: https://github.com/stefan-jansen/zipline-reloaded (default `main`; 2,054 stars; 440 blobs; 7 workflows)
- **Test dir**: `tests/` — 104 `.py` files; plus in-package test helpers `src/zipline/testing/{core,fixtures,predicates,pipeline_terms,slippage,github_actions,debug,windows_cleanup}.py` and `src/zipline/test_algorithms.py`, `src/zipline/sources/test_source.py` (test code shipped in the library).
  - Counted by subdir: `tests/pipeline` 30, `tests/resources` 22, `tests/data` 14, `tests/utils` 12, `tests/finance` 6, `tests/events` 4, `tests/history` 2, `tests/metrics` 2, `tests/__init__.py`, `tests/conftest.py`, plus ~50 top-level `tests/test_*.py` (`test_algorithm.py`, `test_blotter.py`, `test_clock.py`, `test_continuous_futures.py`, `test_data_portal.py`, `test_execution_styles.py`, `test_fetcher.py`, `test_finance.py`, `test_history.py`, `test_order_value_prices.py`, `test_ordering.py`, `test_restrictions.py`, `test_security_list.py`, `test_benchmark.py`, `test_assets.py`, `test_bar_data.py`, `test_api_shim.py`, `test_cmdline.py`, `test_memoize.py`, …).
  - Sampled 60 of 104 files → 601 `def test_` functions (rule of thumb ~1,000+ test funcs total; not counted exactly).
- **Config (A, `pyproject.toml`)**:
  - `[tool.pytest.ini_options]`: `testpaths='tests'`, `--strict-markers`, `--ff` (failed first), `--maxfail=50`, `--durations=20`, markers `slow`, `integration`, `unit`.
  - Test commands: `pytest -n auto --reruns 2 --dist=loadgroup --strict-markers --disable-warnings --tb=short --maxfail=30 --cov=...` (with_cov) and `--reruns 2 ... without_cov`; `cibuildwheel` test-command `pytest -n auto --reruns 5 ...`; Windows drops `daily_returns_is_special_case_of_returns`.
  - `pytest-rerunfailures` is a declared dep (flaky tests are tolerated by rerun, 2–5 attempts).
  - `tests/conftest.py` (8 KB): calendar/sqlalchemy setup, `get_calendar`, pandas.
- **Finance/risk specifics**: `tests/finance/test_risk.py`, `test_commissions.py`, `test_slippage.py`, `test_cancel_policy.py`, `test_transaction.py`, `test_stock_dividends.py`; `src/zipline/testing/slippage.py`; `tests/test_execution_styles.py`, `tests/test_order_value_prices.py`; `tests/test_benchmark.py` against `src/zipline/resources/market_data/SPY_benchmark.csv`. `tests/resources/` contains 22 fixture dirs (csvdir_samples, quandl_samples, yahoo_samples, pipeline_inputs) and `rebuild_example_data.py` / `rebuild_samples`.
- **CI**:
  - `ci.yml` ("Change-specific CI"): first job `python3 .ecosystem/scripts/ci_policy.py classify` + `tools/ci_paths.py`; docs job; `linux-oldest` (py3.11/pandas1.5/numpy1.19), `linux-newest` (py3.14/pandas2.3/numpy2), `linux-coverage` (quality=true → black/flake8 + codecov), `mac-native`, `windows-native` (only if `windows_required=='true'`), final `decision` job runs `tools/ci_gate.sh` to verify required/skipped jobs. Reusable workflow `ci_native.yml` sets `TZ: UTC`, `LC_ALL: C.UTF-8`, `PYTHONHASHSEED: "0"` and runs `tox`.
  - `build_wheels.yml`, `ci_compatibility.yml`, `conda_*`.
- **What is MISSING**:
  - Flaky-test tolerance by rerun (`--reruns 2/5`) rather than determinism enforcement; `PYTHONHASHSEED=0` in CI but no in-repo determinism contract.
  - No benchmarks (`test_benchmark.py` is function tests; no speed harness), no property-based testing, no fuzzing, no mutation testing.
  - No replay/golden full-backtest fingerprint; backtests asserted per-test on small algorithm outputs (`src/zipline/test_algorithms.py` + `test_algorithm.py`).
  - `src/zipline/testing/*` test helpers ship inside the wheel (test fixtures in production package — hygiene issue, D).
  - Windows job is conditional on `windows_required`, i.e. PRs may skip Windows entirely.

---

## 6. vn.py — small revived suite, real assertions, one Windows CI job

- **Repo**: https://github.com/vnpy/vnpy (default `master`; 46,862 stars; 251 blobs; **1** workflow)
- **Test dir**: `tests/` — 20 `.py` files (all counted): `tests/alpha/` 9 (`test_cs_function.py`, `test_dataproxy.py`, `test_expression.py`, `test_lab.py`, `test_processor.py`, `test_quesval2.py`, `test_ta_function.py`, `test_template.py`, `test_ts_function.py`), plus `tests/test_alpha101.py`, `test_alpha_backtesting.py`, `test_converter.py`, `test_data_services.py`, `test_engine.py`, `test_event.py`, `test_object.py`, `test_optimize.py`, `test_rpc.py`, `test_utility.py`, `tests/conftest.py`. **201 `def test_` functions across all 20 files** (counted from fetched content).
- **Patterns (A, read)**:
  - `tests/test_engine.py`: a `FakeGateway(BaseGateway)` subclass recording `orders`/`cancels`; tests `main_engine.send_order` routes to gateway, unknown gateway returns `""` and doesn't leak; `test_oms_convert_order_request_splits_only_after_contract` builds a `PositionHolding` via `gateway.on_contract/on_position` and checks `holding.short_td == 3 and holding.short_yd == 5` with a real `OffsetConverter` before/after the contract arrives (uses a 2 s `wait_until` poll over `OmsEngine.convert_order_request`).
  - `tests/test_alpha_backtesting.py` (16.6 KB): a `RecordingStrategy(AlphaStrategy)` records `trade_counts` per bar, `seen_symbols`, cached OHLC; asserts `strategy.trade_counts == [0, 1]` (order from bar 1 fills at bar 2), `trades[0].datetime == second_dt`, and long/short cross price = `min(entry, open)` (`long_trades[0].price == 102`). This is real backtest fill-timing testing, not smoke.
  - `tests/test_utility.py` (15 KB), `test_object.py` (4.7 KB), `test_converter.py`, `test_rpc.py`, `test_optimize.py`, `test_event.py` — object serialization, offset conversion, RPC serialization.
- **CI (A, `pythonapp.yml`)**: single job on `windows-latest`, Python 3.13: `ruff check .`, `mypy vnpy`, `python -m pytest tests`, `uv build`. No matrix, no coverage, no Linux/macOS.
- **What is MISSING**:
  - No integration tests against a live/replayed CTP gateway (China futures venues are the platform's raison d'être; none mocked at the protocol level).
  - No tests at all for risk management, OMS position accounting beyond offset conversion, or the C++/Cython core of `vnpy.trader` beyond what `test_engine.py` touches.
  - No benchmarks, property tests, fuzzing, mutation, acceptance tests, or data-replay corpus.
  - CI runs only on Windows for Python 3.13, no coverage config; repo has no `tests/` for the older `vnpy/trader` backtesting engine (`vnpy` core strategy/backtesting_engine.py) beyond `test_alpha_backtesting.py`.
  - Not verified: how much of the 201 tests are parametrized loops vs distinct scenarios (D).

---

## 7. HftBacktest — essentially untested relative to its risk surface: 22 Rust `#[test]`s and 1 Python file

- **Repo**: https://github.com/nkaz001/hftbacktest (default `master`; 5,269 stars; 232 blobs; 3 workflows)
- **Test dirs**: `py-hftbacktest/tests/test_hftbacktest.py` (**one** Python test file), and **22 `#[test]` functions across 7 Rust files** (counted by fetching every `hftbacktest/src/**/*.rs` and `py-hftbacktest/src/**/*.rs`):
  - `hftbacktest/src/depth/fuse.rs` 6, `btreemarketdepth.rs` 4, `hashmapmarketdepth.rs` 4, `roivectormarketdepth.rs` 4, `hftbacktest/src/backtest/models/queue.rs` 2, `backtest/mod.rs` 1, `types.rs` 1.
- **What the tests actually are (A)**:
  - `py-hftbacktest/tests/test_hftbacktest.py`: a single `unittest.TestCase::test_run_backtest` that **`np.load('tmp_20240501.npz')`** then constructs `BacktestAsset().linear_asset(1.0).data(['tmp_20240501.npz']).no_partial_fill_exchange().constant_latency(100,100)...` and runs a loop that prints orders/`best_bid`/`best_ask`. It **asserts nothing** (only print/loop); the `.npz` file is not in the tree (not in the blob list) — the test depends on a local artifact and cannot run from the repo (D on whether CI runs it; A on absence of assertions).
  - Rust: the unit tests are in the depth container implementations (`hashmapmarketdepth.rs` 4 tests etc.) and one in `backtest/mod.rs`; the fill/latency/queue/l3 processing modules (`backtest/proc/*.rs`) — where the matching logic for the four exchange models lives (`nopartialfillexchange`, `partialfillexchange`, `l3_nopartialfillexchange`, `l3_local`) — have **zero `#[test]` functions**.
- **CI**: 3 workflows — `codeql.yml` (analyze, cron `33 11 * * 1`), `release-python.yml`, `stale.yml`. **No workflow runs `cargo test` or pytest** (A). CodeQL is static analysis only.
- **What is MISSING**: cargo test in CI; Python test that can run standalone; any tests for queue-position models, fee models, latency models, partial-fill exchange, L3 models, or the `py-hftbacktest` binding; no coverage, no benchmarks, no property tests, no fuzzing, no determinism checks (the project's claim to fidelity is its empirical docs, not tests). The project's own `docs/debugging_backtesting_and_live_discrepancies.rst` exists (A: path present) but no automated discrepancy harness is wired into CI (D).

---

## Cross-project comparison

| Project | Test files (counted) | Unit | Integration / replay | Execution/risk tests | Benchmarks | Property-based | Fuzzing | Mutation | Determinism guarantee | CI runs tests |
|---|---|---|---|---|---|---|---|---|---|---|
| NautilusTrader | ~2,248 test-ish blobs (413 Rust `*test*.rs`, 218 Python, 147 benches, 25 fuzz targets, 14 proptest corpora) | Yes (`crates/*/src/**/tests.rs`) | Yes (`crates/execution/tests/integration/*`, `crates/backtest/tests/integration/*`, replay.rs, stress dirs) | Yes (`crates/risk/tests/risk_engine.rs` 209 cases; `matching_engine.rs`) | Criterion + iai + CodSpeed (`performance.yml`) | Yes (proptest) | Yes (cargo-fuzz, 25 targets) | **No** | Yes — `CanonicalReference` full-state fingerprint + numerical tolerance (`canonical_reference.rs`); DST via `madsim`/`turmoil` in nightly CI | Yes (nextest, redis+postgres services, nightly cron, miri, memray, codspeed) |
| QuantConnect LEAN | 852 `.cs` under `Tests/` (+ 903 C# algos, 475 Py algos) | Yes (Common 349, Indicators 164, Engine 112, Algorithm 77) | Yes (`Brokerages` 37, AlgorithmRunner, Python regression scripts) | Yes (`Algorithm/*TradingTests`, `TestData/test_*_fills.xml`, `CapacityTests/*`) | Yes (`Algorithm.CSharp/Benchmarks/*` + `benchmarks.yml` master-compare with re-run) | **No** | **No** (file named Fuzzy is a strategy) | **No** | Partial — `ExpectedStatistics` exact string compare, with `DataPoints != -1` opt-out for "non-deterministic" algorithms | Yes (4-way sharded regression, `--blame-hang-timeout 300s`) |
| Backtrader | 83 `.py` (82 `def test_run` functions) | Golden indicator tables | 1 replay test (`test_data_replay.py`) | 1 order test with fakes (`test_order.py`); position/trade | **No** | **No** | **No** | **No** | Golden floats at 3 check points, run across `runonce/preload/exbar` modes | **No** (no workflows; `.travis.yml` w/ nosetests, py3.6–3.8) |
| Freqtrade | 143 `.py` + 59 testdata + ft_client file | Yes (strategy 26, data 13, util 10, plugins 7) | Mocked exchange (173 tests, 243 mocks, parametrized over EXCHANGES); live `--longrun` job (32 tests) | `tests/leverage/*` (interest, liquidation price), `tests/optimize/test_backtesting.py` (51 tests), lookahead/recursive bias analysis tests | **No** | **No** | **No** | **No** | **No**; uses `pytest --random-order` (order-independence, not fingerprint) | Yes (OS×py matrix, random-order, codecov fail_ci_if_error, weekly cron) |
| Zipline-reloaded | 104 `.py` in `tests/` + `src/zipline/testing/*` (601 `def test_` in 60/104 scanned) | Yes (`tests/pipeline` 30, `tests/utils` 12) | `tests/data/*` (14 files), `tests/data/bundles/*`, csvdir/quandl/yahoo fixtures | `tests/finance/test_risk.py`, `test_slippage.py`, `test_commissions.py`, `test_cancel_policy.py`, `test_execution_styles.py` | **No** (no perf harness) | **No** | **No** | **No** | **No**; `pytest-rerunfailures` (`--reruns 2/5`), `PYTHONHASHSEED=0` in one CI env, no in-repo contract | Yes (tox, ubuntu/macOS/windows, change-classified, `ci_gate.sh`) |
| vn.py | 20 `.py` (201 `def test_` functions) | Yes (object/utility/converter/event) | `FakeGateway` + `OmsEngine` conversion (`test_engine.py`), backtest fill timing (`test_alpha_backtesting.py`) | Partial (offset conversion, OMS routing; no risk engine tests) | **No** | **No** | **No** | **No** | **No** | Yes — 1 job, windows-latest, py3.13, ruff+mypy+pytest+uv build |
| HftBacktest | 1 `.py` file (no asserts, needs local `.npz`), 22 Rust `#[test]` across 7 files | Sparse (depth containers only) | **No** | **No** (`backtest/proc/*` has 0 tests) | **No** | **No** | **No** | **No** | **No** | **No** (codeql + release only; `cargo test` not in CI) |

### What is missing across the whole field (A, by absence in counted trees)
- **Mutation testing**: zero of seven projects (`cargo-mutants`, `mutmut`, `cosmic-ray`, Stryker — none in any tree/workflow).
- **Fuzzing**: only NautilusTrader (25 targets).
- **Property-based**: only NautilusTrader (`proptest`, 14 regression corpora).
- **Formal verification**: none (Nautilus doc explicitly calls Kani/Prusti "aspirational").
- **Full-state deterministic fingerprint over a backtest**: only NautilusTrader (`CanonicalReference`); LEAN comes closest with per-algorithm `ExpectedStatistics` + opt-out; the rest rely on golden values or reruns.
- **CI that actually runs the test suite**: Backtrader and HftBacktest do not.
- **Benchmarks**: only NautilusTrader (Criterion/iai/CodSpeed) and LEAN (algorithm benchmarks with PR comparison and re-run of failures).
- **Replay/golden acceptance corpora**: LEAN (903 algorithms with expected stats + `Data/` market data zips), Nautilus (`canonical_backtest_workloads`, `test_data/` with checksum manifest), Freqtrade (fixture `testdata/` + lookahead strategy corpus); Zipline has fixture dirs but no end-to-end golden backtest suite; Backtrader has 2 CSV files; vn.py and HftBacktest have none in-repo.
- **Risk-engine test depth**: Nautilus (`risk_engine.rs`, 209 cases) ≫ Freqtrade (liquidation/interest leverage tests) > LEAN (brokerage/fill tests, portfolio) > Zipline (finance module tests) > vn.py (offset conversion only) ≫ Backtrader (FakeCommInfo zeros), HftBacktest (none).

### Method / caveats
- Counts come from GitHub `git/trees/<branch>?recursive=1` fetched 2026-12-24 and saved to JSON; file counts are blob paths, not test-case counts unless stated. Test-function counts for freqtrade (806 in first 60 files), zipline (601 in 60/104 files), vn.py (201 all files), backtrader (82 all files) were obtained by regex `def test_` over raw file bodies.
- LEAN `Tests/` subdir counts are files, not NUnit cases; the real case count is higher because of `TestCaseSource`.
- Web search returned empty for all queries (search backend returned no results), so there is no C-grade issue/discussion evidence in this report; the only B-grade items are in-repo docs (Nautilus `docs/developer_guide/testing.md`, `test_datasets.md`, `BENCHMARKING.md`, `runtime_conformance.md`).
- Any claim marked D (e.g. "Travis free tier is gone", "DST seam enforcement", "how parametrized vn.py tests are") is a hypothesis, not verified here.

### Repo URLs
- https://github.com/nautechsystems/nautilus_trader
- https://github.com/QuantConnect/Lean
- https://github.com/mementum/backtrader
- https://github.com/freqtrade/freqtrade
- https://github.com/stefan-jansen/zipline-reloaded
- https://github.com/vnpy/vnpy
- https://github.com/nkaz001/hftbacktest
