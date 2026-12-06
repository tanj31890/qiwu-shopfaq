"""Apply the condition event only to owner resolution. Full source proof uses the original dialogue."""
from pathlib import Path
import runpy
import sys

ROOT=Path(__file__).resolve().parent
WORK=ROOT.parent
BASE=WORK/"v135-grounded-repair"
sys.path.insert(0,str(BASE))
import serve


def install(trace):
    serve.install(trace)
    from catalogue_adjudication import PublicAdjudicator
    from catalogue_native_request import NativeArchiveRequest
    from condition_state import correction
    from dataclasses import asdict
    from product_guidance import norm
    owner=PublicAdjudicator.owner
    def keep_product(judge, ask, history, ledger, parallel):
        result=owner(judge,ask,history,ledger,parallel)
        native=getattr(judge,"native_study",None)
        if result[0] or native is None or ledger.objects or ledger.report_pending or parallel.names:
            return result
        # Scope is never inferred from a catalogue candidate or a model. The same
        # ordinary owner verifier must succeed on the identity-only view.
        skus={sku for t in [*history,ask] for _,_,group in judge.catalogue._dialogue_mentions(norm(t)) for sku in group}
        if len(skus)!=1:
            return result
        sku,=skus
        if sku not in native.by_product:
            return result
        change=correction(native,sku,history)
        if not change:
            return result
        marker,_=change
        verified=owner(judge,ask,[t for i,t in enumerate(history) if i!=marker],ledger,parallel)
        return verified if verified[0]==sku else result
    PublicAdjudicator.owner=keep_product
    previous=NativeArchiveRequest.answer
    def audit(reader,sku,turns,layout,index):
        result=previous(reader,sku,turns,layout,index)
        if result and result.get("action")=="answer" and result.get("facts",{}).get("native_archive"):
            change=correction(reader,sku,turns[:-1])
            if change:
                result["facts"]["condition_events"]=[asdict(x) for x in change[1]]
        return result
    NativeArchiveRequest.answer=audit

if __name__=="__main__":
    install(Path(sys.argv[1]))
    sys.argv=[str(serve.SITE/"server.py"),*sys.argv[2:],"--reviewed-family-variants",str(serve.FAMILY),
              "--native-request-study","source-options"]
    runpy.run_path(str(serve.SITE/"server.py"),run_name="__main__")
