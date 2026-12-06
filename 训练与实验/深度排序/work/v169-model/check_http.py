"""Follow real CPU-ranked field buttons through the released local HTTP server."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import Request, urlopen


def request(origin, path, body=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    query = Request(origin+path, data=data, headers={'Content-Type':'application/json'})
    with urlopen(query, timeout=120) as response:
        assert response.status == 200
        return json.load(response)


def run(release):
    work = release/'work'
    sys.path.insert(0, str(work/'v144-audit'))
    from replay144 import service

    route = '/api/commerce/field-suggestions'
    cases = [
        ('晴屿折叠箱 45L', '展开', '从地板一直到箱盖最高的地方，我该看哪项？', '外高', 'answered', 345),
        ('浅屿桌夹灯 S1','夹具张开','桌板边比较厚，夹口最多能卡多厚的板子','最大厚度','conflict', None),
        ('曲岛办公椅 C8','R2 装好','椅背到最前面伸出多远','整椅外深','answered',675),
    ]
    timings, results = [], []
    with TemporaryDirectory() as tmp, service(work/'v169-runtime',Path(tmp),None) as (url, _):
        assert request(url,route) == {'enabled':True,'model':'BAAI/bge-reranker-v2-m3'}
        for product,condition,question,clicked,status,value in cases:
            start = perf_counter()
            first = request(url, route, dict(product=product,condition=condition,question=question))
            timings.append(round(perf_counter()-start,3))
            assert set(first)=={'mode','fields'} and first['mode']=='model' and clicked in first['fields']
            query = dict(key='clicked', op='read', inputs=[[dict(product=product,condition=condition,field=clicked)]])
            claim, = request(url,'/api/commerce/comparison',{'jobs':[query]})['claims']
            assert (claim['status'],claim['value'])==(status,value) and claim['citations']
            results.append(dict(first=first, buyer_clicked=clicked, confirmed=claim))
        assert results[-1]['first']['fields'][0] != results[-1]['buyer_clicked']
    return dict(device='cpu', model='frozen BGE', request_seconds=timings, examples=results,
                runtime_sha256=sha256((work/'v169-model/field_suggestions.py').read_bytes()).hexdigest(),
                host_sha256=sha256((work/'v169-runtime/host.py').read_bytes()).hexdigest())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('release','base','out'):
        p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args()
    os.environ['SHOPFAQ_FIELD_BGE_BASE']=str(args.base.resolve())
    if os.environ.get('SHOPFAQ_FIELD_MANIFEST') or os.environ.get('SHOPFAQ_FIELD_MANIFEST_SHA256'):
        raise ValueError('This replay exercises frozen BGE')
    report=run(args.release.resolve())
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(report['request_seconds'])
