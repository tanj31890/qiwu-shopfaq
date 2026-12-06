"""Door clearance from the selected mat's published product dimensions."""

import re
from decimal import Decimal
from unicodedata import normalize


# Metric cm and imperial inches, transcribed independently from each brand page.
FISH = "https://kikkerland.com/products/fish-coir-doormat"
MAT_DIMENSIONS = {
    FISH: ("1.5", "0.5"),
    "https://kikkerland.com/products/croissant-bath-rug": ("0.5", "0.25"),
    "https://kikkerland.com/products/pickle-bath-rug": ("0.5", "0.25"),
    "https://brooklinen.com/products/tufted-cotton-bath-mat": None,
    "https://brooklinen.com/products/plush-bath-mat": None,
    "https://brooklinen.com/products/reversible-looped-bath-mat": None,
}
# Distinctive product names can explicitly point away from the open product.
MAT_NAMES = {
    "fish-coir-doormat": r"鱼形|鱼型|fish coir",
    "croissant-bath-rug": r"牛角包|可颂|croissant",
    "pickle-bath-rug": r"酸黄瓜|腌黄瓜|pickle",
    "tufted-cotton-bath-mat": r"簇绒|tufted cotton",
    "plush-bath-mat": r"plush bath mat",
    "reversible-looped-bath-mat": r"双面圈绒|双面毛圈|reversible looped",
}
DIGITS = "零一二三四五六七八九"
CN_INT = r"(?:[一二两三四五六七八九]?十[一二三四五六七八九]?|[零一二两三四五六七八九])"
NUMBER = rf"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+|{CN_INT}(?:点[零一二三四五六七八九]+)?|半)"
LENGTH = re.compile(rf"(?<![.\d零一二两三四五六七八九十百点/-])(?P<n>{NUMBER})(?:个)?\s*(?P<u>毫米|厘米|公分|英寸|mm|cm)(?P<half>半?)", re.I)
GAP = r"(?:门(?:底(?:下|部|边)?|下(?:面|方)?|扇下沿|板下沿)(?:离地(?:面)?|距地(?:面)?|到地(?:面)?)?(?:的)?(?:净空|间隙|缝隙|空隙|缝)?|门(?:扇|板)?(?:离地|距地)(?:面)?|门(?:的)?(?:缝隙|缝|净空)|离地(?:面)?(?:净高|间隙|净空)|净空)"
DOOR = re.compile(GAP + r"|(?:卡|挡|刮|蹭|顶|堵|碰)(?:住|到|着)?门|(?:开|关|推)(?:关|开|不了)?门|门(?:打|推)?不开|"
                  r"门(?:扇|板)?(?:往|向|朝)(?:里|内|外)(?:推|开|拉)|门[^，,。？！?]{0,8}(?:刮|蹭|卡|扫到|碰(?:到|着)?垫)")
THICKNESS = re.compile(r"厚度|多厚|薄厚|厚不厚|厚薄|厚吗|(?:几|多少)(?:毫米|厘米|公分)厚")
PART = re.compile(r"绒(?:毛|面)?(?:高度|高)|毛高|绒毛|底胶|背胶|背衬|胶底|包装|折叠|叠起|压(?:实|扁|缩|紧)|踩[下扁]")
OTHER_ITEM = re.compile(r"另(?:一|外一)|别的(?:款|商品|地垫)|其他(?:款|商品|地垫)|换(?:款|成另一)")
GAP_BEFORE = re.compile(rf"(?:{GAP}|(?:开|推|关)门(?:时|的时候)?(?:最(?:低|窄)处)|底下|下方)"
                        r"(?:的)?(?:高度|最低处)?(?:我)?(?:刚)?(?:实测|测得|量[了过]?|量出来)?"
                        r"[\s,，:：]*(?:大概|大约|约|差不多|只有|只剩|剩下|还有|还剩|留了|空了|仅有|有|是|为|高|就|才|只|留|剩|量到|量得){0,4}\s*$")
GAP_AFTER = re.compile(r"^\s*(?:左右)?(?:高)?(?:的)?(?:门(?:底)?缝|净空|间隙|空隙|缝隙|缝)")
FOLLOWUP_PREFIX = re.compile(r"(?:我|刚才|刚|量过|量了|量出来|实测|测了|测得|大概|大约|约|差不多|只有|是|有|才|就|[\s,，:：])*")
FOLLOWUP_SUFFIX = re.compile(r"(?:左右)?[\s,，]*(?:够吗|行吗|呢|可以吗)?[?？。!！\s]*")
UNCERTAIN = re.compile(r"(?:不到|不足|超过|大于|小于|高于|低于|至少|至多|最多|以上|以下|不是|还是|或者|不确定)|"
                       r"[\d零一二两三四五六七八九十](?:\s*[-~～至到或、/]\s*)[\d零一二两三四五六七八九十]")
