"""Run frozen project, privacy and state controls against the current HTTP executable."""
import argparse
import importlib.util
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'v143-state-http'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name,path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = load('prior_verification',PRIOR/'verify.py')
base.v142.HERE = HERE
replay, service = base.replay, base.service


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('suite',choices=('independent','fresh','historical','privacy','state','order','opened_audit'))
    p.add_argument('out',type=Path)
    a = p.parse_args()
    out = a.out.resolve()
    if a.suite=='opened_audit':
        audit=HERE.parent/'v143-state-audit'
        sys.path.insert(0,str(audit))
        load('opened_v143_audit',audit/'evaluate.py').run(HERE.name,out,None)
        import json
        from rescore import rescore
        (out/'adjudicated.json').write_text(json.dumps(rescore(out),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    elif a.suite in ('independent','fresh','historical'):
        base.run(a.suite,out)
    else:
        sys.modules['verify'] = sys.modules[__name__]
        if a.suite=='privacy':
            load('mixed_controls',PRIOR/'boundaries.py').main(out)
        elif a.suite=='state':
            load('fault_controls',HERE.parent/'v142-state-http/controls.py').run(out)
        else:
            import json
            out.mkdir(parents=True,exist_ok=False)
            result = load('order_controls',PRIOR/'release_checks.py').test_anonymous(out)
            (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            print('checks',len(result))
