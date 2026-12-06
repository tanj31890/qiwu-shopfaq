"""Recover one shared read verb within one already authorized purchase line."""

from functools import lru_cache
import json
import math
from pathlib import Path
import re
from unicodedata import normalize

from service_coordination import ALTERNATIVE, OTHER_PARTY_SCOPE, TOPIC_ANCHORS, continued_model, resolve_clause
from service_intent import OUTSIDE, evidence
from service_intent_model import LABELS, logits, vector
from service_revision import THIRD_PARTY, WITHDRAWN


WEIGHT = Path(__file__).with_name('service-intent-ellipsis.json')
FORMAT = 'shopfaq-service-residual-tanh-v1'
READ_HEAD = re.compile(
    r'^\s*(?:我\s*)?(?:能(?:否|不?能)?\s*|可以\s*)?'
    r'(?:(?:请(?:你|您|问)?|想(?:要)?|麻烦|劳驾|给我|帮我|帮忙|替我)\s*){0,3}'
    r'(?:(?:分别|一并|一起|顺手)\s*)?'
    r'(?:查看|查询|查查|查|看看|看|核对|核实|对照|对一下|列出|列一下|调出|给出|知道|了解|显示)'
    r'(?:一下|下|一眼)?\s*[：:]?\s*|^请问\s*'
)
JOIN = re.compile(r'\s*(?:[、，,]\s*(?:以及|还有|并且|和|与|及)?|以及|还有(?!几|多久|多少|什么|哪|没有)|并且|和|与|跟|及(?!时|格|早))\s*')
COMMA = re.compile(r'[,，]')
TRAILING_REQUEST = re.compile(r'[,，]\s*(?:(?:帮我|给我)\s*)?(?:一起|一并|分别|都)\s*'
                              r'(?:看一下|看下|看看|查下|查一下|查查|查|核对一下|对一下)[吧吗]?\s*$')
PASSIVE_CONTEXT = re.compile(r'^(?:我|今天|昨天|刚才|刚刚|早上|晚上|白天|周末|单子|这件|刚|之前)'
                             r'.{0,45}(?:没空|有空|下单|送给|买的|收到|拿到|取到|签收|打开|看到|看过|翻到|找过|出差|到家|刷页面)')
PURPOSE = re.compile(r'^(?:我好|方便我|这样我|好让我|我拿来|我得拿).{2,40}$')
FOREIGN = re.compile(
    r'(?:爷爷|奶奶|外公|外婆|爸妈|妈妈|爸爸|哥哥|姐姐|弟弟|妹妹|同住人|熟人|客户|同事|同学|别人|他人|他|她)'
    r'(?:的|名下|本人)(?:这|那)?(?:笔|件|份|单|包裹|物流|快递|退款|订单|申请|运单)'
    r'|(?:爷爷|奶奶|外公|外婆|妈妈|爸爸|姐姐|哥哥)(?:包裹|物流|快递|退款|订单|申请|运单)'
    r'|(?:他|她|我对象|我爱人|我妈|我爸)(?:自己|本人|那笔|那张|那件).{0,7}(?:退款|订单|运单|物流|申请|买|拍|下单)'
    r'|(?:另(?:外)?一个|其他|别的)(?:账号|帐号|账户)(?:下|里|买|名下|那|的)'
    r'|(?:隔壁|另一|另外|其他|别的)(?:那|这)?(?:[一两]?条|[一两]?件|[一两]?份|[一两]?瓶|[一两]?盒|[一两]?双|[一两]?套)'
    r'|(?:前面|后面|上面|下面)(?:的)?那(?:条|件|份|瓶|盒|双|套)|(?:前一|后一|上一|下一)(?:条|件|份|瓶|盒|双|套)'
)
INDEPENDENT_WRITE = re.compile(
    r'^(?:再|也|还|顺便|尽快|马上|立刻|立即|请|麻烦|帮我|替我|给我|现在就|直接|要)*\s*'
    r'(?:把|将|给|提交|确认(?:签收|收货)|取消|催(?:促|件|单)|补寄|撤[掉了回销]|打款|赔付|退(?:到|给|回来|给我)|换成)'
    r'|(?:帮我|替我|给我|请|立即|立刻).{0,5}(?:把钱还|把货款打|返还钱)'
)
OPERATION_JOIN = re.compile(r'[,，;；。！!？?\n]+|(?:以及|还有|并且|顺手|顺便|同时|另请|[和与及])|并(?=取消|催|撤|改)')
WRITE_FROM_READ = re.compile(
    r'(?:帮我|替我|给我|请|尽快|直接|立即)(?:现在|马上|把|将)*.{0,16}'
    r'(?:取消|撤掉|关掉|打回|还回来|退给我|换成|改成|挪到|改绑|催件)|'
    r'^(?:把|将).{0,12}(?:收件人|地址|申请|退款|订单|包裹|取件时间).{0,10}(?:换成|改成|挪到|撤掉|取消|打回)|'
    r'^\s*(?:取消|撤掉|重新约|改下|修改|催一下)(?:[这那][次笔张个]|我的)?(?:上门|寄件|取件|订单|申请|运单|收件人|地址|物流|快递)'
    r'(?![^，,。；;]{0,8}(?:记录|详情|结果|状态|没|了[吗么呢]))'
)
QUOTED_INSTRUCTION = re.compile(r'(?:屏幕上|通知[里中]|消息[里中]|群里|题干|黑板上)(?:有字|显示|写(?:着|了)|提到|说的是|有人说)')
MENTION_ONLY = re.compile(r'意思(?:是|为)什么|是(?:个)?什么意思|怎么读|什么意思|什么含义|是(?:哪几|什么)个字')
SUPPORTED = {
    'eligibility': re.compile(r'(?:退换|退货|换(?:货|新)).{0,14}(?:时效|时限|剩余时间|够不够|还能|受理吗|多少天)|'
                              r'(?:还|再|现在|之后|以后)(?:能|可|准|让).{0,5}(?:退|换).{0,5}(?:几|多少|吗|不|呢)'),
    'claim': re.compile(r'(?:退件|售后|退换|换货|退货).{0,14}(?:查验|核验|验收|分给|接手|批示|回话|哪组|环节)|'
                        r'(?:验件|查验|退仓|质检|检验).{0,12}(?:意见|结论|回话|受理|答复|判定|需要材料)'),
    'settlement': re.compile(r'(?:实返|已退|已返|退款|退费|退还|退回|返给).{0,14}(?:合计|总额|几块|几元|多少钱|数额|'
                             r'凭据|凭证|金额|记在|款额|进账|渠道|账户)'),
    'parcel': re.compile(r'(?:替换件|寄来的件|重寄|再寄|快运|补寄|回寄|退发|换发|原发|快递).{0,16}'
                         r'(?:哪个|网点|位置|走到|承运|面单|号码|站点|扫描|通信|分拨|走件|出仓)'),
}


