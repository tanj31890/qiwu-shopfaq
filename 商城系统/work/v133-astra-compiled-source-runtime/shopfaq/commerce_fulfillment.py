"""Mock warehouse manifests and carrier scans scoped to one verified private order."""

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
import re
from unicodedata import normalize

from market_purchases import PARCEL_QUANTITY_UNIT, recorded_unit_request


DIRECTIONS = {"outbound": "原购发货", "return": "退回仓库", "replacement": "补换发新件"}
TOPICS = {"shipping": "outbound", "split_shipping": "outbound",
          "return_shipping": "return", "replacement_shipping": "replacement"}
STAGES = ("已制单", "已揽收", "运输中", "派送中", "承运商记录妥投", "仓库实收")
EVENT_ACTORS = {"承运商记录妥投": "carrier", "仓库实收": "warehouse", "已揽收": "carrier", "派送中": "carrier",
                "顾客确认收货": "customer"}
DELIVERY_PROOFS = {"承运商记录妥投", "顾客确认收货"}
EVENT_WORDS = {
    "仓库实收": re.compile(r"仓(?:库|储|那边)?[^，,。]{0,14}(?:实收|签收|收货|收到|收件登记|入库|入仓)|(?:仓储|仓库|仓方)的收件登记|(?:仓库)?实收登记"),
    "承运商记录妥投": re.compile(r"妥投|(?:承运|快递|运单|配送)[^，,。]{0,16}(?:签收|交付|送达)"),
    "顾客确认收货": re.compile(r"(?:顾客|买家|客户|本人|我(?:们)?)[^，,。]{0,12}确认收货|确认收货(?:记录|时间|日期)"),
    "已揽收": re.compile(r"揽收|揽件|(?:快递员|承运方|快递方)[^，,。]{0,12}(?:取走|取件|接件)"),
    "派送中": re.compile(r"派送|出配送"),
}
EVENT_ASK = re.compile(r"什么(?:时候|时间|日期)|何时|(?:几|哪)(?:一)?(?:天|日|时)|有没|是否|吗|么|了没|"
                       r"(?:有|查到|找到).{0,5}(?:记录|节点)|(?:^|请|麻烦|帮我|我想|我要)(?:帮我)?(?:查|核对|核实)")
EVENT_PREDICTION = re.compile(r"预计|预估|大概|将(?:会)?|(?:什么时候|多久|几时|何时|哪天)(?:能|会)|可能还要|"
                              r"(?:明天|后天).{0,8}(?:能|会|到|收)")
EVENT_CONTRAST = re.compile(r"(?:但是|不过|但|却|还是要查|我只想查|真正要问)")
COUNT_ASK = re.compile(r"(?:几|多少)[件根条台副双只套]|(?:件数|数量)(?:是|有|为)?(?:多少|几|是几)?")
MANIFEST_SCOPE = re.compile(r"装箱|清单|面单|箱单|包裹表|运单明细|登记装入")
PHYSICAL_COUNT = re.compile(r"实收|实际(?:收|签)|开箱|清点|验收|验了|质检|拆包|里面实际|(?:仓库|仓方)实际")
PAST_STORAGE = re.compile(
    r"(?=.*(?:我(?:们)?(?:买|收到|手上|手里)|[这那](?:台|件|个)(?:实物|商品|机器|设备|货)|(?:这笔|这个|本次|本|本人)订单|[这那]单))"
    r"(?=.*(?:之前|此前|曾(?:经)?|过去|历史|经历|受过))(?=.*(?:仓储|库房|仓库|存放|保管|运输))"
    r"(?=.*(?:高温|低温|温度|湿度|潮湿|受潮|冷冻|淋湿))(?=.*(?:是否|有没有|过吗|了吗))")
ACTUAL_BOX = re.compile(
    r"(?=.*(?:订单|[这那](?:一)?单|[这那]笔|本单|我(?:收|买|拿)|卖家|商家))"
    r"(?=.*(?:箱|盒|包裹|拆包|开箱))(?=.*(?:实际|实物|开箱|拆包))"
    r"(?=.*(?:(?:放了|装了|寄了|收到了?|有).{0,8}(?:什么|哪些|几个|几件|几块|多少)))")
