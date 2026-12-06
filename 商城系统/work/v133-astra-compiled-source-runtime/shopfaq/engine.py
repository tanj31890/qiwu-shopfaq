"""Versioned demo-shop facts, retrieval and conversation routing."""

import json
import math
import re
from collections import Counter
from datetime import date
from pathlib import Path

from engine_dates import apply_dates, read_date
from inquiry_parts import POLICY_FOLLOWUP, current_policy_topics, turn_spans

ROOT = Path(__file__).resolve().parent
DEFAULT_DATE = "2026-11-21"
RETURN_EXCHANGE = r"退换(?:货|时限|期限|多久|政策|规则|要求|条件)"
TOPIC = {
    "price": r"多少(?:钱|元)|贵不贵|贵吗|价格|售价|多少钱|价钱|卖多少|标价|单价|报.{0,4}价|什么价",
    "specs": r"规格|参数|尺寸|多大|特点|配置|有多重|介绍|功能",
    "compatibility": r"兼容|适配|能(?:不能|否|够)?[接插连用]|接口|哪个口|接头类型|支持.*(?:USB|HDMI|Type-C|蓝牙)|(?:USB|HDMI|Type-C|蓝牙).*支持",
    "shipping": r"发货|配送|送达|多久(?:会|才|能)?(?:发|到)|发出|寄出|出库",
    "invoice": r"发票|开票|电子票|票据",
    "warranty": r"保修|质保|维修|保多久|保几年",
    "return": rf"退货|退吗|还(?:能|可以)退|能退|无理由退|想退|退掉|退不退|退不成|退得|退了|{RETURN_EXCHANGE}",
    "exchange": rf"换货|换吗|能换|可以换|换新|换掉|{RETURN_EXCHANGE}",
    "refund": r"退款|钱.*到账|到账|返款|退钱",
    "order": r"查.*单|订单|物流|快递|到哪|运单|签收状态|订单状态",
    "compare": r"对比|比较|区别|哪(?:个|款|种)(?:更|最)?(?:好|便宜|贵|实惠)|有啥不同|有什么不同|价差|差多少钱|相差多少",
}
# Weak lexical cues constrain a model-only guess. They cannot authorize an answer on their own.
MODEL_CUES = {
    "price": r"钱|预算|花费|大洋|价|贵|便宜",
    "specs": r"款式|配置|重量|大小|多长|长度|材质|有什么|几档",
    "compatibility": r"搭配|插口|接得上|匹配|USB|HDMI|蓝牙",
    "shipping": r"寄|派送|出库|付款后|交货",
    "invoice": r"报销|凭证|票",
    "warranty": r"修理|坏了|保障期限",
    "return": r"退回商品|退回去|不想要|不要了",
    "exchange": r"更换|调换|有瑕疵",
    "refund": r"退回.*款|钱.{0,5}退回|款项",
    "order": r"包裹|单号|到货了没|寄到哪",
    "compare": r"两款|差别|哪(?:款|个)|各自",
}
POLICY_TOPICS = {key: f"(?:{TOPIC[key]})|(?:{MODEL_CUES[key]})"
                 for key in ("shipping", "invoice", "warranty", "return", "exchange", "refund")}
MISSING_LABEL = {
    "product_id": "商品型号", "compare_product_id": "另一款商品",
    "target_connector": "设备接口", "order_id": "模拟订单号",
    "opened": "是否拆封", "signed_on": "签收日期", "as_of": "咨询参考日", "quality_verified": "质量问题是否已核实",
}
CONNECTION = {
    "USB-C": r"USB[ -]?C(?![A-Z0-9])|TYPE[ -]?C(?![A-Z0-9])|C口",
    "USB-A": r"USB[ -]?A(?![A-Z0-9])|A口|标准USB",
    "HDMI": r"HDMI",
    "DisplayPort": r"DisplayPort|DP\b|DP口",
    "蓝牙": r"蓝牙|Bluetooth",
    "3.5mm": r"3\.5\s*(?:mm|毫米)?",
    "2.4G": r"2\.4\s*G",
}
UNSUPPORTED = re.compile(
    r"换(?:个|成|一下)?颜色|改(?:一下|个)?颜色|换色|上门(?:安装|维修|保修|取件)|进水(?:后|损坏)|"
    r"(?:发票|抬头).{0,14}(?:改|重新开)|(?:改|重新开).{0,14}(?:发票|抬头)|"
    r"刻字|定制|纸质(?:发票|票据)|专(?:用发)?票|(?:指定|预约|保证|承诺).{0,10}(?:送到|送达|到货)|"
    r"(?:明天|明早|今晚|当天).{0,6}(?:送到|送达|到货)|包邮|运费|价保|保价|优惠券|"
    r"(?:退款|退钱|退货|换货|售后).{0,15}(?:进度|状态|到哪|(?:是否|有没有|是不是|已经|还没).{0,5}到账|"
    r"(?:到账|审核通过|批准|受理|审核完)(?:了?[吗没]|没有|了没有))|"
    r"(?:是不是真的|是不是|是否|有没有|还没|已经).{0,5}(?:退款了|退完款|退回了)|退款了[吗没]"
)

