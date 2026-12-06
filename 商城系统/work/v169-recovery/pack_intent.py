"""Recognize explicit minimum-purchase questions for a bounded tool suggestion."""

from functools import lru_cache
import json
import math
from pathlib import Path
import re

from fit_route import PERSONAL,features

HERE=Path(__file__).resolve().parent
KINDS=("buy","fact","aggregate","other")
# Protect the current-order lane and questions with an unsolved quantity or physical constraint.
AMBIENT=re.compile(r"左右|说不清|还没(?:定|想好|量)|不知道需要|不知道要多少|大概.{0,7}(?:到|至)|"
                   r"(?:一|两|三|[0-9]+)到(?:一|两|三|四|五|[0-9]+)|或者|任选|不确定.{0,9}(?:哪个|哪(?:一)?级)|"
                   r"纸箱尺寸|长宽|门宽|尺寸合适|能不能装进|快递")
GOAL=re.compile(r"最少|至少|最低|得买|该买|要买|得拍|该拍|要拍|拍几|下几|补几|拿几|需要(?:几|多少)|"
                r"买(?:几|多少)|包数|盒数|订(?:几|多少)|整(?:盒|袋|包|套|组|箱|匣|联|封)|凑(?:齐|够|满)|够用|够分")
UNIT_NAMES=r"盒|袋|包|卷|套|组|箱|份|匣|联|封|提|版|件|条连排"
UNITS=re.compile(r"(?:几|多少|多[少大]|[0-9]+|[两一二三四五六七八九十百千万])\s*(?:"+UNIT_NAMES+
                 r")|(?:销售单位|零售单位|按(?:盒|袋|包|套|箱|匣|联|封)出售)")
REQUESTED_UNIT=re.compile(r"(?:买|拍|订|补|拿|下|选|最少|最低|至少|要|需要)\s*(?:几|多少)\s*("+UNIT_NAMES+r")")
TOTAL=re.compile(r"买(?:了|好)|买(?:[0-9]+|[一二三四五六七八九十两])+.{0,3}(?:袋|盒|箱|包|套).{0,12}(?:共|总|合计|加起来)|已(?:选|订|买)|一共能拿到")


def eligible(question):
    return bool(GOAL.search(question) and UNITS.search(question)
                and not any(pattern.search(question) for pattern in (PERSONAL,AMBIENT,TOTAL)))


def rule(question):
    return bool(eligible(question) and re.search(r"(?:最少|至少|该|得)(?:要)?(?:买|拍|订|下单)|"
                r"买(?:几|多少)(?:"+UNIT_NAMES+")",question))


def classify(question,model):
    ids={model["vocab"][w] for w in features(question) if w in model["vocab"]}
    if len(ids)<4:
        return "other",0.
    divisor=math.sqrt(len(ids))
    hidden=[math.tanh(b+math.fsum(model["hidden"][i][j] for i in ids)/divisor) for j,b in enumerate(model["bias"])]
    logits=[b+math.fsum(x*y for x,y in zip(row,hidden,strict=True)) for b,row in zip(model["out_bias"],model["output"],strict=True)]
    k=max(range(len(logits)),key=logits.__getitem__)
    return KINDS[k],1/math.fsum(math.exp(v-logits[k]) for v in logits)


@lru_cache(maxsize=1)
def weights():
    path=HERE/"pack-intent-weights.json"
    return json.loads(path.read_bytes()) if path.exists() else None


def advise(question,model=None):
    model=weights() if model is None else model
    if not model or not eligible(question):
        return False
    label,p=classify(question,model)
    return label=="buy" and p>=model["threshold"]


def fits_published_sale_unit(question, sale_units):
    requested=set(REQUESTED_UNIT.findall(question))
    return not requested or requested<=set(sale_units)
