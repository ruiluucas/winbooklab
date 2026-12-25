# Datasets & Benchmarks for Order-Book / Market-Microstructure Research

**Scope:** survey of datasets, simulators, and benchmarks relevant to a lab validating (a) LOB reconstruction/replay/execution vs (b) forecasting.
**Evidence levels:** **A** = primary source verified (official page/repo/paper fetched, license and spec seen) · **B** = primary source exists, some attributes inferred from a citing paper/repo · **C** = secondary citation only · **D** = unverified/not found.
**"not found"** marks absent attributes — nothing is invented.

---

## 0. Summary decision table

| Resource | Type | Market / Period | Access & License | Best for | Evidence |
|---|---|---|---|---|---|
| **LOBSTER** | Commercial reconstructed LOB (L2, level-0..10) | NASDAQ, 2012→present (per request) | Paid (LDC coins), academic portal; **no open license** (subscription ToS) | **Reconstruction/replay/execution** (message+book, ns) | A (lobsterdata.com, SPA bundle) |
| **FI-2010** | Preprocessed LOB benchmark | NASDAQ Nordic, 5 Finnish stocks, 10 days (2010) | Free, academic; **no explicit open license found** (paper asks citation) | **Forecasting only** (cannot replay — pre-normalized/labeled) | A (paper) / D (license) |
| **ABIDES** | Agent-based discrete-event simulator | Synthetic, NASDAQ-like (ITCH/OUCH) | **BSD-3-Clause** (GitHub) | **Replay/execution/synthetic** (agent sim, latency) | A |
| **ABIDES-Gym** | Gym wrapper over ABIDES | Synthetic | Code: not found as standalone repo; paper ACM | RL execution/market-making | B (paper + ACM DOI) |
| **LOBFrame** | Framework + NASDAQ L2 pipeline (15 stocks) | NASDAQ, 15 stocks | Code **CC BY-NC-ND 4.0**; data proprietary (not redistributed) | **Forecasting benchmark** + trading sim | A |
| **LOBCAST** | DL benchmark framework (15 models) | FI-2010 + LOBSTER (LOB-2021/22 withheld) | Code open (repo); data copyright-restricted | Forecasting robustness/generalization | A (paper arXiv 2308.01915) |
| **Kaggle Optiver RV** | Competition data (10-min realized vol) | US equities, 2021 | Kaggle ToS (competition rules); not a redistribution license | Forecasting (vol), no full book | A |
| **Kaggle Optiver Trading-at-the-Close** | Competition data (closing auction) | US equities, 2023 | Kaggle ToS | Auction/imbalance features, forecasting | A (page 200; details B) |
| **Kaggle Jane Street** | Competition data (anonymized features) | Unknown market, 2021 | Kaggle ToS | Forecasting only (no book) | B |
| **DeepLOB repo** | Code + FI-2010 | FI-2010 | Repo (no license file seen) | Forecasting baseline | A (repo) |
| **crypto-rl** | Recording/replay toolkit | Coinbase Pro, Bitfinex (crypto) | Repo, license not verified | **Replay/recording** | B |
| **Codex** | Commercial on-chain/L2 data | Crypto/DeFi | Commercial, ToS | Crypto L2 reconstruction | C |
| **BitMEX public API** | Live/delimited L2 snapshots + trades | Crypto perpetuals | API ToS | Synthetic/replay prototyping | A (endpoint live) |

---

## 1. Named resources (detailed)

