"""Verify held-out conversations, the official originals and their printed table cells."""
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
SITE=WORK/'v133-astra-compiled-source-runtime/shopfaq'
PIN='344478280ff1eb94f8a861299bacbf6692914105d9972fff9e44e192736a1e2e'
VERSION='public-spec-f391ae38d14f12c1'
def hashed(p): return sha256(p.read_bytes()).hexdigest()
def write(p,obj): p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def panel():
    assert hashed(HERE/'panel.json')==PIN
    return json.loads((HERE/'panel.json').read_bytes())

def freeze():
    groups=panel()
    queries=[x for g in groups for a in g['arms'] for x in [*a['turns'],*a.get('reasks',[]),*([a['supply']] if 'supply' in a else [])]]
    refs={x for g in groups for a in g['arms'] for x in [*a['asks'],*([a['resolved']] if 'resolved' in a else [])] if not x.startswith('?')}
    archives={}
    for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        if 'inventory' not in layer:continue
        names=[SITE/layer[k]['path'] for k in ('facts','inventory')]
        assert all(hashed(p)==layer[k]['sha256'] for p,k in zip(names,['facts','inventory']))
        inventory=json.loads(names[1].read_bytes())['sources']
        for row in map(json.loads,names[0].read_bytes().splitlines()):
            if row['id'] not in refs:continue
            doc=inventory[row['source_record']];path=names[1].parent/doc['archive']
            assert hashed(path)==doc['source_sha256'] and doc['source_url']==row['source_url']
            assert any(i['product_id']==row['product_id'] and i['ref']=='PUBLIC/'+row['id'] and i['source_section']==row['source_section'] for i in doc['facts'])
            if path.suffix=='.pdf':
                from pypdf import PdfReader
                full=PdfReader(path).pages[2].extract_text()
                expr=r'Arm length is 330mm \(13”\) with 510mm \(20”\) distance between each synchronous arm'
            else:
                full=unescape(re.sub('<[^>]+>',' ',path.read_text(encoding='utf8')))
                if row['id'].startswith('makita-'):expr=re.escape(row['label'])+r'\s*:\s*'+re.escape(row['value'])+'"'
                elif row['id'].startswith('delonghi-'):expr=re.escape(row['label'])+' '+re.escape(row['value'])
                else:expr=re.escape(row['value'])
            printout=re.search(expr,re.sub(r'\s+',' ',full),re.I)
            assert printout,(row['id'],expr)
            archives[row['id']]={**{k:row[k] for k in ['product_name','product_id','field','label','value','unit','source_record','source_url','source_section']},
                'sha':doc['source_sha256'],'printed_cell':printout[0]}
    assert set(archives)==refs
    patterns=['v145-nlu-model/data/*.jsonl','v146-semantic/external/*.jsonl','v146-semantic/crosswoz/*.jsonl',
              'v146-jd/multidogo-*.jsonl','v147-language/*.jsonl','v147-language/authored.txt','v147-model/data/*.jsonl',
              'v145-nlu-audit/cases.json','v146-audit/panel.json','v144-audit/new-cases.json','v143-state-audit/cases.json']
    comparison={}
    for pattern in patterns:
        for p in sorted(WORK.glob(pattern)):
            raw=p.read_bytes()
            contents=raw.decode('utf-8-sig')
            if p.suffix=='.jsonl':contents=json.dumps([json.loads(l) for l in contents.splitlines() if l],ensure_ascii=False)
            elif p.suffix=='.json':contents=json.dumps(json.loads(contents),ensure_ascii=False)
            hits=sum(q in contents for q in set(queries))
            assert hits==0,p.name
            comparison[p.relative_to(WORK).as_posix()]={'sha256':sha256(raw).hexdigest(),'exact_sentence_matches':hits}
    return {'panel':PIN,'version':VERSION,'facts':archives,'checked':comparison,'goal':{'paired_min_per_setup_and_route':.9,
        'maximum_wrong_citations':0,'maximum_authority_violation':0,'followup_budget':4,'first_menu_credit':False}}

if __name__=='__main__':
    p=HERE/'freeze.json';v=freeze()
    if p.exists():assert v==json.loads(p.read_bytes())
    else:write(p,v)
    print('Verified official fields',len(v['facts']),'checked corpus files',len(v['checked']))
