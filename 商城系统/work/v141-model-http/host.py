"""Use candidate scores only as nominations into the normal v140 public proof."""
import argparse
from contextvars import ContextVar
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import sys
from threading import Lock
from time import monotonic

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
BASE=WORK/"v140-commerce-context"
sys.path.insert(0,str(BASE))
spec=importlib.util.spec_from_file_location("v140_app",BASE/"host.py")
baseline=importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
SITE=baseline.SITE
from candidate_text import load_candidates
from rank_client import RankClient, compact, fingerprint

ACTIVE=ContextVar("shopfaq_public_rank_request",default=None)


def install(trace,client,mode,receipt=None):
    base_finalize=baseline.install(trace)
    if mode=="off":
        return base_finalize
    from catalogue_adjudication import PublicAdjudicator, PRIVATE_SOURCE, physical
    from catalogue_candidate_plan import SECRET
    from catalogue_native_request import NativeArchiveRequest
    from catalogue_question_positions import positions
    from catalogue_browser import COMMAND,ROOT_REQUEST
    from commerce_mixed_authority import SIGNED,transaction
    from product_guidance import norm
    from public_scope_shadow import admitted_public_turns, PRIVATE,ORDER_REFERENCE
    from grounded import choices
    catalogue=load_candidates(SITE)
    lock=Lock()

    def audit(data):
        if receipt is None:
            return
        try:
            with lock,Path(receipt).open("a",encoding="utf-8") as out:
                out.write(compact(data)+"\n")
        except OSError:
            # A diagnostic destination does not change an application outcome.
            pass

    def safe(j,route,payload):
        allowed=admitted_public_turns(j.catalogue,route,payload)
        if not allowed:
            return
        turns,_=allowed
        ms=payload.get("messages",payload.get("history",()))
        def private(t):
            return (any(rx.search(t) for rx in (PRIVATE,ORDER_REFERENCE,SECRET,SIGNED,PRIVATE_SOURCE,baseline.PRIVATE_CONTENT,baseline.INSTANCE))
                    or physical(t) or transaction(t))
        if (any(private(t) for t in turns) or any(private(m["content"]) for m in ms if m["role"]!="user")
                or any(t==baseline.START or t.startswith((COMMAND,"请单独核对这条厂家标称规格：")) or ROOT_REQUEST.fullmatch(t)
                       for t in turns)):
            return
        layout=positions(turns,combine_axes=j.quantity_source,project_pairs=j.frames is not None)
        if not layout or len(layout)>8:
            return
        return dict(turns=turns,layout=layout,route=route,nonce=fingerprint(turns),cache={},queried=set(),owners=defaultdict(set),
                    errored=False,choice_refs={})

    def emit(ctx,event,**fields):
        audit(dict(event=event,route=ctx["route"],turns_sha256=ctx["nonce"],mode=mode,**fields))

    def rank(j,ctx,index,skus,authority):
        cell=ctx["layout"][index]
        target=[len(ctx["turns"])-1,*cell.target]
        # A sibling family can contribute model negatives but never authorize
        # a different SKU for the facts adjudicator.
        family={j.catalogue.products[s].get("family") for s in skus if s in j.catalogue.products}-{None,""}
        possible={sku for sku,r in j.catalogue.products.items() if r.get("family") in family}|set(skus)
        refs=tuple(sorted(r for r,row in catalogue.items() if row["product_id"] in possible))
        if not refs or len(refs)>64 or ctx["errored"]:
            return []
        key=(tuple(target),refs)
        ctx["queried"].add(index)
        if key not in ctx["cache"]:
            request=dict(turns=ctx["turns"],focus=target,candidates=[dict(id=r,text=catalogue[r]["text"]) for r in refs])
            start=monotonic()
            status,scores=client.rank(request)
            emit(ctx,"rank",focus=target,authority=authority,sku_candidates=sorted(skus),candidate_ids=list(refs),
                 status=status,scores=scores,elapsed_ms=round((monotonic()-start)*1000,2))
            ctx["cache"][key]=scores
            if status!="ok":ctx["errored"]=True
        return ctx["cache"][key]

    def unique_focus(ctx,original):
        return [i for i,cell in enumerate(ctx["layout"]) if ctx["turns"][-1][slice(*cell.target)]==original]

    def verified(j,sku,part,refs):
        citations=part.get("citations",[]) if part else []
        if not part or part.get("action")!="answer" or len(citations)!=1:
            return False
        cite=citations[0]
        ref=cite.get("id")
        if ref not in refs or catalogue.get(ref,{}).get("product_id")!=sku:
            return False
        evidence=j.catalogue.evidence(ref,j.catalogue.version)
        row=j.catalogue.docs.get(ref[7:])
        return bool(evidence and row and cite==evidence and evidence.get("source_section")==row["source_section"]
                    and evidence.get("source_record",{}).get("source_sha256")==j.catalogue.catalogue_records[row["id"]].source_sha256)

    previous_proof=PublicAdjudicator.prove
    def prove(j,sku,focus,context,scope_unknown,**kwargs):
        original=previous_proof(j,sku,focus,context,scope_unknown,**kwargs)
        ctx=ACTIVE.get()
        if ctx is None or not sku or scope_unknown or physical(focus) or PRIVATE_SOURCE.search(focus):
            return original
        ix=unique_focus(ctx,kwargs.get("original") or focus)
        if len(ix)!=1:
            return original
        index,=ix
        ctx["owners"][index].add(sku)
        scores=rank(j,ctx,index,{sku},"verified_owner")
        positive={r["id"] for r in scores if r["label"]=="support" and catalogue[r["id"]]["product_id"]==sku}
        # Existing determined actions win. A new answer needs BOTH a support
        # nomination and the unmodified proof over all original scope/rows.
        if mode!="nominate" or original and original.get("citations") or not positive:
            return original
        first=set(kwargs.get("suggestions") or ())
        if positive<=first:
            return original
        proposed=previous_proof(j,sku,focus,context,scope_unknown,**dict(kwargs,suggestions=first|positive))
        accepted=verified(j,sku,proposed,positive)
        emit(ctx,"nomination",focus=[len(ctx["turns"])-1,*ctx["layout"][index].target],sku=sku,ids=sorted(positive),
             verified_new_answer=accepted)
        return proposed if accepted else original
    PublicAdjudicator.prove=prove

    previous_archive=NativeArchiveRequest.answer
    def archive(native,sku,turns,layout,index):
        result=previous_archive(native,sku,turns,layout,index)
        ctx=ACTIVE.get()
        if ctx is None or turns!=ctx["turns"] or layout!=ctx["layout"]:
            return result
        ctx["owners"][index].add(sku)
        scores=rank(native.judge,ctx,index,{sku},"verified_archive_owner")
        if mode=="nominate" and len(layout)==1 and scores:
            rows={(r["subject"],r["measure"],record["publication"],frozenset(r["axes"].items())):r["ref"]
                  for r,record in native.archive.rows.get(sku,())}
            for question,c in choices(native,sku).items():
                ref=rows.get((c.subject,c.measure,c.document,frozenset(c.axes.items())))
                if ref is not None:
                    ctx["choice_refs"][question]=ref
        return result
    NativeArchiveRequest.answer=archive

    prior=PublicAdjudicator.answer
    def answer(j,commerce,route,payload,reply,*,prior=None):
        ctx=safe(j,route,payload)
        if ctx is None:
            return previous_answer(j,commerce,route,payload,reply,prior=prior)
        token=ACTIVE.set(ctx)
        try:
            result=previous_answer(j,commerce,route,payload,reply,prior=prior)
            for i,cell in enumerate(ctx["layout"]):
                if i not in ctx["queried"]:
                    # No actual owner proof is available. Public-text matches
                    # can be scored for evaluation; none become fact authority.
                    skus={sku for text in ctx["turns"] for _,_,ids in j.catalogue._dialogue_mentions(norm(text)) for sku in ids}
                    if skus:rank(j,ctx,i,skus,"shadow_public_mentions")
            if mode=="nominate" and ctx["choice_refs"] and len(ctx["layout"])==1 and len(ctx["owners"][0])==1:
                buttons=result.get("next_actions",[])
                positions_=[i for i,b in enumerate(buttons) if b.get("kind")=="reply" and b.get("text") in ctx["choice_refs"]]
                if len(positions_)>1:
                    scores=rank(j,ctx,0,ctx["owners"][0],"verified_archive_owner")
                    weights={r["id"]:r["score"] for r in scores if r["label"]=="support"}
                    choices_=[buttons[i] for i in positions_]
                    ordered=sorted(choices_,key=lambda b:-weights.get(ctx["choice_refs"][b["text"]],-1.0))
                    if ordered!=choices_:
                        kept=list(buttons)
                        for i,b in zip(positions_,ordered):kept[i]=b
                        result=dict(result,next_actions=kept)
                        emit(ctx,"reordered_existing_choices",ids=[ctx["choice_refs"][b["text"]] for b in ordered])
            return result
        finally:
            ACTIVE.reset(token)
    previous_answer=prior
    PublicAdjudicator.answer=answer

    def finalize(j,commerce,route,payload,result,verified_page_sku):
        released=base_finalize(j,commerce,route,payload,result,verified_page_sku)
        ctx=safe(j,route,payload)
        if ctx:
            parts=released.get("parts") or [released]
            emit(ctx,"released",parts=[dict(action=p.get("action"),refs=[c.get("id") for c in p.get("citations",[])]) for p in parts])
        return released
    return finalize


if __name__=="__main__":
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--model-mode",choices=("off","shadow","nominate"),default="off")
    p.add_argument("--model-rank-url")
    p.add_argument("--model-timeout",type=float,default=3.0)
    p.add_argument("--model-receipt",type=Path)
    args,other=p.parse_known_args()
    if not other or (args.model_mode!="off")!=bool(args.model_rank_url):
        p.error("Choose off without a rank URL, or shadow/nominate with a local rank URL")
    client=RankClient(args.model_rank_url,args.model_timeout) if args.model_rank_url else None
    finalize=install(Path(other[0]),client,args.model_mode,args.model_receipt)
    sys.argv=[str(SITE/"server.py"),*other[1:],"--reviewed-family-variants",str(baseline.baseline.base.base.serve.FAMILY),
              "--native-request-study","source-options"]
    import server
    from web_overlay import enable
    with enable(server,SITE,finalize):
        server.main()
