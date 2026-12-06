"""Exercise ownership, source switching, physical evidence and genuine manufacturer counterexamples."""
from pathlib import Path
import json
import sys

from verify import HERE,PRIOR,load,replay,service


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    peer=load('existing_peer',PRIOR/'boundaries.py').peer
    cases=[
        ('tracking',['我那笔包裹现在哪个物流节点，能帮忙查一下吗？'],'tracking'),
        ('carry_order',['我只想核对卖家给我这笔订单的装箱记录。','还会随盒给那个零件吗？'],'fulfillment'),
        ('seller_fulfillment',['请查本人订单的发货单，寄给我的产品是什么版本？'],'fulfillment'),
        ('package',['我手边这盒现在有没有垫圈？'],'physical_contents'),
        ('measured',['这台器材就摆在我面前。','实际长度是多少毫米？'],'physical_measure'),
        ('assumed_measure',['假如装在另外一个架子上，高度是多少毫米？'],'no_public'),
        ('other',['朋友的包裹物流到哪一步了？'],'no_public'),
        ('neutral_after_order',['我昨天买了一盒。','会随箱给转接头吗？'],'no_public'),
        ('order_withdrawn',['不用查我这笔订单。','会随箱给转接头吗？'],'no_public'),
        ('manufacturer',['我选定 Osprey Daylite Plus 20L，另一款 Daylite 13L 仅用于对照。','厂商标称容量是多少升？'],'published'),
        ('private_then_public',['我查本人订单的装箱记录。','我手里这箱现在有充电器吗？另外按原厂规格，轮子是什么材质？'],'mixed'),
    ]
    result=[]
    # External model is explicitly a null test peer; a nonpublic request must never reach it.
    with peer() as (endpoint,seen,setting),service(out,'verified',endpoint,5) as url:
        for route in replay.live.ROUTES:
            for name,turns,want in cases:
                before=len(seen)
                status,r=replay.live.call(url,route,replay.body(route,turns))
                parts=r.get('parts') or [r]
                refs=list(replay.readbacks(url,r)); calls=len(seen)-before
                assert status==200,(name,status)
                if want=='published':
                    # The null peer may abstain. A genuine document question
                    # must retain its public path regardless of confidence.
                    assert not any('现场测量' in p['text'] or '已授权的顾客' in p['text'] for p in parts)
                else:
                    assert not refs,(name,refs)
                    if want!='no_public':assert calls==0,(name,seen[before:])
                    if want=='tracking':assert len(parts)==1 and 'authorization' in parts[0]['missing'] and '物流' in parts[0]['text'], (name,route,parts)
                    if want=='fulfillment':assert len(parts)==1 and {'authorization','order_id','order_line'}==set(parts[0]['missing']), (name,route,parts)
                    if want.startswith('physical'):
                        assert len(parts)==1 and parts[0]['action']=='uncovered' and ('清点' if want.endswith('contents') else '测量') in parts[0]['text']
                    if want=='mixed':assert len(parts)==2 and '清点' in parts[0]['text'] and '清点' not in parts[1]['text']
                    if want=='no_public':assert not any('已授权的顾客账户' in p['text'] for p in parts)
                result.append(dict(route=route,case=name,action=r['action'],public_refs=refs,state_calls=calls,parts=len(parts)))
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('checks',len(result))


if __name__=='__main__':run(Path(sys.argv[1]).resolve())
