"""Run the v142 state verifier with scoped public and order fulfillment questions."""
import argparse
import importlib.util
from pathlib import Path
import sys
from threading import Lock

HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent/"v142-state-http"
sys.path.insert(0,str(PRIOR))
spec=importlib.util.spec_from_file_location("prior_state_app",PRIOR/"host.py")
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
SITE=old.SITE
sys.path.insert(0,str(SITE))
from state_wire import StateClient


def install(trace,mode,client,receipt):
    import ground_state
    import mixed_delivery
    import registry_basis
    from storage_fields import Verifier
    registry_basis.install()
    def public_state(request):
        turns=request["turns"]
        if any(mixed_delivery.private_contents(m[0],turns[:i])
               for i,t in enumerate(turns) for m in mixed_delivery.SENTENCE.finditer(t)):
            return "private_scope",None
        return client(request)
    previous=ground_state.Verifier
    try:
        ground_state.Verifier=Verifier
        finalize=old.install(trace,mode,public_state if client else None,receipt)
    finally:
        ground_state.Verifier=previous
    lock=Lock()

    def joined(j,commerce,route,payload,reply,verified_page_sku):
        ordinary=finalize(j,commerce,route,payload,reply,verified_page_sku)
        if not hasattr(j,"verified_state_reader"):
            with lock:
                if not hasattr(j,"verified_state_reader"):j.verified_state_reader=Verifier(j)
        reader=j.verified_state_reader
        reader.site=SITE
        return mixed_delivery.answer(reader,commerce,route,payload,ordinary,verified_page_sku,client,mode)
    return joined


if __name__=="__main__":
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument("--state-mode",choices=("off","shadow","verified"),default="verified")
    p.add_argument("--state-provider",choices=("catalogue","loopback"))
    p.add_argument("--state-url")
    p.add_argument("--state-timeout",type=float,default=3)
    p.add_argument("--state-receipt",type=Path)
    args,left=p.parse_known_args()
    provider=args.state_provider or ("catalogue" if args.state_mode!="off" else None)
    if not left or bool(provider)!=(args.state_mode!="off") or bool(args.state_url)!=(provider=="loopback"):
        p.error("Select a local state provider for shadow or verified mode")
    client=StateClient(args.state_url,args.state_timeout) if args.state_url else None
    activate=install(Path(left[0]),args.state_mode,client,args.state_receipt)
    sys.argv=[str(SITE/"server.py"),*left[1:],"--reviewed-family-variants",str(old.baseline.baseline.base.base.serve.FAMILY),
              "--native-request-study","source-options"]
    import server
    from web_overlay import enable
    with enable(server,SITE,activate):server.main()
