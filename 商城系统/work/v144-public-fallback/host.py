"""Start the frozen v144 host with an anonymous merchant-product collision check."""
from pathlib import Path
import runpy
import sys


HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'v144-state-http'
SITE=HERE.parent/'v133-astra-compiled-source-runtime'/'shopfaq'
sys.path[:0]=[str(BASE),str(SITE)]

import authority_route
from merchant_collision import resolve


if __name__=='__main__':
    prior=authority_route.respond
    def respond(commerce,route,payload,ordinary):
        return resolve(commerce,route,payload,prior(commerce,route,payload,ordinary))

    authority_route.respond=respond
    runpy.run_path(str(BASE/'host.py'),run_name='__main__')
