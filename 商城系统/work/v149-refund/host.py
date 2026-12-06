"""Serve the v148 course host with a narrow anonymous refund status override."""
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path[:0] = [str(WORK/"v144-state-http"), str(WORK/"v133-astra-compiled-source-runtime/shopfaq")]
import authority_route
from refund import guide


if __name__ == "__main__":
    previous = authority_route.respond
    def respond(commerce, route, payload, ordinary):
        return guide(commerce, route, payload, previous(commerce, route, payload, ordinary))

    authority_route.respond = respond
    sys.path.insert(0, str(WORK/"v148-physical"))
    runpy.run_path(str(WORK/"v148-physical/host.py"), run_name="__main__")
