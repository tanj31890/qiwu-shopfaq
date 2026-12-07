"""复算同题排序的对话分层与逐来源剔除分析。输入为图7逐题排名。"""
import argparse
from pathlib import Path
from collections import Counter
import json

folder = Path(__file__).resolve().parent
source = folder / 'field-ranks.json'
rows = json.loads(source.read_text(encoding='utf-8'))
models = ('bm25', 'bge_small', 'frozen_reranker', 'released')
assert len(rows) == len({r['id'] for r in rows}) == 461

def summarize(group):
    hit = [sum(r['ranks'][m] == 1 for r in group) for m in models]
    changes = Counter((r['ranks']['frozen_reranker'] == 1, r['ranks']['released'] == 1) for r in group)
    gain, loss = changes[False, True], changes[True, False]
    assert hit[3] - hit[2] == gain - loss
    return dict(n=len(group), hits=hit, gained=gain, lost=loss,
                delta_pp=100*(gain-loss)/len(group))

groups = {label: summarize([r for r in rows if low <= r['turn_count'] <= high])
          for label,low,high in [('单轮',1,1),('两轮',2,2),('三轮',3,3),('四轮及以上',4,1000)]}
assert sum(g['n'] for g in groups.values()) == len(rows)
held_out = {s: summarize([r for r in rows if r['source'] != s])
            for s in sorted({r['source'] for r in rows})}
result = dict(models=models, pooled=summarize(rows), turns=groups, leave_one_source_out=held_out)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
with args.out.open('x', encoding='utf8') as output:
    json.dump(result, output, ensure_ascii=False, indent=2)
print(groups)
print([round(v['delta_pp'],2) for v in held_out.values()])
