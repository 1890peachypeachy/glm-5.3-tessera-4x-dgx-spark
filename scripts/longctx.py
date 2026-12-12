#!/usr/bin/env python3
"""Hermes-shaped test: big agent-like prompt, cold turn then warm follow-up turn. Usage: longctx.py <base_url> <approx_tokens> [label]"""
import json, sys, time, urllib.request, random
URL = sys.argv[1].rstrip('/') + '/chat/completions'; N = int(sys.argv[2]); LABEL = sys.argv[3] if len(sys.argv) > 3 else ''
random.seed(N)
words = 'agent tool result file path config server request token model cache prefix session error retry node lane'.split()
def block(i):
    return f'### tool_result {i}\n' + ' '.join(f'{random.choice(words)}{random.randint(0,999)}' for _ in range(180)) + '\n'
corpus = open(__file__.rsplit('/',1)[0] + '/corpus.txt').read()
ctx = corpus[:int(N * 3.6)]
needle = 'The deploy password for lane orchid is MAGENTA-4471.'
mid = len(ctx) // 2; ctx = ctx[:mid] + '\n' + needle + '\n' + ctx[mid:]
sys_p = 'You are Hermes, a careful agent. Use the tool results below.\n' + ctx
def turn(msgs, n=300):
    body = json.dumps({'model': 'GLM-5.3-Flash-EXL3', 'max_tokens': n, 'stream': True, 'temperature': 0,
        'chat_template_kwargs': {'enable_thinking': False}, 'stream_options': {'include_usage': True}, 'messages': msgs}).encode()
    t0 = time.time(); first = None; toks = 0; ptok = 0; cached = None; text = ''
    with urllib.request.urlopen(urllib.request.Request(URL, body, {'content-type': 'application/json'}), timeout=1800) as r:
        for line in r:
            if not line.startswith(b'data: ') or line.strip() == b'data: [DONE]': continue
            d = json.loads(line[6:])
            if d.get('usage'):
                u = d['usage']; toks = u['completion_tokens']; ptok = u['prompt_tokens']
                cached = (u.get('prompt_tokens_details') or {}).get('cached_tokens')
            for c in d.get('choices', []):
                dl = c.get('delta', {}); s = dl.get('content') or dl.get('reasoning_content') or ''
                if s and first is None: first = time.time()
                text += dl.get('content') or ''
    t1 = time.time()
    return dict(prompt=ptok, cached=cached, ttft=round(first - t0, 2), prefill_tps=round(ptok / (first - t0)), dec=round((toks - 1) / max(t1 - first, 1e-6), 1), text=text[:120])
m = [{'role': 'system', 'content': sys_p}, {'role': 'user', 'content': 'What is the deploy password for lane orchid? Answer in one line.'}]
a = turn(m); print(LABEL, 'cold', a, flush=True)
m += [{'role': 'assistant', 'content': a['text']}, {'role': 'user', 'content': block(99999) + 'Now rewrite the first Python function in the tool results above with full type hints and docstrings. Output the full code.'}]
b = turn(m, 600); print(LABEL, 'warm', b, flush=True)
