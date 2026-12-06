"""Read-only advice for one received, owned storefront order line."""

from datetime import datetime
from decimal import Decimal
import re
from unicodedata import normalize

from consultation_topics import (
    background_message, known_field, missing_property_message, requested_property, requested_topics,
)
from purchased_answers import PURPOSES, compatible_scope, product_reply, role_definition
from request_safety import safety_reason
import product_console
from bottle_guidance import CARE as BOTTLE_CARE
from drink_preparation import general_method, guide_for
from order_dialogue_model import asks_for_previous_answer, asks_for_previous_question
from store_order_semantics import (
    DEFERRED, DELIVERY_EVENT, FOLLOWUP, ITEM_COST, LEAD_IN, LINE_COST, ORDER_COST, ORDER_TOTAL, PRIOR_ITEM,
    OUTBOUND_SHIPMENT, PARCEL_ALLOCATION, PARCEL_CARRIER, PARCEL_NUMBER, PARCEL_POSITION,
    GENERAL_SIZE, HistoryWindow, ORIGINAL_WORDING, QUESTION_RECALL, RECENT_CONTEXT_LIMIT,
    REPLACEMENT_SHIPMENT, RETURN_SHIPMENT,
    SOURCE_RECAP, TIME_FOLLOWUP, WHEN,
    ISSUE_KINDS, LOAD_ASK, LOAD_COMPONENTS, claim_detail_fields, clean_turn, infer_route, issue_fields,
    history_selector, history_topics, measurement_requests, menu_command, named_measurements, rank, referenced_index,
    rule_route, split_questions, turn_number,
)


ORDER_RECORD = "商城订单成交记录"
RETURN_RECORD = "本商品行退换记录"
ISSUE_NAMES = {"shortage": "少件或缺配件", "damage": "到货破损", "wrong_item": "发错商品"}
CLAIM_STATES = {
    "submitted": "已提交，待审核", "approved": "已批准，待寄回", "received": "仓库已收货",
    "inspection_hold": "质检待复核", "replacement_shipped": "换发在途", "completed": "已完成",
    "rejected": "未批准", "withdrawn": "已撤回", "cancelled": "已关闭",
}
REFERENCE = re.compile(r"(?<![A-Z0-9])(?:MO|CO|MR|MX|MI)-[0-9A-Z]+", re.I)
SUPPORT_REFERENCE = re.compile(r"(?<![0-9A-Z])[0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12}(?![0-9A-Z])", re.I)
ITEM_REFERENCE = re.compile(r"(?<![A-Z0-9_-])(?:RETAIL-[A-Z0-9-]+-[0-9]+|SHOP-\d+-\d+-\d+|"
                            r"SIM-PLUS-\d+|SKU\d+|L\d+)(?![A-Z0-9_-])", re.I)
LEGACY_CLAIM = re.compile(r"(?<![0-9A-Z-])[0-9A-F]{32}(?![0-9A-Z-])", re.I)
OPENED = r"(?:拆封|开封|拆开|(?:拆|打开)(?:了|过)?(?:包装|外盒|盒子)|包装(?:已|被)?拆(?:掉|开|了))"
UNOPENED = re.compile(rf"(?:未|没有|没)[\s曾]*{OPENED}")
OPENED_FOLLOWUP = re.compile(rf"(?:那(?:我)?|如果|假如)?(?:已经|已|刚|还没|没有|没|未)?{OPENED}"
                             r"(?:了|过|以后|之后|后)?(?:呢|还行吗|可以吗|怎么办)")
REFUND_BASIS_FOLLOWUP = re.compile(r"(?:那(?:么)?|所以)?(?P<basis>预估|预计|估算|实际|到账|已退|入账)"
                                  r"(?:的|金额|数额|那笔)?(?:呢|是多少|有多少|多少)?")
RECAP_ITEMS = re.compile(r"(?:请|麻烦)?(?:把|将)?(?:刚才(?:的)?|前面(?:的)?|这|那|前)"
                         r"([两二三四2-4])(?:个问题|项|条|轮)(?:的(?:答案|结果))?"
                         r"(?:请|能不能)?(?:一起|都|再)(?:给我|帮我)?(?:说|列|查|答|讲)(?:给我)?(?:一下|一遍|出来)?[呢吗吧啊]?")
SPEC_PREDICATE = r"(?:分别|各自|各)(?:是|为|有)?(?:多少|多[高长宽厚深重]|多久)"
BOTTLE_PART = r"(?:瓶身|壶身|杯身|瓶盖|壶盖|杯盖|盖子)"
CHARGE_TIME = re.compile(r"充(?:好|满|至满电).{0,6}(?:要|需要|得|花)?(?:多久|多长|几小时|时长)|多久.{0,5}充(?:好|满)")
MEASUREMENT_PROPERTIES = {"尺寸", "宽度", "内部宽度", "长度", "高度", "深度", "内部深度", "厚度", "孔径", "直径"}
FOLDED_THICKNESS = re.compile(r"(?:请问|帮我(?:查|看)(?:一下)?)?(?:(?:这|那)(?:个|件|款|把|台)?(?P<subject>[\u4e00-\u9fff]{0,10}?))?"
                              r"(?:折叠|折起来|折起|折好|收拢|收起)(?:以后|之后|后|状态下)?(?:的)?"
                              r"(?:整个|整体|外部|外廓)?(?:有)?(?:多厚|(?:外厚(?:度)?|厚度)(?:是|有)?多少)[呢啊呀]?")


def answer(text, source=None, *, url=None, title=None, method="facts"):
    result = dict(text=text, method=method)
    if source:
        result["source"] = source
    if url:
        result["url"] = url
    if title:
        result["title"] = title
    return result


def timestamp_text(value):
    if len(value) == 10:
        return value
    return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")


def money(cents):
    return f"¥{cents / 100:.2f}"


def field_text(datum):
    unit = datum.get("display_unit") or {
        "mm": "毫米", "cm": "厘米", "m": "米", "count": "件",
    }.get(datum["unit"], "")
    return str(datum["value"]) + (f" {unit}" if unit else "")


def issue_references(question):
    q = normalize("NFKC", question)
    return {value.upper() for value in REFERENCE.findall(q) if value.upper().startswith("MI-")} | {
        value.upper() for value in SUPPORT_REFERENCE.findall(q)
    }


def claim_references(question):
    q = normalize("NFKC", question)
    return {value.upper() for value in REFERENCE.findall(q) if value.upper().startswith(("MR-", "MX-"))} | {
        value.upper() for value in LEGACY_CLAIM.findall(q)
    }


def title_terms(name):
    terms = {name}
    title = re.split(r"[（(]", name, maxsplit=1)[0]
    for part in re.split(r"[\s·/：:－–—]+", title):
        part = re.sub(r"[一二三四五六七八九十\d]+(?:册|件|只|支|个)(?:组|套|装)$", "", part)
        if re.search(r"[\u3400-\u9fff]{4,}", part):
            terms.add(part)
    return {term.casefold() for term in terms if term}


def mentions_other_product(active, name, other):
    title = re.split(r"[（(]", other, maxsplit=1)[0].strip()
    ending = re.search(r"[\u3400-\u9fff]{3}$", title)
    shorthand = ending[0].casefold() if ending else ""
    return (any(term in active for term in title_terms(other) - title_terms(name) if term not in name.casefold())
            or shorthand and shorthand not in name.casefold() and re.search(rf"{re.escape(shorthand)}的", active))


def other_order_variant(question, line, siblings, labels):
    if not siblings:
        return False
    if re.search(r"(?:另(?:外)?一[个种款件只]|其[他它])(?:的)?(?:花色|尺码|规格|颜色|饰面|款式)", question):
        return True
    # Only use distinguishing attributes from variants actually on this order.
    current = purchase_specs(line, labels)
    distinct = {axis: set() for axis in current}
    for sibling in siblings:
        for axis, value in purchase_specs(sibling, labels).items():
            if axis in current and value != current[axis]:
                distinct[axis].add(value)
    for axis, others in distinct.items():
        if not others:
            continue
        if "尺码" in axis or "鞋码" in axis:
            for number in re.finditer(r"(?:尺码|鞋码)\s*([一二三四五六七八九十\d]+)|"
                                      r"([一二三四五六七八九十\d]+)\s*(?:号|码)(?=的?(?:[那这]一?)?[件款双条])", question):
                value = number[1] or number[2]
                digits = "一二三四五六七八九"
                if value in digits and len(value) == 1:
                    value = str(digits.index(value) + 1)
                if value in others:
                    return True
        # Match an explicit descriptor in a reference to an item or option;
        # colour words in an unrelated usage question do not select a variant.
        candidates = sorted(others | {current[axis]}, key=len, reverse=True)
        aliases = [re.escape(value.casefold()) for value in candidates if len(value) > 1]
        if not aliases:
            continue
        component = re.sub(r"(?:表面处理|饰面|配色|颜色|材质|尺寸|尺码)$", "", axis)
        nouns = [r"[这那]?[一两]?[款件只盏双个条本]", "这行", "那行", re.escape(axis)]
        if len(component) > 1:
            nouns.append(re.escape(component))
        for match in re.finditer("|".join(aliases), question):
            if match[0] != current[axis].casefold() and re.match(r"(?:的)?(?:" + "|".join(nouns) + ")",
                                                                  question[match.end():]):
                return True
    return False


def refs_error(order, line, text, labels):
    q = normalize("NFKC", text)
    sku, name = line["sku"], line["name"]
    references = {order["id"]} | {entry["id"] for key in ("returns", "exchanges", "issues")
                                   for entry in order[key] if entry["sku"] == sku}
    linked = REFERENCE.findall(q) + SUPPORT_REFERENCE.findall(q) + LEGACY_CLAIM.findall(q)
    owned = {reference.upper() for reference in references}
    if any(value.upper() not in owned for value in linked):
        return "问题里提到了当前商品行之外的订单或申请。请打开对应订单，再选择要核对的商品。"
    selected = {line[key].casefold() for key in ("sku", "product_id", "catalogue_sku") if line.get(key)}
    # In a correction, only the affirmative subject selects the product.
    active = re.sub(r"(?:^|[，,])(?:我|先)?(?:不是(?:问|说)?|不(?:看|查|问)|别(?:看|问))[^，,。？?]{1,45}[，,]"
                    r"(?=[^，,。？?])", "", q).casefold()
    others = [row for row in order["lines"] if row["sku"] != sku]
    if any(value.casefold() not in selected for value in ITEM_REFERENCE.findall(q)) or any(
            mentions_other_product(active, name, other["name"])
            for other in others if other["name"] != name):
        return "问题里提到了另一件商品。请先选择对应商品规格。"
    if other_order_variant(active, line, [row for row in others if row["name"] == name], labels):
        return "你问到同单的另一种规格。请先在本单中选择要核对的商品行。"
    return None


def quantity_unit(line):
    return line.get("unit") or ("份" if line.get("details") else "件")


def purchase_specs(line, labels):
    return {key: labels.get(key, {}).get(value, value) for key, value in line["attributes"].items()}


def specs_reply(line, topics, labels):
    name, attrs = line["name"], purchase_specs(line, labels)
    if topics and set(topics) <= {"颜色", "尺码"}:
        facts = []
        missing = 0
        for topic in topics:
            field = known_field(attrs, topic, "")
            axes = [field] if field else [key for key in attrs if (
                re.search(r"颜色|配色|色号|花色|饰面|外观|表面处理", key) if topic == "颜色"
                else re.search(r"尺码|鞋码|大小号", key))]
            if topic == "尺码" and not axes:
                edition = attrs.get("版本", "")
                if re.fullmatch(r"(?:[0-9]{1,3}(?:\.[05])?|[零一二三四五六七八九十]{1,4}|[SMLX]{1,4})\s*码", edition, re.I):
                    facts.append(f"成交规格记为 {edition}")
                    continue
            if axes:
                facts.extend(f"{key}为 {attrs[key]}" for key in axes)
            else:
                facts.append(f"成交记录未单列{topic}")
                missing += 1
        method = "missing" if missing == len(topics) else "partial" if missing else "facts"
        return answer(f"关于「{name}」，" + "，".join(facts) + "。", ORDER_RECORD, method=method)
    specs = "，".join(f"{key} {value}" for key, value in attrs.items())
    text = f"你买的是「{name}」"
    if specs:
        text += f"，{specs}"
    return answer(f"{text}，成交 {line['quantity']} {quantity_unit(line)}。", ORDER_RECORD)