### 1.1 LOBSTER — Limit Order Book System, The Efficient Reconstructor
- **URL:** https://lobsterdata.com/ (home); product/API pages via SPA routes `/book-sample`, `/student/dashboard`; developer package `pip install lobsterdata`.
- **License:** Commercial subscription / pay-per-use in "Lobster Data Coin (LDC)". Academic portals: student/institute/conference trial. **No open-source or CC license** — data governed by subscription ToS. Evidence: A (site text: *"Level-10 Data … 0.1 LDC/MB"*, *"Level 0 — 1 LDC/MB"*, *"nanosecond precision"*, *"reconstructed order book data"*).
- **Market / period:** NASDAQ equities (and Nasdaq-listed universe per request). Continuous coverage from 2012 onward (per vendor; exact start year not printed on the fetched page — **not found** as an explicit date string; commonly cited as 2012). Request window: max 31 days per request (site text).
- **Granularity:** Event-level (message file) and snapshot level-book; **nanosecond timestamps**.
- **Event types:** Message file contains order events: submission, cancellation, deletion, execution (visible book updates); documented types 1–4 (submit/cancel/delete/execute) + 5–7 for hidden/auction. Exact event-type codes are not printed on the fetched home page — **not found in fetched text**; they are specified in the LOBSTER data format spec (vendor doc).
- **Book availability:** **Level 0** (order-flow/message events, price+size deltas) and **Level 10** (10 price levels × bid/ask price+size per snapshot), plus replenishment/deletion detail.
- **Limitations:** Paid & access-gated; reconstructed (not raw exchange feed); NASDAQ-centric; sample datasets gated behind book purchase/attendance; no open license → cannot be redistributed in a public benchmark.
- **Lab suitability:** **Best-in-class for reconstruction/replay/execution validation** (millisecond-to-nanosecond book state, message vs snapshot cross-check; reconstruct level-k book from message stream and compare to vendor level-k snapshot = a natural reconstruction test). Poor as a *public* forecasting benchmark (cost/lock-in).
- **Published results:** LOBSTER is a data vendor, not a model; typical published result is the **reconstruction accuracy** claim (vendor states nanosecond, event-by-event accurate reconstruction). Quantitative published error metrics: **not found**.

### 1.2 FI-2010
- **URL:** Originating paper: Ntakaris et al., *"Benchmark dataset for mid-price forecasting of limit order book data with machine learning methods"*, Journal of Forecasting, 2018, DOI 10.1002/for.2543. Data commonly mirrored by academic hosts; the canonical download page: **not found** as a stable vendor URL in this session (repos point to "their paper"). French/European mirrors exist. Evidence: A (paper metadata via OpenAlex/DOI), D (canonical host URL).
- **License:** Academic/citation-based. **Explicit SPDX/open license: not found.** Repos (e.g., DeepLOB) redistribute the processed arrays; original authors ask for citation.
- **Market / period:** 5 Finnish companies listed on **NASDAQ Nordic**, 10 trading days, 2010 (per paper). ~4M events sampled every 10 events → ~395K records (Briola 2024, arXiv 2403.09267, states this).
- **Granularity:** 10 price levels bid/ask, 40 features per snapshot (10×price+10×size ×2 sides), normalized, labeled (~K horizons).
- **Event types:** **None retained** — aggregated snapshots only.
- **Book availability:** Level-10 normalized snapshots, **not** raw messages.
- **Limitations:** Preprocessed/normalized/labeled → **original LOB cannot be backtracked** (Briola 2024); small (10 days, 5 stocks); overfitting benchmark, simulation-to-reality gap.
- **Lab suitability:** **Forecasting-only** baseline. **Unusable for reconstruction/replay** (no raw messages, normalization is lossy, labels baked in).
- **Published results:** Widely reported F1/accuracy for DeepLOB etc.; TLOB (arXiv 2502.15757) reports exceeding SoTA by **+3.7 F1 on average across 4 horizons**; Prata et al. (arXiv 2308.01915) report large performance drops when models trained on FI-2010 are tested on unseen LOBSTER data (generalization failure). Exact per-model FI-2010 F1 table is in those papers — quote from source, not repeated here.

