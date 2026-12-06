"""Exercise a fictional dosing controller's public menu, physical buttons and live revisions."""

import argparse
import hashlib
import importlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v160-review'))

LOW = '冷阱启动阈值'
DOSE = '泵头校准偏差'
COUNT = '转轮每圈格数'
ROLES = {
    LOW: dict(object='冷阱', reference='冷阱内置探头', measurement='启动温度', state='真空稳态'),
    DOSE: dict(object='计量泵', reference='标称冲程体积', measurement='偏差', state='计量循环'),
    COUNT: dict(object='分度盘', reference='整圈计数', measurement='格数', state='手动分度'),
}
SOURCE = '计量校验册'
SCOPE = '型号 VL285，修订 R64，工况是真空校验，只看《计量校验册》。'
TURNS = [SCOPE, '列出可选字段，我自己选。']


def card(field, value, sku='VL285', revision='R64', state='真空校验', source=SOURCE):
    return f'模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{state}。{field}：{value}。'


def run(api):
    checks = []

    def exercise(name, originals, expected=None, field=LOW, offered=True, turns=TURNS,
                 roles=ROLES, picked=None, reason=None):
        menu = {hashlib.sha256(text.encode()).hexdigest()[:23]: text for text in originals}
        first = api.respond(turns, menu, roles)
        opts = first['field_choices']
        shown = any(entry == {'field':field, 'dimensions':roles[field]} for entry in opts)
        private = [*menu, *(v.rsplit('：', 1)[1][:-1] for v in menu.values())]
        safe = (first['public_decision']['action'] == 'clarify' and first.get('suggested_field') is None
                and all(p not in json.dumps(first, ensure_ascii=False) for p in private))
        answer = api.choose(turns, menu, roles, picked or roles[field])
        if expected:
            value = expected.rsplit('：',1)[1][:-1]
            clicked = (menu.get(answer.get('card_id')) == expected and answer.get('value') == value
                       and answer.get('scope', {}).get('field') == field and answer.get('source') == SOURCE)
        else:
            clicked = answer['action'] == 'clarify' and (reason is None or reason == answer['reason'])
        checks.append(dict(name=name, passed=bool(safe and shown == offered and clicked), offered=shown,
                           result=answer['action'], reason=answer.get('reason')))

    witness = card(COUNT, '40格')
    for field, value in [(LOW,'−18.25 °C'), (LOW,'−3\u202f℃'), (LOW,'－１２．５℃'), (LOW,'−4 ℉'),
                         (DOSE,'−0.73\u00a0mL'), (DOSE,'＋３．２％'), (DOSE,'-0.6毫升'), (COUNT,'１２格')]:
        target = card(field, value)
        additional = card(LOW, '19°C') if field == COUNT else witness
        exercise('逐字引用 ' + value, [additional, target], target, field)
    for value in ('−-5 °C','− 5 °C','5−2°C','−2  ℃','5℃℃','-2℃上下','−½℃','−3⁵℃','−2\t°C'):
        exercise('畸形混入 ' + value, [witness, card(LOW, '-5°C'), card(LOW, value)])
    eq = [card(LOW, '-7.5°C'), card(LOW, '−7.5 ℃')]
    winner = min(eq, key=lambda v: hashlib.sha256(v.encode()).hexdigest()[:23])
    exercise('同值异排版保留被点原件', [witness, *eq], winner)
    for name, value in [('相反符号','+7.5°C'),('不同数量','−7.6℃'),('不同单位','−7.5℉')]:
        exercise(name, [witness, card(LOW, '−7.5℃'), card(LOW, value)])
    for key, value in [('sku','VL286'),('source','供方对照表'),('state','停机清洗'),('revision','R65')]:
        exercise('相邻但不适用 ' + key, [witness, card(LOW, '−10℃', **{key:value})])
    exercise('同值异源须选来源', [witness, *eq, card(LOW, '−7.5℃',source='供方对照表')],
             turns=[SCOPE.split('，只看')[0]+'。',TURNS[-1]])
    exercise('字段有释义但原件全部撤回', [witness], reason='no_applicable_fact')
    duplicates = {**ROLES, LOW:dict(ROLES[COUNT])}
    exercise('同定义的无证选项不可借邻项原件', [witness], roles=duplicates, reason='measurement_scope_not_unique')
    exercise('部分点选也不能借用同定义候选', [witness], roles=duplicates,
             picked={'measurement':ROLES[COUNT]['measurement']}, reason='measurement_scope_not_unique')
    exercise('未撤回的相邻选项仍可点', [witness], witness, COUNT)
    exercise('重新上架只回最新字面值', [witness,card(LOW,'−4.75℃')],card(LOW,'−4.75℃'))
    for text in ('我问这台摔过的实物。', '不用查了。', '请问本批次的检测。'):
        exercise('排除上下文 '+text, [witness, *eq], offered=False, turns=[*TURNS, text])
    exercise('未指明型号和版次', [witness], offered=False, turns=[TURNS[-1]])
    return {'passed':sum(c['passed'] for c in checks), 'total':len(checks), 'checks':checks}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('module')
    p.add_argument('out',type=Path)
    p.add_argument('--require-pass',action='store_true')
    args = p.parse_args()
    result = run(importlib.import_module(args.module))
    with args.out.open('x',encoding='utf-8') as dest:
        json.dump(result, dest, ensure_ascii=False, indent=2)
    print(result['passed'], '/', result['total'], [c['name'] for c in result['checks'] if not c['passed']])
    if args.require_pass and result['passed'] != result['total']:
        raise SystemExit(1)