HANDOFF = {
    "人工客服": r"(?:找|转|接|要|联系|请).{0,5}人工|人工(?:客服|服务|处理)",
    "服务投诉": r"投诉|申诉",
    "修改发票": r"(?:换|改|重开|重新开).{0,10}(?:发票|抬头)|(?:发票|抬头).{0,8}(?:换|改|重开)",
}

RECIPIENT_FIELD = r"(?:地址|收件人|收货人|签收人|联系人|联系电话|收件电话|收货电话|手机号|电话(?:号码)?)"
EDIT_VERB = r"(?:修改|更换|更新|更正|变更|改|换)"
RECIPIENT_EDIT = re.compile(
    rf"{EDIT_VERB}(?:一下|个|一下我的|这笔|那笔|这个|我的|订单|的|收货|收件|签收|联系|把|将)*{RECIPIENT_FIELD}"
    rf"|{RECIPIENT_FIELD}(?:的|信息|号码|填|写|录入|登记|要|想|可以|能|需要|能不能|能否)*"
    rf"(?:{EDIT_VERB}|错了?)"
)


def handoff_reason(message):
    # The order number identifies the ticket subject; it is not a shipment query.
    normalized = re.sub(r"\s+", "", ORDER_ID.sub("", message))
    if RECIPIENT_EDIT.search(normalized):
        return "修改收货信息"
    return next((reason for reason, pattern in reversed(HANDOFF.items()) if re.search(pattern, message)), None)


SHIPMENT_STATUS = re.compile(
    r"(?:发货|发出|寄出|发走|发了|签收)(?:了[吗没]|了?没有|没)|"
    r"(?:是否|有没(?:有)?|是不是|已经|怎么还没|怎么没|还没).{0,4}(?:发货|发出|寄出|签收)|"
    r"(?:物流|快递|包裹).{0,5}(?:状态|进度|信息|到哪|到哪儿|到哪里)"
)
ORDER_ID = re.compile(r"(?<![a-z0-9])ORD[- ]?\d{2,8}(?![a-z0-9])", re.I)


def order_queries(group):
    """Expand a list of order numbers sharing the same logistics question."""
    numbers = list(dict.fromkeys(match.upper() for match in ORDER_ID.findall(group)))
    if len(numbers) < 2 or not re.search(r"查|状态|物流|快递|运单|到哪", group):
        return [group]
    return [ORDER_ID.sub(lambda match: match[0] if match[0].upper() == number else "", group)
            for number in numbers]

def question_groups(message):
    """Group a condition with its question, separating independent questions in speaking order."""
    chunks = re.split(r"[，,。！？!?；;]+|(?:另外|顺便|还有(?=能|可以|纸质)|以及)|(?=只(?:想|要)(?:知道|问|查))", message)
    groups, current, seen = [], [], set()
    for chunk in (text.strip() for text in chunks if text.strip()):
        if re.match(r"^(?:我)?(?:不要|不用|别|先不|不想|不是要|不是想|不是)(?:再)?(?:查|问|了解|咨询)", chunk):
            continue
        marks = {key for key, pattern in TOPIC.items() if re.search(pattern, chunk, re.I)}
        if ORDER_ID.search(chunk) and re.search(r"查|状态|到哪", chunk):
            marks.add("order")
        if marks == {"order"} and not re.search(r"查|运单|状态|物流|到哪|签收|快递", chunk):
            marks.clear()
        if UNSUPPORTED.search(chunk) or handoff_reason(chunk):
            marks = {"unknown"}
        elif re.fullmatch(r"(?:(?:能不能|可不可以|能否|可以|能)?(?:帮我|帮忙|代为|协助)?(?:操作|处理|办理)(?:一下)?[吗呢]?)", chunk) and seen:
            marks.clear()
        elif not marks and re.search(r"(?:可以|能否|怎么|有没有|支持|是否|能.{0,10}吗)", chunk) and not re.search(r"签收|拆封|开封|核实|确定|选", chunk):
            marks = {"unknown"}
        if current and seen and marks and (
            not marks <= seen or "unknown" in marks or
            re.search(r"(?:SKU|ORD)[- ]?\d+|款.{0,6}(?:多少|价格)|版.{0,6}(?:多少|价格)", chunk, re.I)
        ):
            groups.append("，".join(current))
            current, seen = [], set()
        current.append(chunk)
        seen.update(marks)
    if current:
        groups.append("，".join(current))
    return groups


