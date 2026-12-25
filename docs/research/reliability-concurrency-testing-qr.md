# Reliability / Concurrency Testing of Continuously Running Event-Processing Systems

**Scope.** Methods to prove a system that *never stops* (capture → TCP/SHM → core → DB → WS/UI) keeps its integrity under normal and adversarial conditions: no silent event loss, no corruption, bounded latency, recovery after crashes, graceful shutdown, correct backpressure, controlled backlog. Evidence-based: real tools, real papers, real artifacts in this repo. Nothing invented; every number carries a source and an evidence grade.

**Date:** 2026-12-24. **Repo:** `/home/rui/Projetos/winbooklab` (branch state read from disk).

**Evidence grades.** Every claim is tagged one of:
- **A** — reproducible primary evidence: a paper with a DOI, a repo README/source read directly, a spec page read directly, or a measurement in this repo.
- **B** — widely-accepted practice documented by a primary vendor/forum (e.g. official docs page seen directly, or a canonical book talk transcript).
- **C** — secondary/aggregated claim (blog, summary, hearsay) — treat as hypothesis.
- **D** — unsourced inference or an idea not yet checked.

---

## 1. What "integrity" means here, stated as testable properties

A continuously-running event pipeline is judged by six properties. Each is a falsifiable test target, and each has a detector:

| # | Property | Formal statement | How a failure shows up |
|---|---|---|---|
| P1 | **Losslessness** | Every event accepted at the capture boundary appears in the DB (or an explicit, terminal rejection record). | `emitted_seq` set ≠ `committed_seq` set at quiescence. |
| P2 | **No duplication** | Given at-least-once delivery, at most one committed row per logical event. | Duplicate natural keys (`dedup` queries). |
| P3 | **Ordering / no reordering** | For per-symbol streams, committed order = emission order (or the tolerance is stated). | Sequence inversions inside one symbol. |
| P4 | **Bounded latency** | `commit_time − capture_time` has a bounded p99/p99.9, including during backlog. | Latency histogram tail, lag metric. |
| P5 | **Backpressure, not drop** | When downstream stalls, the system slows or persists; it does not silently discard accepted events. | `descartados` counter, buffer depth gauge, drop log. |
| P6 | **Recoverability** | After crash/SIGKILL/DB outage, the system resumes with no P1–P3 violation. | Replay audit: emit a known test corpus, kill, verify. |

These are the acceptance criteria. Everything below is machinery to test them.

---

## 2. The target architecture in this repo (facts read from disk)

The scenario table in §6 is not hypothetical; it is grounded in the code as it exists today.

**Pipeline shape** (`docker-compose.yml`, `core/`): capture end (`mt5` container, MT5 terminal), a bridge over TCP/SHM (`bridge/`, `core/canal/`), a `core` process (`core/main.py`) that ingests, decides, and persists, a TimescaleDB/Postgres store (`db`, `DSN`, `core/banco.py`), and a WebSocket/UI feed (`core/servidor_ws.py`, `app/`, `proto/winbook.proto`).

**Delivery model in the code (what the tests must attack):**

1. **SHM state channel is a fixed-size ring with explicit drop-on-full.** `core/canal/shm.py`: `n_slots=8`, `tamanho_slot=64*1024`, `cabeçalho=64`; `publicar()` writes a `(seq, len)` prefix + body into slot `(seq-1) % n_slots`, then the header seq. It increments `self.descartados` when a body exceeds the slot. The reader sees only the last 8 frames — **older slots are overwritten in place** (A, source read).
2. **Command channel is a second ring.** `core/canal/comando.py`: `CanalArquivo`, `n_slots=32`, `tamanho_slot=16*1024` (A, source read).
3. **DB writer has a bounded buffer and silently drops excess.** `core/banco.py`: `LOTE_SEG=0.1`, `LOTE_MAX=500`, `TETO_LINHAS=200_000`; `_empurra_arquivo` appends then, when `len > teto`, pops from the left, increments `self.descartados`, and only logs a warning every 30 s (A, source read). **This is a P1/P5 hole that is at once the design and the bug**: overflow is observable only via the `descartados` counter and a throttled log line.
4. **DB connection resilience is partial.** `_grava` on failure returns items to the buffer (`_devolve_arquivo`), which can itself drop on overflow; `iniciar()` logs "banco indisponivel no start (segue em buffer)" and starts the thread anyway (A, source read).
5. **Ordering/duplication is only weakly enforced.** `ddl` creates `tick_natural_uidx` on `(symbol, time_msc, t_recv_ns, ts)` and `book_natural_uidx`; `dedup_historico.sql` exists but is a manual script, not a constraint path. Insert dedupe is in-memory (`_sem_repetidos`) over a batch of ≤500 (A, source read).
6. **Graceful shutdown exists but is bounded.** `docker-compose.yml`: `stop_signal: SIGTERM`, `stop_grace_period: 15s`; `core/main.py` handles `SIGTERM`/`SIGINT`, sets `self.parando`, calls `encerrar()`; `banco.py: parar(prazo=5.0)` joins the writer thread with a 5 s budget and logs "gravador nao terminou … thread segue viva" if it does not stop (A, source read).
7. **Watchdog detects a frozen loop but deliberately does not restart.** `core/infra/watchdog.py`: `LIMITE_PADRAO_S=35.0`, `INTERVALO_PADRAO_S=1.0`; on breach it logs "watchdog: laço sem batimento" and increments `travamentos`, and `main.py` comments "sem auto-restart (modo real exige decisao humana)" (A, source read).
8. **There is no test directory.** `tests/` does not exist (`ls` of repo root; A). No chaos, backpressure, soak or fault-injection harness is present today.

