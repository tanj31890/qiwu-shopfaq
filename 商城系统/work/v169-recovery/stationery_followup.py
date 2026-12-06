"""Carry one verified count across an explicit change of purchase quantity."""

import re
from unicodedata import normalize

from bundle_consult import NUMBER, number


BOOK = {"纸张数量", "页数", "图案数量"}
LEADS = {"每份铅芯数", "每管铅芯数"}
FIELDS = BOOK | LEADS | {"颜色数量", "每份笔支数", "每份画棒数量", "每份管数", "每份橡皮数"}
CHANGE = re.compile(rf"(?:那么|那|如果|假如)?(?:我)?(?:只|就)?(?:改成|换成|改为|改买|换买|要是买|要买|买|选|拿|要)?"
                    rf"({NUMBER})\s*(包|盒|套|份|管|本|册)(?:带回去|拿回去|回家|回去|带走)?(?:用|分|留着用)?(?:的话)?(?:又)?(?:呢|怎么算|有多少|一共多少)?[?？。！!]*")


def pending_count(result, row, question):
    fields = result.get("recommendation", {}).get("fields", [])
    if (result.get("brand_reference") and len(fields) == 1 and fields[0] in FIELDS
            and not any(x in result.get("qualification", "") for x in ("未注明", "请确认", "待核"))):
        return {"sku": row["id"], "question": question, "field": fields[0]}
    return None


def next_count(row, question, last_question, previous):
    match = CHANGE.fullmatch(normalize("NFKC", question).strip())
    if not match:
        return None
    clarify = dict(mode="clarify", message="想按这个数量核对哪一项？请把购买数量和要算的内容一起告诉我。")
    if (not isinstance(previous, dict) or previous.get("sku") != row["id"] or not last_question
            or previous.get("question") != last_question):
        return clarify
    field = previous.get("field")
    known = row.get("art_evidence", ()) + row.get("writing_evidence", ())
    if not isinstance(field, str) or field not in FIELDS or field not in known:
        return clarify
    count, unit = number(match[1]), match[2]
    if count is None or count < 1:
        return dict(mode="clarify", message="请说明要核对的正整数份数。")
    if field in LEADS:
        if unit in ("本", "册"):
            return clarify
        field = "每管铅芯数" if unit == "管" else "每份铅芯数"
    elif unit == "管" or (unit in ("本", "册") and field not in BOOK) or (field in BOOK and unit not in ("本", "册", "份")):
        return clarify
    if field not in known:
        return clarify
    value = row["fields"][field]["value"]
    measured = re.match(r"(\d+)\s*([色张页幅支枝根块管])", value)
    if not measured:
        return clarify
    each, measure = measured.groups()
    total = count * int(each)
    if field == "颜色数量":
        text = f"同款 {count} {unit}的配色相同，仍是 {each} 色。"
    elif field == "图案数量":
        text = f"每本 {each} 幅，{count} {unit}共有 {total} 幅可涂。同款图案重复，仍是 {each} 种。"
    else:
        text = f"{field}：{value}。按 {count} {unit}计算，共 {total} {measure}。"
    return dict(mode="history", recommendation={"basis": "history", "fields": [field]},
                qualification=text, brand_reference=True)
