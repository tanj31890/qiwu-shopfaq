"""Run the ordinary local commerce host with an optional source-constrained public selector."""
import argparse
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
BASE=WORK/'v144-public-fallback'


def run(select,mode,receipt):
    sys.path[:0]=[str(WORK/'v140-commerce-context'),str(BASE),str(WORK/'v145-nlu-http'),str(WORK/'v146-route'),str(WORK/'v147-route')]
    import web_overlay
    original=web_overlay.enable
    @contextmanager
    def enable(server,site,finalize):
        from choice import Choices
        bridge=Choices(select,mode,receipt,site)
        def final(j,commerce,route,payload,response,sku):
            normal=finalize(j,commerce,route,payload,response,sku)
            return bridge.apply(j,commerce,route,payload,normal,sku)
        with original(server,site,final):yield
    web_overlay.enable=enable
    try:runpy.run_path(str(BASE/'host.py'),run_name='__main__')
    finally:web_overlay.enable=original


def main():
    p=argparse.ArgumentParser(add_help=False)
    p.add_argument('--nlu-mode',choices=('off','shadow','verified'),default='off')
    p.add_argument('--nlu-model-dir',type=Path)
    p.add_argument('--nlu-engine',choices=('v146','v147'),default='v147')
    p.add_argument('--nlu-receipt',type=Path)
    opts,args=p.parse_known_args()
    sys.argv=[sys.argv[0],*args]
    if opts.nlu_mode=='off':
        sys.path.insert(0,str(BASE))
        runpy.run_path(str(BASE/'host.py'),run_name='__main__')
        return
    if not opts.nlu_model_dir or not opts.nlu_model_dir.is_dir():p.error('Provide the trained model directory')
    folder=WORK/('v147-model' if opts.nlu_engine=='v147' else 'v146-semantic')
    sys.path.insert(0,str(folder))
    spec=importlib.util.spec_from_file_location('shopfaq_evidence_predict',folder/'predict.py')
    engine=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=engine
    spec.loader.exec_module(engine)
    path=opts.nlu_model_dir.resolve()
    run(lambda ts,q,cs:engine.select(ts,q,cs,path),opts.nlu_mode,opts.nlu_receipt)


if __name__=='__main__':main()
