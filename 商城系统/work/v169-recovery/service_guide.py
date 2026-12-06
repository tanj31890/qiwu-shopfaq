"""Expose only read-only assistance for the active customer's purchased line."""

import re
from unicodedata import normalize

from commerce_errors import CommerceError
from commerce_queries import recorded_refund_total
from consultation_topics import missing_property_message, purchase_topic_reply, requested_property, requested_topics, specification_subjects
from cross_order import cross_plan, describe_tasks, normalize_codes, order_codes
from parcel_context import line_fulfillment
from purchase_scope import (compatible_variant, descriptors, foreign_reference, inner_subjects, package_owners, invalid_reference, name_suffix_match, normalized,
                            numbered_positions, proposed_line, purpose_match, size_only, surfaces, vague_item_reference)
from service_coordination import paired_routes
from service_ellipsis import (FOREIGN, MENTION_ONLY, QUOTED_INSTRUCTION, needs_item_confirmation,
                              requests_write_with_read, shared_routes)
from service_intent import OTHER_BUYER_ORDER, asks_projected_refund
from service_plan import (CURRENT_ELIGIBILITY_CONDITION, UNSAFE_CLAUSE, condition_before_next_read,
                          propose_plan, purchase_wording)
from service_revision import revised_read, route


ORDERS = re.compile(r"(?<![a-z0-9-])CO-\d+(?![a-z0-9-])", re.I)
LEGACY_ORDERS = re.compile(r"(?<![a-z0-9-])O\d{8}(?![a-z0-9-])", re.I)
LINES = re.compile(r"(?<![a-z0-9])L\d+(?![a-z0-9])", re.I)
PRODUCTS = re.compile(r"(?<![a-z0-9])SKU\d+(?![a-z0-9])", re.I)
CLAIMS = re.compile(r"(?<![a-z0-9-])(?:[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})(?![a-z0-9-])", re.I)
OTHER_ORDER = re.compile(r"别单|另单|上(?:一)?单|(?:另一(?:个|笔|张)?|别的|其他)(?:的)?订单")
EXPLICIT_CHOICE = re.compile(r"或者|或是|还是(?:查|看|问)|二选一|其中一个就好")
CONFIRMED_READ_SUFFIX = re.compile(r"[,，]\s*(?:想请(?:人|客服)|麻烦|请|想|希望)(?:帮我)?(?:核对|查询|查|看看)(?:一下|下)?[。!！?？]*$")
VIEWS = {"eligibility", "claim", "settlement", "parcel"}
# In the selected order, an unqualified application-status lookup refers to
# its after-sales case. Full matching excludes external services and actions.
LINE_CLAIM_LOOKUP = re.compile(
    r"(?:(?:我)?(?:想|要)|能否|能不能|可否|可不可以|可以|能|请|帮我|麻烦|给我|先|再)*"
    r"(?:查(?:一下|看|询)?|看(?:看|下|一下)?|核对|确认)"
    r"(?:(?:现在|当前)?(?:所选|选中)?(?:的)?(?:这一?|本|该)?(?:个|件|笔)?(?:订单|商品行|商品|行)(?:上|中|里)?的?)?"
    r"(?:售后)?(?:申请|工单)(?:的)?(?:办理)?(?:进度|状态|进展|处理结果)(?:吗|么|呢|吧)?[。?？!！]*$"
)
CONFIRMED_PRODUCT_KINDS = {"count", "included", "capacity", "required", "purchase"}
CONTINUATION = re.compile(
    r"(?:(?:那|那么|所以|刚才(?:那一?项|那个|查的那项)|它|这项|那个))?"
    r"\s*(?:现在|目前|今天|最新)?\s*"
    r"(?:怎么样(?:了)?|咋样(?:了)?|什么情况(?:了)?|什么状态(?:了)?|有变化吗|有更新吗|有动静了吗|有结果了吗|呢)"
    r"[？?。！!]*"
)
FOLLOW_UP_SUBJECT = (r"(?:(?:那么|所以|那)[,，\s]*)?"
                     r"(?:(?:刚才(?:说的|查的)?|上(?:次|一条)|这|那)(?:的)?"
                     r"(?:一?[项条个点]|个(?:结论|答复|答案)|结论|答复|答案)?\s*)?")
