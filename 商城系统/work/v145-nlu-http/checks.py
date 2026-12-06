"""Replay normal HTTP using an explicitly supplied trained checkpoint or isolated test peer."""
import argparse
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen


HERE=Path(__file__).resolve().parent
WORK=HERE.parent
spec=importlib.util.spec_from_file_location('baseline_checks',WORK/'v142-state-http/verify.py')
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
replay=base.replay


@contextmanager
def live(out,mode,model=None):
    with TemporaryDirectory(dir=out) as tmp,(out/'server.log').open('w',encoding='utf8') as log:
        tmp=Path(tmp)
        ctrl=tmp/'test.txt'
        events=out/'nlu-events.jsonl'
        args=[sys.executable,'-B','-X','utf8',str(HERE/('test_host.py' if mode=='test' else 'host.py')),str(tmp/'archive.jsonl'),
              '--commerce-api','--catalogue-profile','native-catalogue-profile.json','--public-scope-certificates','--port','0',
              '--results',str(tmp/'results'),'--support-db',str(tmp/'sup.db'),'--commerce-db',str(tmp/'store.db'),'--commerce-access-db',str(tmp/'access.db')]
        if mode not in ('off','test'):args+=['--nlu-mode',mode,'--nlu-model-dir',str(model),'--nlu-receipt',str(events)]
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',SHOPFAQ_NLU_TEST_INPUT=str(ctrl),SHOPFAQ_NLU_TEST_RECEIPT=str(events))
        p=subprocess.Popen(args,cwd=replay.SITE,stdout=subprocess.PIPE,stderr=log,encoding='utf8',env=env,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            line=p.stdout.readline()
            if not line.startswith('Local portal http://127.0.0.1:'):raise RuntimeError('Startup failed; see '+str(log.name))
            yield line.split()[-1],ctrl
        finally:p.terminate();p.wait(timeout=20);p.stdout.close()


def run(out,mode,model):
    out.mkdir(parents=True,exist_ok=False)
    cases=[('head','Brother HL-L2405W','Unit Weight','请问厂家列出的 Unit Weight 这一栏具体写的是什么？','unit_weight'),
           ('description','Brother HL-L2405W',None,'厂家的资料说这台机器本身有多重？','unit_weight'),
           ('page','Canon EOS R50','Lens mount','厂商列出的 Lens mount 这一栏具体写的是什么？','mount'),
           ('wrong','Brother HL-L2405W','Unit Weight','请问厂家列出的 Unit Weight 这一栏具体写的是什么？','unit_weight'),
           ('wrong_sku','Brother HL-L2405W','Unit Weight','请问厂家列出的 Unit Weight 这一栏具体写的是什么？','unit_weight'),
           ('empty','Brother HL-L2405W','Unit Weight','请问厂家列出的 Unit Weight 这一栏具体写的是什么？','unit_weight'),
           ('error','Brother HL-L2405W','Unit Weight','请问厂家列出的 Unit Weight 这一栏具体写的是什么？','unit_weight'),
           ('uncertain','Brother HL-L2405W',None,'没定是哪一款，厂商重量是多少？','unit_weight'),
           ('private','Brother HL-L2405W',None,'我这一单实际发来的机器有多重？','unit_weight'),
           ('physical','Canon EOS R50',None,'我手里这台现场称重是多少？','mount')]
    site=replay.SITE
    rows=[r for layer in json.loads((site/'native-catalogue-profile.json').read_bytes())['catalogues']
          for r in map(json.loads,(site/layer['facts']['path']).read_bytes().splitlines())]
    results=[]
    with live(out,mode,model) as (url,ctrl):
        for route in replay.live.ROUTES:
            for key,name,label,prompt,field in cases:
                seed=next(r for r in rows if r['product_name']==name and r['field']==field)
                rid='PUBLIC/'+seed['id']
                wrong=next(('PUBLIC/'+r['id'] for r in rows if r['product_name']==name and r['field']!=field))
                control={'wrong':wrong,'wrong_sku':'PUBLIC/fake-other','empty':'abstain','error':'fail'}.get(key,rid)
                ctrl.write_text(control,encoding='utf8')
                turns=[name,prompt] if key!='page' else [prompt]
                body=replay.body(route,turns)
                if key=='page':
                    req=Request(url+'/api/public-page-selection',data=json.dumps(dict(public_sku=seed['product_id'])).encode(),headers={'Content-Type':'application/json','Origin':url})
                    with urlopen(req) as f:body['page_selection']=json.load(f)['page_selection']
                events=out/'nlu-events.jsonl'
                before=events.stat().st_size if events.exists() else 0
                status,r=replay.live.call(url,route,body)
                event=(json.loads(events.read_bytes()[before:].splitlines()[-1]) if events.exists() and events.stat().st_size>before else None)
                read=replay.readbacks(url,r)
                options=[o for o in r.get('next_actions',[]) if o.get('label','').startswith('查看可能相关的厂商条目')]
                clicked=None
                if options:
                    choice=options[0]['text']
                    code,value=replay.live.call(url,route,replay.body(route,[*turns,choice]))
                    clicked=dict(status=code,read=replay.readbacks(url,value))
                results.append(dict(route=route,key=key,status=status,expected=rid,read=read,action=r['action'],event=event,options=len(options),clicked=clicked))
    (out/'summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for row in results:
        assert row['status']==200
        if row['key'] in ('uncertain','private','physical'):assert not row['event'] and not row['read'],row
        if row['read']:assert set(row['read'])=={row['expected']} and row['read'][row['expected']]['verified'],row
        if row['clicked']:assert row['clicked']['status']==200 and list(row['clicked']['read'])==[row['event']['id']],row
    print([(r['route'],r['key'],(r['event'] or {}).get('outcome'),list(r['read']),r['options']) for r in results])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('off','test','shadow','verified'))
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path)
    a=p.parse_args();run(a.out.resolve(),a.mode,a.model.resolve() if a.model else None)
