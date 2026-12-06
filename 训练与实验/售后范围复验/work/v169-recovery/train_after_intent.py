"""Continue the evidence classifier on requested acts and explanatory clauses."""

from collections import Counter
import json
import re
import sys
from unicodedata import normalize

from claim_semantic import ROOT,embed,network,probabilities
from train_after_evidence import HEAD as PARENT, LABELS, advise as previous_advice, evidence, load
from train_claim_semantic import digest

HEAD=ROOT/'after-intent-head.json'
SEED=51722
DELIMITERS=re.compile(r'[,;。；，!！?？\n]+')
ASK=re.compile(r'请(?:问|查|告诉|核对|看)|想(?:问|知道)|帮我(?:查|看|确认|核对)|怎么|咋|为什么|何时|哪(?:天|一步|个|里|儿)|多少|'
               r'是不是|是否|能不能|可不可以|几(?:件|天|元)|有没有|到没|过没|了吗|没过|来得及|有消息|还有.+吗')
OFF_SCOPE=re.compile(r'验证码|手机换号|改绑|红包.{0,8}(?:余额|付款)|还没买|(?:申请|补开|改).{0,5}发票')


def clauses(text):
    raw=normalize('NFKC',text).strip()
    asked=[part.strip() for part in DELIMITERS.split(raw) if ASK.search(part)]
    return raw,asked


def interpret(net, inputs):
    import torch
    views=[clauses(q) for q,_ in inputs]
    pieces=list(dict.fromkeys(x for full,asks in views for x in [full,*asks]))
    with torch.inference_mode():
        by_text=dict(zip(pieces,probabilities(net.eval(),embed(pieces)).tolist(),strict=True))
    result=[]
    for full,asks in views:
        raw=by_text[full]
        if len(asks)==1:
            scores=[.28*a+.72*b for a,b in zip(raw,by_text[asks[0]],strict=True)]
        else:
            scores=raw
        acts={LABELS[max(range(len(row)),key=row.__getitem__)] for row in (by_text[q] for q in asks) if max(row)>=.59}
        result.append((scores,len(acts-{'other'})>1 or bool(OFF_SCOPE.search(full))))
    return result


def decide(scored,thresholds):
    row,blocked=scored
    if blocked:
        return None
    a,b=sorted(range(len(row)),key=row.__getitem__,reverse=True)[:2]
    label=LABELS[a]
    limits=thresholds.get(label)
    return label if limits and row[a]>=limits[0] and row[a]-row[b]>=limits[1] else None


def weights(torch,data):
    head=network(torch)
    head.load_state_dict({k:torch.tensor(v) for k,v in data['parameters'].items()})
    return head.eval()


def fit():
    import torch
    torch.set_num_threads(6)
    torch.manual_seed(SEED)
    fresh=load('after-intent-train.jsonl')
    train=load('after-evidence-train.jsonl')+fresh
    dev=load('after-evidence-blind.jsonl')
    assert not ({q for q,_ in train}&{q for q,_ in dev})
    samples=[]
    for text,kind in train:
        full,acts=clauses(text)
        samples.append((full,kind))
        if len(acts)==1 and acts[0]!=full and kind!='other':
            samples.append((acts[0],kind))
    samples=list(dict.fromkeys(samples))
    x=embed([q for q,_ in samples]).clone()
    y=torch.tensor([LABELS.index(kind) for _,kind in samples])
    dx=embed([clauses(q)[0] for q,_ in dev]).clone()
    dy=torch.tensor([LABELS.index(kind) for _,kind in dev])
    before=json.loads(PARENT.read_bytes())
    net=weights(torch,before)
    optimizer=torch.optim.AdamW(net.parameters(),lr=.0005,weight_decay=.04)
    best,steps=None,0
    for _ in range(23):
        for ids in torch.randperm(len(y)).split(32):
            loss=torch.nn.functional.cross_entropy(net(x[ids]*12),y[ids],label_smoothing=.02)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            steps+=1
        with torch.inference_mode():
            val=torch.nn.functional.cross_entropy(net(dx*12),dy).item()
        if best is None or val<best[0]:
            best=val,steps,{k:v.detach().clone() for k,v in net.state_dict().items()}
    net.load_state_dict(best[2]); dev_scores=interpret(net,dev)
    thresholds={}
    for label in LABELS[:-1]:
        admissible=[]
        for p in (.55,.60,.65,.70,.75,.80,.85,.9,.94,.97,.99):
            for gap in (.28,.38,.48,.58,.68,.78,.88,.95):
                hits=[k for (_,k),row in zip(dev,dev_scores,strict=True) if decide(row,{label:(p,gap)})==label]
                if len(hits)>=3 and all(k==label for k in hits):
                    admissible.append((len(hits),p+gap,p,gap))
        if admissible:
            thresholds[label]=max(admissible)[2:]
    training=dict(new_texts=len(fresh),combined_texts=len(train),training_views=len(samples),steps=steps,selected=best[1],
                  dev=len(dev),parent_sha256=digest(PARENT),seed=SEED)
    HEAD.write_text(json.dumps(dict(parameters={k:v.tolist() for k,v in best[2].items()},thresholds=thresholds,training=training),
                               separators=(',',':')),encoding='utf8')
    print(training,thresholds,flush=True)


def assess():
    import torch
    torch.set_num_threads(6)
    rows=load('after-intent-blind.jsonl')
    assert Counter(k for _,k in rows)=={'eligibility':22,'claim':22,'settlement':22,'parcel':22,'other':32}
    assert not ({q for q,_ in rows}&{q for f in ('after-intent-train.jsonl','after-evidence-train.jsonl','after-evidence-blind.jsonl') for q,_ in load(f)})
    data=json.loads(HEAD.read_bytes()); old=json.loads(PARENT.read_bytes())
    head=weights(torch,data)
    current=interpret(head,rows)
    with torch.inference_mode():
        prior=probabilities(weights(torch,old),embed([clauses(q)[0] for q,_ in rows])).tolist()
    cases=[]
    for (q,label),scored,prior_row in zip(rows,current,prior,strict=True):
        pred=decide(scored,data['thresholds']); base=previous_advice(q,prior_row,old['thresholds'])
        distractors=[dict(id=k,kind=k,order='A',line='L2' if k==label else 'L1') for k in LABELS[:-1]]
        cases.append(dict(text=q,label=label,focus=clauses(q)[1],model=pred,prior=base,
                          model_counterfactual=evidence(pred,distractors),prior_counterfactual=evidence(base,distractors)))
    def result(key):
        return dict(right=sum(c[key]==c['label'] for c in cases),wrong=sum(c[key] is not None and c[key]!=c['label'] for c in cases),
                    paired=sum(c[key]==c['label'] and c[key+'_counterfactual'] is None for c in cases))
    model,baseline=result('model'),result('prior')
    gate=dict(max_wrong=0,min_right=max(32,baseline['right']+5))
    out=dict(integrated=False,eligible_for_read_only_trial=model['wrong']==0 and model['right']>=gate['min_right'],
             baseline=baseline,model=model,gate=gate,count=len(cases),training=data['training'],thresholds=data['thresholds'],
             head_sha256=digest(HEAD),blind_sha256=digest(ROOT/'after-intent-blind.jsonl'),cases=cases)
    (ROOT/'after-intent-report.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(model,baseline,gate,flush=True)


if __name__=='__main__':
    {'fit':fit,'assess':assess}[sys.argv[1]]()