INACTIVE_PHYSICAL = re.compile(r"不是问|不(?:再)?(?:问|查|看)|不用(?:问|查|看)|假设|如果|还是|改问|另问|另查|养护建议")
ORDINAL = re.compile(r"第\s*(\d{1,6}|[零一二两三四五六七八九十百]+)\s*(?:个|只)?\s*(?:包裹|包|箱|票|件快递|个?快递|张运单|单号)")
DIGITS = dict(zip("零一二三四五六七八九", range(10)), 两=2)
IDENT = re.compile(r"(?<![a-z0-9])(?:DEMO-[A-Z0-9-]+|PK-[A-Z0-9-]+|[A-Z]{1,5}[0-9]{6,}|[0-9]{8,})(?![a-z0-9])", re.I)
ITEM_REFERENCE = re.compile(r"[这哪那][一几]?[根条副款]|[这那哪]一?件(?:货|商品)?|充电线|线材")
UNIT_ORDINAL = re.compile(r"第\s*(?:\d+|[零一二两三四五六七八九十百]+)\s*(?:副|根|台|只|条|件(?!快递))")
AMBIGUOUS_PARCEL = re.compile(r"另(?:一|外).{0,3}(?:包|快递|单号|运单)|剩下.{0,2}包")
SUBJECT = re.compile(r"^([\u3400-\u9fffA-Za-z0-9]+?)(?:的?(?:包裹|物流|快递|运单|单号|配送|签收)|到哪|发了没|发货了|到了没)")
SHIPPING_WORDS = re.compile(
    r"原(?:购买|订单|单|购|来|发)|补换发|售后|换回来的|换来的|换货|换新|补发|补寄|换的|寄回|退回|"
    r"新件|旧件|退件|退货|另一个|另外一个|另一|另外|发出|分成|拆成|拆分|分开|分批|分包|分了|"
    r"目前|现在|今天|当时|截至|截止|那天|最[后近新]|之前|商品行|整笔|订单|包裹|这个|我的|这笔|这单|原始|"
    r"仓库|仓储|仓方|退件仓|承运(?:方|商)?|快递(?:员|方|那边)|运单上|仓库那边|物流这边|"
    r"想知道|帮忙|看一下|帮我|麻烦|请问|查一下|查查|看看|请查|查看|查询|请|问下|一下|"
    r"有没有|是否|几个|多少|到了|已经|那[个条副件]|这[个条副件]|一共|总共|总计|买的|里的|里面|"
    r"[我你在的和第零一二三四五六七八九十两几哪个件包单到没还已被是才都呢啊去来新后前分查0-9]")


def _unclear_subject(question, category=None):
    text = re.sub(r"(?i)(?<![a-z0-9])CO-[0-9]+", "", question)
    text = re.sub(r"[0-9]{4}[-年][0-9]{1,2}[-月][0-9]{1,2}日?", "", text).strip(" ，,:：")
    # A bare category can identify an order line. A different brand attached to it cannot.
    if category:
        before = re.split(r"[，,。？?！!：:、\s]", text.split(category, 1)[0])[-1]
        return bool(SHIPPING_WORDS.sub("", before))
    match = SUBJECT.match(text)
    return bool(match and SHIPPING_WORDS.sub("", match[1]))


def _require(valid, message):
    if not valid:
        raise ValueError(message)