def quote(source):
    return {key: source[key] for key in ("id", "version", "title", "as_of") if key in source}


def words(value):
    value = value.lower()
    runs = re.findall(r"[a-z0-9][a-z0-9.+-]*|[\u3400-\u9fff]+", value)
    tokens = []
    for run in runs:
        if run.isascii():
            tokens.append(run)
        else:
            tokens.extend(run)
            tokens.extend(run[index:index + 2] for index in range(len(run) - 1))
    return tokens


class BM25:
    def __init__(self, documents):
        self.counts = [Counter(words(doc["search"])) for doc in documents]
        self.lengths = [counts.total() for counts in self.counts]
        self.average = max(1, sum(self.lengths) / max(1, len(documents)))
        self.frequency = Counter(term for counts in self.counts for term in counts)

    def score(self, query, index):
        score = 0.0
        length_factor = 1.5 * (0.25 + 0.75 * self.lengths[index] / self.average)
        for term in set(words(query)):
            count = self.counts[index].get(term, 0)
            if count:
                freq = self.frequency[term]
                idf = math.log(1 + (len(self.counts) - freq + 0.5) / (freq + 0.5))
                score += idf * count * 2.5 / (count + length_factor)
        return score


class Shop:
    def __init__(self, path=ROOT / "data" / "facts.json", rerank=None, dense=None, classify=None):
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        self.products = {row["id"]: row for row in raw["products"]}
        self.orders = {row["id"]: row for row in raw["orders"]}
        self.as_of = raw.get("as_of", DEFAULT_DATE)
        self.policies = raw["policies"]
        self.sources = {}
        effective_keys = set()
        for row in self.policies:
            identity = (row["id"], row["effective_from"])
            if identity in effective_keys or (row["id"], row["version"]) in self.sources:
                raise ValueError(f"Conflicting policy revision {identity}")
            effective_keys.add(identity)
            self.sources[row["id"], row["version"]] = row
        for product in self.products.values():
            features = product.get("features", [])
            if isinstance(features, dict):
                features = [f"{key}{value}" for key, value in features.items()]
            body = f'{product["name"]}。接口 {product["connector"]}。价格 ¥{product["price_cents"] / 100:.2f}。' + "、".join(features)
            self.sources[product["id"], "catalog"] = {
                "id": product["id"], "version": "catalog", "title": product["name"],
                "body": body, "topic": "catalog", "sku_ids": [product["id"]],
            }
        for order in self.orders.values():
            body = f'模拟订单 {order["id"]}，状态 {order["status"]}。'
            for event in order.get("events", []):
                if isinstance(event, dict):
                    body += " ".join(map(str, event.values())) + "。"
            self.sources[order["id"], "orders"] = {
                "id": order["id"], "version": "orders", "title": f'订单 {order["id"]}',
                "body": body, "topic": "order",
            }
        self.documents = [
            dict(source, search=" ".join((source["title"], source["body"], source["id"])))
            for source in self.sources.values() if source["version"] != "orders"
        ]
        self.lexical = BM25(self.documents)
        self.rerank, self.dense, self.classify = rerank, dense, classify

    def active_policies(self, as_of):
        active = {}
        for row in sorted(self.policies, key=lambda row: row["effective_from"]):
            if row["effective_from"] <= as_of:
                active[row["id"]] = row
        return active

    def order_snapshot(self, order, as_of):
        as_of = min(as_of, self.as_of)
        events = sorted(
            (event for event in order.get("events", []) if event["date"] <= as_of),
            key=lambda event: event["date"],
        )
        if not order.get("events") and as_of == self.as_of:
            return order["status"], order.get("tracking"), events
        if not events:
            return None, None, []
        return events[-1]["status"], next(
            (event["tracking"] for event in reversed(events) if event.get("tracking")), None
        ), events

    def evidence(self, key, version, as_of=None):
        source = self.sources.get((key, version))
        if not source or version != "orders" or not as_of:
            return source
        if not self._date(as_of):
            raise ValueError("Malformed evidence date")
        status, tracking, events = self.order_snapshot(self.orders[key], as_of)
        body = f"模拟订单 {key} 截至 {as_of}，状态为{status or '无可用记录'}。"
        if tracking:
            body += f"物流单号 {tracking}。"
        for event in events:
            body += f'\n{event["date"]} {event["status"]}'
        return dict(source, body=body, as_of=as_of)

    def candidates(self, query, as_of, product_ids=(), limit=12, use_reranker=True):
        active = {(row["id"], row["version"]) for row in self.active_policies(as_of).values()}
        ids = []
        for index, row in enumerate(self.documents):
            if row["version"] != "catalog" and (row["id"], row["version"]) not in active:
                continue
            if row["version"] != "catalog" and row.get("sku_ids") and not set(product_ids) & set(row["sku_ids"]):
                continue
            ids.append(index)
        lexical = sorted(ids, key=lambda index: -self.lexical.score(query, index))
        if self.dense and ids:
            semantic = self.dense(query, [self.documents[index]["search"] for index in ids])
            dense_rank = sorted(zip(ids, semantic), key=lambda row: -row[1])
            rank = {index: order for order, (index, _) in enumerate(dense_rank)}
            lexical = [index for _, index in sorted(
                (-(1 / (60 + order) + 1 / (60 + rank[index])), index)
                for order, index in enumerate(lexical)
            )]
        selected = [self.documents[index] for index in lexical[:limit]]
        if self.rerank and selected and use_reranker:
            scores = self.rerank(query, [row["search"] for row in selected])
            selected = [row for row, _ in sorted(zip(selected, scores), key=lambda item: -item[1])]
        return selected

    def _product_mentions(self, message):
        hits = []
        for product in self.products.values():
            for name in {product["id"], product["name"], *product.get("aliases", []), *product.get("short_aliases", [])}:
                if not name:
                    continue
                pattern = r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])" if name.isascii() else re.escape(name)
                for match in re.finditer(pattern, message, re.I):
                    if not re.search(r"(?:不是|并非|不要)\s*$", message[max(0, match.start() - 5):match.start()]):
                        hits.append((match.start(), -len(name), match.end(), product["id"]))
        result, end = [], -1
        for start, _, finish, sku in sorted(hits):
            if start >= end and sku not in result:
                result.append(sku)
                end = finish
        return result

    def _family_choices(self, message):
        categories = {}
        for product in self.products.values():
            if product["name"][:2] in message or product["category"] in message:
                categories.setdefault(product["category"], []).append(product["id"])
        return next(iter(categories.values())) if len(categories) == 1 else []

    def _model_topics(self, message):
        try:
            topics, mode = self.classify(message, list(TOPIC))
        except Exception:
            # Local adapters can also raise runtime, transport or inference errors.
            return [], "fallback"
        if mode != "vllm" or not isinstance(topics, list) or len(topics) > 3:
            return [], "fallback"
        if any(type(topic) is not str or topic not in TOPIC or
               not re.search(MODEL_CUES[topic], message, re.I) for topic in topics):
            return [], "fallback"
        return list(dict.fromkeys(topics)), mode

    def resolve(self, messages, context, *, require_current_policy=False):
        if not isinstance(messages, list) or not messages or messages[-1].get("role") != "user":
            raise ValueError("需要一条用户消息")
        message = str(messages[-1].get("content", "")).strip()
        if not message or len(message) > 1200:
            raise ValueError("请输入 1 到 1,200 个字符")
        groups = [query for group in question_groups(message) for query in order_queries(group)]
        allowed_policy = current_policy_topics(message, POLICY_TOPICS) if require_current_policy else None
        if not groups:
            state = {key: context[key] for key in ("as_of","product_id","target_connector") if key in context}
            state["as_of"] = self._date(state.get("as_of")) or self.as_of
            return self._reply([self._part("general", "answer", "好的。你接下来想了解什么？")], state)
        if len(groups) == 1:
            return self._resolve_single(messages, context, groups[0], allowed_policy=allowed_policy)
        parts, state, modes = [], dict(context), []
        for index, group in enumerate(groups):
            if index:
                state.pop("pending", None)
            item = self._resolve_single(messages, state, group, allowed_policy=allowed_policy)
            parts.extend(item["parts"])
            state = item["context"]
            modes.append(item["mode"]["generator"])
        reply = self._reply(parts, state)
        reply["mode"]["generator"] = next((mode for mode in modes if mode != "rules"), "rules")
        return reply

    def _resolve_single(self, messages, context, message, *, allowed_policy=None):
        state = {key: context[key] for key in (
            "product_id", "compare_product_id", "order_id", "as_of", "opened", "signed_on", "target_connector", "pending",
            "quality_verified", "candidate_product_ids", "pending_date", "conflict_order_id",
        ) if key in context}
        selected_date = self._date(state.get("as_of"))
        if state.get("as_of") and not selected_date:
            raise ValueError("咨询参考日应为有效日期")
        state["as_of"] = selected_date or self.as_of
        state["signed_on"] = self._date(state.get("signed_on"))
        if type(state.get("opened")) is not bool:
            state.pop("opened", None)
        segments = re.split(r"[？?；;]+|(?=另外|顺便)", message)
        unsupported = [segment.strip() for segment in segments if UNSUPPORTED.search(segment) or handoff_reason(segment)]
        actionable = " ".join(segment for segment in segments if segment.strip() not in unsupported)
        matches = [(key, re.search(pattern, actionable, re.I)) for key, pattern in TOPIC.items()]
        topics = [key for key, match in sorted(matches, key=lambda item: item[1].start() if item[1] else len(actionable)) if match]
        if "order" in topics and len(topics) > 1 and not re.search(r"查单|物流|快递|运单|订单状态|到哪|查.*订单", message):
            topics.remove("order")
        mentions = self._product_mentions(message)
        choices = self._family_choices(message) if not mentions else []
        if len(choices) == 1:
            mentions = choices
        previous_sku = state.get("product_id")
        wants_compare = "compare" in topics or (not topics and "compare" in state.get("pending", []))
        if wants_compare and len(mentions) == 1 and previous_sku in self.products and previous_sku != mentions[0]:
            mentions.insert(0, previous_sku)
            if not topics:
                topics = ["compare"]
        order_match = ORDER_ID.findall(message)
        if not unsupported and (SHIPMENT_STATUS.search(message) or (order_match and re.search(r"状态|到哪|已经发货|还在等", message))) and not set(topics) & {"return", "exchange", "refund"}:
            topics = ["order"]
        if len(mentions) > 1 and "price" in topics:
            topics = ["compare" if topic == "price" else topic for topic in topics if topic != "compare"]
        uncertain_product = bool(re.search(r"还没选|不记得.{0,8}型号|记不得|不确定.{0,8}哪(?:个|款)", message))
        if uncertain_product or len(choices) > 1:
            mentions = []
            state["candidate_product_ids"] = choices or self._family_choices(message)
            for key in ("product_id", "compare_product_id", "order_id", "signed_on", "opened", "quality_verified"):
                state.pop(key, None)
        conflict_order = self.orders.get(state.pop("conflict_order_id", None))
        if conflict_order and mentions == [conflict_order["product_id"]] and not order_match:
            self._set_order(state, conflict_order["id"])
        if order_match:
            order_id = re.sub(r"[- ]", "", order_match[-1]).upper()
            identified = self.orders.get(order_id)
            if identified and mentions and identified["product_id"] not in mentions and set(topics) & {"order","return","exchange","refund"}:
                actual = self.products[identified["product_id"]]
                alternatives = [self.products[key]["name"] for key in mentions]
                for key in ("product_id","order_id","opened","signed_on","compare_product_id","quality_verified"):
                    state.pop(key, None)
                state.update(candidate_product_ids=[actual["id"], *mentions], conflict_order_id=order_id)
                text = f"{order_id} 对应{actual['name']}。请确认，你要查这笔订单，还是提到的{'、'.join(alternatives)}？"
                return self._reply([self._clarify(key, "product_id", text=text) for key in topics], state)
            self._set_order(state, order_id)
        elif state.get("order_id") and state["order_id"] not in self.orders:
            state.pop("order_id")
        if mentions:
            state.pop("candidate_product_ids", None)
            sku = mentions[-1] if "compare" not in topics else mentions[0]
            if state.get("product_id") != sku:
                previous_sku = state.get("product_id")
                state["product_id"] = sku
                state.pop("compare_product_id", None)
                order = self.orders.get(state.get("order_id"))
                if (previous_sku and previous_sku != sku) or (order and order["product_id"] != sku):
                    for key in ("order_id", "opened", "signed_on", "quality_verified"):
                        state.pop(key, None)
            if len(mentions) > 1:
                state["compare_product_id"] = mentions[-1 if "compare" in topics else 0]
        order = self.orders.get(state.get("order_id"))
        if order and not state.get("product_id"):
            state["product_id"] = order["product_id"]
        date_topics = topics or (["order"] if order_match and not unsupported else [])
        invalid_dates, parsed_dates = apply_dates(message, state, date_topics)
        opening = list(re.finditer(r"(?:还没|还未|没有|未|没|没被|尚未)\s*(?:拆封|开封|拆过)|已(?:经)?(?:拆封|开封)|(?:拆|开)封了", message))
        if opening:
            text = opening[-1][0]
            state["opened"] = not bool(re.match(r"还|没|未|尚", text))
        quality = list(re.finditer(r"质量问题.{0,3}?(尚未核实|未经核实|未核实|已核实|已经核实)|已核实.{0,4}质量", message))
        if quality:
            state["quality_verified"] = quality[-1][1] in (None, "已核实", "已经核实")
        for connector, pattern in CONNECTION.items():
            if re.search(pattern, message, re.I):
                state["target_connector"] = connector
                break
        pending = state.pop("pending", [])
        if not topics and not unsupported and isinstance(pending, list):
            topics = [key for key in pending if key in TOPIC]
        if not topics and not unsupported and (mentions or opening or parsed_dates):
            previous = next((row["content"] for row in reversed(messages[:-1]) if row.get("role") == "user"), "")
            topics = [key for key, pattern in TOPIC.items() if re.search(pattern, previous, re.I)]
        if not topics and not unsupported and order_match:
            topics = ["order"]
        routing = "rules"
        if not topics and not unsupported and self.classify:
            topics, routing = self._model_topics(message)
        if allowed_policy is not None:
            current_policy = set(allowed_policy)
            slot_reply = POLICY_FOLLOWUP.search(message.strip()) or bool(
                mentions and any(message.strip() == name for name in (
                    self.products[sku]["name"] for sku in mentions)))
            if slot_reply and not current_policy and isinstance(pending, list):
                # Only continue a real policy exchange when this turn supplies a requested slot.
                for row in reversed(messages[:-1]):
                    if row.get("role") != "user":
                        continue
                    previous_policy = current_policy_topics(row["content"], POLICY_TOPICS)
                    if previous_policy:
                        current_policy.update(set(pending) & previous_policy)
                        break
                    if any(span.kind != "premise" for span in turn_spans(row["content"])):
                        break
            topics = [key for key in topics if key not in POLICY_TOPICS or key in current_policy]
        old_date_slot = state.pop("pending_date", None)
        if old_date_slot and not parsed_dates and (not topics or set(topics) & set(pending)):
            invalid_dates[old_date_slot] = ""
        if invalid_dates:
            state["pending_date"] = next(iter(invalid_dates))
            labels = "、".join(f"{MISSING_LABEL[key]}“{value}”" for key, value in invalid_dates.items())
            parts = [self._clarify(key, *invalid_dates, text=f"{labels}不是有效日期。请重新输入年月日。")
                     for key in topics or ["general"]]
        elif not topics and not unsupported:
            parts = [self._part("general", "uncovered", "我可以帮你查商品规格、店铺政策和模拟订单。请告诉我想查的商品或问题。")]
        else:
            parts = [self._answer(key, state, message, mentions) for key in topics]
            if unsupported:
                for question in unsupported:
                    reason = handoff_reason(question)
                    subject = reason or f"「{question[:80]}」"
                    text = f"关于{subject}，请在工作台点击“新建模拟工单”，填写问题说明并确认提交。"
                    if not reason:
                        text = "店铺资料未覆盖这项要求。" + text
                    part = self._part("general", "uncovered", text)
                    part["handoff"] = {"reason": reason or "资料未覆盖", "summary": (reason or question)[:100]}
                    if order:
                        part["handoff"].update(order_id=order["id"], product_id=order["product_id"])
                    parts.append(part)
        reply = self._reply(parts, state)
        reply["mode"]["generator"] = routing
        return reply

    _date = staticmethod(read_date)

    def _set_order(self, state, order_id):
        if state.get("order_id") != order_id:
            for slot in ("opened", "signed_on", "compare_product_id", "quality_verified"):
                state.pop(slot, None)
        state["order_id"] = order_id
        if order_id in self.orders:
            state["product_id"] = self.orders[order_id]["product_id"]

    @staticmethod
    def _part(topic, action, text, facts=None, missing=(), sources=()):
        return {"topic": topic, "action": action, "text": text, "facts": facts or {},
                "missing": list(missing), "citations": [quote(source) for source in sources]}

    def _clarify(self, topic, *missing, text=None):
        labels = "、".join(MISSING_LABEL[key] for key in missing)
        return self._part(topic, "clarify", text or f"请补充{labels}，我再继续核对。", missing=missing)

    def _reply(self, parts, state):
        action = next(part["action"] for part in sorted(
            parts, key=lambda part: ["clarify", "answer", "tool", "uncovered"].index(part["action"])
        ))
        state["pending"] = [part["topic"] for part in parts if part["action"] == "clarify"]
        cards = {(p["order"]["id"], p["order"]["as_of"]): p["order"] for p in parts if "order" in p}
        missing = list(dict.fromkeys(key for part in parts for key in part["missing"]))
        handoffs = [part["handoff"] for part in parts if "handoff" in part]
        actions = self._next_actions(state, missing)
        actions.extend(self.public_clarification_actions(parts, {action["text"] for action in actions}))
        return {
            **({"order": next(iter(cards.values()))} if len(cards) == 1 else {}),
            **({"handoff": handoffs[0]} if len(handoffs) == 1 else {}),
            "action": action, "text": "\n\n".join(part["text"] for part in parts),
            "facts": {key: value for part in parts for key, value in part["facts"].items()},
            "citations": list({(ref["id"], ref["version"], ref.get("as_of")): ref for part in parts for ref in part["citations"]}.values()),
            "missing": missing, "next_actions": actions,
            "context": {key: value for key, value in state.items() if value is not None},
            "parts": parts, "mode": {"generator": "rules", "reranker": "learned" if self.rerank else "bm25"},
        }

    @staticmethod
    def public_clarification_actions(parts, existing=()):
        actions = []
        existing = set(existing)
        public_choices = []
        for part in parts:
            if part["topic"] != "public_specification" or part["action"] != "clarify":
                continue
            choices = list(part["facts"].get("scope_options", ()))
            fields = part["facts"].get("field_options", ())
            for item in fields:
                if len(parts) == 1 and item.get("explicit_product"):
                    choices.append({"label": item["label"], "text": item["label"]})
                elif "followup" in item:
                    choices.append(item["followup"])
            if choices:
                public_choices.append(choices)
        first_choices = [choices[0] for choices in public_choices]
        remaining_choices = [item for choices in public_choices for item in choices[1:]]
        for choice in first_choices + remaining_choices:
            if choice["text"] not in existing:
                actions.append({"kind": "reply", **choice})
                existing.add(choice["text"])
                if len(actions) == 4:
                    break
        return actions

    def _next_actions(self, state, missing):
        labels = []
        if "product_id" in missing:
            labels.extend(self.products[key]["name"] for key in state.get("candidate_product_ids", []) if key in self.products)
        if "opened" in missing:
            labels.extend(["未拆封", "已拆封"])
        if "signed_on" in missing:
            labels.extend(["今天签收", "昨天签收"])
        if "quality_verified" in missing:
            labels.extend(["质量问题已核实", "质量问题尚未核实"])
        return [{"kind": "reply", "label": label, "text": label} for label in labels]

    def _answer(self, topic, state, message, mentions=()):
        as_of = state["as_of"]
        order = self.orders.get(state.get("order_id"))
        product = self.products.get(state.get("product_id"))
        asks_policy = bool(re.search(
            r"几天内|多少天内|期限|时间窗口|最迟|保留几天|退货政策|换货政策|几天可以|"
            r"有(?:哪[些种]|什么)条件|退货期|换货期|(?:一般|通常|店铺|商城).{0,8}(?:怎么|如何|规则|政策)|"
            r"(?:退货|换货|退换货)(?:的)?(?:规则|条款|规定|条件)|(?:如何|怎么)(?:申请)?(?:退货|换货)", message
        ))
        if topic == "order":
            if not order:
                return self._clarify(topic, "order_id", text="我没找到可查询的模拟订单。请从工作台选一笔订单，或输入正确单号。")
            snapshot_date = min(as_of, self.as_of)
            status, tracking, events = self.order_snapshot(order, snapshot_date)
            if status is None:
                return self._part(topic, "uncovered", "当前查询日期之前没有这笔模拟订单的记录。")
            text = f'截至 {snapshot_date}，订单 {order["id"]} 的状态为{status}。' + (f"物流单号 {tracking}。" if tracking else "")
            part = self._part(topic, "tool", text, {"status": status, "tracking": tracking},
                              sources=[self.evidence(order["id"], "orders", snapshot_date)])
            part["order"] = {"id": order["id"], "product_id": order["product_id"], "status": status,
                             "tracking": tracking, "as_of": snapshot_date,
                             "events": [{k: event[k] for k in ("date","status","tracking") if k in event}
                                        for event in events]}
            return part
        if not product and (topic in ("price", "specs", "compatibility", "compare")
                            or (topic in ("return", "exchange") and not asks_policy)):
            choices = [self.products[key]["name"] for key in state.get("candidate_product_ids", []) if key in self.products]
            return self._clarify(topic, "product_id", text=f"请确认你想查哪一款：{'、'.join(choices)}？" if choices else None)
        if topic in ("price", "specs", "compatibility", "compare"):
            source = self.sources[product["id"], "catalog"]
            facts = {"price_cents": product["price_cents"], "connector": product["connector"],
                     "features": product.get("features", [])}
            if topic == "price":
                text = f'{product["name"]} 的演示售价为 ¥{product["price_cents"] / 100:.2f}。'
            elif topic == "compare":
                ids = list(dict.fromkeys((product["id"], *mentions, state.get("compare_product_id"))))
                variants = [self.products[key] for key in ids if key in self.products]
                if len(variants) < 2:
                    return self._clarify(topic, "compare_product_id")
                sources = [self.sources[item["id"], "catalog"] for item in variants]
                prices = {item["id"]: item["price_cents"] for item in variants}
                minimum = min(prices.values())
                difference = max(prices.values()) - minimum
                cheapest = [item for item in variants if prices[item["id"]] == minimum]
                facts.update(prices=prices, price_difference_cents=difference,
                             lowest_price_product_ids=[item["id"] for item in cheapest])
                summary = "这些型号的演示售价相同。" if not difference else (
                    f"{'、'.join(item['name'] for item in cheapest)}的售价最低，"
                    f"与最高售价相差 ¥{difference / 100:.2f}。"
                )
                return self._part(topic, "answer", "\n".join([summary, *(item["body"] for item in sources)]), facts, sources=sources)
            elif topic == "compatibility":
                facts["compatibility_scope"] = "connector_only"
                target = state.get("target_connector")
                if not target:
                    return self._part(topic, "answer", f'{product["name"]} 的接口为 {product["connector"]}。如果要核对设备，请告诉我设备接口。', facts, sources=[source])
                compatible = bool(re.search(re.escape(target), str(product["connector"]), re.I))
                facts["compatible"] = compatible
                text = f'{product["name"]} 标注的接口为 {product["connector"]}。' + (
                    f"接口类型与 {target} 一致。仅凭接口无法确认设备协议、速率或具体功能。"
                    if compatible else f"资料未列出 {target}，无法确认可直接连接。"
                )
            else:
                text = source["body"]
            return self._part(topic, "answer", text, facts, sources=[source])
        if state.get("order_id") and not order and topic in ("return", "exchange", "refund"):
            return self._clarify(topic, "order_id", text="这个模拟订单号未找到。请更正后我继续帮你核对。")
        ranked = self.candidates(message + " " + (product["name"] if product else ""), as_of,
                                 [product["id"]] if product else [], limit=len(self.documents))
        applicable = [row for row in ranked if row["topic"] == topic]
        # The deterministic applicability check precedes the learned ranking decision.
        specific = [row for row in applicable if row.get("sku_ids")]
        policy = next(iter(specific or applicable), None)
        if not policy:
            return self._part(topic, "uncovered", "这个场景在当前版本的店铺资料中没有可引用的规则。")
        fields = policy["fields"].copy()
        if topic not in ("return", "exchange"):
            return self._part(topic, "answer", policy["body"], fields, sources=[policy])
        if asks_policy:
            return self._part(topic, "answer", policy["body"], fields, sources=[policy])
        sources = [self.sources[product["id"], "catalog"], policy]
        reasons = []
        if order:
            snapshot_day = min(as_of, self.as_of)
            status, _, _ = self.order_snapshot(order, snapshot_day)
            if not status:
                return self._part(topic, "uncovered", f"截至 {snapshot_day} 没有这笔订单的记录，无法核对售后条件。")
            sources.append(self.evidence(order["id"], "orders", snapshot_day))
            if status in {"待发货", "运输中"}:
                reasons.append(f"订单截至 {snapshot_day} 为{status}，尚无签收记录")
        signed_on = order.get("signed_on") if order else state.get("signed_on")
        if signed_on and signed_on <= as_of:
            elapsed = (date.fromisoformat(as_of) - date.fromisoformat(signed_on)).days
            fields.update(signed_on=signed_on, elapsed_days=elapsed)
            if elapsed > fields["days"]:
                reasons.append(f"{signed_on} 签收后已过 {elapsed} 天，超过 {fields['days']} 天期限")
        if fields["requires_unopened"] and state.get("opened") is True:
            reasons.append("商品已拆封，无理由退货条款要求保持未拆封")
        if reasons:
            fields["eligible"] = False
            return self._part(topic, "answer", "；".join(reasons) + "，目前不符合该条款的条件。", fields, sources=sources)
        missing = []
        if not signed_on or signed_on > as_of:
            missing.append("signed_on")
        if fields["requires_unopened"] and "opened" not in state:
            missing.append("opened")
        if topic == "exchange" and state.get("quality_verified") is False:
            return self._part(topic, "answer", f"你表示质量问题尚未核实，可先提交质量核实，再按签收日期判断能否换货。{policy['body']}",
                              fields, sources=[policy])
        if topic == "exchange" and state.get("quality_verified") is not True:
            missing.append("quality_verified")
        if missing:
            return self._clarify(topic, *missing)
        fields["eligible"] = True
        text = f'{signed_on} 签收，截至 {as_of} 为签收后第 {fields["elapsed_days"]} 天，符合该条款的条件。{policy["body"]}'
        return self._part(topic, "answer", text, fields, sources=sources)