FOLLOW_UP_BASIS = re.compile(
    FOLLOW_UP_SUBJECT +
    r"(?:有(?:什么)?依据吗|(?:的)?依据(?:是)?什么|怎么(?:知道|确认|查到|得出|算出来)的|为什么(?:这么|这样)说|"
    r"(?:这个)?(?:数据|结论)?(?:是)?从哪(?:里|儿)?(?:来|查到的)|(?:你)?(?:是)?根据什么(?:说|判断|确认)的|"
    r"(?:查看|看一下)(?:这条答复的)?依据)[?？。！!]*"
)
FOLLOW_UP_REPEAT = re.compile(
    FOLLOW_UP_SUBJECT +
    r"(?:(?:能(?:不能)?|可以|麻烦|请|帮我|劳驾)\s*)*(?:再|重新)(?:帮我)?(?:查|核对|确认|说)(?:一(?:下|遍|次)|下)?"
    r"(?:刚才(?:那一?项|的问题)|上(?:次|一条)(?:的答复)?|这(?:个|项)|那(?:个|项))?(?:吗|吧|呢)?[?？。！!]*"
)
ACKNOWLEDGEMENT = re.compile(r"(?:好(?:的|嘞)?|谢谢(?:你|啦)?|谢了|明白了|知道了|清楚了|收到|了解了|ok)[,，\s。!！]*(?:(?:谢谢(?:你|啦)?|明白了|知道了)[。!！]*)?", re.I)
SERVICE_BASES = {
    "eligibility": "根据此商品行的订单状态、退换规则及相应期限核对。具体可办数量还要结合实际拆封情况和已有申请。",
    "claim": "根据本商品行关联的售后申请及处理记录。",
    "settlement": "根据本商品行已在商城记账的售后退款金额。实际到账需到原支付渠道核对。",
    "parcel": "根据本商品行关联的包裹和物流登记。缺少分包资料时，可核对的是整单记录。",
}


def conversation_reply(catalog, customer_id, scope, payload, question, *, scope_arm, plan_arm, cross_arm):
    if ACKNOWLEDGEMENT.fullmatch(question):
        return {"conversation_answer": "好的。还可以继续核对这件商品、申请进度或账单。"}
    basis = FOLLOW_UP_BASIS.fullmatch(question)
    repeat = FOLLOW_UP_REPEAT.fullmatch(question)
    if not (basis or repeat or CONTINUATION.fullmatch(question)):
        return None
    previous = payload.get("previous_question")
    if type(previous) is not dict or any(previous.get(key) != value for key, value in scope.items()):
        return {"conversation_answer": "请先说一下要核对哪项内容，我会按当前商品行查找。"} if basis or repeat else None
    original = previous.get("question")
    if (not isinstance(original, str) or not 1 <= len(original.strip()) <= 360 or
            ("confirm_line" in previous and type(previous["confirm_line"]) is not bool)):
        raise CommerceError(400, "invalid_question", "上一条问题格式无效，请重新提出要核对的问题。")
    # Rerun the original read against the selected, owned line. The browser supplies
    # only the original query, never the previous answer or evidence.
    lookup_payload = {key: value for key, value in payload.items()
                      if key not in {"previous_question", "prior", "confirm_line"}}
    lookup_payload.update(question=original)
    lookup_payload.update({key: previous[key] for key in ("confirm_line", "confirmed_product_query") if key in previous})
    result = recommend(catalog, customer_id, lookup_payload, scope_arm=scope_arm, plan_arm=plan_arm, cross_arm=cross_arm)
    answer = result.get("product_answer")
    view = result.get("intent")
    if result.get("product_model_preparing"):
        return {"product_model_preparing": True}
    if basis:
        if view in SERVICE_BASES:
            text = SERVICE_BASES[view]
        elif answer and answer.get("evidence"):
            text = f"上一项「{answer['field']}」的依据是「{answer['evidence']}」。"
            if answer["method"] == "clarify":
                text += "资料里缺少能直接确认的细节。"
        elif result.get("service_help"):
            text = "上一项是根据该商品行适用的商城售后流程给出的办理指引。"
        else:
            text = "上一问没有能直接核实的资料。可以按当前商品行继续核对具体字段、订单记录或实物标识。"
        return {"conversation_answer": text}
    if answer or view or result.get("service_help"):
        return dict(result, continued=True, continued_question=original)
    return {"conversation_answer": "上一问还没有可重新查询的单项结果。请明确想核对的规格字段、包裹或售后事项。"}


