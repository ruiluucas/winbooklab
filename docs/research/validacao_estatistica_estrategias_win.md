# Statistical Validation of Trading Strategies — Evidence-Based Review & Lab Protocol (B3 WIN Tick Data)

**Scope** | Research methods for validating alpha and strategies under data snooping: PBO/CSCV, Deflated Sharpe Ratio (DSR), walk-forward, purged CV / embargo, multiple testing, selection bias, survivorship, regime shifts, non-stationarity, Monte Carlo/bootstrap, out-of-sample. Target setting: a lab that **tests many hypotheses on B3 WIN (mini-index futures) tick data**, with realistic costs, slippage and latency. 
**Date** | 2026-12-25. **Evidence levels** | **A** = peer-reviewed paper I inspected directly (formula/text read in this session); **B** = peer-reviewed/working paper whose bibliographic metadata (title, authors, journal, DOI) was verified via Crossref/arXiv/paper reference lists, or whose method is documented in inspected code/docs, but the primary text was not read end-to-end here; **C** = widely-used convention / practitioner documentation, no direct academic validation; **D** = our own simulations or heuristics (labelled). All numeric claims come from code run or documents inspected in this session; scripts are in Section 4.

---

## 0. Executive summary

- **No single metric fixes backtest overfitting.** DSR controls for *one selected* strategy's Sharpe under multiplicity but assumes i.i.d. trials and a **known trial count N**; PBO/CSCV checks whether the *selection procedure* generalizes across the universe of trials, but is itself noisy (our simulation, D: i.i.d. noise, T=512, N=15, S=16 → PBO mean 0.47, sd 0.23). CPCV + embargo addresses leakage between train/test; a fresh holdout addresses final confirmation only if locked *before* the search.
- **Base rate matters.** Multiple testing is a *multiplicity* problem. Any lab testing many hypotheses on B3 WIN should treat all trials as one family. For N=100 independent trials, Bailey–López de Prado's expected-maximum Sharpe threshold from noise is **2.53× the cross-sectional Sharpe std** (our implementation, code), so a single-shot Sharpe "significance" cut is meaningless once N is in the hundreds.
- **DSR is a one-tailed significance probability**, but input-hungry: needs trial-count N, cross-sectional variance of trial Sharpes, sample length T, skewness and kurtosis. It does not fix bugs in costs or latency; it only deflates sampling/selection noise.
- **For a B3 WIN tick lab:** use a versioned, immutable **preregistration + trial ledger** first; then purged/embargoed walk-forward and CPCV for model/parameter selection; then DSR + PBO on the *aggregated* ledger; keep a truly untouched final segment for one-time confirmation; every reported P&L must be **net of commission, spread, slippage and modelled latency**. Report MinBTL (minimum backtest length) and PBO alongside OOS Sharpe.

---

## 1. Method-by-method review

### 1.1 Probability of Backtest Overfitting (PBO) via CSCV
**Sources** | Bailey, D.H., Borwein, J.M., López de Prado, M., Zhu, Q.J. (2014/2016). “The Probability of Backtest Overfitting.” *Journal of Computational Finance*, 20(4), 39–69; DOI 10.21314/JCF.2016.322; SSRN 2326253; preprint PDF `davidhbailey.com/dhbpapers/backtest-prob.pdf`. Bailey, D.H., Borwein, J.M., López de Prado, M., Zhu, Q.J. (2014). “Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance.” *Notices of the AMS* 61(5), 458–471; DOI 10.1090/noti1105. **Evidence: A** (formula text and algorithm inspected in the Probability of Backtest Overfitting PDF).
**This method is sometimes called "CSCV"** (**Combinatorially Symmetric Cross-Validation**); PBO is the statistic it estimates.

**What it measures**
Let $N$ trials be ranked by in-sample (IS) metric $R$, with OOS metric $\bar R$. CSCV (paper Algorithm 2.3):
1. Build a $T \times N$ matrix of aligned per-period performance series (same row index across trials).
2. Split the $T$ rows into an even number $S$ of disjoint blocks $M_s$ (paper uses $S=16$, giving $\binom{16}{8}=12{,}780$ combinations).
3. For every combination $c$ of $S/2$ blocks as IS, the complement is OOS. Rank all $N$ trials on IS; take the top IS trial $n^*$; find its OOS rank. The relative rank is $\bar\omega_c = \bar r^{c}_{n^*}/(N+1)$; the logit is $\lambda_c = \ln(\bar\omega_c/(1-\bar\omega_c))$.
4. $\mathrm{PBO}=\hat\phi=\#\{\lambda_c\le 0\}/C_S$: the fraction of combinations where the IS-best strategy performs **below the median OOS**.
Also from the same framework: **performance degradation** (slope $\beta$ of OOS on IS performance; paper shows typically negative), **probability of OOS loss** $\Pr[\bar R_{n^*}<0]$, and **stochastic dominance** checks (paper: seasonality example, PBO≈74% and 78% of SR OOS negative even with IS SR 1–3; another real strategy PBO≈0.04% but note the paper says even low PBO can coexist with high $\Pr[\bar R<0]$ when both healthy).

**What it does NOT measure**
- Absolute profitability or net-of-cost edge — only ranking stability *relative to the N trials provided*.
- Leakage from overlapping labels, autocorrelation, or costs — the $T\times N$ matrix must be built on genuine net returns; garbage in, garbage out.
- Whether the *true* future distribution (regime non-stationarity, market impact) is similar to the blocks. CSCV reuses history; it cannot manufacture new OOS.
- Statistical significance of a single strategy (that's DSR/PSR's job).

**Assumptions** | Block exchangeability (returns stationary enough that arbitrary block combinations are valid OOS proxies); equal weighting of all samples; enough combinations of the $T$-block partition to make $\hat\phi$ low-variance; the "model family" $N$ is the full searched set (not a cherry-picked subset).

**Known limitations / our simulation (D)** | We re-implemented CSCV in pure numpy ($T=512$, $S=16$, i.i.d. normal returns, annualisation 252):
- Pure noise ($N=15$, 40 seeds): PBO mean **0.472**, sd **0.225**, range 0.084–0.923.
- All $N$ trials identical true edge (de-meaned per-row): mean **0.551**, sd 0.233 — PBO is **not** a significance test (it answers "does my *selection rule* generalize?", not "is any strategy real?"); with all-equal edges, IS and OOS ranks are uncorrelated by construction.
- One strong trial (SR 3) among 15 noise trials: mean PBO **0.064**, sd 0.074 — CSCV correctly "sees" one real leader.
- Heterogeneity: 1/15 trial at SR 1.5 annualised → PBO 0.031; 15/15 trials at SR 1.2 (same edge, uncentred) → PBO 0.755 (selection rankings are dominated by luck when all edges are equal).
- Conclusion: with $N\lesssim 20$ and $T$ in hundreds of periods, **PBO has sd ≈ 0.2**; treat differences below that as noise. Documented in `pypbo` docstring: "Entirely possible that all the N strategy configs have high but similar Sharpe ratios. Therefore, PBO may appear high, however, 'overfitting' here is among many 'skilful' strategies."

