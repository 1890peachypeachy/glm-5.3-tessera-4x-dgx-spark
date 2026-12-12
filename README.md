# GLM-5.3 on Tessera — 4x DGX Spark (GB10) — experimental recipe

**2026-12-12:** The Round 13 candidate is `8bb20627` + `0004`, bit280-spine-aware, KFly + auto MTP, 262144 context, 655360 FP8 KV pool, eight slots and 8192 batch rows. See [measured results](LOG.md). The stack below describes the original 0.7.0 baseline, not a production recommendation.

### Hermes reasoning picker — draft, not deployed

[0006](patches/0006-glm53-picker-lab.patch) is an optional patch against `kindlingai/tessera` at `8bb20627`, alongside `0004`. Apply with `git apply` in the engine checkout and rebuild. Set `TESSERA_GLM53_PICKER=1` only for the dedicated GLM-5.3 test server; omit it to retain upstream behavior. No Hermes edits. This targets explicit Chat Completions requests only, not Responses, Messages or server defaults.

Hermes sends `reasoning_effort`. The gr8 reference maps minimal/low → Low, medium/high → High, xhigh/max → Max, none → off. Unpatched Tessera treated minimal as off in a direct probe. The shipped template defaults unrecognized effort names to Max, so medium → Max is inferred, not yet proven by a render trace. The patch normalizes minimal and medium before `choose_effort`; xhigh relies on the template's Max fallback.

**Codex handoff:** Verify rendered effort and final thinking state across all seven values, omitted effort, explicit on/off conflicts, nested kwargs, guided output and flag-off behavior. Add integration coverage, then compare fresh arithmetic, JSON, code and tool calls against gr8 at matched budgets. Round 13e's 19/20 vs 2/20 was a boolean toggle on repeated fixtures, not a picker test. Do not relax exact scoring or assume throughput implies correctness.
Weights are NOT redistributed here; this repo only holds launch scripts, benchmarks and findings.

