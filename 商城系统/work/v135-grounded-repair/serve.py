"""Load the scoped verifier into the public HTTP server with a fall-through to its ordinary reply."""
from copy import copy
from hashlib import sha256
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
SITE=WORK/"v133-astra-compiled-source-runtime/shopfaq"
FAMILY=WORK/"v133-astra-conditional-clarification/identity-contract.json"


def install(trace):
    if sha256(FAMILY.read_bytes()).hexdigest()!="50e627b492cac0fe42e875a9c8cd5b1f3d522bf518bfdb15eff3e9436d90e2fe":
        raise ValueError("Unrecognized family selection contract")
    sys.path[:0]=[str(SITE),str(WORK/"v134-external-acceptance"),str(WORK/"v134-verified-scope")]
    import bridge
    import http_adapter
    from catalogue_adjudication import PublicAdjudicator
    from catalogue_native_request import NativeArchiveRequest
    from scope import grounded_answer
    from source_guard import check
    http_adapter.install(SITE)
    bridge.install(trace)
    previous=NativeArchiveRequest.answer
    def extended(native,sku,turns,layout,index):
        result=previous(native,sku,turns,layout,index)
        if result:
            return result
        return grounded_answer(native,sku,turns,layout,index)
    NativeArchiveRequest.answer=extended
    http_adapter.install_verified_renderer()
    ordinary=PublicAdjudicator.answer
    def choose(judge,commerce,route,payload,reply,*,prior=None):
        baseline=copy(judge)
        baseline.native_study=None
        baseline.family_bindings=None
        old=ordinary(baseline,commerce,route,payload,reply,prior=prior)
        old_parts=old.get("parts") or [old]
        if len(old_parts)!=1 or old_parts[0].get("citations"):
            return old
        try:
            proposed=ordinary(judge,commerce,route,payload,reply,prior=prior)
            parts=proposed.get("parts") or [proposed]
            if len(parts)!=1:
                return old
            part,=parts
            refs=part.get("citations",())
            proof=part.get("facts",{}).get("native_archive",{})
            if (part.get("action")=="answer" and len(refs)==1 and proof.get("source_ref")==refs[0]["id"]
                    and proof.get("source_sha256")==refs[0].get("source_record",{}).get("source_sha256")
                    and proof.get("mode") in {"source-options","verified_runtime_spans"}):
                return proposed
        except (KeyError, ValueError, TypeError, OSError):
            return old
        return old

    def admit(judge,commerce,route,payload,reply,*,prior=None):
        chosen = choose(judge,commerce,route,payload,reply,prior=prior)
        return check(judge,commerce,route,payload,chosen)

    PublicAdjudicator.answer=admit


if __name__=="__main__":
    install(Path(sys.argv[1]))
    sys.argv=[str(SITE/"server.py"),*sys.argv[2:],"--reviewed-family-variants",str(FAMILY),
              "--native-request-study","source-options"]
    runpy.run_path(str(SITE/"server.py"),run_name="__main__")