def timeline_reply(order, line, question):
    reverse = [(kind, label) for kind, label, pattern in (
        ("return", "退件", RETURN_SHIPMENT), ("replacement", "换发", REPLACEMENT_SHIPMENT),
    ) if pattern.search(question)]
    named = {row["id"] for row in order.get("parcels", ()) if any(value.casefold() in question.casefold()
             for value in (row["id"], row["tracking"]) if value)}
    if re.search(r"运单|快递|物流|单号|包裹|查件", question):
        recognizable = {order["id"], line["sku"], line.get("product_id"), line.get("catalogue_sku"),
                        order.get("tracking")} | claim_references(question) | issue_references(question)
        for row in order.get("parcels", ()):
            recognizable.update((row["id"], row["tracking"]))
        for _, row in claim_records(order, line, question):
            recognizable.update((row.get(k) or {}).get("tracking") for k in ("return_handoff", "replacement_shipment"))
        known = {value.upper() for value in recognizable if value}
        for token in re.findall(r"(?<![A-Z0-9-])(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{5,}(?![A-Z0-9-])", question, re.I):
            if token.upper() not in known and not re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", token):
                return answer("所给编号未对应到当前订单可核对的包裹记录。请核对运单号。", "本商品行物流记录", method="missing")
    positions = list(PARCEL_POSITION.finditer(question))
    if positions:
        direction_names = {kind for kind, _ in reverse} or {"outbound"}
        choices = sorted((row for row in order.get("parcels", ()) if row["direction"] in direction_names
                          and any(item["line_id"] == line["sku"] for item in row["items"])), key=lambda row: row["ordinal"])
        selected = set()
        for position in positions:
            number, relative = position.groups()
            ordinal = (int(number) if number.isascii() else CLAIM_NUMBERS.get(number, 0)) if number else (
                1 if relative == "前" else len(choices))
            if not 1 <= ordinal <= len(choices) or len(direction_names) != 1:
                return answer("本商品行没有足够的逐包记录来对应所说的序号。请核对运单号。", "本商品行物流记录", method="missing")
            selected.add(choices[ordinal - 1]["id"])
        if named and named != selected:
            return answer("所给运单号和包裹序号没有对应到同一包裹，请核对。", "本商品行物流记录", method="missing")
        named = selected
    if named:
        matching = [row for row in order["parcels"] if row["id"] in named
                    and any(item["line_id"] == line["sku"] for item in row["items"])]
        direction_names = {kind for kind, _ in reverse} or ({"outbound"} if OUTBOUND_SHIPMENT.search(question) else set())
        if len(matching) != len(named) or direction_names and any(row["direction"] not in direction_names for row in matching):
            return answer("所给包裹与当前商品行或所问的寄送方向不符，请核对运单号。", "本商品行物流记录", method="missing")
        if not reverse:
            reverse = [(kind, label) for kind, label in (("return", "退件"), ("replacement", "换发"))
                       if any(row["direction"] == kind for row in matching)]
    if PARCEL_ALLOCATION.search(question):
        direction = reverse[0][0] if len(reverse) == 1 else "outbound"
        if len(reverse) > 1:
            return answer("请说明要核对退件包裹还是换发包裹的装载件数。", method="missing")
        return parcel_allocation(order, line, question, direction, named)
    if reverse:
        return answer("。".join(reverse_shipment(order, line, question, kind, label, named) for kind, label in reverse) + "。",
                      "本商品行退换物流记录")
    timeline = {event["label"]: timestamp_text(event["at"]) for event in order["timeline"] if event["at"]}
    location = order["delivery"]
    asked = [label for label, pattern in (
        ("提交订单", r"下单|拍下|提交|成交|买的|购买"), ("付款", r"付[款的钱了]|支付"),
        ("发货", r"发货|寄出|何时寄|哪天寄|什么时候寄"),
        ("派送", r"派送"),
        ("确认收货", r"签收|收货|收到|到货|送达|送来|送到|签[的了]|到的|到我|到手"),
    ) if re.search(pattern, question)]
    carrier = PARCEL_CARRIER.search(question)
    number = PARCEL_NUMBER.search(question) or carrier and "单号" in question
    destination = re.search(r"地址|收件人|收货点|送货地点|去哪(?!一?[天日号])|(?:寄到|送到|送去|寄往)哪(?!一?[天日号])", question)
    expected = re.search(r"预计|预估|大概.{0,5}(?:到|送)|还.{0,5}(?:多久|几天).{0,3}(?:到|送)", question)
    facts = []
    if expected and "确认收货" in asked and "确认收货" not in timeline:
        facts.append(f"订单状态为{order['status']}，目前没有可核实的预计送达时间")
        asked.remove("确认收货")
    if asked and not ((number or carrier or destination) and len(asked) == 1 and not re.search(r"时间|何时|哪天|什么时候", question)):
        facts.extend(f"{label}时间为 {timeline[label]}" if label in timeline else f"未查到{label}时间" for label in asked)
    if destination:
        facts.append(f"订单记录的收货点为{location['location']}" if location else "订单未记录收货点")
        if "收件人" in question:
            facts.append("记录未列个人姓名或联系方式")
    shipment = order.get("shipment") or {}
    parcels = [parcel for parcel in order.get("parcels", []) if parcel["direction"] == "outbound"
               and (not named or parcel["id"] in named)
               and any(item["line_id"] == line["sku"] for item in parcel["items"])]
    if parcels and "派送" in asked:
        dispatched = [(parcel["tracking"], next((event for event in reversed(parcel["events"])
                       if event["status"] == "派送中"), None)) for parcel in parcels]
        if any(event and event.get("actor") == "operator" for _, event in dispatched):
            facts = [fact for fact in facts if not fact.startswith(("派送时间", "未查到派送时间"))]
            facts.extend(f"{tracking} 的派送时间为 {timestamp_text(event.get('recorded_at') or event['date'])}"
                         if event else f"{tracking} 尚无派送记录" for tracking, event in dispatched)
    if parcels and ("确认收货" in asked and not re.search(r"整单|全单|所有|整笔",question)):
        facts = [fact for fact in facts if not fact.startswith(("确认收货","未查到确认收货"))]
        receipts = {parcel["tracking"]: [timestamp_text(event.get("recorded_at") or event["date"])
                                        for event in parcel["events"] if event["status"] == "顾客确认收货"]
                    for parcel in parcels}
        signed = {parcel["tracking"]: [event["date"] for event in parcel["events"] if event["status"] == "承运商记录妥投"]
                  for parcel in parcels}
        if any(receipts.values()):
            for tracking, dates in receipts.items():
                if dates:
                    facts.append(f"{tracking} 的顾客确认收货时间为 " + "、".join(dates))
                elif signed[tracking]:
                    facts.append(f"{tracking} 的承运商妥投日期为 " + "、".join(signed[tracking]))
                else:
                    facts.append(f"{tracking} 尚无签收记录")
        elif len(named) > 1 or len(parcels) > 1 and re.search(r"分别|各|每(?:票|箱|个包裹)", question):
            facts.extend(f"{tracking} 的签收日期为 " + "、".join(dates) if dates else f"{tracking} 尚无签收记录"
                         for tracking, dates in signed.items())
        else:
            dates = sorted({date for recorded in signed.values() for date in recorded})
            facts.append("本商品的包裹签收日期为 " + "、".join(dates) if dates else "本商品尚无包裹签收记录")
    if parcels and (number or not asked and not destination and not carrier):
        for parcel in parcels:
            latest = parcel["events"][-1] if parcel["events"] else None
            status = f"，{timestamp_text(latest.get('recorded_at') or latest['date'])} {latest['status']}" if latest else ""
            facts.append(f"本商品的包裹运单 {parcel['tracking']}{status}")
    elif number:
        tracking = shipment.get("tracking") or order.get("tracking")
        facts.append(f"商城运单号为 {tracking}" if tracking and not order.get("parcels")
                     else "未查到本商品的商城运单号")
    if carrier:
        carriers = list(dict.fromkeys(parcel["carrier"] for parcel in parcels if parcel.get("carrier")))
        if not parcels and shipment.get("carrier"):
            carriers.append(shipment["carrier"])
        facts.append("承运商为 " + "、".join(carriers) if carriers else "本商品物流记录未列承运商")
    if not facts:
        facts = [f"订单状态为{order['status']}"] + [f"{label} {date}" for label, date in timeline.items()]
    return answer("，".join(facts) + "。", "订单物流与时间记录")


def parcel_allocation(order, line, question, direction, named):
    source = "本商品行包裹装箱记录"
    label = {"outbound": "原发", "return": "退件", "replacement": "换发"}[direction]
    listed = order.get("parcels", ())
    if claim_references(question):
        entries, _ = select_claims(order, line, question)
        key = "return_handoff" if direction == "return" else "replacement_shipment"
        tracked = {(record.get(key) or {}).get("tracking") for _, record in entries}
        listed = [row for row in listed if direction != "outbound" and row["tracking"] in tracked]
    found = []
    for row in listed:
        if row["direction"] != direction or named and row["id"] not in named:
            continue
        quantity = sum(item["quantity"] for item in row["items"] if item["line_id"] == line["sku"])
        if quantity:
            found.append(f"{row['tracking']} 对应本商品 {quantity} {quantity_unit(line)}")
    if found:
        return answer(f"本商品在所查范围内列入 {len(found)} 个{label}包裹。" + "；".join(found) + "。", source)
    return answer(f"当前商品行未列可核对的{label}逐包装箱明细，无法确认实际箱数或每箱件数。", source, method="missing")


def shipment_followup(question, previous, order):
    """Resolve a short request for another fact about the preceding shipment."""
    if not re.match(r"^(?:那|这(?:个(?!商品|产品)|串|票|单)|哪家|几号签|哪个号)", question) or len(question) > 45:
        return None, None
    bare_number = re.search(r"^(?:那|这)(?:个|串|一串)?号", question)
    def fields(text):
        return [label for label, found in (
            ("逐包件数", PARCEL_ALLOCATION.search(text)), ("运单号", PARCEL_NUMBER.search(text)),
            ("承运商", PARCEL_CARRIER.search(text)), ("签收日期", DELIVERY_EVENT.search(text)),
        ) if found]

    def directions(text):
        return {label for label, pattern in (("退件", RETURN_SHIPMENT), ("换发", REPLACEMENT_SHIPMENT),
                                             ("原发", OUTBOUND_SHIPMENT)) if pattern.search(text)}

    requested = fields(question)
    if bare_number:
        requested.append("运单号")
    current = directions(question)
    if not (requested or current) or len(split_questions(question)) != 1:
        return None, None
    history = [clause for clause in split_questions(previous or "") if
               rule_route(clause) == "timeline" and (fields(clause) or directions(clause) or
                                                       re.search(r"包裹|快递|物流|送货|派送", clause))]
    if not history:
        return (None, "想核对哪个号码？可以说明订单号、原发运单号或退换运单号。") if bare_number else (None, None)
    candidates = set().union(*(directions(clause) or {"原发"} for clause in history))
    if not current and (len(candidates) != 1 or bare_number and re.search(r"订单号|申请号|工单号", previous)):
        return None, "前面提到了不止一项记录。请说明要查原发、退件还是换发包裹，以及要核对的信息。"
    if len(current) > 1:
        return None, None
    direction = next(iter(current or candidates))
    related = [clause for clause in history if direction in (directions(clause) or {"原发"})]
    if not requested:
        requested = list(dict.fromkeys(field for clause in related or history for field in fields(clause)))
    if not requested:
        return None, None
    # Keep an explicitly selected application or parcel when the direction stays the same.
    context = " ".join(related)
    ids = claim_references(context)
    positions = list(PARCEL_POSITION.finditer(question)) or PARCEL_POSITION.finditer(context)
    ids.update(position[0] for position in positions)
    for parcel in order.get("parcels", ()):
        if parcel["tracking"].casefold() in context.casefold():
            ids.add(parcel["tracking"])
    if "逐包件数" in requested:
        topic = question if PARCEL_ALLOCATION.search(question) else "各箱装了多少件"
    else:
        topic = "和".join(dict.fromkeys(requested))
    return " ".join((direction + "包裹" + topic, *sorted(ids))).strip(), None


def reverse_shipment(order, line, question, direction, label, named=()):
    return_leg = direction == "return"
    recorded_claims, scoped = select_claims(order, line, question, kind=None if return_leg else "换货")
    records = [entry for _, entry in recorded_claims]
    parcels = [parcel for parcel in order.get("parcels", ()) if not scoped and parcel["direction"] == direction
               and (not named or parcel["id"] in named)
               and any(item["line_id"] == line["sku"] for item in parcel["items"])]
    key = "return_handoff" if return_leg else "replacement_shipment"
    shipments = [entry[key] for entry in records if entry.get(key)]
    if named:
        shipments = [entry for entry in shipments if any(entry.get("tracking") == parcel["tracking"] for parcel in parcels)]
    tracking = [parcel["tracking"] for parcel in parcels]
    details = [f"{parcel['tracking']}（{parcel['events'][-1]['date']} {parcel['events'][-1]['status']}）"
               if parcel["events"] else parcel["tracking"] for parcel in parcels]
    details.extend(((shipment["carrier"] + " ") if shipment.get("carrier") else "") + shipment["tracking"]
                   for shipment in shipments if shipment.get("tracking") and shipment["tracking"] not in tracking)
    facts = [f"本商品{label}运单为 " + "、".join(dict.fromkeys(details)) if details else
             f"本商品尚未查到{label}运单"]
    if PARCEL_CARRIER.search(question):
        carriers = list(dict.fromkeys(row["carrier"] for row in [*parcels, *shipments] if row.get("carrier")))
        facts.append(f"{label}承运商为 " + "、".join(carriers) if carriers else f"{label}物流记录未列承运商")
    if DELIVERY_EVENT.search(question):
        events = [event for parcel in parcels for event in parcel["events"]]
        carrier_dates = [event["date"] for event in events if event["status"] == "承运商记录妥投"]
        if return_leg:
            warehouse_dates = [event["date"] for event in events if event["status"] == "仓库实收"]
            warehouse_dates.extend(timestamp_text(event["at"]) for record in records for event in record["timeline"]
                                   if event["action"] == "receive" and event.get("quantity_received", 0) > 0)
            milestones = [("退件承运商妥投", carrier_dates), ("退件仓库实收", warehouse_dates)]
        else:
            confirmed = [timestamp_text(row["delivered_at"]) for row in shipments if row.get("delivered_at")]
            milestones = [("换发承运商妥投", carrier_dates), ("换发签收核实", confirmed)]
        facts.extend(f"{stage}记录为 " + "、".join(sorted(set(dates))) for stage, dates in milestones if dates)
        if not any(dates for _, dates in milestones):
            facts.append(f"尚未查到{label}签收记录")
    elif re.search(r"发出|发货|揽收", question):
        pickup = [event["date"] for parcel in parcels for event in parcel["events"] if event["status"] == "已揽收"]
        if pickup:
            facts.append(f"{label}揽收日期为 " + "、".join(sorted(set(pickup))))
        elif return_leg:
            facts.append("未查到退件揽收记录")
        else:
            dispatched = [timestamp_text(row["dispatched_at"]) for row in shipments if row.get("dispatched_at")]
            facts.append("换发登记发出时间为 " + "、".join(sorted(set(dispatched))) if dispatched else "未查到换发记录")
    return "，".join(facts)


