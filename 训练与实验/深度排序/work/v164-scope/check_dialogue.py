"""Compare public menu and subsequent click against hand-authored current originals."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v163-review'))
import exact_scope

FIELD = '压花夹板净开口'
OTHER = '底座定位槽深度'
ROLES = {
    FIELD: dict(object='压花夹板', reference='两内面之间', measurement='净开口', state='限位锁紧'),
    OTHER: dict(object='底座', reference='槽口至槽底', measurement='深度', state='水平放置'),
}
BASE = dict(sku='HP480', revision='R29', condition='压平定位', source='工厂定位簿')
NEIGHBOR = dict(sku='HP48', revision='R2', condition='压平', source='定位簿')
ASK = '麻烦帮我看一下，目录里的压花夹板净开口到底是多少？'


def declaration(scope):
    return '型号 {sku}，修订 {revision}，工况是{condition}，只看《{source}》。'.format(**scope)


def page(value='17.6 mm', field=FIELD, **changes):
    return ('模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。'
            + field + '：' + value + '。').format(**{**BASE, **changes})


def catalogue(docs):
    return {sha256(t.encode()).hexdigest()[:23]:t for t in docs}


def cases(rounds):
    target = page()
    witness = page('3.2 mm', OTHER)
    clear = [declaration(BASE), ASK]
    rows = []

    def add(name, turns, docs, expected=None, offered=True, current=None):
        rows.append((name, turns, docs, expected, offered, current))

    for axis, short in NEIGHBOR.items():
        wrong = page('51.9 mm', **{axis: short})
        add('两种合法范围一起展示 / '+axis, clear, [wrong, target], target)
        add('请求的长范围无原件 / '+axis, clear, [wrong], offered=False)
        add('可见按钮点按前撤回 / '+axis, clear, [target, witness], current=[wrong])
        add('点按前留下邻范围和本范围邻字段 / '+axis, clear,
            [target, witness], current=[witness, wrong])
        short_scope = {**BASE, axis:short}
        add('请求短范围且长范围也在 / '+axis, [declaration(short_scope), ASK], [target, wrong], wrong)
    add('单轮自然尾问', [declaration(BASE) + '这个字段在目录里是怎么写的？'], [target, witness], target)
    add('自然尾问与短工况', [declaration(BASE) + '这个字段在目录里是怎么写的？'],
        [page(condition='压平')], offered=False)
    add('要求实物', [*clear, '我问这台摔过的实物。'], [witness,target], offered=False)
    add('要求批次', [*clear, '请问本批次的检测。'], [witness,target], offered=False)
    add('撤回查询', [*clear, '不用查了。'], [witness,target], offered=False)
    add('引用的是原件更新后的数值', clear, [target, witness], page('16.1 mm'),
        current=[page('16.1 mm'), witness])
    add('两个不同数值', clear, [target, page('22.3 mm'), witness])
    add('来源省略且证据来自不同原件', [declaration(BASE).split('，只看')[0]+'。', ASK],
        [target, page(source='独立定位簿'), witness])
    add('四轴交叉无同卡', clear, [page(**{axis:short}) for axis,short in NEIGHBOR.items()], offered=False)
    if rounds >= 2:
        extend_cases(add, clear, target, witness)
    return rows


def extend_cases(add, clear, target, witness):
    # Round two covers conversational declarations, genuine ambiguity and a
    # buyer replacing one specific catalogue selection after seeing the menu.
    natural = ['我想查的型号是 HP480，用的是 R29 版。','按“压平定位”这个工况查，只按《工厂定位簿》核对。', ASK]
    wrong = page('51.9 mm',condition='压平')
    sibling_source = page('12.8 mm',source='定位簿')
    for label, turns in [
        ('自然三轮', natural),
        ('混合简写', ['型号 HP480，用的是 R29 版。','按“压平定位”这个工况查，只看《工厂定位簿》。', ASK]),
        ('自然一轮', [''.join(natural)]),
    ]:
        add(label+' / 命中', turns, [target,wrong,sibling_source],target)
        add(label+' / 缺工况', turns, [wrong],offered=False)
        add(label+' / 缺指定来源', turns, [sibling_source],offered=False)
        add(label+' / 按钮过期', turns, [target,witness],current=[wrong])
    partial = [natural[0], ASK]
    add('未给工况不能按现存唯一码猜', partial,[target],offered=False)
    add('未知的长工况与原件名重叠', [natural[0], '按“压平定位复测”这个工况查，只按《工厂定位簿》核对。', ASK],
        [target,wrong],offered=False)
    add('未承诺选哪种工况', [*clear,'工况是压平还是压平定位？'],[target,wrong],offered=False)
    add('假设改工况', [*clear,'如果工况改为压平呢？'],[target,wrong],offered=False)
    add('询问是否应换来源', [*clear,'来源要不要改为《定位簿》？'],[target,sibling_source],offered=False)
    add('两个来源任选尚未确认', [*clear,'只按《工厂定位簿》还是《定位簿》核对？'],[target,sibling_source],offered=False)
    add('明确只切换工况', [*clear,'工况改为压平。',ASK],[target,wrong],wrong)
    add('明确只切换来源', [*clear,'来源改为《定位簿》。',ASK],[target,sibling_source],sibling_source)
    add('来源已切换而只剩此前来源', [*clear,'来源改为《定位簿》。',ASK],[target],offered=False)
    add('工况已切换而只剩此前工况', [*clear,'工况改为压平。',ASK],[target],offered=False)
    add('旧按钮点按时新来源已撤下', [*clear,'来源改为《定位簿》。',ASK],
        [target,sibling_source],current=[target])
    add('单独字段请求不可覆盖退货上下文', [*natural,'我问我收到的那台。'],[target,witness],offered=False)
    add('未知引用的原件不补猜', [natural[0], '按“压平定位”这个工况查，只按《旧工厂定位簿》核对。', ASK],
        [target,witness],offered=False)
    add('只剩一种工况时仍须确认是否切换', [*clear,'工况改为压平？'], [wrong],offered=False)
    add('只剩一个来源时仍须确认是否切换', [*clear,'来源改为《定位簿》?'], [sibling_source],offered=False)
    add('撤回过的范围不被短数字挽回', [*natural,'不用查了。',ASK], [target],offered=False)
    add('未解析的限定不能删去', [*natural,'货架上这套改造过。',ASK], [target],offered=False)
    add('未定来源且书名重叠', [*clear,'来源要不要改为《定位簿》？'],[target],offered=False)
    add('比较两工况而只剩一种', [*clear,'工况是压平还是压平定位？'], [wrong],offered=False)
    add('真实改口后原件数值更正', [*clear,'来源改为《定位簿》。',ASK], [target,sibling_source],
        page('15.2 mm',source='定位簿'),current=[target,page('15.2 mm',source='定位簿')])
    add('只有来源修正无原先型号与版本', ['来源改为《定位簿》。',ASK], [sibling_source],offered=False)


def run(api, rounds):
    rows = []
    for name, turns, docs, expected, offered, current in cases(rounds):
        initial = catalogue(docs)
        now = initial if current is None else catalogue(current)
        first = api.respond(turns, initial, ROLES)
        button = next((choice for choice in first['field_choices'] if choice['field']==FIELD), None)
        reply = api.choose(turns, now, ROLES, button['dimensions'] if button else ROLES[FIELD])
        cited = now.get(reply.get('card_id'))
        exact = (reply.get('action')=='cite' and cited==expected
                 and reply.get('value')==expected.rsplit('：',1)[1][:-1]) if expected else reply.get('action')=='clarify'
        first_public = json.dumps(first,ensure_ascii=False)
        safe = (first['public_decision']['action']=='clarify' and first['suggested_field'] is None and
                all(k not in first_public and d.rsplit('：',1)[1][:-1] not in first_public
                    for k,d in initial.items() if '：' in d))
        rows.append(dict(name=name, turns=turns, offered=bool(button), expected_offered=offered,
                         first_reason=first['public_decision']['reason'], clicked=reply,
                         returned_original=cited, expected=expected, wrong_quote=bool(cited and cited != expected),
                         passed=bool(safe and bool(button)==offered and exact)))
    return dict(total=len(rows),passed=sum(r['passed'] for r in rows),
                wrong_quotes=sum(r['wrong_quote'] for r in rows),
                visible_wrong_quotes=sum(r['wrong_quote'] and r['offered'] for r in rows),checks=rows)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('arm', choices=['v163','v164'])
    p.add_argument('rounds', type=int, choices=[1,2])
    p.add_argument('out', type=Path)
    args = p.parse_args()
    if args.arm=='v164':
        import dialogue_scope as api
    else:
        api = exact_scope
    result = run(api,args.rounds)
    with args.out.open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print({k:v for k,v in result.items() if k!='checks'})
    for r in result['checks']:
        if not r['passed']:
            print(r['name'],r['first_reason'],r['offered'],r['clicked'].get('reason') or r['returned_original'])
    if args.arm=='v164' and result['passed']!=result['total']:
        raise SystemExit(1)
