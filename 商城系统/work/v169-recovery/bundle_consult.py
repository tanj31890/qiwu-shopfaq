"""Calculate order contents from the same component list as the storefront."""

import json
import re
from functools import lru_cache
from pathlib import Path
from unicodedata import normalize

DIGITS = dict(zip("零一二三四五六七八九两", (0,1,2,3,4,5,6,7,8,9,2)))
NUMBER = r"[\d零一二两三四五六七八九十百千]+"
PACKS = re.compile(rf"({NUMBER})\s*(?:份|套|组|盒|件(?!套))")
COUNT = re.compile(r"一共|总共|合计|总数|加起来|总计|各有|(?:各|分别)(?:会有|有|是)?(?:多少|几)|总件数|到手|收到|几(?:个|件|只|对)|多少(?:个|件|只|对)")
CURRENT = re.compile(r"(?:我选|已选|当前|页面|所选|选的|选了).{0,6}(?:份数|数量)|按(?:现在|这个数量)")
PER_PACK = re.compile(r"每(?:一)?[份套组盒]|单[份套]|一份里面|[\d一二两三四五六七八九十]+件套")
OTHER = re.compile(r"多少钱|几元|价格|库存|到货|几天|快递|邮费|能装|能放|装得下|塞得下|容量|多大|尺寸|重量|多重|折扣|优惠|包邮|另一款|其他款|别的款|怎么|如何|退货|换货|发票|材质|配色")
UNCERTAIN = re.compile(rf"(?:[-负点./～~至到或、]|百分之)\s*{NUMBER}\s*(?:份|套|组|盒|件)|半\s*(?:份|套|组|盒|件)|(?:若干|[两三四五六七八九][三四五六七八九]|[\d零一二两三四五六七八九十]+[多几])\s*(?:份|套|组|盒)")


@lru_cache(maxsize=1)
def contents():
    return json.loads(Path(__file__).with_name("travel-bundle-contents.json").read_bytes())


def number(text):
    if text.isdecimal():
        return int(text)
    if text in DIGITS:
        return DIGITS[text]
    if re.fullmatch("[一二两三四五六七八九]?十[一二三四五六七八九]?",text):
        tens, units = text.split("十")
        return 10 * DIGITS.get(tens, 1) + DIGITS.get(units, 0)
    return None


def bundle_reply(rows, question, selected_quantity, previous=""):
    if len(rows) != 1 or selected_quantity is None or not rows[0].get("travel_evidence"):
        return None
    parts = contents().get(rows[0].get("store", {}).get("source_url"))
    question = normalize("NFKC", question)
    if not parts or OTHER.search(question):
        return None
    if re.search(r"(?:装|放|塞)(?:下|了|得下)?(?:多少|几)[条件双].{0,5}(?:衣|裤|鞋|衫|袜|裙)", question):
        return dict(mode="clarify", message="能装下多少取决于物品大小和折叠方式，包装清单只列随附物品。")
    quantity_scope = question
    if not re.search("或者|还是|或是|也可能",question):
        # The final explicit scenario supersedes a statement about a quantity already selected.
        quantity_scope = re.split(r"(?:，|,|；|;)\s*(?:假如|要是|如果|假设)",question)[-1]
        if re.search(r"各(?:买|要)?\s*"+NUMBER+r"套",quantity_scope):
            quantity_scope = re.sub(r"^.*?[，,](?=\s*"+NUMBER+r"(?:份|套|组)(?:加起来|一共|总共))","",quantity_scope)
    numbers = PACKS.findall(quantity_scope)
    followup = numbers and COUNT.search(previous) and not OTHER.search(previous)
    if not (COUNT.search(question) or followup):
        return None
    totals = re.search(r"一共|总共|合计|加起来|总计|总件数", question)
    per_pack = rows[0]["fields"]["内含物品"]["value"].rstrip("。")
    unit_question = PER_PACK.search(question)
    both = bool(unit_question and totals and ("每" in question or "单份" in question))
    if unit_question and not both and (not numbers or not totals):
        return dict(mode="directory", recommendation={"basis":"matched","fields":["内含物品"]},
                    qualification=f"每份内含：{per_pack}。", brand_reference=True)
    if not numbers and not CURRENT.search(question) and (not totals or selected_quantity == 1):
        return None
    if len(numbers) > 1 or UNCERTAIN.search(question):
        return dict(mode="clarify", message="请给出一个确定的购买份数，我可以按每份清单计算合计。")
    quantity = number(numbers[0]) if numbers else selected_quantity
    if quantity is None or quantity < 1:
        return dict(mode="clarify", message="请用正整数填写要计算的购买份数。")
    summary = []
    for part in parts:
        total = part["count"] * quantity
        item = f'{total} {part["unit"]}{part["name"]}'
        if part["unit"] == "只" and "耳塞" in part["name"] and total % 2 == 0:
            item += f"（{total // 2} 对）"
        if sizes := part.get("sizes"):
            each, remainder = divmod(part["count"],len(sizes))
            if not remainder:
                item += f'（{"、".join(sizes)}各 {each * quantity} {part["unit"]}）'
        summary.append(item)
    basis = "按问题中的" if numbers else "按当前所选的"
    return dict(mode="directory", recommendation={"basis":"matched","fields":["内含物品"]},
                qualification=(f"每份内含：{per_pack}。" if both else "") + f'{basis} {quantity} 份计算，合计 ' + "、".join(summary) + "。",
                brand_reference=True)
