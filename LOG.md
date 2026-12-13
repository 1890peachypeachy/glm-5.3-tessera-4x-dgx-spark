# Lab log — GLM-5.3 on Tessera, 4x DGX Spark

Newest last. Every entry: what changed, the exact flags, median numbers, verdict. Raw output in `results/`.
Bar to beat (our gr8 lane, gr8 v1.8.0 + DSpine2, bit280 0.x, 1M ctx): C1 code 94.5 / prose 43.9 / JSON 91.1, C2 79 / C4 108 / C8 151 tok/s.

## 2026-12-11

| time (PST) | change | C1 code | C1 prose | C1 JSON | C2 | C4 | C8 | verdict |
|---|---|---|---|---|---|---|---|---|
| 13:15 | Kindling recipe, bit387 160K, v1.0+kfly | 71.9 | 30.0 | 65.8 | 95.3 | 137.2 | 171.4 | baseline |
| 13:25 | `--reads direct --read-threads 16` | — | — | — | — | — | — | load 24 min → 115 s. **keep** |
| 13:25 | `--spec-adaptive` | 70.5 | 32.7 | 60.1 | 117.3 | 141.2 | 208.7 | **keep** |
| 13:40 | `tesserax tune --target decode` (no spec), 11 trials | | | | | | | all rejected; defaults optimal |
| 14:20 | qh280 1M ctx | | | | | | | NVRM OOM |
| 14:30 | qh280 512K | 27.3 | 34.8 | 31.5 | 43.6 | 58.8 | 90.5 | kfly acceptance collapses. **reject** |
| 14:45 | qh280 no drafter | 26.4 | 25.7 | 25.7 | | | | base decode faster than bit387 (23.3) |
| 14:55 | `bit280-spine-aware` (kfly's paired manifest), 768K | 81.4 | 33.9 | 76.8 | 110.6 | 171.0 | 225.7 | **keep** |
| 15:00 | long ctx: 97K / 222K needle + warm turn | | | | | | | cold 1,315 / 1,152 tok/s prefill; warm TTFT 1.3 s; needle OK |
| 15:00 | 1M ctx, 4 slots | | | | | | | OOM: pool size is the limit |
| 15:06 | `--mtp auto` (kfly + MTP dual) | 87.6 | 34.0* | 77.1 | 139.6 | 170.0 | 238.6 | **keep** |
| 15:20 | `--mtp 3` | 87.8 | 17.6 | 79.4 | 160.2 | 204.7 | 253.9 | prose halves. **reject as default** |
| 16:00 | review posted as issues #1-#12 (tracking #12) | | | | | | | |
| 16:00 | bench now median-of-3 with kernel warmup; `longctx.py` real text; `tess_up.sh` SIGTERM stop | | | | | | | method fix (#1) |
| 16:20 | 256K cap + `spec:suffix_max=64` | 89.8 | 33.0 | 78.5 | 146.0 | 200.3 | 223.4 | see 16:50 |
| 16:30 | `spec:tree_budget=16` | | | | | | | launch rejected the flag (knob not in the `--shape spec:` table) |

\* median of repeat runs; the first cold run was 22.2 (kernel warmup) — see #1.
Rows before 16:00 are single runs; from 16:00 on, C1 cells are median of 3.
| 16:50 | 256K cap baseline (no suffix change) | 87.6 | **35.5** | 78.1 | 143.3 | 184.6 | **239.9** | new baseline; **suffix_max=64 is within noise on short prompts** (code +2.5%, prose -7%) — re-judge on long real-text turns |
| 16:50 | `suffix_max=128` | | | | | | | boot failed: rank join race (ranks >10 s apart after graceful stop). Runner fixed: stop all nodes first, then launch |
| 17:00 | round 2 queued: base, suf128, suf64+bypass4, suf64+min3, `ttt_lr=10`, `--max-batch-rows 16384`; each run now also does a 100K real-text cold+warm turn | | | | | | | |
| 17:50 | **round 2** (256K cap, C1 median of 3; +82K real-text cold/warm turn, single run) | | | | | | | |
| | r2-base | 87.5 | 33.2 | 80.6 | 139.2 | 169.1 | 236.9 | prefill 1,371 tok/s @82K; warm TTFT 1.23 s; warm decode 47.5 |
| | `suffix_max=128` | 86.0 | 31.7 | 79.5 | 145.5 | 195.5 | 229.8 | warm decode 30.7. no gain |
| | `suffix_max=64` + `suffix_bypass=4` | 88.8 | 32.7 | 79.5 | 146.7 | 189.8 | 234.3 | warm decode 25.6. no gain |
| | `suffix_max=64` + `suffix_min=3` | **90.4** | 32.9 | 79.2 | **153.1** | **193.3** | **256.6** | warm decode **63.0** (single run) — **candidate**, confirming in round 3 |
| | `ttt_lr=10` | 88.6 | 32.6 | 78.5 | 126.1 | 182.5 | 249.2 | warm 27.8; C2 drop. reject |
| | `--max-batch-rows 16384` | 81.8 | 30.4 | 76.6 | 100.6 | 126.9 | 145.9 | MemAvailable 0.8-1.1 GB, long turn crashed client. **reject** |
| | note | | | | | | | occasional single prose runs at ~8 tok/s (8.9, 7.8, 19.2) across configs — a recurring stall, investigating |
| 17:55 | round 3: base vs suffix_min=3 (+/- suffix_max=64), warm long turn x3 | | | | | | | |
| 18:25 | **round 3** (warm 82K code-rewrite turn x3) | | | | | | | |
| | r3-base | 86.0 | 33.6 | 78.5 | 151.8 | 195.9 | 239.4 | warm decode 25.3 / 30.4 / 41.6 |
| | `suffix_max=64` + `suffix_min=3` | 87.1 | 33.3 | 79.9 | 149.2 | 203.2 | 241.8 | warm 28.0 / 29.9 / 45.7 |
| | `suffix_min=3` only | 87.3 | 34.5 | 81.1 | 142.9 | 192.2 | 238.9 | warm 18.2 / 31.5 / 42.3 |
| | verdict | | | | | | | **all suffix knobs are noise; flag-level drafter tuning exhausted.** Warm long-ctx decode rises on repeats (suffix cache learns the repeated answer), so first-time decode at 82K ≈ 25-30 tok/s (gr8 ~31-32 solo at 128K+ on live traffic). Prose stall (one ~8 tok/s run) recurred. |
| 18:30 | round 4 (#5 diagnosis): no drafter vs kfly-only vs MTP-only, short + 82K | | | | | | | |
| 19:00 | **round 4 (#5 diagnosis)**, short C1 median of 3 + 82K real-text warm turn | | | | | | | |
| | no drafter | 27.0 | 27.0 | 27.0 | 52.1 | 83.0 | 158.4 | 82K warm decode 23.5-24.2 → **attention/indexer cost at 82K is only ~12%** |
| | MTP only (`--mtp auto`, no kfly) | 54.6 | **36.6** | 52.9 | 69.1 | 107.9 | 106.2 | best prose of any config |
| | kfly only (no MTP) | 86.6 | 35.0 | 79.5 | 130.9 | 165.1 | 214.2 | MTP's value is concurrency (+15-20% C2-C8), not C1 |
| 19:10 | acceptance probe (`scripts/accept.py`, copy-heavy 600-tok rewrite), MTP only | 80.7 short / **60.7 @82K** | | | | | | accept 0.83 → 0.74, tok/step 8.45 → 5.94, ~100 ms/step. **Long-ctx decode is task-dependent, not broken**: the earlier 25 tok/s was a low-acceptance generation task. Agent edits copy from context and stay fast. |
| 19:15 | round 5: acceptance probe on default / kfly-only / no-drafter | | | | | | | |
| 19:40 | **round 5/6: acceptance + lossless check** (`scripts/accept.py`, `scripts/same.py`, temp 0, copy-heavy 600-tok task) | | | | | | | |
| | short copy task, tok/s (accept, tok/step, ms/step) | | | | | | | no drafter 26.7 · MTP-only 80.7 (0.83, 8.5, 105) · **kfly-only 79.7 (0.88, 8.6, 108)** · default kfly+MTP 62.1 (0.79, 5.9, 96) |
| | finding | | | | | | | **at C1 the dual selector is costing us**: kfly+MTP is ~22% slower than either drafter alone on a copy task. MTP's value is C2-C8. |
| | lossless check | | | | | | | drafted outputs diverge from no-draft greedy at near-tie tokens (comment wording at char ~900; at 82K both drafters emit EOS after 35 tokens where no-draft continues). Batch-shape numerics, not garbage — but it means the 82K "16-21 tok/s" in round 5 was measured over 35 tokens and is invalid. |
| 20:40 | **round 7: own source build (`lab/dual-env`, env overrides for DualSelector)** | | | | | | | |
| | lab-stock (own build, stock selector) | 87.0 | 32.7 | 79.6 | 139.9 | 193.9 | 255.2 | matches official binary → build is good |
| | `TESSERA_DUAL_PROBE=0` | 90.5 | 34.1 | 80.2 | 150.6 | 193.6 | 234.2 | small C1 gain, C8 -8%; within ~noise |
| | probe 32 + dwell 32 | 88.0 | 29.5 | 78.7 | 144.3 | 202.5 | 238.4 | prose worse. reject |
| | verdict | | | | | | | **selector cadence is not the C1 lever.** Next: per-concurrency drafter policy (kfly-only at 1 active seq) and a stronger prose drafter |

## Round 8 — mixed-agent screen completed, no promotion

Three trials each; seconds except throughput. Pause = median of each interrupted writer's maximum delivery gap, not per-token latency. Cold = front-edited lookup, warm = stable lookup. See results/wave8-*.jsonl and scripts/wave_summary.py.

| Arm | Solo tok/s | Mixed tok/s | Cold TTFT | Warm TTFT | Pause | Worst pause | Interference wall |
|---|---:|---:|---:|---:|---:|---:|---:|
| base8 0.7.0 8192 | 29.94 | 41.21 | 51.61 | 0.233 | 6.03 | 7.06 | 75.00 |
| new8 0.7.1 8192 | 29.06 | 41.71 | 51.68 | 0.235 | 6.04 | 10.13 | 74.72 |
| new4 0.7.1 4096 | 28.94 | 38.94 | 55.14 | 0.242 | 3.55 | 4.16 | 81.74 |

Smaller global chunks shorten interruptions but increase total time. No clear release win. The historical gr8 numbers above are not matched baselines: another local DSpine2 run recorded 139.30/189.11 aggregate end-to-end at C4/C8. Do not infer a percentage improvement until matched runs are available.

Round 9: apply 0003 alone to 8bb20627, not on top of 0002. LAB_ACTIVE_ROWS=512/1024/2048 caps only dual packed prefill with active decode; 8192 is the unchanged control. Check the dispatch message on every rank.

The earlier identical AVL prompt waves do not measure independent agent concurrency. The copy-task gap is a single observation, not proof of a selector penalty. Neither batch numerics nor a low acceptance rate was established as the cause of early EOS. No gr8 parity claim.

Stock 0.7.0, bit280-spine-aware, kfly + auto MTP, FP8, 262144 cap, 655360 pool, 8192 batch rows, 8 slots, temp 0.7, thinking off. Trial 1 only: prose 29.94 tok/s solo; mixed code/prose 44.0 aggregate; author interrupted by a cold 77436-token prompt 9.42 tok/s, max delivery gap 7.06 s. Same 77440-token JSON lookup with turn marker at tail vs front: 77416 vs 2 cached; TTFT 0.70 vs 51.74 seconds, both correct. Not a real Hermes replay. See NEXT.md for the matrix.

0002 is an experiment against 8bb20627 (apply check only). It caps packed dual prefill at 1024 rows while another sequence is active. Require measured dispatch, correctness, cold TTFT, mixed wall time and stall reduction before adoption. The existing sliced path in batch_spec/preempt.rs skips distributed ranks.

## Round 9 — 2026-12-11 PT: cap only during active decode

8bb20627 + patch 0003, same binary on all ranks. Round 8 new8 settings, global rows 8192. LAB_ACTIVE_ROWS in test order 1024, 512, 2048, 8192 (control). All four ranks logged the intended cap per run. Three trials per arm, six scored lookups per arm passed. Seconds except mixed aggregate tok/s. Gap = maximum writer SSE pause per trial, not per-token latency. Medians except worst.

| Cap | Gap | Worst | Reader TTFT | Both finished | Cold alone | Warm lookup | Mixed |
|---:|---:|---:|---:|---:|---:|---:|---:|
|8192|6.06|7.22|52.57|73.78|51.78|0.237|38.53|
|2048|1.94|2.67|61.54|79.26|51.86|0.269|40.42|
|1024|1.30|1.94|77.86|93.93|52.01|0.245|39.68|
|512|0.93|1.37|102.53|114.14|51.92|0.269|40.93|

2048 merits a reverse-order repeat for responsiveness, not a default change. Every cap increased time to finish both jobs. Even 512 exceeded one second in the worst trial. Independent short mixed rates do not measure this long-reader cost. No gr8 comparison here.

## Round 10a — 2026-12-11 PT: original Tessera quality baseline

Restored 0.7.0 (Round 8 base8 configuration), scripts/quality/bench.py tessera quality --run 1 --live. Greedy, thinking disabled, 192 output cap. All 80 fixture traffic checks passed (130 requests). 50/50 two-step simulated tool loops (median 0.841 s, max 1.161 s), 10/10 JSON, 10/10 exact code lines, 0/10 strict integer-only bead problems. Seven ended in the right number but added text; three ended in a wrong number. The final-number check is descriptive, not a revised score. Reject C1 timing: warmup missed correctness. These are template variations, not 80 independent skills. No matched gr8 score yet.

Instrument correction before scoring: model creation time changed on successive GETs. The head-local check uses listener inode with alias, owner, root and context instead. Discarded initial smoke, then repeated it before quality.

## Round 10b — solo peer preference, not a promotion

Round 8 new8 settings, stock 8bb20627 then same source + 0004 only. Three trials per arm. Solo prose decode 28.187 → 33.677 tok/s (+19.5%); mixed aggregate 41.017 → 40.275 (-1.8%). Cold alone 51.86 → 51.83 s. Median writer max gap 6.05 → 6.06 s, worst 7.16 s on both. Policy counter snapshot after smoke and waves: 2074 solo DFlash, 0 solo fallback, 910 shared DFlash, 24 shared MTP. Repeat in reverse order before adoption. Not a gr8 comparison.

Both 0.7.1 arms matched Round 10a strict totals including 0/10 reasoning. Diagnostic concurrency used 250 ms client pacing per request after an unpaced gauge overshoot. Excluding warmup, stock missed two C8 JSON tasks and patched missed one C3 JSON task. No valid scored concurrency wall times. Separate 0.7.0 recall passed one 100075-token prompt in 74.10 s end-to-end; not a capacity guarantee.

## Round 11 — 2026-12-11 PT: solo-peer 0004, reverse order

Same settings as Round 10b, patched arm first, then stock control, then restore. Solo prose decode 31.07 (stock) vs 34.19 (0004): +10.0%. Round 10b in the other order was +19.5%. The direction holds in both orders; size is 10–20%. Mixed aggregate moved -1.8% then +8.5%: noise. Cold prefill and writer gaps unchanged. 100K recall passed on both arms (70.2 s / 70.3 s). Strict reasoning, C1, C3 and C8 timing remain invalid (reasoning-format failures, same as 10a). Files: `results/solo11*.jsonl`, `results/control11*.jsonl`.

## Round 12 — 2026-12-11 PT: DSpine2 drafter (rejected)

8bb20627 + `patches/0005-dspine2-config-lab.patch` (reads `dspine_config`; unit test passes). DSpine2 checkpoint (no embed/lm_head; borrows from target) loaded in 147 s and served, smoke 4/4 correct, `--draft` confirmed, no MTP. Solo prose decode 20.2 / 20.7 / 23.0 tok/s; mixed aggregate ~27. About 30% below stock and 40% below 0004. Probable cause (not measured): DSpine2 was trained on unquantized GLM-5.3, our target is the bit280 quant. Not pursued further. File: `results/dspine2-ds12a-wave.jsonl`.

## Current best Tessera configuration (not gr8 parity)

8bb20627 + 0004 solo-peer, bit280-spine-aware, kfly + auto MTP, FP8 KV, 262144 cap, 655360 pool, 8192 rows, 8 slots. Solo prose ~34 tok/s. Historical gr8 prose 43.9 tok/s (not a matched run). Open blockers before production: strict-reasoning format failures (0/10), no matched gr8 head-to-head.

## Round 13a — 2026-12-12 08:00 PT: solo-peer quality and format control

Same 8bb20627 + 0004 setup as Round 11, no flag change. `scripts/quality/bench.py` at f2b0d0b, thinking off: 80/80 traffic gates clean; tools 50/50, code 10/10, JSON 9/10 (fenced), strict arithmetic 1/10. Wrong arithmetic as well as extra text; no speed credit.

Paired AB then BA over the same ten arithmetic fixtures: A unchanged scored 1/10 both orders. B appended “For this answer output only decimal digits. No units, calculation, punctuation or explanation.” to the system message and scored 0/10 both orders (16 non-integer outputs, 4 length stops). Reject this prompt change. Repeats are not independent. No matched gr8 verdict yet.

## Round 13b — 2026-12-12 08:11 PT: 0004 baseline, no flag change

Recall passed: 100,075 input tokens (2 cached), 74.26 s wall. Mixed wave (19 rows): solo prose 36.31 tok/s; independent mixed 41.86 aggregate, 24.46 s wall. Cold reader during writing: median first token 52.89 s, both done 72.12 s, writer max delivery gap 6.085 s median / 6.099 worst. Stable lookup 0.231 s vs rotated 51.881 s first token. Baseline only; not a matched gr8 win.

## Round 13c — solo prose draft caps rejected, 2026-12-12 PT

0004 plus experimental solo-only DFlash truncation after drafting, before suffix stitching. Same binary, fixed order adaptive / cap 4 / cap 2. Three solo samples per arm. Median solo tok/s 35.365 / 30.969 / 34.550; mixed aggregate 37.663 / 40.471 / 40.529. End-of-run reductions 0 / 145 / 751 confirm engagement somewhere in each capped run. Median writer gaps 6.062 / 6.058 / 6.117 s, worst 7.176 / 7.142 / 7.163 s. No solo win; overlapping samples and order effects preclude claiming a mixed improvement. Keep 0004. This did not test reducing draft generation cost itself.

## Round 13d — restored 0004, three synthetic decode passes

`scripts/bench.py`, same warm server, 27 requests per pass. C1 figures are medians of three within-pass medians; C2/4/8 are aggregate code throughput. No output grading in this screen.

| tok/s | pass 1 | pass 2 | pass 3 | median |
|---|---:|---:|---:|---:|
| Code |91.4|90.0|91.2|91.2|
| Prose |37.6|37.9|37.8|37.8|
| JSON |82.3|85.0|84.6|84.6|
| C2 |136.5|143.8|144.0|143.8|
| C4 |185.7|180.4|185.9|185.7|
| C8 |251.5|265.5|227.1|251.5|

C8 varied considerably. Not evidence of a matched gr8 win or production readiness.

## Round 13e — thinking toggle, paired arithmetic diagnostic

0004, same ten run-1 reasoning fixtures, temperature zero, 1536 completion tokens both sides. Exact stripped visible answer, stop required, no tool calls. Unlike the 192-token baseline, this diagnostic permits separate reasoning deltas. OFF then ON: 1/10 vs 9/10. ON then OFF: 10/10 vs 1/10. Repeated fixtures, not independent samples. First ON miss finished normally; cause unknown. First aborted probe excluded (drain lag); reruns required exact counts and idle drain. Not a production change or validation of tool compatibility.

## p10 dual on four Sparks

**2026-12-12.** Retained the [p10 dual profile](recipes/p10-dual.json). The deployment check and the performance experiments below were separate. No picker patch, pruning change or KFly-only switch was promoted.

### Service lifecycle

The dashboard backend started four ranks over two ARX FP8 rails. Engine load took 93.1 seconds **before** warm-up. The compatibility chat canary passed and the lane served traffic. On shutdown, the first process census raced rank exit: all four ranks had already stopped. The controller now waits and retries. A simulated race and an idempotent second down check passed; a second full start/stop cycle was not run. This verifies the operational path, not model quality or 256K correctness.

### Matched prose screen

Synthetic decision memos, temperature zero, reasoning off, 640 completion-token cap. C1 is median decode over six prompts per arm. Reverse-order C2 used four new prompts per arm in two overlapping pairs, KFly-only first, then dual. Both were run serially on the same four machines.

| Metric | p10 dual | KFly-only |
|---|---:|---:|
| C1 decode (tok/s) | 36.11 | 36.57 |
| C1 first visible token (s, median) | 0.419 | 0.382 |
| C2 raw aggregate (tok/s) | 39.90 | 46.08 |
| C2 decision and figures correct | 3/4 | 3/4 |
| C2 also within 235–265 words | 2/4 | 1/4 |
| C2 tokens from responses passing both gates / total wave seconds | 19.92 | 10.88 |

The first two-chat pair had shown a much larger raw difference (17.16 vs 48.60 tok/s). The repeat did not reproduce that magnitude. Raw aggregate speed is not solo decode, and these narrow checks are not full prose grading. Neither arm demonstrated 50 tok/s solo or a reliable quality win.

### Prefix reuse

Four synthetic long-history follow-ups in ABBA order with matched token counts. Appending to unchanged history retained 98,303 cached tokens versus 49,162 after one mid-history token changed. Median first-visible latency was **0.318 s vs 35.951 s**; all four exact lookups passed. This measures saved prefill work, not a faster kernel. The short replies are not decode benchmarks. No live pruning or retention settings changed.
