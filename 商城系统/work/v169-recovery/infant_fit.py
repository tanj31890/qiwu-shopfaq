"""Brand size information scoped to the selected infant garment or shoe."""

import re
from decimal import Decimal
from unicodedata import normalize

from mat_guidance import LENGTH, NUMBER, length_text, millimetres


BOOTIES = {
    "https://www.tenlittle.com/products/everyday-baby-booties",
    "https://www.tenlittle.com/products/sherpa-baby-booties",
}
GOWN = "https://mushie.com/products/ribbed-knotted-baby-gown"
CLOTHES = {GOWN, "https://mushie.com/products/two-piece-set", "https://mushie.com/products/zipper-pajama"}
SANDALS = "https://www.tenlittle.com/products/splash-sandals"
RAIN = "https://www.tenlittle.com/products/rain-boots"
# Metric foot lengths from the Baby Booties table in both brand Fit Finder charts.
BOOTIE_LENGTHS = ((0, 3, 84), (3, 6, 93), (6, 12, 106), (12, 18, 119))
# The sandals page opens the brand's v2 table and lists only these whole sizes.
SANDAL_LENGTHS = (
    ("3", 106), ("4", 114), ("5", 122), ("6", 131), ("7", 139), ("8", 148),
    ("9", 156), ("10", 165), ("11", 173), ("12", 181), ("13", 190), ("1Y", 199), ("2Y", 207),
)
CLOTHING_MONTHS = ((0, 3), (3, 6), (6, 9))
AGE = re.compile(rf"(?<![\d一二两三四五六七八九十.])({NUMBER})\s*(个半月|个?月龄|个月|周岁|岁半|岁)")
SHOE_FIT = re.compile(r"脚长|足长|脚宽|脚背|脚量|量(?:了|过|出来)?.{0,3}脚|脚.{0,8}(?:厘米|公分|毫米|cm|mm)|鞋内长|鞋长|鞋底.{0,4}(?:多长|长度)|大半码|大一码|偏(?:大|小|窄)|合脚|合适|尺码|(?:选|买|穿).{0,5}(?:哪.{0,2}(?:码|号|档)|几(?:码|号)|多大)|(?:能|可以|适合).{0,3}穿", re.I)
WEAR_FIT = re.compile(r"(?:选|买|穿).{0,5}(?:哪.{0,2}(?:码|号|档)|几(?:码|号)|多大)|够穿|能穿|可以穿|穿得[下了]|适合.{0,7}(?:穿|多大|月龄)|多大.{0,5}(?:宝宝|孩子|合适)|适用年龄|什么月龄|月龄|尺码|偏[大小]|衣长|身高|体重|公斤|千克|斤|码数")
FOOT_BEFORE = re.compile(r"(?:脚长|足长|脚(?:量出来|量了|已经|是|有|大概)?|量(?:出|了)?脚(?:长)?)[\s,:：是有为约大概差不多不到超过和都约才就]*$")
FOOT_AFTER = re.compile(r"^[\s的左右]*(?:脚长|足长|的脚)")
SHOE_PART = re.compile(r"鞋内长|鞋垫(?:长|的长度)|鞋长|鞋底.{0,4}(?:多长|长度)|盒.{0,7}(?:多长|尺寸|长宽)")
UNSURE = re.compile(r"约|大概|差不多|左右|不到|超过|不足|至少|至多|以上|以下|多一点|出头|还是|或者|不确定|不是|(?:\d|[一二两三四五六七八九十])\s*(?:到|至|[-~/、]|或)\s*(?:\d|[一二两三四五六七八九十])")
DIFFERENT = re.compile(r"另一款|其他款|别的款|另一个链接|(?:不是|不问)这(?:款|件|双)")
MEASURE = "让脚跟贴着纸上基准线，量到最长脚趾，两只脚量完取较长的实测值。"


def age_in_months(question):
    hits = list(AGE.finditer(question))
    if not hits and re.search(r"刚出生|新生儿", question):
        return Decimal(0)
    if len(hits) != 1 or UNSURE.search(question):
        return None
    match = hits[0]
    # Reuse the same decimal/CJK number parsing as product measurements.
    value = millimetres(LENGTH.fullmatch(match[1] + "毫米"))
    if "岁" in match[2]:
        return value * 12 + (6 if match[2] == "岁半" else 0)
    return value + (Decimal("0.5") if match[2] == "个半月" else 0)


def reply(message, fields, axis, size=None):
    result = dict(mode="clarify", message=message, brand_reference=True)
    if axis in fields:
        result = dict(mode="directory", qualification=message, brand_reference=True,
                      recommendation={"basis": "matched", "fields": [axis]})
    if size is not None:
        result["fit_size"] = {"axis": axis, "value": size}
    return result


def foot_length(text):
    lengths = [m for m in LENGTH.finditer(text)
               if FOOT_BEFORE.search(text[:m.start()]) or FOOT_AFTER.search(text[m.end():])]
    return millimetres(lengths[0]) if len(lengths) == 1 and not UNSURE.search(text) else None


