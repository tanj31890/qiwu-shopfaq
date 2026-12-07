"""Run v143 with separate source routing for anonymous questions about an owned article or order."""
import argparse
import importlib.util
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'v143-state-http'
sys.path.insert(0, str(PRIOR))
spec = importlib.util.spec_from_file_location('commerce_v143', PRIOR / 'host.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
SITE = previous.SITE
from state_wire import StateClient
from authority_route import protected, respond


def install(trace, mode, client, receipt):
    import signed_summary
    signed_summary.install()
    def public_client(request):
        return ('private_scope', None) if protected(request['turns']) else client(request)

    prior = previous.install(trace, mode, public_client if client else None, receipt)

    def finalize(judge, commerce, route, payload, reply, page_sku):
        ordinary = prior(judge, commerce, route, payload, reply, page_sku)
        return respond(commerce, route, payload, ordinary)

    return finalize


if __name__ == '__main__':
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--state-mode',choices=('off','shadow','verified'),default='verified')
    p.add_argument('--state-provider',choices=('catalogue','loopback'))
    p.add_argument('--state-url')
    p.add_argument('--state-timeout',type=float,default=3)
    p.add_argument('--state-receipt',type=Path)
    args, left = p.parse_known_args()
    provider = args.state_provider or ('catalogue' if args.state_mode!='off' else None)
    if not left or bool(provider)!=(args.state_mode!='off') or bool(args.state_url)!=(provider=='loopback'):
        p.error('Select a local state provider for shadow or verified mode')
    client = StateClient(args.state_url,args.state_timeout) if args.state_url else None
    activate = install(Path(left[0]),args.state_mode,client,args.state_receipt)
    family = previous.old.baseline.baseline.base.base.serve.FAMILY
    sys.argv = [str(SITE/'server.py'),*left[1:],'--reviewed-family-variants',str(family),'--native-request-study','source-options']
    import server
    from web_overlay import enable
    with enable(server,SITE,activate):
        server.main()