def bill_reply(order, line, question, scope=None):
    if scope == "支付流水" or re.search(r"银行|支付宝|微信|第三方|流水", question):
        return answer("这笔商城订单没有银行或支付平台的流水号。可核对订单内记录的成交金额。", ORDER_RECORD)
    unit_purchase = re.search(r"(?:买|拍|订)(?:了)?一[件套盒双瓶份]", question)
    explicit_order = ORDER_COST.search(question) or ORDER_TOTAL.search(question)
    line_scope = not ORDER_TOTAL.search(question) and (
        scope == "商品行账单" or ITEM_COST.search(question)
        or (LINE_COST.search(question) or unit_purchase) and not explicit_order)
    if line_scope:
        if line["subtotal_cents"] is None:
            return answer("这件商品的成交记录未列金额。", ORDER_RECORD)
        text = (f"「{line['name']}」成交单价 {money(line['unit_price_cents'])}，"
                f"{line['quantity']} {quantity_unit(line)}，本行合计 {money(line['subtotal_cents'])}。")
    else:
        if order["total_cents"] is None:
            return answer(f"订单 {order['id']} 未记录可核对的整单金额。", ORDER_RECORD)
        text = f"订单 {order['id']} 的商城成交合计为 {money(order['total_cents'])}。"
        if not explicit_order and not scope and line["subtotal_cents"] is not None:
            text = f"这件商品所在行实付 {money(line['subtotal_cents'])}。"+text
        elif re.search(r"明细|分项|分别|每[件行款]", question):
            amounts = [f"{row['name']} × {row['quantity']} " +
                       ("金额未列" if row["subtotal_cents"] is None else money(row["subtotal_cents"]))
                       for row in order["lines"] if row["quantity"] > 0]
            text += "各商品行金额为 " + "、".join(amounts) + "。"
    return answer(text, ORDER_RECORD)


def order_summary(order, line, labels):
    bought = [row for row in order["lines"] if row["quantity"] > 0]
    count = len(bought)
    total = f"，成交合计 {money(order['total_cents'])}" if order["total_cents"] is not None else ""
    received = next((timestamp_text(entry["at"]) for entry in order["timeline"]
                     if entry["label"] == "确认收货" and entry["at"]), None)
    when = f"，{received} 确认收货" if received else ""
    headline = f"订单 {order['id']} {order['status']}{when}，含 {count} 个商品行{total}。"
    if count > 1:
        items = "、".join(f"{row['name']} × {row['quantity']}" for row in bought[:4])
        headline += f"订单商品有 {items}" + (" 等。" if count > 4 else "。")
    return answer(headline + specs_reply(line, (), labels)["text"], ORDER_RECORD, title="订单概况")


def selected_service(question):
    return "exchange" if re.search(r"换(?:货|新)|换一[件个]", question) and not re.search(r"退货|退换", question) else "return"


def service_name(question):
    if re.search(r"退换|退货和换货|换货和退货", question):
        return "退换"
    return "换货" if selected_service(question) == "exchange" else "退货"


def preceding_service(clauses):
    names = {service_name(clause) for clause in clauses
             if rule_route(clause) in {"return_rules", "return_count", "return_steps"}}
    if len(names) == 1:
        return names.pop()


def policy_reply(policy, unit, kind, question):
    label = "退货" if kind == "return" else "换货"
    parts = []
    if policy["signed_on"]:
        parts.append(f"这件商品记录的签收日期为 {policy['signed_on']}。")
    if policy["deadline"]:
        timing = "仍在" if policy["as_of"] <= policy["deadline"] else "已超出"
        parts.insert(0,f"按商城业务日期 {policy['as_of']} 核对，这件商品{timing}{label}期限。")
        parts.append(f"本单{label}截止日为 {policy['deadline']}（含当天）。")
    if policy["requires_unopened"]:
        parts.append("本条款要求商品保持未拆封。")
        if re.search(OPENED, question) and not UNOPENED.search(question):
            parts.append(f"按所述拆封状态，无法通过这项自助{label}申请。若有质量问题，可在该商品下登记。")
            parts.extend(policy["reasons"])
            return answer("".join(parts), policy["policy"] or "本商品行售后条件", title=f"{label}受理条件")
    if policy["eligible"]:
        parts.append(f"符合条件时还可申请 {policy['available_quantity']} {unit}，提交后由管理员核实。")
    else:
        parts.extend(policy["reasons"])
    return answer("".join(parts), policy["policy"] or "本商品行售后条件", title=f"{label}受理条件")


def return_rules(order, line, remaining, unit, question):
    kind=selected_service(question)
    if line.get("service"):
        kinds=("return","exchange") if service_name(question) == "退换" else (kind,)
        return [policy_reply(line["service"][key],unit,key,question) for key in kinds]

    exchange = kind == "exchange"
    service = "换货" if exchange else "退货"
    text = f"商城须确认收货后才能申请{service}。订单取消、规格不属于本单或该规格剩余可申请数量为 0 时，无法提交。"
    text += f"商城没有为这笔订单设置固定的{service}截止日。"
    if re.search(r"拆封|开封|拆[开过掉]|包装|外箱|用过|使用过|穿过|洗过|启封|打开过|撕掉", question):
        text += "拆封或使用过的情况由管理员核实，商城未设统一的拆封禁退条件。请在申请中写明实物和包装情况。"
    if exchange:
        text += "换货审核会核实商品问题及调换条件。"
    if order["stage"] != "received":
        text += f"当前订单状态为{order['status']}。确认收货后可在本单重新核对。"
    elif remaining:
        text += f"这件商品已收货，当前还可申请 {remaining} {unit}，提交后由管理员审核。批准后再按申请指引寄回。"
    else:
        text += "这件商品的可申请数量已用完，可以查看本商品行的已提交记录。"
    if WHEN.search(question):
        received = next((timestamp_text(step["at"]) for step in order["timeline"]
                         if step["label"] == "确认收货" and step["at"]), None)
        if received:
            text += f"订单记录的确认收货时间为 {received}。"
    return [answer(text, "商城退换申请规则与本商品行记录", title="退换受理条件")]


def claim_records(order, line, question):
    claim_ids = claim_references(question)
    return [(label, entry) for key, label in (("returns", "退货"), ("exchanges", "换货"))
            for entry in order[key] if entry["sku"] == line["sku"] and (not claim_ids or entry["id"].upper() in claim_ids)]


CLAIM_DATE = re.compile(r"(?:(\d{4})[年/-])?(\d{1,2})[月/-](\d{1,2})(?:[日号])?(?!\d)")
CLAIM_POSITION = re.compile(r"第\s*([一二三四五六七八九十\d]+)\s*[笔次]|"
                            r"(最早|较早|最初|最后|最近|最新|上一次|上一笔)(?=的?那?[一笔次]|.{0,5}(?:提交|发起|更新|申请|退货|换货)|$)")
CLAIM_NUMBERS = {char: i for i, char in enumerate("一二三四五六七八九十", 1)}
SINGULAR_CLAIM = re.compile(r"[这那]一?笔(?:申请|退货|换货|退款)|(?:申请|退货|换货)(?:中的|里)?[这那]一?笔|另(?:一)?笔(?:申请|退货|换货|退款)")


def select_claims(order, line, question, *, kind=None):
    """Select only records of the owned line. Chronology uses submission unless updates are requested."""
    question = normalize("NFKC", question)
    records = claim_records(order, line, question)
    kinds = {label for label in ("退货", "换货") if label in question}
    if len(kinds) == 1 and "退换" not in question:
        requested = kinds.pop()
        if kind and kind != requested:
            return [], True
        kind = requested
    if kind:
        records = [(label, row) for label, row in records if label == kind]
    by_update = bool(re.search(r"(?:最近|最新|最早|最后).{0,3}更新|按更新时间", question))
    key = "updated_at" if by_update else "created"
    # Each storefront claim array arrives newest-first by insertion order. The
    # relative order across the two arrays is not retained by the order view.
    records.reverse()
    records.sort(key=lambda pair: pair[1][key])
    # Do not treat numeric fragments of application IDs as dates.
    description = REFERENCE.sub("", LEGACY_CLAIM.sub("", question))
    dates = CLAIM_DATE.findall(description) if re.search(r"申请|提交|发起|更新|办理的", description) else []
    if dates:
        field = "updated_at" if "更新的" in description else "created"
        def date_matches(row):
            date = row[field][:10]
            return any((not year or date[:4] == year) and date[5:] == f"{int(month):02}-{int(day):02}"
                       for year, month, day in dates)
        records = [record for record in records if date_matches(record[1])]
    positions = list(CLAIM_POSITION.finditer(description)) if re.search(r"申请|提交|发起|售后|退货|换货|退换", description) else []
    if positions:
        # Tied timestamps (including date-only legacy data) cannot identify a unique application.
        chosen = set()
        for position in positions:
            number, relative = position.groups()
            if number:
                ordinal = int(number) if number.isascii() else CLAIM_NUMBERS.get(number, 0)
            else:
                ordinal = 1 if relative in ("最早", "较早", "最初") else len(records)
            if 1 <= ordinal <= len(records):
                label, entry = records[ordinal - 1]
                tied = [(kind, row) for kind, row in records if row[key] == entry[key]]
                if key == "created" and order["id"].startswith("MO-") and all(kind == label for kind, _ in tied):
                    chosen.add(entry["id"])
                else:
                    chosen.update(row["id"] for _, row in tied)
        records = [record for record in records if record[1]["id"] in chosen]
    return records, bool(claim_references(question) or dates or positions)


def progress_reply(order, line, question):
    records, _ = select_claims(order, line, question)
    duration_note = "商城没有设定固定审核时长，以实际处理记录为准。" if re.search(r"多久|几天|多长时间|多久能批",
                                                                                         question) else ""
    if not records:
        return answer("当前商品行未查到相应的退换申请。" + duration_note + "可在本商品行打开退换入口办理。", RETURN_RECORD)
    notes = [f"当前条件对应 {len(records)} 笔申请，按记录逐笔列出。"] if len(records) > 1 else []
    for label, entry in reversed(records):
        status = CLAIM_STATES.get(entry["status"], "状态未列明")
        if entry["status"] == "cancelled":
            actions = {event.get("action") for event in entry.get("timeline", ())}
            if "close_unshipped" in actions:
                status = "商家已核实商品未退回并关闭申请"
            elif actions & {"cancel", "withdraw"}:
                status = "顾客已撤回申请"
        elif entry["status"] == "approved" and 0 < entry.get("received_quantity", 0) < entry["quantity"]:
            status = f"仓库已部分实收 {entry['received_quantity']} / {entry['quantity']} {quantity_unit(line)}"
        elif entry["status"] == "approved" and entry.get("return_handoff"):
            status = "已登记寄回，待仓库确认"
        if entry["status"] == "completed":
            status = "商城退款已记账" if label == "退货" else "换货已签收"
        notes.append(f"{label}申请（{entry['id']}）{status}，申请 {entry['quantity']} {quantity_unit(line)}，"
                     f"提交于 {timestamp_text(entry['created'])}，更新于 {timestamp_text(entry['updated_at'])}。")
    return answer("".join(notes) + duration_note, RETURN_RECORD, title="售后处理进度")


def claim_detail_reply(order, line, question, fields):
    # A return mailing address describes the direction of travel for either
    # kind of application. It does not change an exchange into a refund case.
    selector = re.sub(r"退货(?=地址|收件人|电话|地点|运单)", "退件", question)
    records, _ = select_claims(order, line, selector)
    parts = []
    for field in fields:
        if field == "outbound_destination":
            parts.append(timeline_reply(order, line, "原单收货地址"))
            continue
        if field == "destination":
            parts.append(answer("当前退换资料未列商家的退件街道地址、收件人或电话。请在交寄前向商家确认收件信息。"
                                "原单收货点是买家收货地点。", "本商品行退件交接记录", method="missing"))
            continue
        if not records:
            parts.append(answer("当前商品行未查到符合所指条件的退换申请，无法核对这项记录。", RETURN_RECORD, method="missing"))
            continue
        for kind, record in reversed(records):
            label = f"{kind}申请 {record['id']}"
            if field == "reason":
                reason = record.get("reason")
                parts.append(answer(f"{label}中，顾客填写的申请原因为「{reason}」。" if reason else f"{label}未列申请原因。",
                                    "顾客提交的退换申请", method="facts" if reason else "missing"))
            elif field == "review":
                actions = {"approve", "reject", "flag_dispute", "clear_dispute", "close_unshipped"}
                if re.search(r"拒|驳回|没.{0,4}通过|未.{0,3}通过|不.{0,3}通过|没同意", question):
                    actions = {"reject"}
                elif re.search(r"关闭|未退回", question):
                    actions = {"close_unshipped"}
                notes = [row for row in record.get("timeline", ()) if row.get("action") in actions and row.get("note")]
                if notes:
                    step = notes[-1]
                    text = f"{label}的商家审核记录（{timestamp_text(step['at'])}）写明「{step['note']}」。"
                else:
                    text = f"{label}未查到对应的商家审核说明。"
                parts.append(answer(text, "商家审核记录", method="facts" if notes else "missing"))
            elif field == "attachments":
                parts.append(answer(f"{label}的申请记录未列可核对的照片、视频或附件清单。", RETURN_RECORD, method="missing"))
            elif field == "handoff":
                handoff = record.get("return_handoff") or {}
                mode = handoff.get("mode")
                if mode == "courier":
                    text = f"{label}当前登记为快递交寄，承运方为 {handoff['carrier']}，退件运单为 {handoff['tracking']}。"
                elif mode in {"counter", "dropoff"}:
                    text = f"{label}当前登记为当面交回，未登记快递运单。"
                else:
                    text = f"{label}暂未登记退件交接方式。"
                parts.append(answer(text, "顾客退件交接登记", method="facts" if mode else "missing"))
    return parts


