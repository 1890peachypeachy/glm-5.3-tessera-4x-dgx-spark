#!/usr/bin/env python3
"""Spec acceptance + per-step time, short vs long context. Usage: accept.py <host:port>"""
import json, re, sys, time, urllib.request, subprocess
H = sys.argv[1]; B = f'http://{H}/v1'
def met():
    t = urllib.request.urlopen(f'http://{H}/metrics', timeout=10).read().decode()
    g = lambda k: float((re.search(rf'^tessera:{k} ([0-9.e+]+)', t, re.M) or [0, 0])[1])
    return {k: g(k) for k in ['spec_accepted_tokens_total', 'spec_draft_tokens_total', 'spec_verify_steps_total', 'dfly_accepted_total', 'dfly_drafted_total', 'dfly_emitted_total']}
def gen(msgs, n):
    body = json.dumps({'model': 'GLM-5.3-Flash-EXL3', 'max_tokens': n, 'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False}, 'messages': msgs}).encode()
    t0 = time.time(); d = json.loads(urllib.request.urlopen(urllib.request.Request(B + '/chat/completions', body, {'content-type': 'application/json'}), timeout=1800).read())
    return time.time() - t0, d['usage']['completion_tokens']
corpus = open(__file__.rsplit('/', 1)[0] + '/corpus.txt').read()
ask = 'Reproduce the first 120 lines of Python code from the first tool result above, adding a short comment above every function. Output only code.'
for name, ctx in [('short', corpus[:4000]), ('82K', corpus[:300000])]:
    m = [{'role': 'system', 'content': 'You are Hermes.\n' + ctx}, {'role': 'user', 'content': ask}]
    gen(m, 4)  # prefill / warm the prefix
    a = met(); dt, n = gen(m, 600); b = met()
    d = {k: b[k] - a[k] for k in a}
    steps = d['spec_verify_steps_total'] or 1
    print(name, f'{n} tok {dt:.1f}s = {n/dt:.1f} tok/s', f"accept {d['spec_accepted_tokens_total']/max(d['spec_draft_tokens_total'],1):.2f}",
          f"tok/step {n/steps:.2f}", f"ms/step {1000*dt/steps:.1f}", 'raw', {k: int(v) for k, v in d.items() if v})
