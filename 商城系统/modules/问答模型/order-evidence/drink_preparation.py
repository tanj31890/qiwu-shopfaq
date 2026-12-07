"""Product-specific preparation directions and conversions from verified brand pages."""

import json
import re
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from unicodedata import normalize


@lru_cache(maxsize=1)
def _guides():
    return json.loads(Path(__file__).with_name("preparation-guides.json").read_bytes())


def guide_for(row):
    return _guides().get(row.get("store", {}).get("source_url"))


INGREDIENT_LIST = re.compile(r"配料(?:表|清单)?|成分(?:表|清单)?|原料(?:表|清单)?|原材料|用料|"
                             r"(?:都|里面|里头|里|本身)?(?:加了|放了|用了|混了|掺了|含有|包含|混合了)(?:些|点|了)?(?:哪[些几]|什么|啥)|"
                             r"(?:由|用|拿)(?:哪[些几]|什么|啥).{0,5}(?:做[的成]|制成|拼配|调成|混合)|"
                             r"(?:茶底|茶叶|原液|浓缩液|饮料)(?:里面|里头|里)(?:都)?有(?:些什么|什么|啥|哪些)")
INGREDIENT_OTHER = re.compile(r"营养|热量|蛋白质|碳水|卡路里|大卡|千焦|含量|含糖量|浓度|占比|比例|"
                              r"多少[克毫]|几[克毫]|(?:用量|占多少|糖有多少|加多少)|每百|每\s*100|[％%]|过敏|忌口|乳糖不耐|咖啡因|"
                              r"包装(?!上?的?(?:配料|成分|原料)表)|包裹|内盒|外盒|盒[子里内]|附(?:送|带|赠)|赠品|"
                              r"做法|冲[泡调]|泡的时候|冲的时候|加水|兑水|稀释|自己加|需要加|"
                              r"风味|口感|口味|什么味|香不香|保质|储存|保存|开封|"
                              r"(?:不|别|不用)(?:想|要|再)?(?:问|看|查).{0,6}(?:配料|成分|原料|用料)")
PRODUCT_CONTAINS = re.compile(r"(?:有没有|是否|是不是|有无|本身|原液里|茶底里)(?:已经|也|就)?"
                              r"(?:加(?:了)?|含(?:了|有)?|放(?:了)?)")


def ingredient_answer(row, question):
    q = normalize("NFKC", question)
    if INGREDIENT_OTHER.search(q) or not (INGREDIENT_LIST.search(q) or PRODUCT_CONTAINS.search(q)):
        return None
    guide = guide_for(row)
    if guide and guide.get("ingredients"):
        return {"mode":"directory","qualification":"品牌列出的配料为" + guide["ingredients"],"brand_reference":True}
    return None


def general_method(guide):
    if guide["kind"] == "concentrate":
        return guide["mix"]
    temp = guide.get("water_temperature_c")
    temperature = f"水温 {temp}°C。" if temp else guide["temperature_note"]
    return f"品牌每次用水 {guide['water_ml']} 毫升，浸泡 {guide['steep_minutes']} 分钟。{temperature}"


DRINK = re.compile(r"冲调|冲泡|泡茶|冲法|泡法|喝法|怎么喝|怎样喝|怎么泡|如何泡|怎么调|怎么冲|如何冲|几度.{0,4}水|水温|(?:冲|泡|调|做).{0,4}(?:多久|分钟|几杯|多少杯|几人份|多少人份)|(?:几杯|多少杯).{0,5}(?:茶|热饮)|浸泡|稀释|配比|兑|(?:加|配|倒|冲|用|换).{0,9}(?:奶|开水|热水|凉水|冷水)|(?:奶|豆乳).{0,10}(?:冲|配|调|比例|替代)|(?:原液|浓缩液).{0,15}(?:怎么|多少|各要|比例|几倍)|(?:调成|调制|冲成|冲出)|冰饮.{0,5}做|热饮.{0,5}做")
OFF_TOPIC = re.compile(r"多少钱|什么价|价格|单价|售价|几元|运费|库存|保质期|售后|包装内|收到几|下单|乳糖|过敏|毫克|咖啡因|洗|清洁|兑付|兑换|优惠券")
SHORT = re.compile(r"(?:那|那么|如果|我|还是|改成|换成|想|要|做|喝|来|换|用|只|是|的|呢|吗|怎么做|怎么办|冰|热|冷|加|饮|杯|奶|水|[，、？?。!\s])+")
RAW = r"(?:浓缩(?:原)?液|原液|茶底)"
MILK = r"(?:牛奶|燕麦奶|植物奶|替代奶|豆奶|豆乳|椰奶|杏仁奶|奶)"
AMOUNT = re.compile(r"(?<![\d.])([0-9]+(?:\.[0-9]+)?)\s*(毫升|公升|升|ml|l)(?![a-z])",re.I)
TOTAL = re.compile(r"(?:调|冲|做|配)(?:成|出)|(?:合计|总计|总共|一共|总量|成品|成杯|加起来)|(?:想要|要做).{0,6}(?:饮品|热饮|冰饮)")
FINISHED = re.compile(r"(?:的)?(?:成品|热饮|冰饮|奶茶|拿铁|饮品)")


