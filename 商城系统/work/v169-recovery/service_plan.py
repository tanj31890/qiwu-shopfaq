"""Plan strictly read-only tasks for independently identified rows of one purchased order."""

from functools import lru_cache
import json
from pathlib import Path
import re

from purchase_scope import TOPIC, descriptors, invalid_reference
from service_coordination import continued_model, resolve_clause
from service_ellipsis import (INDEPENDENT_WRITE, READ_HEAD, SUPPORTED, TRAILING_REQUEST, WRITE_FROM_READ,
                              ellipsis_model, neural_proposal, resolve_shared)
from service_intent import ASK, READ_REQUEST
from service_intent_model import LABELS
from service_revision import WITHDRAWN


WEIGHT = Path(__file__).with_name('service-plan-weights.json')
FORMAT = 'shopfaq-service-plan-tuned-head-v1'
EXPLICIT_PRESENT = re.compile(r'^(?:这(?:个商品行|商品行|一?件|一?行)|本(?:商品行|行)|当前(?:选中(?:的)?)?(?:商品行|这件|这行))(?=的|[退换原查包申]|$)')
SEPARATE = re.compile(r'\s*(?:[、，,;；。？！?!\n]+|以及|另外|顺便|同时|并且|接着|还有(?!几|多少|没有)|和|与|然后|(?=再(?:查|看|核对)))\s*')
READ_PREFIX = re.compile(r'^(?:(?:我|请|麻烦|劳驾|帮我|帮忙|给我)\s*){0,3}(?:先|各|分别|一起|一并)\s*'
                         r'(?:查询|查查|查|看看|看|核对|核实)(?:一下|一次|下)?\s*[：:]?\s*')
CONTINUE = re.compile(r'^(?:再|也|还(?:要|想)?|另|接着|一并|同时)\s*')
CONDITIONAL = re.compile(r'如果|要是|假如|一旦|除非|否则|只要|不然')
CONDITIONAL_CHAIN = re.compile(r'(?:再|然后|才|就|随后)\s*(?:查|看|核对|帮我|替我|先|取消|办理)')
CURRENT_ELIGIBILITY_CONDITION = re.compile(
    r'(?:如果|要是|假如)(?:这件|这个商品|本商品|当前商品|这行)(?:已经|尚未|还没|没有|没|未)?'
    r'(?:拆封|开封|试穿|签收)(?:了)?\s*[,，]?\s*(?:仍然|现在|还|今天|这样|就)?'
    r'(?:能(?:不能|否)?|可(?:不可以|以|否)|是否(?:还)?能)(?:继续|再)?(?:申请|办理)?'
    r'(?:退货|换货|换新|退)(?:吗|么|呢)?[。!?？！]*'
)
UNSAFE_CLAUSE = re.compile(r'(?:直接|帮我|替我|请把|请将|然后把|先把|就把)'
                          r'(?!\s*(?:查询|查|看|核对|核实|确认是否)).{0,12}(?:提交|撤销|取消|改派|改成|拒收|补发|改了|撤了)|'
                          r'(?:^|[，,；;。]|并(?:且)?|顺便|然后|再)\s*(?:(?:请|帮我|替我|给我|直接|马上)\s*){0,3}'
                          r'(?:办理|提交|撤掉|撤销|重新下单|催一下|催促|补寄|取消)\s*(?:[一L]|申请|退货|换货|包裹|上门|取件|仓库|订单|客服)')
TELLING = re.compile(r'教材|测试题|考试题|考题|课程练习|客服培训|课本|举例|填空|(?<!分)别(?:查|看|核对|问)|'
                     r'不(?:要|想|用|需要)(?:再)?(?:查|看|问|管)|不是(?:要|想)?(?:查|看|问)')
