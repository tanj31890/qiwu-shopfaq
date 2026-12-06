"""Read quantities expressed as purchases of the selected offer, in integer units."""

import re
from decimal import Decimal
from unicodedata import normalize

from bundle_consult import NUMBER, number


UNITS = r"件|份|盒|包|袋|套|组|个|本|瓶|台|双|只"
QUANTITY = re.compile(rf"(?<![零一二两三四五六七八九十百千\d.负第每半])({NUMBER})\s*({UNITS})(?!装|套|组)")
CHANGE = re.compile(rf"(?:那么|那|如果|假如)?(?:我)?(?:要是)?(?:改成|改为|改买|换成|换买|要买|买|拿|选|要)?"
                    rf"\s*({NUMBER})\s*({UNITS})(?:的话)?(?:呢|又要多少|一共多少|总共多少)?[?？。!！]*")
UNCERTAIN = re.compile(rf"(?:[负\-~～至或到点./、]|百分之)\s*{NUMBER}\s*(?:{UNITS})|半\s*(?:{UNITS})|"
                       rf"(?:两三|三四|四五|五六|六七|七八|八九|几|多)\s*(?:{UNITS})")
EXPLICIT_COST = re.compile(rf"{NUMBER}\s*(?:{UNITS})(?:商品)?"
                           r"(?:合计|一共|总共|加起来|总价|小计|要|得|花|是|算下来)*多少[?？呢呀啊。!！]*$")
PRICE_CHECK = re.compile(
    rf"(?:请问|想确认一下|我想确认一下)?\s*(?:这款|这件商品|这个商品|这个|这)?"
    rf"(?:买|拿)?\s*(?P<units>(?:每|{NUMBER})\s*(?:{UNITS}))?\s*"
    r"(?:一共|总共|合计)?(?:卖|要|是|才|只要)?\s*(?:人民币|[¥￥])?\s*"
    r"(?P<amount>\d+(?:\.\d{1,2})?|[零一二两三四五六七八九十百千]+)\s*(?:元钱?|块钱?)"
    r"\s*[,，]?\s*(?:吗|吧|对吗|是吗|对吧|对不对|是不是)[?？!！。]*"
)
SHIPPING_COST = re.compile(r"(?:运费|邮费|配送费|快递费|快递)(?:是|要|收|大概|需要|得|花|有|用|算|一共)*多少钱")
BUY = re.compile(r"买|订|下单|拿|拍|选")
NEGATED = re.compile(r"(?:不|没|别|不用)(?:想|要|用|打算)?(?:买|订|下单|拿|拍|选)")
TOTAL_ASK = re.compile(r"^(?:那|那么)?(?:一共|合计|加起来|总共|总计|总价|总额|算下来|加总)(?:的?商品)?(?:需要|要|是|需|得)?(?:付|花|支付)?多少(?:元|块钱?|钱)?(?:呢|啊|呀)?$")
ENOUGH = re.compile(r"^(?:那|那么)?(?:货|现货|库存|数量)?(?:够不够|够吗|足够吗|够不够买|是否够)(?:呢|呀|啊)?$")
QUANTITY_QUERIES = {
    "price": "买{count}{unit}一共多少钱？",
    "stock": "买{count}{unit}还有库存吗？",
    "tea_bags": "{count}{unit}一共有多少个茶包？",
    "bundle": "{count}{unit}一共包含多少物品？",
    "art_pencils": "{count}{unit}一共有多少支笔？",
    "art_crayons": "{count}{unit}一共有多少根画棒？",
    "art_sheets": "{count}{unit}一共有多少张画纸？",
    "art_pages": "{count}{unit}一共有多少页？",
}
CONTENT_UNITS = {"tea_bags": {"盒"}, "bundle": {"份","套","组","盒"},
                 "art_pencils": {"盒","套"}, "art_crayons": {"盒","套"},
                 "art_sheets": {"本","盒"}, "art_pages": {"本","盒"}}
SUPPORTED_UNITS = set(UNITS.split("|"))


