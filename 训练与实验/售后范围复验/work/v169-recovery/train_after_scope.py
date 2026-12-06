"""Train an explicit after-sales scope gate, then test it on fresh customer language."""

from collections import Counter
import json
import sys

from claim_semantic import ROOT,embed
from train_after_evidence import LABELS,evidence,load
from train_after_intent import HEAD as PARENT,clauses,decide,interpret,weights
from train_claim_semantic import digest

HEAD=ROOT/'after-scope-head.json'
TRAIN='after-scope-train.jsonl'
BLIND='after-scope-blind.jsonl'
DEV=('after-evidence-blind.jsonl','after-intent-blind.jsonl')
SOURCE=('after-evidence-train.jsonl','after-intent-train.jsonl',TRAIN)
SEED=32674


def network(torch):
    return torch.nn.Sequential(torch.nn.Linear(512,96),torch.nn.Tanh(),torch.nn.Linear(96,1))


def arrays(rows):
    return embed([clauses(q)[0] for q,_ in rows]).clone()


def fit():
    import torch
    torch.set_num_threads(6)
    torch.manual_seed(SEED)
    train=[row for name in SOURCE for row in load(name)]
    dev=[row for name in DEV for row in load(name)]
    assert not ({q for q,_ in train}&{q for q,_ in dev})
    x=arrays(train)
    y=torch.tensor([float(kind!='other') for _,kind in train])
    vx=arrays(dev)
    vy=torch.tensor([float(kind!='other') for _,kind in dev])
    parent=json.loads(PARENT.read_bytes())
    scope=network(torch)
    scope.load_state_dict({k:torch.tensor(v) for k,v in parent['parameters'].items() if k.startswith('0.')},strict=False)
    opt=torch.optim.AdamW(scope.parameters(),lr=.001,weight_decay=.055)
    criterion=torch.nn.BCEWithLogitsLoss()
    best,steps=None,0
    for _ in range(30):
        for idx in torch.randperm(len(x)).split(48):
            loss=criterion(scope(x[idx]*12).view(-1),y[idx]*.97+.015)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            steps+=1
        with torch.inference_mode():
            score=criterion(scope(vx*12).view(-1),vy).item()
        if best is None or score<best[0]:
            best=score,steps,{name:v.detach().clone() for name,v in scope.state_dict().items()}
    scope.load_state_dict(best[2]); scope.eval()
    types=interpret(weights(torch,parent),dev)
    with torch.inference_mode():
        scores=scope(vx*12).view(-1).sigmoid().tolist()
    choices=[]
    for p in (.55,.6,.65,.70,.75,.8,.85,.88,.9,.92,.94,.96,.98):
        cutoffs={}
        retained=0
        for label in LABELS[:-1]:
            options=[]
            for score in (.58,.63,.68,.73,.78,.83,.88,.93,.97):
                for margin in (.28,.38,.48,.58,.68,.78,.88,.94):
                    matches=[expected for (_,expected),proposed,s in zip(dev,types,scores,strict=True)
                             if s>=p and decide(proposed,{label:(score,margin)})==label]
                    if len(matches)>=5 and all(expected==label for expected in matches):
                        options.append((len(matches),score+margin,score,margin))
            if options:
                count,_,score,margin=max(options)
                retained+=count
                cutoffs[label]=(score,margin)
        choices.append((retained,len(cutoffs),p,cutoffs))
    retained,_,hint_cutoff,thresholds=max(choices,key=lambda row:row[:3])
    stats=dict(total_train=len(train),new_questions=len(load(TRAIN)),calibration=len(dev),retained_dev=retained,
               parent_sha256=digest(PARENT),seed=SEED,selected_step=best[1],steps=steps)
    data=dict(parameters={name:v.tolist() for name,v in best[2].items()},type_thresholds=thresholds,
              scope_threshold=hint_cutoff,training=stats)
    HEAD.write_text(json.dumps(data,separators=(',',':')),encoding='utf8')
    print(stats,hint_cutoff,thresholds,flush=True)


def assess():
    import torch
    torch.set_num_threads(6)
    rows=load(BLIND)
    assert Counter(kind for _,kind in rows)=={'eligibility':25,'claim':25,'settlement':25,'parcel':25,'other':60}
    assert not ({q for q,_ in rows}&{q for name in SOURCE+DEV for q,_ in load(name)})
    data=json.loads(HEAD.read_bytes())
    parent=json.loads(PARENT.read_bytes())
    scope=network(torch)
    scope.load_state_dict({k:torch.tensor(v) for k,v in data['parameters'].items()}); scope.eval()
    with torch.inference_mode():
        scores=scope(arrays(rows)*12).view(-1).sigmoid().tolist()
    types=interpret(weights(torch,parent),rows)
    cases=[]
    for (q,kind),scores_by_type,score in zip(rows,types,scores,strict=True):
        raw=decide(scores_by_type,data['type_thresholds'])
        before=decide(scores_by_type,parent['thresholds'])
        candidate=raw if score>=data['scope_threshold'] else None
        changed=[dict(id=k,kind=k,order='A',line='L2' if k==kind else 'L1') for k in LABELS[:-1]]
        cases.append(dict(text=q,label=kind,scope_score=round(score,6),model=candidate,ungated=raw,baseline=before,
                          model_counterfactual=evidence(candidate,changed),baseline_counterfactual=evidence(before,changed)))
    def counts(key):
        return dict(right=sum(c[key]==c['label'] for c in cases),wrong=sum(c[key] is not None and c[key]!=c['label'] for c in cases),
                    out_of_scope=sum(c[key] is not None and c['label']=='other' for c in cases))
    baseline,model,ablation=counts('baseline'),counts('model'),counts('ungated')
    gate=dict(max_wrong=0,min_right=max(32,baseline['right']+5))
    verified_pairs=sum(c['model']==c['label'] and c['model_counterfactual'] is None for c in cases)
    report=dict(integrated=False,eligible_for_read_only_trial=model['right']>=gate['min_right'] and model['wrong']==0,
                count=len(rows),baseline=baseline,model=model,ungated=ablation,correct_evidence_pairs=verified_pairs,
                gate=gate,training=data['training'],scope_threshold=data['scope_threshold'],type_thresholds=data['type_thresholds'],
                head_sha256=digest(HEAD),blind_sha256=digest(ROOT/BLIND),cases=cases)
    (ROOT/'after-scope-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(baseline,model,ablation,gate,flush=True)


if __name__=='__main__':
    {'fit':fit,'assess':assess}[sys.argv[1]]()
