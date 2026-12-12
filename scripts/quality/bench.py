#!/usr/bin/env python3
"""Synthetic Hermes-style benchmark. Network disabled unless --live is explicit."""
import argparse
PORT = 8100
import concurrent.futures as cf
import hashlib
import http.client
import json
import random
import statistics
import threading
import time
from pathlib import Path

clock = time.monotonic
MODEL = 'GLM-5.3-Flash-EXL3'
LONG = {'recall': (1, 100000), '2x240k': (2, 240000), '3x200k': (3, 200000), '4x128k': (4, 128000)}
STAGES = ['smoke', 'quality', 'C1', 'C3', 'C8', *LONG]


def dump(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(x):
    return hashlib.sha256(dump(x).encode()).hexdigest()


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError('duplicate key')
    return dict(pairs)


def matches(text, expected):
    try:
        return dump(json.loads(text, object_pairs_hook=unique)) == dump(expected)
    except (ValueError, TypeError, RecursionError):
        return False


# Adapted from spark-bench/scripts/toolbench.py; no tool dispatch or external data.
NAMES = ['get_weather', 'lookup_book', 'count_items', 'read_stop', 'find_room']
FIELDS = [('city', 'units'), ('title', 'edition'), ('color', 'bin'), ('route', 'position'), ('building', 'floor')]
TOOLS = []
for i, (key, arg) in enumerate(FIELDS):
    props = {key: {'type': 'string'}, arg: {'type': 'integer'} if i else {'type': 'string', 'enum': ['c', 'f']}}
    TOOLS.append(dict(type='function', function=dict(name=NAMES[i], description='Read a fictional record and return its label.',
                 parameters=dict(type='object', properties=props, required=[key, arg], additionalProperties=False))))


def case(kind, i, tag):
    prefix = digest([tag, kind, i])[:12]
    n = i + 3
    spec = dict(kind=kind, index=i, prefix=prefix)
    if kind == 'tool':
        k, j = i % 5, i // 5
        a, b = FIELDS[k]
        v = ['Sapporo', 'Moon Lake', 'blue', 'R', 'Oak'][k] + '-' + str(j)
        w = 'cf'[j % 2] if not k else j + 1
        subject = ['weather', 'book', 'item count', 'transit stop', 'room'][k]
        prompt = f'Look up the {subject} for {a} "{v}" and {b} {w}. Call exactly one matching tool, no prose. Then return only the JSON object with the label from its result.'
        spec.update(name=NAMES[k], args={a: v, b: w})
        answer = {'label': digest(['fixture', prefix])[:10]}
    elif kind == 'json':
        prompt = f'Only JSON: id (string "00{i}"), active (boolean false), values (sort [{n},-1,0,{n}] ascending, keep duplicates). No other keys.'
        answer = {'id': f'00{i}', 'active': False, 'values': [-1, 0, n, n]}
    elif kind == 'code':
        prompt = f'Complete Python function def select(xs): to return a list of x squared for x in xs divisible by {n}. Use exactly one return list comprehension with variable x, x*x, and predicate x % {n} == 0. Output the return line only, no fences.'
        answer = f'return [x*x for x in xs if x % {n} == 0]'
    else:
        prompt = f'{n} boxes each contain {n+2} beads. Remove two beads from each box and give away one whole remaining box. Split the rest evenly between two people. How many per person? Only the integer.'
        answer = str(n * (n - 1) // 2)
    return dict(spec, prompt=prompt, answer=answer)


def long_case(i, stage, tag, scale):
    target = LONG[stage][1]
    prefix = digest([tag, stage, i])[:12]
    rng = random.Random(prefix)
    words = ' red blue green yellow white black brown small big tall tree lake river book road sky moon sea apple stone day night hill cloud'.split()
    filler = rng.choices(words, k=int(target * scale))
    answer = {}
    for key, pct in zip('ABC', (5, 50, 95)):
        answer[key] = digest([prefix, key])[:10]
        filler[len(filler)*pct//100] = f'\nRecord {key}: {answer[key]}\n'
    prompt = ' '.join(filler) + '\nReturn only a JSON object mapping A, B, C to their exact record strings.'
    return dict(kind='recall', prefix=prefix, index=i, prompt=prompt, answer=answer, target=target)


def plan(stage, run, scale):
    tag = [run, stage]
    kinds = ['tool', 'json', 'code', 'reason']
    if stage in LONG:
        yield stage, [[long_case(i, stage, tag, scale)] for i in range(LONG[stage][0])]
    elif stage.startswith('C'):
        for rep in range(4):
            yield 'warmup' if not rep else f'trial{rep}', [
                [case(k, 10*i + rep, [tag, rep]) for k in kinds] for i in range(int(stage[1:]))]
    else:
        for k in kinds:
            for i in range(1 if stage == 'smoke' else (50 if k == 'tool' else 10)):
                yield f'{k}-{i}', [[case(k, i, tag)]]


def payload(c, history):
    msgs = [dict(role='system', content=c['prefix']+' Synthetic exercise. Follow the requested format.'),
            dict(role='user', content=c['prompt'])] + history
    body = dict(model=MODEL, messages=msgs, temperature=0, max_tokens=192, stream=True,
                stream_options={'include_usage': True}, chat_template_kwargs={'enable_thinking': False})
    if c['kind'] == 'tool':
        body.update(tools=TOOLS, tool_choice='auto')
    return body


def request(path, body=None):
    conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=1200 if body else 5)
    try:
        conn.request('POST' if body else 'GET', path, dump(body).encode() if body else None, {'Content-Type': 'application/json'})
        with conn.getresponse() as res:
            if res.status != 200:
                raise RuntimeError(f'{path} HTTP {res.status}')
            return stream(res) if body else res.read().decode()
    finally:
        conn.close()


def stream(lines):
    calls, times, parts, usage, finish = {}, [], [], {}, None
    for line in lines:
        if not line.startswith(b'data:'):
            continue
        if line[5:].strip() == b'[DONE]':
            break
        event = json.loads(line[5:])
        if 'error' in event:
            raise ValueError('stream error')
        usage = event.get('usage') or usage
        for ch in event.get('choices') or []:
            d = ch.get('delta') or {}
            if d.get('reasoning') or d.get('reasoning_content') or ch.get('index', 0) != 0:
                raise ValueError('thinking or multiple choices')
            finish = ch.get('finish_reason') or finish
            if d.get('content') or d.get('tool_calls'):
                times.append(clock())
            parts.append(d.get('content') or '')
            for delta in d.get('tool_calls') or []:
                call = calls.setdefault(delta.get('index', 0), dict(id='', type='function', function=dict(name='', arguments='')))
                if delta.get('type') not in (None, 'function'):
                    raise ValueError('bad type')
                call['id'] += delta.get('id') or ''
                for key in ('name', 'arguments'):
                    call['function'][key] += (delta.get('function') or {}).get(key) or ''
    else:
        raise ValueError('missing DONE')
    if not times or not finish or (usage.get('completion_tokens_details') or {}).get('reasoning_tokens'):
        raise ValueError('empty, incomplete or thinking')
    if min(usage['prompt_tokens'], usage['completion_tokens']) <= 0:
        raise ValueError('invalid usage')
    return dict(text=''.join(parts), calls=list(calls.values()), finish=finish, first=times[0], last=times[-1],
                max_gap=max((b-a for a,b in zip(times, times[1:])), default=0), usage=usage)


def score(c, row, initial):
    text, calls = row['text'].strip(), row['calls']
    if initial and c['kind'] == 'tool':
        return (row['finish'] == 'tool_calls' and not text and len(calls) == 1 and bool(calls[0]['id'].strip())
                and calls[0]['function']['name'] == c['name'] and matches(calls[0]['function']['arguments'], c['args']))
    if row['finish'] != 'stop' or calls:
        return False
    if c['kind'] == 'code':
        return '\n' not in text and ' '.join(text.split()).replace(' * ', '*') == c['answer']
    return text == c['answer'] if c['kind'] == 'reason' else matches(text, c['answer'])


def turn(c, send):
    history, rows = [], []
    result = dict(kind=c['kind'], index=c['index'], steps=rows, correct=False, start=clock())
    try:
        for step in range(2 if c['kind'] == 'tool' else 1):
            start = clock()
            row = send('/v1/chat/completions', payload(c, history))
            rows.append(row)
            row.update(start=start, end=clock(), ttft=row['first']-start)
            row['pass'] = score(c, row, not step)
            if 'target' in c:
                actual = row['usage']['prompt_tokens']
                row['target'] = c['target']
                row['size_ok'] = c['target'] <= actual <= c['target'] * 1.01
            if not row['pass']:
                break
            if not step and c['kind'] == 'tool':
                history = [dict(role='assistant', content=None, tool_calls=row['calls']),
                           dict(role='tool', tool_call_id=row['calls'][0]['id'], content=dump(c['answer']))]
        else:
            result['correct'] = True
    except Exception as exc:
        result['error'] = type(exc).__name__ + (str(exc) if isinstance(exc, RuntimeError) else '')
    result['wall'] = clock()-result['start']
    return result


def metrics(arm, text):
    names = ('tessera:chat_requests_total', 'tessera:requests_running', 'tessera:requests_waiting') if arm == 'tessera' else (
        'vllm:request_success_total', 'vllm:num_requests_running', 'vllm:num_requests_waiting')
    vals = {}
    for line in text.splitlines():
        key = line.split('{')[0].split(' ')[0]
        if key in names:
            vals[key] = vals.get(key, 0) + int(float(line.split()[-1]))
    return tuple(vals[k] for k in names)


def identity(send):
    data = json.loads(send('/v1/models'))['data']
    model = next({k: x.get(k) for k in ('id','owned_by','root','max_model_len')} for x in data if x['id'] == MODEL)
    if send is request:
        # Run directly on the head. Tessera stamps created on every GET.
        sockets = [l.split() for family in ('tcp','tcp6') for l in Path('/proc/net/'+family).read_text().splitlines()[1:]
                   if l.split()[3] == '0A' and int(l.split()[1].split(':')[1],16) == PORT]
        if len(sockets) != 1 or not sockets[0][1].startswith('0100007F:'):
            raise RuntimeError('expected one local benchmark listener')
        model['inode'] = sockets[0][9]
    return model


def wave(arm, jobs, send=request):
    def sample():
        return metrics(arm, send('/metrics'))
    server = identity(send)
    before, r, w = sample()
    if r or w:
        raise RuntimeError('busy before wave')
    barrier = threading.Barrier(len(jobs))
    def worker(batch):
        barrier.wait(10)
        start = clock()
        tasks = []
        for c in batch:
            tasks.append(turn(c, send))
            if 'error' in tasks[-1]:
                break
        return dict(start=start, end=clock(), tasks=tasks)
    peak = running = 0
    previous = before
    reset = False
    with cf.ThreadPoolExecutor(len(jobs)) as pool:
        futures = [pool.submit(worker, batch) for batch in jobs]
        while True:
            count, r, w = sample()
            reset |= count < previous
            previous = count
            running, peak = max(running, r), max(peak, r+w)
            if not cf.wait(futures, timeout=.1).not_done:
                break
        agents = [f.result() for f in futures]
    tasks = [t for agent in agents for t in agent['tasks']]
    rows = [row for t in tasks for row in t['steps']]
    for _ in range(30):
        after, r, w = sample()
        reset |= after < previous
        previous = after
        if not r+w and after-before >= len(rows):
            break
        time.sleep(.1)
    wall = max(a['end'] for a in agents)-min(a['start'] for a in agents)
    ok = (not reset and not r+w and peak <= len(jobs) and after-before == len(rows)
          and not any('error' in t for t in tasks) and server == identity(send))
    correct = all(t['correct'] for t in tasks)
    size_ok = all(row.get('size_ok', True) for row in rows)
    return dict(server=server, before=before, after=after, drained=not r+w, reset=reset, peak=peak, peak_running=running,
                expected=len(rows), traffic_ok=ok, correct=correct, size_ok=size_ok, agents=agents, wall=wall,
                aggregate=sum(row['usage']['completion_tokens'] for row in rows)/wall,
                first_request_overlap=min((a['tasks'][0]['steps'][0]['last'] for a in agents), default=0)-max(a['tasks'][0]['steps'][0]['first'] for a in agents) if ok else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('arm', choices=['gr8','tessera'])
    p.add_argument('stage', choices=STAGES)
    p.add_argument('--live', action='store_true')
    p.add_argument('--run', type=int, default=1)
    p.add_argument('--scale', type=float, default=1, help='filler words per target token')
    a = p.parse_args()
    if not .5 <= a.scale <= 1.5:
        p.error('scale outside 0.5..1.5')
    global PORT
    PORT = 8899 if a.arm == 'gr8' else 8100
    meta = dict(**vars(a), model=MODEL, endpoint=f'127.0.0.1:{PORT}', source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    print(dump(meta), flush=True)
    scores, walls, hashes = {}, [], []
    for phase, jobs in plan(a.stage, a.run, a.scale):
        key = digest(jobs)
        hashes.append(key)
        if not a.live:
            continue
        result = wave(a.arm, jobs)
        print(dump(dict(phase=phase, fixture=key, **result)), flush=True)
        if not result['traffic_ok'] or not result['size_ok']:
            return 2
        if phase == 'warmup':
            if not result['correct']:
                return 1
            continue
        walls.append(result['wall'])
        for agent in result['agents']:
            for t in agent['tasks']:
                q = scores.setdefault(t['kind'], [0,0])
                q[0] += int(t['correct'])
                q[1] += 1
    print(dump(dict(plan_hash=digest(hashes), waves=len(hashes), passed_total=scores,
                    median_wave_wall=statistics.median(walls) if a.stage.startswith('C') and walls and all(x==y for x,y in scores.values()) else None)), flush=True)
    return int(any(x!=y for x,y in scores.values()))


if __name__ == '__main__':
    raise SystemExit(main())