def refund_reply(order, line, question, *, estimate=False):
    matches, scoped = select_claims(order, line, question, kind="退货")
    records = [record for _, record in matches]
    exchange_ids = [row["id"] for label, row in claim_records(order, line, question)
                    if label == "换货"] if claim_references(question) else []
    exchange_note = ("所指的 " + "、".join(exchange_ids) + " 为换货申请，未查到对应的退货退款账簿。") if exchange_ids else ""
    if scoped and not records:
        return answer(exchange_note or "当前商品行未查到符合所指编号、日期或顺序的退货申请，无法按该申请核对退款金额。",
                      "本商品行退货账簿", method="missing")
    if len(records) > 1 and not claim_references(question) and SINGULAR_CLAIM.search(question):
        return answer("本商品行有多笔符合条件的退货申请，请指定要核对的申请号：" +
                      "、".join(record["id"] for record in reversed(records)) + "。", RETURN_RECORD, method="missing")
    entries = [entry for record in records for entry in record.get("ledger", ()) if entry["kind"] == "refund"]
    if not estimate:
        individual = scoped or re.search(r"分别|各[自笔]|逐笔|每一?笔", question)
        if individual and records:
            notes = []
            for record in records:
                ledger = [entry for entry in record.get("ledger", ()) if entry["kind"] == "refund"]
                amount = money(sum(entry["amount_cents"] for entry in ledger))
                status = f"商城退款账簿已记账 {amount}" if ledger else "没有已记录的商城退款"
                if WHEN.search(question):
                    status += ("，最近记账时间为 " + timestamp_text(max(entry["at"] for entry in ledger))
                               if ledger else "，尚无可核对的记账时间")
                notes.append(f"退货申请 {record['id']}：{status}。")
            if len(records) > 1 and entries and re.search(r"合计|总共|加起来|一共", question):
                notes.append(f"所选申请的商城退款账簿合计 {money(sum(entry['amount_cents'] for entry in entries))}。")
            return answer("".join(notes) + exchange_note + "外部支付渠道的到账情况需在原支付渠道核对。", "本商品行退货账簿")
        total = sum(entry["amount_cents"] for entry in entries)
        if entries:
            latest = max(entries, key=lambda entry: entry["at"])
            text = (f"「{line['name']}」的商城退款账簿记录合计 {money(total)}，"
                    f"最近一笔记账时间为 {timestamp_text(latest['at'])}。")
        else:
            text = f"「{line['name']}」目前没有已记录的商城退款。"
            if records:
                text += "最近申请状态为" + CLAIM_STATES.get(records[-1]["status"], "待确认") + "。"
            if re.search(r"多久|哪天|何时|什么时候|几天", question):
                text += "申请记录未提供预计退款时间。"
        return answer(text + "外部支付渠道的到账情况需在原支付渠道核对。", "本商品行退货账簿")
    quoted = records if scoped else [record for record in records if record["status"] in
                                     {"submitted", "approved", "received", "inspection_hold"}]
    if quoted:
        text = "".join(f"退货申请 {record['id']} 按 {record['quantity']} {quantity_unit(line)}"
                       + (f"预估 {money(record['refund_cents'])}。" if record["refund_cents"] is not None else "，未列预估金额。")
                       for record in quoted) + "实际退款由仓库核对实收数量后记账。"
    elif line["unit_price_cents"] is not None:
        text = f"若退回 1 {quantity_unit(line)}并审核通过，按成交单价估算为 {money(line['unit_price_cents'])}。实际以退款账簿为准。"
    else:
        text = "订单未列成交单价，无法预估退款金额。"
    return answer(text + exchange_note, "本商品行成交金额与退货申请")


def issue_reply(order, line, question, *, progress, references):
    if not progress:
        return [answer(f"可在「{line['name']}」下方登记收货问题，注明实收情况和涉及数量。")]
    source = "本商品行收货问题记录"
    records = [entry for entry in order["issues"] if entry["sku"] == line["sku"]
               and (not references or entry["id"].upper() in references)]
    kinds = {key for key, pattern in ISSUE_KINDS.items() if pattern.search(question)}
    if kinds and not references:
        records = [entry for entry in records if entry["issue"] in kinds]
    if references and len(records) == 1 and kinds and records[0]["issue"] in ISSUE_NAMES and records[0]["issue"] not in kinds:
        item = records[0]
        return [answer(f"工单 {item['id']} 登记的类型为「{ISSUE_NAMES[item['issue']]}」。请核对要查的工单号或问题类型。", source)]
    states = {"submitted": "待处理", "reviewing": "处理中", "resolved": "已处理", "withdrawn": "已撤回"}
    if not records:
        return [answer("当前商品行未查到符合条件的收货问题记录。" if kinds else "当前商品行未查到已登记的收货问题。",
                       source, method="missing")]
    fields = issue_fields(question)
    if not (fields or kinds or references):
        records = records[:1]
    if not fields:
        label = "收货问题记录" if references or kinds else "最近的收货问题记录"
        return [answer("".join(f"{label} {item['id']}，状态为{states.get(item['status'], '请打开记录查看')}。"
                               for item in records), source)]
    parts = []
    for item in records:
        label = f"收货问题 {item['id']}"
        for field in fields:
            if field == "submitted_at":
                parts.append(answer(f"{label}登记于 {timestamp_text(item['created'])}。", source))
            elif field == "report":
                summary = item.get("summary")
                parts.append(answer(f"{label}的顾客登记写明「{summary}」。" if summary else f"{label}未列顾客说明。",
                                    "顾客收货问题登记", method="facts" if summary else "missing"))
            elif field == "shipment":
                parts.append(answer(f"{label}的工单未列可核实的补寄运单或交运记录。", source, method="missing"))
            else:
                statuses = {"reviewing", "resolved"} if field == "reply" else {field}
                stage = {"reviewing": "受理", "resolved": "结案", "reply": "处理"}[field]
                events = [event for event in item.get("events", ()) if event.get("status") in statuses]
                if events:
                    event = events[-1]
                    note = f"写明「{event['note']}」" if event.get("note") else "未列文字备注"
                    parts.append(answer(f"{label}的商家{stage}记录（{timestamp_text(event['at'])}，"
                                        f"{states[event['status']]}）{note}。", "商家收货问题处理记录",
                                        method="facts" if event.get("note") or WHEN.search(question) else "missing"))
                else:
                    parts.append(answer(f"{label}当前状态为{states.get(item['status'], '待核对')}，未查到商家{stage}记录。",
                                        "商家收货问题处理记录", method="missing"))
    return parts


GUIDE_CUES = {
    "电池续航": re.compile(r"续航|能(?:用|亮|撑|点亮)多久|(?:离线|不插电|拔(?:了线|掉)|满电|充满(?:后|电后)?|电池|没插座|不用插头|不接电|无线使用)"
                       r".{0,12}(?:多久|时长|多长时间|几[个小时天]|一晚|一天)|(?:能|可).{0,4}(?:点亮|亮|撑).{0,5}(?:小时|一晚上)"),
    "充电接法": re.compile(r"怎么.{0,4}充电|如何充|充电|插电|接线|接电|电源接口|USB|(?:哪里|哪儿|哪边)插|插[在哪]|充[满好]|充.{0,6}(?:小时|多久|多长|满)", re.I),
    "触控调光": re.compile(r"开关|调光|亮度|调亮|调暗|切换.{0,4}(?:档|档位)|(?:怎么|如何|怎样)(?:开|关|点亮|熄灭)|触[控摸]|(?:亮|暗)一点"),
    "调节灯高": re.compile(r"(?:调|升|抬|放|降).{0,4}(?:高|低|高度)|(?:调|升).{0,4}上下|灯头.{0,6}(?:移动|往上|往下)|灯高|移动.{0,4}(?:灯头|罩)"),
    "开箱安装": re.compile(r"安装|组装|怎么装|接到底座|从.{0,8}(?:第一|上手|点亮)"),
    "防护等级": re.compile(r"防水|防护等级|雨淋|淋雨|淋湿|IP\s*(?:20|54)|(?:户外|室外).{0,4}(?:能|可)", re.I),
    "照明参数": re.compile(r"光通量|流明|色温|(?:照明|灯.{0,2}|LED).{0,3}功率|(?:工作|灯).{0,4}(?:多少|几)瓦", re.I),
    "电量指示": re.compile(r"(?:红|指示|琥珀色)(?:色)?灯|电量指示|充满.{0,5}(?:什么颜色|怎么看|灯)|如何知道.{0,4}充满"),
    "随附部件": re.compile(r"包装清单|配件|标配|随附|随[盒箱]|部件都|盒[子内里]|送.{0,3}(?:线|适配器|电源|充电器)|(?:配|带|附).{0,4}(?:线|适配器|电源|充电器)|开箱.{0,5}(?:清点|检查|什么|哪些|有)"),
}
GUIDE_CONSTRAINT = re.compile(r"保修|质保|额定|拆修|维修|故障|更换.{0,5}(?:电池|灯泡|配件)|通用|第三方|"
                              r"兼容|(?:支持|能用|可以用|能不能用|能不能接|能不能插|能接|可用).{0,6}(?:\d+\s*[Ww瓦]|快充|PD|雷电)|"
                              r"电池容量|多少毫安|亮度.{0,5}(?:百分比|具体档|什么数值)")
OVERVIEW = re.compile(r"归纳|小结|概括|总结|梳理|有些什么用法|简单介绍|介绍[一下下点]|怎么用|如何用|怎样用|怎么操作|如何操作|"
                      r"使用方法|怎么使用|怎么上手|从.{0,8}(?:第一|上手|点亮)|使用要点|"
                      r"(?:商品介绍|商品说明|产品说明|使用说明|说明书)(?:有吗|是什么|在哪里|吗|呢)?$")
CAPTION = {"manual": "品牌使用说明书", "specification": "品牌规格表"}
SOURCE_TOPICS = {"成交金额": "金额", "价格": "金额", "签收时间": "签收", "操作步骤": "商品", "使用方法": "商品"}


def brand_passage(intro, question, lane):
    # A brand introduction can explain how something works. A related passage
    # alone cannot establish a requested measurement, compatibility or limit.
    if (not intro or GUIDE_CONSTRAINT.search(question) or
            re.search(r"温度|水温|几度|多少度|多久|多粗|多细|力矩|扭矩|上限|下限|最[多少高低大小]|"
                      r"防水|承重|售后|保证|保质|适配|安全|说明书原文|维修|拆解|洗碗机|机洗|手洗|消毒|"
                      r"\d", question)):
        return None
    # Keep short adjacent statements together so an action keeps its conditions.
    passages = [intro] if len(intro) <= 120 else [text.strip() for text in re.split(r"(?<=[。！？])", intro) if text.strip()]
    options = {f"商品介绍第{i}段": passage for i, passage in enumerate(passages[:8], 1)}
    choices = {**options, "缺少所问说明": "品牌没有交代所问方法、条件、配件或数量，需要另查资料"}
    chosen = rank(lane, question, choices, scope="当前商品的品牌介绍", acceptance=(-3.7, 2.5))
    return options.get(chosen)


def cited_topic(part):
    if part.get("source") == ORDER_RECORD and "¥" in part["text"]:
        return "金额"
    if part.get("source") == "订单物流与时间记录" and re.search(r"签收|确认收货", part["text"]):
        return "签收"
    if part.get("url") or part.get("source") == "成交商品资料":
        return "商品"
    return None


def guide_reply(guide, question, lane, *, overview, search):
    sections = guide["sections"]
    allowed = not GUIDE_CONSTRAINT.search(question)
    chosen = [key for key, pattern in GUIDE_CUES.items() if allowed and key in sections and pattern.search(question)]
    if allowed and CHARGE_TIME.search(question) and "充电接法" in sections:
        if "电池续航" in chosen and not re.search(r"续航|(?:用|亮|点亮|撑)多久", question):
            chosen.remove("电池续航")
        if "充电接法" not in chosen:
            chosen.append("充电接法")
    if "电池续航" in chosen and "充电接法" in chosen and not re.search(
            r"怎么充|如何充|接法|哪里插|什么线|充电.{0,5}(?:多久|多长|几小时)", question):
        chosen.remove("充电接法")
    if "电池续航" in chosen and "触控调光" in chosen and not re.search(
            r"怎么调|如何调|能调|可以调|调光|调[亮暗]|开关", question):
        chosen.remove("触控调光")
    if "电量指示" in chosen and "充电接法" in chosen and not re.search(r"怎么充|如何充|接法|插|多久|多长", question):
        chosen.remove("充电接法")
    method = "facts"
    if overview and (not chosen or chosen == ["开箱安装"] and re.search(r"上手|第一次|点亮", question)) and allowed:
        chosen = guide["overview"]
    if not chosen and allowed:
        if search:
            descriptions = {key: section["about"] for key, section in sections.items()}
            descriptions["其他内容"] = "说明书没有这项细节，如维修、保修、尺寸、重量、色温、外观配色或订单问题"
            key = rank(lane, question, descriptions, scope="同规格商品说明章节", acceptance=(-4.3, 1.2))
            if key in sections:
                chosen = [key]
                method = "model"
    return [answer(sections[key]["text"], CAPTION[sections[key]["source"]],
                   url=guide[sections[key]["source"]], title=key, method=method) for key in chosen]


