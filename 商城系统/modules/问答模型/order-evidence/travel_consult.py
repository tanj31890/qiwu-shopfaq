"""Attach source-specific travel evidence after the public catalogue has been built."""

import json
import re
from collections import Counter
from pathlib import Path


ROLES = {
    "内含物品": ("一份商品的随附物品", "拆开这一套会收到什么、分别有几个",
             "包装清单、件数、大小组合及是否附带其他配件"),
    "收纳方式": ("所选旅行用品的用法", "装入、合拢、固定、打开或取用的操作方式",
             "用拉链收紧、卷动排气、需要抽气泵还是常规分装，以及商品具体怎么用"),
    "外部尺寸": ("所选用品本身的外部轮廓", "量实物边缘得到的长度、宽度、高度或厚度",
             "展开、装好或收拢时各个部分的实际三围和尺寸单位"),
}

OTHER_ITEM = re.compile(r"(?:另外?一款|另一个(?:商品|型号)|别的款|两款|这款和那款|那一款|那款)")
FIT = re.compile(r"(?:行李箱|登机箱|拉杆箱|背包).{0,16}(?:放得下|装得下|塞得下|能放|能装|能塞)|"
                 r"(?:塞进|放进|装进|塞得进|放得进|放得下|装得下|塞得下).{0,12}(?:行李箱|登机箱|拉杆箱|背包)")
SPACE_SAVING = re.compile(r"(?:省|节省|减少|缩小|压缩).{0,5}(?:多少空间|多少.{0,3}空间|几成|多少升|百分之)|压缩比")
UNPUBLISHED = re.compile(r"(?:降噪|隔音).{0,5}(?:多少|几|分贝)|(?:多少|几)分贝|能不能登机|能带上飞机|过安检")
CONTENTS = re.compile(r"开箱|拆开|打开包装|收到|到手|包裹里|随[货附包]|附[带赠]|另[购买]|单买|自己买|"
                      r"另(?:外|行)?(?:自备|配|备|准备)|内含|配了|附送|组合|同一个号|(?:一套|一组|一份|这套|里面).{0,15}(?:都有|给|几[件只个对种]|什么|啥|一样大|各用)")
USE = re.compile(r"拉链|抽气|排气|空气|卷压|收紧|分开|分隔|挤在一起|混在一起|分层|挂起来|"
                 r"怎么(?:装|用|分|收纳)|怎么.{0,5}(?:固定|分装)")
DIMENSIONS = re.compile(r"尺寸|三围|长宽|宽高|多[长宽高厚深]|这么[长宽高厚深]|[厚宽长高深]度|几[厘毫]米|多少[厘毫]米")
LOAD_COUNT = re.compile(r"(?:能|可|最多)?(?:装|放|塞|收纳).{0,5}(?:几|多少)(?:双鞋|[件条].{0,5}(?:衣|衬衫|裤|裙|袜)|双.{0,4}鞋)")
GENERAL = re.compile(r"介绍|概况|什么特点|主要特点|这款怎么样|是什么东西")
TENSILE_FIELD = re.compile(r"拉伸强度|抗拉强度|破[断裂]载荷|(?:断裂|拉断)(?:力|强度)|(?:最大|标示)拉力|抗拉上限")
TENSILE_QUESTION = re.compile(
    TENSILE_FIELD.pattern + r"|(?:承[受担]|扛|耐|抗).{0,6}拉力|"
    r"拉力.{0,8}(?:多少|多大|上限|会破)|"
    r"(?:拉|拽|扯).{0,12}(?:多少|几(?:公斤|斤|千克|牛顿)).{0,10}(?:断|裂|破)"
)
TENSILE_BACKGROUND = re.compile(r"不(?:用|想|需要|打算)?(?:问|查|核对|了解)|别(?:问|查|管)|(?:知道|查到|看过)了")

# Feature descriptions are attached only to passages that actually document the mechanism.
# Each row describes a reusable shopping intent, independent of SKU, brand, or colour.
USE_FEATURES = (
    (r"挂起|悬挂", r"(?:能|可|想|要|怎么).{0,5}(?:吊|悬挂)|挂.{0,4}(?:墙|门|钩|架|杆|浴室|洗手间)",
     "悬在挂钩或横杆上使用，给洗手台腾出位置"),
    (r"折进自带|折入自带", r"(?:收起|不用|空着|用完|叠起|折起).{0,22}(?:兜|口袋|袋里|塞回)|袋身.{0,8}(?:翻|塞|折)回",
     "空袋不用时翻折进它自己的口袋"),
    (r"隔板|分为两区", r"夹层|隔层|隔断|两格|串在一起|蹭.{0,3}(?:一起|一块)|彼此.{0,3}(?:碰|蹭)|脏.{0,6}干净",
     "把两样东西隔开放置，避免直接接触"),
    (r"软垫|内衬有缓冲", r"软垫|缓冲层|带衬里|垫层|防.{0,2}(?:磕碰|刮花)|怕.{0,3}(?:磕|蹭|碰)",
     "用带缓冲的独立位置保护随身物件"),
    (r"弹力网袋|松紧带", r"捆住|绑住|固定住|线.{0,5}(?:缠成|打结|散乱)",
     "把零散线材固定住"),
)
PACKAGE_PART = re.compile(r"跟.{0,3}(?:过来|一起到|一块来)|一起(?:给|送来|发来)|自带|配不配|(?:大小|大号小号).{0,5}(?:搭配|配齐)|(?:一只|一个).{0,5}(?:大些|大点|稍大|小些|稍小)")
OFF_TOPIC = re.compile(r"材质|材料|塑料|硅胶|保修|换货|退货|返修|补寄|库存|发货时间|物流|付款|优惠|运费|承重|等级|颜色|产地|价格")


