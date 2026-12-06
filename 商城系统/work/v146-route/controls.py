"""Exercise real HTTP requests with signed pages, explicit selections, withdrawals and split queries."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen


HERE=Path(__file__).resolve().parent
WORK=HERE.parent
sys.path.insert(0,str(WORK/'v145-nlu-http'))
from checks import replay


@contextmanager
def app(out,mode,model=None,engine='v146'):
    with TemporaryDirectory(dir=out) as tmp,(out/'stderr.log').open('w',encoding='utf8') as log:
        tmp=Path(tmp)
        cfg=tmp/'choice.json'; capture=out/'peer.jsonl';events=out/'events.jsonl'
        cmd=[sys.executable,'-B','-X','utf8',str(HERE/('test_host.py' if mode=='fault' else 'host.py')),str(tmp/'archive.jsonl'),
             '--commerce-api','--catalogue-profile','native-catalogue-profile.json','--public-scope-certificates','--port','0',
             '--results',str(tmp/'results'),'--support-db',str(tmp/'support.db'),'--commerce-db',str(tmp/'store.db'),'--commerce-access-db',str(tmp/'access.db')]
        if mode not in ('fault','off'):cmd+=['--nlu-mode',mode,'--nlu-engine',engine,'--nlu-model-dir',str(model),'--nlu-receipt',str(events)]
        env=dict(os.environ,HF_HUB_OFFLINE='1',SHOPFAQ_ROUTE_TEST=str(cfg),SHOPFAQ_ROUTE_CAPTURE=str(capture),SHOPFAQ_ROUTE_RECEIPT=str(events))
        p=subprocess.Popen(cmd,cwd=replay.SITE,stdout=subprocess.PIPE,stderr=log,encoding='utf8',env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            line=p.stdout.readline()
            if not line.startswith('Local portal http://127.0.0.1:'):raise RuntimeError('Startup failed; see '+str(log.name))
            yield line.split()[-1],cfg
        finally:p.terminate();p.wait(timeout=15);p.stdout.close()


FIRST='Brother HL-L2405W'
SECOND='Brother HL-L2460DW'
Q1='请问厂家列出的 Unit Weight 这一栏具体写的是什么？'
Q2='厂商列出的 Carton Weight 这一栏写的是什么？'


def page(url,sku):
    q=Request(url+'/api/public-page-selection',data=json.dumps(dict(public_sku=sku)).encode(),headers={'Content-Type':'application/json','Origin':url})
    with urlopen(q) as f:return json.load(f)['page_selection']


def run(out,mode,model=None,engine='v146'):
    out.mkdir(parents=True,exist_ok=False)
    cases=[('selected',[FIRST,Q1+Q2],None,'auto'),('page',[Q1+Q2],'page','auto'),('reset',[SECOND,'撤回刚才的型号。','我确认 '+FIRST+'。',Q1+Q2],None,'auto'),
           ('revoked',[FIRST,'撤回刚才的型号。',Q1+Q2],None,'auto'),('bare_after_reset',[SECOND,'撤回刚才的型号。',FIRST,Q1+Q2],None,'auto'),
           ('contradicts_page',[SECOND,Q1+Q2],'page','auto'),('client_only',[Q1+Q2],'raw','auto'),
           ('wrong',[FIRST,Q1+Q2],None,'wrong'),('abstain',[FIRST,Q1+Q2],None,'none'),
           ('order',[FIRST,Q1+'我这一单实际发来的是什么型号？'],None,'auto'),('physical',[FIRST,Q1+'我手上这台实测有多重？'],None,'auto'),
           ('uncertain',[FIRST,'这两个型号我还没定。',Q1+Q2],None,'auto')]
    result=[]
    with app(out,mode,model,engine) as (url,cfg):
        for route in replay.live.ROUTES:
            for key,turns,signed,fault in cases:
                cfg.write_text(json.dumps(fault),encoding='utf8')
                body=replay.body(route,turns)
                if signed=='page':body['page_selection']=page(url,'brother-hl-l2405w')
                if signed=='raw':
                    if route=='/api/chat':body['context']={'public_product_id':'brother-hl-l2405w'}
                    else:body['product_id']='brother-hl-l2405w'
                e=out/'events.jsonl'; offset=e.stat().st_size if e.exists() else 0
                code,response=replay.live.call(url,route,body)
                events=list(map(json.loads,e.read_bytes()[offset:].splitlines())) if e.exists() else []
                reads=replay.readbacks(url,response);parts=response.get('parts') or [response]
                result.append(dict(route=route,key=key,code=code,events=events,reads=reads,parts=[{k:p.get(k) for k in ('action','topic','text','missing','facts')} for p in parts]))
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for r in result:
        assert r['code']==200,r
        if r['key'] in ('revoked','bare_after_reset','contradicts_page','client_only','order','physical','uncertain'):assert not r['events'],r
        if mode=='fault' and r['key'] in ('selected','page','reset'):
            assert len(r['events'])==2 and all(e['outcome']=='direct' for e in r['events']),r
            assert len(r['reads'])==2 and all(v['verified'] for v in r['reads'].values()),r
        if mode=='fault' and r['key'] in ('wrong','abstain'):assert not r['reads'] and len(r['events'])==2,r
    if mode=='fault':
        communications=list(map(json.loads,(out/'peer.jsonl').read_bytes().splitlines()))
        assert all(q['turns']==[FIRST,q['focus']] and '?' not in q['focus'] and '？' not in q['focus'] for q in communications)
        assert all(all(i.startswith('PUBLIC/brother-hl-l2405w-') for i in q['ids']) for q in communications)
    print('requests',len(result),'scoped calls',sum(len(r['events']) for r in result))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode');p.add_argument('out',type=Path);p.add_argument('--model',type=Path);p.add_argument('--engine',default='v146')
    a=p.parse_args();run(a.out.resolve(),a.mode,a.model.resolve() if a.model else None,a.engine)
