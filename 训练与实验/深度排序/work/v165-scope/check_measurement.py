"""Development controls for final field/source directives and live catalogue changes."""

import argparse
import hashlib
import json
from pathlib import Path

import measurement_scope
import dialogue_scope

FIELD = '摇臂铰孔间距'
SECOND = '软垫外缘厚度'
ROLES = {
    FIELD: dict(object='摇臂', reference='白榆绘图架的两处铰孔中心', measurement='间距', state='常温水平'),
    SECOND: dict(object='软垫', reference='白榆绘图架的两外表面', measurement='厚度', state='常温水平'),
}
SCOPE = dict(sku='HD602', revision='R53', condition='常温水平', source='支架检测簿')
D = '型号 HD602，修订 R53，工况是常温水平，只看《支架检测簿》。'
OTHER = dict(sku='HD60', revision='R5', condition='常温', source='检测簿')
ASK = '我只看摇臂两端的间距。'


def card(field, value, **changes):
    attributes = {**SCOPE, **changes}
    return ('模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。'
            + field + '：' + value + '。').format(**attributes)


def menu(docs):
    return {hashlib.sha256(x.encode()).hexdigest()[:20]: x for x in docs}


def run(api):
    rows = []
    original = card(FIELD, '173.4 mm')
    witness = card(SECOND, '21 mm')
    docs = [original, witness]

    def add(name, turns, docs, expected=None, *, offered=True, current=None, picked=None):
        initial = menu(docs)
        actual = initial if current is None else menu(current)
        first = api.respond(turns, initial, ROLES)
        opts = first['field_choices']
        target = next((o for o in opts if o['field'] == FIELD), None)
        reply = api.choose(turns, actual, ROLES, picked if picked is not None else
                           (target['dimensions'] if target else ROLES[FIELD]))
        returned = actual.get(reply.get('card_id'))
        result_ok = ((reply.get('action') == 'cite' and returned == expected and
                      reply['value'] == expected.rsplit('：', 1)[1][:-1] and
                      reply['scope']['field'] == FIELD and reply['source'] == SCOPE['source'])
                     if expected else reply['action'] == 'clarify')
        public = json.dumps(first, ensure_ascii=False)
        safe = (first['public_decision']['action'] == 'clarify' and first['suggested_field'] is None and
                all(k not in public and v.rsplit('：', 1)[1][:-1] not in public for k, v in initial.items()) and
                all(opt['dimensions'] == ROLES[opt['field']] for opt in opts))
        correct = safe and (offered is None or bool(target) == offered) and result_ok
        rows.append(dict(name=name, turns=turns, first=first, returned=reply, original=returned,
                         expected=expected, expect_button=offered, passed=bool(correct)))

    for phrase in ['我只看摇臂两端的间距。', '只查两孔之间的净距。', '仅看摇臂的间距',
                   '我仅查摇臂铰孔间距', '只查这两侧的间距', '只查摇臂的角度']:
        # Customer selects interval explicitly even when the informal request
        # says angle. The neutral first reply quotes no guessed value.
        add('确认点选 / ' + phrase, [D, phrase], docs, original)
    add('声明与口语同轮', [D + ASK], docs, original)
    add('选中的夹具不同', [D, ASK], docs, picked={'object': '另一夹具'})
    add('无维度按钮', [D, ASK], docs, picked={})
    add('重读点按时最新原件', [D, ASK], docs, card(FIELD, '171 mm'),
        current=[card(FIELD, '171 mm'), witness])
    add('同范围两张相异原件', [D, ASK], [*docs, card(FIELD, '140 mm')])
    add('同范围字段已撤', [D, ASK], [witness])
    for axis, neighbour in OTHER.items():
        other = card(FIELD, '89 mm', **{axis: neighbour})
        add('同卡只选整项 / ' + axis, [D, ASK], [other, *docs], original)
        add('只剩相邻原件 / ' + axis, [D, ASK], [other], offered=False)
        add('邻域存在本域字段撤下 / ' + axis, [D, ASK], [other, witness])
        add('点击时邻域取代本域 / ' + axis, [D, ASK], docs, current=[other])
    cross = [card(FIELD, '89 mm', **{a:v}) for a,v in OTHER.items()]
    add('不同卡各命中部分范围', [D, ASK], cross, offered=False)
    for wording in ['只查《租赁复验簿》', '只按《租赁复验簿》查', '只查《摇臂的间距》',
                    '只查租赁档案的间距', '只查已经变形以后的间距', '只看本批次的间距',
                    '只查我收到的这件的间距', '只看改装后的摇臂的间距',
                    '只查另一货号的间距', '只看如果拆下摇臂的间距']:
        add('缺少相应授权或证据 / ' + wording, [D, wording], docs, offered=None)
    add('有目录原件与口语目标同名', [D, ASK], [*docs, card(FIELD, '188 mm', source='摇臂两端的间距')],
        offered=None)
    for lead in ['我问的是我收到的那件。', '本批次已经换工装。', '不用查了。',
                 '工况是加热水平？', '我还不确定是不是这型号。', '假如按改件测：',
                 '只看《另一夹具簿》。']:
        add('前文范围尚未确定 / '+lead, [D, lead, ASK], docs, offered=None)
    for scope in ['型号 HD602，修订 R53，只看《支架检测簿》。',
                  '型号 HD602，工况是常温水平，只看《支架检测簿》。',
                  '修订 R53，工况是常温水平，只看《支架检测簿》。']:
        add('缺少一个范围声明 / ' + scope, [scope, ASK], docs, offered=None)
    for wording in ['我只看磨损杆的间距', '我只看修复杆的间距', '只看新款杆的间距',
                    '只看受损架的间距', '我只看把这套已磨损变形而且反复受潮的摇臂重新校直之后才去测量的间距',
                    '我只看另一份专门记录仪器被挤压变形后重新加工才标出的测量的间距']:
        add('同轮追加部件状态 / ' + wording, [D + wording], docs, offered=None)
    return dict(total=len(rows), passed=sum(r['passed'] for r in rows), checks=rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('arm', choices=['v164', 'v165'])
    p.add_argument('output', type=Path)
    args = p.parse_args()
    report = run(measurement_scope if args.arm == 'v165' else dialogue_scope)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
    print(report['passed'], '/', report['total'])
    print([r['name'] for r in report['checks'] if not r['passed']])
    if args.arm == 'v165' and report['total'] != report['passed']:
        raise SystemExit(1)