def grounded_topic(question, row):
    if OFF_TOPIC.search(question) or DIMENSIONS.search(question):
        return None
    if PACKAGE_PART.search(question) and "内含物品" in row["travel_evidence"]:
        return "内含物品"
    if any(re.search(cue, question) for cue, _ in row.get("travel_use_features", ())):
        return "收纳方式"
    return None


def field_topic(question):
    if DIMENSIONS.search(question):
        return "外部尺寸"
    if CONTENTS.search(question):
        return "内含物品"
    if USE.search(question):
        return "收纳方式"
    return None


def content_pairs(text):
    # Ignore quantities and common grammatical words. Keep contiguous Chinese character pairs.
    text = re.sub(r"[的一是有可个些这那能也用约和再后]", " ", text)
    return {word[i:i+2] for word in re.findall(r"[\u3400-\u9fff]{2,}", text)
            for i in range(len(word)-1)}


def evidence_query(question, row):
    if field_topic(question) or grounded_topic(question,row):
        return True
    # A SKU-specific noun can anchor a colloquial question even when it never names a field.
    if re.search(r"材质|材料|塑料|硅胶|保修|换货|退货|返修|库存|发货|物流|付款|优惠|运费|承重|防水等级", question):
        return False
    return not content_pairs(question).isdisjoint(row.get("travel_anchors", ()))


def boundary(rows, question):
    if len(rows) != 1 or not rows[0].get("travel_evidence"):
        return None
    row = rows[0]
    if OTHER_ITEM.search(question):
        return dict(mode="clarify", message="请选中另一款旅行用品再核对。每款的件数、用法和尺寸都单独列出。")
    clauses = re.split(r"[，,。；;！？?!]", question)
    if any(TENSILE_QUESTION.search(clause) and not TENSILE_BACKGROUND.search(clause) for clause in clauses):
        tested = [field for field in row["fields"] if TENSILE_FIELD.search(field)]
        if tested:
            return dict(mode="directory", recommendation={"basis":"matched", "fields":tested}, brand_reference=True)
        return dict(mode="clarify", message="当前规格的品牌资料未列出抗拉强度或拉断上限，无法从外部尺寸或承重推算。")
    method = row["fields"].get("收纳方式", {}).get("value", "")
    if (not OFF_TOPIC.search(question) and re.search(r"会|能|怕|容易|担心|避免|保护|防止", question)
            and re.search(r"刮花|划伤|刮伤|磨花|磕坏", question)):
        if re.search(r"软垫|内衬有缓冲|隔板", method):
            return dict(mode="directory", recommendation={"basis":"matched", "fields":["收纳方式"]},
                        qualification=f"{method.rstrip('。')}。物品本身和摆放方式也会影响保护效果，无法保证完全避免磨损或磕碰。",
                        brand_reference=True)
    if re.search(r"吸盘|免打孔|粘墙|黏墙|粘在.{0,4}(?:墙|砖)|贴在.{0,4}(?:墙|砖)", question) and "挂起" in method:
        return dict(mode="clarify", message="品牌资料列出悬挂用法，未确认吸附或粘贴在墙面的固定方式。")
    if DIMENSIONS.search(question) and re.search(r"外包装|快递[盒箱]|运输包装|包装箱|装运纸箱", question):
        return dict(mode="clarify", message="当前规格只列商品本身的外部尺寸，运输包装尺寸待核实。")
    if DIMENSIONS.search(question) and re.search(r"内部尺寸|内径|内部可用|内部空间|内[长宽高深]", question):
        return dict(mode="clarify", message="当前规格列出的是外部尺寸，内部可用尺寸待核实。")
    if re.search(r"容量|毫升|多少升|几升", question) and not SPACE_SAVING.search(question):
        if not any("容量" in name or "容积" in name for name in row["fields"]):
            return dict(mode="clarify", message="当前规格未列出标称容量，无法直接用外部尺寸换算。")
    if re.search(r"承重|负重|载重", question) and not any("承重" in name or "载重" in name for name in row["fields"]):
        return dict(mode="clarify", message="当前规格未列出承重上限。")
    if LOAD_COUNT.search(question):
        method = row["fields"].get("收纳方式", {}).get("value", "")
        if "双鞋" in question and re.search(r"[一两二三四五六七八九十\d]\s*双鞋", method):
            return dict(mode="directory", recommendation={"basis": "matched", "fields": ["收纳方式"]},
                        qualification=method, brand_reference=True)
        return dict(mode="clarify", message="能装多少取决于物品本身的大小和折叠方式。现有规格没有列出固定数量。")
    if FIT.search(question) and "外部尺寸" in row["travel_evidence"]:
        value = row["fields"]["外部尺寸"]["value"]
        return dict(mode="directory", recommendation={"basis": "matched", "fields": ["外部尺寸"]},
                    qualification=f"这款的外部尺寸为{value.rstrip('。')}。请和箱子内部可用的长、宽、深比较，行李箱标称寸数无法确定能否放入。",
                    brand_reference=True)
    if SPACE_SAVING.search(question):
        method = row["fields"].get("收纳方式", {}).get("value", "")
        if re.search(r"[%％]|百分之", method):
            return dict(mode="directory", recommendation={"basis": "matched", "fields": ["收纳方式"]},
                        qualification=method, brand_reference=True)
        return dict(mode="clarify", message="当前规格资料未列出具体压缩比例，实际能节省多少空间取决于装入的物品。")
    if UNPUBLISHED.search(question):
        return dict(mode="clarify", message="当前商品资料不足以核实这项指标或通行条件。可核对下方已公布的规格。")
    if GENERAL.search(question) and not field_topic(question):
        fields = list(row["travel_evidence"])
        return dict(mode="directory", recommendation={"basis": "matched", "fields": fields},
                    qualification="可按" + "、".join(fields) + "查看这款旅行用品的具体资料。")
    return None


