"""Replay the released package-semantic development splits with and without neural parsing."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import unicodedata

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
APP=REPO/"商城系统"
WORK=APP/"work"
sys.path[:0]=[str(WORK/"v169-recovery"),str(WORK/"v169-model")]

def key(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text).casefold() if c.isalnum())

def span(text, tags, kind):
    spans=[]; start=None
    for i,tag in enumerate([*tags,0]):
        if tag==kind and start is None:
            start=i
        elif tag!=kind and start is not None:
            spans.append(text[start:i])
            start=None
    return max(spans,key=len,default=None)

def main():
    import torch
    from package_understanding import CHECKPOINT, LABELS, load, parse_package_question
    from field_suggestions import BASE_ENV
    torch.set_num_threads(2)
    base=APP/"models/bge-reranker-v2-m3"
    assert load(base,CHECKPOINT) is not None
    path=REPO/"训练与实验/包装问法/checks/package-training-materials.json"
    raw=path.read_bytes()
    data=json.loads(raw)
    train={key(t) for t,_,_ in data['train']}
    rows=[]; exclusions=Counter()
    seen=set()
    for split in ("short_dev","long_dev"):
        for index,(text,label,tags) in enumerate(data[split]):
            normalized=key(text)
            if normalized in train or normalized in seen:
                exclusions[split]+=1
                continue
            seen.add(normalized)
            expected=(LABELS[label],span(text,tags,1),span(text,tags,2)) if label else (None,None,None)
            item=dict(split=split,index=index,question=text,expected=expected)
            for name in ("syntax","released"):
                if name=="syntax":
                    os.environ.pop(BASE_ENV,None)
                else:
                    os.environ[BASE_ENV]=str(base)
                answer=parse_package_question(text) or {}
                pred=(answer.get("kind"),answer.get("object"),answer.get("unit"))
                if pred[0] not in LABELS[1:]:
                    pred=(None,None,None)
                item[name]=dict(pred=pred,exact=pred==expected,intent=pred[0]==expected[0])
            rows.append(item)
    payload=dict(material_sha256=sha256(raw).hexdigest(),head_sha256=sha256(CHECKPOINT.read_bytes()).hexdigest(),
                 excluded=dict(exclusions),rows=rows,training_rows=len(data["train"]))
    (HERE/"包装语义全开发集.json").write_text(json.dumps(payload,ensure_ascii=False,indent=1),encoding="utf8")
    for split in ("short_dev","long_dev"):
        part=[r for r in rows if r["split"]==split]
        print(split,len(part),{m:sum(r[m]["exact"] for r in part) for m in ("syntax","released")})
if __name__=="__main__":
    main()
