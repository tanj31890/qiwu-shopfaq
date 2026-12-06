"""Resolve writing-supply questions against the selected product's brand sheet."""

import json
import re
from pathlib import Path
from unicodedata import normalize

from bundle_consult import NUMBER, UNCERTAIN, number


MEANINGS = {
    "笔尖规格": "笔尖粗细、中字或细字，出厂笔芯几毫米",
    "原装替芯型号": "出厂装的是哪一支笔芯，原装替芯的具体型号",
    "适配替芯型号": "写完了换哪种笔芯，具体型号",
    "适配范围": "替换配件的兼容类型、可安装的笔或适用的系列",
    "墨水颜色": "写出来的墨水是什么颜色",
    "铅芯直径": "活动铅笔装几毫米粗的铅芯，替芯本身的横截面有多宽，铅芯的标称粗细",
    "铅芯颜色": "铅芯写出来的颜色",
    "每管铅芯数": "拆开单独一管，里面有多少根铅芯",
    "每份管数": "一个销售包装里面有几管",
    "每份铅芯数": "一包各管合计的铅芯根数",
    "每份橡皮数": "每个销售包装有几块替换橡皮",
    "每份笔支数": "整盒或一包一共有几支完整的笔",
}
WIDTH = re.compile(r"多粗|粗细|直径|粗度|几毫米|多少毫米|多细|笔尖规格|笔芯规格|铅芯规格|横截面.{0,6}多宽|[0-9.]+\s*(?:mm|毫米)", re.I)
REFILL = re.compile(r"替芯|替换芯|替换笔芯|换.{0,7}(?:笔芯|墨芯)|(?:笔芯|墨芯).{0,7}(?:型号|换|匹配)|(?:原装|原配|出厂).{0,7}(?:型号|什么芯|那[个根支款]|同[款型])|换[成回].{0,5}(?:原装|出厂|原配)")
COMPATIBLE = re.compile(r"适配|适合|适用|兼容|通用|能装|能用|可以[装用]|能换|(?:别的|其他|其它|哪[个些种]).{0,6}(?:系列|型号)|(?:换|配)哪")
COLOR = re.compile(r"墨色|铅芯颜色|墨水颜色|什么色|什么颜色|哪种颜色|哪[个种]色|写出来.{0,4}颜色")
PER_TUBE = re.compile(r"(?:一|每|单)[小支]?管|每支管")
PACKS = re.compile(rf"({NUMBER})\s*整?(?:包|盒|套|份|件)")
TUBES = re.compile(rf"({NUMBER})\s*管")
COUNT = re.compile(r"(?:几|多少)[支枝根块个管]|数量|根数|支数|总数|多少(?:根)?铅芯")
TOTAL = re.compile(r"共|合计|总计|(?:加|算|数)(?:在一起|起来)|到手|一共")
PER_PACK = re.compile(r"(?:每|单)(?:一)?[盒包套份]")
OUTSIDE = re.compile(r"退款|退货|发票|包邮|运费|保修|发货|到货时间|库存|多少钱|铅笔长度|笔杆直径|笔身直径")
SPECIFIC_OTHER = re.compile(r"其他|其它|别[的家]|任[意何]|所有|通用|也能装|也能用")
PACK_TOTAL = {"每份铅芯数", "每份管数", "每份橡皮数", "每份笔支数"}


def with_writing_evidence(records):
    specs = json.loads(Path(__file__).with_name("writing-supply-specs.json").read_bytes())
    enriched = []
    for row in records:
        spec = specs.get(row.get("store", {}).get("source_url"))
        if not spec:
            enriched.append(row)
            continue
        fields, roles = dict(row["fields"]), dict(row.get("roles", {}))
        if "设计细节" in fields:
            roles.setdefault("设计细节", ("商品结构", "笔杆外形、部件或按动机构", "品牌公开说明的设计特点"))
        if "笔芯或笔尖规格" in fields:
            roles.setdefault("笔芯或笔尖规格", ("目录规格", "笔尖或铅芯的标称粗细", "原商品目录中的尺寸标注"))
        for field, value in spec.items():
            fields[field] = {"value": value, "unit": "code"}
            roles[field] = (field, MEANINGS[field], f"品牌对当前款的资料：{value}")
        enriched.append({**row, "fields": fields, "roles": roles,
                         "writing_evidence": tuple(spec), "retail_field_ranking": True})
    return tuple(enriched)


