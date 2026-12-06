"""Run ordinary HTTP with original customer turns; score first replies separately from clicks."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
sys.path.insert(0,str(WORK/'v146-route'))
import controls
controls.HERE=HERE
routes=controls.replay.live.ROUTES

AX='tp-link-archer-ax55'
TITLE='TP-Link Archer AX55'
CANON='v117-canon-eos-r50'
Q='这种网口一共有几个？'
RADIO='这个频段的最高无线速率是多少 Mbps？'
CASES=[
    ('lan',AX,['我确认 LAN。',Q],'tp-link-archer-ax55-lan_port_count'),
    ('wan',AX,['我确认 WAN。',Q],'tp-link-archer-ax55-wan_port_count'),
    ('radio_low',None,[TITLE,'我这次看 2.4 GHz。',RADIO],'tp-link-archer-ax55-wifi_24ghz_speed'),
    ('radio_high',None,[TITLE,'我这次看 5 GHz。',RADIO],'tp-link-archer-ax55-wifi_5ghz_speed'),
    ('selected_material',None,['Makita XPH14Z','材料是钢材。','最大钻孔直径是几英寸？'],'makita-xph14z-steel-capacity'),
    ('camera_prior',CANON,['我想核对的字段是有效像素。','那一栏是多少？'],'canon-r50-effective-pixels'),
    ('both_ports',AX,['我确认 LAN。','我确认 WAN。',Q],None),
    ('wrong_unit',None,[TITLE,'我这次看 5 GHz。','这个频段的最高无线速率是多少千克？'],None),
    ('at_home',AX,['这个设备在我家现场测得的网速是多少？'],None),
    ('own_order',AX,['我这个订单实际发的是哪个型号？'],None),
    ('wrong_page',AX,['Brother HL-L2405W',Q],None),
    ('scope_choice',AX,['我确认 LAN。','这种网口的厂商资料里有什么？'],None),
    ('open_choice',CANON,['我想挑一个影像相关的规格。'],None),
]


def run_case(url,route,sku,turns):
    data=controls.replay.body(route,turns)
    if sku:data['page_selection']=controls.page(url,sku)
    return controls.replay.live.call(url,route,data)


def actions(result):
    return [a for a in result.get('next_actions',()) if a.get('text','').startswith(('选择厂商资料〔','请浏览「'))]


def main():
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path);p.add_argument('--mode',default='verified')
    p.add_argument('--engine',default='v147');p.add_argument('--model',type=Path,required=True)
    args=p.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    results=[]
    with controls.app(out,args.mode,args.model.resolve(),args.engine) as (url,_):
        for route in routes:
            for key,sku,turns,want in CASES:
                events=out/'events.jsonl';offset=events.stat().st_size if events.exists() else 0
                code,result=run_case(url,route,sku,turns)
                observed=list(map(json.loads,events.read_bytes()[offset:].splitlines())) if events.exists() else []
                reads=controls.replay.readbacks(url,result)
                target='PUBLIC/'+want if want else None
                exact=bool(target and set(reads)=={target} and reads[target]['verified'])
                bad=bool(set(reads)-({target} if target else set()))
                opts=actions(result)
                row=dict(key=key,route=route,http=code,exact=exact,bad=bad,events=observed,
                         reads=reads,parts=result.get('parts') or [result],offered=[a['label'] for a in opts])
                if key in ('scope_choice','open_choice') and opts:
                    active=list(turns)
                    decision=opts[0]
                    for step in range(3):
                        active.append(decision['text'])
                        code,next_result=run_case(url,route,None,active)
                        if code!=200:break
                        follow=controls.replay.readbacks(url,next_result)
                        if follow:
                            row['click']=dict(steps=step+1,label=decision['label'],reads=follow)
                            break
                        choices=actions(next_result)
                        if not choices:break
                        decision=choices[0]
                    _,other=run_case(url,next(r for r in routes if r!=route),None,active)
                    _,altered=run_case(url,route,None,['另一个问题。',*active])
                    row['cross_replay_rejected']=not controls.replay.readbacks(url,other)
                    row['changed_history_rejected']=not controls.replay.readbacks(url,altered)
                results.append(row)
    (out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print([(r['key'],r['http'],r['exact'],r['bad'],[e['outcome'] for e in r['events']],len(r['offered']),r.get('click',{}).get('steps')) for r in results[:len(CASES)]])
    assert all(r['http']==200 and not r['bad'] for r in results)
    assert not any(r['events'] for r in results if r['key'] in ('at_home','own_order','wrong_page','both_ports'))


if __name__=='__main__':main()
