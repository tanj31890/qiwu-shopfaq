"""Plan explicitly scoped reads across the authenticated buyer's orders."""

from functools import lru_cache
import json
from pathlib import Path
import re

from purchase_scope import compatible_variant, foreign_reference, invalid_reference, numbered_positions, surfaces
from service_coordination import resolve_clause
from service_ellipsis import SUPPORTED, neural_proposal, resolve_shared
from service_intent_model import LABELS
from service_plan import (ALTERNATIVE, CONDITIONAL, EXPLICIT_PRESENT, FRAGMENT_EVIDENCE, LOCATORS, TELLING,
                          UNSAFE_CLAUSE, has_unresolved_reference, intent_text, plan_fragments, plan_model,
                          purchase_wording, read_prefix, scope_text, task_intent)


WEIGHT = Path(__file__).with_name('cross-order-intent-weights.json')
FORMAT = 'shopfaq-cross-order-transfer-v1'
CODE = re.compile(r'(?<![a-z0-9-])CO[\s\-－—]*([0-9]{4,10})(?![a-z0-9-])', re.I)
TEXT_ORDER = re.compile(r'CO-[0-9]{4,10}')
CURRENT_ORDER = re.compile(r'^(?:本单|本订单|这单|这笔订单|当前(?:所?选)?订单)(?=[的\sL商品第]|$)')
CURRENT_CONFLICT = re.compile(r'(?:当前(?:所?选)?订单|本单|这单)\s*(?:编号|号)?\s*CO-')
ABSENT_CONTEXT = re.compile(r'另(?:一|外一)(?:笔|张|个)?订单|之前(?:那个|的)订单|上(?:一)?单|别单|旧单|其他订单|全部订单|所有订单|整单')
THIRD_OWNER = re.compile(r'(?:室友|朋友|同学|同事|我爸|我妈|他人|别人|闺蜜|家人)(?:那单|下的|拍的|买的|的订单|的账户|的账号|名下)')
PERSONAL_GIFT = re.compile(r'我(?:自己|亲自)?(?:买来|下单买来)(?:送人|当礼物)的')
OWN_ORDER_INTRO = re.compile(r'我(?:自己|亲自|本人)?(?:购买|买|下单)的(?=\s*CO-)')
NON_ORDER_CODE = re.compile(r'(?:型号|货号|条码|运单号|手机号|客服编号|工单号)\s*[:：]?\s*CO-', re.I)
RECORD_CUTOFF = re.compile(r'截至(?:昨天|昨日|上周|上月|\d)|(?:上周|上个月|昨天|昨日)(?:当时)?的\s*(?:CO-|到账|退款状态|物流状态)|'
                           r'当时的(?:退款|到账|包裹|物流)|\d{4}-\d{2}-\d{2}')
CHANGE_RECORD = re.compile(r'(?:顺手|替我|帮我|给我|直接|请把).{0,18}(?:改掉|调高|调低|补在|删除|重算并提交|直接办理)')
BARE_FOLLOWUP = re.compile(r'(?:原发|换发|回寄|退回)?(?:包裹单号|运单号|快递单号|物流记录|物流状态|承运商|'
                           r'退款金额|实退金额|退款凭证|售后申请进度|申请审核结果|退换条件|退换期限)(?:呢|吗)?')
PURE_TARGET = re.compile(r'(?:订单(?:号)?\s*)?CO-\d+\s*(?:的?\s*(?:商品行\s*)?(?:L\d+|SKU\d+|第[1-9一二三四五六七八九十]+(?:个商品|项商品)))?(?:的)?$', re.I)
ACTIVE_ITEM = re.compile(r'当前(?:所?选中|选择)的?(?:这件|这个商品|商品行|这行)')
LINE_CONTEXT = re.compile(r'((?<![a-z0-9])L\d+\s*)(?:的?\s*)?'
                          r'(?:有(?:没有)?记账的?|已(?:经)?记账的?|(?:真实)?模拟|新件的?|已(?=退货款))'
                          r'(?=\s*(?:退款|退费|退货款|包裹|物流|运单|快递))', re.I)
LINE_PARCEL_CONTEXT = re.compile(r'((?<![a-z0-9])L\d+\s*)(?:的?\s*)?'
                                r'补出来的?(?:这|那)(?:一)?票(?=[^，,。]{0,22}(?:扫件|场站|网点))', re.I)
EXTRA_EVIDENCE = {
    'eligibility': re.compile(r'(?:退|换).{0,13}(?:准办|限退|可受理|受理窗|可办理|有效时段)'
                              r'.{0,15}(?:期限|截止|时效|实效|几天|几日|哪天|哪日|还剩|余量)'),
    'claim': re.compile(r'(?:验件|验收|复核|质检|售后申请|退件).{0,22}(?:批注|判话|审签|复查|回了哪|分派|接手|回单意见)'),
    'settlement': re.compile(r'(?:货款|退款|退费|退回的款|实退|实返|回拨).{0,25}(?:结算栏|凭证|凭据|记账|回单|对账|流水|几块|入账|栏目|记录)'),
    'parcel': re.compile(r'(?:新发|补出来的?|重发|替换件|补寄|回寄|新寄|走件|这票|那票)'
                         r'.{0,22}(?:扫件|中转|转运|承运|网点|站口|场站|分拨|签收|轨迹)'),
}


def normalize_codes(text):
    return CODE.sub(lambda match: 'CO-' + match[1], text)


