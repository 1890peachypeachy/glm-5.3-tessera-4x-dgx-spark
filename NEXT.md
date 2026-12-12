# Status and next tests (2026-12-11, for reviewers)

## Where we are (median of 3, tok/s; full history in LOG.md)
| | gr8 lane (bar) | Tessera best (bit280-spine-aware + kfly + `--mtp auto`, 256K cap) |
|---|---|---|
| C1 code | 94.5 | 87-90 |
| C1 prose | 43.9 | 33-35 |
| C1 JSON | 91.1 | 78-81 |
| C2 / C4 / C8 | 79 / 108 / 151 | 140-150 / 194-203 / 234-255 |
| Cold prefill @82K | — | ~1,355-1,410 tok/s |
| Warm TTFT @82-222K | — | 1.1-1.3 s |

## Settled (don't re-run)
- All `spec:suffix_*` knobs and `ttt_lr`: noise on short and 82K real text (rounds 2-3).
- `--max-batch-rows 16384`: OOM pressure (<1 GB free). Reject.
- `--mtp 3`: halves prose. Reject as default.
- Dual-selector cadence (probe/dwell, `patches/0001`): not the C1 lever (round 7).
- Attention/indexer at 82K costs only ~12% per step (no-drafter 27.0 short vs 23.5-24.2 at 82K).
- kfly+MTP is ~22% slower than kfly-only at C1 on a copy task (62 vs 80 tok/s); MTP pays at C2+.

## Next tests, in order
1. **Concurrency-aware drafter policy** (engine patch on `dual.rs`/batch path): kfly-only when 1 sequence is active, dual at >=2. Expect C1 code toward ~90-95, C2+ unchanged. Measure: bench.py + accept.py.
2. **Prose drafter**: evaluate porting gr8's DSpine2 into `cuda-dflash` (check pack loads unrepacked), or a prose-trained DFly head. Only path that closes the prose gap (33 vs 44).
3. **Prose stall**: occasional single C1 runs at ~8 tok/s on every config. Reproduce with 20 back-to-back prose runs, capture rank logs + `nvidia-smi` clocks.
4. **Quality A/B vs gr8 (#10)**: GSM8K subset, 50 replayed Hermes tool-call turns, JSON validity, 3-5 end-to-end tasks, temp 0.7. Cutover gate.
5. **SSD KV tier (#2)**: `--kv-store ssd:...,size=200G,persist=on,keep=sessions`, restart test on a 222K session (target: seconds, not ~190 s).
6. **Prefill (#3)**: `--max-batch-rows` 4096/12288, `--explain-lowering` fallback counts, `tesserax tune --target prefill` (no spec).
7. **int4 KV (#6)**: only with a C2/C4 throughput check (gr8 history: -9.4% at C4).
8. **Two-chat interference (#8)**: chat A ITL p50/p99 while chat B cold-prefills 200K.
9. **Fabric (#9)**: `ib_write_lat`, `--sums grid` vs `arx`.
10. **Cutover readiness (#11)**: busy guard equivalent, served-name aliases, default max_tokens, spark-lane wrapper, timed rollback to gr8. Hermes `proactive_prune_tokens` fix at cutover (approved).

## Method caveats reviewers should check
- Temp-0 drafted outputs diverge from no-draft greedy at near-tie tokens (batch-shape numerics); 82K drafted runs sometimes stop early, so always check completion token counts.
- C2-C8 are single runs; C1 is median of 3 after kernel warmup.
- Warm long-context decode rises on repeats (suffix cache learns the answer); use the first warm turn.