def requests_write_with_read(question):
    chunks = tuple(part.strip() for part in OPERATION_JOIN.split(question) if part.strip())
    return len(chunks) >= 2 and any(READ_HEAD.match(chunk) for chunk in chunks) and any(
        not READ_HEAD.match(chunk) and WRITE_FROM_READ.search(chunk) for chunk in chunks)


def requested_items(text):
    request = READ_HEAD.match(text)
    if request:
        return text[request.end():]
    if suffix := TRAILING_REQUEST.search(text):
        return text[:suffix.start()]
    parts = COMMA.split(text)
    for i, part in enumerate(parts[1:3], 1):
        if not all(PASSIVE_CONTEXT.match(context.strip()) and not READ_HEAD.match(context.strip()) for context in parts[:i]):
            break
        if request := READ_HEAD.match(part):
            end = len(parts) - (1 if PURPOSE.fullmatch(parts[-1].strip()) else 0)
            if end > i:
                return '，'.join((part[request.end():], *parts[i+1:end]))
    return ''


def shared_clauses(question):
    text = normalize('NFKC', question).strip().rstrip('。!?')
    if (not text or any(rule.search(text) for rule in (OUTSIDE, THIRD_PARTY, OTHER_PARTY_SCOPE, FOREIGN, ALTERNATIVE, MENTION_ONLY))
            or WITHDRAWN.match(text) or re.search(r'[。!?；;\n‘’]', text)):
        return ()
    parts = tuple(JOIN.split(requested_items(text)))
    if not 2 <= len(parts) <= 4 or any(len(part) < 3 or INDEPENDENT_WRITE.search(part) or WITHDRAWN.match(part)
                                      for part in parts):
        return ()
    return tuple('查一下' + part for part in parts)


def resolve_shared(text, model=None, *, propose=None):
    supported = {route for route, pattern in SUPPORTED.items() if pattern.search(text)}
    if propose is None:
        return resolve_clause(text, model, extra_supported=supported)
    return resolve_clause(text, model, propose=propose, extra_supported=supported)


def needs_item_confirmation(question):
    candidates = []
    for clause in shared_clauses(question):
        strong, supported = evidence(clause, clause)
        options = strong | supported | {route for patterns in (SUPPORTED, TOPIC_ANCHORS)
                                       for route, rule in patterns.items() if rule.search(clause)}
        if options:
            candidates.append(options)
    return len(candidates) >= 2 and len(set.union(*candidates)) >= 2


@lru_cache(maxsize=1)
def ellipsis_model():
    data = json.loads(WEIGHT.read_bytes())
    if data['format'] != FORMAT or tuple(data['labels']) != LABELS:
        raise ValueError('Unexpected shared-read continuation weights')
    return data


def neural_rank(text, model):
    scores = logits(text, continued_model())
    features = model['embeddings']
    hidden = model['hidden_bias'][:]
    for token, value in vector(text, features):
        embedding = features[token][1:]
        for i, weight in enumerate(embedding):
            hidden[i] += value * weight
    activation = tuple(math.tanh(x) for x in hidden)
    for i, (row, offset) in enumerate(zip(model['output'], model['output_bias'], strict=True)):
        scores[i] += offset + sum(value * weight for value, weight in zip(activation, row, strict=True))
    top, second = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:2]
    return LABELS[top], scores[top] - scores[second]


def neural_proposal(text, model):
    label, margin = neural_rank(text, model)
    threshold = model['minimum_margin'].get(label)
    return label if threshold is not None and margin >= threshold else None


def shared_routes(text, *, arm='continued', candidate=None):
    clauses = shared_clauses(text)
    if not clauses:
        return ()
    if arm == 'rules':
        routes = tuple(resolve_shared(clause) for clause in clauses)
    elif arm == 'parent':
        routes = tuple(resolve_shared(clause, continued_model() if candidate is None else candidate) for clause in clauses)
    else:
        model = ellipsis_model() if candidate is None else candidate
        routes = tuple(resolve_shared(clause, model, propose=neural_proposal) for clause in clauses)
    return routes if all(routes) and len(set(routes)) == len(routes) else ()
