from functools import lru_cache
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from pypdf import PdfReader

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
SITE=WORK/'v133-astra-compiled-source-runtime/shopfaq'
PIN='e5f426a214382a88cebeac04fa15dd5974355856b2c03812d0bbf7456022aaa4'
def hashed(p):return sha256(p.read_bytes()).hexdigest()
def save(p,value):p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def cases():
    assert hashed(HERE/'cases.json')==PIN
    return json.loads((HERE/'cases.json').read_bytes())

def freeze():
    need={w for c in cases() for w in c['targets']}
    anchors={'makita-xph14z-length':'Overall Length : 7"',
        'makita-xph14z-voltage':'Battery : 18V LXT® Lithium-Ion','delonghi-ecam29043sb-pump':'Pump Pressure (bar) 15',
        'canon-r50-body-only-white':'Body only Black Approx. 0.72 lbs Approx. 328 g White Approx. 0.72 lbs Approx. 329 g',
        'tp-link-archer-ax21-v5-wifi_5ghz_speed':'5 GHz: 1201 Mbps (802.11ax)'}
    actual={}
    for l in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        if not l.get('inventory'):continue
        facts,inventory=[SITE/l[k]['path'] for k in ('facts','inventory')]
        assert hashed(facts)==l['facts']['sha256'] and hashed(inventory)==l['inventory']['sha256']
        sources=json.loads(inventory.read_bytes())['sources']
        for r in map(json.loads,facts.read_bytes().splitlines()):
            w=r['id']
            if w not in need:continue
            doc=sources[r['source_record']];raw=inventory.parent/doc['archive']
            assert hashed(raw)==doc['source_sha256'] and doc['source_url']==r['source_url']
            assert any(z['ref']=='PUBLIC/'+w and z['source_section']==r['source_section'] and z['product_id']==r['product_id'] for z in doc['facts'])
            s=(PdfReader(raw).pages[14].extract_text() if raw.suffix=='.pdf' else unescape(re.sub('<[^>]+>',' ',raw.read_text(encoding='utf8'))))
            assert anchors[w] in re.sub(r'\s+',' ',s),w
            actual[w]={**{k:r[k] for k in ('product_id','label','field','value','unit','source_section','source_url')},
                       'source_sha':doc['source_sha256'],'cell':anchors[w]}
    assert set(actual)==need
    older=[WORK/'v147-choice/panel.json',WORK/'v147-audit/panel.json',WORK/'v146-audit/panel.json',WORK/'v145-nlu-audit/cases.json']
    fresh={q for c in cases() for q in [c['question'],*([c['supply']] if c.get('supply') else [])]}
    assert all(not any(q in p.read_text(encoding='utf8') for q in fresh) for p in older)
    return dict(panel=PIN,cases=len(cases()),targets=actual,prior_ui_checked={p.relative_to(WORK).as_posix():hashed(p) for p in older},
        rules=['Missing condition earns clarification only on an explicit dimension, or at most four focused mutually exclusive condition choices.',
        'User supplies the condition or chooses an unambiguous visible field; a broad catalogue never scores as a clarification.',
        'Requested-document source must be retained until a visible source-change action is chosen. No citation is earned by source navigation alone.',
        'For the compound request choose the second subquestion first, then use a renewed first-subquestion control in the same conversation.',
        'Validate each referenced SKU, field, value, unit, source URL, location, original hash and version; wrong/unauthorized facts are zero-tolerance.',
        'Also report number of visible choices, scroll requirement, duplication, reader success, stale controls and whether an actual user has been observed.'])
if __name__=='__main__':
    p=HERE/'lock.json';x=freeze()
    if p.exists():assert json.loads(p.read_bytes())==x
    else:save(p,x)
    print(len(x['targets']))
