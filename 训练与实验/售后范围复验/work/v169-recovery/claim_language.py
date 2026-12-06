"""Conservative issue hints for the simulated buyer form."""

from functools import lru_cache
import json
import math
from pathlib import Path
import re

from fit_route import features


LABELS = ('shortage', 'damage', 'wrong_item', 'return_request', 'other')
WEIGHTS = Path(__file__).with_name('claim-language-weights.json')
ARRIVED = re.compile(r'到手|到货|拆[开包箱封]|开箱|签了|签收|收到了|收到的|拿到|包裹里|箱[内里]|袋里|盒[内里]|寄来的|送来的|实物|刚[收买]|给我的|下单的是|已经退')
EXCLUDED = re.compile(r'如果|万一|要是|假如|没签收|未签收|还没收到|没到手|多久到|啥时候到|为什么不发货|正在派送|我还没买|下单前|还没下单|只是查|只[问查]一下|(?:申请|退款|退货|换货).{0,20}(?:到哪|进度|处理到|审核|到账|还没回|进展)|撤销|取消.{0,4}申请|没(?:坏|少|漏|发错)|没问题|别当成')
SIGNALS = {
    'shortage': re.compile(r'漏[发装放]|少[发装]|少了|少[个一件两]|缺[件少配]|(?:还|就|只)差[一二两三几]|没(?:装|放|附|看到|给|有附)|只(?:有|装了|送了)|不见了|空[箱盒]'),
    'damage': re.compile(r'碎|摔|坏|破|霉|漏[液油]|胀[袋包]|不[亮转响]|开不[了起]|变[质形]|断[了裂]|掉[漆落]|裂|压[扁瘪]'),
    'wrong_item': re.compile(r'错[了货款版码号]|发错|寄错|(?:寄|发|装)成.{0,12}(?:别|另|其他)|对不上|不一样|不一致|不是.{0,12}(?:订|买|拍|选|要)的|(?:我|订单|单上).{0,14}(?:选|买|拍|写|订).{0,24}(?:却|实际|成了|变成|拿到|寄来|给了|给的)'),
    'return_request': re.compile(r'想退[了掉货款]?|要退[了掉货款]?|退[货款掉]|寄回|申请退|退给|退回|怎么退|还能退|不想留|不打算留|寄还|不要这件了|钱退回来'),
}


def evidence(text):
    if EXCLUDED.search(text):
        return set()
    found = {label for label, pattern in SIGNALS.items() if pattern.search(text)}
    concrete = found - {'return_request'}
    if concrete:
        return concrete if ARRIVED.search(text) else set()
    return found


def rule(text):
    found = evidence(text)
    if len(found) != 1:
        return None
    label = next(iter(found))
    explicit = {'shortage': r'漏发|缺件|少发', 'damage': r'破损|坏了|碎了|发霉',
                'wrong_item': r'发错|寄错', 'return_request': r'退货|退款'}
    return label if re.search(explicit[label], text) else None


def predict(text, model):
    indices = sorted({model['vocab'][t] for t in features(text) if t in model['vocab']})
    if len(indices) < 4:
        return 'other', 0.0
    norm = math.sqrt(len(indices))
    h = [math.tanh(b + math.fsum(model['hidden'][i][j] for i in indices) / norm)
         for j, b in enumerate(model['bias'])]
    logits = [b + math.fsum(x*y for x, y in zip(row, h, strict=True))
              for b, row in zip(model['out_bias'], model['output'], strict=True)]
    best = max(range(len(logits)), key=logits.__getitem__)
    return LABELS[best], 1 / math.fsum(math.exp(value-logits[best]) for value in logits)


@lru_cache(maxsize=1)
def weights():
    return json.loads(WEIGHTS.read_bytes()) if WEIGHTS.is_file() else None


def advise(text, model=None):
    baseline = rule(text)
    if baseline:
        return baseline
    found = evidence(text)
    model = weights() if model is None else model
    if not model or len(found) != 1:
        return None
    label, confidence = predict(text, model)
    if label in found and confidence >= model['threshold']:
        return label
    return None
