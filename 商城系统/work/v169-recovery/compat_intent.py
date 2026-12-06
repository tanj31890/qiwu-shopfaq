"""Suggest opening compatibility verification only for an explicit pairing question."""

from functools import lru_cache
import json
import math
from pathlib import Path
import re

from fit_route import PERSONAL,PATH_OR_LOAD,features

HERE=Path(__file__).resolve().parent
KINDS=("pair","spec","unclear","order","quantity","space")
RELATION=re.compile(r"配(?:得上|得来|合|套|用|到)|(?:能|可)(?:不能|不可以|否)?(?:直接|原位|正常)?(?:装|用|卡|接|套|插|挂|扣|换|搭|旋|拧)|"
                    r"兼容|通用|对(?:得上|不上|上)|(?:接|装|插|扣|卡)(?:得上|不上)|换成|搭一起|能不能搭")
COMPARE=re.compile(r"原(?:先|来的|有|装|版)|旧(?:版|款|机|件|架|盒)|这(?:一)?(?:款|台|个|组|种|只|件)|"
                   r"那(?:一)?(?:款|台|个|组|种|只|件)|配件|附件|主体|替换|备用|接口|螺纹|口径|孔位|卡(?:扣|槽|口)|"
                   r"内牙|外牙|背孔|插嘴|夹座|接(?:口|头)|[A-Z][0-9]")
UNRESOLVED=re.compile(r"没(?:有|找到|看见|测到)?(?:型号|铭牌|规格)|不知道.{0,8}(?:型号|版本|哪款|孔距)|还没(?:定|看|量|选)|"
                      r"改装|锉|钻孔|焊|承重|粘(?:上|起来)|说不清|不记得.{0,8}(?:型号|接口)|"
                      r"(?:不是|不|别)(?:想|用|要)?(?:查|问|核对)?(?:能否|能不能|兼容|适配|配不配)|"
                      r"只(?:查|问|看|告诉我).{0,10}(?:型号|代号|螺距|尺寸|高度|重量)")
COUNT=re.compile(r"(?:要买|各需要|还差|买).{0,8}(?:几|多少).{0,5}(?:个|袋|盒|组|颗|枚|件|套)")


def eligible(text):
    return bool(RELATION.search(text) and COMPARE.search(text)
         and not any(p.search(text) for p in (PERSONAL,PATH_OR_LOAD,UNRESOLVED,COUNT)))


def rule(text):
    return bool(eligible(text) and re.search(r"兼容|通用|对得上|接口.{0,8}匹配|能(?:不能|否)?装到",text))


def classify(text,model):
    indices=sorted({model["vocab"][token] for token in features(text) if token in model["vocab"]})
    if len(indices)<4:
        return "unclear",0.
    div=math.sqrt(len(indices))
    hidden=[math.tanh(b+math.fsum(model["hidden"][i][j] for i in indices)/div)
            for j,b in enumerate(model["bias"])]
    logits=[b+math.fsum(x*y for x,y in zip(row,hidden,strict=True)) for b,row in zip(model["out_bias"],model["output"],strict=True)]
    best=max(range(len(logits)),key=logits.__getitem__)
    return KINDS[best],1/math.fsum(math.exp(v-logits[best]) for v in logits)


@lru_cache(maxsize=1)
def weights():
    f=HERE/"compat-intent-calibrated-weights.json"
    return json.loads(f.read_bytes()) if f.is_file() else None


def advise(text,model=None):
    model=weights() if model is None else model
    if not model or not eligible(text):
        return False
    label,conf=classify(text,model)
    return label=="pair" and conf>=model["threshold"]
