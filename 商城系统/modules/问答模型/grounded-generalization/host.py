"""Integrate source-backed decisions and clarification into the ordinary public adjudicator."""
from contextvars import ContextVar
from pathlib import Path
import importlib.util
import runpy
import sys

ROOT=Path(__file__).resolve().parent
PREVIOUS=ROOT.parent/"v136-dialogue-state"
sys.path.insert(0,str(PREVIOUS))
spec=importlib.util.spec_from_file_location("previous_state_host",PREVIOUS/"host.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
PROPOSALS=ContextVar("public_source_options",default=None)
LEAD="请单独核对这条厂家标称规格："


def strip_reply(route,payload):
    raw=payload["messages"] if route=="/api/chat" else [*payload.get("history",[]),dict(role="user",content=payload["question"])]
    users=[m for m in raw if m["role"]=="user"][:-1]
    if not users:
        return
    if route=="/api/chat":
        return dict(messages=users)
    return dict(history=users[:-1],question=users[-1]["content"])


def install(trace):
    base.install(trace)
    from catalogue_adjudication import PublicAdjudicator
    from catalogue_candidate_plan import SECRET
    from catalogue_document_integrity import final_document_check
    from catalogue_native_request import NativeArchiveRequest
    from public_scope_shadow import PRIVATE, ORDER_REFERENCE, admitted_public_turns
    from source_guard import check
    from grounded import UNSET, confirmed, direct, offer, spans
    existing=NativeArchiveRequest.answer
    def extend(native,sku,turns,layout,index):
        result=existing(native,sku,turns,layout,index)
        if (result and result.get("citations") or len(layout)!=1 or index!=0
                or not turns[-1].rstrip().endswith(("?","？")) or any(x in turns[-1][:-1] for x in "?？")
                or any("?" in t or "？" in t for t in turns[:-1])):
            return result
        cell=layout[0]
        if (cell.predicate!=cell.target or not cell.host[0]<=cell.target[0]<cell.target[1]<=cell.host[1]):
            return result
        # The question planner can keep a leading premise inside the host and
        # place the interrogative predicate inside it. We inspect all original
        # turns, including this premise, and never import a sibling predicate.
        hits=spans(native,sku,turns)
        proposal=direct(native,sku,turns,hits,layout[0].target)
        if proposal:
            return proposal
        bucket=PROPOSALS.get()
        if bucket is not None and (items:=offer(native,sku,turns,hits)):
            bucket.append((tuple(turns),sku,items))
        return result
    NativeArchiveRequest.answer=extend
    old=PublicAdjudicator.answer

    def observed(judge,commerce,route,payload,reply,prior):
        bucket=[]
        context=PROPOSALS.set(bucket)
        try:
            response=old(judge,commerce,route,payload,reply,prior=prior)
        finally:
            PROPOSALS.reset(context)
        return response,bucket

    def rendered(commerce,route,part):
        result=commerce._public_catalogue_response(dict(facts={},parts=[part]))
        if route=="/api/commerce/knowledge":
            result.update(decision="public_specification",strategy="rules")
        return result

    def answer(judge,commerce,route,payload,reply,*,prior=None):
        raw=payload.get("messages",payload.get("history",[]))
        admitted=admitted_public_turns(judge.catalogue,route,payload)
        if (not admitted or not getattr(judge,"native_study",None) or
                any(any(rx.search(m["content"]) for rx in (PRIVATE,ORDER_REFERENCE,SECRET)) for m in raw if m["role"]!="user")):
            return old(judge,commerce,route,payload,reply,prior=prior)
        turns,selected=admitted
        if turns[-1].startswith(LEAD):
            deny=judge.catalogue._reply("uncovered","请从当前商品的原厂规格选项中选择完整的一项。")
            original=strip_reply(route,payload)
            if original:
                # The prior user request must reach the ordinary verified-owner
                # branch again. Assistant messages, forged choices and row ids
                # never create a selection, even after a process restart.
                original_reply=dict(parts=[judge.catalogue._reply("uncovered","需要核对原厂规格。")],facts={})
                prev,bucket=observed(judge,commerce,route,original,original_reply,None)
                if not any(p.get("citations") for p in prev.get("parts") or [prev]):
                    for prior_turns,sku,items in bucket:
                        if prior_turns!=tuple(turns[:-1]) or selected not in (None,sku):
                            continue
                        if choice:=items.get(turns[-1]):
                            result=confirmed(judge.native_study,sku,turns,choice)
                            if result:
                                value=rendered(commerce,route,result)
                                return check(judge,commerce,route,payload,final_document_check(judge,commerce,route,payload,value))
            return rendered(commerce,route,deny)
        response,bucket=observed(judge,commerce,route,payload,reply,prior)
        parts=response.get("parts") or [response]
        if len(parts)!=1 or parts[0].get("citations"):
            return response
        for prior_turns,sku,items in bucket:
            if prior_turns!=tuple(turns) or selected not in (None,sku):
                continue
            user_uncertain=any(UNSET.search(t) for t in turns)
            message=("请确认要核对哪条厂家规格。" if user_uncertain else
                     parts[0].get("text","当前资料还未核实原问题中的全部条件。")+" 若要单独查询厂家的标称规格，可选一条完整问句。")
            action="clarify" if user_uncertain else parts[0].get("action","uncovered")
            part=dict(parts[0],action=action,text=message,facts=dict(parts[0].get("facts",{})))
            part["facts"]["source_options"]={"user_selection_required":True,"questions":list(items),
                                            "scope":"new_explicit_manufacturer_specification"}
            if "span" in parts[0]:
                part["span"]=parts[0]["span"]
            result=rendered(commerce,route,part)
            # The installed workbench already handles kind=reply as a normal
            # customer message. No new frontend or untrusted selection API.
            result["next_actions"].extend(dict(kind="reply",label=" · ".join(s for _,s in c.components),text=q)
                                          for q,c in items.items())
            if "public_question_plan" in response:
                result["public_question_plan"]=response["public_question_plan"]
            return result
        return response
    PublicAdjudicator.answer=answer


if __name__=="__main__":
    install(Path(sys.argv[1]))
    sys.argv=[str(base.serve.SITE/"server.py"),*sys.argv[2:],"--reviewed-family-variants",str(base.serve.FAMILY),
              "--native-request-study","source-options"]
    runpy.run_path(str(base.serve.SITE/"server.py"),run_name="__main__")
