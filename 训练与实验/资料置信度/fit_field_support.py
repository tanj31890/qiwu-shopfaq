"""Reproduce the fitted catalogue confidence weights from grouped cached scores."""
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

from field_support import confidence, features

def views(rows):
    result=[]
    for row in rows:
        for kind in ("full","missing"):
            if kind not in row:
                continue
            answer=row["target"] if kind=="full" else None
            scores=row[kind]
            top=max(scores,key=scores.get)
            result.append((row["family"],answer,top,features(row["question"],sorted(((score,f) for f,score in scores.items()),reverse=True),row["fields"]),kind))
    return result


def fit(rows,features):
    x=[r[3][:features] for r in rows]
    mu=[sum(col)/len(x) for col in zip(*x)]
    sd=[max(.001, math.sqrt(sum((v-m)**2 for v in col)/len(x))) for m,col in zip(mu,zip(*x))]
    data=[([1.,*[(f-m)/s for f,m,s in zip(v,mu,sd)]],int(r[1]==r[2])) for r,v in zip(rows,x)]
    weights=[0.]*(features+1)
    for _ in range(230):
        gradient=[0.]*(features+1)
        for v,y in data:
            z=math.fsum(a*b for a,b in zip(v,weights))
            err=1/(1+math.exp(-z))-y
            for i,f in enumerate(v):
                gradient[i]+=err*f
        weights=[w-.2*(g/len(data)+(.025*w if i else 0)) for i,(w,g) in enumerate(zip(weights,gradient))]
    return dict(mu=mu,sd=sd,weights=weights)


def metrics(rows,values,threshold):
    items=[(r[1],r[2],p>=threshold) for r,p in zip(rows,values,strict=True)]
    return dict(known=sum(a is not None for a,_,_ in items),
                none=sum(a is None for a,_,_ in items),
                correct=sum(a==b and keep for a,b,keep in items),
                wrong_field=sum(a!=b and a is not None and keep for a,b,keep in items),
                unknown_suppressed=sum(a is None and not keep for a,_,keep in items),
                known_abstained=sum(a is not None and not keep for a,_,keep in items))


def select(rows,values):
    """Give false suggestions and rejected correct answers the same unit cost."""
    thresholds=sorted(set(values))+[max(values)+1.]
    def key(threshold):
        report=metrics(rows,values,threshold)
        return report["correct"]+report["unknown_suppressed"]-report["wrong_field"],report["correct"]
    return max(thresholds,key=key)



def parameters(raw, checkpoint_sha):
    train=views(json.loads(raw)["train"])
    folds={r[0]:int.from_bytes(sha256(r[0].encode()).digest()[:4],"big")%5 for r in train}
    predictions={}
    for fold in range(5):
        model=fit([r for r in train if folds[r[0]]!=fold],6)
        predictions.update({i:confidence(model,r[3]) for i,r in enumerate(train) if folds[r[0]]==fold})
    values=[predictions[i] for i in range(len(train))]
    vectors=fit(train,6)
    return dict(version=1,checkpoint_sha256=checkpoint_sha,score_cache_sha256=sha256(raw).hexdigest(),
                threshold=select(train,values),parameters=vectors)


if __name__=="__main__":
    data_path=Path(sys.argv[1])
    checkpoint=Path(sys.argv[2])
    with checkpoint.open("rb") as handle:
        import hashlib
        digest=hashlib.file_digest(handle,"sha256").hexdigest()
    raw=json.dumps(parameters(data_path.read_bytes(),digest),ensure_ascii=False,indent=2)
    Path(sys.argv[3]).write_text(raw+"\n",encoding="utf8")