def folded_thickness_field(question, name, fields):
    # Room-placement context does not identify any additional measurement axis.
    question = re.sub(r"^(?:我)?(?:想|打算|准备)(?:塞|放|收)在?[^，,]+[，,]\s*", "", question)
    match = FOLDED_THICKNESS.fullmatch(question)
    if not match:
        return None
    subject = match["subject"] or ""
    if subject not in {"", "商品", "东西", "产品"} and subject.removesuffix("子") not in name:
        generic = re.fullmatch(r"(?:折叠|挂|收纳)?([架椅桌箱柜篮板])(?:子)?", subject)
        if not generic or not name.endswith(generic[1]):
            return None
    candidates = [field for field in fields if re.fullmatch(r"(?:折叠|收拢|收起|收纳状态)(?:后)?"
                                                           r"(?:整体|外部|外廓|总|外)?厚(?:度)?", field)]
    return candidates[0] if len(candidates) == 1 else None


def instruction_field(question, fields):
    # A request for a basic instruction can use the only matching recorded
    # label. Questions about exceptions, thresholds and timing need their own facts.
    for action, labels in (
        (r"保存|储存|贮存|存放", r"保存条件|储存条件|贮存条件|存放条件"),
        (r"烹煮|加热|烹调|食用", r"食用方式|烹调方法|加热方法"),
    ):
        if re.search(rf"(?:怎么|如何|怎样)(?:去|来)?(?:{action})$", question):
            matches = [key for key in fields if re.search(labels, key)]
            if len(matches) == 1:
                return matches[0]
    return None


def measurement_offer(question, prop, fields, name, category, source, url=None):
    if prop not in MEASUREMENT_PROPERTIES:
        return None
    roles = {key: role_definition(key, datum, name, {}, category) for key, datum in fields.items()}
    possible = [key for key, datum in fields.items()
                if (datum.get("unit") in {"mm", "cm", "m", "in"}
                    or re.search(r"长度|宽度|高度|深度|厚度|直径|间距|[长宽高深厚径]$", key))
                and compatible_scope(question, key, roles)]
    if possible:
        return field_offer(f"这件商品记录了以下尺寸。请选择你想核对的{prop}项目。", possible, source, url)
    return None


def document_reply(line, document, group, guide, lane, question, *, manual=False, summary=False, purchase=None):
    question = re.sub(r"^还有(?=这|它|想问|想了解)", "", question)
    question = re.sub(r"^(?:(?:请|再|帮我|麻烦)?(?:核对|告诉我|确认一下|查一下))\s*", "", question) or question
    name = line["name"]
    prop = requested_property(question + "？")
    semantic_missing = None
    product_url = group.get("source_url") if group else None
    fields = document["fields"] if document else {}
    recorded_fields = measurement_fields(document, purchase)
    ingredients_requested = prop == "配料"
    if (not document or document.get("category") != "药品标签") and not summary:
        field = direct_label(question, recorded_fields)
        if field:
            source = "成交商品资料" if purchase else document["title"]
            return field_values([field], recorded_fields, source, product_url)
        # An explicitly requested label can be missing independently of the
        # other nutrition, storage or packaging information in the record.
        if ingredients_requested:
            names = [key for key in recorded_fields if re.search(r"配料|原料", key)]
            if names:
                source = "成交商品资料" if purchase else document["title"]
                return field_values(names, recorded_fields, source, product_url)
            return [answer(f"「{name}」的同规格资料未列明配料表，可查看实物包装上的配料栏。", method="missing")]
    if (re.search(r"(?:标称|标示|标的|标注|标明|最高).{0,8}(?:传输速度|传输速率)|"
                  r"(?:传输速度|传输速率).{0,6}(?:标称|标示|最高|上限)", question)
            and not re.search(r"实测|实际|保证|持续|读取|写入|拷贝|复制", question)):
        rate_fields = [k for k in fields if re.fullmatch(r"(?:标示|标称|标注)?传输(?:速度|速率)", k)]
        if len(rate_fields) == 1:
            key = rate_fields[0]
            return [answer(f"同规格品牌商品页列明的{key}为 {field_text(fields[key])}。", document["title"], url=product_url)]
    intro = group.get("overview") if group and group.get("overview_kind") == "brand" else ""
    overview = summary or manual and bool(OVERVIEW.search(question))
    if prop == "厚度" or "外厚" in question:
        dimensions = (purchase[1].get("purchase") or {}).get("fields", fields) if purchase else fields
        if field := folded_thickness_field(question, name, dimensions):
            source = "成交商品资料" if purchase else document["title"]
            return [answer(f"「{name}」的{field}为 {field_text(dimensions[field])}。", source, url=product_url)]
    if guide and (not prop or prop == "防水等级" and not re.search(r"充电口|单独|局部",question)) and question not in fields:
        guided = guide_reply(guide, question, lane, overview=overview, search=manual)
        if guided:
            return guided
    if overview and not prop and document:
        if (brew := guide_for(document)) and not re.search(r"说明书原文|安全说明|维修说明", question):
            return [answer(general_method(brew), "品牌冲调指引", url=product_url, title="品牌使用指引")]
    if purchase and not (overview and not prop):
        catalog, purchased = purchase
        snapshot = (purchased.get("purchase") or {}).get("fields", {})
        if any("电池" in key for key in snapshot) and re.search(
                r"电池.{0,12}(?:续航|连续(?:能)?用|能(?:用|撑))[^。？?]{0,6}(?:多久|(?:几|多少)个?小时|时长)", question):
            duration = [key for key in snapshot if re.fullmatch(r"(?:电池|标称)?续航(?:时间|时长)?|连续使用(?:时间|时长)", key)]
            if duration:
                return [answer(f"成交资料列明，{key}为 {field_text(snapshot[key])}。", "成交商品资料") for key in duration]
            return [answer("这件商品的成交资料未列明电池续航时长，无法核实一组电池能连续使用几小时。",
                           "成交商品资料", method="missing")]
        result = product_reply(catalog,purchased,question)
        match = result.get("product_answer")
        if match and match.get("field") != "咨询范围":
            if match.get("field") == "相关成交规格":
                return [field_offer(match["text"], result["product_fields"], "成交商品资料", listed=True)]
            method = "missing" if match["method"] == "clarify" else "model" if match["method"] == "model" else "facts"
            if method == "missing":
                if re.search(r"续航|续用时长", question):
                    duration = [key for key in snapshot if re.search(r"续航|连续使用(?:时间|时长)", key)]
                    if len(duration) == 1:
                        return field_values(duration, snapshot, "成交商品资料")
                    if not duration:
                        return [answer(f"「{name}」的同规格资料未列明电池续航时长。", method="missing")]
                purchased_fields = (purchased.get("purchase") or {}).get("fields", {})
                if field := instruction_field(question, purchased_fields):
                    return [answer(f"「{name}」的{field}为 {field_text(purchased_fields[field])}。", "成交商品资料")]
                if match.get("requested_property"):
                    semantic_missing = match["requested_property"]
                elif match.get("field") == prop and (offer := measurement_offer(
                        question, prop, purchased_fields, name, (document or {}).get("category"), "成交商品资料")):
                    return [offer]
                elif match.get("field") in {"核对字段", "测量位置"}:
                    available = [key for key in purchased_fields if key != "商品用途"]
                    offered = ([key for key in available if "宽" in key] if match["field"] == "测量位置"
                               else [key for key in available if key in question] or available)
                    if prop:
                        roles = {key: role_definition(key, purchased_fields[key], name, {},
                                                       (document or {}).get("category")) for key in offered}
                        offered = [key for key in offered if compatible_scope(question, key, roles)]
                        if not offered or (len(offered) == 1 and prop in MEASUREMENT_PROPERTIES):
                            return [answer(missing_property_message(question + "？", name), method="missing")]
                    if offered:
                        return [field_offer("请指定想核对的规格或测量部位。", offered, "成交商品资料")]
            if not semantic_missing:
                return [answer(match["text"], "成交商品资料" if match.get("evidence") else None, method=method)]
    if document and document.get("category") != "药品标签":
        roles = {key: role_definition(key, datum, name, {}, document.get("category")) for key, datum in fields.items()}
        compatible = [key for key in fields if not prop or compatible_scope(question, key, roles)]
        field = clean_turn(question)
        if field in compatible:
            return [answer(f"当前同规格资料列明「{name}」的{field}为 {field_text(fields[field])}。",
                           document["title"], url=product_url)]
        payload = dict(product=document["product"], condition=document["condition"],
                       question=question, catalogue_context=None)
        result = product_console.suggest(lane, [document], payload, storefront=True, split_questions=False,
                                         selected_quantity=line["quantity"])
        recommendation = result.get("recommendation", {})
        selected = recommendation.get("fields", [])
        method = "model" if recommendation.get("basis") == "model" or result.get("mode") == "model" else "facts"
        if (result.get("brand_reference") and (note := result.get("qualification") or result.get("message"))
                and (not prop or not selected or all(field in compatible for field in selected))):
            parts = [answer(note, document["title"], url=product_url, title="商品资料", method=method)]
            cap = result.get("bottle_care_cap")
            links = []
            if cap in BOTTLE_CARE["caps"]:
                links.append({"source": "品牌杯盖护理说明", "url": BOTTLE_CARE["caps"][cap]["source_url"]})
            if result.get("bottle_care_faq"):
                links.append({"source": "品牌护理问答", "url": BOTTLE_CARE["faq_source"]})
            if links:
                parts[0]["links"] = links
            return parts
        if (recommendation.get("basis") in ("matched", "model") and len(selected) == 1
                and selected[0] in compatible and not any(result.get(key) for key in
                    ("questions", "measurement_choices", "after_sales", "buying_topics", "calculation"))):
            field = selected[0]
            return [answer(f"当前同规格资料列明「{name}」的{field}为 {field_text(fields[field])}。",
                           document["title"], url=product_url, method=method)]
    if intro and not prop and not overview and not purchase and product_url:
        if passage := brand_passage(intro, question, lane):
            return [answer(passage, "品牌商品介绍", url=product_url, title="商品说明", method="model")]
    if overview and not prop and not GUIDE_CONSTRAINT.search(question):
        if intro:
            suffix = "" if re.search(r"介绍|概况|概览", question) and not re.search(r"怎么|如何|操作|说明书",question) else (
                " 目前可核对的是品牌商品介绍，尚未查到这件商品的完整操作说明。")
            return [answer(intro + suffix,
                           "品牌商品介绍", url=product_url, title="商品说明", method="partial")]
        purchase_fields = ((purchase[1].get("purchase") or {}).get("fields") if purchase else None)
        purpose = PURPOSES.get(purchase[1]["product_id"]) if purchase else None
        explicit = {**({"商品用途": {"value": purpose, "unit": "code"}} if purpose else {}),
                    **(purchase_fields or fields)}
        usable = [(key,datum) for key,datum in explicit.items()
                  if re.search(r"覆盖|用途|使用|方式|清洗|收纳|保存|储存|冷藏|冷冻|不适用|警告|配件|部件|袋数|包装|"
                               r"操作|清单|安装|标签|净含量|供电|电池",key)]
        if usable:
            summary_text = "；".join(f"{key}为 {field_text(datum)}" for key,datum in usable[:5])
            source = "成交商品资料" if purchase else document["title"]
            return [answer(f"现有商品资料可核对以下要点。{summary_text}。完整操作步骤尚未列明。",
                           source, url=product_url, title="商品资料", method="partial")]
        return [answer(f"暂未查到「{name}」这一成交规格的使用说明。可核对随附说明书、商品标签或品牌详情页。",
                       title="商品说明", method="missing")]
    if intro and re.search(r"内含|盒内有|包装包括|套装含|随附", intro) and re.search(
            r"每[盒套]|一[盒套]|包装内|包装清单|配件|内含|盒[子内里]", question) and not re.search(
                r"另|额外|赠|重量|尺寸|型号|材质|颜色|兼容", question):
        return [answer(intro, "品牌商品介绍", url=product_url, title="内含物品")]
    if semantic_missing:
        return [answer(f"「{name}」的成交资料里未查到可确认的{semantic_missing}信息。可查看商品标签或说明书核对。",
                       "成交商品资料", method="missing")]
    category = (document or {}).get("category")
    if purchase and not category:
        category = (purchase[1].get("purchase") or {}).get("category")
    if (document or purchase) and category != "药品标签":
        source = "成交商品资料" if purchase else document["title"]
        if offer := measurement_offer(question, prop, recorded_fields, name, category, source, product_url):
            return [offer]
    text = missing_property_message(question + "？", name, "可核对资料")
    if not text:
        specific = next((label for pattern, label in (
            (r"配料表|配料", "配料表"),
            (r"防水|淋雨|泡水", "防水条件"), (r"流明|色温|显色|多少瓦", "你问的光学参数"), (r"亮度|调光|明暗", "调光设置"),
            (r"续航|亮.{0,3}多久|电池.{0,5}多久", "电池续航"),
            (r"充电|插口|电源", "充电条件"), (r"保修|质保", "保修条款"),
            (r"清洗|水洗|清洁|洗碗机|机洗|手洗|怎么洗|洗护", "清洗或洗护要求"),
            (r"泡茶|冲泡|冲调|怎么喝", "冲调方法"), (r"安装|组装|拼装|装起来", "安装方法"),
            (r"保存|储存|存放|冷藏|冷冻", "保存条件"), (r"加热|烹煮|烹调|食用", "烹调或食用方法"),
            (r"颜色|色号|饰面", "颜色或色号"), (r"历史|来历|来头|背景", "背景介绍"),
            (r"配件|包装清单|每[盒套].{0,4}(?:几|多少)", "包装清单或内含数量"),
        ) if re.search(pattern, question)), None)
        wanted = specific or ("这项使用细节" if manual else "这项信息")
        text = f"「{name}」的同规格资料暂未查到{wanted}。可查看随附说明书、商品标签或原商品页核对。"
    return [answer(text, method="missing")]