**Consequence for the task.** The riskiest surface is not a classic distributed-consensus bug; it is **silent loss at two drop points** (SHM ring overwrite; DB buffer `popleft` at `TETO_LINHAS`) plus **unproven recovery** after kill/DB outage. The test design must be built around measuring those two counters and the emit→commit set difference.

---

## 3. Method families, with real tools and evidence

### 3.1 Fault injection (the parent discipline)

- **Hsueh, Tsai, Iyer — "Fault Injection Techniques and Tools", Computer 30(4):75–82, 1997, DOI 10.1109/2.585157.** The canonical taxonomy (hardware/software/software-implemented faults; time-space-failure-model). **A** (DOI resolved via Crossref at time of writing).
- **"Fault Injection Techniques"** book chapter (Frontiers in Electronic Testing), DOI 10.1007/0-306-48711-x_1; and **"Research on Software Fault Injection Testing"**, Journal of Software, 2009, DOI 10.3724/sp.j.1001.2009.03526. **A** (Crossref).
- **Practical mapping to this repo:** fault types to inject are (i) process kill (crash), (ii) network impairment, (iii) storage slowness/backpressure, (iv) DB unavailability, (v) clock skew for ordering tests. Tools in §4.

### 3.2 Chaos engineering (experiment design + automation)

- **"Automating Chaos Experiments in Production", ICSE-SEIP 2019, DOI 10.1109/icse-seip.2019.00012** — and its predecessor **"A Platform for Automating Chaos Experiments", ISSRE 2016, DOI 10.1109/issrew.2016.52.** **A** (Crossref). These are the formal statements of the experiment loop: hypothesis → steady state → fault → measure.
- **"Chaos Engineering Meets Generative AI: Towards Smarter and Safer Fault Injection", 2025, DOI 10.1109/cises66934.2025.11265516.** **A** (Crossref), recent, C-level relevance until read in full.
- **"Chaos Engineering and Automated Fault-Injection Verification for Distributed Cloud AI Microservices", Zenodo 2026, DOI 10.5281/zenodo.23513278.** **B** (preprint/zenodo; grade downgraded from A because it is not peer-reviewed).
- **The steady-state principle (B):** define a measurable steady state (e.g. "p99 commit latency < 250 ms and 0 drop at 1× nominal load"), then inject one fault at a time and compare. Cite the ICSE-SEIP work above for the method; the tooling in §4 is the implementation.
- **Caution (C):** the 2026–2027 literature is partly vendor/preprint; do not let an AI-chaos paper outrank the 1997 taxonomy or the 2019 ICSE paper for method.

### 3.3 Deterministic simulation testing (the highest-yield lift for concurrency)