def owned_line(catalog, customer_id, order_id, line_id):
    if not isinstance(order_id, str) or not ORDERS.fullmatch(order_id) or not isinstance(line_id, str) or not LINES.fullmatch(line_id):
        raise CommerceError(400, "invalid_scope", "请选择有效的订单和商品行。")
    order = catalog.get_order(customer_id, order_id)
    line = next((line for line in order["lines"] if line["line_id"] == line_id.upper()), None)
    if line is None:
        raise CommerceError(404, "line_not_found", "未找到该商品行。")
    return order, line


def confirmed_product_query(payload):
    if "confirmed_product_query" not in payload:
        return None
    raw = payload["confirmed_product_query"]
    error = CommerceError(400, "invalid_product_confirmation", "请选择要核对的内容，并填写所问物品。")
    if (type(raw) is not dict or set(raw) - {"kind", "object"} or not payload.get("line_navigation")
            or not payload.get("product_answers") or payload.get("confirm_line") or "prior" in payload):
        raise error
    kind, item = raw.get("kind"), raw.get("object", "")
    if not isinstance(kind, str) or kind not in CONFIRMED_PRODUCT_KINDS or not isinstance(item, str):
        raise error
    item = normalize("NFKC", item).strip()
    if (len(item) > 80 or not item.isprintable() or bool(item) != (kind != "purchase")
            or any(pattern.search(item) for pattern in (ORDERS, LEGACY_ORDERS, LINES, PRODUCTS, CLAIMS, OTHER_ORDER))
            or foreign_reference(item)):
        raise error
    return kind, item


def navigation(catalog, order, line, question, confirm, *, arm='learned', topics=()):
    """Return whether routing can proceed and an optional same-order target for confirmation."""
    positions = numbered_positions(question)
    items = order['lines']
    names = set(catalog.shop._product_mentions(question)) | {sku.upper() for sku in PRODUCTS.findall(question)}
    line_ids = {name.upper() for name in LINES.findall(question)}
    inner = inner_subjects(question)
    hints = set(descriptors(question))
    hints, stated_subjects = specification_subjects(question, hints, topics)
    inner.update(stated_subjects)
    hints.update(hint for hint in inner if any(
        name_suffix_match(hint, catalog.get_product(candidate['product_id']), allow_short=True) for candidate in items))
    owners = {hint for hint in package_owners(question) if any(
        name_suffix_match(hint, catalog.get_product(candidate["product_id"]), allow_short=True) for candidate in items)}
    if len(owners) == 1:
        owner = next(iter(owners))
        # Only remove packaging predicates or clearly marked component references.
        # A separate product locator remains a conflicting reference.
        hints = {h for h in hints if not h.startswith(owner) and not re.match(r"^(?:另|额外)?(?:备用|附赠|随附)", h)}
        hints.add(owner)
        inner.add(owner)
    explicit = bool(positions or line_ids or names)
    if not (explicit or hints or vague_item_reference(question)):
        return not confirm and not foreign_reference(question), None
    if invalid_reference(question) or (vague_item_reference(question) and not explicit):
        return False, None
    if len(names) > 1 or len(line_ids) > 1 or len(positions) > 1 or len(hints) > 1:
        return False, None
    if positions and (min(positions) < 1 or max(positions) > len(items)):
        return False, None
    options = []
    for position, candidate in enumerate(items, 1):
        if ((positions and position not in positions) or (line_ids and candidate['line_id'] not in line_ids)
                or (names and candidate['product_id'] not in names)):
            continue
        options.append((candidate['line_id'], surfaces(catalog.get_product(candidate['product_id']))))
    if not options:
        return False, None
    grounded = set()
    if hints:
        hint = next(iter(hints))
        option = [(key, titles) for key, titles in options if compatible_variant(hint, titles)]
        if not option:
            return False, None
        grounded = {candidate['line_id'] for candidate in items
                    if name_suffix_match(hint, product := catalog.get_product(candidate['product_id']), allow_short=hint in inner)
                    or purpose_match(hint, product, question)}
        if grounded:
            matched = grounded.intersection(key for key, _ in option)
            if len(matched) != 1:
                return False, None
            target = matched.pop()
        elif size_only(hint) and len(option) == 1:
            target = option[0][0]
        elif explicit and len(option) == 1:
            # The hard locator, not the model, establishes this target. A conflicting descriptor must still agree.
            key, titles = option[0]
            literal = any(normalized(hint) in normalized(title) or normalized(title) in normalized(hint) for title in titles)
            if not literal and proposed_line(hint, option, arm=arm) != key:
                return False, None
            target = key
        else:
            target = proposed_line(hint, option, arm=arm)
    else:
        target = options[0][0] if explicit and len(options)==1 else None
    if not target:
        return False, None
    if target == line['line_id'] and (confirm or explicit or grounded):
        return True, None
    return False, target