def measurement_fields(document, purchase):
    if purchase:
        return (purchase[1].get("purchase") or {}).get("fields", {})
    return document["fields"] if document and document.get("category") != "药品标签" else {}


def direct_label(question, fields):
    text = re.sub(r"^(?:请问|这件(?:商品)?的?|商品的|资料里的|规格栏中的|标签上(?:的)?|标签里的)", "", question)
    text = re.sub(r"(?:是|为|有)?(?:什么|啥|多少|几|多大|几毫米|多少毫米|几厘米|多少厘米|多久|多长)(?:呢)?$|呢$", "", text)
    text = text.strip(" 的")
    if text in fields:
        return text
    if not re.fullmatch(r"[\u3400-\u9fff]{2,9}", text):
        return None
    aliases = {"配料表": "配料", "成分表": "成分", "过敏原信息": "过敏原"}
    name = aliases.get(text, text)
    matches = [label for label in fields if label.removeprefix("标签") == name
               or label.endswith(name) and re.fullmatch(r"(?:总|外|内|净|有效|下盘|整板).{1,5}", name)]
    if not matches and re.search(r"多少(?:毫米|厘米|米)|几(?:毫米|厘米|米)", question):
        matches = [label for label in fields if label.startswith(name) and re.search(r"长|宽|高|厚|深|径", label)]
    return matches[0] if len(matches) == 1 else None


def expand_spec_clause(clause, fields):
    """Separate requested attributes sharing a predicate while retaining their order."""
    match = re.fullmatch(r"(.+?)(" + SPEC_PREDICATE + r")[呢呀啊]?", clause)
    if not match:
        return [clause]
    subjects = re.split(r"以及|和|与|、", match[1])
    if not 2 <= len(subjects) <= 4:
        return [clause]
    terms = [direct_label(subject, fields) for subject in subjects]
    if not any(terms) or not all(term or re.fullmatch(r"[\u3400-\u9fff]{2,12}", subject.strip())
                               and (requested_property(subject+"是多少？") or any(cue.search(subject) for cue in GUIDE_CUES.values()))
                               for term, subject in zip(terms, subjects)):
        return [clause]
    return [f"规格栏中的{term}是多少" if term else f"{subject.strip()}是多少"
            for term, subject in zip(terms, subjects)]


def care_continuation(clause, previous):
    part = re.fullmatch(r"(?:那|还有)?(?:原装|原配)?(" + BOTTLE_PART + r")(?:本身|单独)?(?:呢|也可以吗|也行吗)", clause)
    if part and previous and re.search(BOTTLE_PART, previous):
        if "洗碗机" in previous or "机洗" in previous:
            return part[1] + "可以放洗碗机吗"
        if re.search(r"怎么洗|怎样洗|如何洗|清洗|手洗", previous):
            return part[1] + "怎么清洗"
    return clause


FIELD_REVIEW = "逐项核对商品资料："


def field_offer(explanation, names, source, url=None, *, listed=False):
    offered = []
    for name in names:
        if len(offered) < 6 and len(name) <= 48 and "｜" not in name and len(FIELD_REVIEW + "｜".join([*offered, name])) <= 140:
            offered.append(name)
    menu = (" 可核对" + "、".join(offered) + "。你可以选其中一项，或说“都显示”。") if offered and not listed else ""
    part = answer(explanation + menu, source, url=url, method="partial" if listed else "missing")
    if offered:
        part["followup"] = {"kind": "purchase_fields" if source == "成交商品资料" else "document_fields", "fields": offered}
    return part


def field_review_names(context, fields):
    if not context or not context.startswith(FIELD_REVIEW):
        return []
    names = context.removeprefix(FIELD_REVIEW).split("｜")
    return names if all(name in fields for name in names) else []


def field_values(names, fields, source, url=None):
    return [answer(f"{name}为 {field_text(fields[name])}。", source, url=url, title=name) for name in names]


def general_size_reply(line, fields, document, group, purchase):
    source = "成交商品资料" if purchase else (document or {}).get("title")
    url = group.get("source_url") if group and not purchase else None
    length_unit = re.compile(r"毫米|厘米|英寸|英尺|\b(?:mm|cm|in|m)\b|[×x]\s*\d", re.I)
    full_size = [key for key, datum in fields.items() if re.fullmatch(
        r"(?:(?:商品|产品|整机|整体|本体|外形|外部|成品)(?:的)?)?(?:尺寸|长宽高)", key)
        and length_unit.search(field_text(datum))]
    if full_size:
        return field_values(full_size, fields, source, url)
    explanation = f"「{line['name']}」的规格资料未列明整件商品的外形尺寸，无法核实它有多大。"
    if not fields:
        return [answer(explanation + " 可对照该型号的实物标签或量一下长、宽、高。", source, url=url, method="missing")]
    # Mention known component measurements by their exact names so a partial
    # width or a package dimension cannot be taken for the whole item’s size.
    dimension = [key for key, datum in fields.items() if datum["unit"] in {"mm", "cm", "m"}
                 or length_unit.search(field_text(datum))]
    if dimension:
        axes = {match[1] for key in dimension if (match := re.fullmatch(
            r"(?:商品|产品|本体|整体|整机|外部)?([长宽高])度?", key))}
        if axes == {"长", "宽", "高"}:
            return field_values(dimension, fields, source, url)
        explanation += " 单独记录了" + "、".join(f"{key} {field_text(fields[key])}" for key in dimension) + "。"
    return [field_offer(explanation, dimension or fields, source, url)]


def stated_limit(question, label, value):
    """Compare one stated size to one comparable unambiguous upper bound."""
    if not re.search(r"能|可[以否]|超|行吗|行不行|以内|范围|放得下|装得下|呢$", question):
        return ""
    if not ("承重" in label or label in {"适配水瓶直径", "适配门厚"}):
        return ""
    if not ("承重" in label or re.search(r"不超过|最高|上限|最大", value)):
        return ""
    unit = r"(\d+(?:\.\d+)?)\s*(毫米|厘米|千克|公斤|磅|英寸)"
    supplied, limits = re.findall(unit, question), re.findall(unit, value)
    if len(supplied) != 1 or len(limits) != 1 or re.search(r"约|大约|[½¼¾]", value):
        return ""
    number, stated_unit = supplied[0]
    limit, limit_unit = limits[0]
    factors = {"毫米": ("毫米", 1), "厘米": ("毫米", 10), "公斤": ("千克", 1), "千克": ("千克", 1)}
    kind, factor = factors.get(stated_unit, (stated_unit, 1))
    other_kind, other_factor = factors.get(limit_unit, (limit_unit, 1))
    if kind != other_kind:
        return ""
    relation = "超过" if Decimal(number) * factor > Decimal(limit) * other_factor else "未超过"
    return f"你说的 {number} {stated_unit}{relation}该项标示上限。"


def recorded_measurements(question, document, group, purchase):
    fields = measurement_fields(document, purchase)
    parts = []
    for label, pattern in measurement_requests(question, fields):
        source = "成交商品资料" if purchase else document["title"]
        url = group.get("source_url") if group and not purchase else None
        evidence = [(key, field_text(value)) for key, value in fields.items() if re.fullmatch(pattern, key)]
        if not evidence and label in {"上层承重", "中层承重", "底层承重"} and "层板承重" in fields:
            layer = {"上层承重": "上层", "中层承重": "中层", "底层承重": "下层|底层"}[label]
            components = re.split(r"[，,、；;。]", field_text(fields["层板承重"]))
            evidence = [(label, part.strip()) for part in components if re.match(layer, part.strip())]
        if evidence:
            text = "；".join(f"{key}为 {value}" for key, value in evidence)
            comparison = stated_limit(question, label, evidence[0][1]) if len(evidence) == 1 else ""
            parts.append(answer(f"同规格资料列明，{text}。" + comparison, source, url=url))
        else:
            parts.append(answer(f"当前同规格资料的规格栏未列{label}，无法核实这个数值。", source, url=url, method="missing"))
    return parts


def measurement_followup(question, previous, fields):
    if not previous or not fields or len(question) > 34:
        return None, None
    if (LOAD_ASK.search(previous) and not LOAD_ASK.search(question) and question.endswith("呢")
            and any(re.search(cue, question) for cue, _, _ in LOAD_COMPONENTS)):
        return question.removesuffix("呢") + "的承重上限是多少", None
    if not re.fullmatch(r"(?:那|如果|换成|换做|改成|是|用|直径|厚度|宽度|有|的话|的)*\s*"
                        r"\d+(?:\.\d+)?\s*(?:毫米|厘米|千克|公斤|磅|英寸)(?:的|的话|呢|可以吗|行吗|能放下吗)*", question):
        return None, None
    topics = {label for clause in split_questions(previous) for label, _ in measurement_requests(clause, fields)}
    if len(topics) > 1:
        return None, "上一问涉及多项规格。你想比较哪个部件的尺寸或承重？"
    if topics and ((label := topics.pop()) in {"适配水瓶直径", "适配门厚"} or "承重" in label):
        return label + " " + question, None
    return None, None


