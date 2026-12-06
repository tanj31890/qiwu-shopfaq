"""Add scoped, opt-in catalogue navigation after the installed v138 adjudicator."""
from contextvars import ContextVar
import importlib.util
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
PRIOR=WORK/"v138-grounded-generalization"
sys.path.insert(0,str(PRIOR))
spec=importlib.util.spec_from_file_location("v138_app",PRIOR/"host.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
SITE=base.base.serve.SITE
OWNERS=ContextVar("catalogue_browse_verified_owners",default=None)


def install(trace):
    base.install(trace)
    from catalogue_adjudication import PUBLIC_TOPICS, PRIVATE_SOURCE, PublicAdjudicator, physical
    from catalogue_candidate_plan import SECRET
    from catalogue_browser import COMMAND, ROOT_REQUEST, SIGNED_ACTION, ManufacturerBrowser
    from catalogue_question_positions import positions
    from commerce_mixed_authority import SIGNED,transaction
    from grounded import FORBIDDEN, INCOMPATIBLE
    from public_scope_shadow import PRIVATE, ORDER_REFERENCE, admitted_public_turns
    from product_guidance import norm

    original_init=PublicAdjudicator.__init__
    def init(j,*args,**kwargs):
        original_init(j,*args,**kwargs)
        j.manufacturer_browser=ManufacturerBrowser(j.catalogue,SITE)
    PublicAdjudicator.__init__=init
    previous_owner=PublicAdjudicator.owner
    def owner(j,ask,history,ledger,parallel):
        result=previous_owner(j,ask,history,ledger,parallel)
        bucket=OWNERS.get()
        if (bucket is not None and ask and not ledger.report_pending and not parallel.names
                and len(ledger.objects)<=1 and result[0] in j.manufacturer_browser.by_sku):
            bucket.setdefault(ask,set()).add(result[0])
        return result
    PublicAdjudicator.owner=owner

    previous_proof=PublicAdjudicator.prove
    def prove(j,sku,focus,context,scope_unknown,**kwargs):
        bucket=OWNERS.get()
        if (bucket is not None and sku in j.manufacturer_browser.by_sku and not scope_unknown
                and not kwargs.get("predicate") and kwargs.get("original")):
            bucket.setdefault(kwargs["original"],set()).add(sku)
        return previous_proof(j,sku,focus,context,scope_unknown,**kwargs)
    PublicAdjudicator.prove=prove
    ordinary=PublicAdjudicator.answer

    def disallowed(text):
        return any(rx.search(text) for rx in (PRIVATE,ORDER_REFERENCE,SECRET,SIGNED,PRIVATE_SOURCE,FORBIDDEN,INCOMPATIBLE)) or physical(text) or transaction(text)

    def render(commerce,route,part,buttons=()):
        reply=commerce._public_catalogue_response(dict(parts=[part],facts={}))
        if route=="/api/commerce/knowledge":
            reply.update(decision="public_specification",strategy="rules")
        reply["next_actions"].extend(buttons)
        return reply

    def answer(j,commerce,route,payload,reply,*,prior=None):
        admitted=admitted_public_turns(j.catalogue,route,payload)
        if not admitted and route in ("/api/chat","/api/commerce/knowledge"):
            # Count the original <=9 buyer messages using the unchanged
            # public admission rule. Up to three trailing button clicks add
            # no buyer-authored conditions. The final signature below binds
            # the complete raw history including every intermediate click.
            history=payload.get("messages",[]) if route=="/api/chat" else [
                *payload.get("history",[]),dict(role="user",content=payload.get("question",""))]
            users=[m["content"] for m in history if m["role"]=="user"]
            offset=len(users)
            while offset and SIGNED_ACTION.fullmatch(users[offset-1]):
                offset-=1
            if 1<=offset<=9 and 1<=len(users)-offset<=3 and len(users)>9:
                clean=[dict(role="user",content=t) for t in users[:offset]]
                projected=(dict(payload,messages=clean) if route=="/api/chat" else
                           dict(payload,history=clean[:-1],question=clean[-1]["content"]))
                gate=admitted_public_turns(j.catalogue,route,projected)
                if gate:
                    admitted=users,gate[1]
        if not admitted:
            return ordinary(j,commerce,route,payload,reply,prior=prior)
        turns,selected=admitted
        browser=j.manufacturer_browser
        msgs=payload.get("messages",payload.get("history",[]))
        actual=[t for t in turns if not t.startswith(COMMAND+"〔")]
        # Only public customer text can issue a command. Untrusted assistant
        # dialogue cannot create, rebind or extend a ticket.
        safe=(not any(disallowed(t) for t in actual if not ROOT_REQUEST.fullmatch(t))
              and not any(any(rx.search(m["content"]) for rx in (PRIVATE,ORDER_REFERENCE,SECRET,SIGNED))
                          for m in msgs if m["role"]!="user"))
        requested=ROOT_REQUEST.fullmatch(turns[-1])
        token=turns[-1].startswith(COMMAND)
        if requested or token:
            closed=lambda:render(commerce,route,j.catalogue._reply("uncovered","当前选择未能验证。请重新打开该商品的厂商资料目录。"))
            if not safe:
                return closed()
            if requested:
                skus=browser.names.get(norm(requested[1]),set())
                if len(skus)!=1:
                    return closed()
                sku,=skus
                # A standalone browse query is a fresh, explicit selection of
                # a registered unique product. It never silently switches an
                # earlier conversation from another product.
                if any(ids!={sku} for t in actual[:-1] for _,_,ids in j.catalogue._dialogue_mentions(norm(t))):
                    return closed()
                stage,field,anchor="browse","",[len(turns),0,0,0]
            else:
                picked=browser.decision(route,turns)
                if not picked:
                    return closed()
                sku,stage,field,anchor=picked
            if selected not in (None,sku):
                return closed()
            allowed=browser.applicable(sku,turns,anchor)
            if not allowed:
                return closed()
            if stage=="read":
                if field not in allowed:
                    return closed()
                try:
                    part=browser.read(allowed[field])
                except OSError:
                    part=None
                return render(commerce,route,part) if part else closed()
            history_used=len(payload.get("history",())) if route=="/api/commerce/knowledge" else 0
            if history_used>6:
                name=j.catalogue.products[sku]["name"]
                return render(commerce,route,j.catalogue._reply("clarify",
                    f"当前知识接口已达到连续选择的历史长度上限。请在新咨询中输入：请浏览「{name}」的厂商资料目录。",sku))
            message,buttons=browser.list_rows(route,turns,sku,stage,field,anchor,allowed,flat=history_used>4)
            return render(commerce,route,j.catalogue._reply("clarify",message,sku),buttons) if buttons else closed()
        owners={}
        ctx=OWNERS.set(owners)
        try:
            result=ordinary(j,commerce,route,payload,reply,prior=prior)
        finally:
            OWNERS.reset(ctx)
        if not owners or not safe or route=="/api/commerce/knowledge" and len(payload.get("history",()))>4:
            return result
        parts=result.get("parts") or [result]
        layout=positions(turns,combine_axes=j.quantity_source,project_pairs=j.frames is not None)
        if len(layout)!=len(parts) or any(p.get("topic") not in PUBLIC_TOPICS for p in parts):
            return result
        additions=[]
        issued=set()
        for i,(cell,part) in enumerate(zip(layout,parts)):
            if part.get("citations") or part.get("action") not in ("clarify","uncovered") or part.get("facts",{}).get("source_options"):
                continue
            a,b=cell.target
            local=owners.get(turns[-1][a:b],set())
            if len(local)!=1:
                continue
            sku,=local
            if selected not in (None,sku) or part.get("facts",{}).get("public_product_id") not in (None,sku):
                continue
            anchor=[len(turns),a,b,i+1]
            available=browser.applicable(sku,turns,anchor)
            signature=(sku,tuple(sorted(available)))
            if available and signature not in issued:
                additions.append(browser.browse_action(route,turns,sku,anchor))
                issued.add(signature)
        if additions:
            return dict(result,next_actions=[*result.get("next_actions",()),*additions])
        return result
    PublicAdjudicator.answer=answer


if __name__=="__main__":
    install(Path(sys.argv[1]))
    sys.argv=[str(SITE/"server.py"),*sys.argv[2:],"--reviewed-family-variants",str(base.base.serve.FAMILY),
              "--native-request-study","source-options"]
    runpy.run_path(str(SITE/"server.py"),run_name="__main__")
