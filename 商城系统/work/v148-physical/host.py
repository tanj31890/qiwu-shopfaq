"""Run the no-model course host with an anonymous visual observation guide."""
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path[:0] = [str(WORK/"v144-state-http"),
                str(WORK/"v133-astra-compiled-source-runtime/shopfaq")]

import authority_route
from physical import guide


if __name__ == "__main__":
    prior = authority_route.respond

    def respond(commerce, route, payload, ordinary):
        return guide(commerce, route, payload, prior(commerce, route, payload, ordinary))

    authority_route.respond = respond
    runpy.run_path(str(WORK/"v148-choices/host.py"), run_name="__main__")
