"""Guide local observation for a clearly identified physical marking."""
import re

from authority_route import CLAUSE, HANDLE, ORDER_RECORD, PUBLIC, PRIVATE_OWNER, SIGNED, owns_order, requests
from catalogue_candidate_plan import SECRET
from commerce_mixed_authority import MixedAuthority
from inquiry_parts import ORDER_REFERENCE

MARKING = re.compile(r"铭牌|贴纸|贴标|标签|标贴|标记|印字|盖章|标识|刻印")
PRESENT = re.compile(r"还(?:在不在|有没有|在吗|在么)|(?:贴|印|刻|盖|写)没(?:贴|印|刻|盖|写)|(?:是否|有没有)(?:还在|脱落|掉了|磨掉|看得清|缺损)|(?:掉了没|脱落没有|看不看得清|清不清楚|字还看得清吗)")
INTERRUPT = re.compile(r"另外|并且|以及|顺便|再问|同时|也想|另一问|另一个|和.{0,6}分别")
SIDE_SCOPE = re.compile(r"购物车|订单|售后|退款|退货|换货|物流|包裹|保修|登录|帐号|账号|账户|授权|会员|[二两三四五\d]个问题")
UNCERTAIN = re.compile(r"假如|如果|比如说|理论上|还没到手|准备买")
OTHER_ASK = re.compile(r"吗|么|呢|多少|几个|哪里|什么|何时|哪种|怎么办|能不能|是否|能否|有没有|是多少|怎么|为何")
VISUAL_FOLLOWUP = re.compile(r"(?:你|您)?(?:这边|那边)?(?:能|能不能|能否|可以|可不可以)?(?:看|辨认|辨别)(?:得?出(?:来)?|得?清(?:楚)?)?(?:吗|么|呢)?")


def guide(commerce, route, payload, ordinary):
    if route not in ("/api/chat", "/api/commerce/knowledge") or not isinstance(payload, dict):
        return ordinary
    if payload.get("variant") is not None or payload.get("page_selection"):
        return ordinary
    if any(value is not None for key, value in payload.get("context", {}).items()
           if key not in {"as_of", "public_product_id", "pending"}):
        return ordinary
    rows = payload.get("messages", []) if route == "/api/chat" else [
        *payload.get("history", []), {"role":"user","content":payload.get("question","")}
    ]
    turns = [message["content"] for message in rows if message["role"] == "user"]
    if not turns or len(turns) > 9:
        return ordinary
    if any(owns_order(t) or any(rx.search(t) for rx in
           (PUBLIC, PRIVATE_OWNER, ORDER_RECORD, SIGNED, SECRET, ORDER_REFERENCE, SIDE_SCOPE)) for t in turns):
        return ordinary
    last = turns[-1]
    active = requests(turns)
    if len(active) != 1 or not HANDLE.search(last) or not MARKING.search(active[0].text) or not PRESENT.search(active[0].text):
        return ordinary
    if INTERRUPT.search(last) or UNCERTAIN.search(last):
        return ordinary
    pieces = [p[0].strip() for p in CLAUSE.finditer(active[0].text)]
    matches = [piece for piece in pieces if PRESENT.search(piece)]
    if len(matches) != 1 or any(
        piece != matches[0] and OTHER_ASK.search(piece) and not VISUAL_FOLLOWUP.fullmatch(piece)
        for piece in pieces
    ):
        return ordinary
    parts = ordinary.get("parts") or [ordinary]
    if any(p.get("action") not in ("uncovered","clarify") or p.get("citations") or p.get("order") or p.get("handoff")
           or set(p.get("missing", ())).intersection({"authorization","order_id","order_line"}) for p in parts):
        return ordinary
    part = MixedAuthority.unconfirmed_physical(
        "请查看实物上原来贴放或印刻标记的位置和周边，确认标记是否还在、字迹能否辨认。"
        "需要留存时，可以拍一张该位置的近照，并遮住序列号和个人信息。")
    response = commerce._public_catalogue_response(dict(parts=[part], facts={}))
    if route == "/api/commerce/knowledge":
        response.update(decision="physical_item", strategy="rules")
    return response
