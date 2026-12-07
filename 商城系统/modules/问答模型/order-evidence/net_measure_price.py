"""Reference prices based on documented contents of one selected retail offer."""

import re
from fractions import Fraction
from unicodedata import normalize


# Exact international avoirdupois pound (NIST Handbook 44, Appendix C).
POUND_GRAMS = Fraction(45359237, 100000)
HUNDRED = r"(?:100|一百|百)"
RATE = re.compile(rf"(?:每\s*|按\s*|折合\s*|折算(?:成)?\s*){HUNDRED}\s*(毫升|ml|克|g)(?![a-z])"
                  rf"|(?<![千零\d.]){HUNDRED}\s*(克|毫升|ml|g)(?:参考价|均价|单价|价)"
                  r"|(?<![千一零\d.])百\s*(克|毫升)多少钱", re.I)
MONEY = re.compile(r"钱|几元|几块|多少元|元[／/]|价格|单价|均价|参考价|百克价|百毫升价|划算|成本|要花多少")
NON_PRICE = re.compile(r"含糖|糖分|蛋白|脂肪|营养|热量|千焦|千卡|能量|钠|冲泡用|加多少水|用量|剂量|浓度|成分")
OTHER_BASIS = re.compile(r"运费|邮费|配送费|券后|折扣|优惠|满减|到手价|另一款|其他规格|其它规格|"
                         r"(?:这|那)两款|哪个更|哪款更|冲泡后|冲开后|泡好后|兑水后|稀释后|沥干|去皮|可食部|不含包装.*多重")


def field(offer, name):
    rows = offer.get("details", {}).get(name, ())
    if len(rows) != 1:
        return ""
    return str(rows[0]["value"]).strip()


def _contents(offer):
    category = offer.get("category")
    form = field(offer, "包装形式")
    subcategory = offer.get("product", "").split(" · ")[0]
    # These catalogue axes explicitly describe the contents of ONE retail bag/bottle.
    if category == "食品" and form == "独立零售袋":
        dimension, spec, family = "克", field(offer, "净含量"), f"food:{subcategory}"
        if offer.get("attributes", {}).get("净含量") != spec:
            return None
    elif category == "饮品" and form == "零售瓶":
        dimension, spec, family = "毫升", field(offer, "标示容量"), f"drink:{subcategory}"
        if offer.get("attributes", {}).get("标示容量") != spec:
            return None
    elif category == "冷藏饮品" and offer.get("condition") == "密封出厂瓶":
        dimension, spec, family = "毫升", field(offer, "单瓶净含量"), f"drink:{subcategory}"
    elif category == "冷冻主食" and offer.get("condition") == "原盒冻结":
        dimension, spec, family = "克", field(offer, "单盒净重"), f"food:{subcategory}"
    else:
        brand = field(offer, "品牌")
        spec = field(offer, "包装规格")
        if not spec or spec != offer.get("attributes", {}).get("包装规格"):
            return None
        shape = field(offer, "产品形态")
        if brand == "Stash Tea" and category == "饮品" and re.fullmatch(r"\d+(?:\.\d+)?\s*g loose", spec, re.I):
            family = "loose-tea"
            spec = spec.removesuffix(" loose")
        elif brand == "Rishi Tea & Botanicals" and shape == "散茶":
            family = "loose-tea"
        elif brand == "Rishi Tea & Botanicals" and category in ("抹茶", "冲调粉") and shape == "粉末":
            family = f"powder:{category}"
        elif brand == "Rishi Tea & Botanicals" and category == "普洱茶" and shape == "压制茶饼":
            family = "pressed-puerh"
        else:
            return None
        dimension = "克"
    if dimension == "克":
        matched = re.fullmatch(r"(\d+(?:\.\d+)?(?:/\d+)?)\s*(克|g|grams?|pounds?)", spec, re.I)
    else:
        matched = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(毫升|ml)", spec, re.I)
    if not matched:
        return None
    try:
        amount = Fraction(matched[1])
    except (ValueError, ZeroDivisionError):
        return None
    if amount <= 0:
        return None
    if matched[2].lower().startswith("pound"):
        amount *= POUND_GRAMS
    return family, dimension, amount


