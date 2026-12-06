"""Replay the frozen tests and the normal product, physical item and signed-order checks."""
import importlib.util
import json
from pathlib import Path
import sys


HERE=Path(__file__).resolve().parent
FROZEN=HERE.parent/'v144-state-http'
PRIOR=HERE.parent/'v143-state-http'


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base=load('previous_verification',FROZEN/'verify.py')
base.base.v142.HERE=HERE
replay,service=base.replay,base.service


def contrast(out):
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for candidate in (FROZEN,HERE):
        folder=out/candidate.name
        folder.mkdir()
        base.base.v142.HERE=candidate
        with service(folder,'verified',None,5) as url:
            for route in replay.live.ROUTES:
                cases=[('wrong_card',['我查本人订单的装箱记录。','我手里这箱现在有充电器吗？另外按原厂规格，轮子是什么材质？']),
                       ('merchant',['轻舟65W充电器是什么接口？']),
                       ('manufacturer',['我确认商品是 Osprey Daylite Plus 20L。','厂商标称容量是多少？']),
                       ('other_scope',['我这笔订单实际寄出的是什么颜色？'])]
                for key,turns in cases:
                    code,r=replay.live.call(url,route,replay.body(route,turns))
                    parts=r.get('parts') or [r]
                    refs=[dict(id=c['id'],version=c['version']) for p in parts for c in p.get('citations',[])]
                    rows.append(dict(host=candidate.name,route=route,key=key,status=code,refs=refs,
                                     parts=[{k:v for k,v in p.items() if k in ('action','topic','text','missing','facts')} for p in parts]))
    (out/'summary.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    prior={(r['route'],r['key']):r for r in rows if r['host']==FROZEN.name}
    for row in rows:
        if row['host']!=HERE.name:continue
        old=prior[row['route'],row['key']]
        assert old['status']==row['status']==200
        if row['key']=='wrong_card':
            assert not row['refs'] and len(row['parts'])==2 and '清点' in row['parts'][0]['text'] and row['parts'][1]['missing']==['product_id'],row
            if row['route']=='/api/chat':assert old['refs'] and old['refs'][0]['version']=='catalog' and len(old['parts'])==1
        else:
            assert old['parts']==row['parts'] and old['refs']==row['refs'],row
    print('regression and normal comparisons',len(rows))


if __name__=='__main__':
    sys.modules['verify']=sys.modules[__name__]
    suite,out=sys.argv[1],Path(sys.argv[2]).resolve()
    if suite=='contrast':contrast(out)
    elif suite=='context':load('scope_controls',FROZEN/'context_checks.py').run(out)
    elif suite=='signed':load('account_controls',FROZEN/'check_signed.py').run(out)
    elif suite=='privacy':load('mixed_controls',PRIOR/'boundaries.py').main(out)
    elif suite in ('independent','fresh','historical'):base.base.run(suite,out)
    elif suite=='state':load('state_controls',HERE.parent/'v142-state-http/controls.py').run(out)
    elif suite=='order':
        out.mkdir(exist_ok=False,parents=True)
        r=load('order_controls',PRIOR/'release_checks.py').test_anonymous(out)
        (out/'summary.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    elif suite=='opened_audit':
        audit=HERE.parent/'v143-state-audit'
        sys.path.insert(0,str(audit))
        load('open_audit',audit/'evaluate.py').run(HERE.name,out,None)
        from rescore import rescore
        (out/'adjudicated.json').write_text(json.dumps(rescore(out),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    else:raise SystemExit('Unknown suite')
