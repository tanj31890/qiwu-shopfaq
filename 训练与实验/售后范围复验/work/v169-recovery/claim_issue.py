"""Release gate for optional issue suggestions on the authenticated order page."""

from functools import lru_cache
import json
from pathlib import Path
import re

from claim_language import SIGNALS, predict

WEIGHTS = Path(__file__).with_name('claim-issue-weights.json')
UNCERTAIN = re.compile(
    r'如果|要是|万一|假设|假如|下单前|没(?:有)?下单|尚未购买|还没买|先了解|正在对比|还在挑|还在对比|'
    r'没(?:有)?送到|没(?:有)?收到|没(?:有)?拿到|未签收|没到手|没收到快递|未收货|没签收|'
    r'撤销|取消申请|自动取消|系统退|退款中|退回中|已经退|已寄回|'
    r'(?:退货|退款|换货|申请).{0,22}(?:审核|进度|到哪|到账|没退回|多久到账|怎么还没|进展|通过了吗)|'
    r'(?:没|没有|并非|不是)(?:少发|发错|破损|有损坏|坏的|有问题)|纯咨询|只问政策'
)
EXPLICIT_RETURN = re.compile(
    r'(?:想|要|打算|决定|准备|确定|申请|麻烦|请帮我|给我|我得|我想|我要).{0,10}(?:退|寄回|寄还)|'
    r'不(?:打算|准备|想)留|买多了|不合身.{0,9}(?:退|寄回)|(?:退掉|退回|退了|寄回去)(?:它|这[个件些]|吧)|'
    r'(?:这[个单款件]|我这[单件]).{0,16}(?:怎么退|退货|能退|想寄|还回去)|(?:能不能|可以).{0,8}给我退'
)


@lru_cache(maxsize=1)
def weights():
    return json.loads(WEIGHTS.read_bytes()) if WEIGHTS.is_file() else None


def advise(text, model=None):
    model = weights() if model is None else model
    if not model or UNCERTAIN.search(text):
        return None
    concrete = {label for label, pattern in SIGNALS.items() if label != 'return_request' and pattern.search(text)}
    if len(concrete) > 1:
        return None
    label, confidence = predict(text, model)
    if label == 'other' or confidence < model['threshold']:
        return None
    if label == 'return_request':
        return label if not concrete and EXPLICIT_RETURN.search(text) else None
    if concrete and label not in concrete:
        return None
    return label
