"""Answer explicit document and personal fulfillment clauses through separate authorities."""
import re

from catalogue_candidate_plan import SECRET
from catalogue_question_positions import positions
from commerce_mixed_authority import DOCUMENT_SCOPE,REPORTED,SIGNED,transaction,MixedAuthority,OWN_ITEM,PERSONAL_SHIPMENT,RECEIVED_ITEM
from commerce_api import requested_order_operations
from commerce_fulfillment import MANIFEST_SCOPE
from inquiry_parts import PERSONAL_ORDER,active_customer_text,parts_service_request,private_order_topic
from public_scope_shadow import ORDER_REFERENCE
from ground_state import CLAUSE,UNRESOLVED
from storage_fields import AMBIENT


SENTENCE=re.compile(r"[^。！？?!；;\r\n]+")
PERSON=re.compile(r"我(?:们)?(?:自己|本人)?(?:这|那|的|实际|购买|签收|到手|收到)|本人|自己(?:的|实际)|(?:这|那)(?:笔|一笔)订单")
FULFILL=re.compile(r"实(?:际|收|发|寄)|随(?:单|包|箱|货)|发来|寄来|收到|到手|装箱|已装|安装|实配|装的|装了")
CONTENTS=re.compile(r"附件|配件|备件|部件|零件|随附物|装箱|箱内|随货|附送|附赠|附没附|装.{0,5}(?:哪些|什么|哪种)|标配|实配|扶手|充电器|电池|水袋|线缆")
ASK=re.compile(r"哪些|哪(?:一|一种|种|个|款)|什么|有无|是否|有没有|附没附|带没带|装没装|能否核对|核实|查一下|确认")
ORDER=re.compile(r"订单|我(?:们)?(?:的|这|那)(?:一)?(?:笔|个)?单|本人(?:购买|订购)|收货|收到|签收|发来|寄来|包裹")
ALTER=re.compile(r"自行|自己(?:装|改|换)|换装|改装|经我|后来换|退(?:货|款)|换货|取消订单|重新发|补发|投诉|赔偿|维修|费用|运费|时效|下单前|承诺|能保证|一般|通常|政策")
BUY=re.compile(r"(?:我|我们|本人)?(?:刚|已经|最后|实际|这次|刚刚|自己)?(?:购买|购入|订购|买|选购|确认|选定|选择|看|在看)(?:的(?:型号|商品|产品)?|了)?(?:是|为)?\s*")
DELIVERY_BACKGROUND=re.compile(r"(?:我(?:的)?|这(?:个|件|笔|一)?|那(?:个|件|笔|一)?)?(?:订单|单|包裹|快递|货|商品)(?:我)?(?:已经|已|刚刚|刚|已经刚|才)?(?:到(?:了|手|货)?|收到了|签收了?|下了|下单了|购买了|发货了?)")
PUBLIC_BAD=re.compile(r"实物|实测|实收|实际|包裹|订单|退款|发给我|我收到|假设|不确定|验证码|手机|收件人|[0-9]{7,}")
DISPATCH=re.compile(r"发给|寄给|配发|发出|寄出|发来|寄来|发的|寄的|打包|装箱|包装内|箱内|箱里|盒内|随(?:包|箱|单|货)|送达|签收|实发|实寄|实收|交付")
READ_REJECT=re.compile(r"朋友|同事|别人的|不(?:是要|再|用)?(?:问|查|看)|下单前|现场|实测|测量|检测")


def private_contents(text,history):
    # An active request about what actually arrived/was fitted in a buyer's
    # own order, not an installation guide, general policy or factory bundle.
    if (DOCUMENT_SCOPE.search(text) or ALTER.search(text) or REPORTED.search(text) or READ_REJECT.search(text)
            or active_customer_text(text)!=text or requested_order_operations(text)):
        return False
    # A private dispatch record is already an authority boundary, irrespective
    # of the product or attribute. No catalogue field vocabulary is needed.
    owned = any(rx.search(text) for rx in (PERSONAL_ORDER,PERSONAL_SHIPMENT,OWN_ITEM,RECEIVED_ITEM))
    owned = owned or bool(PERSON.search(text) and ORDER.search(text))
    if owned and (DISPATCH.search(text) or MANIFEST_SCOPE.search(text)):
        if ASK.search(text) or re.search(r"多少|几(?:件|个|台|盒)|吗|么|了没|核对|查查|查一查|请查",text) or private_order_topic(text)=="order" or parts_service_request(text)=="receipt":
            return True
    if not (PERSON.search(text) and FULFILL.search(text) and CONTENTS.search(text) and ASK.search(text)):
        return False
    return bool(ORDER.search(text) or any(BUY.match(t.strip()) and (ORDER.search(t) or DELIVERY_BACKGROUND.search(t)) for t in history))


def projection(reader,history):
    """Return only the exact registered SKU wording, from closed buyer declarations."""
    names=[]
    for t in history:
        for m in CLAUSE.finditer(t):
            s=m[0].strip()
            if not s or DELIVERY_BACKGROUND.fullmatch(s) or AMBIENT.fullmatch(s):continue
            if UNRESOLVED.search(s) or REPORTED.search(s):return None
            hits=reader.hits(s)
            if len(hits)!=1:return None
            h,ids=hits[0]
            if len(ids)!=1 or not BUY.fullmatch(s[:h.start()]) or s[h.end():].strip():return None
            names.append((next(iter(ids)),h[0]))
    return names[-1] if names and len({s for s,_ in names})==1 else None


