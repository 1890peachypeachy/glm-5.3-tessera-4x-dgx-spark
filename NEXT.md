# Next tests after p10 verification (2026-12-12)

The [p10 dual profile](recipes/p10-dual.json) is the reference. [Results](LOG.md#p10-dual-on-four-sparks) include the separate lifecycle check, matched prose and prefix-reuse screens.

- Separate prefill history from prompt difficulty. Repeat fresh two-chat pairs with and without a preceding long prefill, reverse arm order, and compare acceptance, correct completions per wall time, response lengths and per-stream delivery gaps.
- Validate prefix reuse on representative long tool histories before changing any client behavior. Keep required edits and retention rules intact.

Only one loaded engine and one experiment at a time. The notes below are historical hypotheses, not current launch instructions.

## Historical reviewer notes (2026-12-11)

## After round 9

Repeat 8192 then 2048 with the same instrumented binary. Keep both-job wall time as a guardrail. Test solo drafter preference separately from prefill changes. Run identical synthetic tool, strict format, concurrency and recall fixtures on isolated Tessera and gr8 before making any parity claim.

## Review after round 7

Use `scripts/hermes_wave.py` on the isolated head with a private local reference corpus, `--label NAME`, and a fresh cache per arm. Round 8 compares 0.7.0 vs 0.7.1 (`8bb20627`) at 8192 rows, then 4096 on 0.7.1. Fixed 262144 request cap, 655360 FP8 pool, 8 slots, kfly + auto MTP. Temperature 0.7, thinking disabled. Test single prose, concurrent code + prose, interrupted decode during cold prefill, warm code, and a stable versus front-edited prefix. Use actual usage counts, not estimated prompt length. Chunk gaps are delivery pauses, not token-level ITL. Compare first-token latency, wall times, caches and correctness together. Repeat promising arms in reverse order. This screen does not measure actual Hermes tool use, thinking-on turns or quality parity.

Do not sweep `tree_budget` at eight slots: 0.7.1 `frontend/serve/src/task/draft.rs:514` gates it on slots == 1. Verify before attempting a batch-path port.

## Historical short prompts (Tessera C1 median of 3 after round 1; C2–8 single identical-code waves; ranges across settings, not one recipe)
| | gr8 lane (bar) | Tessera best (bit280-spine-aware + kfly + `--mtp auto`, 256K cap) |
|---|---|---|
| C1 code | 94.5 | 87-90 |
| C1 prose | 43.9 | 33-35 |
| C1 JSON | 91.1 | 78-81 |
| C2 / C4 / C8 | 79 / 108 / 151 | 140-150 / 194-203 / 234-255 |
| Cold prefill @82K | — | ~1,355-1,410 tok/s |
| Warm TTFT @82-222K | — | 1.1-1.3 s |

## Findings on 0.7.0 only
- All `spec:suffix_*` knobs and `ttt_lr`: noise on short and 82K real text (rounds 2-3).
- `--max-batch-rows 16384`: OOM pressure (<1 GB free). Reject.
- `--mtp 3`: halves prose. Reject as default.
- Dual-selector cadence (probe/dwell, `patches/0001`): not the C1 lever (round 7).
- No-draft throughput fell at 82K; the test did not isolate attention or indexer cost (no-drafter 27.0 short vs 23.5-24.2 at 82K).
- One short copy sample was 62 vs 80 tok/s for dual versus kfly alone. Recheck same-length, correct answers before inferring overhead.

## Next tests, in order
1. **Concurrency-aware drafter policy** (engine patch on `dual.rs`/batch path): kfly-only when 1 sequence is active, dual at >=2. Expect C1 code toward ~90-95, C2+ unchanged. Measure: bench.py + accept.py.
2. **Prose drafter**: evaluate porting gr8's DSpine2 into `cuda-dflash` (check pack loads unrepacked), or a prose-trained DFly head. Unproven option for the prose gap (33 vs 44).
3. **Prose stall**: occasional single C1 runs at ~8 tok/s on every config. Reproduce with 20 back-to-back prose runs, capture rank logs + `nvidia-smi` clocks.
4. **Quality A/B vs gr8 (#10)**: GSM8K subset, 50 replayed Hermes tool-call turns, JSON validity, 3-5 end-to-end tasks, temp 0.7. Cutover gate.
5. **SSD KV tier (#2)**: `--kv-store ssd:...,size=200G,persist=on,keep=sessions`, restart test on a 222K session (target: seconds, not ~190 s).
6. **Prefill (#3)**: `--max-batch-rows` 4096/12288, `--explain-lowering` fallback counts, `tesserax tune --target prefill` (no spec).
7. **int4 KV (#6)**: only with a C2/C4 throughput check (gr8 history: -9.4% at C4).
8. **Two-chat interference (#8)**: chat A ITL p50/p99 while chat B cold-prefills 200K.
9. **Fabric (#9)**: `ib_write_lat`, `--sums grid` vs `arx`.
10. **Cutover readiness (#11)**: busy guard equivalent, served-name aliases, default max_tokens, spark-lane wrapper, timed rollback to gr8. Hermes `proactive_prune_tokens` test requires separate approval.

## Method caveats reviewers should check
- Temp-0 drafted outputs diverge from no-draft greedy for an undetermined reason; 82K drafted runs sometimes stop early, so always check completion token counts.
- C2-C8 are single runs; C1 is median of 3 after kernel warmup.
- Warm long-context decode rises on repeats (suffix cache learns the answer); use the first warm turn.