def validate_parcels(order, snapshot_day, known_ids, known_tracking):
    """Reject an inconsistent manifest before publishing any part of the catalog."""
    lines = {line["line_id"]: line for line in order["lines"]}
    by_id = {}
    ordinals = set()
    original_units = Counter()
    allocated = Counter()
    for parcel in order.get("parcels", []):
        pid = parcel["id"]
        direction = parcel["direction"]
        rank = parcel["ordinal"]
        tracking = parcel["tracking"]
        _require(isinstance(pid, str) and re.fullmatch(r"PK-[A-Z0-9-]+", pid) and pid not in known_ids,
                 f"Duplicate or invalid parcel ID in {order['id']}")
        _require(isinstance(tracking, str) and tracking.strip() and tracking not in known_tracking,
                 f"Duplicate or missing tracking in {pid}")
        _require(direction in DIRECTIONS and type(rank) is int and rank > 0 and (direction, rank) not in ordinals,
                 f"Invalid or duplicate parcel ordinal in {pid}")
        _require(isinstance(parcel["items"], list) and parcel["items"], f"Empty manifest in {pid}")
        listed = set()
        for item in parcel["items"]:
            lid, qty = item["line_id"], item["quantity"]
            _require(lid in lines and lid not in listed and item["product_id"] == lines[lid]["product_id"]
                     and type(qty) is int and qty > 0, f"Invalid order line or quantity in {pid}")
            listed.add(lid)
            if direction == "outbound":
                original_units[lid] += qty
                _require(original_units[lid] <= lines[lid]["quantity"], f"Excess outbound units for {lid}")
        stages = STAGES if direction == "return" else STAGES[:-1]
        previous = -1
        last_day = order["paid_on"]
        _require(last_day and parcel["events"], f"Missing paid order or parcel events in {pid}")
        for event in parcel["events"]:
            day = date.fromisoformat(event["date"])
            _require(last_day <= event["date"] == day.isoformat() and day <= snapshot_day,
                     f"Parcel event outside snapshot in {pid}")
            _require(event["status"] in stages, f"Invalid {direction} scan in {pid}")
            stage = stages.index(event["status"])
            _require(stage >= previous and previous < len(stages) - 1, f"Regressing or terminal parcel scans in {pid}")
            previous, last_day = stage, event["date"]
        ordinals.add((direction, rank))
        known_ids.add(pid)
        known_tracking.add(tracking)
        by_id[pid] = parcel

    delivered = Counter()
    signed_days = []
    for parcel in by_id.values():
        if parcel["direction"] == "outbound" and parcel["events"][-1]["status"] == "承运商记录妥投":
            signed_days.append(parcel["events"][-1]["date"])
            delivered.update({i["line_id"]: i["quantity"] for i in parcel["items"]})
    completed = all(delivered[lid] == line["quantity"] for lid, line in lines.items())
    _require(order["signed_on"] == (max(signed_days) if completed else None),
             f"Order signature disagrees with original parcel deliveries for {order['id']}")

    for parcel in by_id.values():
        direction = parcel["direction"]
        parent_id = parcel.get("source_parcel_id")
        if direction == "outbound":
            _require(parent_id is None, "Original parcels must not reference a service parcel")
            continue
        parent = by_id.get(parent_id)
        expected = "outbound" if direction == "return" else "return"
        required_scan = "承运商记录妥投" if direction == "return" else "仓库实收"
        _require(parent and parent["direction"] == expected, f"Wrong order or direction for {parent_id}")
        _require(any(e["status"] == required_scan and e["date"] <= parcel["events"][0]["date"]
                     for e in parent["events"]), f"Missing prior {required_scan} in {parent_id}")
        quantities = {i["line_id"]: i["quantity"] for i in parent["items"]}
        for item in parcel["items"]:
            lid = item["line_id"]
            allocated[parent_id, lid] += item["quantity"]
            _require(allocated[parent_id, lid] <= quantities.get(lid, 0), f"Excess linked units in {parent_id}")


def parcel_snapshot(parcels, as_of):
    result = []
    for parcel in parcels:
        events = [{"date": e["date"], "status": e["status"]} for e in parcel["events"] if e["date"] <= as_of]
        if events:
            view = {k: parcel[k] for k in ("id", "ordinal", "direction", "tracking", "source_parcel_id") if k in parcel}
            view["items"] = [{k: i[k] for k in ("line_id", "product_id", "quantity")} for i in parcel["items"]]
            view["events"] = events
            view["status"] = events[-1]["status"]
            result.append(view)
    return sorted(result, key=lambda p: (tuple(DIRECTIONS).index(p["direction"]), p["ordinal"]))