def purchase_count(clause):
    """Read a purchase preamble that ends with a single count."""
    if NEGATED.search(clause) or UNCERTAIN.search(clause):
        return None
    matches=list(QUANTITY.finditer(clause))
    if len(matches)!=1:
        return None
    item=matches[0]
    if re.search(r"(?:买|拿|拍|订|下单|要|选|来)\s*$",clause[:item.start()]) and re.fullmatch(r"(?:的话|吧)?",clause[item.end():]):
        return number(item[1])
    return None


def quantity_scope(clauses, index):
    """Look back across a bare availability question to an explicit purchase count."""
    if index and ENOUGH.fullmatch(clauses[index-1]):
        index -= 1
    return purchase_count(clauses[index-1]) if index else None


def contextual_stock_count(question):
    clauses = [part.strip() for part in re.split(r"[，,。；;？！?]",normalize("NFKC",question)) if part.strip()]
    for i,clause in enumerate(clauses):
        if ENOUGH.fullmatch(clause) and (count:=quantity_scope(clauses,i)):
            return count
        if enough:=re.search(r"(?:货|现货|库存|数量)?(?:够不够|够吗|足够吗|是否够)(?:呢|呀|啊)?$",clause):
            if count:=quantity_scope([clause[:enough.start()]],1):
                return count
    return None


def confirm_price(question, facts):
    match = PRICE_CHECK.fullmatch(normalize("NFKC", question).strip())
    if not match or facts.get("unit_price_cents") is None:
        return None
    units = match["units"] or ""
    cents = facts["unit_price_cents"] if not units or units.startswith("每") else facts.get("subtotal_cents")
    if cents is None:
        return None
    amount = match["amount"]
    yuan = Decimal(amount) if amount[0].isdecimal() else number(amount)
    if yuan is None:
        return None
    prefix = "对，" if yuan * 100 == cents else "按当前标价，"
    scope = units or "一份"
    return f"{prefix}{scope}是 {cents // 100}.{cents % 100:02d} 元。"


def price_clauses(question, get_topics):
    clauses = [part.strip() for part in re.split(r"[，,。；;？！?]", question) if part.strip()]
    parts = []
    for i, part in enumerate(clauses):
        topics = get_topics(part)
        if not topics:
            continue
        if i and "price" in topics and not get_topics(clauses[i-1]):
            previous = clauses[i-1]
            if (CHANGE.fullmatch(previous) or (BUY.search(previous) and QUANTITY.search(previous))) and not NEGATED.search(previous):
                part = previous + "，" + part
        parts.append(part)
    return parts


def explicit_quantity(question, price_topics):
    text = normalize("NFKC", question)
    clauses = [part for part in re.split(r"[，,。；;？！?]", text) if part]
    priced = [part for part in clauses if "price" in price_topics(part)]
    if len(clauses) > 1 and not PRICE_CHECK.fullmatch(text.strip()):
        # A number in a stock or shipping question does not set the price quantity.
        if len(priced)==2 and len(priced)==len(clauses):
            counts=[explicit_quantity(part,price_topics) for part in priced]
            if all(counts) and 1 in counts:
                return max(counts)
        if len(priced) != 1:
            return None
        if TOTAL_ASK.fullmatch(priced[0].strip()) and (count:=quantity_scope(clauses,clauses.index(priced[0]))):
            return count
        text = priced[0]
        related = [part for part in price_clauses(question, price_topics) if "price" in price_topics(part)]
        if len(related) == 1:
            text = normalize("NFKC", related[0])
    matches = [match for match in QUANTITY.finditer(text) if not re.search(
        r"(?:内含|包含|含有|每[份包装盒袋套](?:里面|有|含)?)\s*$", text[:match.start()])]
    if len(matches) != 1 or UNCERTAIN.search(text):
        return None
    count = number(matches[0][1])
    return count if count and count > 0 else None


def inherited_topic(question, previous, history, sku):
    if (not isinstance(previous, dict) or previous.get("sku") != sku or not history
            or previous.get("question") != history[-1] or previous.get("topic") not in ("price", "stock")):
        return None
    return previous["topic"] if CHANGE.fullmatch(normalize("NFKC", question).strip()) else None


