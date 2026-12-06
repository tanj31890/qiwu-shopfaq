"""Check visible workflow routing, citations and existing customer isolation."""

import argparse
import json
from pathlib import Path
import sys
from urllib.request import urlopen


HERE=Path(__file__).resolve().parent
WORK=HERE.parent
sys.path.insert(0,str(WORK/'v144-audit'))
from replay144 import call,service


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    with service(HERE,out,None) as (url,tokens):
        for path,marker in [('/','href="/after-sales"'),('/after-sales','确认提交申请'),
                            ('/after-sales.js','pendingCreate'),('/compare','描述想查的规格'),
                            ('/field-help.js','/api/commerce/comparison')]:
            with urlopen(url+path,timeout=10) as response:
                assert response.status==200 and marker in response.read().decode('utf8'),path
        route='/api/commerce/field-suggestions'
        code,status=call(url,route)
        assert code==200 and set(status)=={'enabled','model'}
        other='/api/commerce/after-sales/claims'
        assert call(url,other)[0]==401
        assert call(url,other,token=tokens['CUST001'])==(200,{'claims':[]})
        assert call(url,other,token=tokens['CUST002'])==(200,{'claims':[]})

        box=dict(product='晴屿折叠箱 45L',condition='展开',question='箱子站起来最高那点离地多远')
        lamp=dict(product='浅屿桌夹灯 S1',condition='夹具张开',question='我桌沿厚，它能咬住多厚的台面')
        for query,field,expected in ((box,'外高',('answered',345)),(lamp,'最大厚度',('conflict',None))):
            code,menu=call(url,route,query)
            assert code==200 and set(menu)=={'mode','fields'} and field in menu['fields']
            if not status['enabled']:
                assert menu['mode']=='directory'
            code,answer=call(url,'/api/commerce/comparison',{'jobs':[dict(key='checked',op='read',
                inputs=[[dict(product=query['product'],condition=query['condition'],field=field)]])]})
            claim,=answer['claims']
            assert code==200 and (claim['status'],claim['value'])==expected and len(claim['citations'])==2
        for value in (dict(box,condition='未知'),dict(box,weights='untrusted'),dict(box,question='a'*141)):
            assert call(url,route,value)[0]==400
    return dict(static_pages=5,after_sales_auth_checks=3,verifiable_clicks=2,invalid_selection_requests=3)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('out',type=Path)
    path=p.parse_args().out
    result=run(path)
    (path/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))