## Stack
- Engine: [kindlingai/tessera](https://github.com/kindlingai/tessera) v0.7.0 (`99820fc1`), prebuilt `tesserax-linux-arm64`
- Weights: `kindlingai/glm-5.3-exlr8-k2-k3-k4` tag **v1.0** (`52099cbcee`), manifests `bit387` and `qh280`
- Drafter: `kindlingai/glm-5.3-kfly` (`6392786`) — note it ships its own paired `dense/exlr8-vocab.safetensors`;
  `scripts/mk_overlay.sh` builds a zero-copy symlink view (base weights + kfly vocab + `drafter/`)
- Vision: `kindlingai/glm-5.3-vision` (`e480535`)
- Starting point: [kindlingai/recipes](https://github.com/kindlingai/recipes) `glm-5.3/dgx-spark/4x/exlr8-tessera`

## Topology
4x DGX Spark (GB10, 128 GB unified), TP4 (`--moe tp`), all-reduce `--sums arx --sum-wire fp8` over **dual-rail RoCE**
(CX7, two HCAs `rocep1s0f1,roceP2p1s0f1`, 2x 100 GbE via a CRS504). Rank 0 is the API head.
Weights live on one node and are NFS-exported (NFSv4.2, TCP) over the fabric to the other three.

## Launch
`scripts/tess_up.sh <rank> [manifest]` on every node (ranks 1..3 first, rank 0 last). Env knobs: `CTX`, `KV`, `SLOTS`, `EXTRA`, `M`, `DRAFT`.
Current best line (rank 0):
```
tesserax --model <v1.0+kfly view> serve --manifest bit280-spine-aware --moe tp --sums arx --sum-wire fp8 --kv-dtype fp8 \
  --max-model-len 786432 --kv-cache-tokens 786432 --slots 8 --max-batch-rows 8192 --reuse-prefix \
  --sampling-defaults model --draft auto --vision-path <vision> --spec-adaptive --mtp auto --reads direct --read-threads 16 \
  --shape fast_mla_attend:fp8_q=1 --shape fast_mla_attend_64:fp8_q=1,rows=64..16384 \
  --shape trellis_turned:mx8_f16=1,rows=64..16384 --shape trellis_mma:mx8_f16=1,rows=64..16384 \
  --shape picked_trellis_moe_prefill:mx8_f16=1 --kernel-cache <dir> --verbs rocep1s0f1,roceP2p1s0f1 \
  --peers <r0>:29500,<r1>:29500,<r2>:29500,<r3>:29500 --rank N [--host 0.0.0.0 --port 8100]
```

## Workload we tune for
An agent harness (Hermes) with a **256K (262,144-token) context window per agent**: mostly **1-2 concurrent chats with long prompts** (p50 ~93K, p90 ~239K),
heavy prefix reuse across turns, long tool-call loops. Single-stream decode and warm-turn TTFT matter most.

## Results so far (decode tok/s, `scripts/bench.py`, thinking off, temp 0, 700 tok)
| config | C1 code | C1 prose | C1 JSON | C2 agg | C4 agg | C8 agg |
|---|---|---|---|---|---|---|
| Reference: our gr8 v1.8.0 + DSpine2 drafter, bit280, 1M ctx | **94.5** | **43.9** | **91.1** | 79 | 108 | 151 |
| Tessera bit387 160K, stock recipe | 71.9 | 30.0 | 65.8 | 95.3 | 137.2 | 171.4 |
| + `--spec-adaptive` | 70.5 | 32.7 | 60.1 | **117.3** | **141.2** | **208.7** |
| qh280 512K + spec-adaptive | 27.3 | 34.8 | 31.5 | 43.6 | 58.8 | 90.5 |
| qh280 512K, no drafter | 26.4 | 25.7 | 25.7 | | | |
| bit280-spine-aware 768K + spec-adaptive | 81.4 | 33.9 | 76.8 | 110.6 | 171.0 | 225.7 |
| **+ `--mtp auto` (kfly+MTP dual selector) — current default** | **87.6** | 34.0 | 77.1 | **139.6** | 170.0 | 238.6 |
| + `--mtp 3` instead (concurrency-tuned) | 87.8 | 17.6 (!) | 79.4 | 160.2 | 204.7 | 253.9 |

## Findings
1. **Load time:** default mmap reads over NFS took ~24 min cold. `--reads direct --read-threads 16` → **~115 s**.
2. **`--spec-adaptive`** is a big multi-stream win (+23% C2, +22% C8), neutral at C1.
3. **Kernel tuner (`tesserax tune --target decode`, no spec):** 11 trials, all rejected (0-11% slower). Kindling's GB10 defaults look at the optimum. (`tune` refuses to run on a speculative server.)
4. **qh280 @ 1M ctx, 8 slots → NVRM OOM** after load. 512K fits with ~20 GB MemAvailable/node.
5. **qh280 + kfly collapses (27 tok/s C1 code).** qh280's *base* decode is fine (26.4 vs 23.3 bit387, no drafter) — kfly taps target hidden layers, and the kfly repo ships `exlr8-manifest-bit280-spine-aware` which keeps the tapped layers at higher precision. qh280 re-quantizes them, so acceptance dies. **Use `bit280-spine-aware` with kfly.**
6. **bit280-spine-aware @ 768K ctx, 8 slots** fits with ~7-9 GB MemAvailable/node. C1 code 81.4, C8 226 tok/s.

7. **`--mtp auto`** (MTP layer 78, depth 15, alongside kfly) is a free win: C1 code +8%, C2 +26%. **`--mtp 3`** wins concurrency (C4 205, C8 254) but halves prose (17 vs 34) — fixed depth wastes verify on low-acceptance text.
8. **1M ctx OOMs even at 4 slots** — the KV pool size, not slot count, is the limit. 768K is the ceiling at FP8 KV. Our agents only need **256K per request**, so the 768K pool is shared prefix/KV room across slots; the next step is re-sizing `--max-model-len 262144` and spending the freed memory (more KV pool for cross-session reuse, or a higher-precision manifest).
9. **Hermes-shaped long prompts (`scripts/longctx.py`, synthetic tool logs + needle):** 97K cold prefill 1,315 tok/s, 222K 1,152 tok/s; **warm follow-up TTFT 1.3 s at 222K** (prefix reuse 99.8%); needle found both times.

## Open questions for reviewers
- With a hard **256K per-request** cap: best use of the freed memory on 4x GB10 — larger shared KV pool (`--kv-cache-tokens` > max-model-len), more slots, or spending it on a bigger manifest (bit322/bit387-class) while keeping the kfly spine-aware pairing?
- Closing the **C1 gap** vs gr8: gr8's lead comes from a DSpine2 drafter + n-gram/prompt-lookup drafting. Best way to add these to Tessera's `DualSelector` (`engine/speculate/src/dual.rs`)?
- kfly on qh280: is acceptance expected to drop, and is there a qh-paired drafter?
- 1M context on 4x GB10 with qh280: `--kv-dtype int4`/`nvfp4`, fewer slots, or `--kv-store` SSD tier?
- `lowering fell off fast path (149 fallback sites ... prefill rows=8192)` — worth chasing?
- Any reason to prefer `--sums grid/p2p` over `arx` on dual-rail RoCE?

License: MIT (scripts/docs only). Weights are under their own upstream licenses.

## Status, log and next tests
See [NEXT.md](NEXT.md) (status + ranked next tests) and [LOG.md](LOG.md) (every experiment). Engine patches in `patches/`.