def external_service_units(order, line_id):
    """Imported warehouse returns already reserve these original units; count each return only once."""
    return sum(i["quantity"] for p in order.get("parcels", []) if p["direction"] == "return"
               for i in p["items"] if i["line_id"] == line_id)


def delivered(parcel):
    return any(event["status"] in DELIVERY_PROOFS for event in parcel["events"])


def signed_lots(order, line_id):
    """Per-original-parcel signed dates and units remaining after imported returns."""
    returned = Counter()
    for parcel in order["parcels"]:
        if parcel["direction"] == "return":
            returned[parcel["source_parcel_id"]] += sum(i["quantity"] for i in parcel["items"] if i["line_id"] == line_id)
    lots = []
    for parcel in order["parcels"]:
        if parcel["direction"] != "outbound":
            continue
        signed = next((e["date"] for e in parcel["events"] if e["status"] in DELIVERY_PROOFS), None)
        for item in parcel["items"]:
            if signed and item["line_id"] == line_id:
                lots.append((signed, item["quantity"] - returned[parcel["id"]]))
    return sorted(lots, reverse=True)


def _ordinal(value):
    if value.isdecimal():
        return int(value)
    if value in DIGITS:
        return DIGITS[value]
    if re.fullmatch(r"[一二两三四五六七八九]?十[一二三四五六七八九]?", value):
        tens, ones = value.split("十")
        return DIGITS.get(tens, 1) * 10 + DIGITS.get(ones, 0)
    return -1


def _line_scope(shop, order, question):
    # Negated or conflicting item references require clarification before answering.
    if re.search(r"(?:不是|不要|并非|别查).{0,12}(?:耳机|线|SKU|L\d|包裹)", question, re.I):
        return set()
    line_ids = {m.upper() for m in re.findall(r"(?<![A-Z0-9])L[0-9]+(?![A-Z0-9])", question, re.I)}
    skus = {m.upper() for m in re.findall(r"(?<![A-Z0-9])SKU[0-9]+(?![A-Z0-9])", question, re.I)}
    skus.update(shop._product_mentions(question))
    cats = {p["category"] for p in shop.products.values() if p["category"] in question}
    if "充电线" in question or "线材" in question:
        cats.add("数据线")
    if not (line_ids or skus or cats):
        return set() if ITEM_REFERENCE.search(question) or _unclear_subject(question) else None
    if max(len(line_ids), len(skus), len(cats)) > 1:
        return set()
    if cats and not line_ids and not skus:
        term = next((category for category in cats if category in question), None)
        term = term or ("充电线" if "充电线" in question else "线材")
        if _unclear_subject(question, term):
            return set()
    return {line["line_id"] for line in order["lines"] if
            (not line_ids or line["line_id"] in line_ids)
            and (not skus or line["product_id"] in skus)
            and (not cats or shop.products[line["product_id"]]["category"] in cats)}


@dataclass(frozen=True)
class ParcelEventRead:
    stage: str
    actor: str


def parcel_event_read(question):
    """Distinguish a recorded milestone from latest state or future ETA."""
    turned = EVENT_CONTRAST.split(question)
    target = turned[-1]
    if not EVENT_ASK.search(target) or EVENT_PREDICTION.search(target):
        return None
    matches = [stage for stage, pattern in EVENT_WORDS.items() if pattern.search(target)]
    if len(matches) != 1:
        return None
    stage, = matches
    return ParcelEventRead(stage, EVENT_ACTORS[stage])


def parcel_manifest_read(question):
    return bool(COUNT_ASK.search(question) and MANIFEST_SCOPE.search(question) and not PHYSICAL_COUNT.search(question))