def resolve(order, line, question, document, group, guide, lane, labels, purchase):
    name = line["name"]
    if not document or document.get("category") != "药品标签":
        fields = measurement_fields(document, purchase)
        if names := field_review_names(question, fields):
            source = "成交商品资料" if purchase else document["title"]
            url = group.get("source_url") if group and not purchase else None
            return field_values(names, fields, source, url)
        if GENERAL_SIZE.fullmatch(question.replace(name, "这件商品")):
            return general_size_reply(line, fields, document, group, purchase)
    unit = quantity_unit(line)
    policy = line.get("service", {}).get(selected_service(question))
    signed = line.get("received_quantity", line["quantity"] if order["stage"] == "received" else 0)
    remaining = policy["available_quantity"] if policy and policy["eligible"] else (
        0 if policy else max(0,signed - sum(entry["reserved_quantity"] for _,entry in claim_records(order,line,""))))
    issue_ids = issue_references(question)
    route = "issue_progress" if issue_ids else rule_route(question)
    if route is None and re.search(r"(?:成交|下单|当时).{0,5}(?:都)?选", question):
        if any(axis in question for axis in line["attributes"]):
            route = "specs"
    detail_fields = claim_detail_fields(question, referenced=bool(claim_references(question)))
    if detail_fields and not issue_ids:
        return claim_detail_reply(order, line, question, detail_fields)
    if (not issue_ids and not claim_references(question) and route in {None, "manual", "specs", "bill"}
            and (measures := recorded_measurements(question, document, group, purchase))):
        return measures
    if claim_references(question) and route is None:
        route = "progress"
    if route is None and document and question in document["fields"] and document.get("category") != "药品标签":
        return document_reply(line, document, group, guide, lane, question, purchase=purchase)
    if not route and guide and re.search(r"光变|灯上|摸一|里面带|插头|插口|插线|供电|一整晚|几小时|灯头|有没有送", question):
        route = "manual"
    identifier = re.search(r"货号|制造商编号|厂家型号|品牌编号|品牌代码", question)
    brand = re.search(r"什么牌子|哪个牌子|啥牌子|品牌(?:叫|是什么|是哪个|名字|名称)", question)
    if not route and brand and document and "品牌" in document["fields"]:
        datum = document["fields"]["品牌"]
        return [answer(f"商品资料列明「{name}」的品牌为 {field_text(datum)}。", document["title"],
                       url=group.get("source_url") if group else None)]
    topics = requested_topics(question + "？") if route in {None, "bill", "specs"} and not identifier else ()
    model_route = False
    if not route and not topics and not identifier and not requested_property(question + "？"):
        route = infer_route(lane, question)
        model_route = route not in {None, "product"}
    if route in {"order_summary", "order_and_manual"}:
        parts = [order_summary(order, line, labels)]
        if route == "order_and_manual":
            parts.extend(document_reply(line, document, group, guide, lane, question, manual=True, summary=True, purchase=purchase))
        resolution = parts
    elif route == "purchased_count":
        all_items = re.search(r"整单|全单|整笔|所有商品|全部商品|多少种", question) or (
            re.search(r"这单|本单|一共|总共", question) and not (name in question or LINE_COST.search(question)))
        rows = order["lines"] if all_items else [line]
        counts = {}
        for row in rows:
            row_unit = quantity_unit(row)
            counts[row_unit] = counts.get(row_unit, 0) + row["quantity"]
        count = "、".join(f"{value} {label}" for label, value in counts.items() if value)
        resolution = [answer(("整笔订单" if rows is order["lines"] else "当前商品行")
                             + f"记录的有效成交数量为 {count}。", ORDER_RECORD)]
    elif route == "return_rules":
        resolution = return_rules(order, line, remaining, unit, question)
    elif route == "return_steps":
        text = ("在当前商品行选择「申请退货」或「申请换货」，填写数量和原因后提交。经审核批准后，"
                "按该申请显示的指引寄回并登记寄件信息，可在本单查看处理进度。"
                if remaining else "当前条件未达到自助申请要求。可查看本商品的退换条件和已有记录。")
        resolution = [answer(text, "商城退换申请流程", title="办理退换")]
    elif route == "return_count":
        if policy and not policy["eligible"]:
            resolution = [policy_reply(policy,unit,selected_service(question),question)]
        else:
            text = (f"「{name}」收货 {signed} {unit}，目前还可申请 {remaining} {unit}。" if remaining else
                    f"「{name}」目前没有剩余可申请退换的数量。可查看本单的收货和退换记录。")
            resolution = [answer(text, RETURN_RECORD)]
    elif route == "refund_compare":
        resolution = [refund_reply(order, line, question, estimate=True), refund_reply(order, line, question)]
    elif route in {"refund", "refund_quote"}:
        resolution = [refund_reply(order, line, question, estimate=route == "refund_quote")]
    elif route == "progress":
        resolution = [progress_reply(order, line, question)]
    elif route in {"issue", "issue_progress"}:
        resolution = issue_reply(order, line, question, progress=route == "issue_progress", references=issue_ids)
    elif route == "item_condition":
        text = "物流与签收记录只能核对交付进度。实收商品是否完好、包装与配件是否完整，需要检查实物。"
        if any(row["sku"] == line["sku"] for row in order["issues"]):
            text += "本商品行已有收货问题记录，可打开查看反馈内容和处理情况。"
        else:
            text += "当前商品行未查到收货问题记录，如发现异常可在此登记。"
        resolution = [answer(text, "本商品行物流与收货问题记录", method="missing")]
    elif route == "timeline":
        resolution = [timeline_reply(order, line, question)]
    elif route == "shipping_fee":
        reverse = RETURN_SHIPMENT.search(question) or re.search(r"退货|换货", question)
        source = "本商品行退件交接记录" if reverse else ORDER_RECORD
        subject = "这件商品的退换记录" if reverse else "这笔商城订单的成交记录"
        resolution = [answer(f"{subject}未单列运费，也未列包邮条件或费用承担方，无法核实单独收了多少邮费。", source, method="missing")]
    elif route == "promotion":
        resolution = [answer("本单仅列成交金额，未列明活动价、优惠前原价、折扣规则或抵扣金额，无法据此核实本单享受的优惠。",
                             ORDER_RECORD, method="missing")]
        if re.search(r"(?:实付|(?:实际|最终)(?:支付|付|花)|成交(?:单价|价|金额))(?:了|是|为|的)?(?:多少|几块|几元)", question):
            resolution.insert(0, bill_reply(order, line, question))
    elif route == "bill" or topics and topics[0] in {"订单账单", "商品行账单", "支付流水"}:
        resolution = [bill_reply(order, line, question, topics[0] if topics else None)]
    elif "实收颜色" in topics:
        recorded = specs_reply(line,("颜色",),labels)["text"]
        resolution = [answer(recorded + "实收颜色需对照实物吊牌或包装色号。发现与下单规格不一致，可登记收货问题。",
                             ORDER_RECORD)]
    elif route == "specs" or topics and set(topics) <= {"颜色", "尺码"}:
        axes = tuple(topic for topic in topics if topic in {"颜色", "尺码"})
        resolution = [specs_reply(line, axes, labels)]
    elif topics and topics[0] in {"品牌创立资料", "产品设计背景", "商品背景"}:
        field = known_field(document["fields"], topics[0], question) if document else None
        resolution = [answer(f"「{name}」的{field}为 {field_text(document['fields'][field])}。", document["title"])
                      if field else answer(background_message(topics[0], name, "当前商城同规格资料"), method="missing")]
    elif route == "external":
        label = next((label for pattern, label in (
            (r"发票|开票|税号", "电子发票、发票抬头或开票状态"), (r"支付|扣款|帐|账|银行卡|信用卡", "外部支付凭证或付款方式"),
            (r"收件人|手机号|身份", "收件人的个人联系方式和证件信息"),
            (r"赔偿|投诉", "你问到的赔偿或投诉记录"),
        ) if re.search(pattern, question)), "这项信息")
        resolution = [answer(f"本单资料未列明{label}。可在本单核对成交金额、收货记录或售后进度。", method="missing")]
    else:
        resolution = document_reply(line, document, group, guide, lane, question, manual=route == "manual", purchase=purchase)
    if model_route:
        for part in resolution:
            if part["method"] == "facts":
                part["method"] = "model"
    return resolution


def history_contexts(context):
    focus = re.fullmatch(r"复核第([1-6])问：(.+)", context, re.S)
    original = focus[2] if focus else context
    clauses = ([FIELD_REVIEW + name for name in original.removeprefix(FIELD_REVIEW).split("｜")]
               if original.startswith(FIELD_REVIEW) else split_questions(original)[:4])
    return [clause for index, clause in enumerate(clauses, 1) if not focus or index == int(focus[1])]


def permitted_history_context(entry, order, line, labels):
    return entry["context_question"] if permitted_original(entry, order, line, labels) and entry["context_question"].strip() else None


def permitted_original(entry, order, line, labels):
    if not isinstance(entry, dict):
        return False
    text, context = entry.get("question"), entry.get("context_question")
    return (isinstance(text, str) and bool(text.strip()) and len(text) <= 140 and isinstance(context, str)
            and len(context) <= 140 and not safety_reason([text, context])
            and not refs_error(order, line, text, labels) and not (context and refs_error(order, line, context, labels)))


def original_question_reply(question, window, selector, order, line, labels, fields):
    mode, number = selector
    entries = window.entries
    if mode == "topic":
        hint = re.split(r"[，,。；;]", question, maxsplit=1)[0]
        wanted = history_topics(hint, fields)
        matches = {e["question"]: (i, e) for i, e in enumerate(entries, 1) if permitted_original(e, order, line, labels)
                   and wanted and wanted <= history_topics(e["question"], fields)}
        if len(matches) != 1:
            message = ("有多轮原问都涉及这个话题，见" + window.round_label(i for i, _ in matches.values()) + "。"
                       if matches else "没找到能唯一对应这个话题的原问。")
            return answer(message + "请说要复述第几轮。", method="missing")
        _, entry = next(iter(matches.values()))
    else:
        index, error = window.index(mode, number, question)
        if error:
            return answer(error, method="missing")
        entry = entries[index]
    if not permitted_original(entry, order, line, labels):
        return answer("这轮没有可复述的本商品原问。", method="missing")
    text, context = entry["question"], entry["context_question"]
    result = answer(f"你当时的原话是「{text}」。", "本商品咨询记录")
    if context:
        result["context_question"] = context
    return result


def requested_menu_fields(command, question, window, previous, order, line, fields, document, group, guide, lane, labels, purchase):
    ref, (action, value) = command
    entries = list(window.entries)
    if not entries and previous:
        entries = [{"question": previous, "context_question": previous}]
    kind = "purchase_fields" if purchase else "document_fields"
    if ref in {"", "刚才"}:
        # Older clients recorded failed “show all” and “repeat my question”
        # attempts as self-referential contexts. They never supplied a new menu.
        # A substantive question, a scoped-out slot or a real selection is a boundary.
        entries = entries[-RECENT_CONTEXT_LIMIT:]
        while entries and permitted_original(entries[-1], order, line, labels):
            last = entries[-1]
            raw = clean_turn(last["question"])
            if last.get("followup") or last["context_question"] and clean_turn(last["context_question"]) != raw:
                break
            attempted = menu_command(raw, fields)
            if not (attempted and attempted[1][0] == "all"
                    or ORIGINAL_WORDING.search(raw) and history_selector(raw)):
                break
            entries.pop()

    def offered(entry, *, replay):
        context = permitted_history_context(entry, order, line, labels)
        if not context:
            return []
        meta = entry.get("followup")
        if meta is not None:
            names = meta.get("fields") if isinstance(meta, dict) and meta.get("kind") == kind else None
            return list(names) if (isinstance(names, list) and 1 <= len(names) <= 6
                                   and all(isinstance(name, str) and name in fields for name in names)) else []
        origin = re.sub(r"^复核第[1-6]问：", "", context)
        if names := field_review_names(origin, fields):
            return names
        if not replay and not GENERAL_SIZE.fullmatch(clean_turn(context)):
            return []
        names = []
        for clause in history_contexts(context):
            for part in resolve(order, line, clause, document, group, guide, lane, labels, purchase):
                offer = part.get("followup", {})
                if offer.get("kind") == kind:
                    names.extend(offer["fields"])
        return list(dict.fromkeys(names))

    if ref in {"之前", "早先", "前面"}:
        menus = {}
        for index, entry in enumerate(entries, 1):
            if names := offered(entry, replay=len(entries) == 1):
                menus.setdefault(tuple(names), index)
        if len(menus) > 1:
            return None, window.round_label(menus.values()) + "列了不同的资料选项。请说要展开第几轮。"
        names = list(next(iter(menus), ()))
    else:
        selector = history_selector(ref) if ref else None
        if ref.startswith(("最初", "最开始")):
            selector = ("absolute", 1)
        mode, number = selector or ("relative", 1)
        if selector and window.entries:
            index, error = window.index(mode, number, question)
            if error:
                return None, error
            names = offered(window.entries[index], replay=True)
        elif not entries or not number or number > len(entries):
            names = []
        else:
            entry = entries[-number]
            names = offered(entry, replay=action == "all" or bool(ref) or action == "position")
    if not names:
        if action == "all" or ref and action == "name":
            return None, "这一轮没有可一起展开的商品字段。请说要查哪项商品资料，或指定列出选项的那一轮。"
        return None, None
    menu = FIELD_REVIEW + "｜".join(names)
    if action == "position":
        index = referenced_index(value.replace("个", "项").replace("条", "项"), len(names))
        if index is None:
            return None, "这一轮列了" + "、".join(names) + "。请从这些选项里指定一项。"
    elif action == "name":
        matching = [value] if value in names else [name for name in names if value in name]
        if len(matching) != 1:
            return (None, "这一轮列了" + "、".join(names) + "。请指定其中一项。") if ref or matching else (None, None)
        index = names.index(matching[0])
    else:
        return menu, None
    focused = f"复核第{index + 1}问：{menu}"
    return (focused if len(focused) <= 140 else FIELD_REVIEW + names[index]), None


def recall_turn(question, window, previous, selector, order, line, fields, labels):
    """Locate a prior question. Only the normal, current-line resolver supplies facts."""
    def topics(text):
        return (history_topics(text, fields) | set(requested_topics(text + "？"))
                | {key for key, cue in GUIDE_CUES.items() if cue.search(text)}
                | issue_references(text) | claim_references(text))

    mode, number = selector
    if not window.entries and mode in {"active", "relative"} and number == 1 and previous:
        window = HistoryWindow([{"question": previous, "context_question": previous}], None)
    hint = re.split(r"[，,。；;]", question, maxsplit=1)[0]
    wanted = topics(hint)
    if mode != "topic":
        index, error = window.index(mode, number, question)
        if error:
            return None, None, error
        selected = previous if mode == "active" else permitted_history_context(window.entries[index], order, line, labels)
        if not selected:
            return None, None, "这轮没有可复核的本商品问题。请说要查这件商品的哪项记录。"
        if wanted and not wanted <= set().union(*(topics(clause) for clause in history_contexts(selected))):
            return None, None, "所说的轮次和话题没有对应起来。请确认要按轮次还是按具体问项复核。"
    else:
        candidates = {}
        for index, entry in enumerate(window.entries, 1):
            context = permitted_history_context(entry, order, line, labels)
            for clause in history_contexts(context) if context else ():
                if wanted and wanted <= topics(clause):
                    candidates.setdefault(clause, index)
        if len(candidates) != 1:
            if candidates:
                return None, None, "你提到的话题在" + window.round_label(candidates.values()) + "有多项可对应的记录。请说要复核哪一轮或哪项内容。"
            return None, None, "在当前商品可核对的咨询记录里，还不能确定你指哪一轮。请说轮次或具体问项。"
        selected = next(iter(candidates))
    item = re.search(r"第\s*([一二三四五六七八九十\d]+)\s*(?:项|个子问题|小问)|[前后]者|最后一项", question)
    replay = (f"第{turn_number(item[1])}项的依据" if item and item[1] else item[0] if item else "再确认一下")
    # A buyer may identify an earlier claim and then ask a new question about it.
    # Keep that new predicate so the resolver fetches the current claim details.
    tail = re.split(r"[，,；;]", question)[-1] if re.search(r"[，,；;]", question) else ""
    if tail and not item and (claim_detail_fields(tail, referenced=True) or issue_fields(tail)):
        replay = tail
    return selected, replay, None


def recent_items(question, window, previous, order, line, labels):
    if not (request := RECAP_ITEMS.fullmatch(question)):
        return None, None
    count = turn_number(request[1])
    parts = history_contexts(previous) if previous else []
    if len(parts) == count:
        return "？".join(parts), None
    if len(parts) <= 1:
        contexts = [permitted_history_context(entry, order, line, labels) for entry in window.entries[-count:]]
        if len(contexts) == count and all(contexts) and len(set(contexts)) == count:
            parts = [history_contexts(context) for context in contexts]
            combined = "？".join(items[0] for items in parts if len(items) == 1)
            if all(len(items) == 1 for items in parts) and len(combined) <= 140:
                return combined, None
    return None, f"目前不能确定你指的是哪 {count} 项。可以说要核对的字段，或指定前面哪几轮。"


