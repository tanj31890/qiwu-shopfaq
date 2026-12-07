"""在全部四轮及以上的字段排序题上移除前文，使用同一课程模型重评分。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from runpy import run_path
run_path(str(Path(__file__).resolve().parents[2] / "prepare_layout.py"))["prepare"]()

import sys

folder = Path(__file__).resolve().parent
app = folder.parents[1] / '商城系统'
sys.path.insert(0, str(app / 'work/v169-model'))
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', CUDA_VISIBLE_DEVICES='-1')
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer
import field_suggestions as fs

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--threads', type=int, default=6)
    args = parser.parse_args()
    panel = json.loads((folder / 'context-input.json').read_bytes())
    base=app/'models/bge-reranker-v2-m3'
    adapter=app/'work/v169-targeted-panel/selected.pt'
    assert hashlib.sha256(adapter.read_bytes()).hexdigest()==panel['adapter_sha256']
    pins=fs.verify_base(base)
    tok=AutoTokenizer.from_pretrained(base,local_files_only=True)
    model=fs.attach_adapter(AutoModelForSequenceClassification.from_pretrained(base,local_files_only=True,num_labels=1),pins,adapter).eval()
    torch.set_num_threads(args.threads)
    results=[]
    with torch.inference_mode():
        for row in panel['rows']:
            current, separator, history=row['query'].replace('。较早或较长来话：','。前文：',1).partition('。前文：')
            assert separator and history
            fields=list(row['candidates'])
            record=dict(id=row['id'], turns=row['turn_count'], gold=row['gold'])
            for name,query in [('full',row['query']),('current',current)]:
                batch=tok([query]*len(fields),list(row['candidates'].values()),padding=True,truncation=True,max_length=256,return_tensors='pt')
                scores=model(**batch).logits.flatten().tolist()
                order=sorted(range(len(fields)),key=lambda i:(-scores[i],fields[i]))
                record[name]=[fields[i] for i in order]
            assert record['full']==row['expected_full'],row['id']
            results.append(record)
    assert len(results)==22
    with args.out.open('x', encoding='utf8') as output:
        json.dump(results, output, ensure_ascii=False, indent=2)
    print({k:sum(r[k][0]==r['gold'] for r in results) for k in ('full','current')})
if __name__=='__main__': main()