def physical_record_gap(question):
    """A single request for an actual condition outside the recorded order facts."""
    focus=normalize("NFKC",question).strip(" \r\n。!！？?")
    if not focus or re.search(r"[,，。；;！？?!\r\n]",focus) or INACTIVE_PHYSICAL.search(focus):
        return None
    if PAST_STORAGE.match(focus):
        return "现有资料无法核实这件商品此前的仓储环境。需要对应实物的仓储或运输记录才能确认。"
    if ACTUAL_BOX.match(focus):
        return "现有资料无法核实箱内实际放入的物品。订单装箱记录可供核对，实物仍需以开箱或验收记录确认。"
    return None


def _event_record(read, parcels, actor=None):
    records = [{"parcel_id": parcel["id"], "tracking": parcel["tracking"],
                **event} for parcel in parcels for event in parcel["events"] if event["status"] == read.stage
               and (not actor or event.get("actor", read.actor) == actor)]
    actors = {event.get("actor", read.actor) for event in records}
    source = next(iter(actors), actor or read.actor) if len(actors) <= 1 else "mixed"
    return {"actor": source, "stage": read.stage, "recorded": bool(records), "records": records}


def _event_time(event):
    if event.get("recorded_at"):
        return datetime.fromisoformat(event["recorded_at"]).strftime("%Y-%m-%d %H:%M")
    return event["date"]


