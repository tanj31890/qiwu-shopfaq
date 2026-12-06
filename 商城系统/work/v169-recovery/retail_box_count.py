"""Answer box-count questions from the exact selected retail packaging option."""

import re
from unicodedata import normalize

from bundle_consult import NUMBER, UNCERTAIN, number


BOX_OPTION = re.compile(r"([1-9]\d{0,3})\s*(?:box(?:es)?|盒(?:装)?)", re.I)
BOX_QUESTION = re.compile(r"(?:几|多少)\s*(?:小?盒)|盒数(?:是|有)?多少")
PURCHASES = re.compile(rf"({NUMBER})\s*(?:份|件(?!套)|组|套)")
TOTAL = re.compile(r"一共|总共|总计|合计|加起来|到手|会收到|按(?:当前|所选)|选的数量")
PER = re.compile(r"每(?:一)?[份件组套]|单[份件组套]")
OTHER = re.compile(r"每盒|一盒里|单盒|盒内|盒里|每包|每袋|克|重量|多重|净重|盎司|毫升|"
                   r"库存|余货|剩余|还剩|有货|现货|最多|最少|至少|够不够|"
                   r"多少钱|价格|折扣|优惠|赠|送的|快递|包裹|纸箱|外箱|分装|分成|分几次|"
                   r"几片|几块|几袋|几包|几箱|另一款|另一个|别的|换成|换到|"
                   r"分别|各多少|各几|每种|每款|每个口味|每一种|其中|其中有")
OTHER_QUANTITY = re.compile(rf"{NUMBER}\s*(?:盒|箱|提|打|袋|包|单|次)")
BOX_WEIGHT = re.compile(r"(?:一盒|单盒|每盒)(?:饼干|零食)?(?:的)?(?:净含量|净重|重量|有?多重|[有重]?多少(?:克|重|盎司))")


def consult(rows, question, selected_quantity):
    if len(rows) != 1:
        return None
    row = rows[0]
    spec = row.get("store",{}).get("attributes",{}).get("包装规格","")
    if "包装规格" not in row["fields"] or not (option := BOX_OPTION.fullmatch(str(spec).strip())):
        return None
    question = normalize("NFKC",question)
    if BOX_WEIGHT.search(question) and not BOX_QUESTION.search(question) and not any(
            re.search(r"重|净含量|克数",name) for name in row["fields"]):
        return {"mode":"clarify","message":"所选规格只标明盒数，商品资料未注明单盒净重。"}
    if not BOX_QUESTION.search(question) or OTHER.search(question) or OTHER_QUANTITY.search(question):
        return None
    counts = PURCHASES.findall(question)
    if len(counts) > 1 or UNCERTAIN.search(question):
        return {"mode":"clarify","message":"请确认要订几份，我可以按当前所选规格计算合计盒数。"}
    per_box = int(option[1])
    if counts:
        quantity = number(counts[0])
    elif TOTAL.search(question) and not PER.search(question):
        quantity = selected_quantity
    else:
        quantity = 1
    if type(quantity) is not int or quantity < 1:
        return {"mode":"clarify","message":"请用正整数填写要核对的购买份数。"}
    message = f"所选包装每份含 {per_box} 盒。"
    if quantity > 1:
        scope = "按问题中的" if counts else "按当前所选的"
        message += f"{scope} {quantity} 份计算，合计 {quantity * per_box} 盒。"
    return {"mode":"directory","recommendation":{"basis":"matched","fields":["包装规格"]},
            "qualification":message,"brand_reference":True}