def _known_amount(q):
    quantities = list(AMOUNT.finditer(q))
    if len(quantities) != 1:
        return None
    match = quantities[0]
    before, after = q[:match.start()], q[match.end():]
    if re.search(r"(?:[-−负约～~至到或./]|\d[到至-])\s*$", before) or re.match(r"[多余～~-]",after):
        return None
    amount = Decimal(match[1]) * (1000 if match[2].lower() in ("l","升","公升") else 1)
    if amount <= 0:
        return None
    if FINISHED.match(after):
        return "total", amount
    for role, name in (("raw", RAW), ("milk", MILK)):
        if re.match(rf"(?:的)?{name}", after):
            return role, amount
        if re.search(rf"{name}(?:我)?(?:只|仅|大概)?(?:手头|取出|取|量取|量了|量出|量到|倒了|倒出|用了|用|有|只有|剩|用量是|是|为)?\s*$", before):
            return role, amount
    return ("total",amount) if TOTAL.search(before) else None


def _ml(value):
    return format(value.normalize(), "f")


def _concentrate(guide, q, style, condition):
    parts, mixer = Decimal(guide["concentrate_parts"]), Decimal(guide["mixer_parts"])
    if re.search(r"几杯|多少杯|几人份|多少人份|几份饮",q):
        servings = guide["servings_by_pack"].get(condition)
        if servings:
            return f"品牌为当前 {condition} 标示 {servings} 份饮品。杯数取决于杯子大小和每杯用量。"
    if re.search(r"几分钟|几秒|多久|多长时间",q):
        return "品牌未列明具体加热或浸泡时长。" + (guide[style] if style else guide["mix"])
    if re.search(r"几度|温度",q) and style == "iced":
        return "品牌未列冰饮的具体温度。" + guide["iced"]
    answer = guide["mix"]
    if re.search(r"(?:水|果汁|咖啡|汽水|苏打)",q):
        return answer + "品牌未列兑水或其他饮料的比例。"
    amount = _known_amount(q)
    if amount:
        role, value = amount
        if role == "total" and style == "iced" and not re.search(r"不(?:算|含|包括)冰|(?:加冰|放冰)前|去冰",q):
            return answer + "如目标体积包括冰块，需先确定加冰前的液体体积，才能分别算出奶和浓缩液的用量。" + guide["iced"]
        raw = value if role == "raw" else (value * parts / mixer if role == "milk" else value * parts / (parts+mixer))
        answer += f"按此比例，用 {_ml(raw)} 毫升浓缩液，配 {_ml(raw*mixer/parts)} 毫升奶。"
    if style:
        answer += guide[style]
    return answer


def _loose(guide, q, style):
    if re.search(r"多少杯|几杯",q):
        estimate = guide.get("cups_estimate")
        if estimate:
            return f"品牌估算 {estimate['dry_grams']} 克散茶约冲 {estimate['min']}–{estimate['max']} 杯，实际杯数随投茶量和杯量变化。"
    answer = general_method(guide)
    if re.search(r"几克|多少克|几勺|茶水比|投茶量",q):
        answer += "品牌未列每次投茶的克数。"
    if style == "iced" or re.search(r"冷泡|冰泡",q):
        answer += "品牌未列冷泡或冰饮的专用配方。"
    if re.search(MILK,q):
        answer += "品牌列的是用水冲泡的方法，未列加奶比例。"
    return answer


def consult(row, question, previous, memo):
    q = normalize("NFKC", question).strip()
    adjacent = isinstance(memo,dict) and memo.get("sku")==row["id"] and memo.get("question")==previous
    short = adjacent and SHORT.fullmatch(q) and re.search(r"冰|热|冷|奶|水",q)
    serving_style = re.search(r"(?:怎么|如何|怎样)(?:把.{1,8})?(?:做|弄)(?:成|出)?(?:一杯)?[冷热冰]饮", q)
    if OFF_TOPIC.search(q) or not (DRINK.search(q) or serving_style or short):
        return None
    guide = guide_for(row)
    if not guide:
        form = row.get("fields",{}).get("产品形态",{}).get("value")
        if form not in ("气泡饮","浓缩液"):
            return None
        return {"mode":"clarify","message":f"当前商品资料标示为{form}，未列这款的冲调配比或做法。"}
    style = "iced" if re.search(r"冰|冷泡|冷饮",q) else "hot" if re.search(r"热饮|喝热|热的|加热|热奶|奶温",q) else None
    if guide["kind"] == "concentrate":
        answer = _concentrate(guide, q, style, row["condition"])
    else:
        answer = _loose(guide, q, style)
    return {"mode":"directory","qualification":answer,"brand_reference":True}
