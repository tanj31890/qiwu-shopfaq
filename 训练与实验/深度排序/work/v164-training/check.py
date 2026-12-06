"""Verify that scope errors on alternate clicks and unequal probes cannot pass."""

import json

from authority_metrics import coverage,panel_oracle
from plan import authorize
from profile_gpu import choose


def rejects(callback,exception):
    try:
        callback()
    except exception:
        return
    raise AssertionError('Expected to reject an invalid test input')


def control():
    def card(field,rev,value):
        return f'虚构商品资料｜文档甲｜型号 T001｜修订 {rev}｜适用工况：装上轴。{field}：{value}。'

    menu = dict(m1=card('轴高','C6','8 cm'),m2=card('轴宽','C6','7 cm'),m3=card('轴宽','C5','7 cm'))
    cases = [dict(id='p',family='fixture',fields={'轴高':'','轴宽':''},menu=menu),
             dict(id='n',family='fixture',fields={'轴高':'','轴宽':''},menu=dict(menu,m1=card('轴高','C5','8 cm')))]
    labels = {'p':dict(pair_id='f1',target_field='轴高',supporting_card_ids=['m1']),
              'n':dict(pair_id='f1',target_field='轴高',supporting_card_ids=[])}
    model = {'candidate':{'rows':{'p':{'evidence_by_field':{'轴高':'m1','轴宽':'m3'}},
                                  'n':{'evidence_by_field':{'轴高':None,'轴宽':'m2'}}}}}
    failing = coverage(cases,labels,model)['candidate']
    assert failing['click_options']['revision']==dict(options=4,eligible=3,answered=3,correct_answered=2,unsafe=1,missing_rejected=1)
    assert failing['families_with_any_unsafe']==1 and failing['upper_95_family_risk_if_independent_and_zero_observed'] is None
    model['candidate']['rows']['p']['evidence_by_field']['轴宽']='m2'
    passing = coverage(cases,labels,model)['candidate']
    assert passing['click_options']['overall']['unsafe']==0 and passing['click_options']['overall']['correct_answered']==3
    cases[1]['menu']['m1']=card('轴高','C5','9 cm')
    rejects(lambda:panel_oracle(cases,labels),ValueError)

    def prof(micro,reserved,speed,pairs=240):
        return dict(status='measured',microbatch=micro,peak_reserved=reserved,memory_bytes=100,
                    pairs_per_second=speed,benchmark_pairs=pairs,stress_pairs=200)
    assert choose([prof(8,40,10),prof(12,65,13),prof(24,94,50)])==12
    assert choose([prof(8,40,10),prof(12,65,13),prof(24,85,15)])==24
    rejects(lambda:choose([prof(8,40,10),prof(24,85,11,260)]),RuntimeError)
    rejects(lambda:choose([prof(8,91,10)]),RuntimeError)

    permission = dict(scope='shopfaq-v164-final-training',user_approved=True,config_sha256='pinned',expires_at_epoch=3000)
    assert authorize(permission,'pinned',2300,1000)==1000
    rejects(lambda:authorize(dict(permission,scope='shopfaq-v163-final-training'),'pinned',2300,1000),ValueError)
    rejects(lambda:authorize(permission,'altered',2300,1000),ValueError)
    print(json.dumps(dict(all_field_controls=3,profile_controls=4,approval_controls=3)))


if __name__=='__main__':
    control()
