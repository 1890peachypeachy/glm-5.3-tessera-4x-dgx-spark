"""Offline fixtures only. No sockets and no evaluation of model output."""
import unittest
from unittest.mock import patch
import bench as b


def fixture(parts, finish='stop', tokens=21):
    events = [{'choices':[dict(delta=d)]} for d in parts]
    events += [dict(choices=[dict(delta={},finish_reason=finish)]), dict(usage=dict(prompt_tokens=tokens, completion_tokens=9))]
    return [b'data: '+b.dump(x).encode() for x in events]+[b'data: [DONE]']


class Tests(unittest.TestCase):
    def setUp(self):
        block = patch('socket.socket', side_effect=AssertionError('network forbidden'))
        block.start()
        self.addCleanup(block.stop)

    def test_contract(self):
        self.assertFalse(b.matches('{"x":0}', {'x':False}))
        self.assertFalse(b.matches('{"x":1,"x":2}', {'x':2}))
        self.assertFalse(b.matches('[] trailing', []))
        for parts in [fixture([{'content':'ok'}])[:-1],fixture([{'reasoning':'x'}]),fixture([{'reasoning_content':'x'}])]:
            with self.assertRaises(ValueError):
                b.stream(parts)
        for _, batches in b.plan('quality',1,1):
            c = batches[0][0]
            row = b.stream(fixture([dict(content='wrong')]))
            self.assertFalse(b.score(c,row,True))
            row['text'] = c['answer'] if isinstance(c['answer'],str) else b.dump(c['answer'])
            self.assertTrue(b.score(c,row,False))
            row['finish'] = 'length'
            self.assertFalse(b.score(c,row,False))

    def test_calls(self):
        seen = set()
        for _, batches in b.plan('quality', 1, 1):
            c = batches[0][0]
            if c['kind'] != 'tool':
                continue
            args = b.dump(c['args'])
            seen.add((c['name'],args))
            def send(path, body):
                if len(body['messages']) == 2:
                    return b.stream(fixture([dict(tool_calls=[dict(index=0,id='abc',function=dict(name=c['name'],arguments=args[:5]))]),
                                             dict(tool_calls=[dict(index=0,function=dict(arguments=args[5:]))])], 'tool_calls'))
                self.assertEqual(body['messages'][-1], dict(role='tool',tool_call_id='abc',content=b.dump(c['answer'])))
                return b.stream(fixture([dict(content=b.dump(c['answer']))]))
            t = b.turn(c,send)
            self.assertTrue(t['correct'])
            row = t['steps'][0]
            row['calls'] *= 2
            self.assertFalse(b.score(c,row,True))
            row['calls'].pop()
            row['calls'][0]['function']['arguments'] = '{}'
            self.assertFalse(b.score(c,row,True))
        self.assertEqual(len(seen),50)

    def test_wave(self):
        for n in (1,3,8):
            waves = list(b.plan('C'+str(n),1,1))
            self.assertEqual([len(j) for _,j in waves], [n]*4)
            jobs = [[batch[-1]] for batch in waves[1][1]]
            answers = {c['prompt']:c['answer'] for c, in jobs}
            for extra in (1,0):
                def send(path,body=None):
                    if path == '/v1/models':
                        return b.dump({'data':[{'id':b.MODEL}]})
                    if path == '/metrics':
                        count = 0 if not calls else n+extra
                        calls.append(1)
                        return f'tessera:chat_requests_total {count}\ntessera:requests_running 0\ntessera:requests_waiting 0'
                    return b.stream(fixture([dict(content=answers[body['messages'][1]['content']])]))
                calls = []
                row = b.wave('tessera',jobs,send)
                self.assertEqual(row['traffic_ok'],not extra)
                self.assertTrue(row['correct'])
                self.assertEqual(row['expected'],n)
                self.assertAlmostEqual(row['aggregate']*row['wall'],9*n)
        self.assertEqual(b.metrics('gr8','vllm:request_success_total{reason="stop"} 4\nvllm:request_success_total{reason="length"} 2\nvllm:num_requests_running 1\nvllm:num_requests_waiting 0'),(6,1,0))

    def test_long(self):
        for name,(n,size) in b.LONG.items():
            _,jobs = next(b.plan(name,2,1))
            self.assertEqual(len({c['prefix'] for c, in jobs}),n)
            for c, in jobs:
                for k,v in c['answer'].items():
                    self.assertIn('Record '+k+': '+v,c['prompt'])
                for delta in (-1,0):
                    t = b.turn(c,lambda *_: b.stream(fixture([dict(content=b.dump(c['answer']))],tokens=size+delta)))
                    self.assertEqual(t['steps'][0]['size_ok'],delta==0)
                    self.assertTrue(t['correct'])


if __name__ == '__main__':
    unittest.main()