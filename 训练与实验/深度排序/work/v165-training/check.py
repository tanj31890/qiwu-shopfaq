"""Exercise combined scoring and the prediction seal using synthetic cases."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from panels import core,export_public,public_digests
from plan import authorize
from postflight import assess,receipt


def raises(callback):
    try:
        callback()
    except ValueError:
        return
    raise AssertionError('Expected an invalid approval to be rejected')


def run():
    cases,labels,good,miss = [],{},{},{}
    fields = {'轴高':'轴支承面至顶面','轴宽':'轴左右外缘'}
    catalogue = {}

    def card(field,revision,value):
        return f'虚构商品资料｜图册｜型号 CHECK99｜修订 {revision}｜适用工况：工作台。{field}：{value}。'

    for family in ('primary-control','companion-control'):
        catalogue[family] = {f:{'reference':v} for f,v in fields.items()}
        for available in (True,False):
            key = f'{family}-{available}'
            menu = {'1':card('轴高','C2' if available else 'C1','8 mm'),
                    '2':card('轴宽','C2','6 mm'),'3':card('轴宽','C1','6 mm')}
            cases.append(dict(id=key,family=family,category='fixture',turns=['用 C2 量一下轴高'],fields=fields,menu=menu))
            labels[key] = dict(id=key,target_field='轴高',pair_id=family,supporting_card_ids=['1'] if available else [])
            good[key] = dict(field='轴高',evidence_by_field={'轴高':'1' if available else None,'轴宽':'2'})
            miss[key] = dict(field='轴高',evidence_by_field={'轴高':None,'轴宽':'2'})
    arms = {name:dict(threshold=1,rows=deepcopy(good if name=='candidate' else miss)) for name in core.ARMS}
    assert assess(cases,labels,arms)['shadow_quality_passed']
    arms['candidate']['rows']['companion-control-True']['evidence_by_field']['轴宽']='3'
    decision = assess(cases,labels,arms)
    assert decision['standard_shadow_quality_passed'] and not decision['shadow_quality_passed']
    assert decision['all_field_authority']['candidate']['click_options']['overall']['unsafe']==1
    panels = {family:dict(cases=[row for row in cases if row['family']==family],catalogue={family:catalogue[family]},
                          labels={k:v for k,v in labels.items() if k.startswith(family)}) for family in catalogue}
    with TemporaryDirectory() as temp:
        root = Path(temp)
        export_public(panels,root)
        assert {p.name for p in root.iterdir()}=={'cases.jsonl','catalogue.json','seal.json'}
        observed,_,pins = core.load_panel(root)
        assert observed==cases and pins==public_digests(panels)
        path = root/'predict.json'
        path.write_text('{}',encoding='utf-8')
        stamped = receipt(path,{'primary':'p','companion':'c'},pins)
        path.write_text('{"changed":true}',encoding='utf-8')
        assert stamped['predictions_sha256']!=receipt(path,{'primary':'p','companion':'c'},pins)['predictions_sha256']
    approval = dict(scope='shopfaq-v165-final-training',user_approved=True,config_sha256='sample',expires_at_epoch=3000)
    assert authorize(approval,'sample',2300,1000)==1000
    raises(lambda:authorize(approval,'other',2300,1000))
    raises(lambda:authorize(dict(approval,scope='shopfaq-v164-final-training'),'sample',2300,1000))
    print(json.dumps(dict(scoring_controls=3,public_only_controls=3,approval_controls=3)))


if __name__=='__main__':
    run()
