# Synthetic tool and format checks

Run `python3 -B -m unittest` here. `python3 bench.py tessera quality` prints a deterministic offline plan. Only add `--live` on the isolated Linux serving head after checking the listener, engine, model, available memory and idle traffic. Tessera uses loopback 8100; gr8 uses loopback 8899 (adapter not yet validated live). No tool dispatch or execution of generated code. Keep raw outputs private.

Run smoke first. Inspect failures. Exit 1 signals a scoring miss; exit 2, exceptions or missing summary invalidate the stage. Refuse timings for failed warmup or timed jobs. The scorer intentionally requires exact output formats, not just a correct number somewhere in the answer. C1/C3/C8 use distinct workloads per agent, not a fixed total work comparison. Use identical run numbers and fixture hashes across engines. Long stages require separate approval of capacity, actual token counts, simultaneous residency and overlap checks.

This is a narrow, repetitive, thinking-off API test. It does not evaluate general intelligence or full Hermes behavior.