def order_reply(order, line, question, document, lane, *, group=None, guide=None, labels=None,
                previous=None, purchase=None, history=None, history_start=None):
    risk = safety_reason([question])
    if risk:
        return answer(("如疑似误吞或出现呼吸困难，请立即联系当地急救服务，保留商品包装供专业人员核对。"
                       if risk == "urgent_product_safety" else
                       "这类情况需要结合实物标签和个人情况核实。请保留包装和说明书，再向专业人员确认。"), method="scope")
    labels = labels or {}
    if error := refs_error(order, line, question, labels):
        return answer(error, method="scope")
    window = HistoryWindow(history, history_start)
    if previous is None and window.entries:
        previous = next((context for entry in reversed(window.entries[-RECENT_CONTEXT_LIMIT:])
                         if (context := permitted_history_context(entry, order, line, labels))), None)
    if previous and refs_error(order, line, previous, labels):
        if re.match(r"(?:那|所以)?(?:刚才|刚刚|之前|上次)(?:问|查|说|提)(?:过|到|了)?的"
                    r"(?:数量|件数|价格|金额|规格|尺寸|时间|做法)", question.strip()):
            return answer("刚才的问题指向了另一商品行。请先选择要核对的规格，或重新问这件商品。", method="scope")
        previous = None
    previous = previous if previous and not safety_reason([previous]) else None
    fields = measurement_fields(document, purchase)

    def model_quote_previous(wording):
        if (window.entries and lane is not None and lane.status().get("enabled")
                and asks_for_previous_question(wording)):
            reply = original_question_reply(wording, window, ("relative", 1), order, line, labels, fields)
            if reply.get("source"):
                reply["method"] = "model"
            return reply

    def model_quote_answer(wording):
        if (lane is not None and lane.status().get("enabled")
                and not history_topics(wording, fields) and asks_for_previous_answer(wording)):
            if not window.entries:
                return answer("当前商品在本页还没有可回看的客服回复。", method="missing")
            return {**answer("请查看本页上一轮客服原答。", method="model"), "recall": "previous_answer"}

    wording = clean_turn(normalize("NFKC", question))
    selector = history_selector(wording)
    # Identify the speaker before a relative reference is resolved as a new
    # request about the earlier product topic.
    if selector in {None, ("relative", 1)} and not rule_route(wording):
        if quote := model_quote_answer(wording):
            return quote
    if selector and ORIGINAL_WORDING.search(wording):
        if quote := original_question_reply(question, window, selector, order, line, labels, fields):
            if selector[0] == "topic" and not quote.get("source") and not history_topics(question, fields):
                return model_quote_previous(question) or model_quote_answer(question) or quote
            return quote
    items, error = recent_items(wording, window, previous, order, line, labels)
    if error:
        return answer(error, method="missing")
    if items:
        question, selector = items, None
    menu_focus = None
    command = menu_command(clean_turn(question), fields)
    if command and (document or {}).get("category") != "药品标签":
        review, error = requested_menu_fields(command, question, window, previous, order, line, fields, document, group,
                                              guide, lane, labels, purchase)
        if error:
            return answer(error, method="missing")
        if review:
            menu_focus = review if review.startswith("复核第") else None
            question, selector = history_contexts(review)[0] if menu_focus else review, None
    if selector and (history or selector[0] != "topic"):
        recalled_wording = clean_turn(question)
        previous, question, error = recall_turn(question, window, previous, selector, order, line, fields, labels)
        if error:
            if (selector[0] == "topic" and not history_topics(recalled_wording, fields)
                    and (quote := model_quote_previous(recalled_wording) or model_quote_answer(recalled_wording))):
                return quote
            return answer(error, method="missing")
        if QUESTION_RECALL.search(recalled_wording):
            subjects = set().union(*(history_topics(clause, fields) for clause in history_contexts(previous)))
            if subjects - {"尺寸", "金额"}:
                subjects -= {"尺寸", "金额"}
            if subjects:
                summary = answer("你当时问到的是" + "、".join(sorted(subjects)) + "。", "本商品咨询记录")
                summary["context_question"] = previous
                return summary
        if selector[0] == "active" and "多少" in recalled_wording and len(history_contexts(previous)) > 1:
            return answer("上一轮包含多项信息。请说想复核第几项，或说明要查哪个数值。", method="missing")
    resolved = question
    prior_context = previous
    focus_context = menu_focus
    prior_clauses = []
    if previous:
        # The UI carries one bounded question. Keep the other clause(s) available
        # when the buyer alternates between them and asks for the current source.
        focus = re.fullmatch(r"复核第([1-6])问：(.+)", previous, re.S)
        original = focus[2] if focus else previous
        reviewed = field_review_names(original, fields)
        prior_clauses = [FIELD_REVIEW + name for name in reviewed] if reviewed else split_questions(original)[:4]
        if focus:
            index = int(focus[1]) - 1
            previous = prior_clauses[index] if index < len(prior_clauses) else None
    q = clean_turn(question)
    shipping_query, shipping_clarification = shipment_followup(q, previous, order)
    measurement_query, measurement_clarification = measurement_followup(q, previous, fields)
    recap = SOURCE_RECAP.fullmatch(q)
    position = PRIOR_ITEM.fullmatch(normalize("NFKC", q))
    if position:
        if not previous:
            return answer("还没有可对应的上一条咨询。请说要核对哪个订单信息或哪项商品说明。", method="missing")
        index = referenced_index(position["reference"], len(prior_clauses))
        if index is None:
            response = answer(f"上一条咨询核对了 {len(prior_clauses)} 个问题。请说要核对第几项，或直接说问题内容。", method="missing")
            response["context_question"] = prior_context
            return response
        resolved = prior_clauses[index]
        if len(prior_clauses) > 1:
            marked = f"复核第{index + 1}问：{original}"
            if len(marked) <= 140:
                focus_context = marked
    elif FOLLOWUP.fullmatch(q) or recap:
        if not previous:
            return answer("可以先问一个要核对的订单信息或商品使用问题。我会附上可查到的依据。", method="missing")
        resolved = previous
        focus_context = prior_context
    elif shipping_clarification:
        return answer(shipping_clarification, method="missing")
    elif shipping_query:
        resolved = shipping_query
    elif measurement_clarification:
        return answer(measurement_clarification, method="missing")
    elif measurement_query:
        resolved = measurement_query
    elif previous and SINGULAR_CLAIM.search(q) and not (claim_references(q) or CLAIM_DATE.search(q) or CLAIM_POSITION.search(q)):
        preceding = claim_references(previous)
        if len(preceding) == 1 and "另" not in q:
            identifier = preceding.pop()
            scoped_query = "？".join(clause + " " + identifier if SINGULAR_CLAIM.search(clause) else clause
                                    for clause in split_questions(question))
            if len(scoped_query) <= 140:
                resolved = scoped_query
    elif basis := REFUND_BASIS_FOLLOWUP.fullmatch(q):
        scopes = set()
        for clause in split_questions(previous or ""):
            prior_route = rule_route(clause)
            ids = claim_references(clause)
            if prior_route in {"refund", "refund_quote", "refund_compare"} or ids and prior_route in {"progress", None}:
                matches, scoped = select_claims(order, line, clause, kind="退货")
                if scoped and not matches or len(matches) > 1 and not ids and SINGULAR_CLAIM.search(clause):
                    continue
                scopes.add(tuple(sorted(row["id"] for _, row in matches)) if scoped else ())
        if len(scopes) != 1:
            return answer("你想核对哪笔款项？可以说这件商品的预计退款、已记账退款，或指定申请号。", method="missing")
        scoped_query = " ".join((*scopes.pop(), "预计退款是多少" if basis["basis"] in {"预估", "预计", "估算"} else "实际已退款多少"))
        if len(scoped_query) > 140:
            return answer("涉及多笔申请，请指定要看款项的申请号。", method="missing")
        resolved = scoped_query
    elif previous and OPENED_FOLLOWUP.fullmatch(q) and (service := preceding_service(split_questions(previous))):
        resolved = f"{q}，这件商品还能申请{service}吗？"
    elif TIME_FOLLOWUP.fullmatch(q):
        if not previous:
            return answer("想查退换申请期限、订单收货时间，还是这件商品的使用时长？", method="missing")
        prior_clauses = split_questions(previous)
        prior = rule_route(prior_clauses[0]) if len(prior_clauses) == 1 else None
        service = preceding_service(prior_clauses)
        if service and (len(prior_clauses) == 1 or re.search(r"最晚|最迟|截止", q)):
            resolved = f"这件商品申请{service}的截止时间是什么时候"
        elif prior == "manual" and OVERVIEW.search(previous) and not any(pattern.search(previous) for pattern in GUIDE_CUES.values()):
            return answer("你想问哪一项需要多久？例如充电时间、使用时长，或某个操作需要的时间。", method="missing")
        elif prior in {"timeline", "refund", "progress", "manual"}:
            base = prior_clauses[0]
            resolved = f"{base} {q}" if not WHEN.search(base) and len(base) + len(q) < 140 else base
        else:
            return answer("你指的是哪一项的时间？可以直接说要查申请期限、物流时间或使用时长。", method="missing")
    clauses = [piece for clause in split_questions(resolved) for piece in expand_spec_clause(clause, fields)]
    # An application named once may qualify two separate questions about its
    # recorded details. A new ordinal, date, kind or explicit ID sets a new scope.
    references = claim_references(resolved)
    if not references and previous and (re.match(r"^(?:那|这笔|刚才)", q)
                                       or "destination" in claim_detail_fields(q, referenced=True)):
        references = claim_references(previous)
    detail_reference = next(iter(references)) if len(references) == 1 else None
    issue_scope = issue_references(resolved) or issue_references(previous or "")
    if all(DEFERRED.match(LEAD_IN.sub("", clause)) for clause in clauses):
        return answer("可以告诉我接下来想查订单的哪项信息，或这件商品的哪段说明。", method="missing")
    topics = set()
    if recap and recap["topics"]:
        topics = {SOURCE_TOPICS[topic] for topic in re.split(r"[和与及]", recap["topics"])}
    parts, cited_clauses, scoped_clauses = [], [], []
    for clause in clauses[:4]:
        clause = care_continuation(clause, scoped_clauses[-1] if scoped_clauses else previous)
        typed_issue = any(pattern.search(clause) for pattern in ISSUE_KINDS.values())
        issue_followup = issue_fields(clause) or re.search(r"[这那]条.{0,6}(?:进度|状态|进展|怎么样|如何)", clause)
        if (issue_scope and issue_followup and not typed_issue and not issue_references(clause)
                and not claim_references(clause) and not re.search(r"退货|换货|退款|另一条|别的", clause)):
            if len(issue_scope) == 1:
                clause = f"{clause} {next(iter(issue_scope))}"
            else:
                parts.append(answer("前面提到了多条收货问题。请说明要核对的工单号或问题类型。", method="missing"))
                scoped_clauses.append(clause)
                continue
        if (detail_reference and not issue_references(clause) and not claim_references(clause) and claim_detail_fields(clause, referenced=True)
                and not (CLAIM_POSITION.search(clause) or CLAIM_DATE.search(clause) or "另" in clause)
                and not ("退货" in clause and detail_reference.startswith("MX-")
                         or "换货" in clause and detail_reference.startswith("MR-"))):
            clause = f"{clause} {detail_reference}"
        items = resolve(order, line, clause, document, group, guide, lane, labels or {}, purchase)
        # Bind a relative reference to the selected application before another
        # request can change which one is newest. Retain the question's topic.
        pinned = clause
        if len(items) > 1 and fields and all(p.get("source") in {"成交商品资料", (document or {}).get("title")}
                                             for p in items):
            measured = measurement_requests(clause, fields)
            if len(measured) == len(items):
                subject = "规格栏中的" if named_measurements(clause, fields) else ""
                pinned = "？".join(subject + label + "是多少" for label, _ in measured)
        if typed_issue and not issue_references(clause) and rule_route(clause) == "issue_progress":
            ids = {value for part in items for value in issue_references(part["text"])}
            if len(ids) == 1:
                pinned = f"{clause} {ids.pop()}"
        if not claim_references(clause) and CLAIM_POSITION.search(clause):
            ids = {value for part in items for value in claim_references(part["text"])}
            if len(ids) == 1:
                pinned = CLAIM_POSITION.sub(" " + ids.pop() + " ", clause, count=1).strip()
        scoped_clauses.append(pinned)
        if topics:
            items = [item for item in items if cited_topic(item) in topics]
            if items:
                cited_clauses.append(clause)
        if PARCEL_ALLOCATION.search(clause) or rule_route(clause) == "shipping_fee":
            items = [item for item in items if item not in parts]
        parts.extend(items)
    if topics:
        if topics != {cited_topic(part) for part in parts}:
            return answer("上一条回复里没有你提到的全部依据。请说明要核对的成交金额、签收时间或商品操作。", method="missing")
        if cited_clauses != clauses:
            resolved = "？".join(cited_clauses)
            focus_context = None
    if (selector is None and resolved == question and not command and len(clauses) == 1 and parts
            and all(part["method"] == "missing" and not part.get("followup") for part in parts)
            and (quote := model_quote_previous(question) or model_quote_answer(question))):
        return quote
    if len(clauses) > 4 and not topics:
        parts.append(answer("这次先核对了前四项。其余问题可以分开问，我会继续查本单。", method="partial"))
    if not focus_context and not topics and len(clauses) <= 4 and scoped_clauses != split_questions(resolved):
        scoped_query = "？".join(scoped_clauses)
        if len(scoped_query) <= 140:
            resolved = scoped_query
    offered = [part["followup"] for part in parts if part.get("followup")]
    sources = list(dict.fromkeys(part["source"] for part in parts if part.get("source")))
    return dict(text="\n".join(part["text"] for part in parts), parts=parts, context_question=focus_context or resolved,
                **({"source": " · ".join(sources)} if sources else {}),
                **({"followup": offered[0]} if offered and all(menu == offered[0] for menu in offered) else {}))

