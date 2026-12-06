"""Compare the published v167 API with the revised local three-dimensional fit workflow."""

import argparse
import json
from pathlib import Path
import sys
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK/'v144-audit'))
from replay144 import call,service

ENDPOINT = '/api/commerce/comparison'


def check(out):
    baseline, candidate = out/'v167', out/'v168'
    baseline.mkdir(parents=True, exist_ok=False)
    candidate.mkdir()
    product = '晴屿折叠箱 45L'
    fit = dict(key='完整空间',op='space_fit',product=product,condition='展开',
               limits=dict(width=300,height=360,depth=420))
    legacy = dict(key='只核高度',op='at_most',limit=360,inputs=[[dict(product=product,condition='展开',field='外高')]])
    with service(WORK/'v167-runtime', baseline, None) as (url,_):
        old_status, _ = call(url, ENDPOINT, {'jobs':[fit]})
        code, old = call(url, ENDPOINT, {'jobs':[legacy]})
        assert old_status == 400 and code == 200 and old['claims'][0]['value'] is True

    with service(HERE, candidate, None) as (url,tokens):
        with urlopen(url+'/compare.js',timeout=10) as response:
            script = response.read().decode('utf8')
            assert '单项尺寸是否超限' in script and '三维外廓' in script and '允许保持直立' in script
        code,catalogue = call(url, ENDPOINT)
        assert code == 200 and len(catalogue['documents']) == 18
        assert sum('dimensions' in row for row in catalogue['documents']) == 8
        options = [fit, dict(fit,key='水平旋转',rotate=True), dict(fit,key='有余量',rotate=True,clearance='2.5'),
                   dict(fit,key='超余量',rotate=True,clearance='2.500001'),
                   dict(fit,key='未知工况',condition='装电机'),
                   dict(fit,key='有资料但缺深度',product='素原骑行包 K9',condition='收拢',limits=dict(width=340,height=430,depth=500)),
                   dict(fit,key='非法单位',limits=dict(width=300,height='36cm',depth=420)),legacy]
        wanted = [('answered',False),('answered',True),('answered',True),('answered',False),('missing',None),
                  ('missing',None),('invalid',None),('answered',True)]
        for token in (None,tokens['CUST001'],tokens['CUST002']):
            status,body = call(url,ENDPOINT,{'jobs':options},token)
            assert status == 200 and [row['key'] for row in body['claims']] == [q['key'] for q in options]
            assert [(row['status'],row['value']) for row in body['claims']] == wanted, body
            for row in body['claims'][:4]:
                assert row['citations'] == ['SIM-TOTE-1','SIM-TOTE-2'], row
            assert not body['claims'][4]['citations'] and body['claims'][5]['citations'] == ['SIM-BAG-2']
            assert body['claims'][-1] == old['claims'][0]
        rejected, _ = call(url,ENDPOINT,{'jobs':[fit,dict(legacy,key=fit['key'])]})
        assert rejected == 400
    return dict(v167_full_space_http=old_status, v167_single_height_pass=True, cases=len(options), identities=3,
                current_scope_documents=8, duplicate_keys_rejected=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    path=parser.parse_args().out
    result=check(path)
    (path/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result,ensure_ascii=False))
