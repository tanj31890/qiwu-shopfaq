"""Launch the compact public catalogue and anonymous account-order guidance."""
from pathlib import Path
import runpy
import sys


HERE=Path(__file__).resolve().parent
WORK=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(WORK/name) for name in ('v144-state-http','v149-refund','v149-choice',
                                        'v133-astra-compiled-source-runtime/shopfaq')]
import authority_route
from refund import guide


def main():
    prior=authority_route.respond

    def respond(commerce,route,payload,ordinary):
        return guide(commerce,route,payload,prior(commerce,route,payload,ordinary))

    authority_route.respond=respond
    sys.path.insert(0,str(HERE))
    runpy.run_path(str(HERE/'public_host.py'),run_name='__main__')


if __name__=='__main__':
    main()
