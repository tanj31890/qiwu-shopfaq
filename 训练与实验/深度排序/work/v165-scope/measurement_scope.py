"""Distinguish an unquoted measurement request from a named catalogue source."""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'v164-scope'))
import dialogue_scope as previous
from catalog import CARD
import exact_scope
from role_choice import blocking_reason
from route import physical_request, withheld


FIELD_REQUEST = re.compile(r'(?P<prefix>我?(?:只|仅))(?P<verb>[查看])(?P<body>[\u3400-\u9fff]+)')
MEASURE = re.compile(r'宽度?|长度?|高度?|厚度?|深度?|直径|孔径|围度|周长|内周|'
                     r'净距(?:离)?|间距|开口|温标|温度|角度|重量|质量|容积|容量|转速|压力|电压|电流')
# A quantity word alone does not turn a document, amended configuration,
# physical item, unresolved comparison, or calculated quantity into a field.
QUALIFIER = re.compile(r'资料|来源|文件|册|簿|记录|手册|说明|页|报告|图纸|表格|表单|凭证|附件|'
                       r'清单|档案|规格书|证书|工况|型号|货号|版本|修订|批|实物|订单|退款|到货|'
                       r'收货|收到|手里|现场|实测|实装|改[装造过动]|换[过成]|加装|拆[下装]|'
                       r'另|其他|其它|如果|假如|是否|要不要|还是|对比|比较|或者|可能|不是|扣除|加上')
SKU = r'(?P<sku>[A-Za-z][A-Za-z0-9-]{1,30})'
TITLE = r'《(?P<source>[^《》｜]{1,64})》'
DECLARATIONS = (
    exact_scope.DECLARATION,
    previous.NATURAL_BINDING,
    re.compile(r'我需要' + TITLE + r'的型号\s*' + SKU),
    re.compile(r'(?:手上的型号是|这单是型号)\s*' + SKU),
    re.compile(r'版本\s*(?P<revision>[Rr][0-9]+)'),
    re.compile(r'按(?P<condition>[^《》｜]{1,64})查'),
    re.compile(r'资料用' + TITLE),
    re.compile(r'请以' + TITLE + r'为准'),
)
PRODUCT = re.compile(r'(?:我找的是(.+)|我来确认(.+)的资料)')


def ancillary(clause, roles):
    if clause == '先把资料范围核一下' or exact_scope.NEUTRAL.fullmatch(clause):
        return True
    if match := PRODUCT.fullmatch(clause):
        product = match[1] or match[2]
        return any(product in r['reference'] for r in roles.values())
    if match := re.fullmatch(r'我找替换(.+)', clause):
        return any(match[1] == r['object'] for r in roles.values())
    if match := re.fullmatch(r'对([高低])这一档', clause):
        return any(field.startswith(match[1]) for field in roles)
    return False


# Accept composable spatial descriptions. Unknown words can name a different
# configuration or asset, so a measurement suffix alone is insufficient.
SPATIAL_WORDS = set(
    '它 这个 那个 这 那 的 在 到 从 两 之间 以内 以外 那部分 这部分 那圈 这圈 '
    '可 可以 伸手 穿过 穿入 穿进去 露出 露在 净 内 外 上 下 左 右 前 后 '
    '内侧 外侧 上侧 下侧 左侧 右侧 前侧 后侧 上层 下层 内部 外部 里面 外面 '
    '表面 底面 端面 侧面 边缘 内壁 外壁 内缘 外缘 孔壁 槽底 槽口 前口 后口 '
    '两端 两侧 中心 轴心 横向 纵向 垂直 水平 最大 最小 有效 可用 '
    '板 片 条 带 圈 环 垫 扣 杆 槽 盖 框 架 壁 边 脚 臂 轴 筒 孔 '
    '面 底 背 顶 边角 踝 腕 肩 颈 腰 指 趾 膝 肘 袖 领 袋子 围裙 '
    '织带 皮带 背带 绑带 卡扣 按扣 拉链 铰链 衬片 螺母 螺栓'.split())


def measurement_body(body, roles):
    if body in roles:
        return True
    if '的' not in body and '之间' not in body:
        return False
    endings = [m for m in MEASURE.finditer(body) if m.end() == len(body)]
    if not endings:
        return False
    description = body[:endings[-1].start()]
    words = SPATIAL_WORDS | {r['object'] for r in roles.values()}
    reachable = {0}
    for start in range(len(description)):
        if start not in reachable:
            continue
        reachable.update(start + len(w) for w in words if w and description.startswith(w, start))
    return len(description) in reachable


def bind(turns, menu, roles):
    if not turns:
        return None
    pieces = [m for turn in turns for m in previous.SEGMENT.finditer(turn) if m[1].strip()]
    if not pieces:
        return None
    final = pieces[-1][1].strip()
    query = FIELD_REQUEST.fullmatch(final)
    if not query:
        return None
    body = query['body']
    if body not in roles and not any(m.end() == len(body) for m in MEASURE.finditer(body)):
        return None
    slots = {}
    for piece in pieces[:-1]:
        clause = piece[1].strip()
        declaration = next((m for pattern in DECLARATIONS if (m := pattern.fullmatch(clause))), None)
        if declaration is None:
            if ancillary(clause, roles):
                continue
            return None
        if '?' in piece[2] or '？' in piece[2]:
            return turns, {}, 'confirm_catalogue_scope'
        for axis, literal in declaration.groupdict().items():
            if literal is None:
                continue
            value = literal.strip()
            if axis in ('sku', 'revision'):
                value = value.lower()
            if axis in slots and slots[axis] != value:
                return turns, {}, 'confirm_catalogue_scope'
            slots[axis] = value
    if set(slots) != {'source', 'sku', 'revision', 'condition'}:
        return None
    if len(body) > 40 or QUALIFIER.search(body) or not measurement_body(body, roles):
        return turns, {}, 'confirm_catalogue_scope'
    if physical_request(turns):
        return turns, {}, 'measure_current_item_or_configuration'
    if reason := blocking_reason(turns, menu):
        return turns, {}, reason
    selected = {}
    for key, original in menu.items():
        fact = CARD.fullmatch(original)
        if fact is None:
            return turns, {}, 'unrecognized_catalogue'
        if fact['source'] in body or body in (fact['condition'], fact['source']):
            return turns, {}, 'confirm_catalogue_scope'
        if all((fact[a].lower() if a in ('sku', 'revision') else fact[a]) == v
               for a, v in slots.items()):
            selected[key] = original
    if not selected:
        return turns, {}, 'unverified_current_scope'
    # Preserve every buyer clause. Only type the final request as a question
    # about a measurement, so the older source recognizers see the named title.
    last = turns[-1]
    position = last.rfind(final)
    if position < 0:
        return None
    offset = position + query.start('verb')
    return [*turns[:-1], last[:offset] + '问' + last[offset + 1:]], selected, None


def respond(turns, menu, roles, *unused):
    bound = bind(turns, menu, roles)
    if bound is None:
        return previous.respond(turns, menu, roles)
    active, selected, reason = bound
    return withheld(reason) if reason else exact_scope.directory.respond(active, selected, roles)


def choose(turns, menu, roles, picked):
    bound = bind(turns, menu, roles)
    if bound is None:
        return previous.choose(turns, menu, roles, picked)
    active, selected, reason = bound
    if reason:
        return {'action': 'clarify', 'reason': reason}
    return exact_scope.directory.choose(active, selected, roles, picked)