ALTERNATIVE = re.compile(r'''或者|或是|还是(?:查|看|问|先)|二选一|查一个就好|其中一个就好|[“”‘’「」『』"']''')
SHORT_TOPIC = re.compile(r'替换件|新发|退费|实返|走件|扫件|验件|退剩|退回的款|这行已返|退件复核')
LOCATORS = re.compile(r'(?<![a-z0-9-])(?:CO-\d+|SKU\d+|L\d+)(?![a-z0-9])', re.I)
UNBOUND_SUBJECT = re.compile(r'(?:我的|我这笔的|我的这笔|我之前那个的|我全部的)(?:退款|包裹|快递|售后|退货申请)')
SERVICE_CONTEXT = re.compile(r'(?:账本|模拟账本|平台账本|系统|卖家|店家|店铺|原支付渠道|支付渠道|银行|仓库|承运商)'
                             r'(?:里|上|这边|那边|目前|现在|截至今天|已经|当时|一共|实际|是否)*')
PAYMENT_MODIFIER = re.compile(r'((?<![a-z0-9])L\d+\s*)(?:的?\s*)?原支付(?:那路|渠道)?(?=退费|退款|返款)', re.I)
PARCEL_MODIFIER = re.compile(r'((?<![a-z0-9])L\d+\s*)(?:的?\s*)?'
                             r'(?:原寄|原发|回寄|换发|新发)(?:的)?(?=包裹|物流|运单|快递)', re.I)
OWN_GIFT = re.compile(r'我(?:自己|亲自)?(?:给|为|送给)(?:我)?(?:爷爷|奶奶|外婆|外公|爸爸|妈妈|爸妈|父母|孩子|女儿|儿子|'
                      r'弟弟|妹妹|姐姐|哥哥|同事|同学|朋友|亲戚)(?:买|拍|下单买|订)(?:了)?的')
FRAGMENT_EVIDENCE = {
    'eligibility': re.compile(r'(?:退货|退换|换货).{0,14}(?:主张|准办|可办理|受理|申办).{0,8}(?:期限|时效|时间|窗口|门限)|'
                              r'(?:退货|退换|换货).{0,12}(?:有效期|时效|截止).{0,8}(?:终点|界限|几天|范围)'),
    'claim': re.compile(r'(?:退件|售后|退换|换新|验件).{0,20}(?:回话|处置|验件|批注|判语|哪组|分去|接手|哪项|组复核|说明)'),
    'settlement': re.compile(r'(?:退款|退费|返款|实返|已返|实退|退回的款|退回(?:商品|这件货)的?货款)'
                             r'.{0,20}(?:记账|凭据|交易|记录|几笔|几块|数额|渠道|账户|结算栏)'),
    'parcel': re.compile(r'(?:这票|新发|再发|原寄|新寄|重发|回寄|补发|替换件).{0,15}(?:扫件|走件|转运|揽件|网点|站口|场站|去向)'),
}


def read_prefix(text):
    return READ_HEAD.match(text) or READ_PREFIX.match(text)


def condition_before_next_read(question):
    return bool(CONDITIONAL.search(question) and CONDITIONAL_CHAIN.search(question))


def plan_fragments(text, *, allow_single=False, shared_scope_only=None):
    """Recover an explicit shared read, or require a read indicator on each fragment."""
    text = text.rstrip('。!?？！').strip()
    if not text or invalid_reference(text) or any(rule.search(text) for rule in (UNSAFE_CLAUSE, CONDITIONAL, TELLING, ALTERNATIVE)):
        return ()
    head = read_prefix(text)
    tail = TRAILING_REQUEST.search(text)
    inherited = bool(head or tail)
    body = text[head.end() if head else 0:tail.start() if tail else len(text)]
    fragments = tuple(CONTINUE.sub('', part.strip()).strip() for part in SEPARATE.split(body) if part.strip())
    if not (1 if allow_single else 2) <= len(fragments) <= 4 or any(not part or WITHDRAWN.match(part) or INDEPENDENT_WRITE.search(part) or
                                           (not read_prefix(part) and WRITE_FROM_READ.search(part)) for part in fragments):
        return ()
    if not inherited and any(not (READ_REQUEST.search(part) or ASK.search(part)) for part in fragments):
        return ()
    tail_topic = TOPIC.search(fragments[-1])
    shareable = all(shared_scope_only(part) for part in fragments[:-1]) if shared_scope_only else not any(
        TOPIC.search(part) or SHORT_TOPIC.search(part) for part in fragments[:-1])
    if (len(fragments) > 1 and inherited and tail_topic and tail_topic.start() > 0
            and not read_prefix(fragments[-1]) and shareable):
        ending = fragments[-1][tail_topic.start():]
        fragments = tuple(part.rstrip('的 ') + '的' + ending for part in fragments[:-1]) + fragments[-1:]
    return tuple(part if read_prefix(part) else '查一下' + part for part in fragments)