def recommend(catalog, customer_id, payload, *, scope_arm='learned', plan_arm='continued', cross_arm='continued'):
    order, line = owned_line(catalog, customer_id, payload["order_id"], payload["line_id"])
    question = payload["question"]
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 360:
        raise CommerceError(400, "invalid_question", "请输入 1 至 360 字的问题。")
    if any(key in payload and type(payload[key]) is not bool for key in
           ('multiple', 'line_navigation', 'confirm_line', 'plan_queries', 'cross_orders', 'explain', 'product_answers')):
        raise CommerceError(400, "invalid_question", "查询选项应为布尔值。")
    if 'confirm_line' in payload and not payload.get('line_navigation'):
        raise CommerceError(400, "invalid_question", "确认商品行时需要使用商品行导航。")
    if payload.get('plan_queries') and not (payload.get('line_navigation') and payload.get('multiple')):
        raise CommerceError(400, "invalid_question", "按商品分项查询需要启用多事项及商品行导航。")
    if payload.get('cross_orders') and not payload.get('plan_queries'):
        raise CommerceError(400, "invalid_question", "跨订单查询需要启用逐项查询。")
    confirmed = confirmed_product_query(payload)
    question = normalize("NFKC", question).strip()
    cross_orders = payload.get('cross_orders')
    if cross_orders:
        question = normalize_codes(question)
    scope = {"order_id": order["id"], "line_id": line["line_id"]}
    active = revised_read(question)
    topics = requested_topics(active or question) if payload.get("product_answers") and confirmed is None else ()
    if OTHER_BUYER_ORDER.search(purchase_wording(question if active is None else active)):
        return {"scope": scope, "intent": None, "scope_confirmation_required": True}
    if cross_orders and any(code != order['id'] for code in order_codes(question)):
        if LEGACY_ORDERS.search(question) or CLAIMS.search(question):
            return {"scope": scope, "intent": None, "scope_confirmation_required": True}
        tasks = cross_plan(catalog, customer_id, order, line, question, navigation, arm=cross_arm)
        if tasks:
            return {"scope": scope, "intent": None, "order_plan": describe_tasks(catalog, customer_id, order, tasks)}
        return {"scope": scope, "intent": None, "scope_confirmation_required": True}
    product_id = line["product_id"]
    references = (
        (ORDERS, order["id"]), (LINES, line["line_id"]), (PRODUCTS, product_id),
    )
    named_products = set(catalog.shop._product_mentions(question))
    external = (any(item.upper() != order['id'] for item in ORDERS.findall(question)) or OTHER_ORDER.search(question)
                or LEGACY_ORDERS.search(question) or CLAIMS.search(question))
    if external:
        return {"scope": scope, "intent": None, "scope_confirmation_required": True}
    if payload.get('plan_queries'):
        planned_question = purchase_wording(question)
        if foreign_reference(planned_question):
            return {"scope": scope, "intent": None, "scope_confirmation_required": True}
        if requests_write_with_read(question) or UNSAFE_CLAUSE.search(question):
            return {"scope": scope, "intent": None, "separate_action_required": True}
        if condition_before_next_read(question):
            return {"scope": scope, "intent": None, "condition_confirmation_required": True}
        if CURRENT_ELIGIBILITY_CONDITION.fullmatch(question):
            return {"scope": scope, "intent": "eligibility"}

        def match(fragment, explicit_current):
            allowed, suggested = navigation(catalog, order, line, fragment, not explicit_current, arm=scope_arm)
            return line['line_id'] if allowed else suggested

        tasks, unresolved = propose_plan(planned_question, match, arm=plan_arm)
        if tasks:
            return {"scope": scope, "intent": None,
                    "service_plan": [{"line_id": key, "intent": view} for key, view in tasks]}
        if unresolved:
            return {"scope": scope, "intent": None, "scope_confirmation_required": True}
    if payload.get('line_navigation'):
        if active == '':
            clarification = {"scope": scope, "intent": None}
            if payload.get("product_answers"):
                clarification["consultation_followup"] = consultation_followup(catalog, line, question)
            return clarification
        allowed, target = navigation(catalog, order, line, active or question, payload.get('confirm_line', False),
                                     arm=scope_arm, topics=topics)
        if not allowed:
            result = {"scope": scope, "intent": None, "scope_confirmation_required": True}
            if target:
                result['suggested_line_id'] = target
            return result
    elif (any({item.upper() for item in pattern.findall(question)} - {value} for pattern, value in references)
          or named_products - {product_id}):
        return {"scope": scope, "intent": None, "scope_confirmation_required": True}
    if payload.get("multiple"):
        if FOREIGN.search(question):
            return {"scope": scope, "intent": None, "scope_confirmation_required": True}
        if requests_write_with_read(question):
            return {"scope": scope, "intent": None, "separate_action_required": True}
        if any(rule.search(question) for rule in (QUOTED_INSTRUCTION, MENTION_ONLY, EXPLICIT_CHOICE)):
            clarification = {"scope": scope, "intent": None}
            if payload.get("product_answers"):
                clarification["consultation_followup"] = consultation_followup(catalog, line, question)
            return clarification
        routes = paired_routes(question) or shared_routes(question, arm='parent')
        if routes:
            return {"scope": scope, "intent": None, "intents": routes}
        routes = shared_routes(question)
        if routes:
            result = {"scope": scope, "intent": None, "intents": routes}
            if payload.get("explain"):
                result["interpretation"] = "neural_split"
            return result
        if needs_item_confirmation(question):
            return {"scope": scope, "intent": None, "item_confirmation_required": True}
    if payload.get("product_answers") and payload.get("line_navigation") and confirmed is None and "previous_question" in payload:
        continuation = conversation_reply(catalog, customer_id, scope, payload, active or question,
                                          scope_arm=scope_arm, plan_arm=plan_arm, cross_arm=cross_arm)
        if continuation is not None:
            return {"scope": scope, "intent": None, **continuation}
    if asks_projected_refund(question if active is None else active):
        return {"scope": scope, "intent": None, "refund_estimate_requested": True}
    if topics and payload.get("line_navigation"):
        answer = purchase_topic_reply(catalog, order, line, topics, active or question)
        return {"scope": scope, "intent": None, "product_answer": answer}
    method = "direct"

    def mark_model():
        nonlocal method
        method = "learned"

    def mark_revision():
        nonlocal method
        method = "revision_learned"

    trace = mark_model if payload.get("explain") else None
    revision_trace = mark_revision if trace else None
    intent = route(question, on_model=trace, on_revision_model=revision_trace)
    if intent is None and payload.get('line_navigation') and (suffix := CONFIRMED_READ_SUFFIX.search(question)):
        intent = route('查一下' + question[:suffix.start()], on_model=trace, on_revision_model=revision_trace)
    if intent is None and payload.get("line_navigation") and LINE_CLAIM_LOOKUP.fullmatch(active or question):
        intent = "claim"
    result = {"scope": scope, "intent": intent if intent in VIEWS else None}
    if trace and result["intent"]:
        result["interpretation"] = method
    prior = payload.get("prior")
    if (result["intent"] is None and isinstance(prior, dict) and set(prior) == {"order_id", "line_id", "intent"}
            and isinstance(prior["intent"], str) and prior["intent"] in VIEWS
            and all(prior[key] == value for key, value in scope.items()) and CONTINUATION.fullmatch(question)):
        return dict(result, intent=prior["intent"], continued=True)
    if result["intent"] is None and payload.get("product_answers") and payload.get("line_navigation"):
        from purchased_answers import product_reply
        from service_help import explain_service

        guidance = explain_service(line, active or question)
        if guidance:
            result["service_help"] = guidance
        elif confirmed is not None:
            from purchased_answers import confirmed_product_reply

            result.update(confirmed_product_reply(catalog, line, *confirmed))
        else:
            result.update(product_reply(catalog, line, active or question))
            answer = result.get("product_answer") or {}
            if (not result.get("product_model_preparing") and
                    (not answer or answer.get("field") == "核对字段" and answer.get("method") == "clarify")):
                wanted = active or question
                title = catalog.get_product(line["product_id"])["name"]
                if missing := missing_property_message(wanted, title):
                    result["product_answer"] = {
                        "field": requested_property(wanted), "text": missing, "method": "clarify",
                    }
                else:
                    result["consultation_followup"] = consultation_followup(catalog, line, wanted)
    return result


