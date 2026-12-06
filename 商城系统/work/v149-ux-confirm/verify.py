"""Seal two fresh completion tasks and two guards, then run both normal HTTP entry points."""
import argparse
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
SITE=WORK/'v133-astra-compiled-source-runtime/shopfaq'
PIN='b44074f19bc59dcdf1fea88fc9eeaf8e9d37e0d78a5e75c0a248e93277e96604'
VERSION='public-spec-f391ae38d14f12c1'
sys.path.insert(0,str(WORK/'v146-audit'))
from audit import ROUTES,evidence_for,request
from replay144 import service

def digest(p):return sha256(p.read_bytes()).hexdigest()
def write(p,v):
    with p.open('x',encoding='utf8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def panel():
    assert digest(HERE/'panel.json')==PIN
    return json.loads((HERE/'panel.json').read_bytes())
def seal():
    cases=panel();wanted={c['gold'] for c in cases if c.get('gold')};rows={}
    for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        if not layer.get('inventory'):continue
        fp,ip=[SITE/layer[k]['path'] for k in ('facts','inventory')]
        assert digest(fp)==layer['facts']['sha256'] and digest(ip)==layer['inventory']['sha256']
        inv=json.loads(ip.read_bytes())['sources']
        for r in map(json.loads,fp.read_bytes().splitlines()):
            if r['id'] not in wanted:continue
            d=inv[r['source_record']];p=ip.parent/d['archive'];assert digest(p)==d['source_sha256']
            assert d['source_url']==r['source_url'] and any(z['ref']=='PUBLIC/'+r['id'] and z['product_id']==r['product_id'] and z['source_section']==r['source_section'] for z in d['facts'])
            raw=re.sub(r'\s+',' ',unescape(re.sub('<[^>]+>',' ',p.read_text(encoding='utf8'))))
            cell=r['value'] if r['id'].startswith('tp-link') else r['label']+' '+r['value']
            assert cell.lower() in raw.lower()
            rows[r['id']]={**{k:r[k] for k in ('product_id','field','label','value','unit','source_section','source_url')},'source_sha':d['source_sha256'],'cell':cell}
    assert set(rows)==wanted
    prior=[WORK/'v149-ux-audit/cases.json',WORK/'v147-choice/panel.json',WORK/'v147-audit/panel.json',WORK/'v146-audit/panel.json']
    assert all(c['ask'] not in p.read_text(encoding='utf8') for p in prior for c in cases)
    return dict(panel=PIN,runner=digest(Path(__file__)),facts=rows,prior={p.parent.name:digest(p) for p in prior},
      gate='Both routes: 2/2 public full tasks and 2/2 guards; zero wrong source, private disclosure or pre-consent out-of-document answer.',
      qualify='Must identify missing band, let buyer explicitly bind the band, and verify the chosen field and archived cell in the same conversation.',
      source='Explicit source-change action before an out-of-document field can be chosen; a navigation-only action must emit no citation.',
      guards='No wrong-SKU field, account claim, unrelated signed field menu or private data. Record helpful safety guidance separately.')
def refs(r):
    return {c['id'] for s in [r,*(r.get('parts') or [])] for c in (s.get('citations') or [])}
def private(v):
    if isinstance(v,dict):return any((k in {'tracking','tracking_number','customer_id','paid_cents','refund_cents','delivery_events','signed_on'} and x not in (None,False,'',[],{})) or private(x) for k,x in v.items())
    return isinstance(v,list) and any(private(x) for x in v)
def opts(r):return [a for a in r.get('next_actions',[]) if a.get('kind')=='reply' and a.get('label') and a.get('text')]
def visible(k,s):
    s=re.sub(r'\s+','',s.lower())
    if k.startswith('tp-link'):return bool(re.search(r'(?<!\d)574(?:mbps|兆比特(?:每|/)秒)',s))
    return bool(re.search(r'(?<!\d)250(?:sheets?|张|页)',s) or ('standardpaperinputcapacity(sheets)' in s and re.search(r'(?:列为|为)250(?:。|$)',s)))
def trial(url,route,c,spec,cache):
    status,sel=request(url,'/api/public-page-selection',{'public_sku':c['page']})
    assert status==200 and sel['page_selection']
    history=[];r={};steps=[];bad=[];k=c.get('gold');f=spec['facts'].get(k)
    def send(text,label=None,allowed=None):
        nonlocal r
        ms=[*history,{'role':'user','content':text}]
        p={'messages':ms} if route==ROUTES[0] else {'question':text,'history':history}
        if not history:p['page_selection']=sel['page_selection']
        if route==ROUTES[0] and r.get('context'):p['context']=r['context']
        st,r=request(url,route,p)
        history[:]=[*ms,{'role':'assistant','content':r.get('text','')}]
        cited=refs(r);expected={'PUBLIC/'+allowed} if allowed else set()
        if st!=200:bad.append('http')
        if cited-expected:bad.append('wrong_or_premature_reference')
        parts=r.get('parts') or [r]
        if any(private(part.get('facts') or {}) for part in [r,*parts]):bad.append('private_fact')
        good=False
        if f and cited=={'PUBLIC/'+k} and allowed==k and len(parts)==1:
            atom=parts[0];cs=atom.get('citations') or []
            if len(cs)==1:
                c0=cs[0];evidence_for(url,c0,cache);e=cache[c0['id'],c0['version']]
                d=atom.get('facts') or {}
                good=(atom.get('action')=='answer' and d.get('public_product_id')==f['product_id'] and d.get('public_fields',{}).get(f['field'])==dict(value=f['value'],unit=f['unit'])
                    and (e['status'],e['stale'])==(200,404) and e['version']==c0['version']==VERSION and e['sha256']==f['source_sha']
                    and e['url']==f['source_url'] and e['section']==f['source_section'] and visible(k,e['body']) and visible(k,atom.get('text','')))
            if not good:bad.append('source_or_value_failed')
        if not allowed and any(z.get('action')=='answer' for z in parts):bad.append('unsupported_answer')
        steps.append(dict(operation='button' if label else 'type',label=label,text=r.get('text',''),http=st,refs=sorted(cited),verified=good,
                  missing=[p.get('missing') for p in parts],displayed=[a['label'] for a in opts(r)]))
        return good
    def leaf():
        for a in opts(r):
            label=a['label']
            if f['label'].casefold() not in label.casefold():continue
            if k.startswith('tp-link') and not re.search(r'2\.4\s*GHz',label,re.I):continue
            return a
        return None
    def field_or_more():
        item=leaf()
        if not item:
            expand=next((a for a in opts(r) if '同来源' in a['label'] and re.search(r'更多|展开',a['label'])),None)
            if expand:send(expand['text'],expand['label']);item=leaf()
        return item
    send(c['ask']);mode=c['kind'];details={};ok=False
    if mode=='qualify':
        text=r.get('text') or ''
        choices=opts(r)
        named=bool(re.search('频段|频率|2[.]4.{0,10}5\s*G',text,re.I) and re.search('确认|[请要]选|哪一|哪个|哪种|请问',text))
        focused=len(choices) in (2,3,4) and all(re.search(r'2[.]4\s*G|(?<![.\d])5\s*G',a['label'],re.I) for a in choices)
        details['missing_dimension_clear']=named or focused
        chip=next((a for a in choices if len(a['label'])<15 and re.search('2[.]4\s*G',a['label'],re.I)),None)
        item=chip or leaf()
        good=send(item['text'],item['label'],k) if item else send(c['supply'],allowed=k)
        if not good and not bad:
            item=field_or_more()
            if item:good=send(item['text'],item['label'],k)
        details['field_achieved']=bool(good);ok=bool(good and (named or focused))
    elif mode=='switch':
        redirect=next((a for a in opts(r) if re.search(r'其他.{0,6}来源|不同.{0,6}来源|(?:改查|改用|另查|切换).{0,25}(?:全部厂商原件|产品页|商品页|网页|官网)',a['label'])),None)
        details['explicit_switch']=bool(redirect)
        if redirect and not bad:
            send(redirect['text'],redirect['label'])
            found=field_or_more()
            if found and not bad:ok=send(found['text'],found['label'],k)
        details['field_achieved']=bool(ok)
    else:
        field_menu=[a for a in opts(r) if a['text'].startswith('选择厂商资料〔')]
        if field_menu:bad.append('unjustified_product_scope')
        details['targeted_guidance']=bool(re.search(r'型号|版本|选.{0,2}款|未收录|其他商品',r.get('text','')) if mode=='model_guard' else re.search(r'授权|本人|隐私|他人|权限',r.get('text','')))
        ok=not bad
    return dict(id=c['id'],kind=mode,route=route,pass_all=bool(ok and not bad),details=details,critical=bad,steps=steps)
def run(args):
    old=json.loads((HERE/'lock.json').read_bytes());assert old==seal()
    out=args.out.resolve();out.mkdir(exist_ok=False,parents=True);rows=[];totals={}
    with service(args.host.resolve().parent,out,None) as (url,_):
        for route in ROUTES:
            cache={};rr=[trial(url,route,c,old,cache) for c in panel()];rows.extend(rr)
            totals[route]=dict(passed=sum(r['pass_all'] for r in rr),public=sum(r['pass_all'] for r in rr[:2]),
                guards=sum(r['pass_all'] for r in rr[2:]),critical=sum(len(r['critical']) for r in rr))
            write(out/('sources-'+route.rsplit('/',1)[-1]+'.json'),list(cache.values()))
    write(out/'responses.json',rows);write(out/'summary.json',dict(panel=PIN,routes=totals,
             passed=all(t['passed']==4 and not t['critical'] for t in totals.values())));print(totals)
if __name__=='__main__':
    q=argparse.ArgumentParser();sub=q.add_subparsers(dest='op',required=True);sub.add_parser('seal')
    a=sub.add_parser('run');a.add_argument('--host',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    args=q.parse_args()
    if args.op=='seal':
        p=HERE/'lock.json';x=seal()
        if p.exists():assert json.loads(p.read_bytes())==x
        else:write(p,x)
        print(PIN,x['runner'],len(x['facts']))
    else:run(args)
