"""Ground private read-only chat in the authenticated order and its records."""

import re

from commerce_errors import CommerceError
from market_purchases import purchased_spec
from commerce_inventory import FOREIGN, MODEL_CODE, STOCK
from product_guidance import EDITION, norm


TICKET = re.compile(r"工单|人工(?:服务)?单|反馈单|人工处理记录")
TICKET_WRITE = re.compile(r"撤销|取消|创建|重新提交|改.{0,5}(?:内容|工单|说明)")
TICKET_ID = re.compile(r"(?<![a-f0-9])[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}(?![a-f0-9])", re.I)
TICKET_FRAGMENT = re.compile(r"工单(?:编号|号码|号)?\s*[:#]?\s*(?:[0-9]{3,}|[a-f0-9]{4,}-)", re.I)
USES = re.compile(r"参数|规格|兼容|接口|卡槽|怎么(?:用|装)|支持|能(?:插|接|连|用|读)|(?:有没有|有).{0,4}(?:麦克风|卡槽|网口)")
PORTS = re.compile(r"tf卡|micro[ -]?sd|(?<!micro)(?<![a-z])sd卡|usb[- ]?[abc]|雷电4|蓝牙|线控麦克风|千兆网口",
                   re.I)
PURCHASE_LINE = re.compile(r"(?<![a-z0-9])l[0-9]+(?![a-z0-9])", re.I)
TICKET_STATES = {"queued": "待处理", "resolved": "已处理", "cancelled": "已撤销"}


def ticket_reply(handoff, customer, question, order=None, historical=False):
    if handoff is None or not TICKET.search(question):
        return None
    if TICKET_WRITE.search(question):
        return ("工单更改需要从自己的工单操作入口确认。当前聊天只提供查询。", None, [])
    if historical:
        return ("工单可查询当前办理记录；历史快照只包含订单资料。", None, [])
    identifiers = set(match.lower() for match in TICKET_ID.findall(question))
    if not identifiers and TICKET_FRAGMENT.search(question):
        return ("请核对并提供完整的工单编号。", None, ["ticket_id"])
    if len(identifiers) > 1:
        return ("请确认要查看的一张工单编号。", None, ["ticket_id"])
    line_ids = {value.upper() for value in PURCHASE_LINE.findall(question)}
    if line_ids and not order and not identifiers:
        return ("请先选择这件商品所属的订单，再查询商品行工单。", None, ["order_id"])
    rows = [row for row in handoff.list(customer, include_lines=True)
            if (not order or row["order_id"] == order["id"])
            and (not line_ids or row.get("line_id") in line_ids)]
    if identifiers:
        rows = [row for row in rows if row["id"] in identifiers]
        if not rows:
            raise CommerceError(404, "ticket_not_found", "未找到该工单。")
    if not rows:
        return ("当前查询范围内没有工单记录。", {"tickets": []}, [])
    if len(rows) > 1 and re.search(r"这张|那张|那个|这一张", question) and not identifiers:
        return ("请提供要查看的工单编号。", None, ["ticket_id"])
    if not identifiers and re.search(r"最近|最新|最后一张", question):
        rows = rows[:1]
    descriptions = []
    for row in rows[:20]:
        scope = f'（{row["order_id"]}，{row["topic"]}）' if row.get("line_id") else ""
        description = f'{row["id"]}{scope} {TICKET_STATES[row["status"]]}'
        if len(rows) == 1 and row.get("resolution"):
            description += f'，客服答复如下。{row["resolution"]}'
        descriptions.append(description)
    statuses = "，".join(descriptions)
    return (f"顾客工单记录，{statuses}。", {"tickets": rows[:20], "ticket_count": len(rows)}, [])


def purchase_spec(catalog, order, question):
    if STOCK.search(question):
        return None
    if result := purchased_spec(catalog.shop, order, question):
        return result
    if not USES.search(question):
        return None
    shop = catalog.shop
    question = norm(question)
    named = set(shop._product_mentions(question))
    line_keys = {key.upper() for key in PURCHASE_LINE.findall(question)}
    named.update(key.upper() for key in re.findall(r"(?<![a-z0-9])sku\d+(?![a-z0-9])", question))
    categories = {product["category"] for product in shop.products.values() if product["category"] in question}
    if not (named or line_keys):
        if categories:
            for category in categories:
                prefix = question.split(category, 1)[0]
                if prefix and not re.search(r"(?:[\s，。？、]|的|[这那][个副条根款件]|订单[里中]|买了)$", prefix):
                    return ("没有与这类或这个品牌对应的已购商品。请确认订单商品行。", None, ["line_id"])
        elif not re.search(r"这(?:个|件|款|只|副)|那(?:个|件|款|只|副)|订单里的商品|这单货|^它", question):
            return ("请明确要核对的是哪件已购商品。", None, ["line_id"])
    lines = [line for line in order["lines"] if (not named or line["product_id"] in named)
             and (not categories or shop.products[line["product_id"]]["category"] in categories)
             and (not line_keys or line["line_id"] in line_keys)]
    if len(lines) != 1 or len(named) > 1 or len(line_keys) > 1:
        return ("请确认要核对的已购商品行。", None, ["line_id"])
    line = lines[0]
    product = catalog.get_product(line["product_id"])
    residue = question
    aliases = [product["name"], *product.get("aliases", []), *product.get("short_aliases", [])]
    for alias in sorted(aliases, key=len, reverse=True):
        residue = residue.replace(norm(alias), " ")
    residue = PURCHASE_LINE.sub("", re.sub(r"\b(?:sku\d+|co-\d{4})\b", "", residue))
    if EDITION.search(residue) or FOREIGN.search(residue) or MODEL_CODE.search(residue):
        return ("这句提到的具体版本未能与已购商品行确认，请核对标签上的型号。", None, ["line_id"])
    features = product.get("features", [])
    public_facts = {"connector": product["connector"], "features": features, "attributes": product["attributes"]}
    title = f'{product["name"]}（{line["line_id"]}）'
    feature_mentions = {value.lower().replace(" ", "") for value in PORTS.findall(question)}
    records = " ".join([product["connector"], *features, *product["attributes"].values()]).lower().replace(" ", "")
    missing = [feature for feature in sorted(feature_mentions)
               if not any(alias in records for alias in (("tf卡", "microsd") if feature in {"tf卡", "microsd", "micro-sd"} else (feature,)))]
    text = f'{title} 的商品档案列出接口 {product["connector"]}，{"、".join(features)}。'
    if missing:
        text += f"档案未确认{'、'.join(missing)}，请以这款商品的标注或设备互认信息为准。"
    return (text, {"line_id": line["line_id"], "product_id": product["id"], "registered_spec": public_facts,
                   "catalog_basis": {"id": product["id"], "version": "catalog"}}, [])