def consultation_followup(catalog, line, question):
    """Facts and a next choice for a question without a verified direct answer."""
    purchase = line.get("purchase") or {}
    title = catalog.get_product(line["product_id"])["name"]
    fields = purchase.get("fields") or {}
    def overlap(label):
        pairs = {label[i:i + 2] for i in range(len(label) - 1)}
        return sum(pair in question for pair in pairs)

    choices = []
    for label in sorted(fields, key=overlap, reverse=True):
        meta = fields[label]
        if meta.get("value") is None:
            continue
        unit = meta.get("display_unit") or meta.get("unit", "")
        unit = {"code": "", "count": "", "mm": "毫米", "cm": "厘米"}.get(unit, unit)
        choices.append({"name": label, "value": f"{meta['value']}{unit}"})
        if len(choices) == 3:
            break
    if choices:
        facts = "；".join(f"{item['name']}为{item['value']}" for item in choices)
        text = f"关于{title}，这笔订单能核实的资料包括：{facts}。你想核对其中哪项，还是遇到了收货或退换问题？"
    else:
        text = f"这笔订单没有保存{title}的规格明细。你可以查询这件商品的包裹、退换条件或退款记录。"
    return {"subject": title, "fields": choices, "text": text}


def lookup(catalog, claims, customer_id, order_id, line_id, view):
    if view not in ("claim", "settlement", "parcel"):
        raise CommerceError(404, "not_found", "未找到售后核对入口。")
    order, line = owned_line(catalog, customer_id, order_id, line_id)
    records = [claim for claim in claims.for_order(customer_id, order["id"]) if claim["line_id"] == line["line_id"]]
    data = {"scope": {"order_id": order["id"], "line_id": line["line_id"]}}
    if view == "claim":
        data["claims"] = [{key: claim[key] for key in ("id", "kind", "status", "quantity", "held_quantity", "received_quantity")}
                          for claim in records]
    elif view == "parcel":
        data["fulfillment"] = line_fulfillment(order, line["line_id"], details=True)
        data["handoffs"] = [{"claim_id": claim["id"], "handoff": claim["return_handoff"],
                             "warehouse_received_quantity": claim["received_quantity"]}
                            for claim in records if claim.get("return_handoff") and claim["status"] != "cancelled"]
        data["replacement_shipments"] = [dict(claim["replacement_shipment"], claim_id=claim["id"])
                                         for claim in records if claim.get("replacement_shipment")]
        data["replacement_tracking_history"] = [dict(claim_id=claim["id"], action=event["action"],
                previous_tracking=event["previous_tracking"], tracking=event.get("tracking"), at=event["at"])
            for claim in records for event in claim["timeline"]
            if event["action"] in ("correct_replacement_tracking", "void_unshipped_replacement")]
    else:
        amount = recorded_refund_total(order, records)
        if amount > line["paid_unit_cents"] * line["quantity"]:
            raise CommerceError(503, "ledger_inconsistent", "本商品行已记账退款超过实付，暂时无法提供金额。")
        data.update(mock_refunded_cents=amount, bank_receipt_status="unverified")
    return data
