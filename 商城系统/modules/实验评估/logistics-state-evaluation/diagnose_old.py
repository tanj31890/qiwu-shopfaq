"""Reproduce two release-measurement failures using archived v142 results and tensors."""
from pathlib import Path
import json
from freeze import HERE, WORK, sha


def audit():
    import torch
    panel=WORK/'v141-model-http/evaluation-only/independent/cases.json'
    truth={g['id']+'/'+str(i): arm['asks'] for g in json.loads(panel.read_bytes()) for i,arm in enumerate(g['pair'])}
    old=WORK/'v142-state-http/release-independent/responses.jsonl'
    errors=[]
    for r in map(json.loads,old.read_bytes().splitlines()):
        for i,gold in enumerate(truth[r['key']]):
            if not {'order_id','authorization'}.intersection(gold.get('missing_any',[])) or i>=len(r['parts']):
                continue
            p=r['parts'][i]
            loose=p['action']=='clarify' and not any(ref.startswith('PUBLIC/') for ref in p['refs'])
            if loose and len(r['parts'])!=len(truth[r['key']]):
                errors.append(dict(key=r['key'],route=r['route'],predicted=p['text'],wanted=gold['missing_any'],
                    emitted_parts=len(r['parts']),gold_parts=len(truth[r['key']]),legacy_clarify_credit=True))
    source=WORK/'v142-state-training/product-paired'
    metrics=list(map(json.loads,(source/'metrics.jsonl').read_bytes().splitlines()))
    data={stem:torch.load(source/(stem+'.pt'),weights_only=True,mmap=True) for stem in ['best','latest','portable']}
    comparisons={}
    for name in ['best','latest']:
        model=data[name]['model']
        subset=['classifiers.evidence.weight','classifiers.evidence.bias','pointers.owner.weight','pointers.field.weight','pointers.condition.weight']
        comparisons[name]=dict(step=data[name]['step'],matches_portable={k:torch.equal(model[k],data['portable']['model'][k]) for k in subset})
    return dict(historical_fixture_sha256=sha(panel.read_bytes()),historical_responses_sha256=sha(old.read_bytes()),
        legacy_false_clarification_credit=errors,
        paired_dev=[dict(step=r['step'],all_predict_support=sum(x[0] for x in r['confusion'])==r['rows'],
                         macro_f1=r['macro_f1'],pointers=r['pointers']) for r in metrics if r['split']=='dev'],
        paired_reported_heldout_step=metrics[-1]['step'],paired_heldout_rows=metrics[-1]['rows'],
        checkpoint_steps={k:v['step'] for k,v in data.items()},portable_tensor_comparison=comparisons)


if __name__=='__main__':
    print(json.dumps(audit(),ensure_ascii=False,indent=2))
