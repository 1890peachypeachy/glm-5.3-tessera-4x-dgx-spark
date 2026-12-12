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