- **FoundationDB: "A Distributed Unbundled Transactional Key Value Store", SIGMOD 2021, DOI 10.1145/3448016.3457559**; and **CACM 2023, DOI 10.1145/3592838.** **A** (Crossref). FoundationDB states it "uniquely integrates a deterministic simulation framework, used to test every new feature of the system under a myriad of possible faults" (project page, read directly; **A**).
- **"Effective Concurrency Testing for Distributed Systems", ASPLOS 2020, DOI 10.1145/3373376.3378484.** **A** (Crossref).
- **"Randomized testing of distributed systems with probabilistic guarantees", PACM PL (OOPSLA) 2018, DOI 10.1145/3276530.** **A** (Crossref). This is the formal basis for "randomized scheduling + probability bound on the bug found per run", which is how you justify a finite number of seeds.
- **"Greybox Fuzzing of Distributed Systems", CCS 2023, DOI 10.1145/3576915.3623097.** **A** (Crossref). Suggest testing a *mutation*/coverage-guided schedule rather than random seeds alone.
- **Tools that implement it, read directly:**
  - **Turmoil** (`tokio-rs/turmoil`, MIT, Rust, ~1.4k★): "runs multiple concurrent hosts within a single thread and injects 'hardship' — latency, drops, partitions, crashes, torn writes". **A** (README read).
  - **MadSim** (`madsim-rs/madsim`, Apache-2.0, Rust, ~1.2k★): "a Rust async runtime similar to tokio, but with a key feature called deterministic simulation… borrowed from FoundationDB and sled". **A** (README read).
  - **TigerBeetle** (`tigerbeetle/tigerbeetle`, Apache-2.0, Zig, ~17.7k★): financial-transactions DB; its docs describe a simulation/VOPR testing story. **A** for repo identity; the DST claims are in its docs (read the docs before citing numbers).
- **Verdict on the approach (A):** deterministic simulation is the only method that makes "found a race" *reproducible at a known seed*. For this repo (Python 3.13 asyncio + threads + psycopg) a DST harness is not turnkey; the realistic approximation is §3.4 (property + replay) plus **line-level random stalls** (schedule jitter) against the in-memory batch machinery in `banco.py`.

### 3.4 Property-based / randomized concurrency testing (the lightweight, directly applicable method)

- **"The Verification of a Distributed System: A practitioner's guide to increasing confidence in system correctness", ACM Queue 2015, DOI 10.1145/2857274.2889274.** **A** (Crossref). The "history → check a model → fail if an invariant breaks" loop.
- **Jepsen** (`jepsen-io/jepsen`, Clojure, ~7.6k★): "a framework for distributed systems verification, with fault injection"; a test "sets up a system, runs operations, and verifies that the history of those operations makes sense" (README read directly; **A**).
- **Applying it here (A/B):** wrap the pipeline in a *history* record: each event gets an immutable `(result_id, seq, t_emit, t_commit)`. Then three checker passes implement P1/P2/P3:
  - `loss`: `set(emitted_ids) - set(committed_ids) == allowed_set` (the `allowed` set must be empty in normal operation; non-empty only under declared drop policy).
  - `dup`: committed natural-key duplicates (`GROUP BY … HAVING count(*)>1`) — the exact query already in `core/sql/dedup_historico.sql` (A).
  - `order`: per-symbol, per-type monotonicity check on `(t_recv_ns, seq)`.
- This is Jenkins-Jacobs/Jepsen's transaction-checker idea reduced to set/order arithmetic; it needs no external DB engine and runs in CI.

### 3.5 Backpressure and queue-saturation testing

The pipeline has **two** bounded structures whose saturation behavior must be measured, not assumed:

1. **SHM ring overwrite** (`n_slots=8` for state channel). The reader's cursor only advances on read; if the reader stalls, *every subsequent write overwrites a slot and the diff between header seq and last-consumed seq equals events lost*. Test: hold the consumer (`app` reading `*/shm`) for N seconds, resume, then assert `consumed_seq` gaps == consecutive overwritten slots.
2. **DB writer buffer** (`TETO_LINHAS=200_000`, `lote_max=500`). Feed above DB drain capacity for a sustained interval; read `stats()["descartados"]` (A, `banco.py:529` exposes `descartados`). Expected design: it should *backpressure* (block the producer or spill to disk) rather than silently `popleft`. Today it drops.

**Method detail (A/B):** set up a load source at 1×, 2×, 5×, 10× the sustained DB write rate and hold for a duration (soak, §3.6). At each level record: arrival rate, commit rate, `descartados`, buffer depth, commit latency p50/p99/p99.9. The transition point is the **drain-capacity knee** — where `descartados` first becomes non-zero. Publish it as a number. The correct fix (outside this testing task) is bounded blocking or persistent spill (e.g. a WAL-before-drop queue); the *test* is: at the knee, either the producer blocks (and downstream recovers) or the system records a durable rejection. Silent drop is the failure.

### 3.6 Soak / long-run testing (the only way to see slow leaks and drift)

