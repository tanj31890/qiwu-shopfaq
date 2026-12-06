"""Fit an order evidence classifier and check its scope against paired snapshots."""

from collections import Counter
import json
import re
import sys
from unicodedata import normalize

from claim_semantic import ROOT, embed, network, probabilities
from claim_current import HEAD as PARENT
from train_claim_semantic import digest

LABELS=('eligibility','claim','settlement','parcel','other')
HEAD=ROOT/'after-evidence-head.json'
SEED=81152
DEVELOPMENT=(
    ('想知道我买的两件现在可以退几件','这单过几天退还来得及','没拆的那件怎么发起退换','我想申请换货，过期了没有',
     '这件未开封还能提交退货么','先帮我算现在有几个还能走售后','我想知道这单申请需要符合哪些条件'),
    ('我昨天提交的申请现在卡在仓库哪个环节','退货申请怎么变成已拒绝了','申请单收货后质检处理完了没有','哪一笔退货还等审批',
     '我的售后工单有没有核查回话','质量换货审核到哪个步骤了','我要看上次申请的最新进展和理由'),
    ('账本上给这单记了多少退款','银联卡有没有实际收到退款','平台有没有退过钱给我','我银行卡里没看到钱，请看记录',
     '退的钱是不是已经到账','已记账金额跟实付差多少','这笔售后完成了，但是我想知道退回了几元'),
    ('分开发的第二个包裹到哪了','换货寄出的新包有没有派送出来','退回去的那个包裹签收了吗','记录写妥投但我没收到箱子',
     '一单两箱哪箱装的是耳机','请按运单查一下退件的位置','换发包裹的最新运输记录是什么'),
    ('给这个订单开成公司的发票','已经付的钱用的是哪张卡','我还没买，这件衣服会不会扎人','钱还没付，要把订单取消',
     '退货和另一个包的物流一起帮我看一下','把默认地址改成单位','另一个订单的规格也给我看看'),
)
SIGNALS={
    'eligibility':r'能不能退|还来得及|还能退|能退几|可退几|有效期|提交条件|怎么发起|几件.{0,5}(?:能|可)退|是否可以申请|退换.{0,4}条件',
    'claim':r'工单|申请.{0,8}(?:审核|状态|审批|回复|进度|拒绝)|质检|复核|已批准|待审核',
    'settlement':r'退款.{0,8}(?:金额|到账|记账|几元|多少)|银行卡|退了多少钱|退款到账|钱.{0,5}到账|账本',
    'parcel':r'包裹|运单|派送|揽收|物流|妥投|哪.{0,3}箱|换发.{0,6}(?:发货|运输)|退件.{0,5}(?:签收|运输)',
}


