"""Advisory product-check routing. Any suggested operation still requires buyer inputs."""

from functools import lru_cache
import json
import math
from pathlib import Path
import re

from boundary_model import terms

HERE=Path(__file__).resolve().parent
KINDS=("space","accessory","quantity","spec","order","unclear")
PATH_OR_LOAD=re.compile(r"(?:搬|抬|推|扛|运|进|穿|过).{0,12}(?:进户|入户|门洞|门口|楼道|过道|楼梯|电梯|转弯|拐弯|转角)|"
                        r"(?:门洞|门口|楼道|过道|楼梯|电梯|转弯|拐弯|转角).{0,28}(?:搬|抬|进|过|穿|推)|"
                        r"承不承重|承重.{0,6}(?:够不够|能不能|安全)|儿童安全|可不可以钻墙|密闭柜|密封柜|散热|通风|燃气|防火间距")
PERSONAL=re.compile(r"我(?:的)?订单|已经(?:收货|签收|买了)|我(?:上周|昨天|刚)(?:买|收|收到)|到手|收到|实物|少发|发错|退货|退款|售后|补发")
MULTIPLE=re.compile(r"(?:另外|顺便|还有|同时|分别).{0,12}(?:多少|几|能不能|查|是多少)")
GUIDED=("space","accessory","quantity")
SUPPORTS_CHECK={
    "space": re.compile(r"净(?:宽|高|深|长|空|尺寸)|格内|内宽|内高|内深|柜格|墙龛|壁龛|空(?:挡|档|位)|三(?:边|维)"),
    "accessory": re.compile(r"接口|接头|螺(?:孔|丝|栓|纹)|孔位|卡(?:扣|口|槽)|对接|通用|兼容|口径|定位点|固定扣"),
}
NO_MEASURE=re.compile(r"没(?:有)?量|未量|只知道一|只量了一|尺寸还不知道|型号(?:没|不)知道|没(?:有)?型号")


def features(text):
    return set(terms(re.sub(r"[0-9]+(?:\.[0-9]+)?","数值",text)))


def old_rule(text):
    if PATH_OR_LOAD.search(text):
        return "unclear"
    if PERSONAL.search(text):
        return "order"
    if re.search(r"通用|兼容|对接|接口.{0,6}(?:匹配|对上)|孔位.{0,6}(?:对上|对得上)|替换(?:原|旧)|配件.{0,5}能配",text):
        return "accessory"
    if re.search(r"(?:买|要|需|订|准备|凑).{0,9}(?:几|多少).{0,3}(?:包|盒|袋|组|套|台)|(?:够|能).{0,5}(?:装完|装满|配齐).{0,7}台",text):
        return "quantity"
    if re.search(r"能(?:不能|否)?(?:放下|放进|塞进|摆进)|放得下|塞得进|空间.{0,7}够|占不占得下|尺寸.{0,5}合不合",text):
        return "space"
    return "spec" if re.search(r"多少|多高|多深|多宽|多厚|哪种|什么|怎么|多重|尺寸",text) else "unclear"


@lru_cache(maxsize=1)
def weights():
    path=HERE/"fit-route-scoped-weights.json"
    return json.loads(path.read_bytes()) if path.is_file() else None


def classify(question,model):
    ids=sorted({model["vocab"][item] for item in features(question) if item in model["vocab"]})
    if len(ids)<4:
        return "unclear",0.
    div=math.sqrt(len(ids))
    hidden=[math.tanh(b+math.fsum(model["hidden"][i][j] for i in ids)/div) for j,b in enumerate(model["bias"])]
    logits=[b+math.fsum(x*w for x,w in zip(hidden,o,strict=True)) for b,o in zip(model["out_bias"],model["output"],strict=True)]
    best=max(range(len(logits)),key=logits.__getitem__)
    p=1/math.fsum(math.exp(v-logits[best]) for v in logits)
    return KINDS[best],p


def advise(question,model=None):
    model=weights() if model is None else model
    if not model or PATH_OR_LOAD.search(question) or PERSONAL.search(question) or MULTIPLE.search(question):
        return None
    kind,confidence=classify(question,model)
    if "safe_thresholds" in model:
        return kind if eligible(question,kind) and confidence>=model["safe_thresholds"].get(kind,2) else None
    if kind in GUIDED and confidence>=model["threshold"]:
        return kind
    return None


def eligible(question,kind):
    return (kind in SUPPORTS_CHECK and not PATH_OR_LOAD.search(question) and not PERSONAL.search(question)
            and not MULTIPLE.search(question) and not NO_MEASURE.search(question)
            and bool(SUPPORTS_CHECK[kind].search(question)))
