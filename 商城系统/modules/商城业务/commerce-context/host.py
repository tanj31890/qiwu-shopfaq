"""An explicit fresh public product picker for unresolved manufacturer enquiries."""
from pathlib import Path
import importlib.util
import re
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
PRIOR=WORK/"v139-catalogue-selection"
sys.path.insert(0,str(PRIOR))
spec=importlib.util.spec_from_file_location("v139_app",PRIOR/"host.py")
baseline=importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
SITE=baseline.SITE
START="请选择要查厂商资料的商品。"
NEW="new_public_inquiry"
LABEL="另开厂商资料，选择商品"
PUBLISHED=re.compile(r"原厂|官方|官网|品牌资料|厂家|厂商|制造商|手册|说明书|规格|标称|公开资料|产品页|商品页|网页|技术表|产品说明|原件|配置表")
INSTANCE=re.compile(r"我(?:自己的|手上|手头|收到|买到|眼前)|这(?:个|件|款|把|台|只)实物|实测|损坏|坏了|破损|破了|断裂|裂开|故障|摔过|改装|私自|洗坏|寄来|实收|到货|我的订单|包裹|到哪了|拆修|现场")
PRIVATE_CONTENT=re.compile(r"订单|签收|退款|退货|快递|物流|发货|售后|会员|地址|手机号|付款|支付|收件|打款|成交价|库存|现价|多少钱")
MODELS=re.compile(r"(?:两|二|三|几|多|好几|这几|那几)(?:个|种)?(?:款(?:式)?|型号|版本|机型)")
UNDECIDED=re.compile(r"都(?:看|考虑|了解|想过)|均(?:看|考虑)|还(?:在|没)(?:看|考虑|决定|定|选)|待定|未定|未选|未确定|未决定|没.{0,3}(?:确定|选好|决定|定下)|没想好|拿不准|尚未|还在犹豫|没选|不确定")
PRODUCT_WORD=re.compile(r"商品|产品|型号|哪款|款式|机型|版本|机器")
COMPARE=re.compile(r"分别|各自|各是多少|各有多|每(?:一)?款|各款|逐款|有什么区别|有何区别|差多少|相差|哪款更|哪个更|比较一下|对比一下|对比.{0,10}(?:结果|参数|规格)|两款.{0,5}各")
SELECT=re.compile(r"(?:我(?:现在|最后|已经|最终|这次)?(?:就|只)?(?:选定|选中|选择|确定|确认|改选|选的是|选了|选)|(?:型号|目标产品)(?:最终|已经)?(?:确认|定为)|就选|只查|只问|最终选|最后选)(?:的型号|的是|了|是|为|的)?\s*$")
CLAUSE=re.compile(r"[^，,。；;！？?!\n]+")