def qualify(rows, question, reply):
    if len(rows) != 1 or not (fields := rows[0].get("travel_evidence")):
        return reply
    suggestion = reply.get("recommendation", {}).get("fields", [])
    if (suggestion == ["颜色"] and "内含物品" in fields and
            re.search(r"另(?:外|行)?(?:配|买)|附带|附赠", question) and
            not re.search(r"颜色|配色|色号|什么色", question)):
        suggestion = ["内含物品"]
        reply["recommendation"] = {"basis": "matched", "fields": suggestion}
    # A constraint in the preamble ("台面窄") can outrank the actual question about hanging the bag.
    clauses = [part.strip() for part in re.split(r"[，,。；;！？?!]", question) if part.strip()]
    focus = clauses[-1] if len(clauses) > 1 else ""
    explicit_action = (USE.search(focus) and not DIMENSIONS.search(focus) and not CONTENTS.search(focus))
    if (explicit_action and reply.get("recommendation", {}).get("basis") == "model"
            and suggestion == ["外部尺寸"] and "收纳方式" in fields):
        suggestion = ["收纳方式"]
        reply["recommendation"] = {"basis": "matched", "fields": suggestion}
    if not suggestion and not reply.get("model_preparing"):
        fallback = field_topic(question) or grounded_topic(question, rows[0])
        if fallback in fields:
            suggestion = [fallback]
            reply["recommendation"] = {"basis": "matched", "fields": suggestion}
            reply.pop("message", None)
    if len(suggestion) == 1 and suggestion[0] in fields:
        name = suggestion[0]
        label = "每份内含" if name == "内含物品" else name
        reply.update(qualification=f"{label}：{rows[0]['fields'][name]['value'].rstrip('。')}。", brand_reference=True)
    elif not suggestion and reply.get("mode") == "directory" and not reply.get("model_preparing") and reply.get("message"):
        reply["directory_fields"] = list(fields)
    return reply


def with_travel_evidence(records):
    specs = json.loads(Path(__file__).with_name("travel-organizer-specs.json").read_bytes())
    terms = {url:content_pairs("。".join(entry.values())) for url,entry in specs.items()}
    frequency = Counter(term for row_terms in terms.values() for term in row_terms)
    enriched = []
    for row in records:
        url = row.get("store", {}).get("source_url")
        entry = specs.get(url)
        if not entry:
            enriched.append(row)
            continue
        facts = {field: {"value": value, "unit": "code"} for field, value in entry.items()
                 if field in ROLES and value and field not in row["fields"]}
        roles = dict(row.get("roles", {}))
        method = entry.get("收纳方式", "")
        features = tuple((cue, purpose) for description, cue, purpose in USE_FEATURES
                         if re.search(description, method))
        for field, datum in facts.items():
            subject, meaning, description = ROLES[field]
            if field == "收纳方式" and features:
                description += "。" + "；".join(purpose for _, purpose in features)
            roles[field] = (subject, meaning, f"{description}。本款资料：{datum['value']}")
        enriched.append({**row, "fields": {**row["fields"], **facts}, "roles": roles,
                         "retail_field_ranking": True, "travel_evidence": tuple(facts),
                         "travel_use_features": features,
                         "travel_anchors": tuple(sorted(term for term in terms[url]
                                                        if frequency[term] <= max(1, len(specs)//8)))})
    return tuple(enriched)
