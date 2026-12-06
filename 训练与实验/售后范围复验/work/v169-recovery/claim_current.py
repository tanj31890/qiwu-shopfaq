"""Classify the current request, with explicit abstention on ambiguous order issues."""

from functools import lru_cache
from importlib.util import find_spec
import json
import re
from unicodedata import normalize

from claim_semantic import BASE, BLOCKED, CONCRETE, LABELS, ROOT, embed, encoder, network, probabilities

HEAD = ROOT/'claim-current-head.json'
BOUNDARY = re.compile(r'[，,。；;！？!?\n]+')
HISTORY = re.compile(r'(?:之前|上次|上一单|上回|前一单|去年|原先|前几天那单|以前那(?:单|件)|旧单)')
CURRENT = re.compile(r'^(?:但(?:是)?|而|不过|可|然后)?(?:我(?:的)?)?(?:现在|当前|目前|这次|这回|这一单|这单|本单|眼下|今天这单)')
CORRECTION = re.compile(r'^(?:更正[一下]*|刚才说错了|我说错了|我改口|准确说|我的意思是|其实是|而是|说错了)')
NEW_SUBJECT = re.compile(r'发票|抬头|税号|物流|快递|撤销|取消|退(?:货|款|回|掉)?|寄回|换货|坏|少|缺|漏|裂|碎|断|霉|错|卡死|版本|型号|颜色|没反应|通不了电|打不开')
NON_CASE = re.compile(r'发票|改抬头|开票|税号|催发货|催快递|什么时候到|几天能到|送错地址|找不到包裹|退款中|'
                      r'退货运费|运费险|退货需要邮费|退成功了吗|退款到哪|自动退款|如何签收')
DENIED_RETURN = re.compile(r'不(?:再|会|用|要|想|肯|考虑|打算|准备|需要|愿意|考虑)?\s*(?:退(?:货|款|回|掉)?|寄回|寄还)|'
                           r'没(?:有)?(?:要|想|打算|准备|决定|要求|申请).{0,6}(?:退|寄回)|(?:撤回|撤销|取消).{0,5}(?:退货|退款)')
PARALLEL = re.compile(r'还(?:有|要|发现|收)|另(?:一|外)|又|同时|而且|并且|都要|两[个件样种]')
DENIED_DAMAGE = re.compile(r'(?:并非|不算|没有|从没|没发现|不是)(?:真的|实际|商品|这件|任何|发现)*(?:损坏|破损|坏了|故障|裂了|断了|发霉|变形)')


def active_text(text):
    text = normalize('NFKC', text).strip()
    chunks = [piece.strip() for piece in BOUNDARY.split(text) if piece.strip()]
    previous = []
    focus = 0
    for index, piece in enumerate(chunks):
        if index and ((CORRECTION.search(piece) and NEW_SUBJECT.search(piece)) or
                      (CURRENT.search(piece) and NEW_SUBJECT.search(piece) and any(HISTORY.search(p) for p in previous))):
            focus = index
        previous.append(piece)
    if not focus:
        return text
    return '，'.join(chunks[focus:])


def reference(text):
    active = active_text(text)
    physical = {label for label, words in zip(LABELS[:3], CONCRETE, strict=True) if words.search(active)}
    if BLOCKED.search(active) or NON_CASE.search(active) or DENIED_DAMAGE.search(active) or (
            len(physical) > 1 and PARALLEL.search(active)):
        return active, set()
    allowed = set(physical) if physical else set(LABELS[:3])
    if not physical:
        if DENIED_RETURN.search(active):
            return active, set()
        allowed.add('return_request')
    return active, allowed


def choose(allowed, row, thresholds):
    a, b = sorted(range(len(row)), key=row.__getitem__, reverse=True)[:2]
    label = LABELS[a]
    limits = thresholds.get(label)
    if label in allowed and limits and row[a] >= limits[0] and row[a]-row[b] >= limits[1]:
        return label
    return None


def contextual_probabilities(head, originals, current):
    order = list(dict.fromkeys(originals+current))
    lookup = dict(zip(order, probabilities(head, embed(order)).tolist(), strict=True))
    return [lookup[full] if full==focus else [a*.22 + b*.78 for a,b in zip(lookup[full],lookup[focus],strict=True)]
            for full,focus in zip(originals,current,strict=True)]


def available():
    return HEAD.is_file() and (BASE/'model.safetensors').is_file() and all(find_spec(p) for p in ('torch', 'transformers'))


@lru_cache(maxsize=1)
def model():
    torch, _, _ = encoder()
    data = json.loads(HEAD.read_bytes())
    head = network(torch)
    head.load_state_dict({k: torch.tensor(v) for k, v in data['parameters'].items()})
    return head.eval(), data['thresholds']


def advise(text):
    active, allowed = reference(text)
    if not allowed:
        return None
    torch, tokenizer, _ = encoder()
    if len(tokenizer.encode(normalize('NFKC', text), add_special_tokens=True)) > 160:
        return None
    head, thresholds = model()
    with torch.inference_mode():
        original = normalize('NFKC', text).strip()
        return choose(allowed, contextual_probabilities(head,[original],[active])[0], thresholds)
