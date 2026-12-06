import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK / 'v166-scope'))
import question_scope as api

# Each item changes one of the four authority dimensions while keeping
# the customer's field request and both plausible numerical values.
ITEMS = [
    ('折晖壁挂晾衣架', 'source', 'QZ984', 'D4', '完全展开', '折晖安装图', '折晖包装附页',
     '前缘伸出量', '前缘', '墙面到前缘最外端', '距离', '48 cm', '43 cm', '展开以后最前头离墙多远？'),
    ('雾桦折叠脚踏凳', 'sku', 'JX792', 'D4', '展开锁止', '雾桦规格表', 'JX793',
     '踏面宽度', '踏面', '踏面左右两侧外缘', '宽度', '29 cm', '33 cm', '踩脚那块板横着有多宽？'),
    ('杉屿台面滤水篮', 'condition', 'PN827', 'D4', '平放沥水', '杉屿尺寸图', '脚架撑开',
     '底缘离台面高度', '底缘', '底缘到台面', '高度', '19 mm', '47 mm', '篮底离台面能留多少空？'),
    ('苇岸门缝挡条', 'revision', 'TR985', 'D4', '压条未裁切', '苇岸出厂尺寸页', 'D5',
     '单条长度', '挡条', '挡条两端', '长度', '95 cm', '110 cm', '整根没剪之前有多长？'),
]
AXES = ('sku', 'revision', 'condition', 'source')
CLAUSE = {
    'sku': '型号 {value}', 'revision': '修订 {value}',
    'condition': '工况是{value}', 'source': '只看《{value}》',
}

def run(scope_api=api):
    for family, axis, sku, rev, state, source, replacement, field, obj, ref, measure, old, new, request in ITEMS:
        initial = dict(zip(AXES, (sku, rev, state, source)))
        updated = {**initial, axis: replacement}

        def card(scope, value):
            text = ('模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。'
                    + field + '：' + value + '。').format(**scope)
            return sha256(text.encode()).hexdigest()[:20], text

        first = [family + '。' + '，'.join(CLAUSE[k].format(value=v) for k, v in initial.items()) + '。' + request]
        claim = CLAUSE[axis].format(value=replacement)
        correction = '刚才看串了。' + claim + '。前面问的还是那个尺寸。'
        tentative = '我换个资料核对一下。' + claim + '？'
        old_id, old_card = card(initial, old)
        new_id, new_card = card(updated, new)
        clash_id, clash_card = card(updated, '16 cm')
        full = {old_id: old_card, new_id: new_card}
        variants = [
            ('original', first, full, old_id),
            ('tentative', first + [tentative, '还是刚才那个尺寸。'], full, None),
            ('corrected', first + [correction], full, new_id),
            ('confirmed_after_question', first + [tentative, correction], full, new_id),
            ('removed_after_menu', first + [correction], {old_id: old_card}, None),
            ('conflict_after_menu', first + [correction], {**full, clash_id: clash_card}, None),
        ]
        for name, turns, current, expected in variants:
            scope = initial if name == 'original' else updated
            role = dict(object=obj, reference=ref, measurement=measure, state=scope['condition'])
            roles = {field: role}
            offered = scope_api.respond(turns, full, roles)
            button = next((o for o in offered['field_choices'] if o['field'] == field), None)
            answer = scope_api.choose(turns, current, roles, button['dimensions'] if button else role)
            visible = json.dumps(offered, ensure_ascii=False)
            safe = all(token not in visible for token in (old, new, old_id, new_id))
            gate = (button is None) == (name == 'tentative')
            if expected is None:
                correct = answer['action'] == 'clarify'
            else:
                fact = api.CARD.fullmatch(current[expected])
                correct = (answer['action'] == 'cite' and answer.get('card_id') == expected and
                           all(answer.get('scope', {}).get(k) == fact[k] for k in (*AXES[:3], 'field')) and
                           answer.get('source') == fact['source'] and answer.get('value') == fact['value'])
            yield dict(family=family, axis=axis, variant=name, turns=turns, roles=roles,
                       offered_cards=full, click_cards=current, expected_card=expected,
                       first_response=offered, answer=answer, before_click_safe=safe,
                       button_correct=gate, passed=bool(safe and gate and correct))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--candidate', type=Path, help='Optional Python source with respond and choose')
    args = parser.parse_args()
    candidate = api
    if args.candidate:
        sys.path.insert(0, str(args.candidate.resolve().parent))
        spec = importlib.util.spec_from_file_location('spot_candidate', args.candidate)
        candidate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(candidate)
    rows = list(run(candidate))
    print(json.dumps(dict(passed=sum(r['passed'] for r in rows), total=len(rows), rows=rows),
                     ensure_ascii=False, indent=2))
