# GLM-5.3 on four DGX Sparks (GB10)

**Verified December 12, 2026: p10 dual.** The `glm53-tessera` lane uses KFly with automatic MTP, a 262,144-token per-request cap, 655,360 pooled FP8 KV tokens, eight slots and 8,192 batch rows. Eight slots do not imply eight simultaneous full-length requests. This is full GLM-5.3 despite the historical client alias `GLM-5.3-Flash-EXL3`.

## Reproducing the p10 argument list

[Portable profile](recipes/p10-dual.json) · [Measured results and limits](LOG.md#p10-dual-on-four-sparks) · [Next tests](NEXT.md)

- **Engine:** build the CUDA-enabled `tesserax` from [Kindling's pinned source](https://github.com/kindlingai/tessera/tree/8bb206272586e09e8285208225b5006d2e11c4f3) with [0004 solo-peer](patches/0004-solo-peer-lab.patch) only. In a clean checkout of that commit, run `git apply --check` and then `git apply` with the path to that patch before building. Use the same build on all four ranks. `p10` is our build label, not an upstream release. Stock 0.7.0, the experimental picker and fixed-depth MTP are not this baseline.
- **Model:** `kindlingai/glm-5.3-exlr8-k2-k3-k4` v1.0 with the `kindlingai/glm-5.3-kfly` overlay. Keep the paired vocabulary, drafter and `bit280-spine-aware` manifest together. Supply `kindlingai/glm-5.3-vision` separately.
- **Transport:** tensor parallel over four ranks, ARX with FP8 wire format and two active RoCE rails per node.

Inspect all four argument vectors offline from the repository root:

```sh
python3 -B scripts/p10_plan.py
python3 -B scripts/test_p10_plan.py
```

The JSON is a portable argument template, **not** a native Tessera TOML recipe or a deployment controller. The first command prints one JSON array per rank in launch order, without starting anything. Map each remaining placeholder to one argument in your own supervisor: `P10_BIN` (patched executable), `MODEL` (overlay directory), `VISION`, `KERNEL_CACHE`, `VERBS` (two comma-separated device names), `PEERS` (four comma-separated host:port entries in the same rank order everywhere), and `PRIVATE_BIND` (head's private interface address only). Do not use a wildcard bind. No binaries, model assets, environment snapshots, host inventory or dashboard software are included.

## Verified dashboard lifecycle

1. In SparksDash Overview, use **glm53-tessera**, not the older TensorFold entry. Only one engine can occupy the four GPUs. If another lane owns them, drain it, **Pull down**, and wait for verified release on all four nodes.
2. **Put up** starts ranks 0, 1, 2, 3 in order. Rank 0 alone serves on the private interface at port 8888. A preflight pass checks assets, not availability. Wait for the job to finish: four owned ranks, model listing and a non-thinking chat canary returning 4 for 2 + 2. An ownership indicator alone does not establish readiness.
3. **Pull down** requires zero running and waiting requests. The controller retires the owned head first, waits for process teardown and checks all GPUs are free. If verification fails, inspect ownership before retrying; never start a second engine to recover.

The lifecycle above was exercised through the dashboard backend. The profile only captures the model arguments. The original `scripts/tess_up.sh` is a historical lab launcher with site-specific defaults and process cleanup; do not use it to reproduce the managed lane.

## Historical experiments

### Original 0.7.0 stack
- Engine: [kindlingai/tessera](https://github.com/kindlingai/tessera) v0.7.0 (`99820fc1`), prebuilt `tesserax-linux-arm64`
- Weights: `kindlingai/glm-5.3-exlr8-k2-k3-k4` tag **v1.0** (`52099cbcee`), manifests `bit387` and `qh280`
- Drafter: `kindlingai/glm-5.3-kfly` (`6392786`) — note it ships its own paired `dense/exlr8-vocab.safetensors`;
  `scripts/mk_overlay.sh` builds a zero-copy symlink view (base weights + kfly vocab + `drafter/`)
- Vision: `kindlingai/glm-5.3-vision` (`e480535`)
- Starting point: [kindlingai/recipes](https://github.com/kindlingai/recipes) `glm-5.3/dgx-spark/4x/exlr8-tessera`

### Original topology
4x DGX Spark (GB10, 128 GB unified), TP4 (`--moe tp`), all-reduce `--sums arx --sum-wire fp8` over **dual-rail RoCE**
(CX7, two HCAs `rocep1s0f1,roceP2p1s0f1`, 2x 100 GbE via a CRS504). Rank 0 is the API head.
Weights live on one node and are NFS-exported (NFSv4.2, TCP) over the fabric to the other three.

## Workload we tune for
An agent harness (Hermes) with a **256K (262,144-token) context window per agent**: mostly **1-2 concurrent chats with long prompts** (p50 ~93K, p90 ~239K),
heavy prefix reuse across turns, long tool-call loops. Single-stream decode and warm-turn TTFT matter most.

## Original 0.7.0 results (decode tok/s, `scripts/bench.py`, thinking off, temp 0, 700 tok)
| config | C1 code | C1 prose | C1 JSON | C2 agg | C4 agg | C8 agg |
|---|---|---|---|---|---|---|
| Reference: our gr8 v1.8.0 + DSpine2 drafter, bit280, 1M ctx | **94.5** | **43.9** | **91.1** | 79 | 108 | 151 |
| Tessera bit387 160K, stock recipe | 71.9 | 30.0 | 65.8 | 95.3 | 137.2 | 171.4 |
| + `--spec-adaptive` | 70.5 | 32.7 | 60.1 | **117.3** | **141.2** | **208.7** |
| qh280 512K + spec-adaptive | 27.3 | 34.8 | 31.5 | 43.6 | 58.8 | 90.5 |
| qh280 512K, no drafter | 26.4 | 25.7 | 25.7 | | | |
| bit280-spine-aware 768K + spec-adaptive | 81.4 | 33.9 | 76.8 | 110.6 | 171.0 | 225.7 |
| **+ `--mtp auto` (kfly+MTP dual selector) — initial default** | **87.6** | 34.0 | 77.1 | **139.6** | 170.0 | 238.6 |
| + `--mtp 3` instead (concurrency-tuned) | 87.8 | 17.6 (!) | 79.4 | 160.2 | 204.7 | 253.9 |

## Original findings (0.7.0)
1. **Load time:** default mmap reads over NFS took ~24 min cold. `--reads direct --read-threads 16` → **~115 s**.
2. **`--spec-adaptive`** is a big multi-stream win (+23% C2, +22% C8), neutral at C1.
3. **Kernel tuner (`tesserax tune --target decode`, no spec):** 11 trials, all rejected (0-11% slower). Kindling's GB10 defaults look at the optimum. (`tune` refuses to run on a speculative server.)
4. **qh280 @ 1M ctx, 8 slots → NVRM OOM** after load. 512K fits with ~20 GB MemAvailable/node.
5. **qh280 + kfly collapses (27 tok/s C1 code).** qh280's *base* decode is fine (26.4 vs 23.3 bit387, no drafter) — kfly taps target hidden layers, and the kfly repo ships `exlr8-manifest-bit280-spine-aware` which keeps the tapped layers at higher precision. qh280 re-quantizes them, so acceptance dies. **Use `bit280-spine-aware` with kfly.**
6. **bit280-spine-aware @ 768K ctx, 8 slots** fits with ~7-9 GB MemAvailable/node. C1 code 81.4, C8 226 tok/s.

7. **`--mtp auto`** (MTP layer 78, depth 15, alongside kfly) is a free win: C1 code +8%, C2 +26%. **`--mtp 3`** wins concurrency (C4 205, C8 254) but halves prose (17 vs 34) — fixed depth wastes verify on low-acceptance text.
8. **1M ctx OOMs even at 4 slots** — the KV pool size, not slot count, is the limit. 768K is the ceiling at FP8 KV. Our agents only need **256K per request**, so the 768K pool is shared prefix/KV room across slots; the next step is re-sizing `--max-model-len 262144` and spending the freed memory (more KV pool for cross-session reuse, or a higher-precision manifest).
9. **Hermes-shaped long prompts (`scripts/longctx.py`, synthetic tool logs + needle):** 97K cold prefill 1,315 tok/s, 222K 1,152 tok/s; **warm follow-up TTFT 1.3 s at 222K** (prefix reuse 99.8%); needle found both times.

## Original questions for reviewers
- With a hard **256K per-request** cap: best use of the freed memory on 4x GB10 — larger shared KV pool (`--kv-cache-tokens` > max-model-len), more slots, or spending it on a bigger manifest (bit322/bit387-class) while keeping the kfly spine-aware pairing?
- Closing the **C1 gap** vs gr8: gr8's lead comes from a DSpine2 drafter + n-gram/prompt-lookup drafting. Best way to add these to Tessera's `DualSelector` (`engine/speculate/src/dual.rs`)?
- kfly on qh280: is acceptance expected to drop, and is there a qh-paired drafter?
- 1M context on 4x GB10 with qh280: `--kv-dtype int4`/`nvfp4`, fewer slots, or `--kv-store` SSD tier?
- `lowering fell off fast path (149 fallback sites ... prefill rows=8192)` — worth chasing?
- Any reason to prefer `--sums grid/p2p` over `arx` on dual-rail RoCE?

License: MIT (scripts/docs only). Weights are under their own upstream licenses.

## Status, log and next tests
See [NEXT.md](NEXT.md) (status + ranked next tests) and [LOG.md](LOG.md) (every experiment). Engine patches in `patches/`.