def matching_fields(question, available):
    targets = [field for field in available if field in question]
    if ("每管铅芯数" in available and re.search(r"管", question)
            and re.search(r"包|盒|套", question) and re.search(r"还是|或是|分别|各有", question)):
        targets.extend(("每管铅芯数", "每份铅芯数"))
    if WIDTH.search(question):
        targets.extend(x for x in ("笔尖规格", "铅芯直径") if x in available)
    if REFILL.search(question):
        targets.extend(x for x in ("原装替芯型号", "适配替芯型号") if x in available)
    if COMPATIBLE.search(question):
        targets.extend(x for x in ("适配范围", "适配替芯型号") if x in available)
    if COLOR.search(question):
        targets.extend(x for x in ("墨水颜色", "铅芯颜色") if x in available)
    if COUNT.search(question):
        patterns = {
            "每份管数": r"几管|多少管|(?<![0-9一二三四五六七八九十两])管数(?!在)",
            "每份橡皮数": r"几[块个]|多少[块个]|橡皮数",
            "每份笔支数": r"几[支枝]|多少[支枝]|笔支数",
        }
        for field, pattern in patterns.items():
            if field in available and re.search(pattern, question):
                targets.append(field)
        if "每管铅芯数" in available and (re.search(r"根|铅芯数", question)
                or PER_TUBE.search(question) and re.search(r"支数|多少支|几支",question)):
            tube_count = PER_TUBE.search(question) or TUBES.search(question)
            pack_total = PACKS.search(question) and TOTAL.search(question) and not re.search(r"每管.{0,8}(?:多少|几)根", question)
            field = "每管铅芯数" if tube_count and not pack_total else "每份铅芯数"
            targets.append(field)
    return list(dict.fromkeys(targets))


def calculated_total(question, field, value, quantity):
    if field == "每管铅芯数":
        units = TUBES.findall(question)
        if len(units) > 1 or UNCERTAIN.search(question.replace("管", "份")):
            return "请确认要合计的管数。"
        multiplier = number(units[0]) if units else 1
        label = "管"
    elif field in PACK_TOTAL and not PER_PACK.search(question):
        units = PACKS.findall(question)
        if len(units) > 1 or UNCERTAIN.search(question.replace("包", "份")):
            return "请确认要合计的份数。"
        multiplier = number(units[0]) if units else quantity if TOTAL.search(question) else 1
        label = "份"
    else:
        return ""
    if multiplier is None:
        return f"请确认要合计的{label}数。" if units else ""
    if multiplier < 1:
        return "请确认要合计的数量。"
    if multiplier == 1:
        return ""
    count, unit = value.split(maxsplit=1)
    return f"按 {multiplier} {label}计算，共 {multiplier * int(count)} {unit}。"


def advise(lane, rows, prompt, quantity):
    if len(rows) != 1 or not rows[0].get("writing_evidence"):
        return None
    q = normalize("NFKC", prompt["question"])
    if OUTSIDE.search(q):
        return None
    row = rows[0]
    fields = matching_fields(q, row["writing_evidence"])
    if not fields:
        return None
    sections = []
    for field in fields:
        value = row["fields"][field]["value"]
        sections.append(f"{field}：{value}。")
        total = calculated_total(q, field, value, quantity)
        if total:
            sections.append(total)
    if "适配范围" in fields and ("每份橡皮数" in row["writing_evidence"] or SPECIFIC_OTHER.search(q)):
        sections.append("其他型号的兼容性尚待核实，请对照笔身的系列和型号。")
    if "铅芯直径" in fields and COMPATIBLE.search(q):
        sections.append("其他直径的铅芯是否适用，品牌资料未注明。")
    basis = "matched"
    if len(fields) == 1:
        # The imported catalogue and the brand sheet use two names for the same gauge.
        # Keep both available to proof lookups, but rank only the specific name.
        choices = {k: v for k, v in row["fields"].items() if k != "笔芯或笔尖规格"}
        ranked = lane.suggest(({**row, "fields": choices},), prompt, history=(), acceptance=(-5.0, 1.5))
        if ranked.get("mode") == "model" and ranked["fields"][:1] == fields:
            basis = "model"
    return dict(mode="directory", recommendation={"basis": basis, "fields": fields},
                qualification="".join(sections), brand_reference=True)