def verify_public(reader,sku,name,clause,client,mode):
    if mode=="off" or not DOCUMENT_SCOPE.search(clause) or transaction(clause) or PUBLIC_BAD.search(clause):
        return None
    # No class in the evidence path receives the raw order, history or complete
    # mixed message. These two strings have independent, explicit public roles.
    turns=[name,clause]
    layout=positions(turns,combine_axes=True,project_pairs=True)
    if len(layout)!=1:return None
    a,b=layout[0].target
    eligible=reader.browser.applicable(sku,turns,[2,a,b,1])
    ok=[]
    for e in eligible.values():
        if reader.field(e,clause,clause,[name]) and not e.contract["conditions"]:
            ok.append(e)
    if len(ok)!=1:return None
    e,=ok
    if client is not None:
        from candidate_text import load_candidates
        from ground_state import span_text
        if not hasattr(reader,"projection_cards"):
            reader.projection_cards=load_candidates(reader.site)
        cards=reader.projection_cards
        request=dict(turns=turns,focus=[1,a,b],candidates=[dict(id="PUBLIC/"+row.ref,sku=sku,text=cards["PUBLIC/"+row.ref]["text"])
                    for row in sorted(eligible.values(),key=lambda x:x.ref)])
        status,state=client(request)
        if (not state or state["sku"]!=sku or state["candidate_id"]!="PUBLIC/"+e.ref or state["conditions"]
                or state["owner"]!=[0,0,len(name)] or state["field"][0]!=1 or not a<=state["field"][1]<state["field"][2]<=b
                or not reader.field(e,clause,span_text(turns,state["field"]),[name])):return None
    if mode!="verified":return None
    part=reader.browser.read(e)
    if not part:return None
    part["text"]=part["text"].removeprefix("所选厂商原件条目。")
    part["facts"].pop("selected_manufacturer_entry",None)
    part["facts"]["public_clause_verified"]=True
    return part


def authorize(text):
    part=MixedAuthority.authorization_required(text)
    part["missing"]=["authorization","order_id","order_line"]
    part["text"]="请先在店铺用已授权的顾客会话选择本人订单和对应商品，再核对订单行及装箱或收货记录。"
    return part


def answer(reader,commerce,route,payload,ordinary,verified_page_sku,client,mode):
    if route not in ("/api/chat","/api/commerce/knowledge"):return ordinary
    ms=payload.get("messages") if route=="/api/chat" else [*payload.get("history",[]),dict(role="user",content=payload["question"])]
    if (not ms or ms[-1]["role"]!="user" or any(m["role"] not in ("user","assistant") for m in ms) or "variant" in payload
            or any((k not in ("as_of","pending","public_product_id") and v is not None) for k,v in payload.get("context",{}).items())):return ordinary
    # UI conversation histories normally contain assistant replies. A reply
    # contributes no owner, question, evidence or private account information.
    turns=[m["content"] for m in ms if m["role"]=="user"]
    if not 1<=len(turns)<=9:return ordinary
    if any(SECRET.search(t) or SIGNED.search(t) or ORDER_REFERENCE.search(t) or REPORTED.search(t) for t in turns):return ordinary
    question=turns[-1]
    segments=[(m.start(),m.end(),m[0]) for m in SENTENCE.finditer(question) if m[0].strip()]
    if not segments or len(segments)>3:return ordinary
    kinds=[private_contents(t,turns[:-1]) for _,_,t in segments]
    if not any(kinds):return ordinary
    old=ordinary.get("parts") or [ordinary]
    if any(p.get("order") or p.get("handoff") or p.get("action")=="tool" or
           any(not c.get("id","").startswith("PUBLIC/") for c in p.get("citations",[])) for p in old):return ordinary
    if all(kinds):
        if len(segments)!=1:return ordinary
        if len(old)==1 and old[0]["action"]=="clarify" and {"authorization","order_id","order_line"}<=set(old[0].get("missing",[])):return ordinary
        parts=[authorize(question)]
    else:
        if len(segments)!=2 or sum(kinds)!=1:return ordinary
        source=projection(reader,turns[:-1])
        selector=payload.get("product_id") or payload.get("context",{}).get("public_product_id")
        if source and any(s and s!=source[0] for s in (selector,verified_page_sku)):return ordinary
        parts=[]
        for i,(start,end,t) in enumerate(segments):
            oldp=old[i] if len(old)==len(segments) else {}
            if kinds[i]:
                # Private records require a buyer session and an order line
                # even if the source for the neighbouring question is absent.
                part=authorize(t)
            else:
                if not DOCUMENT_SCOPE.search(t) or transaction(t) or PUBLIC_BAD.search(t):return ordinary
                if oldp.get("action")=="answer" and oldp.get("citations"):
                    part=oldp
                else:
                    part=verify_public(reader,*source,t,client,mode) if source else None
                    if part is None:
                        if oldp.get("action") in ("clarify","uncovered") and not oldp.get("citations"):
                            part=oldp
                        else:return ordinary
            parts.append(dict(part,span=dict(start=start,end=end)))
    result=commerce._public_catalogue_response(dict(parts=parts,facts={}))
    if any(not kinds[i] and part.get("action") in ("clarify","uncovered") for i,part in enumerate(parts)):
        for action in ordinary.get("next_actions",()):
            if action not in result["next_actions"]:result["next_actions"].append(action)
    if route=="/api/commerce/knowledge":result.update(decision="multi_scope" if len(parts)>1 else "private_order",strategy="rules")
    return result