### 1.3 ABIDES — Agent-Based Interactive Discrete Event Simulation
- **URL:** https://github.com/abides-sim/abides · paper arXiv 1904.12066 · ACM DOI 10.1145/3384441.3395986 · wiki `.../abides/wiki`.
- **License:** **BSD 3-Clause** (verified `LICENSE.txt`, Copyright Georgia Tech Research Corp, 2019). Evidence: A.
- **Market / period:** **Synthetic** (no historical market). Can gate historical data; exchange modeled on NASDAQ ITCH/OUCH protocols. Nanosecond resolution (Pandas Timestamp ns).
- **Granularity:** Discrete-event, nanosecond; ticks of messages between agents and exchange. Tens of thousands of agents.
- **Event types:** Limit order, cancel, market order (simulated as aggressive limit), query spread/depth, last trade, market open/close; messages modeled on ITCH/OUCH.
- **Book availability:** ExchangeAgent maintains LOB; full order stream or book snapshots logged at requested frequency.
- **Limitations:** Synthetic ground truth (no real microstructure unless real data injected); not a validator of *real* reconstruction accuracy; literature notes simulation-to-reality gap. Exchange does not implement opening cross auction (paper text).
- **Lab suitability:** **Excellent for replay/execution/RL simulation** (latency, agent-level ground truth, message protocols). For **forecasting**, synthetic data must be replaced/augmented with real LOB.
- **Published results:** Paper validates with sample scenarios and a market-impact model; the ABIDES-gym paper (arXiv 2110.14771, ACM DOI 10.1145/3490354.3494433, J.P. Morgan AI Research) wraps ABIDES into Gym. Quantitative reconstruction error: **not found**.

### 1.4 ABIDES-Gym
- **URL:** Paper arXiv 2110.14771 · ACM 10.1145/3490354.3494433. Standalone repo: **not found** (a fork `pdalcap/abides-gym-modified` exists; official `abides-sim/abides-gym` returned 404). Evidence: B.
- **License:** Paper ACM; code license **not found** (repo absent).
- **Market / period:** Synthetic (ABIDES).
- **Granularity / events / book:** Inherits ABIDES (ns discrete-event, LOB, ITCH/OUCH messages).
- **Limitations:** License & maintenance unclear → caution for redistribution.
- **Lab suitability:** RL execution/market-making in simulation.
- **Published results:** Framework paper (J.P. Morgan); exact benchmark numbers **not found** in fetched abstract.

### 1.5 LOBFrame (Deep Limit Order Book Forecasting)
- **URL:** https://github.com/FinancialComputingUCL/LOBFrame · paper arXiv 2403.09267 (OpenAlex DOI 10.48550/arxiv.2403.09267); HLOB companion arXiv 2405.18938. Evidence: A.
- **License:** Code **CC BY-NC-ND 4.0** (verified README/LICENSE, Copyright 2026 Briola, Bartolucci, Aste). Non-commercial, no derivatives. Data: **not redistributed** (proprietary NASDAQ L2).
- **Market / period:** 15 NASDAQ stocks; period: per paper (proprietary LOBSTER-style L2).
- **Granularity:** L2 snapshots (levels), event-flow features.
- **Event types:** Derived from raw LOB (messages available upstream from LOBSTER).
- **Book availability:** L2 (10 levels) processed via `LOBFrame` pipeline.
- **Limitations:** Data is proprietary → no public replication; CC BY-NC-ND blocks derivative redistribution; NASDAQ only.
- **Lab suitability:** **Forecasting benchmark + trading simulation** (pipeline includes trading simulation); not a raw reconstruction validator.
- **Published results:** DeepLOB/SoTA evaluation on 15 NASDAQ stocks; paper reports forecasting power does **not** necessarily correspond to actionable trading signals; exact precision table in paper (not repeated here).

### 1.6 LOBCAST benchmark study
- **URL:** Prata et al., arXiv 2308.01915 ("LOB-Based Deep Learning Models for Stock Price Trend Prediction: A Benchmark Study"), DOI 10.48550/arXiv.2308.01915. Evidence: A.
- **License:** Paper CC BY 4.0; code open (repo); **LOB-2021/LOB-2022 datasets cannot be released for copyright reasons** (paper states this explicitly).
- **Market / period:** FI-2010 (Nordic) + LOBSTER (NASDAQ, unseen), 15 DL models, ~K horizons.
- **Granularity / events / book:** FI-2010 snapshots; LOBSTER L2.
- **Limitations:** Data non-shareable; benchmark is forecasting-only.
- **Lab suitability:** **Forecasting generalization benchmark** (train FI-2010 → test unseen LOBSTER). Not reconstruction.
- **Published results:** "All models exhibit a significant performance drop when exposed to new data"; models trained on FI-2010 overfit. Confirms simulation-to-reality gap.

