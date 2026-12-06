"""Keep an evidence check or an equivalent rephrasing with its original question."""

import re


ADDITIONAL = re.compile(r"(?:^|[，,。；;？！?])\s*(?:另外|顺便|顺带|还有|还想(?:问|知道)|再(?:问|查)|另问|以及|要改查|改问)")
SIDE_EFFECTS = ("after_sales", "buying", "calculation", "fit_help", "measurement_choices", "offer_switch",
                "offer_compare", "source_options", "stock_options", "variant_proposal")
PAGES = re.compile(r"页数|多少(?:个)?(?:可写的)?页|几(?:个)?(?:可写的)?页")
PAGE_ADDITIONAL = re.compile(r"纸张数|多少张|几张|连(?:同|着)?封(?:面|皮)|(?:把|将)封(?:面|皮).{0,6}(?:算|包括)|"
                             r"重量|多重|克重|几克|多少克|几本|多少本|整(?:盒|套|组)|合计几张|"
                             r"[两二三四五六七八九十\d]+本.{0,5}(?:一起|一共|合计|加起来)")
LAYOUT_PROMPT = re.compile(r"按键(?:区|排布)|键盘布局|按键配列|全键|全尺寸|配列")
RATIO_ECHO = re.compile(
    r"(?:(?:官方|官网|厂家|厂方|品牌(?:方)?|商品页|资料)(?:的|那栏|上)?)?"
    r"(?:(?:有(?:没有|没)?|是否)?(?:写|标|说|列|公布)(?:了|明|的|成)?)?"
    r"(?:(?:配列)?(?:比例|百分比)(?:写|标)?(?:的|是)?(?:又)?(?:有多少|是多少|多少|几成)?|"
    r"(?:是)?多少(?:百分比|百分点)|(?:有)?几成)(?:吗|呢)?"
)
VESSEL_MATERIAL = re.compile(r"(?:罐|容器|盛蜡用的杯).{0,14}(?:材质|材料|用料|什么做|哪种料)")
MATERIAL = r"(?:金属|玻璃|陶瓷|铝|铁|钢|不锈钢|塑料)(?:制|罐|杯)?"
VESSEL_OPTIONS = re.compile(rf"(?:是)?{MATERIAL}(?:的)?(?:还是|或者|或是){MATERIAL}(?:的)?(?:吗|呢)?")
STONE_KIND = re.compile(r"石头|石料|镶.{0,6}(?:宝石|钻石|亮石)|宝石|锆石|镶石")
STONE_ECHO = re.compile(r"(?:(?:品牌|官网|商品页)(?:列|写|标)(?:的|了)?)?"
                        r"(?:石材名称|材料名称|石料名字|宝石名称)(?:能(?:帮我)?|可以)?(?:核对|核一下|查|查一下|是什么|是什么料)?(?:吗|呢)?")
FIBRE = re.compile(r"纤维|羊毛|棉纱|纱线")
SHARE = re.compile(r"比例|占比|百分[比之]|占.{0,3}几成|含量")
SOURCE_ECHO = re.compile(
    r"(?:(?:这个|该)?(?:数值|数据|数字)(?:有)?|(?:品牌(?:方)?|牌子|官方|官网|厂方|厂家|商品页|详情页)(?:上)?(?:有(?:没有|没)?|是否)?)"
    r"(?:写(?:出|明)?|标(?:出|明|注)?|公布|给出|注明|列出)"
    r"(?:过(?:[这那]个(?:数值|数据|数字))?|(?:[这那]个(?:数值|数据|数字))?了?)(?:吗|呢|么)?"
)
TEST_ECHO = re.compile(r"(?:有)?(?:品牌(?:方)?|官方|官网|厂家|厂方)(?:有没有|没有|有|是否)?"
                       r"(?:(?:做过|做了|做)?(?:测试|实测)(?:过|了)?|(?:试|测|测量|量)过)(?:吗|呢|么)?")
VALUE_ECHO = re.compile(r"(?:方便|可以|能否|能)(?:帮我)?(?:核对|查|核一下|查一下)(?:那|这)(?:个)?(?:数值|数字|数据|数)(?:吗|呢|么)?")
MEASURED_REQUEST = re.compile(r"多少|几(?:个|毫|厘|克|米|页|磅|斤|次)|实测|会不会|能否|多(?:远|高|久|长|重|厚|宽)")
GENERIC_FALLBACK = "暂未定位到资料，可从下方目录核对。"
PHYSICAL_SOURCE = re.compile(r"实物(?:上|标签)|收到的|实收|吊牌|包装(?:上|印|写|标)|标签(?:上|印|写|标)")


def published_field(reply, record):
    rec = reply.get("recommendation", {})
    fields = rec.get("fields", [])
    if rec.get("basis") in {"matched", "model"} and len(fields) == 1 and fields[0] in record["fields"]:
        return fields[0]
    return None


def missing(reply):
    value = reply.get("message", "")
    return reply["mode"] == "clarify" and value and value != GENERIC_FALLBACK


def same_document_question(question, clauses, record):
    return (len(clauses) == 2 and record.get("store", {}).get("source_url")
            and not ADDITIONAL.search(question) and not PHYSICAL_SOURCE.search(question))


def eligible_reply(reply):
    return (not reply.get("model_preparing") and not any(reply.get(key) for key in SIDE_EFFECTS)
            and not reply.get("catalogue_context", {}).get("preparation_turn"))


def undocumented_test_followup(question, clauses, reply, record):
    return (same_document_question(question, clauses, record) and eligible_reply(reply)
            and missing(reply) and TEST_ECHO.fullmatch(clauses[1].text))


def restated_reply(question, clauses, replies, record):
    """Prefer the response with proven evidence once both clauses have resolved."""
    if not same_document_question(question, clauses, record) or not all(eligible_reply(reply) for reply in replies):
        return None
    first, last = replies
    lead, tail = (part.text for part in clauses)
    a, b = (published_field(reply, record) for reply in replies)
    if a and b and a != b:
        return None
    if first.get("qualification") and last.get("qualification") and first["qualification"] != last["qualification"]:
        return None
    field = a or b
    evidence = first if a else last
    text = f"{lead} {tail}"
    if field == "内页页数" and PAGES.search(lead) and PAGES.search(tail) and not PAGE_ADDITIONAL.search(text):
        return evidence
    if field == "键盘布局" and LAYOUT_PROMPT.search(lead) and RATIO_ECHO.fullmatch(tail):
        return evidence
    if field == "容器" and VESSEL_MATERIAL.search(lead) and VESSEL_OPTIONS.fullmatch(tail):
        return evidence
    if field == "镶石" and STONE_KIND.search(lead) and STONE_ECHO.fullmatch(tail):
        return evidence
    if not field and missing(first) and FIBRE.search(lead) and SHARE.search(lead) and RATIO_ECHO.fullmatch(tail):
        return first
    if SOURCE_ECHO.fullmatch(tail) and b in {None, "品牌"} and (a or missing(first)):
        return first
    if b is None and MEASURED_REQUEST.search(lead) and VALUE_ECHO.fullmatch(tail):
        return first if a or missing(first) else None
    if b is None and missing(first) and TEST_ECHO.fullmatch(tail):
        return first
    return None