def mixed_quantity_memo(sku, original, purchase_question, topics, buying, parts):
    purchase = [topic for topic,key in (("price","unit_price_cents"),("stock","stock"))
                if topic in topics and buying.get(key) is not None]
    if not purchase or not (parts or len(purchase)>1):
        return None
    content = {part["quantity_topic"] for part in parts if part.get("quantity_topic") in CONTENT_UNITS}
    units = {match[2] for match in QUANTITY.finditer(purchase_question)} | {"件","份"}
    for topic in content:
        units.update(CONTENT_UNITS[topic])
    return dict(sku=sku,question=original,topics=[*purchase,*sorted(content)],units=sorted(units))


def mixed_quantity_request(question, memo, history, sku):
    """Resolve a count revision against the immediately preceding scoped response."""
    match=CHANGE.fullmatch(normalize("NFKC",question).strip())
    if not match or type(memo) is not dict or not history or memo.get("sku")!=sku or memo.get("question")!=history[-1]:
        return None
    topics=memo.get("topics")
    units=memo.get("units")
    if (type(topics) is not list or not 1<=len(topics)<=len(QUANTITY_QUERIES)
            or any(type(topic) is not str or topic not in QUANTITY_QUERIES for topic in topics)
            or type(units) is not list or not 1<=len(units)<=len(SUPPORTED_UNITS)
            or any(type(unit) is not str or unit not in SUPPORTED_UNITS for unit in units)):
        return None
    numeral,unit=match.groups()
    size=number(numeral)
    if size is None or not 1<=size<=999 or UNCERTAIN.search(match[0]):
        return [], "请给出一个确定的购买数量，我再按该数量核对。"
    if unit not in units:
        return [], "请确认是按当前规格的整份数量核对。"
    choices=[]
    for topic in dict.fromkeys(topics):
        use_unit=unit if topic not in CONTENT_UNITS or unit in CONTENT_UNITS[topic] else "份"
        choices.append((topic,QUANTITY_QUERIES[topic].format(count=numeral,unit=use_unit)))
    return choices, "请选要按新数量核对的内容。"


def stock_quantity(question, get_topics):
    question=normalize("NFKC",question).strip()
    if count:=contextual_stock_count(question):
        return count
    if CHANGE.fullmatch(question):
        return explicit_quantity(question,get_topics)
    clauses = [part.strip() for part in re.split(r"[，,。；;？！?]",question) if part.strip()]
    stock_indices = [i for i, part in enumerate(clauses) if "stock" in get_topics(part)]
    if len(stock_indices)!=1:
        return None
    i=stock_indices[0]
    clause=clauses[i]
    if re.fullmatch(r"(?:还)?(?:有没有|有|是否有)(?:库存|货|现货|可售)?(?:呢|啊|吗)?",clause):
        if count:=quantity_scope(clauses,i):
            return count
    if not NEGATED.search(clause) and re.search(
            rf"(?:买|要|拿|订|拍)\s*{NUMBER}\s*(?:{UNITS}).{{0,3}}(?:库存|够|有货)|"
            rf"(?:库存|现货).{{0,5}}(?:够不够|够买|够订).{{0,2}}{NUMBER}\s*(?:{UNITS})|"
            rf"{NUMBER}\s*(?:{UNITS})(?:还)?(?:有没有|有|是否有)(?:库存|货|现货)",clause):
        return explicit_quantity(clause,get_topics)
    return None


SELECTED_TOTAL = re.compile(r"(?:按|根据|我|现在|当前|已经|刚才|页面|所).{0,9}(?:选(?:中|好|的|择)?|勾选).{0,6}(?:数量|件数|份数)")


def quote_quantity(question, get_topics, selected):
    normalized = normalize("NFKC", question)
    count = explicit_quantity(normalized, get_topics)
    if count is not None:
        return count, False
    uncertain = UNCERTAIN.search(normalized) or len(QUANTITY.findall(normalized)) > 1
    if uncertain:
        return None, True
    if selected and SELECTED_TOTAL.search(normalized):
        return selected, False
    return None, False