### 1.7 Kaggle datasets
- **Optiver Realized Volatility Prediction** — https://www.kaggle.com/competitions/optiver-realized-volatility-prediction (overview verified 200). License: **Kaggle competition rules/ToS** (not an open redistribution license). Market: ~hundreds of US stocks, 2021, book + trade data at 10-second intervals, 10-min volatility target. Granularity: `book_*` (bid/ask price+size), `trade_*`. Event types: L1 book snapshots + trades. Book: L1. **No full-depth book; no raw messages.** Limitation: competition ToS, used for ML not reconstruction. Suitability: **forecasting/volatility**. Published results: public leaderboard RMSPE; exact 1st-place score **not quoted here** (retrieve from Kaggle). Evidence: A (page), B (schema).
- **Optiver Trading at the Close** — https://www.kaggle.com/competitions/optiver-trading-at-the-close (200). License: Kaggle ToS. Market: US equities closing auction, 2023, L1 auction/imbalance features. Book: L1/auction-derived. Suitability: **auction/imbalance forecasting**. Evidence: A (page 200; schema B).
- **Jane Street Market Prediction** — https://www.kaggle.com/competitions/jane-street-market-prediction (200). License: Kaggle ToS. Anonymized features (no public order book). Limitations: no book, no market identity. Suitability: forecasting only. Evidence: B.
- **Kaggle LOB datasets** (e.g., Binance LOB datasets cited by TLOB) — specific slugs checked (`moritzm00/limit-order-book-binance`, `tomasmantero/bitcoin-limit-order-book`, `leonardoberti/tlob`) returned **404** on their dataset pages in this session. TLOB README says a **BTC dataset auto-downloads from Kaggle** and FI-2010 is unzipped. Exact Kaggle slug: **not found** (must be looked up from TLOB config). Evidence: C/D.

### 1.8 Crypto datasets / replay toolkits
- **crypto-rl** — https://github.com/sadighian/crypto-rl (200). Records full LOB + trade ticks from **Coinbase Pro** and **Bitfinex** into Arctic/Mongo Tickstore; replays historical data. License: repo present, **SPDX not verified**. Limitations: crypto only, recording-tool not a labeled benchmark. Suitability: **replay/recording** (good for reconstruction/replay infrastructure tests). Evidence: B.
- **BitMEX public API** — https://www.bitmex.com/app/trade/XBTUSD (200). Live/delimited L2 snapshots + trades; API ToS. Granularity: perpetual futures L2; no redistribution guarantee. Suitability: **synthetic/replay prototyping**, not archival research. Evidence: A (endpoint), B (terms).
- **Codex** — https://codex.io (200, JS app). Commercial on-chain/crypto data; license: commercial ToS (**not found** in fetched content). Suitability: crypto L2 reconstruction. Evidence: C.

---

## 2. Benchmarks by task

### 2.1 Reconstruction / replay
| Need | Recommended | Why |
|---|---|---|
| **Ground-truth book reconstruction from message stream** | **LOBSTER** (message file vs level-10 snapshot) | Two views of same events; ns; vendor-reconstructed. Test: replay messages, compare implied book to LOBSTER snapshot. |
| **Cross-exchange / open feed replay** | **crypto-rl** (Coinbase/Bitfinex) or BitMEX API | Open access; record→replay loop. |
| **Synthetic ground truth with known dynamics** | **ABIDES** (BSD-3) | Agent-level message log; exact LOB state; latency controls. |
| **Public open benchmark** | **not found** | No widely accepted *open*-licensed real L2 message-level dataset with both messages and book snapshots. LOBSTER is paywalled; FI-2010 is lossy. |