def compare_basis(offer):
    contents = _contents(offer)
    if not contents:
        return None
    family, dimension, amount = contents
    return family, "100" + dimension, amount.numerator, 100 * amount.denominator


def requested_units(question):
    text = normalize("NFKC", question).strip()
    result = set()
    for clause in re.split(r"[,，;；。？！?]", text):
        if not MONEY.search(clause) and not (re.search(r"摊下来(?:大概)?(?:要|得|花)多少", clause) and not NON_PRICE.search(clause)):
            continue
        for first, second, third in RATE.findall(clause):
            result.add("100毫升" if (first or second or third).lower() in ("毫升", "ml") else "100克")
    return result


def without_rate_label(question):
    """Keep the rate denominator from also being interpreted as a selected pack size."""
    if not requested_units(question):
        return question
    text = RATE.sub("参考均价", normalize("NFKC", question))
    # A rate and an explicit change of pack can occupy adjacent clauses.
    # Retain the requested variant when the shop extracts its price clause.
    return re.sub(r"((?:换(?:成|到|为|买)?|改(?:成|为|买)|切换)[^，,。；;？！?]{0,28})"
                  r"[,，]\s*(?=[^，,。；;？！?]*参考均价)", r"\1 ", text)


NUTRIENTS = {
    "糖含量": r"含糖|糖含量|糖分|糖有|多少[克毫]*糖",
    "能量": r"能量|热量|千焦|千卡|大卡|kcal|kJ",
    "蛋白质含量": r"蛋白质",
    "脂肪含量": r"脂肪",
}


def missing_nutrition(rows, question):
    """A numeric nutrient request requires values from the product's nutrition panel."""
    text = normalize("NFKC", question).strip()
    if (len(rows) != 1 or not RATE.search(text) or MONEY.search(text)
            or not re.search(r"多少|几(?:克|千焦|千卡|大卡)|含量是|数值", text)):
        return None
    topics = [name for name, pattern in NUTRIENTS.items() if re.search(pattern, text, re.I)]
    if not topics:
        return None
    fields = rows[0].get("fields", {})
    if any(re.search(r"营养成分表|营养标示|营养标签", key) or
           any(re.search(NUTRIENTS[name], key, re.I) for name in topics) for key in fields):
        return None
    return "当前商品资料未列明所问的" + "、".join(topics) + "数值，可核对包装上的营养成分表。"


def rounded_rate(price_cents, count, scale=1):
    """Round a rational amount of cents to the nearest cent, ties up."""
    return (2 * price_cents * scale + count) // (2 * count)


def price_reply(offer, question, price_cents):
    units = requested_units(question)
    if not units:
        return None
    if len(units) > 1 or OTHER_BASIS.search(question):
        return {"message": "参考价按当前规格的商品标价和包装净含量折算。请确认要核对的规格和计量单位。"}
    unit = next(iter(units))
    basis = compare_basis(offer)
    if not basis or basis[1] != unit:
        return {"message": f"当前规格缺少可用于折算每{unit}价格的净含量计量依据。"}
    if type(price_cents) is not int or price_cents < 0:
        return {"message": "当前规格暂无可核对的商品标价，暂时无法计算参考价。"}
    _, _, count, scale = basis
    amount = Fraction(100 * count, scale)
    # Round money only after computing the exact per-100 ratio.
    rate = rounded_rate(price_cents, count, scale)
    whole = f"{price_cents // 100}.{price_cents % 100:02d}"
    reference = f"{rate // 100}.{rate % 100:02d}"
    if amount.denominator == 1:
        contents = f"{int(amount)} {unit[3:]}"
    else:
        # A pound or quarter-pound is best identified by the brand's original pack label.
        label = field(offer, "包装规格")
        if "pound" in label.lower():
            contents = re.sub(r"\s*pounds?", " 磅", label, flags=re.I)
        else:
            contents = f"{float(amount):g} {unit[3:]}"
    return {"qualification": f"当前规格每份 {contents}，整份标价 {whole} 元。折合每{unit}约 {reference} 元，按整份结算。"}
