"""Private, opt-in after-sales hints backed by a local Chinese sentence encoder."""

from functools import lru_cache
from importlib.util import find_spec
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent/'model-cache/claim-bge-small-zh'
HEAD = ROOT/'claim-semantic-calibrated-head.json'
LABELS = ('shortage', 'damage', 'wrong_item', 'return_request', 'other')
BLOCKED = re.compile(
    r'要是|如果|万一|假如|假设|下单前|还没买|没下单|未购买|还在比|还在选|'
    r'未签收|(?:包裹|快递|一整单).{0,8}(?:没送到|没收到|找不到)|(?:还|根本)没(?:到|签收)|'
    r'撤销|取消.{0,8}(?:订单|申请)|自动退款|已寄回|(?:退款|换货|售后申请|退货).{0,14}(?:审核|进度|到账|到哪一步|到哪儿|通过没)|'
    r'(?:没|并非)(?:发错|损坏|坏掉|少发|破损)|(?:只想|只问|先问).{0,8}(?:退货政策|运费|售后政策)'
)
CONCRETE = (
    re.compile(r'漏发|少发|少装|缺.{0,7}(?:配件|螺丝|零件|一[个件袋包份]|两[个件袋包份])|'
               r'没.{0,4}(?:装|附|给|找到|找着|看到|收到).{0,14}(?:配件|螺丝|支架|连接件|零件|说明书|那[件个袋包])|'
               r'(?:只(?:到|装|收到|有)|少了|差).{0,3}[一二三四两五六七八九十几\d]+[份包袋件盒只个瓶支套片]|'
               r'少了|数不齐|没在(?:箱|盒|包|里)|空(?:盒|袋|箱)|没有配|缺件|不见了|该有.{0,14}没'),
    re.compile(r'碎|裂|断(?:了|裂|掉|开)|破损|发霉|霉(?:点|斑|毛|味)|变质|坏(?:了|掉)|胀(?:包|袋)|'
               r'歪了|弯(?:成|了)|变形|凹陷|生锈|漏(?:液|水|油|电)|卡(?:住|死)|脱(?:落|胶|出来)|'
               r'掉(?:下来|了|漆|毛)|玻璃碴|难闻|酸臭|馊|硬塑料|异物|不(?:亮|响|转|通电)|开不(?:了|起)|'
               r'无法启动|一开.{0,6}就(?:停|响|报错)|没有反应|开不了机|无法充电|关不严'),
    re.compile(r'发错|寄错|不一致|对不上|发成|送成|寄成|错(?:号|款|色|码|型号)|(?:订单|下单|拍|买|选|订).{0,16}'
               r'(?:却|实收|盒里|盒子里|寄[来到]|拿[到的]|来的是|来的|发的是|给[的是]|收到|实物).{0,18}(?:[开大中小长短厚薄黑白红蓝灰]|色|号|款|型|版本|版|指纹|按键|转轮)|'
               r'不是.{0,10}(?:拍|买|订|选|要)的'),
)
RETURN = re.compile(r'(?:想|要|决定|打算|给我|帮我|麻烦|申请|准备|怎么把).{0,12}(?:退|寄回|寄还)|'
                    r'不(?:打算|准备|想)留|不想要了|这(?:单|件|个).{0,10}(?:怎么退|[一-龥]退给|退回去)|'
                    r'(?:想|要|怎么|可以|能不能).{0,5}(?:寄回|还回)|退(?:了|掉).{0,6}(?:吧|这[件个])')


def available():
    return HEAD.is_file() and (BASE/'model.safetensors').is_file() and all(find_spec(p) for p in ('torch', 'transformers'))


def excluded(text):
    if BLOCKED.search(text):
        return True
    return bool(re.search(r'又|另[一外]|还[有是]|同时|而且',text)) and sum(bool(p.search(text)) for p in CONCRETE) > 1


@lru_cache(maxsize=1)
def encoder():
    import torch
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(BASE, local_files_only=True, trust_remote_code=False)
    model = AutoModel.from_pretrained(BASE, local_files_only=True, trust_remote_code=False, use_safetensors=True).eval()
    return torch, tokenizer, model


def embed(texts):
    torch, tokenizer, model = encoder()
    with torch.inference_mode():
        return torch.cat([torch.nn.functional.normalize(model(**tokenizer(texts[i:i+32], padding=True, truncation=True,
                     max_length=160, return_tensors='pt')).last_hidden_state[:, 0], dim=1).clone()
                          for i in range(0, len(texts), 32)])


def network(torch):
    return torch.nn.Sequential(torch.nn.Linear(512, 96), torch.nn.Tanh(), torch.nn.Linear(96, len(LABELS)))


def probabilities(net, vectors):
    return (net(vectors * 12)).softmax(dim=1)


def decision(text, row, thresholds, *, corroborate=False):
    if excluded(text):
        return None
    first, second = sorted(range(len(row)), key=row.__getitem__, reverse=True)[:2]
    label = LABELS[first]
    pair = thresholds.get(label)
    if not pair or row[first] < pair[0] or row[first] - row[second] < pair[1]:
        return None
    if not corroborate:
        return label
    signals = {name for name, pattern in zip(LABELS[:3], CONCRETE, strict=True) if pattern.search(text)}
    if label == 'return_request':
        return label if not signals and RETURN.search(text) else None
    return label if signals == {label} else None


@lru_cache(maxsize=1)
def load_head():
    torch, _, _ = encoder()
    state = json.loads(HEAD.read_bytes())
    head = network(torch)
    head.load_state_dict({key: torch.tensor(value) for key, value in state['parameters'].items()})
    return head.eval(), state['thresholds']


def advise(text):
    if excluded(text):
        return None
    torch, tokenizer, _ = encoder()
    if len(tokenizer.encode(text, add_special_tokens=True)) > 160:
        return None
    head, thresholds = load_head()
    with torch.inference_mode():
        return decision(text, probabilities(head, embed([text]))[0].tolist(), thresholds, corroborate=True)