def parcel_answer(shop, order, question, topic):
    """Answer using only the authorized, date-filtered order supplied by CommerceCatalog."""
    direction = TOPICS.get(topic)
    if not direction:
        return None
    if "parcels" not in order and topic != "shipping":
        # The existing direction-specific no-record message is more informative on legacy orders.
        return None
    question = normalize("NFKC", question)
    if UNIT_ORDINAL.search(question):
        return "装箱清单按订单行记录件数，无法唯一定位所说的第几件。请确认要查的包裹序号或运单。", None, ["parcel_id"]
    identifiers = set()
    unbound = question
    for parcel in order.get("parcels", []):
        tracking = parcel["tracking"]
        pattern = r"(?<![a-z0-9-])" + re.escape(tracking) + r"(?![a-z0-9-])"
        unbound, found = re.subn(pattern, "", unbound, flags=re.I)
        if found:
            identifiers.add(tracking.upper())
    identifiers.update(ident.upper() for ident in IDENT.findall(unbound))
    focus = _line_scope(shop, order, unbound)
    ranks = {_ordinal(match) for match in ORDINAL.findall(question)}
    if focus is not None and len(focus) != 1:
        choices = "、".join(f"{i['line_id']} {shop.products[i['product_id']]['name']}" for i in order["lines"])
        return f"请确认要核对的订单商品行（{choices}）。", None, ["line_id"]
    if len(ranks) > 1 or len(identifiers) > 1:
        return "请确认要查询的一个包裹序号或运单号。", None, ["parcel_id"]
    if "parcels" not in order:
        if focus or ranks or identifiers:
            return "这笔订单暂无商品行与包裹的对应台账，无法核对指定包裹或商品的配送状态。", None, []
        return None
    as_of = order.get("as_of", shop.as_of)
    if identifiers and topic == "shipping" and not re.search(r"原单|原购|原订单|原发|原来.{0,4}(?:快递|包裹)", question):
        # A tracking lookup without a named direction can resolve only against this authorized snapshot.
        found = next((p for p in order["parcels"] if identifiers.intersection((p["id"], p["tracking"].upper()))), None)
        if found:
            direction = found["direction"]
    parcels = [p for p in order["parcels"] if p["direction"] == direction
               and (not ranks or p["ordinal"] in ranks)
               and (not identifiers or identifiers.intersection((p["id"], p["tracking"].upper())))]
    if focus:
        parcels = [dict(p, items=[i for i in p["items"] if i["line_id"] in focus]) for p in parcels]
        parcels = [p for p in parcels if p["items"]]
    if not ranks and not identifiers and len(parcels) > 1 and AMBIGUOUS_PARCEL.search(question):
        return "请说明另一个包裹的序号、运单或对应商品行。", None, ["parcel_id"]
    label = DIRECTIONS[direction]
    if not parcels:
        return f"截至 {as_of}，这笔订单暂无符合查询条件的{label}包裹记录。", None, []
    sold_units = {line["line_id"]: line.get("purchase", {}).get("unit", "件") for line in order["lines"]}
    purchase_lines = {line["line_id"] for line in order["lines"] if line.get("purchase")}
    listed = {item["line_id"] for parcel in parcels for item in parcel["items"]}
    market = bool(listed & purchase_lines)
    details = []
    milestone = parcel_event_read(question)
    actor = None
    if milestone and milestone.stage == "派送中":
        if re.search(r"承运(?:商|方)?|快递(?:员|方)", question):
            actor = "carrier"
        elif re.search(r"商城|商家|卖家", question):
            actor = "operator"
    recorded = _event_record(milestone, parcels, actor) if milestone else None
    live = any(event.get("recorded_at") for parcel in parcels for event in parcel["events"])
    if recorded is not None:
        if recorded["recorded"]:
            for item in recorded["records"]:
                stage = "商城登记开始派送" if item.get("actor") == "operator" else milestone.stage
                time_label = "记录时间" if item.get("recorded_at") else "记录日期"
                details.append(f'{item["tracking"]} 的{stage}{time_label}为 {_event_time(item)}。')
        else:
            prefix = "" if live else f"截至 {as_of}，"
            stage = "承运商派送" if actor == "carrier" and milestone.stage == "派送中" else milestone.stage
            details.append(f"{prefix}所问范围暂未登记“{stage}”节点。")
    for parcel in parcels:
        contents = "、".join(f"{i['line_id']} {shop.products[i['product_id']]['name']}×{i['quantity']}"
                            + (sold_units[i['line_id']] if i['line_id'] in purchase_lines else "")
                            for i in parcel["items"])
        latest = parcel["events"][-1]
        details.append(f"第{parcel['ordinal']}包 {parcel['tracking']}（清单：{contents}），{_event_time(latest)} {latest['status']}。")
    facts = {"direction": direction, "as_of": as_of, "parcel_count": len(parcels), "parcels": deepcopy(parcels)}
    if focus:
        facts["line_id"] = next(iter(focus))
    if recorded is not None:
        facts["requested_event"] = recorded
    quantity_units = set(PARCEL_QUANTITY_UNIT.findall(question)) if market else set()
    if COUNT_ASK.search(question) or quantity_units:
        if PHYSICAL_COUNT.search(question):
            details.append("包裹扫描和装箱清单无法核对拆包后实际收到或检验的件数。")
        elif (parcel_manifest_read(question) or quantity_units and (
                MANIFEST_SCOPE.search(question) or recorded_unit_request(question)
        )) and (recorded is None or recorded["recorded"]):
            parcel_ids = {row["parcel_id"] for row in recorded["records"]} if recorded is not None else None
            totals = Counter()
            for parcel in parcels:
                if parcel_ids is None or parcel["id"] in parcel_ids:
                    for item in parcel["items"]:
                        totals[sold_units[item["line_id"]]] += item["quantity"]
            if market and (len(totals) != 1 or quantity_units and quantity_units != totals.keys()):
                breakdown = "、".join(f"{number} {unit}" for unit, number in totals.items())
                details.append(f"本清单按实际售卖单位登记为 {breakdown}。无法按其他单位或内装小包装核实实收。")
            else:
                unit, units = next(iter(totals.items()), ("件", 0))
                facts["manifest_quantity"] = {"basis": "parcel_manifest", "units": units}
                if market:
                    facts["manifest_quantity"]["unit"] = unit
                details.append(f"所问范围的装箱清单记载 {units} {unit}。")
    prefix = f"订单业务日期 {as_of}，" if live else f"截至 {as_of}，"
    return f"{prefix}{label}符合条件的包裹记录共 {len(parcels)} 个。" + "".join(details), facts, []