def install(trace):
    baseline.install(trace)
    from catalogue_adjudication import PUBLIC_TOPICS, PublicAdjudicator, physical
    from catalogue_candidate_plan import SECRET
    from catalogue_question_positions import positions
    from catalogue_browser import COMMAND, ROOT_REQUEST
    from commerce_mixed_authority import SIGNED, transaction
    from public_scope_shadow import PRIVATE,ORDER_REFERENCE,admitted_public_turns
    from product_guidance import norm
    from inquiry_parts import active_customer_text
    previous=PublicAdjudicator.answer

    def public_context(j,turns):
        browser=j.manufacturer_browser
        for text in turns:
            normalized=norm(text)
            if any(sku in browser.by_sku for _,_,ids in j.catalogue._dialogue_mentions(normalized) for sku in ids):
                return True
            for rows in browser.by_sku.values():
                product=next(iter(rows.values()))
                # Brands only open a chooser. They never fill product ownership.
                brand=product.row["product_name"].split()[0]
                if len(brand)>=3 and re.search(r"(?<![a-z0-9])"+re.escape(norm(brand))+r"(?![a-z0-9])",normalized):
                    return True
        return False

    def eligible(j,turns,parts):
        if (not 1<=len(turns)<=9 or any(len(t)>1200 for t in turns)
                or any(SECRET.search(t) or SIGNED.search(t) or ORDER_REFERENCE.search(t) for t in turns)):
            return False
        layout=positions(turns,combine_axes=j.quantity_source,project_pairs=j.frames is not None)
        published_before=any(PUBLISHED.search(t) for t in turns[:-1] if not PRIVATE_CONTENT.search(t))
        has_item=public_context(j,turns)
        if not layout:
            return False
        for i,cell in enumerate(layout):
            # Inspect the raw host so a preceding actual-item clause cannot be
            # lost when the planner extracts a short interrogative predicate.
            current=active_customer_text(turns[-1][slice(*cell.host)]).strip()
            nominal=bool(PUBLISHED.search(current))
            if not current or any(rx.search(current) for rx in (PRIVATE_CONTENT,INSTANCE,PRIVATE)) or physical(current) and not nominal or transaction(current):
                continue
            if len(parts)==len(layout):
                part=parts[i]
                if (part.get("citations") or part.get("facts",{}).get("source_options")
                        or part.get("action") not in ("clarify","uncovered")
                        or part.get("topic") not in PUBLIC_TOPICS and not (nominal and has_item)):
                    continue
            elif not any(p.get("action") in ("clarify","uncovered") for p in parts):
                continue
            if nominal:
                return True
            # When a prior private or physical situation establishes the
            # referent, an implicit follow-up cannot acquire a document scope.
            if not has_item or any(INSTANCE.search(t) or PRIVATE_CONTENT.search(t) or physical(t) for t in turns[:-1]):
                continue
            # Ambiguous catalogue aliases qualify only as candidates in a new
            # user-controlled menu, even when an earlier item was replaced.
            if published_before or "？" in turns[-1] or "?" in turns[-1]:
                return True
        return False

    def answer(j,commerce,route,payload,reply,*,prior=None):
        if route not in ("/api/chat","/api/commerce/knowledge"):
            return previous(j,commerce,route,payload,reply,prior=prior)
        history=payload.get("messages",[]) if route=="/api/chat" else [
            *payload.get("history",[]),dict(role="user",content=payload.get("question",""))]
        turns=[m["content"] for m in history if m["role"]=="user"]
        if not turns:
            return previous(j,commerce,route,payload,reply,prior=prior)
        if turns[-1]==START:
            # The page starts a genuinely new inquiry: only one user message,
            # no inherited SKU, order, page selection or non-user instruction.
            gate=admitted_public_turns(j.catalogue,route,payload)
            ctx=payload.get("context",{})
            fresh=(len(history)==1 and gate and gate[1] is None and
                   not any(v for k,v in ctx.items() if k!="as_of") and not payload.get("variant"))
            buttons=[]
            if fresh:
                browser=j.manufacturer_browser
                for sku in sorted(browser.by_sku,key=lambda k:j.catalogue.products[k]["name"].casefold()):
                    name=j.catalogue.products[sku]["name"]
                    if browser.names.get(norm(name))=={sku}:
                        buttons.append(dict(kind="reply",label=name,text=f"请浏览「{name}」的厂商资料目录。"))
            message=("请选择要查的完整商品型号。" if buttons else "请在一条新的公开咨询中打开商品选择。")
            part=j.catalogue._reply("clarify",message)
            if buttons:
                part["facts"]["manufacturer_product_picker"]=True
            result=commerce._public_catalogue_response(dict(parts=[part],facts={}))
            result["next_actions"].extend(buttons)
            if route=="/api/commerce/knowledge":
                result.update(decision="public_specification",strategy="rules")
            return result
        return previous(j,commerce,route,payload,reply,prior=prior)
    PublicAdjudicator.answer=answer

    def unresolved_owner(j,turns):
        if COMPARE.search(turns[-1]):
            return False
        seen=False
        for text in turns:
            for clause in CLAUSE.findall(active_customer_text(text)):
                normal=norm(clause)
                mentions=j.catalogue._dialogue_mentions(normal)
                choices={k for _,_,ids in mentions for k in ids if k in j.manufacturer_browser.by_sku}
                if ((MODELS.search(clause) and (UNDECIDED.search(clause) or "都" in clause or "均" in clause))
                        or PRODUCT_WORD.search(clause) and UNDECIDED.search(clause)
                        or len(choices)>1 and ("还是" in clause or "或者" in clause or "或" in clause)):
                    seen=True
                    continue
                # A complete, unique latest buyer selection ends uncertainty.
                # A short family alias can name one SKU and contain a sibling
                # designation. Require the registered complete display name.
                for sku in choices:
                    name=norm(j.catalogue.products[sku]["name"])
                    at=normal.find(name)
                    if at>=0 and SELECT.search(normal[:at]) and len(choices)==1:
                        seen=False
        return seen and public_context(j,turns)

    def finalize(j,commerce,route,payload,result,verified_page_sku):
        if route not in ("/api/chat","/api/commerce/knowledge"):
            return result
        history=payload.get("messages",[]) if route=="/api/chat" else [
            *payload.get("history",[]),dict(role="user",content=payload.get("question",""))]
        turns=[m["content"] for m in history if m["role"]=="user"]
        if (not turns or turns[-1]==START or turns[-1].startswith((COMMAND,"请单独核对这条厂家标称规格：")) or ROOT_REQUEST.fullmatch(turns[-1])
                or any(SECRET.search(m["content"]) or SIGNED.search(m["content"]) or ORDER_REFERENCE.search(m["content"]) for m in history)
                or not 1<=len(turns)<=9):
            return result
        parts=result.get("parts") or [result]
        if (verified_page_sku is None and len(parts)==1 and parts[0].get("action")=="answer"
                and any(c.get("id","").startswith("PUBLIC/") for c in parts[0].get("citations",()))
                and not PRIVATE_CONTENT.search(turns[-1]) and not INSTANCE.search(turns[-1])
                and len(positions(turns,combine_axes=j.quantity_source,project_pairs=j.frames is not None))==1 and unresolved_owner(j,turns)):
            part=j.catalogue._reply("clarify","你提到了多个候选型号。请选择要核对的完整型号，再查看对应的厂商资料。",missing=["product_id"])
            result=commerce._public_catalogue_response(dict(parts=[part],facts={}))
            if route=="/api/commerce/knowledge":
                result.update(decision="clarify_product",strategy="rules")
            result["next_actions"]=[dict(kind=NEW,label=LABEL,text=START)]
            return result
        if any(a.get("text","").startswith((COMMAND,"请单独核对这条厂家标称规格：")) for a in result.get("next_actions",())):
            return result
        if eligible(j,turns,parts):
            # Constant public action contains no identifiers, extracts, private
            # history, order information or inferred model from this inquiry.
            return dict(result,next_actions=[*result.get("next_actions",()),dict(kind=NEW,label=LABEL,text=START)])
        return result
    return finalize


if __name__=="__main__":
    finalize=install(Path(sys.argv[1]))
    sys.argv=[str(SITE/"server.py"),*sys.argv[2:],"--reviewed-family-variants",str(baseline.base.base.serve.FAMILY),
              "--native-request-study","source-options"]
    import server
    from web_overlay import enable
    with enable(server,SITE,finalize):
        server.main()