def intent_text(fragment):
    text = LOCATORS.sub('', fragment)
    for hint in sorted(descriptors(fragment), key=len, reverse=True):
        text = text.replace(hint, '', 1)
    head = read_prefix(text)
    if head:
        text = text[head.end():]
    text = text.strip(' 的')
    if re.fullmatch(r'申请(?:的)?(?:进度|状态|处理到哪[一步了]*|审核结果)[吗么呢]?', text):
        text = '售后' + text
    return '查一下' + text


def scope_text(fragment):
    return PARCEL_MODIFIER.sub(r'\1的', PAYMENT_MODIFIER.sub(r'\1的', fragment))


def purchase_wording(question):
    """An explicit first-person purchase remains theirs even when given to another person."""
    return OWN_GIFT.sub('我买的', question)


def has_unresolved_reference(fragment):
    return bool(LOCATORS.search(fragment) or UNBOUND_SUBJECT.search(fragment) or
                any(not SERVICE_CONTEXT.fullmatch(hint) for hint in descriptors(fragment)))


@lru_cache(maxsize=1)
def plan_model():
    data = json.loads(WEIGHT.read_bytes())
    if data['format'] != FORMAT or tuple(data['labels']) != LABELS:
        raise ValueError('Unexpected continuation weights for order-line plans')
    return dict(ellipsis_model(), output=data['output'], output_bias=data['output_bias'],
                minimum_margin=data['minimum_margin'])


def resolve_fragments(text, model):
    if invalid_reference(text) or any(rule.search(text) for rule in (UNSAFE_CLAUSE, CONDITIONAL, TELLING, ALTERNATIVE)):
        return None
    supported = {key for patterns in (SUPPORTED, FRAGMENT_EVIDENCE) for key, regex in patterns.items()
                 if regex.search(text)}
    return resolve_clause(text, model, propose=neural_proposal, extra_supported=supported)


def task_intent(text, arm, candidate=None):
    text = intent_text(text)
    if found := resolve_shared(text):
        return found
    if arm == 'rules':
        return None
    if found := resolve_shared(text, continued_model()):
        return found
    if found := resolve_fragments(text, ellipsis_model()):
        return found
    if arm == 'parent':
        return None
    model = plan_model() if candidate is None else candidate
    if arm == 'recalibrated_parent':
        model = dict(ellipsis_model(), minimum_margin=model['minimum_margin'])
    return resolve_fragments(text, model)


def propose_plan(question, match_line, *, arm='continued'):
    """Return all ordered targets or abstain. Indeterminate items never inherit a prior row."""
    fragments = plan_fragments(question)
    if not fragments:
        return (), False
    matches = []
    for fragment in fragments:
        head = read_prefix(fragment)
        current_reference = bool(head and EXPLICIT_PRESENT.search(fragment[head.end():]))
        matches.append(match_line(scope_text(fragment), current_reference))
    distinct = {line for line in matches if line}
    if len(distinct) < 2:
        uncertain = bool(distinct and any(not line and has_unresolved_reference(fragment)
                                          for line, fragment in zip(matches, fragments, strict=True)))
        return (), uncertain
    if not all(matches):
        return (), True
    tasks = tuple((line, task_intent(fragment, arm)) for line, fragment in zip(matches, fragments, strict=True))
    if any(not intent for _, intent in tasks) or len(set(tasks)) != len(tasks):
        return (), True
    return tasks, False
