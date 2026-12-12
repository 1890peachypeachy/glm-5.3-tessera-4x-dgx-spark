#!/usr/bin/env python3
"""Save temp-0 outputs (short + 82K copy task, + 82K finish_reason) for lossless checks. Usage: same.py <host:port> <label>"""
import json, sys, urllib.request
H, L = sys.argv[1], sys.argv[2]
corpus = open(__file__.rsplit('/', 1)[0] + '/corpus.txt').read()
ask = 'Reproduce the first 120 lines of Python code from the first tool result above, adding a short comment above every function. Output only code.'
out = {}
for name, ctx in [('short', corpus[:4000]), ('82K', corpus[:300000])]:
    m = [{'role': 'system', 'content': 'You are Hermes.\n' + ctx}, {'role': 'user', 'content': ask}]
    body = json.dumps({'model': 'GLM-5.3-Flash-EXL3', 'max_tokens': 600, 'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False}, 'messages': m}).encode()
    d = json.loads(urllib.request.urlopen(urllib.request.Request(f'http://{H}/v1/chat/completions', body, {'content-type': 'application/json'}), timeout=1800).read())
    c = d['choices'][0]
    out[name] = {'finish': c.get('finish_reason'), 'n': d['usage']['completion_tokens'], 'text': c['message'].get('content') or '', 'reasoning': (c['message'].get('reasoning_content') or '')[:300]}
    print(L, name, out[name]['finish'], out[name]['n'], repr(out[name]['text'][:160]))
json.dump(out, open(f'same-{L}.json', 'w'), indent=1)