### 2.2 Execution
| Need | Recommended | Why |
|---|---|---|
| **Optimal execution / market impact simulation** | **ABIDES** (+ABIDES-Gym) | Latency, agent population, message protocol, LOB logging; paper demonstrates impact model. |
| **Real-data execution validation** | **LOBSTER** message/level data | Real NASDAQ microstructure; execute against historical book for replay backtests (still a reconstruction, not true exchange state). |
| **Open execution benchmark** | **not found** as a labeled public benchmark | Execution is usually simulated inside a framework (LOBFrame trading sim, ABIDES, LOBCAST backtester). |

### 2.3 Forecasting
| Need | Recommended | Why |
|---|---|---|
| **Canonical small benchmark** | **FI-2010** | Standard for LOB mid-price classification; many published baselines (DeepLOB, TLOB, HLOB). |
| **Robustness/generalization benchmark** | **LOBCAST** (FI-2010→LOBSTER) | Shows overfitting; open framework. |
| **Large-scale NASDAQ benchmark** | **LOBFrame** (15 NASDAQ stocks) | Pipeline + DeepLOB baselines; trading simulation. |
| **Off-the-shelf competition data** | **Kaggle Optiver** (RV, Closing Auction) | Free access; but L1 only and Kaggle ToS. |
| **Open full-depth public LOB benchmark** | **not found** | Full-depth, open-licensed, real L2 message+book dataset: no canonical public entry located in this survey. |

---

## 3. Published results (only with exact source)
- **TLOB** (arXiv 2502.15757): on FI-2010, exceeds SoTA by **avg +3.7 F1** over 4 horizons; on Tesla/Intel **+1.3 / +7.7 F1**; BTC **+1.1 F1**; reports **−6.68 F1** decline over time (market efficiency). Source: abstract/full text.
- **LOBCAST benchmark** (arXiv 2308.01915): all 15 models show significant performance drop on unseen LOBSTER data; models trained on FI-2010 overfit.
- **Briola et al. 2024** (arXiv 2403.09267): 15 NASDAQ stocks; deep forecasting power ≠ actionable trading signals; FI-2010 stated as 10 days, 5 Finnish stocks, ~4M events sampled every 10 → ~395K; FI-2010 preprocessed so original LOB cannot be backtracked.
- **HLOB** (arXiv 2405.18938): 3 datasets × 15 NASDAQ stocks; beats 9 SoTA DL alternatives on some scenarios; exact scores in paper.
- **ABIDES** (arXiv 1904.12066): ns-resolution discrete-event LOB sim; ITCH/OUCH message model; market-impact experiment. **No reconstruction error figure published.**
- **AML execution literature** (e.g., "Optimal Execution: A Review", DOI 10.1080/1350486x.2022.2161588; "Double Deep Q-Learning for Optimal Execution", DOI 10.1080/1350486x.2022.2077783): execution benchmarks are predominantly *synthetic/ABIDES* or proprietary; **public real-data execution benchmark: not found**.

---

## 4. Gaps & cautions for the lab
- **No open-licensed, real, message-level L2 dataset with cross-checkable book snapshots** was found. LOBSTER fits reconstruction best but is paid and non-redistributable; FI-2010 fits forecasting but is lossy (no replay).
- **License hygiene:** most real LOB data (LOBSTER, Kaggle competitions, LOBFrame/LOBCAST NASDAQ data) is **not open-source**; only ABIDES (BSD-3) and LOBFrame code (CC BY-NC-ND) have explicit licenses. Treat vendor/Kaggle ToS as binding.
- **Reconstruction vs forecasting split:** reconstruction/replay/execution → **LOBSTER (real, paid) + ABIDES (synthetic, open)**. Forecasting → **FI-2010 + LOBCAST/LOBFrame benchmark** (+ Kaggle for ML).
- **Evidence caveat:** FI-2010 canonical host URL, LOBSTER exact license text and event-type code list, Kaggle BTC-LOB dataset slug, and Codex terms were **not found** in fetched sources; verify directly before relying on them.
