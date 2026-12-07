"""Serve the v148 store with source-bound condition questions and shorter public menus."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent


if __name__=='__main__':
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument('--choices-receipt',type=Path)
    opts,args=p.parse_known_args()
    sys.argv=[sys.argv[0],*args]
    sys.path[:0]=[str(WORK/name) for name in ('v140-commerce-context','v144-public-fallback','v145-nlu-http',
                   'v146-route','v147-route','v147-choice-route','v148-physical','v144-state-http',
                   'v133-astra-compiled-source-runtime/shopfaq')]
    import authority_route
    import web_overlay
    from physical import guide
    prior=authority_route.respond
    authority_route.respond=lambda c,r,payload,ordinary:guide(c,r,payload,prior(c,r,payload,ordinary))
    original=web_overlay.enable
    @contextmanager
    def enabled(server,site,finalize):
        from compact import CustomerChoices
        bridge=CustomerChoices(lambda *_:None,'verified',opts.choices_receipt,site)
        def final(j,c,r,p,response,sku):
            return bridge.apply(j,c,r,p,finalize(j,c,r,p,response,sku),sku)
        with original(server,site,final):yield
    web_overlay.enable=enabled
    try:runpy.run_path(str(WORK/'v144-public-fallback/host.py'),run_name='__main__')
    finally:web_overlay.enable=original
