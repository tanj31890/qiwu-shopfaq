"""Retest inherited scope controls and independent correction families."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import runpy
import sys

import corrections as api


WORK=Path(__file__).resolve().parents[1]


@contextmanager
def search(folder):
    old=sys.path[:]
    sys.path.insert(0,str(WORK/folder))
    try:
        yield
    finally:
        sys.path[:]=old


def checks():
    with search('v166-scope'):
        from check_questions import run as questions
        control=runpy.run_path(str(WORK/'v166-scope/check_regressions.py'))
    groups = [questions(api), control['probe'](api,True), control['directory'](api)['checks'],
              control['exercise'](api), control['exact'](api)['checks'], control['dialogue'](api,2)['checks'],
              control['measurement'](api)['checks']]
    totals=sum(len(group) for group in groups)
    for group in groups:
        assert all(row['passed'] for row in group), [row['name'] for row in group if not row['passed']]
    quantity=control['controls'](api)
    assert all(quantity.values())
    inherited=totals+len(quantity)
    assert inherited==300,inherited
    with search('v168-data'):
        import spot
    rows=list(spot.run(api))
    assert len(rows)==24 and all(row['passed'] for row in rows)
    current=next(row for row in rows if row['axis']=='revision' and row['variant']=='corrected')
    interactions=[('实物','这台已经加装了把手。'),('订单','再核对我的订单实付多少钱？'),
                  ('多问','两个字段同时报多少？'),('未确定','修订 D6？'),('未知改口','修订改为D6。')]
    for name,extra in interactions:
        turns=current['turns']+[extra]
        offered=api.respond(turns,current['offered_cards'],current['roles'])
        selected=api.choose(turns,current['click_cards'],current['roles'],next(iter(current['roles'].values())))
        assert offered['field_choices']==[] and selected['action']=='clarify',(name,offered,selected)
    return dict(inherited=inherited, new_cases=len(rows), positive_or_safe=sum(row['passed'] for row in rows),
                additional_interaction_checks=len(interactions))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    result=json.dumps(checks(),ensure_ascii=False,sort_keys=True)+'\n'
    if args.out:
        with args.out.open('x',encoding='utf8') as f:
            f.write(result)
    print(result,end='')