- **"SRE" standard practice (B):** run at steady load for hours to days and watch RSS, FD count, lag, and p99 for monotone drift. (Google's *Site Reliability Engineering*, 2016, is the canonical source; treat the *method* as B.)
- **Concrete detectors in this repo (A):** `psutil`/`/proc/<pid>/status` RSS and `/proc/<pid>/fd` count over time (leak), plus `banco.py:stats()` (buffer, `descartados`, `gravados`), plus the watchdog's `maior_intervalo_s` (longest loop gap) and `travamentos` (A, `watchdog.py`), plus `n_snap`/`n_tick`/`lat_med`/`lat_p95` which `main.py` logs every 30 s (A, `main.py`).
- **A leak test is only valid over ≥ the actual trading session** (this is a market-data pipeline; day boundaries include reconnect and session rollover). Run over at least one full session, ideally two, so a leak is separable from a session-artificial ramp.

### 3.7 Crash / interrupt / network / DB-failure recovery

- **The recovery test is defined by the property P6**, not by the tool: emit a *known* corpus (a deterministic replay file; `core/replay/` exists — `formato.py`, `gerar.py`, `wbr.py`, A), pass it through the pipeline, inject one failure, then at quiescence assert the same `emitted == committed` set arithmetic as normal operation. If the failure is allowed to lose a window, that window must be exactly the documented one (e.g. "SHM ring overwrite loses at most `n_slots-1`), not a silent random subset.
- **Tools (A, verified identity):**
  - **Toxiproxy** (`Shopify/toxiproxy`, MIT, Go, ~12.6k★): "a TCP proxy to simulate network and system conditions for chaos and resiliency testing". Confirmed toxics: `latency`, `bandwidth`, `slow_close`, `timeout`, `reset_peer`, `limit_data`, `slicer`. Use `latency`/`timeout`/`reset_peer` between bridge and core; use `bandwidth` for a bounded link. **A** (README read).
  - **Pumba** (`alexei-led/pumba`, Apache-2.0, Go, ~3.2k★): container chaos — `kill`, `stop`, `pause`, `rm`, `restart`; network `netem delay/loss/duplicate/corrupt/rate`; `stress` (CPU/memory/IO via stress-ng). **A** (README read). Use `pumba kill <core-container>` for the crash test and `pumba netem delay` for the latency test on the TCP hop.
  - **Chaos Mesh** (`chaos-mesh/chaos-mesh`, Apache-2.0, Go, ~8.0k★): Kubernetes-native chaos with `StressChaos`, `NetworkChaos`, `IOChaos`, `PodChaos`, `TimeChaos`, `DNSChaos`, `JVMChaos`, `HTTPChaos`, `BlockChaos`, `KernelChaos` (feature names confirmed from `CHANGELOG.md`, **A**). Heavier than Pumba; use it if you later run on k8s.
  - **LitmusChaos** (`litmuschaos/litmus`, Apache-2.0, Go, ~5.8k★): cloud-native chaos experiments published via ChaosHub. **A** (repo identity).
  - **ChaosBlade** (`chaosblade-io/chaosblade`, Apache-2.0, ~6.5k★): "an easy to use and powerful chaos engineering experiment toolkit". **A** (README read).
  - **Jepsen** (`jepsen-io/jepsen`, ~7.6k★): history + fault-injection, already cited.
- **DB failure specifically:** kill the `db` container (`docker kill wbl-db` / compose `stop db`), hold it down for T seconds longer than the `iniciar` retry logic, bring it back; then assert `descartados == 0` **or** that the exact set of dropped events is the documented one. Also test `synchronous_commit=off` (which `banco.py:_conecta` sets, A) — this makes a crash before flush able to lose committed rows; the test is to kill the DB process *inside* a transaction window and compare counts.
- **Network failure:** `toxiproxy` `reset_peer` on the bridge↔core hop; assert the core does not busy-spin reconnect (the backoff in `main.py: CicloSemDado` exists, A) and that no event is counted as accepted while unreachable.
- **Crash tests need a crash that skips `finally`:** use `SIGKILL` (`pumba kill`, `kill -9`), not `SIGTERM`, to exercise the ungraceful path. `SIGTERM` tests the graceful path in §3.8.

### 3.8 Graceful shutdown

- **The design has it (A):** compose `stop_signal: SIGTERM`, `stop_grace_period: 15s`; `main.py` installs a signal handler for `SIGTERM`/`SIGINT` that sets `parando` and calls `encerrar()`; `banco.py:parar(prazo=5.0)` bounds the writer join.
- **The test:**
  1. Feed live load, send `SIGTERM`, measure **time to exit** < `stop_grace_period` (15 s). A violation is a pod/container `SIGKILL` by the runtime and a crash-path test.
  2. Immediately after exit, count rows; assert every accepted event before the shutdown point is committed (P1) — this is the drain test. The dangerous case is `banco.py` log line "gravador nao terminou em %.1fs — thread segue viva" (A): it means the drain exceeded the 5 s budget and the runtime is about to kill the process.
  3. Send `SIGTERM` during the middle of a backpressured stall (buffer near `TETO`); assert the shutdown drain does not `popleft` (the `_devolve_arquivo` path can hit the same drop, A) or that the drop is logged as a durable rejection.
- **Detector:** the `encerrando...` log line (A, `main.py`), the `parar` log, and the DB row count at quiescence.

### 3.9 Latency accumulation / backlog measurement

- **Per-event latency** has the exact timestamp seam already in the code: `t_recv_ns`, `t_ponte_ns`, `t_commit_ns`, `rtt_ponte_ns` on `tick`/`book` (A, `banco.py` DDL; `core/sql/01-schema.sql`). The column `rtt_p50_ns`/`rtt_p99_ns` also exists on an aggregate table (A). So **latency accumulation is directly measurable as `t_commit_ns − t_recv_ns` per event and its p50/p99/p99.9 over time**, not as a wall-clock guess.
- **Backlog** = `len(buffer)` + `emitted_seq − last_consumed_seq` (both available: `banco.py:stats()` → `buffer`, `banco.py.tamanho()`, and the SHM seq header). Define **backlog age** as `now − t_recv_ns` of the oldest uncommitted event (head-of-line latency); this is the number that matters, not queue length.
- **Percentile math is a trap (A, Prometheus docs read directly):** use *histogram buckets*, not averages, because averages hide the tail; and remember that a summary's quantiles are not aggregatable across instances, whereas histograms are. For the test harness, record the full ordered list per run and compute exact p99/p99.9 offline (Python `statistics.quantiles` / numpy percentile); never approximate from a mean.
- **Detector during a fault:** plot p99 and backlog-age against the fault window. A single spike that recovers is acceptable; a step that never returns to baseline is a leak (P4).

### 3.10 Silent event loss detection (the core requirement)

This is the property that the repo's design makes hardest to observe: two `descartados` counters (SHM `publicados`/`descartados`, DB `descartados`) and three throttled log lines (`log.warning("buffer cheio: ...")` every 30 s). **A silent loss test must not depend on the system's own counter being right**; that counter can itself be the thing that is wrong. Independent detectors:

1. **Sequence-set arithmetic** (strongest; A on the data): writer stamps `seq`; reader records `last_seq`; at quiescence the set difference is the loss set. This is the same as P1 and is the recommended primary oracle.
2. **End-to-end invariant count:** generate exactly N events at capture (a replay corpus with known cardinality), assert exactly N rows with matching `event_id` in `tick`/`book` at quiescence, and `N − committed == documented_drop`.
3. **Heartbeat/sequence-gap alarm:** the SHM ring's header `seq` vs the reader's `last_consumed_seq` is a live gap gauge; a gap > `n_slots` means overwrite loss *before* the reader notices. This is a runtime gauge, not only a post-hoc test.
4. **Tail check on latency histograms:** events that exist only as a spike in `t_commit_ns − t_recv_ns` without a matching row are a second loss signature.
5. **Replay from a WAL/append-only log** (if one is added): compare the log tail to DB rows.

The `descartados` counter is a **hint**, never the oracle (C/D if it is the only detector). Any test that passes with `descartados > 0` and no documented policy is a false green.

---

## 4. Tool inventory (verified identity)

All identities verified via GitHub API/repos or README read directly at time of writing (**A** unless noted).

| Tool | Repo | License | Role here |
|---|---|---|---|
| Toxiproxy | `Shopify/toxiproxy` (~12.6k★, Go) | MIT | TCP fault proxy (latency/timeout/reset/bandwidth/limit_data); bridge↔core hop. |
| Pumba | `alexei-led/pumba` (~3.2k★, Go) | Apache-2.0 | Container chaos: kill/stop/pause/rm; netem delay/loss/dup/corrupt; stress. Use `kill` for crash tests. |
| Chaos Mesh | `chaos-mesh/chaos-mesh` (~8.0k★, Go) | Apache-2.0 | k8s chaos (Pod/Network/IO/Stress/Time/DNS/HTTP/Block/Kernel/JVM). |
| LitmusChaos | `litmuschaos/litmus` (~5.8k★, Go) | Apache-2.0 | k8s chaos experiments via ChaosHub. |
| ChaosBlade | `chaosblade-io/chaosblade` (~6.5k★) | Apache-2.0 | Chaos experiment toolkit. |
| Jepsen | `jepsen-io/jepsen` (~7.6k★, Clojure) | (no SPDX) | History-based verification + fault injection. |
| Turmoil | `tokio-rs/turmoil` (~1.4k★, Rust) | MIT | DST: latency/drops/partitions/crashes/torn writes in one thread. |
| MadSim | `madsim-rs/madsim` (~1.2k★, Rust) | Apache-2.0 | Tokio-like deterministic simulation runtime. |
| TigerBeetle | `tigerbeetle/tigerbeetle` (~17.7k★, Zig) | Apache-2.0 | Reference system for simulation/VOPR testing; financial DB. |
| Fortio | `fortio/fortio` (~3.7k★, Go) | Apache-2.0 | Load test at fixed QPS, records latency histogram + percentiles. |
| k6 | `grafana/k6` (Go) | AGPL-3.0 | Load/soak tests in JS; (repo not re-read this session — verify before citing). |
| Maelstrom | `jepsen-io/maelstrom` | — | Not re-verified this session; cite only after re-check. |

**Note on tool scope:** *none* of the above implements the three oracles (`loss`/`dup`/`order`); they generate the disturbance and the load. The oracles live in a small harness (§5). That is the correct split — chaos tooling is a stimulus generator, not a proof.

---

## 5. The harness shape (what to build, in this repo)

A single `tests/reliability/` package (currently absent, **A: no `tests/` dir**):

1. **`corpus.py`** — deterministic event generator: fixed seed, exact cardinality `N`, `event_id`, `seq`, `t_emit`. Reuse `core/replay/` (`formato.py`, `gerar.py`, `wbr.py`) rather than a new format (A: those files exist).
2. **`oracles.py`** — three pure functions returning violation sets:
   - `loss(emitted, committed, declared_drops) -> set`
   - `dups(committed, natural_key) -> groups` (the `dedup_historico.sql` query as a Python predicate)
   - `order(committed, per_symbol_seq) -> inversions`
3. **`drivers/`** — one adapter per fault, all exposing the same interface `apply(fault) / revert() / windows(): [(t0,t1)]`:
   - `kill` → `pumba kill` / `docker kill` / `kill -9`
   - `net` → `toxiproxy` (latency, timeout, reset_peer, limit_data)
   - `db_down` → compose `stop db`, then `start db`
   - `stall` → block the consumer or the DB writer to force the buffer to cross `TETO_LINHAS`
   - `sigterm` → `kill -TERM`
4. **`metrics.py`** — read `banco.py:stats()` and the SHM/command ring headers; record `descartados`, `buffer`, `gravados`, `travamentos`, `maior_intervalo_s`, p50/p99/p99.9 of `t_commit_ns − t_recv_ns`, backlog age. Preserve the raw ordered samples; compute percentiles exactly.
5. **`run.py`** — scenario runner with a fixed matrix (§6). Each run writes one JSON result (`scenario, seed, N, started, ended, violations, declared_drops, wall_s`) to an append-only file; aggregate with code, never by hand.

**Why this shape is the right one:** the oracles are exact (A: set/order arithmetic on immutable ids), the perturbations are real tools (§4), and the run records are machine-auditable. A proof here is a set, not a narrative.

---

## 6. Failure scenarios and how to measure each

Each row: **fault → oracle(s) → pass criterion → where the detector lives**. All scenario targets are the pipeline `capture→TCP/SHM→core→DB→WS/UI`; node names are the compose services (`mt5`, `core`, `db`, and the `app` WS client).

| # | Scenario | Fault injected | Oracle | Pass criterion | Detector (A) |
|---|---|---|---|---|---|
| S1 | **SHM reader stall** | Pause the app reader for T; resume | P1 loss, P5 | loss set == slots overwritten in T, and the ring header seq gap equals that count | SHM `seq` header + app's `last_seq`; `CanalSHM.descartados` |
| S2 | **DB writer saturation** | Feed above drain rate until `buffer > TETO_LINHAS` | P1/P5 | *Design intent:* `descartados == 0` (block/spill). *Today:* assert the exact `descartados` count is reported and the loss set matches it | `banco.py:stats()` (`buffer`, `descartados`, `gravados`) |
| S3 | **Core crash (SIGKILL)** | `pumba kill` / `kill -9` core | P1/P6 | after restart, no emitted id is missing without a declared drop; `descartados` delta == loss set | emit→commit set diff; `stats()` |
| S4 | **Core graceful stop (SIGTERM)** | `kill -TERM`; time to exit | P1/P4 | exits < 15 s (`stop_grace_period`); drain completes; committed == emitted ∪ declared drops | `encerrando…` log; `parar` log; DB count |
| S5 | **DB down** | `docker kill wbl-db`, hold T, restart | P1/P6 | no error is swallowed silently; `_grava` fails, `descartados` stays 0 **or** equals the documented overflow; on reconnect pending drains | `banco.py` `ultimo_erro`, `stats()`, `conectado` |
| S6 | **DB slow (write latency)** | netem delay / proxy latency on db:5432? (direct or via container proxy) | P4/P5 | commit p99 < threshold; buffer grows but does not cross `TETO`; on recovery p99 returns to baseline | p99 of `t_commit_ns − t_recv_ns`; buffer gauge |
| S7 | **Bridge↔core network fault** | Toxiproxy `reset_peer` / `timeout` / `limit_data` | P1/P6 | core does not count an event as accepted while unreachable; reconnect backoff honored; no busy-spin | `CicloSemDado` logs; reconnect timestamps |
| S8 | **SHM/command channel overflow** | Flood command ring (`n_slots=32`) | P2/P3 | no reordered command applied; overflow is reported, not silent | command ring seq vs consumer cursor |
| S9 | **Duplicate delivery** | Replay corpus twice / retry a batch | P1/P2 | committed natural-key duplicates == 0 (unique index path) | `dedup_historico.sql` query |
| S10 | **Clock skew / ordering** | Fake clock or delayed bridge timestamp | P3 | per-symbol order inversions == 0 or bounded to declared tolerance | `(t_recv_ns, seq)` monotonicity check |
| S11 | **Long soak (leak)** | Steady load for ≥1 market session (ideally 2) | P4 + resources | RSS and FD count flat (no monotone rise); p99 flat; `maior_intervalo_s` bounded; no `travamentos` | `/proc/<pid>/status` RSS, fd count; `watchdog.py` fields; `main.py` 30 s log |
| S12 | **Latency accumulation** | 1×/2×/5×/10× sustained load | P4 | p99 does not step; backlog-age recovers to baseline after load drop | latency histogram over the whole run, exact p99/p99.9 |
| S13 | **Graceful stop during backlog** | `SIGTERM` while buffer near `TETO` | P1/P5 | no `popleft` in drain; any drop is a durable rejection | `descartados` delta; DB count |
| S14 | **WS/UI backpressure** | Slow/blocked WS client | P4/P6 | core is not blocked by a slow UI writer (or the WS buffer is bounded and the drop is reported) | WS queue depth; commit latency |
| S15 | **Capture↔bridge disconnect** | kill the TCP connection / mt5 restart | P1/P6 | no silent gap; on reconnect the sequence gap equals the outage and is reported | seq continuity across reconnect |
| S16 | **Watchdog breach** | stall the core loop > 35 s | P4 | watchdog logs a breach and counts `travamentos`; no auto-restart (by design) | `watchdog.py` logs; `main.py` `_ao_travar` |
| S17 | **Truncated/torn SHM frame** | write a corrupt body length / partial slot | P1/P6 | reader rejects it and continues; does not advance cursor past an unread valid frame | frame prefix `(seq,len)` validation |
| S18 | **Partial batch commit** | kill DB mid-`COPY` | P1/P2 | no half-batch visible; replay yields same committed set once | DB row count per batch id |

**How each is measured — instrument list (all from A-tagged source):**
- `banco.py:stats()` → `{buffer, decisoes, descartados, gravados, erro, conectado}` (A).
- `CanalSHM.stats()` → `{publicados, descartados, sequencia, caminho}` (A) and header seq (A).
- `Watchdog` → `travamentos`, `maior_intervalo_s` (A).
- `main.py` 30 s log line: `snap= tick= mid= lat= p95= ciclo=` (A).
- Latency columns: `t_recv_ns`, `t_ponte_ns`, `t_commit_ns`, `rtt_ponte_ns`; aggregate `rtt_p50_ns`, `rtt_p99_ns` (A).
- Process truth: RSS/FD from `/proc` (A, standard Linux).

---

## 7. Evidence ledger (claims → grade)

| Claim | Source | Grade |
|---|---|---|
| Fault-injection taxonomy | Hsueh et al., Computer 1997, DOI 10.1109/2.585157 | A |
| Chaos-experiment automation method | ICSE-SEIP 2019 DOI 10.1109/icse-seip.2019.00012; ISSRE 2016 DOI 10.1109/issrew.2016.52 | A |
| Deterministic simulation in a real DB | FoundationDB, SIGMOD 2021 DOI 10.1145/3448016.3457559; project page (simulation framework) | A |
| Probabilistic guarantee for randomized concurrency testing | PACM PL 2018 DOI 10.1145/3276530 | A |
| Concurrency testing effectiveness | ASPLOS 2020 DOI 10.1145/3373376.3378484 | A |
| Greybox fuzzing of distributed systems | CCS 2023 DOI 10.1145/3576915.3623097 | A |
| History-based model checking | Queue 2015 DOI 10.1145/2857274.2889274; Jepsen README | A |
| Toxiproxy toxics + purpose | README (latency/bandwidth/slow_close/timeout/reset_peer/limit_data/slicer) | A |
| Pumba primitives | README (kill/stop/pause/rm/restart; netem delay/loss/dup/corrupt/rate; stress) | A |
| Chaos Mesh chaos types | CHANGELOG (Stress/Network/IO/Pod/Time/DNS/JVM/HTTP/Block/Kernel) | A |
| Litmus / ChaosBlade / Fortio / Turmoil / MadSim / TigerBeetle identity | GitHub repo reads | A |
| SHM ring drops + slot overwrite | `core/canal/shm.py` | A |
| DB buffer drops at `TETO_LINHAS` + stats() | `core/banco.py` | A |
| Graceful-stop budgets | `docker-compose.yml` (SIGTERM, 15 s), `banco.py:parar(5.0)` | A |
| Watchdog detects, does not restart | `core/infra/watchdog.py`, `core/main.py` | A |
| `synchronous_commit=off` set at connect | `core/banco.py:_conecta` | A |
| Percentile/histogram practice | Prometheus docs (read directly) | A |
| Soak-test hygiene | SRE practice | B |
| Extent of repo's existing reliability tests | `ls` shows no `tests/` | A |

---

## 8. What is *not* known (explicitly)

- **No measured numbers yet.** Every rate, knee, p99, and loss count in this document is a *target* to measure; none has been produced (D until measured). Do not quote any latency figure without a run.
- **The true DB drain capacity** is unknown; it must come from S12's 1×..10× sweep.
- **The SHM ring's effective read cadence** (`INTERVALO_PUSH=0.1` s is visible, A) implies a 10 Hz state feed, but the consumer rate under stall is unmeasured; S1 must produce it.
- **Tool repo metrics** (§4) were read live; re-check before external citation. Unverified-this-session: k6, Maelstrom, AWS FIS — do not cite until confirmed.
- **The external literature's exact effect sizes** (e.g. how many seeds AP-SLOS/flock need) were not read in full; do not paraphrase them as numbers.

---

## 9. Recommended order of execution (cheapest → highest yield)

1. **Build `oracles.py` first** (loss/dup/order as sets). Nothing else is testable without an oracle.
2. **S1 + S2** (the two known drop points): they are code-visible and will fail first. Both need only the corpus + the existing `stats()`.
3. **S4 + S3** (graceful stop then hard crash): the two paths already partially handled; verify the budgets and the drain.
4. **S12 + S11** (load sweep, then soak over ≥1 session): establish the knee and the leak baseline.
5. **S5/S7/S10** (DB/network/time): add the external tools (Pumba/Toxiproxy).
6. **S13/S18 + fuzzed frame (S17)**: the nasty corner cases.

Once (or before) step 5, add the mini-oracle-verifier to CI as a *gate*: any run with `descartados > 0` and no matching declared-drop record fails the build.

---

### Appendix A — Minimal oracle pseudocode

```python
def loss_oracle(emitted_ids, committed_ids, declared_drops=()):
    return sorted(set(emitted_ids) - set(committed_ids) - set(declared_drops))

def dup_oracle(rows, natural_key):
    seen, groups = {}, {}
    for r in rows:
        k = tuple(r[i] for i in natural_key)
        groups.setdefault(k, []).append(r)
    return {k: v for k, v in groups.items() if len(v) > 1}

def order_oracle(rows, key=lambda r: (r.symbol, r.t_recv_ns, r.seq)):
    out, last = [], {}
    for r in rows:
        sym = r.symbol
        if sym in last and key(r) < key(last[sym]):
            out.append((last[sym], r))
        last[sym] = r
    return out
```

### Appendix B — Per-scenario metric record (one JSON line per run)

```json
{"scenario":"S2","seed":7,"N":500000,"wall_s":180,
 "descartados":1234,"buffer_now":0,"gravados":{"tick":498766},
 "lat_p50_ms":12.1,"lat_p99_ms":340.2,"lat_p999_ms":900.5,
 "violations":{"loss":1234,"dup":0,"order":0},
 "declared_drops":[]}
```

Validation rule (implemented in the runner, not by hand): a run **passes** iff `violations.loss == 0` (or equals the documented set), `dup == 0`, `order == 0`, and `lat_p99_ms < SLO`.
