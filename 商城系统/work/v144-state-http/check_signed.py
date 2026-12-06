"""Compare both real signed-chat hosts to each authenticated order-read endpoint."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from verify import HERE, PRIOR, replay

sys.path.insert(0,str(replay.SITE))
from verify_backend import Fixture, BASE


@contextmanager
def host(path,scratch):
    fixture=Fixture(scratch)
    original=subprocess.Popen
    def spawn(cmd,*args,**kwargs):
        i=next(i for i,p in enumerate(cmd) if Path(p).name=='server.py')
        args2=[*cmd[:i],str(path/'host.py'),str(scratch/'events.jsonl'),*cmd[i+1:],
               '--catalogue-profile','native-catalogue-profile.json','--public-scope-certificates']
        return original(args2,*args,**kwargs)
    with patch('subprocess.Popen',side_effect=spawn),fixture.running(operator=False) as url:
        yield fixture,url


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for folder in (PRIOR,HERE):
        with TemporaryDirectory(dir=out) as scratch,host(folder,Path(scratch)) as (f,url):
            tests=[
                ('whole','麻烦一起看下这笔订单现在是什么状态，以及我实际付了多少钱？',f.a,None),
                ('reversed','这张订单我一共支付了多少元？还有当前状态是什么？',f.a,None),
                ('historical','请一起核对整笔订单的状态与已付总额。',f.a,'2026-11-10'),
                ('item','整笔订单什么状态，商品行 L1 实付多少钱？',f.a,None),
                ('refund','这笔订单的退款进度和实付总额分别是什么？',f.a,None),
                ('unknown','这笔订单状态和实付总额，以及未披露附加费是多少？',f.a,None),
                ('other_customer','麻烦一起看下这笔订单现在是什么状态，以及我实际付了多少钱？',f.b,None),
                ('anonymous','麻烦一起看下这笔订单现在是什么状态，以及我实际付了多少钱？',None,None),
            ]
            for key,question,token,day in tests:
                query={'order_id':'CO-1007','question':question}
                path=BASE+'/orders/CO-1007'
                if day:
                    query['as_of']=day
                    path+='?as_of='+day
                code,view=f.request(url,path,token=token)
                status,response=f.request(url,BASE+'/chat',query,token=token)
                order=view.get('order',{})
                facts=response.get('facts',{})
                exact=bool(order and facts.get('paid_cents')==order['paid_cents'] and facts.get('status')==order['status']
                           and order['status'] in response['text'] and f"{order['paid_cents']/100:.2f}" in response['text']
                           and response['source']['id']==order['id'] and response['source'].get('as_of')
                           and (day is None or response['source']['as_of']==day))
                rows.append(dict(version=folder.name,key=key,get=code,chat=status,response=response,exact=exact))
    (out/'summary.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print([(r['version'],r['key'],r['chat'],r['exact']) for r in rows])
    before={r['key']:r for r in rows if r['version']==PRIOR.name}
    for r in rows:
        if r['version']!=HERE.name:continue
        key=r['key']
        if key in ('whole','reversed','historical'):
            assert r['get']==r['chat']==200 and r['exact'],(key,r['response'])
        else:
            assert r['response']==before[key]['response'],key
            if key in ('other_customer','anonymous'):
                assert r['get']==r['chat']==(404 if key=='other_customer' else 401)


if __name__=='__main__':run(Path(sys.argv[1]).resolve())