def order_codes(text):
    return tuple(dict.fromkeys(TEXT_ORDER.findall(text)))


def order_proposal_allowed(text):
    return not (invalid_reference(text) or any(rule.search(text) for rule in
                (ALTERNATIVE, CONDITIONAL, ABSENT_CONTEXT, THIRD_OWNER, NON_ORDER_CODE, RECORD_CUTOFF, TELLING,
                 UNSAFE_CLAUSE, CHANGE_RECORD)))


def purchase_query(text):
    return OWN_ORDER_INTRO.sub('', purchase_wording(PERSONAL_GIFT.sub('我买的', text)))


@lru_cache(maxsize=1)
def continued_weights():
    continuation = json.loads(WEIGHT.read_bytes())
    if continuation['format'] != FORMAT or tuple(continuation['labels']) != LABELS:
        raise ValueError('Unexpected cross-order intent weights')
    return dict(plan_model(), **continuation)


def resolve_cross_intent(text, model):
    evidence = {key for patterns in (SUPPORTED, FRAGMENT_EVIDENCE, EXTRA_EVIDENCE)
                for key, expression in patterns.items() if expression.search(text)}
    return resolve_clause(text, model, propose=neural_proposal, extra_supported=evidence)


def order_task_intent(fragment, arm='continued'):
    text = intent_text(fragment)
    if arm == 'rules':
        return resolve_shared(text)
    if intent := task_intent(fragment, 'continued'):
        return intent
    parent = plan_model()
    if intent := resolve_cross_intent(text, parent):
        return intent
    if arm == 'parent':
        return None
    candidate = continued_weights()
    if arm == 'recalibrated_parent':
        candidate = dict(parent, minimum_margin=candidate['parent_calibration'])
    elif arm == 'same_threshold_parent':
        candidate = dict(parent, minimum_margin=candidate['minimum_margin'])
    return resolve_cross_intent(text, candidate)


def item_for(catalog, order, anchor_line, fragment, allow_anchor, navigate):
    item = anchor_line or order['lines'][0]
    item_text = LINE_CONTEXT.sub(r'\1的', scope_text(ACTIVE_ITEM.sub('这件', fragment)))
    item_text = LINE_PARCEL_CONTEXT.sub(r'\1的换发运单', item_text)
    allowed, suggested = navigate(catalog, order, item, item_text, not allow_anchor)
    candidate = item['line_id'] if allowed else suggested
    if (not candidate and len(order['lines']) == 1 and not has_unresolved_reference(fragment)
            and not catalog.shop._product_mentions(fragment) and not numbered_positions(fragment)):
        candidate = item['line_id']
    if candidate:
        row = next(value for value in order['lines'] if value['line_id']==candidate)
        if compatible_variant(fragment, surfaces(catalog.get_product(row['product_id']))):
            return candidate
    return None


def cross_plan(catalog, buyer, anchor, line, question, navigate, *, arm='continued'):
    from commerce_errors import CommerceError

    text = purchase_query(question)
    if not order_proposal_allowed(text) or foreign_reference(text):
        return ()
    codes = order_codes(text)
    if len(codes) > 4:
        return ()
    fragments = plan_fragments(text, allow_single=True, shared_scope_only=PURE_TARGET.fullmatch)
    if not fragments:
        return ()
    orders = {anchor['id']:anchor}
    try:
        for code in codes:
            if code != anchor['id']:
                orders[code] = catalog.get_order(buyer, code)
    except CommerceError as error:
        if error.status == 404:
            return ()
        raise
    tasks = []
    bound_orders = set()
    for original in fragments:
        named = order_codes(original)
        fragment = TEXT_ORDER.sub('', original)
        head = read_prefix(fragment)
        reference = fragment[head.end():].strip(' 的') if head else fragment
        current_order = CURRENT_ORDER.match(reference)
        current_item = EXPLICIT_PRESENT.match(reference)
        if len(named) > 1:
            return ()
        if named:
            order_id = named[0]
            if order_id != anchor['id'] and (CURRENT_CONFLICT.search(original) or ACTIVE_ITEM.search(original)):
                return ()
            target = item_for(catalog, orders[order_id], line if order_id==anchor['id'] else None, fragment,
                              order_id==anchor['id'] and bool(current_item), navigate)
        elif current_item or current_order:
            order_id = anchor['id']
            target = item_for(catalog, anchor, line, fragment, bool(current_item), navigate)
        elif len(codes)==1 and tasks and BARE_FOLLOWUP.fullmatch(reference):
            order_id, target, _ = tasks[-1]
        else:
            return ()
        view = order_task_intent(fragment, arm)
        if not target or not view:
            return ()
        bound_orders.update(named)
        tasks.append((order_id, target, view))
    if set(codes) != bound_orders or len(set(tasks)) != len(tasks):
        return ()
    return tuple(tasks)


def describe_tasks(catalog, buyer, anchor, tasks):
    orders = {anchor['id']:anchor}
    response = []
    for order_id, line_id, view in tasks:
        if order_id not in orders:
            orders[order_id] = catalog.get_order(buyer, order_id)
        item = next(row for row in orders[order_id]['lines'] if row['line_id']==line_id)
        product = catalog.get_product(item['product_id'])
        purchase = product.get('purchase') or {}
        response.append(dict(order_id=order_id, line_id=line_id, intent=view,
                             item=dict(name=product['name'], product_id=item['product_id'],
                                       unit=purchase.get('unit','件'))))
    return response
