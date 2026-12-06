"""Validate the local simulated comparison endpoint and independent engine fixtures."""

import argparse
import json
from pathlib import Path
import sys
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
API = '/api/commerce/comparison'
sys.path[:0] = [str(WORK/'v144-audit'), str(WORK/'v167-eval')]
from replay144 import call, service
from acceptance import run
from comparison import execute


def selector(product, condition, field, source=None):
    result = dict(product=product, condition=condition, field=field)
    if source is not None:
        result['source'] = source
    return result


def checks(out):
    out.mkdir(parents=True, exist_ok=False)
    baseline_state, current_state = out/'baseline', out/'candidate'
    baseline_state.mkdir()
    current_state.mkdir()
    with service(WORK/'v166-runtime', baseline_state, None) as (url, tokens):
        baseline, _ = call(url, API, token=tokens['CUST001'])
        assert baseline == 404, baseline
    independently = run(execute)
    assert independently['passed_claims'] == independently['claims'], independently

    with service(HERE, current_state, None) as (url, tokens):
        for path, wanted in [('/', 'href="/compare"'), ('/compare', '核对所选资料'),
                             ('/compare.js', 'async')]:
            with urlopen(url+path, timeout=10) as response:
                assert response.status == 200 and wanted in response.read().decode('utf8'), path
        code, catalogue = call(url, API)
        assert code == 200
        docs = {d['id']: d for d in catalogue['documents']}
        assert len(docs) == 18 and len({d['product'] for d in docs.values()}) == 10

        tote = '晴屿折叠箱 45L'
        tall = selector(tote, '展开', '外高')
        width = selector(tote, '展开', '外宽')
        folded = selector(tote, '折叠', '外高')
        disputed = selector('浅屿桌夹灯 S1', '夹具张开', '最大厚度')
        retired = dict(disputed, source='已撤速查单')
        roll = '霁木脚轮 R2'
        roll_bag = selector(roll, '现款', '每袋件数')
        roll_box = selector(roll, '现款', '每盒袋数')
        roll_code = selector(roll, '现款', '接口')
        rack = '霁木层架 T4'
        rack_units = selector(rack, '现款', '每台用量')
        rack_code = selector(rack, '现款', '接口')
        jobs = [
            ('来源一致', 'consensus', [[dict(tall, source='店铺尺寸表'), dict(tall, source='包装标贴')]], {},
             ('answered', 345, ['SIM-TOTE-1','SIM-TOTE-2'])),
            ('收拢差值', 'difference', [[tall], [folded]], {}, ('answered',260,['SIM-TOTE-1','SIM-TOTE-2','SIM-TOTE-3'])),
            ('现行冲突', 'read', [[disputed]], {}, ('conflict',None,['SIM-LAMP-1','SIM-LAMP-2'])),
            ('已撤不采', 'read', [[retired]], {}, ('missing',None,[])),
            ('装满数量', 'capacity', [[roll_bag],[roll_box],[rack_units],[roll_code],[rack_code]], {'quantity':3},
             ('answered',4,['SIM-RACK-1','SIM-ROLL-1'])),
            ('箱宽边界', 'at_most', [[width]], {'limit':410}, ('answered',True,['SIM-TOTE-1','SIM-TOTE-2'])),
            ('量纲错误', 'difference', [[tall],[roll_bag]], {}, ('invalid',None,[])),
            ('箱数', 'multiply', [[roll_bag],[roll_box]], {'quantity':3}, ('answered',18,['SIM-ROLL-1'])),
        ]
        requests = [dict(key=key, op=op, inputs=inputs, **options) for key, op, inputs, options, _ in jobs]
        expected = [dict(key=job[0], status=job[-1][0], value=job[-1][1], citations=job[-1][2]) for job in jobs]
        for identity in (None, tokens['CUST001'], tokens['CUST002']):
            http, reply = call(url, API, {'jobs':requests}, identity)
            assert http == 200 and reply == {'claims':expected}, reply
        missing_part = dict(key='无配件资料', op='match', inputs=[[dict(roll_code, product='无资料配件')], [rack_code]])
        http, reply = call(url, API, {'jobs':[missing_part]})
        assert http == 200 and reply == {'claims':[dict(key=missing_part['key'], status='missing', value=None, citations=[])]}
        rejected = [
            {'jobs': []}, {'jobs': requests+requests[:1]}, {'jobs': requests[:1]+requests[:1]},
            {'catalogue': catalogue, 'jobs':requests}, {'jobs':[dict(requests[-1], quantity=True)]},
            {'jobs':[dict(requests[0], inputs=[[tall, dict(width, source='包装标贴')]])]},
            {'jobs':[dict(requests[0], inputs=[[dict(tall, source='店铺尺寸表')]*2])]},
            {'jobs':[dict(requests[0], inputs=[[dict(tall, source='店铺尺寸表')]])]},
            {'jobs':[dict(requests[-1], quantity=0)]},
        ]
        for payload in rejected:
            code, reply = call(url, API, payload)
            assert code == 400 and set(reply) == {'error'}, reply
    return dict(baseline_http=baseline, public_document_count=len(docs),
                http_claims=len(jobs)+1, http_identities=3, invalid_requests=len(rejected), independent=independently)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    output = p.parse_args().out
    result = checks(output)
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    (output/'summary.json').write_text(encoded, encoding='utf8')
    print(encoded)