MEASURE = "请沿门扇从关到开的路径，量门底到地面的最小垂直距离，用毫米或厘米告诉我。"


def millimetres(match):
    number = match["n"].replace("两", "二")
    if number == "半":
        value = Decimal("0.5")
    elif number.isascii():
        value = Decimal(number)
    else:
        whole, _, fraction = number.partition("点")
        if "十" in whole:
            tens, ones = whole.split("十")
            integer = (DIGITS.index(tens) if tens else 1) * 10 + (DIGITS.index(ones) if ones else 0)
        else:
            integer = DIGITS.index(whole)
        decimal_digits = "".join(str(DIGITS.index(char)) for char in fraction)
        value = Decimal(f"{integer}.{decimal_digits}")
    if match["half"]:
        value += Decimal("0.5")
    unit = match["u"].lower()
    scale = {"毫米": 1, "mm": 1, "公分": 10, "厘米": 10, "cm": 10, "英寸": Decimal("25.4")}
    return value * scale[unit]


def length_text(value):
    whole, dot, fraction = format(value, "f").partition(".")
    return (whole + dot + fraction.rstrip("0")).rstrip(".")


def other_mat(source, text):
    return bool(OTHER_ITEM.search(text) or any(
        not source.endswith("/" + slug) and re.search(pattern, text, re.I)
        for slug, pattern in MAT_NAMES.items()))


def mat_scope_issue(source, question):
    if source in MAT_DIMENSIONS and (DOOR.search(question) or THICKNESS.search(question)) and other_mat(source, question):
        return "请先打开你要核对的那款地垫，再查它的厚度和门底净空。"
    return None


def mat_note(source, question, previous=""):
    if source not in MAT_DIMENSIONS or other_mat(source, question):
        return None
    text = normalize("NFKC", question)
    door = bool(DOOR.search(text))
    last_question = re.split(r"[?？!！。；;]", previous.rstrip("?？!！。；; "))[-1]
    measurements = list(LENGTH.finditer(text))
    gap = None
    if not UNCERTAIN.search(text):
        candidates = []
        for measurement in measurements:
            before, after = text[:measurement.start()], text[measurement.end():]
            explicit = GAP_BEFORE.search(before) or GAP_AFTER.search(after)
            followup = (len(measurements) == 1 and DOOR.search(last_question) and not other_mat(source, previous)
                        and FOLLOWUP_PREFIX.fullmatch(before) and FOLLOWUP_SUFFIX.fullmatch(after))
            if (door and explicit) or followup:
                # A second length in the same clause may be the other end of a range.
                if re.match(r"\s*(?:至|到|或|[-~～、/])\s*" + NUMBER, after):
                    break
                candidates.append(measurement)
        else:
            if len(candidates) == 1:
                door = True
                gap = millimetres(candidates[0])
    if not (door or THICKNESS.search(text)):
        return None
    if PART.search(text) and not door:
        return "当前资料未列出你问的这一项厚度。"
    dims = MAT_DIMENSIONS[source]
    if dims is None:
        note = "当前规格的资料未列出这块浴垫铺平后含底层的总厚度。"
        return note + ("请量地垫自然铺平时的最高处，再与门扇经过处最小的门底净空比较。" if door else "")
    cm, inches = dims
    metric = Decimal(cm) * 10
    imperial = Decimal(inches) * Decimal("25.4")
    note = (f"品牌标注这块垫子厚约 {cm} 厘米（{length_text(metric)} 毫米），"
            f"同页英制标为 {inches} 英寸（约 {length_text(imperial)} 毫米）。")
    if not door:
        return note
    if gap is None:
        return note + MEASURE
    low, high = sorted((metric, imperial))
    opening = f"门底净空约 {length_text(gap)} 毫米，"
    if gap < low:
        return opening + "这款容易卡门，建议铺在门扇经过的范围外。" + note
    if gap == high:
        return opening + "与较厚的标注相等，没有余量，开门可能蹭垫。" + note
    if gap < high:
        return opening + "处在两种标注的临界范围，可能蹭垫。" + note + "请核对地垫自然铺平时的实测总厚度。"
    margin = length_text(gap - high)
    return (opening + f"按较厚的标注计算，约余 {margin} 毫米。" + note
            + "这是标称余量，还要看开门全程最窄处和垫边是否翘起。")
