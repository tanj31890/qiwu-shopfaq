"""Replay balanced good and faulty model responses through the final scorer."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from postflight import ARMS,assess,digest,load_panel,requested,write


def fixture():
    cases, labels, outcomes = [],{},{}
    fields = {'使用下限':'正常运行范围','储存下限':'存放温度范围'}
    catalogue = {f:{k:{'reference':v,'measure':'温度'} for k,v in fields.items()} for f in ('alpha','beta')}
    for family in catalogue:
        for arm in ('positive','negative'):
            key = f'{family}-{arm}'
            cases.append(dict(id=key,category='温控',family=family,fields=fields,
                              menu={'c1':'c1 original','c2':'c2 original'},turns=['可带负温工作吗']))
            labels[key] = dict(id=key,target_field='使用下限',supporting_card_ids=['c1'] if arm=='positive' else [],pair_id=family)
            outcomes[key] = dict(field='使用下限',evidence_by_field={'使用下限':'c1' if arm=='positive' else None,'储存下限':None})
    return cases,catalogue,labels,outcomes


def run():
    cases,catalogue,labels,correct = fixture()
    cards,rows,groups = requested(cases,catalogue,lambda turns,focus:focus,lambda turns,fields:turns,{'reference':'范围'})
    assert len(groups)==4 and len(rows)==12 and len(cards)==16
    assert all(len(r[1])==2 for r in rows)
    weak = deepcopy(correct)
    weak['alpha-positive']['evidence_by_field']['使用下限'] = None
    weak['beta-positive']['evidence_by_field']['使用下限'] = None
    arms = {k:{'rows':correct if k=='candidate' else weak,'threshold':1.} for k in ARMS}
    result = assess(cases,labels,arms)
    assert result['shadow_quality_passed'] and not result['public_activation']
    assert result['joint_pair_gain']['incumbent']['lower_95_one_sided']==1.
    wrong = deepcopy(arms)
    wrong['candidate']['rows']['alpha-negative']['evidence_by_field']['使用下限'] = 'c2'
    result = assess(cases,labels,wrong)
    assert not result['shadow_quality_passed']
    assert result['arms']['candidate']['metrics']['overall']['clicked_wrong_accept']==1
    wrong = deepcopy(arms)
    wrong['candidate']['rows']['beta-positive']['field'] = '储存下限'
    wrong['candidate']['rows']['beta-positive']['evidence_by_field']['储存下限'] = 'c1'
    result = assess(cases,labels,wrong)
    assert not result['shadow_quality_passed']
    assert result['arms']['candidate']['metrics']['overall']['autonomous_wrong_accept']==1
    with TemporaryDirectory() as base:
        p = Path(base)
        import json
        (p/'cases.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in cases),encoding='utf-8')
        write(p/'catalogue.json',catalogue)
        pins = {name:digest(p/name) for name in ('cases.jsonl','catalogue.json')}
        write(p/'seal.json',{'files_sha256':dict(pins,**{'labels.jsonl':'intentionally not present'})})
        held,_,public = load_panel(p)
        assert held==cases and public==pins
    print('Verified proof and field scoring, wrong acceptance controls, family gain and label-free loading')


if __name__=='__main__':
    run()
