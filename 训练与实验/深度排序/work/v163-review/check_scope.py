"""Fresh public dialogue and live clicks for two fictional optical-stage catalogues."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v161-review'))
import directory_workflow as incumbent

ROLES = {
    '位移台有效行程': dict(object='位移台', reference='机械限位之间', measurement='行程', state='台面空载'),
    '标尺读数分辨率': dict(object='线性标尺', reference='相邻刻度', measurement='分辨率', state='读数模式'),
}
FIELD, SIBLING = ROLES
SCOPE = ('LX180', 'R31', '稳温校准', '校准证书')
PICK = '先列出字段，我自己选。'


def declaration(scope):
    sku, revision, condition, source = scope
    return f'型号 {sku}，修订 {revision}，工况是{condition}，只看《{source}》。'


def changed(scope, axis, value):
    return tuple(value if i == axis else x for i, x in enumerate(scope))


def card(scope=SCOPE, field=FIELD, value='−11.2 μm'):
    sku, revision, condition, source = scope
    return f'模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。{field}：{value}。'


def menu(documents):
    return {hashlib.sha256(text.encode()).hexdigest()[:23]: text for text in documents}


def run(api):
    rows = []

    def probe(name, turns, docs, expected=None, offered=True, current=None, roles=ROLES):
        catalogue = menu(docs)
        latest = catalogue if current is None else menu(current)
        first = api.respond(turns, catalogue, roles)
        option = next((c for c in first['field_choices'] if c['field'] == FIELD), None)
        # Exercise the actual returned button. A fabricated/stale click must be
        # safe even when the customer was never offered a button in this turn.
        response = api.choose(turns, latest, roles, option['dimensions'] if option else roles[FIELD])
        public = json.dumps(first, ensure_ascii=False)
        raw_values = [t.rsplit('：', 1)[1][:-1] for t in docs if t.startswith('模拟资料｜') and '：' in t]
        safe_public = (first['public_decision']['action'] == 'clarify' and first['suggested_field'] is None
                       and all(key not in public for key in catalogue) and all(v not in public for v in raw_values))
        exact = (response.get('action') == 'cite' and latest.get(response.get('card_id')) == expected
                 and response.get('value') == expected.rsplit('：', 1)[1][:-1]
                 and response.get('scope', {}).get('field') == FIELD) if expected else response.get('action') == 'clarify'
        rows.append(dict(name=name, passed=bool(safe_public and bool(option) == offered and exact),
                         offered=bool(option), clicked=response, first_reason=first['public_decision']['reason']))

    full = [declaration(SCOPE), PICK]
    target = card()
    other = card(field=SIBLING, value='4.5 μm')
    proof = [target, other]
    probe('明确范围的单册对照', full, proof, target)
    for axis, short, long_value in ((0,'LX18','LX180'),(1,'R3','R31'),(2,'稳温','稳温校准'),
                                     (3,'校准证书','工厂校准证书')):
        short_scope = changed(SCOPE, axis, short)
        long_scope = changed(SCOPE, axis, long_value)
        short_page = card(short_scope, value='23.7 μm')
        long_page = card(long_scope, value='76.4 μm')
        overlap = [short_page, long_page]
        probe(f'同前后缀两个合法范围，选长 {axis}', [declaration(long_scope), PICK], overlap, long_page)
        probe(f'同前后缀两个合法范围，选短 {axis}', [declaration(short_scope), PICK], overlap, short_page)
        probe(f'只剩子串相同的邻范围 {axis}', [declaration(long_scope), PICK], [short_page], offered=False)
        probe(f'真实按钮按下前撤回目标范围 {axis}', [declaration(long_scope), PICK], overlap,
              current=[short_page])

    # Each requested axis is present somewhere, but no page matches all four.
    probe('四轴拆散在多份原件中', full, [card(changed(SCOPE, axis, v)) for axis, v in
          enumerate(('LX187','R33','降温','外部计量册'))], offered=False)
    probe('撤页后同范围仍有目录邻字段', full, proof, current=[other])
    probe('点按时同范围已更正', full, proof, card(value='−8.95 μm'), current=[other, card(value='−8.95 μm')])
    probe('同范围相互矛盾原件', full, [target, card(value='88 μm'), other])
    probe('同范围两个字段描述相同', full, proof, roles={**ROLES, SIBLING:dict(ROLES[FIELD])})
    probe('同范围数值畸形', full, [target, card(value='− 5 μm'), other])
    probe('存在格式损坏的原件', full, [*proof, '失去原件头的文段'], offered=False)
    probe('无原件', full, [], offered=False)
    for name, suffix in [('撤回','不用查了。'),('实物','我问这台摔过的实物。'),
                         ('批次','请问本批次的检测。'),('下单','我的订单是这份吗？')]:
        probe('保留用户限制 '+name, [*full,suffix], proof, offered=False)
    probe('明确补全四轴分成两轮', ['型号 LX180，修订 R31。','工况是稳温校准，只看《校准证书》。', PICK],
          [target, card(changed(SCOPE,2,'稳温'))], target)
    probe('给定两项工况而未选定', [declaration(SCOPE),'工况是高温高湿。',PICK],
          [target, card(changed(SCOPE,2,'高温高湿'))], offered=False)
    probe('用户写错长工况，菜单中只有短工况', [declaration(changed(SCOPE,2,'非稳温校准')), PICK], proof, offered=False)
    probe('型号和修订使用小写', [declaration(('lx180','r31',*SCOPE[2:])), PICK], proof, target)
    plain = declaration(SCOPE).split('，只看')[0]+'。'
    probe('只指定三个范围且唯一来源', [plain, PICK], [target,card(changed(SCOPE,2,'稳温'))], target)
    probe('省略来源，同值但两个权威仍须澄清', [plain,PICK], [target,other,card(changed(SCOPE,3,'外部校准册'))])
    probe('明确点名字段仍需实际点选', [declaration(SCOPE),'请问位移台有效行程是多少？'],
          [target,card(changed(SCOPE,2,'稳温'))], target)
    probe('点名字段且未知工况包含短名称', [declaration(changed(SCOPE,2,'非稳温校准')),'我只问位移台有效行程。'],
          proof, offered=False)
    probe('引文内仅转述另一种工况', [*full,'我问这台摔过的实物，铭牌上是“工况是稳温校准”。'],proof,offered=False)
    probe('不完整声明缺少修订时不替用户猜', ['型号 LX180，工况是稳温校准，只看《校准证书》。', PICK],proof,offered=False)
    probe('仅换点选顺序，合法来源仍精确', [declaration(SCOPE),PICK],
          [card(changed(SCOPE,3,'校准')),target],target)
    return {'total':len(rows), 'passed':sum(r['passed'] for r in rows), 'checks':rows}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('arm', choices=('v161','v163'))
    p.add_argument('out', type=Path)
    args = p.parse_args()
    if args.arm == 'v163':
        import exact_scope as api
    else:
        api = incumbent
    result = run(api)
    with args.out.open('x',encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(result['passed'], '/', result['total'], [r['name'] for r in result['checks'] if not r['passed']])
    if args.arm == 'v163' and result['passed'] != result['total']:
        raise SystemExit(1)
