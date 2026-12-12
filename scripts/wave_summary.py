#!/usr/bin/env python3
"""Summarize complete hermes_wave JSONL files only. Do not pool repeated trials."""
import json,sys
from statistics import median
from pathlib import Path

def summarize(lines):
    phases=['solo','mixed','interference','lookup-stable','warm-edit','lookup-rotated']
    if [r['phase'] for r in lines]!=['warmup']+[f'{p}-{i}' for i in range(3) for p in phases]:
        raise ValueError('incomplete or reordered run')
    result={}
    for phase in phases:
        waves=[r for r in lines if r['phase'].rsplit('-',1)[0]==phase]
        stats={}
        for w in waves:
            s=w['streams']
            if len(s)!=(2 if phase in ('mixed','interference') else 1): raise ValueError('missing stream')
            if phase=='mixed' and w['decode_overlap']<=0: raise ValueError('no overlap')
            if phase=='interference' and not s[0]['first']<=s[1]['start']<s[0]['last']: raise ValueError('no interference')
            item=s[-1]
            if phase.startswith('lookup') and not w['correct']: raise ValueError('incorrect lookup')
            if phase=='lookup-stable' or phase=='warm-edit':
                if item['cached'] is None or item['cached']<item['prompt']*.95: raise ValueError('not warm')
            if phase in ('interference','lookup-rotated'):
                if item['cached'] is None or item['cached']>item['prompt']*.01: raise ValueError('not cold')
                stats.setdefault('uncached_per_ttft',[]).append((item['prompt']-item['cached'])/item['ttft'])
            for k,v in [('wall',w['wall']),('ttft_last_stream',item['ttft']),('max_gap_first_stream',s[0]['max_chunk_gap'])]:
                stats.setdefault(k,[]).append(v)
            if phase in ('solo','mixed','warm-edit'):
                if any(x['decode'] is None for x in s): raise ValueError('short output')
                stats.setdefault('aggregate',[]).append(w['aggregate'])
                for j,x in enumerate(s): stats.setdefault(f'decode_{j}',[]).append(x['decode'])
        result[phase]={k:round(median(v),3) for k,v in stats.items()}
    return result

if __name__=='__main__':
    for path in sys.argv[1:]: print(path,json.dumps(summarize([json.loads(x) for x in Path(path).read_text().splitlines()])))
