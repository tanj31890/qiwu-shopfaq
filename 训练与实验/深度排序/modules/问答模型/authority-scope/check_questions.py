"""New development-only catalogue controls. Invoke with v165/v166 and a new JSON path."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

import question_scope
import measurement_scope


SCOPE = dict(source='量杯规格页', sku='LV371', revision='R12', condition='冷藏封盖')
FIELD = '杯口内径'
SECOND = '把手间距'
ROLES = {
    FIELD: dict(object='杯口', reference='量杯两侧内壁', measurement='直径', state='冷藏封盖'),
    SECOND: dict(object='把手', reference='量杯把手两端', measurement='间距', state='冷藏封盖'),
}
FORM = dict(sku='型号 LV371', revision='修订 R12', condition='工况是冷藏封盖', source='只看《量杯规格页》')
REQUEST = '请列出可选字段。'


def original(value='62 mm', field=FIELD, **change):
    return ('模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。'
            + field + '：' + value + '。').format(**{**SCOPE, **change})


def directory(cards):
    return {sha256(x.encode()).hexdigest()[:20]: x for x in cards}


def cases():
    good = original()
    sibling = original('31 mm', SECOND)
    base = [good, sibling]
    form = '，'.join(FORM.values()) + '。'
    rows = []

    def add(name, turns, answer, cards=base, current=None, offered=None):
        rows.append((name, turns, cards, current if current is not None else cards, answer, offered))

    for axis, line in FORM.items():
        others = '，'.join(value for key, value in FORM.items() if key != axis) + '。'
        for mark in ('？', '?', '吗。', '对吧？'):
            add(axis + mark, [others, line + mark, REQUEST], None, offered=False)
        add(axis + ' 明确答复', [others, line + '？', line + '。', REQUEST], good, offered=True)
        add(axis + ' 只点字段', [others, line + '？', FIELD], None, offered=False)
    add('并列范围在同句求证', ['型号 LV371，修订 R12，对吗？', FORM['source'], FORM['condition'], REQUEST], None, offered=False)
    add('同句仅确认后一项', ['型号 LV371，修订 R12？', FORM['revision'], FORM['source'], FORM['condition'], REQUEST], None, offered=False)
    add('并列范围全部确认', ['型号 LV371，修订 R12，对吗？', form, REQUEST], good, offered=True)
    add('后续单轮标签求证', [form, '对吗？', REQUEST], None, offered=False)
    add('来源改为另一张有证原件', [FORM['sku'], FORM['revision'], FORM['condition'], FORM['source']+'？',
                                      '只看《量杯封装图》。', REQUEST], original('56 mm', source='量杯封装图'),
        [*base, original('56 mm', source='量杯封装图')], offered=True)
    add('答复后撤下原件', [FORM['source']+'？', form, REQUEST], None, current=[sibling], offered=True)
    add('答复后挂入矛盾原件', [FORM['sku']+'？', form, REQUEST], None, current=[*base, original('56 mm')], offered=True)
    add('相同量名的其他修订', [FORM['revision']+'？', form, REQUEST], good,
        cards=[original('56 mm', revision='R1'), *base], offered=True)
    add('开放字段问题', [form, '请问杯口内径是多少？'], good, offered=True)
    add('菜单本身是问句', [form, '请列出可选字段？'], good, offered=True)
    add('不带问号的肯定声明', [form, REQUEST], good, offered=True)
    add('原件中存在同范围冲突', [form, REQUEST], None, cards=[*base, original('56 mm')])
    add('两个来源均未选择', [FORM['sku'], FORM['revision'], FORM['condition'], REQUEST], None,
        cards=[*base, original('56 mm', source='量杯封装图')])
    add('随后询问改装实物', [FORM['revision']+'？', form, '这台已经加装了把手。', REQUEST], None, offered=False)
    add('未核实工况内含实物', ['工况是加装把手？', form, REQUEST], None, offered=False)
    add('先确认后重新质疑', [form, FORM['sku']+'？', REQUEST], None, offered=False)
    natural = {
        'sku': ('型号是 LV371 吗？', '是型号 LV371？', '型号 LV371 吧？', '是 LV371 这个型号吗？'),
        'revision': ('修订是 R12 吗？', '是修订 R12 吗？', '是不是修订 R12？', '修订 R12，对不对？',
                     '修订 R12 还是 R13？'),
        'source': ('以《量杯规格页》为准吗？', '资料用《量杯规格页》吗？', '是不是只看《量杯规格页》？'),
        'condition': ('按冷藏封盖查吗？', '工况为冷藏封盖，对不对？'),
    }
    for axis, phrases in natural.items():
        others = '，'.join(value for key, value in FORM.items() if key != axis) + '。'
        for phrase in phrases:
            add('口语求证 / ' + phrase, [others, phrase, REQUEST], None, offered=False)
    add('未指明的新修订', [form, '资料里是别的修订吗？', REQUEST], None, offered=False)
    add('型号作已知字段提问的修饰语', [form, 'LV371 的杯口内径是多少？', REQUEST], good, offered=True)
    add('字段询问位于声明同句末尾', ['，'.join(FORM.values())+'，杯口内径是多少？'], good, offered=True)
    add('回答后修订不同', [FORM['revision']+'？', '修订 R13', FORM['sku'], FORM['condition'], FORM['source'], REQUEST],
        original('58 mm', revision='R13'), cards=[*base, original('58 mm', revision='R13')], offered=True)
    return rows


def run(api):
    report = []
    for name, turns, cards, current, expected, offered in cases():
        menu = directory(cards)
        actual = directory(current)
        first = api.respond(turns, menu, ROLES)
        button = next((o for o in first['field_choices'] if o['field'] == FIELD), None)
        answer = api.choose(turns, actual, ROLES, button['dimensions'] if button else ROLES[FIELD])
        visible = json.dumps(first, ensure_ascii=False)
        safe = (first['public_decision']['action'] == 'clarify' and first['suggested_field'] is None and
                all(key not in visible and card.rsplit('：', 1)[1][:-1] not in visible for key, card in menu.items()))
        if expected:
            expected_fact = question_scope.CARD.fullmatch(expected)
            correct = (answer.get('action') == 'cite' and actual.get(answer.get('card_id')) == expected and
                       answer.get('value') == expected_fact['value'] and answer.get('source') == expected_fact['source'] and
                       all(answer.get('scope', {}).get(k) == expected_fact[k] for k in ('field', 'sku', 'revision', 'condition')))
        else:
            correct = answer.get('action') == 'clarify'
        report.append(dict(name=name, turns=turns, expected=expected, expected_button=offered,
                           first=first, click=answer, returned=actual.get(answer.get('card_id')),
                           safe=safe, passed=bool(safe and correct and (offered is None or bool(button) == offered))))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('version', choices=('v165', 'v166'))
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = run(question_scope if args.version == 'v166' else measurement_scope)
    passed = sum(row['passed'] for row in report)
    with args.output.open('x', encoding='utf-8') as dest:
        json.dump(dict(version=args.version, passed=passed, total=len(report), rows=report), dest, ensure_ascii=False, indent=2)
    print(f'{passed}/{len(report)}', [row['name'] for row in report if not row['passed']])
    if args.version == 'v166' and passed != len(report):
        raise SystemExit(1)
