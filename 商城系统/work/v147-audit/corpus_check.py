"""Report only aggregate development overlap; the sealed test never enters a training job."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from freeze import HERE,WORK,panel,write

def check(dirs):
    questions={q for group in panel() for arm in group['arms'] for q in [*arm['turns'],*arm.get('reasks',[]),*([arm['supply']] if 'supply' in arm else [])]}
    gold=set(json.loads((HERE/'freeze.json').read_bytes())['facts'])
    output={}
    for d in dirs:
        for p in sorted(d.glob('*.jsonl')):
            raw=p.read_bytes();rows=[json.loads(x) for x in raw.splitlines() if x]
            material=json.dumps(rows,ensure_ascii=False)
            labels={s.removeprefix('PUBLIC/') for r in rows for label in [r.get('gold')] for s in ([label] if isinstance(label,str) else label or [])}
            collisions=sum(q in material for q in questions)
            assert not collisions,p.name
            output[p.relative_to(WORK).as_posix()]={'sha256':sha256(raw).hexdigest(),'rows':len(rows),'exact_sentence_matches':collisions,
                'positively_labelled_shared_fact_ids':len(gold&labels),'sealed_distinct_fact_ids':len(gold)}
    return output

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('data',type=Path,nargs='+');args=p.parse_args()
    assert not args.out.exists()
    write(args.out,check([d.resolve() for d in args.data]))
