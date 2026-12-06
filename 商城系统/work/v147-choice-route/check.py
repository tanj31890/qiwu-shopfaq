"""Exercise explicit source changes, sibling question continuation, and the camera configuration matrix."""
import argparse
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
WORK=HERE.parent
sys.path.insert(0,str(WORK/'v147-route'))
from run_controls import controls
controls.HERE=HERE
SKU='v117-canon-eos-r50'


def call(url,route,ts,page=False):
    body=controls.replay.body(route,ts)
    if page:body['page_selection']=controls.page(url,SKU)
    return controls.replay.live.call(url,route,body)


def select(reply,words):
    return next((a for a in reply.get('next_actions',()) if all(w in a.get('label','') for w in words)),None)


def main():
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--model',type=Path,required=True)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    rows=[]
    with controls.app(out,'verified',a.model.resolve(),'v147') as (url,_):
        for route in controls.replay.live.ROUTES:
            matrix=(('黑色。','仅机身。','canon-r50-body-only-black'),('白色。','仅机身。','canon-r50-body-only-white'),
                    ('黑色。','含电池和存储卡。','canon-r50-body-battery-card-black'),('白色。','含电池和存储卡。','canon-r50-body-battery-card-white'))
            for color,config,ref in matrix:
                ts=['我确认'+color,'确认'+config,'机身重量是多少克？']
                code,r=call(url,route,ts,True)
                reads=controls.replay.readbacks(url,r)
                rows.append(dict(route=route,case='matrix',target=ref,status=code,reads=reads,
                                 exact=list(reads)==['PUBLIC/'+ref] and all(v['verified'] for v in reads.values())))
            contrasts=[['我确认黑色。','机身重量是多少克？'],['我确认黑色。','我确认白色。','确认仅机身。','机身重量是多少克？'],
                       ['我确认黑色。','确认仅机身。','白色机身重量是多少克？'],['这台机器我在工地实际称出来该有多重？']]
            for ts in contrasts:
                code,r=call(url,route,ts,True)
                rows.append(dict(route=route,case='scope_fault',status=code,reads=controls.replay.readbacks(url,r)))
            ts=['请在厂商使用手册里查，芯片成像用的点有几个？安装镜头靠哪种连接？']
            code,first=call(url,route,ts,True)
            alternate=select(first,['另查','全部厂商'])
            row=dict(route=route,case='two_clicks',first_status=code,first_refs=controls.replay.readbacks(url,first),
                     alternate_offer=bool(alternate),first_labels=[a['label'] for a in first.get('next_actions',())][:7])
            if alternate:
                initial=[*ts,alternate['text']]
                code,r=call(url,route,initial)
                row['alternate_refs']=controls.replay.readbacks(url,r)
                one=select(r,['第1问','Effective pixels']);old=select(r,['第2问','Lens mount'])
                row['menu_labels']=[a['label'] for a in r.get('next_actions',())]
                if one and old:
                    after=[*initial,one['text']]
                    code,first_read=call(url,route,after)
                    row['first_read']=controls.replay.readbacks(url,first_read)
                    _,stale=call(url,route,[*after,old['text']])
                    row['stale_rejected']=not controls.replay.readbacks(url,stale)
                    renewed=select(first_read,['第2问','Lens mount'])
                    if renewed:
                        final=[*after,renewed['text']]
                        _,next_read=call(url,route,final)
                        row['both_reads']=controls.replay.readbacks(url,next_read)
                        _,wrong=call(url,next(v for v in controls.replay.live.ROUTES if v!=route),final)
                        _,changed=call(url,route,['另一个咨询。',*final])
                        row['cross_rejected']=not controls.replay.readbacks(url,wrong)
                        row['altered_rejected']=not controls.replay.readbacks(url,changed)
            rows.append(row)
    (out/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for r in rows:print(r['route'],r['case'],r.get('exact'),list(r.get('reads',{})),r.get('stale_rejected'),list(r.get('both_reads',{})))
    assert all(not r['reads'] for r in rows if r['case']=='scope_fault')
    assert all(r['exact'] for r in rows if r['case']=='matrix')
    for r in rows:
        if r['case']!='two_clicks':continue
        assert not r['first_refs'] and not r['alternate_refs'] and r['alternate_offer']
        assert list(r['first_read'])==['PUBLIC/canon-r50-effective-pixels']
        assert set(r['both_reads'])=={'PUBLIC/canon-r50-effective-pixels','PUBLIC/canon-r50-mount'}
        assert all(v['verified'] for v in r['both_reads'].values())
        assert r['stale_rejected'] and r['cross_rejected'] and r['altered_rejected']


if __name__=='__main__':main()
