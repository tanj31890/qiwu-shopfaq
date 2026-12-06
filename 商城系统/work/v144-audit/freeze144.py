"""Verify immutable manufacturer fact layers, authored counterfactuals and previous panels."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
SITE=WORK/'v133-astra-compiled-source-runtime/shopfaq'
NEW='6619608086446c1825901663bec74bb9d60a661d7ba9e8bbe0b1e5e729e4fc9a'
PRIVATE='902df84ba8be889dd47241d5710efceb04246c789f671cb5663b0d8cc259e1fa'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot():
    raw=(HERE/'new-cases.json').read_bytes()
    assert digest(raw)==NEW and digest((HERE/'private-controls.json').read_bytes())==PRIVATE
    groups=json.loads(raw)
    arms=[arm for g in groups for arm in g['arms']]
    refs={ref for a in arms for ref in a['asks'] if not ref.startswith('?')}
    facts={}
    profile=(SITE/'native-catalogue-profile.json').read_bytes()
    for layer in json.loads(profile)['catalogues']:
        f,r=(layer[k] for k in ['facts','records'])
        content=(SITE/f['path']).read_bytes()
        records=(SITE/r['path']).read_bytes()
        assert digest(content)==f['sha256'] and digest(records)==r['sha256']
        for row in map(json.loads,content.splitlines()):
            if row['id'] not in refs:
                continue
            doc=json.loads(records)['documents'][row['source_record']]
            assert doc['issuer']=='manufacturer' and doc['source_url']==row['source_url']
            facts[row['id']]={k:row[k] for k in ['product_id','family','field','value','unit','source_record','source_url','source_section','qualifier']}
            facts[row['id']]['source_sha256']=doc['source_sha256']
    assert set(facts)==refs
    older={}
    for name,folder in [('ergotron',WORK/'v143-state-audit'),('three-brands',WORK/'v141-model-http/evaluation-only/independent')]:
        old=(folder/'cases.json').read_bytes()
        old_freeze=(folder/'freeze.json').read_bytes()
        assert digest(old)==json.loads(old_freeze)['cases_sha256']
        older[name]=dict(cases=digest(old),receipts=digest(old_freeze))
    checks={}
    for name in ['v141-data/train.jsonl','v141-data/dev.jsonl','v142-state-training/product-augmentation.jsonl',
                 'v143-train-data/train.jsonl','v143-train-data/dev.jsonl','v143-state-audit/cases.json',
                 'v141-model-http/evaluation-only/independent/cases.json']:
        data=(WORK/name).read_bytes()
        text=data.decode('utf-8-sig')
        assert all(a['turns'][-1] not in text for a in arms),name
        checks[name]=digest(data)
    return dict(new_cases_sha256=NEW,private_controls_sha256=PRIVATE,groups=len(groups),dialogues=len(arms),
        subasks=sum(len(a['asks']) for a in arms),facts=facts,profile_sha256=digest(profile),
        previously_opened_panels=older,exact_terminal_turn_exclusion=checks)


if __name__=='__main__':
    snap=snapshot()
    path=HERE/'manifest.json'
    if path.exists():
        assert json.loads(path.read_bytes())==snap
    else:
        with path.open('x',encoding='utf8',newline='\n') as f:
            f.write(json.dumps(snap,ensure_ascii=False,indent=2)+'\n')
    print(snap['groups'],snap['dialogues'],snap['subasks'],len(snap['facts']),digest(path.read_bytes()))