def bootie_reply(foot, fields):
    chart = "品牌脚长表为 0–3 月龄 8.4、3–6 月龄 9.3、6–12 月龄 10.6、12–18 月龄 11.9 厘米。"
    if foot is None or foot <= 0:
        return reply(chart + "请按脚长选，月龄可作初筛。" + MEASURE, fields, "尺码")
    if foot > BOOTIE_LENGTHS[-1][2]:
        return reply(f"实测脚长 {length_text(foot / 10)} 厘米，超过本款最大月龄档对应的 11.9 厘米。可以查看其他款的脚长表。", fields, "尺码")
    start, end, _ = next(row for row in BOOTIE_LENGTHS if row[2] >= foot)
    note = f"实测脚长 {length_text(foot / 10)} 厘米，按品牌脚长表可先核对 {start}–{end} 月龄档。尺码表已考虑脚趾空间。"
    return reply(note, fields, "尺码", f"{start}-{end} Months")


def sandal_reply(foot, fields):
    note = "这款凉鞋只提供整码。品牌建议脚长落在两码之间时选较大的整码。"
    if foot is None or foot <= 0:
        return reply(note + MEASURE, fields, "尺码")
    size = next((size for size, length in SANDAL_LENGTHS if length >= foot), None)
    if size is None:
        return reply(f"实测脚长 {length_text(foot / 10)} 厘米，超过本款最大整码 2Y 对应的 20.7 厘米。", fields, "尺码")
    return reply(f"实测脚长 {length_text(foot / 10)} 厘米，可先核对该品牌的 {size} 码。" + note, fields, "尺码", size)


def clothes_reply(source, text, fields):
    age = age_in_months(text)
    if source == GOWN:
        return reply("这款是按颜色销售的打结睡袍，品牌建议 0–3 月龄。"
                     + ("你提供的月龄超出品牌建议范围。" if age is not None and age > 3 else "")
                     + "品牌标注成衣约 20.32 × 73.66 厘米，可以和家里合身的同类衣物平铺比较。",
                     fields, None)
    if LENGTH.search(text) or re.search(r"身高|体重|衣长|腿长|胸围|腰围|公斤|千克|斤|\d\s*kg\b", text, re.I):
        return reply("品牌给出 0–3、3–6、6–9 月龄三个尺码，商品页未列出身高、体重或成衣尺寸对照。可以核对已有合身衣物的版型与尺码。", fields, "尺寸")
    if age is None:
        return reply("这款可选 0–3、3–6、6–9 月龄档。可以告诉我宝宝具体几个月，再核对对应规格。", fields, "尺寸")
    bands = [(start, end) for start, end in CLOTHING_MONTHS if start <= age <= end]
    if not bands:
        return reply(f"{length_text(age)} 个月超出本款最大 6–9 月龄档。请查看有更大尺码的款式。", fields, "尺寸")
    labels = "、".join(f"{start}–{end}" for start, end in bands)
    note = f"{length_text(age)} 个月对应标签上的 {labels} 月龄档。"
    if len(bands) != 1:
        return reply(note + "两个档在这个月龄交界。品牌未公布体型对照，可以结合现有衣物的合身程度选。", fields, "尺寸")
    start, end = bands[0]
    return reply(note + "月龄标签可作初筛，合身程度仍取决于宝宝体型。", fields, "尺寸", f"{start}-{end} 个月")


def consult(rows, question, previous=""):
    if len(rows) != 1:
        return None
    row = rows[0]
    source = row.get("store", {}).get("source_url", "")
    text = normalize("NFKC", question)
    if source not in BOOTIES | CLOTHES | {SANDALS, RAIN} or DIFFERENT.search(text):
        return None
    fields = row["fields"]
    if source in CLOTHES and (WEAR_FIT.search(text) or AGE.search(text) and re.search(r"穿|选|合适|这件", text)):
        return clothes_reply(source, text, fields)
    if source in BOOTIES | {SANDALS}:
        followup = re.fullmatch(rf"[\s我刚量了有]*(?:{NUMBER})\s*(?:毫米|公分|厘米|mm|cm)[呢吗？?。!！\s]*", text, re.I)
        if followup and re.search(r"脚长|脚量|量脚|脚多少", previous):
            text = "脚长" + text.strip(" 我刚量了有")
        if SHOE_FIT.search(text):
            if SHOE_PART.search(text) or re.search(r"脚宽|脚背", text):
                return reply("品牌尺码表列的是脚长，现有资料没有对应的鞋内长、脚宽或脚背数据。", fields, "尺码")
            foot = foot_length(text)
            result = sandal_reply(foot, fields) if source == SANDALS else bootie_reply(foot, fields)
            if followup and "fit_size" in result:
                result["fit_size"]["question"] = f"脚长 {length_text(foot / 10)} 厘米，应该选哪个尺码？"
            return result
    if source == RAIN and SHOE_FIT.search(text):
        return reply("这款雨靴有品牌码可选，现有资料尚未核实本款对应的脚长和鞋内长。请从品牌商品页核对所选尺码。" + MEASURE, fields, "尺码")
    return None
