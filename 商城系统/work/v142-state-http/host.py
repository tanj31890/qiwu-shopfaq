"""Optional state proposal at the existing anonymous v140 HTTP finalizer."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
from threading import Lock

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
BASE=WORK/"v140-commerce-context"
sys.path[:0]=[str(BASE),str(WORK/"v141-model-http")]
spec=importlib.util.spec_from_file_location("commerce_state_parent",BASE/"host.py")
baseline=importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
SITE=baseline.SITE
from candidate_text import load_candidates
from rank_client import fingerprint
from state_wire import StateClient


def install(trace,mode,client,receipt):
    original=baseline.install(trace)
    if mode=="off":return original
    from catalogue_adjudication import physical,PRIVATE_SOURCE
    from catalogue_browser import COMMAND,ROOT_REQUEST
    from catalogue_candidate_plan import SECRET
    from catalogue_question_positions import positions
    from commerce_mixed_authority import SIGNED,transaction
    from public_scope_shadow import PRIVATE,ORDER_REFERENCE,admitted_public_turns
    from ground_state import Verifier,UNRESOLVED
    cards=load_candidates(SITE)
    lock=Lock()

    def record(row):
        if receipt:
            with lock,receipt.open("a",encoding="utf8") as f:f.write(json.dumps(row,ensure_ascii=False)+"\n")

    def finalize(j,commerce,route,payload,reply,verified_page_sku):
        ordinary=original(j,commerce,route,payload,reply,verified_page_sku)
        if verified_page_sku or route not in ("/api/chat","/api/commerce/knowledge"):return ordinary
        allowed=admitted_public_turns(j.catalogue,route,payload)
        if not allowed or allowed[1] is not None:return ordinary
        turns=allowed[0]
        history=payload.get("messages",payload.get("history",[]))
        if any(m["role"]!="user" and any(rx.search(m["content"]) for rx in (SECRET,SIGNED,PRIVATE,ORDER_REFERENCE)) for m in history):
            return ordinary
        if any(t==baseline.START or t.startswith((COMMAND,"请单独核对这条厂家标称规格：")) or ROOT_REQUEST.fullmatch(t)
               or physical(t) or transaction(t)
               or any(rx.search(t) for rx in (SECRET,SIGNED,PRIVATE,ORDER_REFERENCE,PRIVATE_SOURCE,baseline.INSTANCE,baseline.PRIVATE_CONTENT,UNRESOLVED))
               for t in turns):
            return ordinary
        layout=positions(turns,combine_axes=j.quantity_source,project_pairs=j.frames is not None)
        parts=ordinary.get("parts") or [ordinary]
        if not 1<=len(layout)==len(parts)<=5:return ordinary
        if not hasattr(j,"verified_state_reader"):
            with lock:
                if not hasattr(j,"verified_state_reader"):j.verified_state_reader=Verifier(j)
        ver=j.verified_state_reader
        updated=list(parts)
        for i,(cell,part) in enumerate(zip(layout,parts)):
            if part.get("action") not in ("clarify","uncovered") or part.get("citations") or part.get("order") or part.get("handoff"):
                continue
            if part.get("topic") not in ("public_specification","product","specs","specification","general","unknown"):continue
            active=ver.owners(turns,layout,i)
            if not active and not client:continue
            mentioned={s for text in turns for _,ids in ver.hits(text) for s in ids}
            owners={s for s,_ in active} or mentioned
            if not owners:continue
            focus=[len(turns)-1,*cell.target]
            families={j.catalogue.products[s].get("family") for s in owners if s in j.catalogue.products}-{None,""}
            same_family={s for s,p in j.catalogue.products.items() if p.get("family") in families}|owners
            refs=sorted(r for r,c in cards.items() if c["product_id"] in same_family and c["kind"]=="field_contract")
            if not 1<=len(refs)<=64:continue
            request=dict(turns=turns,focus=focus,candidates=[dict(id=r,sku=cards[r]["product_id"],text=cards[r]["text"]) for r in refs])
            if client:
                status,state=client(request)
            else:
                sku,owner=active[-1]
                field=ver.carried(turns,layout,i) or focus
                options=ver.options(turns,layout,i,owner,field)
                state=None
                if len(options)==1:
                    entry,conditions=options[0]
                    state=dict(scope="public",sku=sku,candidate_id="PUBLIC/"+entry.ref,owner=owner,field=field,conditions=conditions)
                status="proposed" if state else "abstain"
            accept=False
            if state is not None:
                checked=ver.options(turns,layout,i,state["owner"],state["field"])
                if len(checked)==1:
                    e,conditions=checked[0]
                    match=(state["sku"]==e.sku and state["candidate_id"]=="PUBLIC/"+e.ref and state["conditions"]==conditions)
                    src=ver.browser.read(e) if match else None
                    if src:
                        src["text"]=src["text"].removeprefix("所选厂商原件条目。")
                        src["facts"].pop("selected_manufacturer_entry",None)
                        src["facts"]["verified_dialogue_state"]=dict(state,version=j.catalogue.version)
                        accept=True
                        if mode=="verified":updated[i]=src
            record(dict(route=route,turns_sha256=fingerprint(turns),focus=focus,mode=mode,provider="loopback" if client else "catalogue",
                        status=status,state=state,verified=accept,applied=accept and mode=="verified"))
        if all(x is y for x,y in zip(parts,updated)):return ordinary
        ans=commerce._public_catalogue_response(dict(parts=updated,facts={}))
        if any(x is y and x.get("action") in ("clarify","uncovered") for x,y in zip(parts,updated)):
            for action in ordinary.get("next_actions",[]):
                if action not in ans["next_actions"]:ans["next_actions"].append(action)
        if route=="/api/commerce/knowledge":
            ans.update(decision="public_specification",strategy="rules")
        return original(j,commerce,route,payload,ans,verified_page_sku)
    return finalize


if __name__=="__main__":
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--state-mode",choices=("off","shadow","verified"),default="off")
    p.add_argument("--state-provider",choices=("catalogue","loopback"))
    p.add_argument("--state-url")
    p.add_argument("--state-timeout",type=float,default=3)
    p.add_argument("--state-receipt",type=Path)
    args,left=p.parse_known_args()
    if (not left or bool(args.state_provider)!=(args.state_mode!="off") or bool(args.state_url)!=(args.state_provider=="loopback")):
        p.error("Select an explicit catalogue or loopback provider in shadow/verified mode")
    client=StateClient(args.state_url,args.state_timeout) if args.state_url else None
    finalize=install(Path(left[0]),args.state_mode,client,args.state_receipt)
    sys.argv=[str(SITE/"server.py"),*left[1:],"--reviewed-family-variants",str(baseline.baseline.base.base.serve.FAMILY),
              "--native-request-study","source-options"]
    import server
    from web_overlay import enable
    with enable(server,SITE,finalize):server.main()
