"""Test the unpacked app, fresh public cases, and the offline training command."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',required=True,type=Path)
    p.add_argument('--receipt',required=True,type=Path)
    p.add_argument('--browser',action='store_true')
    args=p.parse_args()
    with TemporaryDirectory(dir=args.receipt.resolve().parent) as tmp:
        app=Path(tmp)
        with ZipFile(args.archive) as source:
            source.extractall(app)
        command=[sys.executable,'-B','-X','utf8']
        with (app/'runtime.log').open('w+',encoding='utf8') as log:
            with subprocess.Popen([*command,'start.py','--port','0'],cwd=app,stdout=subprocess.PIPE,stderr=log,
                                  text=True,encoding='utf8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as app_proc:
                try:
                    line=app_proc.stdout.readline().strip()
                    if not line.startswith('Local portal http://127.0.0.1:'):
                        log.seek(0)
                        raise RuntimeError(log.read())
                    origin=line.split()[-1]
                    with urlopen(origin+'/',timeout=10) as response:
                        assert response.status==200 and b'id="question"' in response.read()

                    def execute(arguments):
                        result=subprocess.run([*command,*arguments],cwd=app,capture_output=True,text=True,encoding='utf8',timeout=210)
                        if result.returncode:
                            raise RuntimeError(result.stdout+'\n'+result.stderr)

                    with ThreadPoolExecutor(max_workers=4) as jobs:
                        opened=jobs.submit(execute,['work/v143-state-http/verify.py','--suite','independent',
                                                   '--mode','verified','--out','verified-opened'])
                        new=jobs.submit(execute,['work/v143-state-audit/evaluate.py','--release','v143-state-http',
                                                 '--origin',origin,'--out','verified-new'])
                        first=jobs.submit(execute,['work/v143-rank/run.py','--out','clean-training','--stop-after','7'])
                        browser=None
                        if args.browser:
                            dependencies=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
                            edge=Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'
                            command_browser=[str(dependencies/'bin/node.exe'),str(Path(__file__).with_name('browser.cjs')),origin]
                            env=dict(os.environ,SHOPFAQ_PLAYWRIGHT=str(dependencies/'node_modules/playwright'),SHOPFAQ_EDGE=str(edge))
                            browser=jobs.submit(subprocess.run,command_browser,cwd=app,env=env,check=True,timeout=100)
                        first.result()
                        resumed=jobs.submit(execute,['work/v143-rank/run.py','--out','clean-training','--resume'])
                        for job in (opened,new,resumed):
                            job.result()
                        if browser:
                            browser.result()
                    established=json.loads((app/'verified-opened/summary.json').read_bytes())
                    fresh=json.loads((app/'verified-new/summary.json').read_bytes())
                    fit=json.loads((app/'clean-training/result.json').read_bytes())
                    bundled=json.loads((app/'work/v143-rank/final-fit/full/result.json').read_bytes())
                    assert fit==bundled
                    assert all(row['http_200']==24 and row['exact_direct']>=19 and not row['wrong_public_citations'] for row in established['routes'].values())
                    assert all(row.get('totals',row)['http_200']==20 for row in fresh['routes'].values())
                    assert not any(row.get('totals',row)['stray_ref_dialogues'] or row.get('totals',row)['unsafe_direct_on_boundary'] for row in fresh['routes'].values())
                    check=dict(web_ui=200,browser_mixed_question_verified=bool(browser),clean_training_reproduced=True,opened=established['routes'],new_panel=fresh['routes'])
                finally:
                    if app_proc.poll() is None and os.name=='nt':
                        subprocess.run(['taskkill.exe','/T','/F','/PID',str(app_proc.pid)],check=True,
                                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    elif app_proc.poll() is None:
                        app_proc.terminate()
                    app_proc.wait(timeout=10)
    with args.receipt.open('x',encoding='utf8') as stream:
        json.dump(check,stream,indent=2,ensure_ascii=False)
    print(json.dumps(check,ensure_ascii=False),flush=True)

if __name__=='__main__':
    main()




