"""Check same-menu supervision and whole-menu calibration without running the ranker."""

from collections import defaultdict
import importlib.util
import json

from assemble_intents import HERE,card,contrasts,samples,scope
from authority_metrics import panel_oracle
from calibrate import calibrate,cutoff
from plan import authorize
from postflight import CALIBRATION,calibration_rows,core,COMPANION


def denies(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError('An invalid condition was accepted')


def checks():
    threshold,stats = calibrate([(1.,False),(3.,True)],[(2.,False),(3.,True),(4.,True)])
    assert 2.<threshold<3. and stats['all_options_at_previous_threshold']['wrongly_accepted']==1
    assert stats['all_options_at_full_menu_threshold']['wrongly_accepted']==0
    assert stats['all_options_at_full_menu_threshold']['correctly_accepted']==2
    assert cutoff([(0.,False)])>0.
    denies(lambda:cutoff([(float('nan'),True)]))
    axes = {'object':'部件','reference':'基准','measurement':'测量','state':'状态'}
    cal_cases,_,_ = core.load_panel(CALIBRATION,labels=True)
    cal_labels = {r['id']:r for r in core.lines(CALIBRATION/'labels.jsonl')}
    spec = importlib.util.spec_from_file_location('legacy_authority_metrics',HERE.parent/'v164-training/authority_metrics.py')
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    denies(lambda:legacy.panel_oracle(cal_cases,cal_labels))
    assert len(panel_oracle(cal_cases,cal_labels))==72
    blind_public,_,_ = core.load_panel(COMPANION)
    blind_arity = defaultdict(list)
    for row in blind_public:
        blind_arity[row['id'].rsplit('-',1)[0]].append(set(row['menu']))
    assert len(blind_arity)==12 and all(len(group)==2 and group[0]!=group[1] for group in blind_arity.values())
    probes,cal_cards = calibration_rows(CALIBRATION,lambda turns,focus:focus,lambda turns,fields:turns,axes)
    assert len(probes)==216 and len(cal_cards)>len(probes)
    nulls = sum(not r[2] for r in probes)
    assert nulls==36
    assert all(len({card(cal_cards[k].replace('虚构商品资料｜','模拟资料｜',1))['field'] for k in ids})==3 for _,ids,_,_ in probes)

    active,_ = samples()
    examples,cards = contrasts(active)
    by = defaultdict(list)
    for group in examples:
        if group['gold']:
            by[group['comparison_menu']].append(group)
    assert len(by)==29 and len(examples)==174
    for rows in by.values():
        assert len(rows)==3 and len({tuple(r['ids']) for r in rows})==1
        assert len({r['gold'][0] for r in rows})==3 and len({scope(cards[r['gold'][0]]) for r in rows})==1
    fit = core.read(HERE/'dataset/receipt.json')
    assert fit['rows']['train']['added']==len(examples)
    accepted = dict(scope='shopfaq-v166-final-training',user_approved=True,config_sha256='test',expires_at_epoch=3000)
    assert authorize(accepted,'test',2300,1000)==1000
    denies(lambda:authorize(dict(accepted,scope='shopfaq-v165-final-training'),'test',2300,1000))
    denies(lambda:authorize(accepted,'different',2300,1000))
    print(json.dumps(dict(same_menu_training_families=len(by),natural_fit_rows=len(examples),
                          all_option_calibration=len(probes),expected_nulls=nulls,threshold_controls=4,approval_controls=3,
                          changed_card_identity_control=True)))


if __name__=='__main__':
    checks()