def load(name):
    rows=[json.loads(line) for line in (ROOT/name).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    assert len(rows)==len({r['text'] for r in rows}) and all(r['label'] in LABELS for r in rows)
    return [(r['text'],r['label']) for r in rows]


def baseline(text):
    proposed=[kind for kind,pat in SIGNALS.items() if re.search(pat,text)]
    return proposed[0] if len(proposed)==1 else None


def advise(text,row,thresholds):
    if re.search(r'(?:另外|顺便|同时|别单|再查).{0,15}(?:订单|包裹|退款|申请|物流|发票)|还没买|先问下售前',text):
        return None
    a,b=sorted(range(len(row)),key=row.__getitem__,reverse=True)[:2]
    label=LABELS[a]
    limit=thresholds.get(label)
    return label if limit and row[a]>=limit[0] and row[a]-row[b]>=limit[1] else None


def evidence(lane,records):
    """Only select a uniquely scoped record. Presentation reads the record directly."""
    choices=[source['id'] for source in records if source['kind']==lane and source['order']=='A' and source['line']=='L1']
    return choices[0] if len(choices)==1 else None


def vectors(rows):
    return embed([normalize('NFKC',q).strip() for q,_ in rows]).clone()


def fit():
    import torch
    torch.set_num_threads(6)
    torch.manual_seed(SEED)
    rows=load('after-evidence-train.jsonl')
    valid=[(q,kind) for kind,group in zip(LABELS,DEVELOPMENT,strict=True) for q in group]
    assert not ({q for q,_ in rows}&{q for q,_ in valid})
    x=vectors(rows)
    y=torch.tensor([LABELS.index(k) for _,k in rows])
    vx=vectors(valid)
    vy=torch.tensor([LABELS.index(k) for _,k in valid])
    net=network(torch)
    before=json.loads(PARENT.read_bytes())
    shared={k:torch.tensor(v) for k,v in before['parameters'].items() if k.startswith('0.')}
    net.load_state_dict(shared,strict=False)
    opt=torch.optim.AdamW(net.parameters(),lr=.0012,weight_decay=.04)
    best,steps=None,0
    for _ in range(45):
        for ids in torch.randperm(len(x)).split(32):
            loss=torch.nn.functional.cross_entropy(net(x[ids]*12),y[ids],label_smoothing=.04)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            steps+=1
        with torch.inference_mode():
            val=torch.nn.functional.cross_entropy(net(vx*12),vy).item()
        if best is None or val<best[0]:
            best=val,steps,{k:v.detach().clone() for k,v in net.state_dict().items()}
    net.load_state_dict(best[2]); net.eval()
    with torch.inference_mode():
        distributions=probabilities(net,vx).tolist()
    thresholds={}
    for kind in LABELS[:-1]:
        options=[]
        for p in (.60,.65,.7,.75,.8,.85,.9,.94,.97):
            for gap in (.25,.35,.45,.55,.65,.8):
                chosen=[expected for (q,expected),row in zip(valid,distributions,strict=True)
                        if advise(q,row,{kind:(p,gap)})==kind]
                if len(chosen)>=3 and all(k==kind for k in chosen):
                    options.append((len(chosen),p+gap,p,gap))
        if options:
            thresholds[kind]=max(options)[2:]
    trace=dict(train=len(rows),development=len(valid),categories=Counter(kind for _,kind in rows),steps=steps,
               selected=best[1],seed=SEED,shared_head_sha256=digest(PARENT))
    HEAD.write_text(json.dumps(dict(parameters={k:v.tolist() for k,v in best[2].items()},thresholds=thresholds,training=trace),
                               separators=(',',':')),encoding='utf8')
    print(trace,thresholds,flush=True)


def assess():
    import torch
    torch.set_num_threads(6)
    rows=load('after-evidence-blind.jsonl')
    assert Counter(k for _,k in rows)=={'eligibility':22,'claim':22,'settlement':22,'parcel':22,'other':32}
    assert not ({q for q,_ in rows}&{q for q,_ in load('after-evidence-train.jsonl')})
    data=json.loads(HEAD.read_bytes())
    net=network(torch)
    net.load_state_dict({k:torch.tensor(v) for k,v in data['parameters'].items()}); net.eval()
    with torch.inference_mode():
        probabilities_by_case=probabilities(net,vectors(rows)).tolist()
    cases=[]
    for (q,expected),row in zip(rows,probabilities_by_case,strict=True):
        sources=[dict(id=k,kind=k,order='A',line='L1') for k in LABELS[:-1]]
        counterfactual=[dict(source,line='L2') if source['kind']==expected else source for source in sources]
        cases.append(dict(text=q,label=expected,model=advise(q,row,data['thresholds']),baseline=baseline(q),
                          expected=evidence(expected,sources),model_scope=evidence(advise(q,row,data['thresholds']),counterfactual),
                          baseline_scope=evidence(baseline(q),counterfactual)))
    def score(key):
        return {'correct':sum(c[key]==c['label'] for c in cases),
                'wrong':sum(bool(c[key]) and c[key]!=c['label'] for c in cases),
                'paired_correct':sum(c[key]==c['label'] and c[key+'_scope'] is None for c in cases),
                'wrong_line_evidence':sum(c[key+'_scope'] is not None and c[key]==c['label'] for c in cases)}
    model,rules=score('model'),score('baseline')
    gate={'max_wrong':0,'min_correct':max(30,rules['correct']+5)}
    report=dict(eligible_for_read_only_trial=model['wrong']==0 and model['correct']>=gate['min_correct'],
                integrated=False,gate=gate,count=len(cases),model=model,baseline=rules,training=data['training'],
                thresholds=data['thresholds'],head_sha256=digest(HEAD),cases=cases)
    (ROOT/'after-evidence-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(model,rules,flush=True)


if __name__=='__main__':
    {'fit':fit,'assess':assess}[sys.argv[1]]()
