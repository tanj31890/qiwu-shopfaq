"""Find two explicit read-only requests within one confirmed purchase scope."""

from functools import lru_cache
import json
from pathlib import Path
import re
from unicodedata import normalize

from service_intent import ASK, OUTSIDE, READ_REQUEST, classify_service_intent, coordinated_topics, evidence
from service_intent_model import FORMAT, LABELS
from service_revision import THIRD_PARTY, WITHDRAWN, proposal, revision_model


WEIGHT = Path(__file__).with_name('service-intent-coordination.json')
SEPARATOR = re.compile(
    r'[,，;；。？！?!\n]+|(?:并且|以及|另外|同时|顺便|接着)(?=\s*(?:我|请|麻烦|也|想|要|还|帮|查|看|核|问|说))'
)
CONNECTOR = re.compile(r'^(?:(?:另外|顺便|接着|然后|同时|再|也|还|并且|以及)\s*)+')
ALTERNATIVE = re.compile(r'或者|或是|还是(?:查|看|问|先)|二选一|其中一个就好|只(?:想|要|需要|问|查|看|核对)|[“”「」『』"\']')
OTHER_PARTY_SCOPE = re.compile(
    r'(?:哪位|哪个|某位|那位|另一位|别的|其他)?(?:同学|朋友|同事|室友|邻居|亲戚|顾客|买家)'
    r'(?:的|本人(?:的)?|名下(?:的)?|购买的|买的|下的)?(?:那一?|这一?)?(?:订单|物流|快递|包裹|退件|退款|申请|运单)'
)
TOPIC_ANCHORS = {
    'eligibility': re.compile(r'(?:退换|退货|换货|换新|退[这一那剩]|换(?:个|大|小)[^,，]{0,6}(?:码|号|规格)).{0,12}(?:门槛|要求|期限|条件|申请|行不行|够不够)|'
                              r'(?:能|可|还|准|受理).{0,12}(?:换货|退货|退剩|退一|换大|换小|提退|交售后)'),
    'claim': re.compile(r'(?:退件|退货|换货|退换|售后)(?:的)?(?:单|申请|工单|核验|质检|验件)|'
                        r'(?:验件|验货|质检|复核|审核).{0,16}(?:意见|卡住|结论|回话|回执|批示|答复|环节|进度|处置|结果)'),
    'settlement': re.compile(r'(?:退款|退货款|退回的款|返款|退回的货款|退回来的钱|实退|退费|返了几|退了几|退了多|退的钱|打回的款|返给我).{0,18}'
                             r'(?:到账|入账|记账|款额|金额|明细|哪张卡|哪儿|记录|凭证|钱|元|块|流向|流水|几笔|了吗|何处|是多少|没|没有)|'
                             r'(?:已退|返还|退|返|打回)(?:了|回|给我)?(?:多少|几[元块])'),
    'parcel': re.compile(r'(?:原发|退回|换发|换新|补寄|替换件|包裹|运单|快递|物流|回寄|寄回|承运).{0,16}'
                         r'(?:面单|承运|哪一票|哪票|哪一路|单号|转运|网点|走件|扫件|分拨|送到|取件|揽件|派件|签收|出库|运到|寄到|到哪|在哪|哪站|站点|轨迹|流转|在途|到了没|发出来)'),
}


def active_clauses(question):
    text = normalize('NFKC', question).strip()
    if not text or OUTSIDE.search(text) or THIRD_PARTY.search(text) or OTHER_PARTY_SCOPE.search(text) or ALTERNATIVE.search(text):
        return ()
    clauses = tuple(CONNECTOR.sub('', clause.strip()).strip() for clause in SEPARATOR.split(text) if clause.strip())
    if len(clauses) != 2 or any(not clause or WITHDRAWN.match(clause) or not (ASK.search(clause) or READ_REQUEST.search(clause))
                                for clause in clauses):
        return ()
    return clauses


def resolve_clause(text, model=None, *, propose=proposal, extra_supported=()):
    if OUTSIDE.search(text) or THIRD_PARTY.search(text) or OTHER_PARTY_SCOPE.search(text) or coordinated_topics(text):
        return None
    incumbent = classify_service_intent(text)
    if incumbent:
        return incumbent
    strong, supported = evidence(text, text)
    supported |= {label for label, pattern in TOPIC_ANCHORS.items() if pattern.search(text)}
    supported.update(extra_supported)
    if len(strong) > 1 or not supported or model is None:
        return None
    label = propose(text, model)
    return label if label in supported else None


@lru_cache(maxsize=1)
def continued_model():
    data = json.loads(WEIGHT.read_bytes())
    if data['format'] != FORMAT or tuple(data['labels']) != LABELS:
        raise ValueError('Unexpected two-request continuation weights')
    return data


def paired_routes(text, *, arm='continued', candidate=None):
    clauses = active_clauses(text)
    if not clauses:
        return ()
    model = None if arm == 'split' else revision_model() if arm == 'parent' else (
        continued_model() if candidate is None else candidate)
    a, b = (resolve_clause(clause, model) for clause in clauses)
    return (a, b) if a and b and a != b else ()
