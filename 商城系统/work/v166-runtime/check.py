"""Check independent manufacturer specifications and storefront inventory over HTTP."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import urlencode


HERE = Path(__file__).resolve().parent
ROUTES = ('/api/chat', '/api/commerce/knowledge', '/api/commerce/chat')
STOCK = '岚湾外套 L 码有库存吗'
PIXELS = 'Canon EOS R50 有效像素是多少'
SPECS = (
    (PIXELS, 'canon-r50-effective-pixels'),
    ('Canon EOS R50 的总像素是多少', 'canon-r50-total-pixels'),
    ('Canon EOS R50 白色机身装电池和卡有多重', 'canon-r50-body-battery-card-white'),
    ('Canon EOS R50 黑色机身装电池和卡有多重', 'canon-r50-body-battery-card-black'),
)


def first_part(reply):
    parts = reply.get('parts') or [reply]
    assert len(parts) == 1, parts
    return parts[0]


def scope(part):
    return tuple(part.get(key) for key in ('topic', 'action', 'text', 'facts', 'citations', 'missing'))


def run(base, host, out, baseline):
    sys.path.insert(0, str(base / 'work/v144-audit'))
    from replay144 import call, service
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    with service(host, out, None) as (url, tokens):
        own, other = tokens['CUST001'], tokens['CUST002']

        def read(route, question, **fields):
            if route == ROUTES[0]:
                return call(url, route, {'messages': [{'role': 'user', 'content': question}], **fields})
            token = fields.pop('token', own) if route == ROUTES[2] else None
            return call(url, route, dict(question=question, **fields), token)

        references = {}
        for question, expected in SPECS:
            status, standalone = read(ROUTES[0], question)
            spec = first_part(standalone)
            refs = spec.get('citations', [])
            assert status == 200 and spec.get('action') == 'answer' and len(refs) == 1, spec
            ref = refs[0]
            assert ref['id'] == 'PUBLIC/' + expected, ref
            evidence_status, evidence = call(url, '/api/evidence?' + urlencode(dict(id=ref['id'], version=ref['version'])))
            stale_status, _ = call(url, '/api/evidence?' + urlencode(dict(id=ref['id'], version=ref['version']+'-old')))
            assert evidence_status == 200 and stale_status == 404 and evidence['source_record']['source_sha256']
            references[question] = spec
        stock = first_part(read(ROUTES[0], STOCK)[1])
        stock_ref, = stock['citations']
        evidence_code, proof = call(url, '/api/evidence?' + urlencode(dict(id=stock_ref['id'], version=stock_ref['version'])))
        assert evidence_code == 200 and 'L 可售 4 件' in proof['body']
        assert stock['facts']['inventory_variants'] == [{'variant': 'L', 'on_sale': True, 'available_units': 4}]

        def verify(route, question, expected, code=200, **fields):
            status, reply = read(route, question, **fields)
            parts = reply.get('parts') or [reply]
            passed = status == code
            if code == 200:
                passed &= len(parts) == len(expected) and all(scope(part) == scope(target) for part, target in zip(parts, expected))
                passed &= sorted((c['id'], c['version']) for c in reply.get('citations', [])) == sorted(
                    (c['id'], c['version']) for part in expected for c in part.get('citations', []))
            else:
                passed &= not any(reply.get(key) for key in ('facts', 'source', 'parts', 'citations', 'next_actions'))
            rows.append(dict(route=route, question=question, status=status, passed=bool(passed), reply=reply))

        for route in ROUTES:
            for question, part in references.items():
                verify(route, f'{question}；{STOCK}', [part, stock])
                verify(route, f'{STOCK}？顺便{question}？', [stock, part])
            unknown = '岚湾外套 99 码有库存吗'
            unknown_part = first_part(read(ROUTES[0], unknown)[1])
            assert unknown_part['missing'] == ['variant_id']
            verify(route, f'{PIXELS}；{unknown}', [references[PIXELS], unknown_part])
        request = f'{PIXELS}；{STOCK}'
        verify(ROUTES[2], request, [references[PIXELS], stock], order_id='CO-1007')
        verify(ROUTES[2], request, [], code=404, token=other, order_id='CO-1007')
        verify(ROUTES[2], request, [], code=401, token=None)
        verify(ROUTES[2], request, [], code=400, order_id='invalid')

    summary = {'total': len(rows), 'passed': sum(row['passed'] for row in rows),
               'failed': [[row['route'], row['question']] for row in rows if not row['passed']]}
    for name, data in [('trace', rows), ('summary', summary)]:
        (out / f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(summary)
    if not baseline:
        assert not summary['failed'], summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--base', type=Path, default=HERE.parent.parent)
    parser.add_argument('--host', type=Path, default=HERE)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    run(args.base.resolve(), args.host.resolve(), args.out.resolve(), args.baseline)
