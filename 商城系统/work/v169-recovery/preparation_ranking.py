"""Rank a verified brand recipe alongside the current SKU's ordinary evidence."""

import re

from drink_preparation import general_method, guide_for


FIELD = "冲调方法"
ROLE = ("当前品牌饮品的调制与冲泡", "把购得的茶叶或原液做成一杯成品饮料的操作方法",
        "饮用前的准备、用料及调配或浸泡步骤")
OTHER_DETAIL = re.compile(
    r"多少|几倍|多久|多长|几度|\d|物流|配送|快递|下单|订单|运费|付款|退[款货]|售后|"
    r"漏|破损|碎|过敏|睡|保存|存放|冷藏|保质|过期|价格|配料|成分|甜|咖啡因|生产日期|清洗"
)


def suggest_method(lane, row, prompt):
    question = prompt["question"]
    guide = guide_for(row)
    if not guide or OTHER_DETAIL.search(question):
        return None
    method = general_method(guide)
    fields = {**row["fields"], FIELD: {"value": method}}
    evidence = {**row, "fields": fields, "roles": {**row.get("roles", {}), FIELD: ROLE}}
    ranked = lane.suggest([evidence], prompt, acceptance=(-2.0, 3.0))
    if ranked["mode"] == "model" and ranked["fields"][0] == FIELD:
        return dict(mode="model", qualification=method, brand_reference=True, preparation_basis="model")
    return None
