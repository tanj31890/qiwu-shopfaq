"""Fault injection for the local integration controls; no checkpoints or test data in product code."""
import os
import threading
from pathlib import Path
from host import run


def select(turns,focus,rows):
    control=Path(os.environ['SHOPFAQ_NLU_TEST_INPUT']).read_text(encoding='utf8').strip()
    if control=='abstain':return None
    if control=='fail':raise RuntimeError('Test peer unavailable')
    return dict(id=control,score=.99)


if __name__=='__main__':
    if os.environ.get('SHOPFAQ_TEST_TRACE'):
        def trace(frame,event,arg):
            if frame.f_code.co_name=='apply' and frame.f_code.co_filename.endswith('proposal.py'):
                if event=='return':
                    import sys
                    d=frame.f_locals
                    print('TEST_GATE',frame.f_lineno,d.get('owners'),d.get('focus'),[(p.get('topic'),p.get('action')) for p in d.get('parts',[])],file=sys.stderr,flush=True)
                return trace
        threading.settrace(trace)
    run(select,'verified',Path(os.environ['SHOPFAQ_NLU_TEST_RECEIPT']))