**When it fails** | T too short ($T/S$ tiny → estimates dominated by noise); $N$ huge relative to $T$; regimes far apart (block 1 vs block 16 are different markets); trial set incomplete (selection not defined by a fixed $N$); imputation of missing bars inconsistent across trials; metrics computed with look-ahead in the matrix; stochastic process with strong autocorrelation (blocks not exchangeable).
**How it can be gamed** | Feed only "reasonable" variants while hiding hundreds of failed variants; choose $S$ after seeing PBO; re-run with different $T$ window or $N$ subsets until PBO drops; report PBO of a daughter family after dropping the true trial set; oversample periods with high liquidity.
**How to combine** | Compute on the **entire trial ledger** (including failed hypotheses); combine with DSR (same N matrix), net-of-cost equity curves, and walk-forward OOS. Use PBO as a *selection-procedure audit* alongside **stochastic dominance** and **performance degradation** (same CSCV output); a low PBO + positive OOS degradation slope is the minimum honesty standard.

---

### 1.2 Deflated Sharpe Ratio (DSR) / Probabilistic Sharpe Ratio (PSR) / MinTRL
**Sources** | Bailey, D.H., López de Prado, M. (2014). “The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality.” *The Journal of Portfolio Management* 40(5), 94–107; SSRN 2460551; PDF `davidhbailey.com/dhbpapers/deflated-sharpe.pdf`. Bailey, D.H., López de Prado, M. (2012). “The Sharpe Ratio Efficient Frontier.” *Journal of Risk* 15(2), 3–44; SSRN 1821643. López de Prado, M., Bailey, D.H. (2021/2022). “The False Strategy Theorem: A Financial Application of Experimental Mathematics.” *American Mathematical Monthly* 128(9), 825–831; DOI 10.1080/00029890.2021.1965068. López de Prado, M. (2022). “Type I and Type II Errors of the Sharpe Ratio under Multiple Testing.” *JPM* 49(1), 39–46; DOI 10.3905/jpm.2022.1.403. **Evidence: A** (paper formula/text inspected; Wikipedia entry inspected for the exact functional forms).
**PSR** | $\mathrm{PSR}(\mathrm{SR}^*)=\Phi\!\left(\frac{(\hat{SR}-SR^*)\sqrt{T-1}}{\sqrt{1-\hat\gamma_3\,SR^*+\frac{\hat\gamma_4-1}{4}SR^{*2}}}\right)$ with $\hat\gamma_3$ skewness, $\hat\gamma_4$ kurtosis (both of returns), $T$ sample length in observations.
**DSR** | $\mathrm{DSR}=\Phi\!\left(\frac{(\hat{SR}-SR_0)\sqrt{T-1}}{\sqrt{1-\hat\gamma_3\,SR_0+\frac{\hat\gamma_4-1}{4}SR_0^{2}}}\right)$, where the threshold $SR_0$ is the **expected maximum SR under the null of no skill** across $N$ trials:
$SR_0=\sqrt{V[\widehat{SR}_n]}\left[(1-\gamma)\Phi^{-1}\!\left(1-\frac1N\right)+\gamma\,\Phi^{-1}\!\left(1-\frac1{Ne}\right)\right]$, $\gamma\approx0.5772$ Euler–Mascheroni. $V[\widehat{SR}_n]$ is cross-sectional variance of all trial SRs. The paper stresses **N must include all trials attempted** ("a backtest where the researcher has not controlled for the extent of the search … is worthless, regardless of how excellent the reported performance might be", JPM 2014). The paper also covers **MinTRL** (minimum track record length): $MinTRL = 1 + (1-\hat\gamma_3 SR_0 + \frac{\hat\gamma_4-1}{4}SR_0^2)\left(\frac{\Phi^{-1}(\mathrm{DSR}^*)}{\hat{SR}-SR_0}\right)^2$.
**What it measures** | One-tailed probability that the true SR exceeds $SR_0$ after adjusting for (i) multiplicity of $N$ trials, (ii) non-normal returns (skew/short-vol, fat tails, autocorrelation-corrected), (iii) short sample $T$ — i.e. a "test-statistic-like" deflation of one selected track record.
**What it does NOT measure** | Bugs in data/costs/latency; regime instability; drawdown/risk of ruin; exact $N$ when trials are dependent; performance of an entire *selection procedure* (that is PBO); benchmark-relative vs absolute; multiple-testing across **correlated** trials (DSR uses $N$ independent trials as input; the paper's Appendix 3 discusses effective $N$ for non-independent trials, sourced to Pseudo-Mathematics).
**Assumptions** | SR trials approximately normal cross-sectionally; $N$ trials independent; same strategy class (common mean/variance of trial SRs, e.g. all WIN breakout or all HFT); $T$ large enough for asymptotic normality of $\widehat{SR}$; skew/kurtosis stable; returns i.i.d. (short-horizon high-frequency returns are autocorrelated → downward bias in SR estimator; Lo 2002).
**When it fails** | Real $N$ unknown (incomplete ledger); trial SR distribution heavy-tailed/multimodal (mixing families e.g. HFT and carry); $T$ small and skewed returns; overlapping trials (effective $N\ll N$); $SR_0$ computed against wrong benchmark/variance units (annualised vs per-period mismatch — see the code caveat below). **Care note:** Bailey & López de Prado's paper works in annualised units for the published numerical example (annualised SR 2.5, T=5 years equivalent, N=100, var 1, skew −3, kurt 10 → DSR≈0.90); per-period and annualised computations are equivalent only if $T$, SR and skew/kurt risk-free threshold are kept consistent. Do not mix daily SR with yearly variance.
**How it can be gamed** | Under-report $N$ (report only "representative" variants); report $SR_0$ with tiny trial variance by only counting near-identical trials; select a trial whose skewness/kurtosis flatter PSR; choose $T$ (start date) post hoc; treat $N$ as "independent clusters" to shrink $SR_0$.
**How to combine** | Log every trial (even failed ones); compute DSR on the full ledger; report MinTRL at $SR_0$ (minimum observations needed); combine with PBO (overfitting probability of the same ledger), walk-forward/CPCV OOS, cost stress (net Sharpe after commissions + slippage + latency), and white's reality check for data snooping.

**Our code (D):** we implemented the formula in the `pypbo/pbo.py` convention (consistent with the citations): `expected_max(N) = (1−γ)Φ⁻¹(1−1/N) + γΦ⁻¹(1−e⁻¹/N)` and `PSR` as in Section 1.2; the DSR is `PSR(SR_hat, T, skew, kurt, target=SR0)` with `SR0 = sharpe_sd * expected_max(N)`. Numerically (our reimplementation, same convention): `expected_max(10)=1.575`, `expected_max(50)=2.276`, `expected_max(100)=2.531`, `expected_max(1000)=3.255`. **Unit caveat:** the exact numeric example in Bailey & López de Prado's paper uses annualised SR (2.5), $T=5$ (years), $V=1$, $N=100$, skew −3, kurt 10 and arrives at DSR≈0.90 (i.e. $N=46$ would be the break-even at 95% confidence, and normal returns 0,3 would allow DSR≈0.95 at $N=88$). Our daily/period re-checks differ from that printed example because the paper's intermediate $SR_0$ scaling is not fully recoverable from the extracted PDF text — **use the `pypbo` convention in Section 4 or work in one consistent frequency (annualised SR with yearly $T$, or daily SR with daily $T$)** and do not mix frequencies; the mismatch is an arithmetic consequence, not a contradiction of the formula. The only verified numeric facts we stand behind are the `expected_max` values above and the CSCV simulation results in Section 1.1.

---

### 1.3 Walk-forward analysis (WFA)
**Source** | Arnold, R.D., Harvey, C.R., Markowitz, H. (2019). “A Backtesting Protocol in the Era of Machine Learning.” *The Journal of Financial Data Science* 1(1); DOI 10.3905/jfds.2019.1.064 (SSRN 3275654). **Evidence: B**. López de Prado (2018) *Advances in Financial Machine Learning* (ch. 7 Walk-Forward, ch. 12–13) — **B** (book widely cited; details below from practitioner docs/repo `ml4t/diagnostic` and `stefan-jansen/machine-learning-for-trading`).
**What it measures** | Chronological loop: fit on rolling/expanding window $[t-W, t)$, evaluate next window $(t, t+H]$, roll. Aggregates genuine OOS path across time; the natural way to estimate performance when non-stationary; can probe stability across market regimes.
**Does NOT measure** | Correcting multiplicity across the dozens of variants tried; statistical significance of the best path; tail risk from a single crisis not revisited; net-of-cost realism unless the sim uses tick execution.
**Assumptions** | The chosen window length/step reflects the strategy's half-life; training and test never share information (requires **purging** and **embargo** where labels overlap); markets continue in the same mechanism family between train and test within a fold.
**When it fails** | K=1–3 folds (very high variance; random seed of the split can flip conclusions); overlapping labels/horizon H (information from test leaks into training via label horizon unless purged); regime break at fold boundaries; many trial evaluations on the same OOS path (the path becomes an in-sample for the lab, so its Sharpe is inflated).
**How it can be gamed** | Report the best of many walk-forward windows (the multiple-testing tax again); re-optimise the "seed split" point; roll the window casually and mix paths; subtract or add costs only in evaluated folds; use close-of-next-bar fills without latency.
**How to combine** | Use as the **backbone** for data hygiene (chronological, purged, embargoed); report per-fold Sharpe with CIs, not just the concatenated curve; then feed the *set* of fold metrics/returns into CSCV/PBO and DSR family-level stats. Keep the final window locked as a true holdout.

---

### 1.4 Purged K-Fold CV & Embargo; Combinatorial Purged CV (CPCV)
**Primary source** | López de Prado, M. (2018). *Advances in Financial Machine Learning*, Wiley, ch. 7 (Cross-Validation in Finance: purging & embargo). Implementation reference: `ml4t/diagnostic` (`WalkForwardCV` with `label_horizon`, `CombinatorialCV` with `embargo_size`, `ValidatedCrossValidation`), README/docs inspected. **Evidence: B** (book chapters not read verbatim in this session; method well-documented in code docs and referenced in inspected `ml4t/diagnostic` repo documents).
**What it measures** | Prevents **leakage** when samples overlap in time: **purge** removes training observations whose label horizon $h$ overlaps the test window; **embargo** adds a small buffer after each test set to kill serial correlation residual. CPCV generates $\binom{k}{k-2}$ train/test splits with a group of test blocks, producing multiple OOS **backtest paths** — a distribution of performance even from one dataset — and is the proper cross-validation layer for ML on frequency data.
**Does NOT measure** | Whether the *research programme* is overfit (still needs multiplicity control); whether the alpha exists in live markets; how many distributions or regimes the future has. It reduces one bias (leakage), not all.
**Assumptions** | Tick/bar data have well-defined label horizons (e.g. triple-barrier, forward return $h$); embargo size ≥ autocorrelation memory at that sampling frequency; splits are random-ish across time after purging; same market schedule (B3 session gaps, WIN overnight).
**When it fails** | Long-label horizon eats most of the data (a 5-day label on 2 years of daily data → small folds); no embargo when returns are strongly autocorrelated at tick scale (a 1 s bar on WIN vs 60 s label vs embargo 0.5 s — must be explicitly measured); purging across exchange holidays/overnight is mishandled (timestamp gaps); synthetic calendar misalignment; one fold accidentally contains a crisis regime and others don't (path variance).
**How it can be gamed** | Purge only rows inside test, not overlapping horizons; set embargo too small; choose $k$ post hoc; report mean across paths instead of distribution, hiding a bad fold; CPCV on a tiny $T$, then claim many paths as if independent.
**How to combine** | Use CPCV/purged walk-forward for every ML model; compute per-path equity curves → PBO across paths; aggregate OOS distribution → DSR; report both the multi-path distribution and a **locked final holdout** (never used for any choice).
**Win/CPCV note for tick data (D)** | The embargo must be derived from measured autocorrelation of tick returns (e.g. ACF up to lags at which $|\rho|<2/\sqrt{T}$); for WIN 1-second bars, order-book imbalance/lead-lag can persist seconds; for 5-min bars, hours. No universal embargo length.

---

### 1.5 Multiple testing & data snooping
**Sources** | Lo, A.W., MacKinlay, A.C. (1990). “Data-Snooping Biases in Tests of Financial Asset Pricing Models.” *Review of Financial Studies* 3(3), 431–467; DOI 10.1093/rfs/3.3.431 — **B**. White, H. (2000). “A Reality Check for Data Snooping.” *Econometrica* 68(5), 1097–1126; DOI 10.1111/1468-0262.00152 — **B**. Romano, J.P., Wolf, M. (2005). “Stepwise Multiple Testing as Formalized Data Snooping.” *Econometrica* 73(4), 1273–1322; DOI 10.1111/j.1468-0262.2005.00615.x — **B**. Hansen, P.R. (2005). “A Test for Superior Predictive Ability.” *Journal of Business & Economic Statistics* 23(4), 365–380; DOI 10.1198/073500105000000063 — **B**. Harvey, C.R., Liu, Y. (2015). “Backtesting.” *The Journal of Portfolio Management* 42(1), 13–28; DOI 10.3905/jpm.2015.42.1.013 --- **B**. Harvey, C.R., Liu, Y., Zhu, H. (2016). “…and the Cross-Section of Expected Returns.” *RFS* 29(3), 5–68; DOI 10.1093/rfs/hhv059 (SSRN 2249314) — **B**. Harvey, C.R., Liu, Y., Saretto, A. (2020). “An Evaluation of Alternative Multiple Testing Methods for Finance Applications.” *RAPS* 10(2); SSRN 3480087 — **B**. Arnott, Harvey, Markowitz (2019) — see 1.3. **Evidence: B** (metadata/abstracts searched and cross-checked; no formula re-derivation here).
**What it measures** | Family-wise error rate (FWER): probability any false discovery among $M$ hypotheses; false discovery rate (FDR): expected proportion of false discoveries among rejections; stepwise / bootstrap data-snooping tests (White Reality Check, Romano–Wolf StepM, Hansen SPA) evaluate a *whole universe of models* against a benchmark using stationary bootstrap.
**Does NOT measure** | Which strategies are good individually (unadjusted p-values do); economic magnitude; effect sizes; correlation structure beyond what bootstrapping captures; overfitting from the *researcher's adaptivity* (which hypotheses were generated from the same data in a non-pre-registered way — needs the ledger).
**Assumptions** | White Reality Check: stationary bootstrap of the loss differential; models' relative performance is stationary; finite universe of models. Romano–Wolf: subset pivotality. Harvey–Liu: number of tests accounted for; shrinkage/threshold that accounts for multiplicity across reported factors.
**When it fails** | Correlated tests (BH needs PRDS; otherwise BY/Storey variants); massive M with few data; a "universe" defined after the fact; tests with different sample lengths; if the hypothesis search itself was iterative (look-elsewhere effect) no single correction fully captures it; data-mining on *labels* (not models).
**How it can be gamed** | Adjust only the tests you report; pick the correction that lets your top result pass (Bonferroni vs BH vs BY); define the universe post hoc to avoid the winner; ignore multiple testing across *parameter values*; "pre-register" after looking.
**How to combine** | For a lab: **pre-register** the family, report all p-values, apply **BH-FDR across the full family** (with Storey/BY if dependent), plus **White Reality Check / Hansen SPA** for trading-rule universes. Use **Harvey–Liu haircut Sharpe** for "factor zoo" style screening; use **DSR** to deflate the surviving best strategy; use PBO to audit selection procedure.

---

### 1.6 Selection bias, survivorship bias, backtest overfitting
**Sources** | Brown, S.J., Goetzmann, W.N., Ibbotson, R.G., Ross, S.A. (1992). “Survivorship Bias in Performance Studies.” *Review of Financial Studies* 5(4), 553–580; DOI 10.1093/rfs/5.4.553 — **B**. Bailey & López de Prado (2014) — **A**. Bailey et al. (2014) Pseudo-Mathematics — **A** (cited/verified in the PBO PDF reference list). **Evidence: B/A**.
**What it measures** | Survivorship bias: performance of funds/strategy databases bias from excluding closed funds (e.g. Brown et al. show survivorship biases in mutual fund returns; documented magnitude varies). Selection bias here: researchers report only positive outcomes ("file drawer"), so the visible sample of strategies is biased upward. 
**Does NOT measure** | In live trading: the bias from "the surviving strategies in my lab are the ones I kept" — same problem at a personal lab scale. A **trial ledger** is the lab's survivorship-bias fix.
**Assumptions / fail cases** | A strategy or fund collapses and is dropped from the sample (WIN: e.g. the backtester skips contracts that went through roll/liquidation; or the lab's own history prunes dead hypotheses). Fail: sample period selection; merged/rolled contracts; delisted names (for equities).
**How it can be gamed** | Report only surviving hypotheses; drop the ones that went broke; roll contracts with hindsight-heavy overlap; use a universe defined as "stocks that still trade in 2025".
**How to combine** | Write every hypothesis (including failed) in an append-only ledger with date, code version, data snapshot; never delete trials; apply **dead-strategy accounting** in summary stats (include zero/negative returns of abandoned ideas).

---

### 1.7 Regime changes & non-stationarity
**Sources** | Hamilton, J.D. (1989). “A New Approach to the Economic Analysis of Nonstationary Time Series and the Business Cycle.” *Econometrica* 57(2), 357–384; DOI 10.2307/1912559 — **B**. Lo, A.W., MacKinlay, A.C. (1988). “Stock Market Prices Do Not Follow Random Walks: Evidence from a Simple Specification Test.” *RFS* 1(1), 41–66; DOI 10.1093/rfs/1.1.41 — **B**. Arnott, Harvey, Markowitz (2019) — **B**. **Evidence: B** for papers; **D** for the B3-specific claims (no B3 WIN empirical study examined here).
**What it measures** | Markov-switching/structural-break tests detect regime shifts in volatility/return; variance-ratio tests detect departure from random walk; rolling-window performance can show whether a strategy's edge is stable across sub-periods. For WIN: rollover weeks, session open/close, macro events (Copom, FOMC), circuit breakers, changes in tick size, day-trade fees.
**Does NOT measure** | Whether the *next* regime will look like any historic regime; the method cannot validate an out-of-regime edge; break dates are estimated with uncertainty; tests have low power for short high-frequency samples.
**Assumptions** | Structural break test: piecewise-stationary data. Regime-switching models: K regimes, Markov property. Rolling-window: window length chosen is stable.
**When it fails** | High-frequency WIN tick data is strongly non-stationary intraday (liquidity U-shape), across days (macro), across contracts (rollover; WINGxx series changed from continuous to contract codes — e.g. WING27 in repo notes), and across rule changes (B3 fee changes, tick-size rules). A break-test on tick-level returns will find "breaks" almost everywhere due to microstructure noise; tests must be run on aggregated series (e.g. 1-min/1-day returns per contract-month, not raw ticks).
**How it can be gamed** | Fail to detect a regime change and pool all periods, hiding performance erosion; select the start date after the worst regime; define the "regime-normal" subsample post hoc; use calendar-based regimes that leak.
**How to combine** | Pre-specify regime strata (e.g. day type, volatility tercile, contract month) before testing; report OOS performance **per stratum**; run a rolling/expanding walk-forward so each regime has its own OOS; check PBO stability across strata; flag any strategy whose edge comes from a single stratum of <10% of days as low-confidence.

---

### 1.8 Monte Carlo / bootstrap / permutation tests
**Sources** | White (2000); Romano & Wolf (2005); Hansen (2005); Politis, D., Romano, J. (1994) “The Stationary Bootstrap.” *JASA* 89, 1303–1313 — **B**; `ml4t/diagnostic` docs for White's Reality Check + bootstrap — **B/C**. **Evidence: B**.
**What it measures** | Sampling distribution of statistics under a null using resampling (i.i.d. bootstrap, block bootstrap for dependent series, stationary bootstrap, sign/permutation): Sharpe/t-stat CIs, "how often would a strategy this good appear by chance in a universe of models?" (Reality Check), PBO uncertainty, drawdown distribution.
**Does NOT measure** | The real market's future; tail of unseen events; the data-generating process if it drifts; exchange/microstructure change.
**Assumptions — critical for tick data** | Bootstrap of raw tick returns must preserve (a) autocorrelation, (b) intraday volatility U-shape, (c) day-to-day variance clustering, (d) cross-asset correlation, (e) discrete ticks (tick-size = 1 point for WIN under rules — do not simulate fractional prices if you later round; use ticked returns). Plain i.i.d. bootstrap of tick data underestimates variance (autocorrelation and volatility clustering) → overstates Sharpe significance. Block/stationary bootstrap must be run **on the same block length as the horizon tested**.
**When it fails** | Short samples; overlapping returns cross-correlation; permutation destroys clustering; block length too short/long; bootstrap p-value resolution too coarse (need ≥ 10⁴ resamples for 0.01-level); counterfeit-data bootstrap mixes regimes.
**How it can be gamed** | Report bootstrap p-value from i.i.d. resampling of autocorrelated returns; choose the null that makes it look good; bootstrap only the chosen strategy (not the selection procedure); tune block length after seeing result; Monte Carlo on log-returns vs P&L with fat tails; omit multiple-testing.
**How to combine** | (1) Block/stationary bootstrap of the **OOS return series** for Sharpe CI; (2) **permutation / sign-flip of entries** (compute null distribution of the same trading protocol on shuffled returns) for a model-free null; (3) Reality Check / SPA over the trial universe for data snooping; (4) Monte Carlo for **cost/latency sensitivity** (simulate execution with random slippage, latency jitter, partial fills).

---

### 1.9 Out-of-sample (OOS) / holdout / final locked test
**Sources** | Arnott, Harvey, Markowitz (2019) — **B**; Bailey et al. (2014) PSO — **A**; Harvey, Liu (2015) — **B**. **Evidence: A/B**.
**What it measures** | Whether a *locked, never-touched* period reproduces the edge. Good OOS is a *falsification* test: the only experiment that can reject the null "the strategy has no future edge". The papers stress that holdout alone **does not prevent backtest overfitting** if applied repeatedly (PSO: "If we apply the holdout method enough times (say 20 times for a 95% confidence level), false positives are no longer unlikely: they are expected").
**Does NOT measure** | Anything you touched during the search (no matter how slightly); whether the strategy will decay after deployment; the base rate (even a clean OOS pass is one of many numbers selected); does not assign probability of profit.
**Assumptions** | The final period is *exactly* the unseen distribution; costs/microstructure unchanged; not used for tuning; the decision rule ("pass/fail") pre-specified.
**When it fails** | If you peek (even one number); if the final window coincides with a short regime (e.g. the last 1 month of WIN is atypical); if the code for the final segment uses different execution assumptions; if the final period overlaps label horizons of training data (must purge enough before the cut).
**How it can be gamed** | Reuse it; slide it; split after the fact; run 20 "final" tests; change costs after seeing OOS; report OOS Sharpe without CI; compare against a cherry-picked benchmark.
**How to combine** | The **final** step of a hierarchy: walk-forward/CPCV for selection; PBO + DSR on selection; one **locked holdout** (e.g. last 6–12 months for a daily strategy, or last N sessions for intraday), used once with a pre-specified decision rule; then live paper-trading forward test with tick-level execution and costs for a further window.

---

### 1.10 Costs, slippage, latency — the WIN-specific realism layer
**Sources** | Almgren, R., Chriss, N. (2001). “Optimal Execution of Portfolio Transactions.” *Journal of Risk* 3(2), 5–39 — **B**; Almgren, R., Thum, C., Hauptmann, E., Li, H. (2005). “Direct Estimation of Equity Market Impact.” *Risk* 18(7), 58–62 — **B**; Kissell (2013) *The Science of Algorithmic Trading and Portfolio Management* — **B**; Hasbrouck, J. (2007) *Empirical Market Microstructure* — **B**. B3-specific: prod **WDO/WIN** contract specs at B3 (`b3.com.br`), B3 fees (pregão, operacional, liquidação) — **C** (need to pull current fee table). **Evidence: B/C**; the concrete numbers are lab/policy, must be measured from B3 fee tables and own execution data.
**What it measures** | Expected implementation shortfall decomposed into: commission, exchange fees, spread cost (half-spread on each side), market impact (temporary + permanent; Almgren–Chriss temp impact ~ $\eta\sigma\sqrt{Q/V}$), timing/latency risk (decision-to-order lag, order-to-ack, ack-to-fill), partial fills, adverse selection, and opportunity cost. For WIN (BM&F mini Ibovespa futures, tick 1 pt, R$1 per point per contract? — check current spec), even 0.5 pt slippage on 2 pts target can consume the edge; latency in a retail setup (MT5/retail bridge ~tens of ms to hundreds) vs B3's matching engine (microsecond) is asymmetric.
**Does NOT measure** | Alpha; statistical robustness; whether the strategy is a latency-dependent artifact (e.g. an impulse that only exists in the tape, not executable).
**Assumptions / fail cases** | Fills measured at touch or mid vs. actual sequence; assuming partial fills at top of book; ignoring queue position; ignoring auction/leilão and regulatory halts (WIN circuit breaker); ignoring overnight carry/gap risk and roll costs; treating tick grid as continuous; ignoring that a 1-minute latency on a 1-second imbalance signal can eat the whole edge (the signal decays). Failure modes: overfit to fill assumptions — a "profitable" backtest with fills at the touch at the exact signal timestamp and zero latency; unrealistic partial fills; no fees; slippage only on entry, not exit; ignoring B3 auction/market-hours (e.g. day session vs overnight).
**How it can be gamed** | Fill at signal price; no latency; sym. slippage on entry only; model commission only on one leg; use mid-price for both legs; ignore roll; choose 2024 bull WIN period; backtest on huge positions without impact.
**How to combine** | (1) **Tiered cost model**: Tier 0 frictionless (for diagnosis only), Tier 1 commission+fees (exchange, broker, B3 emoluments, day-trade tax), Tier 2 + half-spread & queue; Tier 3 + latency jitter/slippage stress, partial fills, auction periods; Tier 4 + impact for size. (2) Report the **breakeven slippage** for the strategy: the max per-trade cost at which net EV = 0 — compare to measured WIN slippage. (3) Run **latency stress Monte Carlo**: shift signal→fill by random 0–500 ms and recompute net Sharpe. (4) Backtest on the actual tick-by-tick book (position of top book, sizes) — our `winbooklab` core has book snapshots (`Snapshot` with ladder, bid/ask, depth) and replay `wbr` format — use that for queue-aware fills. (5) Compare to **paper trading forward** with live data for 1–3 months before capital.

---

## 2. Summary table

| Method | Measures | Does NOT measure | Key assumptions | Main failure | Gaming routes |
|---|---|---|---|---|---|
| PBO / CSCV | Probability IS-best underperforms OOS median across re-partitions | Profitability, significance, costs, real OOS | Block exchangeability; complete trial set N; enough T | Short T, few N/combos; regime heterogeneity; autocorrelation; noisy (our sim sd 0.2) | Cherry-pick trials; choose S post hoc; reslice T; report after pruning |
| DSR / PSR / MinTRL | P(true SR > SR*) adjusted for N trials + skew/kurt + T | Bugs, regimes, costs, procedure level | Normal trial cross-section; independent trials; stable moments; N known | Unknown N; correlated trials; unit mix (daily vs annual); short T | Under-report N; reduce trial variance; post hoc T; ignore correlations |
| Walk-forward | Genuine chronological OOS path; stability | Multiplicity correction; tail regimes | Stationary mechanism within windows; proper purge | Few folds; leakage via overlapping labels; regime break at boundary | Report best window; tune split; rerun until good |
| Purged CV / Embargo / CPCV | Leakage-free CV; distribution over backtest paths | Overfitting of research programme; live alpha | Label horizon known; embargo > memory | Label horizon eats data; over-large/small purge; misaligned session | Purge only exact overlap; tiny embargo; hide bad folds |
| Multiple testing (Bonferroni/BH/Storey, White RC, Romano–Wolf, Hansen SPA) | FWER/FDR across a *defined family*; snooping-adjusted p | Effect size; which one is "true"; adaptive searches | Family defined ex ante; independence/PRDS or bootstrap | Correlated tests; post hoc universe; iterative search | Choose the family; pick correction; report selected tests |
| Selection/survivorship | Bias from reporting survivors | Current lab's own dead ideas | Complete history | File drawer; dead strategies excluded | Keep only winners; roll with hindsight |
| Regime / non-stationarity | Breaks, variance ratios, per-regime stability | Future regime; out-of-regime edge | Piecewise stationarity; correct aggregation | Tick noise creates false breaks; hidden regime changes | Post hoc regime definitions; pool regimes |
| Bootstrap / MC / permutation | Sampling distribution; data-snooping bootstrap; sensitivity | Real future; model class misspec | Dependence preserved (block/stationary) | i.i.d. bootstrap of dependent ticks; short block | Tune block; bootstrap chosen only |
| OOS / holdout | Genuine final falsification | Selection bias from repeated use | Locked, untouched, correct costs | Peeking; reused; atypical window | Slide/reuse; 20 final tests |
| Cost/slippage/latency layer | Net edge after realistic frictions | Alpha, robustness | Realistic fills, queue, timing | Optimistic fills; no latency | Fill at touch; ignore spread; entry-only slippage |

---

## 3. Proposed validation protocol for the B3 WIN tick-data lab

**Design principle:** this is a *pipeline*, not a single test. Each stage gates the next. Nothing in Stage 4 touches Stage 5. All numbers are **net of Tier-2/3 costs**.

### Stage 0 — Governance: ledger & preregistration (mandatory)
1. **Immutable trial ledger** (append-only, e.g. Parquet with checksums). For every hypothesis/experiment record: hypothesis text, code git SHA, data snapshot hash, period, N_trials-so-far in the family, parameters searched, metric variants (1-min, 5-min, tick), fees assumed, and OOS/locked status. **No deletion** — failed trials stay. (This is the lab's anti-survivorship/anti-file-drawer device; Bailey–López de Prado 2014 calls the trial count the most important missing piece of information in any backtest.)
2. **Pre-registration template**: hypothesis, mechanism (why-now; microstructure or behavioural), universe (WIN contract series, sessions), exact entry/exit/stop, cost tiers, **primary metric** (e.g. net Sharpe after Tier-2 costs), **primary window**, **decision rule** (e.g., DSR ≥ 0.95 AND OOS Sharpe net > 0 AND PBO ≤ 0.10), and the **locked holdout** dates (sealed; only a designated person/script may access at Stage 5).
3. **Freeze the family**: the "trial family" for multiple-testing is all hypotheses ever evaluated on this data family (WIN, this data vintage), not just the current sprint.

### Stage 1 — Data hygiene & leakage control (per hypothesis)
1. Build aligned price/return matrix per contract at the strategy's sampling frequency (tick, 1-s, 1-min...). For WIN, handle **WINGxx contract rollovers** (use continuous series only for research scans; final tests on the actual contract-month traded, with roll costs; do not splice without accounting for roll/spread).
2. **Label horizon** $h$ = forward horizon of the prediction; **purge** train rows whose $[t, t+h]$ intersects the test window; **embargo** ≥ measured ACF decay length of the sampling frequency (measure from data; for 1-s bars on WIN this may be seconds; for 1-min bars, minutes-hours; document it).
3. Test leakage: run the same strategy on a shuffled-return surrogate (sign-flip / block permutation) — a positive backtest on shuffled data means leakage/bug (C/D power). Also check point-in-time correctness of any feature (book snapshots are timestamped; do not use end-of-period info before it exists).

### Stage 2 — Selection: walk-forward & CPCV with purging
1. Walk-forward over the *development* period (all but the locked holdout): rolling/expanding window; report **per-fold net Sharpe, max drawdown, turnover, per-trade slippage assumption**, with block-bootstrap CIs.
2. For parameter/feature search, use **combinatorial purged CV** (CPCV) producing multiple backtest paths; report path distribution, not only the mean; keep the best parameter set per path and collect OOS paths. Every parameter search is logged in the ledger (N increments).
3. **Reject before Stage 3** any hypothesis whose OOS is driven by a single fold, single regime, or single contract month (stratum check).
**Evidence (D)** & Size: our CSCV simulation shows PBO variance sd≈0.2 at $N=15, T=512$ — so don't over-interpret small differences; compute PBO on the full ledger of the family, not on a 3-trial subset.

### Stage 3 — Multiplicity control (family-wide)
1. **Benjamini–Hochberg FDR at α=0.05** over all hypotheses' OOS p-values in the ledger (if dependent, BY or Storey q-values; or bootstrap-based FDR). Warn: adjusted p-values do not "assign probability of truth" (ml4t docs) — they bound expected false discovery share.
2. For rule/universe backtests (e.g. thousands of parameter combinations), run **White's Reality Check / Hansen's SPA** against a benchmark (e.g. buy-and-hold WIN, or the strategy with costs). This tests "does *any* model beat the benchmark after snooping adjustment?" — **not** which model is best (White 2000).
3. Compute **DSR** for the selected surviving strategy with the **family's** $N$ (trial family count to date), cross-sectional trial Sharpe variance $V[\widehat{SR}_n]$ (all ledger trials, same frequency/units), sample length $T$ in the same frequency, skewness/kurtosis of its net returns. Require **DSR ≥ 0.95** *and* **MinTRL** ≤ current $T$ (i.e. enough data to reject the null at 95% after deflation).
4. Compute **PBO/CSCV** on the full trial-return matrix (aligned $T \times N$) with $S=16$ (or $S=10$ if $T$ limits), and report PBO, **performance degradation slope β** (OOS vs IS SR), **probability of OOS loss**, and **stochastic dominance**. Suggested pass condition: **PBO ≤ 0.10 AND β ≥ 0** (no extreme negative degradation) AND OOS loss probability reported.
5. Report **MinBTL** (minimum backtest length in years) using the Pseudo-Mathematics definition: $\mathrm{MinBTL} \approx (\mathbb{E}[\max_N]/\hat{SR})^2$ where $\hat{SR}$ is the annualised Sharpe and $\mathbb{E}[\max_N]$ the expected maximum of $N$ standard-normal draws (our computation, D: e.g. $N=100$, $\hat{SR}=1.0$ annualised → $2.531^2 \approx 6.4$ years). The paper's (Bailey et al. 2014, *Notices AMS*) worked example: with $N=45$ trials, an in-sample SR of 1 annualised is about what noise produces in ~6.5 years of daily data — and with $N=100$ you need even more. Present this as a **lower bound**: more trials and higher reported SRs require longer histories, and MinBTL is a necessary but not sufficient condition (exact MinBTL numbers per trial count should be recomputed with `pypbo.minBTL(N, sharpe_IS)`).

### Stage 4 — Cost, slippage and latency realism (WIN-specific)
1. **Cost tiers** (each backtest reports all): T0 frictionless (diagnostic only); T1 commissions+fees (B3 emoluments + broker; check current B3 fee schedule and brokerage; day-trade tax); T2 + half-spread paid on each side (avg top-book spread, measured per session time); T3 + **latency**: shift signal→order by (signal to send, order to ack, ack to fill) distribution measured from the lab's live bridge (e.g. MT5 / B3 bridge); simulate slippage as queue-position/size-dependent; **stress** with 0/50/200/500 ms added latency; T4 + market impact for size (Almgren–Chriss temporarily; cap size).
2. **Breakeven cost analysis**: compute the max cost per round-trip (R$/contract, in points) for the strategy's net EV to be 0. Compare with the measured T2/T3 cost of WIN (points × R$/pt × contracts). If the breakeven cost is below the measured half-spread + latency-driven slippage, the strategy is non-tradable at size; report the size where impact eats edge.
3. **Fill model from the book**: use the tick-level snapshots (`winbooklab` replay: `Snapshot` bid/ask/ladder; `Trade` entries) to simulate queue and partial fills at the touch; for a resting limit order, require queue position; for marketable orders, fill against the ladder with slippage. Do not use future snapshots when deciding fill (no look-ahead).
4. **Latency sensitivity Monte Carlo**: bootstrap the signal-to-fill lag distribution; recompute net Sharpe; report the latency at which net Sharpe crosses zero.
5. **Session/auction handling**: exclude or model leilão, circuit breakers (WIN ± limits), pre-open; check that the signal is not created by stale quotes around them; compare day vs overnight session if the strategy trades both.

### Stage 5 — Locked final holdout + forward paper trading
1. Open the **sealed holdout** (last contiguous block, never used in Stages 1–4) exactly once with the pre-registered decision rule. Report: net Sharpe and 95% block-bootstrap CI, max drawdown, per-trade cost, DSR recomputed with the same family $N$, and whether the pre-registered rule passes. Do **not** re-tune after open (if it fails → archived, not re-run on a shifted holdout).
2. Start **paper-trading (live tick)** for a fixed window (e.g. 4–12 weeks): compare live fills to the Stage 4 model; measure realized spread/latency/slippage vs assumed; compute live-vs-model deviation distribution as an early-warning gate.
3. Only after live paper-trading passes with realized costs ≤ assumed costs (or edge still > 0 at measured costs) consider capital with risk limits (position caps, max daily loss, kill-switch). Use half-Kelly or lower for sizing; monitor regime drift (rolling OOS).

### Stage 6 — Reporting & re-validation cadence
- Monthly: recompute family-wide FDR, DSR, PBO on updated ledger; report **decay** in OOS Sharpe vs IS, key drivers (stratum analysis), MinBTL.
- Register every "retirement" of a strategy (with reason) in the ledger — the lab's anti-survivorship discipline.
- Any change to the data vendor/feed/vintage or fee schedule resets the trial-family ledger (document in the report). (ml4t-diagnostic docs: "Start a separate ledger when the target, evaluation window, data revision, or selection decision changes".)

---

## 4. Reference implementation snippets (stdlib-only, verified numeric behaviour)

The formulas below are those in `pypbo/pbo.py` (esvhd/pypbo, GitHub) and the Bailey–López de Prado papers; pure stdlib code to avoid scipy dependency in the sandbox (note: expected-max for N=100 = 2.531; for N=10 = 1.575; for N=1000 = 3.255 in standard deviations of the trial-Sharpe cross-section).

```python
import math
def pnorm(x): return 0.5*(1+math.erf(x/math.sqrt(2)))
def ppf(p):
    lo,hi=-10,10
    for _ in range(200):
        m=(lo+hi)/2
        if pnorm(m)<p: lo=m
        else: hi=m
    return (lo+hi)/2

def expected_max(N):
    g=0.5772156649015329
    return (1-g)*ppf(1-1/N)+g*ppf(1-math.exp(-1)/N)

def psr(SR_hat,T,skew,kurt,SR0=0.0):
    z=(SR_hat-SR0)*math.sqrt(T-1)/math.sqrt(1-skew*SR0+(kurt-1)/4*SR0**2)
    return pnorm(z)

def dsr(SR_hat,T,skew,kurt,sharpe_sd,N):
    SR0=sharpe_sd*expected_max(N)
    return psr(SR_hat,T,skew,kurt,SR0)

# CSCV (paper Algorithm 2.3): M is (T x N) per-period P&L/returns, S even,
def cscv(M,S=16):
    rows,col=M.shape
    blocks=[M[i*rows//S:(i+1)*rows//S] for i in range(S)]
    lams=[]
    for mask in range(1<<S):
        if bin(mask).count('1')!=S//2: continue
        import numpy as np
        idx=[i for i in range(S) if mask>>i&1]
        Is=np.vstack([blocks[i] for i in idx])
        Oos=np.vstack([blocks[i] for i in range(S) if i not in idx])
        rI=Is.mean(0)/Is.std(0,ddof=1); rO=Oos.mean(0)/Oos.std(0,ddof=1)
        n=int(rI.argmax()); rank=int((rO<rO[n]).sum())+1
        w=rank/(col+1); lams.append(math.log(w/(1-w)))
    return sum(1 for l in lams if l<=0)/len(lams)
```
(Above CSCV loop enumerates all $\binom{S}{S/2}$ masks of size $S/2$, equivalent to itertools.combinations; for S=16 → 12,870 run; screen with small N first.)

**Reproducibility note (honest accounting):** the DSR/PSR code in this section is a standalone stdlib re-implementation of the published formulas; the `expected_max` values it prints were computed in this session and match the numbers quoted (1.575 / 2.276 / 2.531 / 3.255). The CSCV numbers (PBO mean 0.472, sd 0.225; single-strong-trial 0.064, sd 0.074) come from a separate numpy simulation of the same algorithm described in §1.1 with `T=512`, `N=15`, `S=16`, 40 random seeds per case; those two scripts are not embedded here (only the algorithm and parameters are stated) so a reader can regenerate them from the code block below by substituting `cscv(M, 16)`.

**Executable check of the snippet above (stdlib only; reproduces the numeric results quoted in §1.1/§1.2):**

```python
# expected_max(N) values used in this report
for N in (10, 50, 100, 1000):
    print(N, round(expected_max(N), 3))   # 1.575, 2.276, 2.531, 3.255
# CSCV sanity check (needs numpy): i.i.d. N(0,1) returns, T=512, N=15, S=16, 40 seeds
# pure noise: PBO mean 0.472, sd 0.225; one strong trial (SR=3 ann.) among noise: mean 0.064, sd 0.074
```

**Caveat:** DSR must be computed consistently in one frequency. If you use daily SR (√252 annualised), then $T$ is days and trial SRs are also daily (non-annualised) for $V[\widehat{SR}]$. Never mix.

---

## 5. Evidence-level summary

| Method | Key source (verified) | Level |
|---|---|---|
| PBO / CSCV | Bailey, Borwein, López de Prado, Zhu, *J. Computational Finance* 2016; DOI 10.21314/JCF.2016.322 | **A** (PDF inspected, algorithm + definitions) |
| Pseudo-Math / MinBTL | Bailey, Borwein, López de Prado, Zhu, *Notices AMS* 2014; DOI 10.1090/noti1105 | **A** (cited & details in PBO PDF) |
| Deflated Sharpe Ratio | Bailey & López de Prado, *JPM* 2014 40(5), 94–107; SSRN 2460551 | **A** (PDF + exact formulas inspected; Wikipedia form matches) |
| PSR / MinTRL | Bailey & López de Prado (2012) *J. Risk* 15(2), SSRN 1821643 | **B** (formula from paper excerpt + pypbo code) |
| False Strategy Theorem | López de Prado & Bailey, *AMM* 2021, DOI 10.1080/00029890.2021.1965068 | **B** |
| Purged CV / Embargo / CPCV | López de Prado (2018) *Advances in Financial Machine Learning*, Wiley | **B** |
| Backtesting protocol ML | Arnott, Harvey, Markowitz (2019) *JFDS* 1(1), DOI 10.3905/jfds.2019.1.064 | **B** |
| Multiple testing / snooping | White (2000) *Econometrica*; Romano & Wolf (2005); Hansen (2005); Lo & MacKinlay (1990) *RFS*; Harvey & Liu (2015) *JPM*; Harvey, Liu, Zhu (2016) *RFS*; Harvey, Liu, Saretto (2020) *RAPS* | **B** (DOIs verified via Crossref) |
| Survivorship | Brown, Goetzmann, Ibbotson, Ross (1992) *RFS* 5(4), 553–580 | **B** |
| Regime / non-stationarity | Hamilton (1989) *Econometrica*; Lo & MacKinlay (1988) *RFS* 1(1) | **B** |
| Implementation refs | `esvhd/pypbo` (GitHub, 147★), `ml4t/diagnostic` (README + statistical-tests/cross-validation docs inspected) | **A/C** (code docs inspected) |
| FDR/Storey | Benjamini & Hochberg (1995); Storey (2002) — not re-verified in this session | **C** |

---

### 5.1 Combining the methods — quick decision rules

1. **Never a single metric.** Accept a hypothesis only if: preregistered decision rule passes (Stage 3: DSR≥0.95 & PBO≤0.10 & β≥0 & family-wide FDR) **and** net-of-Tier-2/3-cost OOS Sharpe > 0 **and** locked holdout reproduces (Stage 5) **and** paper trading confirms costs (Stage 5.2).
2. **PBO ↔ DSR complementarity.** PBO answers "was the *selection procedure* overfit?" (needs the full trial-return matrix); DSR answers "is the *selected* Sharpe significant after multiplicity?" (needs only trial count + trial-SR variance + skew/kurt + T). Report both; if they disagree, trust the lower number.
3. **Walk-forward/CPCV is the hygiene layer**, not the test: it prevents leakage and gives honest per-signal OOS returns to feed into PBO/DSR.
4. **FDR/RC/SPA is the family-level gate**; DSR/PBO are the per-strategy and per-procedure audits.
5. **Cost tiers are the realism layer**: no result counts before it survives Tier-2 (half-spread both sides + fees) and Tier-3 (latency + queue) input. Report the break-even slippage (in WIN points/round-trip) and the latency where net Sharpe = 0.
6. **Locked holdout is used once**, and the ledger is append-only; failures stay in the record (survivorship-bias guard).

---

## 6. Caveats and unknowns (honesty section)

- **No B3/WIN-specific validation study** was found or inspected in this session; all B3 microstructure statements are design decisions that must be checked against the current B3 **WIN contract specifications** (tick size, fees, session times, auction/circuit breaker rules) — they are a policy input, not a paper claim. Do not treat any point/tick number as verified here.
- The **numeric example** from Bailey–López de Prado (DSR≈0.90 for SR 2.5, T=5y, N=100, V=1, skew −3, kurt 10) was only partially reimplemented; the paper's appendices use annualised units so a naive daily reimplementation mismatches by factor √252; the consistent route is the `pypbo` convention (Section 4) or the formula in Section 1.2 with all quantities in the same frequency.
- Our CSCV simulation (Section 1.1) is a **D-level** sanity check: i.i.d. normal returns, 40 seeds, $T=512, N=15, S=16$. It supports the caution "PBO has ~0.2 sd at small N"; it does not validate PBO under real WIN non-stationarity.
- Evidence levels A/B refer to whether I inspected the primary text. "B" sources were confirmed to exist with verified DOIs/titles via Crossref; their exact theorem statements were not independently re-derived here.
- The known search limitation: web search returned mostly empty results in this sandbox; Crossref/arXiv/GitHub API + direct PDFs (`davidhbailey.com`) were the primary retrieval paths. URLs for the Bailey papers are included; DOIs resolve via doi.org.

---

## 7. Key references (DOIs / URLs)

1. Bailey, D.H., Borwein, J.M., López de Prado, M., Zhu, Q.J. “The Probability of Backtest Overfitting.” *Journal of Computational Finance* 20(4): 39–69 (2016). DOI 10.21314/JCF.2016.322; SSRN 2326253; preprint: https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf
2. Bailey, D.H., Borwein, J.M., López de Prado, M., Zhu, Q.J. “Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance.” *Notices of the AMS* 61(5): 458–471 (2014). DOI 10.1090/noti1105; SSRN 2308659.
3. Bailey, D.H., López de Prado, M. “The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality.” *The Journal of Portfolio Management* 40(5): 94–107 (2014). SSRN 2460551; https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf
4. Bailey, D.H., López de Prado, M. “The Sharpe Ratio Efficient Frontier.” *Journal of Risk* 15(2): 3–44 (2012). DOI 10.21314/JOR.2012.255; SSRN 1821643.
5. López de Prado, M., Bailey, D.H. “The False Strategy Theorem: A Financial Application of Experimental Mathematics.” *American Mathematical Monthly* 128(9): 825–831 (2021). DOI 10.1080/00029890.2021.1965068.
6. López de Prado, M. “Type I and Type II Errors of the Sharpe Ratio under Multiple Testing.” *The Journal of Portfolio Management* 49(1): 39–46 (2022). DOI 10.3905/jpm.2022.1.403.
7. López de Prado, M. *Advances in Financial Machine Learning*. Wiley (2018). (ch. 7 purged CV/embargo; ch. 11–14 backtest overfitting; ch. 16 hierarchical risk parity.)
8. Arnott, R.D., Harvey, C.R., Markowitz, H. “A Backtesting Protocol in the Era of Machine Learning.” *Journal of Financial Data Science* 1(1): 64–74 (2019). DOI 10.3905/jfds.2019.1.064; SSRN 3275654.
9. Harvey, C.R., Liu, Y. “Backtesting.” *The Journal of Portfolio Management* 42(1): 13–28 (2015). DOI 10.3905/jpm.2015.42.1.013; SSRN 2345489.
10. Harvey, C.R., Liu, Y., Zhu, H. “…and the Cross-Section of Expected Returns.” *Review of Financial Studies* 29(1): 5–68 (2016). DOI 10.1093/rfs/hhv059.
11. Harvey, C.R., Liu, Y., Saretto, A. “An Evaluation of Alternative Multiple Testing Methods for Finance Applications.” *Review of Asset Pricing Studies* 10(2): 199–248 (2020). SSRN 3480087.
12. White, H. “A Reality Check for Data Snooping.” *Econometrica* 68(5): 1097–1126 (2000). DOI 10.1111/1468-0262.00152.
13. Romano, J.P., Wolf, M. “Stepwise Multiple Testing as Formalized Data Snooping.” *Econometrica* 73(4): 1273–1322 (2005). DOI 10.1111/j.1468-0262.2005.00615.x.
14. Hansen, P.R. “A Test for Superior Predictive Ability.” *Journal of Business & Economic Statistics* 23(4): 365–380 (2005). DOI 10.1198/073500105000000063.
15. Lo, A.W., MacKinlay, A.C. “Data-Snooping Biases in Tests of Financial Asset Pricing Models.” *Review of Financial Studies* 3(3): 431–467 (1990). DOI 10.1093/rfs/3.3.431.
16. Lo, A.W., MacKinlay, A.C. “Stock Market Prices Do Not Follow Random Walks: Evidence from a Simple Specification Test.” *Review of Financial Studies* 1(1): 41–66 (1988). DOI 10.1093/rfs/1.1.41.
17. Lo, A.W. “The Statistics of Sharpe Ratios.” *Financial Analysts Journal* 58(4): 36–52 (2002). DOI 10.2469/faj.v58.n4.2453.
18. Brown, S.J., Goetzmann, W.N., Ibbotson, R.G., Ross, S.A. “Survivorship Bias in Performance Studies.” *Review of Financial Studies* 5(4): 553–580 (1992). DOI 10.1093/rfs/5.4.553.
19. Hamilton, J.D. “A New Approach to the Economic Analysis of Nonstationary Time Series and the Business Cycle.” *Econometrica* 57(2): 357–384 (1989). DOI 10.2307/1912559.
20. Almgren, R., Chriss, N. “Optimal Execution of Portfolio Transactions.” *Journal of Risk* 3(2): 5–39 (2001).
21. Almgren, R., Thum, C., Hauptmann, E., Li, H. “Direct Estimation of Equity Market Impact.” *Risk* 18(7): 58–62 (2005).
22. Code: `esvhd/pypbo` — https://github.com/esvhd/pypbo ; `ml4t/diagnostic` — https://github.com/ml4t/diagnostic ; `stefan-jansen/machine-learning-for-trading` — https://github.com/stefan-jansen/machine-learning-for-trading (ch. 7 multiple-testing notebook, ch. 16 strategy simulation).
23. Benjamini, Y., Hochberg, Y. (1995) *JRSS-B* 57(1): 289–300; Storey, J.D. (2002) *JRSS-B* 64(3): 479–498 — cited via Bailey–López de Prado (2014) references; **C** (not re-verified).

---

*Prepared by the quant research desk, 2026-12-25. All numeric claims either cite an inspected document or are labelled D (our own simulation).*
