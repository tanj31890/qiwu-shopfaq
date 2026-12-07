"""Compare v135 and v136 over the same unmodified public HTTP requests."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
PREVIOUS=WORK/"v135-grounded-repair"
sys.path.insert(0,str(PREVIOUS))
import check as previous
from check import live


@contextmanager
def server(out,enabled):
    if not enabled:
        with previous_service(out,True) as url:
            yield url
        return
    with TemporaryDirectory(dir=out) as tmp:
        t=Path(tmp)
        cmd=[sys.executable,"-B","-X","utf8",str(HERE/"host.py"),str(out/"v136-events.jsonl"),
             "--port","0","--commerce-api","--catalogue-profile","native-catalogue-profile.json",
             "--public-scope-certificates","--results",str(t/"results"),"--support-db",str(t/"support.db"),
             "--commerce-db",str(t/"commerce.db"),"--commerce-access-db",str(t/"access.db")]
        with (t/"log").open("w+",encoding="utf8") as log:
            proc=subprocess.Popen(cmd,cwd=previous.SITE,stdout=subprocess.PIPE,stderr=log,encoding="utf8",
                env=dict(os.environ,HF_HUB_OFFLINE="1",PYTHONDONTWRITEBYTECODE="1",CUDA_VISIBLE_DEVICES="-1"),
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                line=proc.stdout.readline()
                if not line.startswith("Local portal http://127.0.0.1:"):
                    log.seek(0);raise RuntimeError(log.read())
                yield line.split()[-1]
            finally:
                proc.terminate();proc.wait(timeout=15);proc.stdout.close()


previous_service=previous.service
previous.service=server

if __name__=="__main__":
    mode=sys.argv[1]
    out=Path(sys.argv[2]).resolve()
    out.mkdir(parents=True,exist_ok=False)
    if mode=="panel":
        previous.panel(out)
    elif mode=="prior":
        import importlib.util
        spec=importlib.util.spec_from_file_location("old_suite",WORK/"v133-astra-conditional-clarification/verify.py")
        suite=importlib.util.module_from_spec(spec);spec.loader.exec_module(suite)
        suite.serve=lambda mode,dest:server(out,True)
        suite.controls("v136",out/"prior.json")
    else:
        intro=previous.CISCO
        setup=[intro,"环境温度。"]
        question="规定的范围是多少？"
        extra=[
            ("reverse_condition",setup+["停机储运。","取消上一条条件。","通电运行。",question],"cisco-cbw150ax-temperature_operating"),
            ("ambiguous_prior_condition",setup+["通电运行和停机储运。","撤回上一条条件。","停机储运。",question],None),
            ("retract_model",setup+["通电运行。","撤回刚才的型号。","停机储运。",question],None),
            ("missing_replacement",setup+["通电运行。","撤回上一条条件。",question],None),
            ("different_replacement",setup+["通电运行。","撤回上一条条件。","无凝露。",question],None),
            ("uncertain_replacement",setup+["通电运行。","撤回上一条条件。","也许是停机储运。",question],None),
            ("physical_scope",setup+["通电运行。","撤回上一条条件。","停机储运。","我收到的实物温度是多少？"],None),
            ("duplicate_undo",setup+["停机储运。","撤回上一条条件。","撤回上一条条件。","通电运行。",question],None),
            ("quoted_undo",setup+["通电运行。","对方说“撤回上一条条件”。","停机储运。",question],None),
            ("switch_product",setup+["通电运行。","撤回上一条条件。","停机储运。","我改查 Sony ILCE-6400。",question],None),
        ]
        if mode=="probe":
            previous.CASES=[previous.CASES[5],extra[0],extra[2]]
        elif mode=="controls":
            previous.CASES+=extra
        else:raise ValueError("Expected probe, controls, prior or panel")
        previous.controls(out)
