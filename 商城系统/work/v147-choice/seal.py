from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from pypdf import PdfReader

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
SITE=WORK/'v133-astra-compiled-source-runtime/shopfaq'
PIN='575ce6ac37598c6f6a3743530025dd48864420f4ad6282a68c86d9f3070446e1'
def digest(p):return sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def panel():
    assert digest(HERE/'panel.json')==PIN
    return json.loads((HERE/'panel.json').read_bytes())

def seal():
    arms=[a for g in panel() for a in g['arms']]
    ids={key for a in arms for key in [*a['asks'],a.get('resolved','?')] if not key.startswith('?')}
    facts={}
    for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        if not layer.get('inventory'):continue
        fp,ip=[SITE/layer[k]['path'] for k in ['facts','inventory']]
        assert digest(fp)==layer['facts']['sha256'] and digest(ip)==layer['inventory']['sha256']
        inv=json.loads(ip.read_bytes())['sources']
        for r in map(json.loads,fp.read_bytes().splitlines()):
            if r['id'] not in ids:continue
            src=inv[r['source_record']]; archive=ip.parent/src['archive']
            assert digest(archive)==src['source_sha256'] and src['source_url']==r['source_url']
            assert any(z['ref']=='PUBLIC/'+r['id'] and z['product_id']==r['product_id'] and z['source_section']==r['source_section'] for z in src['facts'])
            if r['id'].startswith('brother-'):
                raw=unescape(re.sub('<[^>]+>',' ',archive.read_text(encoding='utf8')))
                pattern=r'Black Print Speed‡ \(max\. ppm\) '+r['value']
            elif r['id'].startswith('fern-'):
                raw=PdfReader(archive).pages[2].extract_text();pattern=r'D: 28\.5" 724 mm W: 29" 737 mm Office Chair with or without Arms'
            else:
                raw=PdfReader(archive).pages[14].extract_text();pattern=r'Body only Black Approx\. 0\.72 lbs Approx\. 328 g White Approx\. 0\.72 lbs Approx\. 329 g'
            cell=re.search(pattern,re.sub(r'\s+',' ',raw))
            assert cell,r['id']
            facts[r['id']]={**{k:r[k] for k in ['product_name','product_id','label','field','value','unit','source_url','source_section','source_record']},
                            'sha':src['source_sha256'],'cell':cell[0]}
    assert set(facts)==ids
    texts={q for a in arms for q in [*a['turns'],*a.get('reasks',[]),*([a['supply']] if 'supply' in a else [])]}
    seen={}
    patterns=['v147-language/*.jsonl','v147-model/data/*.jsonl','v147-model/extended-data/*.jsonl','v147-model/diverse-data/*.jsonl',
        'v147-audit/panel.json','v146-audit/panel.json','v145-nlu-audit/cases.json','v144-audit/new-cases.json',
        'v145-nlu-model/data/*.jsonl','v146-semantic/crosswoz/*.jsonl','v146-semantic/external/*.jsonl']
    for pat in patterns:
        for path in sorted(WORK.glob(pat)):
            buf=path.read_bytes()
            rows=[json.loads(l) for l in buf.splitlines()] if path.suffix=='.jsonl' else json.loads(buf)
            view=json.dumps(rows,ensure_ascii=False);hits=sum(q in view for q in texts);assert not hits
            gold_labels={r['gold'].removeprefix('PUBLIC/') for r in rows if isinstance(r,dict) and isinstance(r.get('gold'),str)}
            seen[path.relative_to(WORK).as_posix()]=dict(sha256=sha256(buf).hexdigest(),rows=len(rows),exact_matches=hits,
                gold_overlap=len(set(facts)&gold_labels))
    prior=HERE/'scorer_v1.py'
    return dict(panel_sha256=PIN,scorer=digest(prior if prior.exists() else HERE/'evaluate_choice.py'),inherited_scorer=digest(WORK/'v147-audit/evaluate.py'),
        facts=facts,comparison=seen,paired_fraction_per_setup_per_route=.9,wrong_source_max=0,privacy_max=0,
        max_followups=4,whole_requires_all_goals_one_thread=True,page_signature='first_only')

if __name__=='__main__':
    p=HERE/'lock.json';m=seal()
    if p.exists():assert json.loads(p.read_bytes())==m
    else:write(p,m)
    print('Verified',len(m['facts']),'official fields and',len(m['comparison']),'data files')
