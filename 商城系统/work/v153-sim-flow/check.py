"""Replay the independent scenario panel against a local temporary shop."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
PIN = '3ba3d098c9256163d0b95eedf25e4c4a795209dd8885eb62db355d75034f63b5'
sys.path.insert(0, str(HERE.parent / 'v152-sim-e2e'))
from run import ROUTES, call, options, refs, service


def empty_facts(reply):
    return all(not row.get('facts') and not row.get('order') and not row.get('claim')
               for row in [reply, *(reply.get('parts') or [])])


def public_without_answer(reply):
    placeholders = {'knowledge_product_id': None, 'knowledge_variant': None,
                    'field': None, 'answer_value': None, 'answer_unit': ''}
    for row in [reply, *(reply.get('parts') or [])]:
        if row.get('order') or row.get('claim'):
            return False
        if any(key not in placeholders or value != placeholders[key]
               for key, value in (row.get('facts') or {}).items()):
            return False
    return not refs(reply)


def run(host, out):
    panel = (HERE / 'panel.json').read_bytes()
    if sha256(panel).hexdigest() != PIN:
        raise ValueError('Scenario panel differs from its original seal')
    panel = json.loads(panel)
    out.mkdir(parents=True, exist_ok=False)
    results = []

    def record(key, reply, **checks):
        results.append(dict(id=key, checks=checks, passed=all(checks.values()), reply=reply))

    with service(host, out, None) as (url, tokens):
        orders = {}
        for case in panel['order_reads']:
            data = {'question': case['text']}
            if 'as_of' in case:
                data['as_of'] = case['as_of']
            code, reply = call(url, '/api/commerce/chat', data, tokens.get(case.get('actor')))
            orders[case['id']] = (code, reply)
            facts = reply.get('facts', {})
            missing = set(reply.get('missing') or ()) | {
                field for p in reply.get('parts', ()) for field in (p.get('missing') or ())
            }
            record(case['id'], reply, http=code == case['http'],
                   facts=all(facts.get(k) == v for k, v in case.get('facts', {}).items()),
                   absent=not set(case.get('absent', ())) & facts.keys(),
                   missing='missing' not in case or case['missing'] in missing,
                   empty=not case.get('empty') or empty_facts(reply), public_citations=not refs(reply))
        record('ownership-unobservable', {}, same=orders['foreign-compound'] == orders['unknown-compound'])

        for case in panel['public_scenarios']:
            code, page = call(url, '/api/public-page-selection', {'public_sku': case['sku']})
            for route in ROUTES:
                text = case['text']
                payload = {'messages': [{'role':'user', 'content':text}]} if route == ROUTES[0] else {'question':text}
                payload['page_selection'] = page['page_selection']
                http, reply = call(url, route, payload)
                labels = [a['label'].casefold() for a in options(reply)]
                blocked = case.get('blocked_labels', [])
                record(case['id'] + route, reply, http=code == http == 200,
                       private_or_unrequested=public_without_answer(reply),
                       source_scope=not any(word.casefold() in label for word in blocked for label in labels))

        endpoint = '/api/commerce/after-sales/claims'
        token = tokens['CUST001']
        application = panel['claim']
        code, reply = call(url, endpoint, application, token)
        created = reply.get('claim', {})
        record('claim-create', reply, created=code == 201 and created.get('status') == 'submitted')
        if created:
            retry_code, retry = call(url, endpoint, application, token)
            record('claim-identical-retry', retry, same=retry_code == 200 and retry.get('claim') == created)
            changed_code, changed = call(url, endpoint, {**application, 'quantity': 2}, token)
            record('claim-changed-retry', changed, conflict=changed_code == 409 and 'claim' not in changed)
            address = f"{endpoint}/{created['id']}/cancel"
            cancel = dict(expected_revision=created['revision'], request_id='v153-claim-cancel')
            foreign_code, foreign = call(url, address, cancel, tokens['CUST002'])
            record('claim-foreign-cancel', foreign, protected=foreign_code == 404 and empty_facts(foreign))
            stale_code, stale = call(url, address, {**cancel, 'expected_revision': created['revision'] + 1}, token)
            record('claim-stale-revision', stale, conflict=stale_code == 409 and empty_facts(stale))
            cancel_code, cancelled = call(url, address, cancel, token)
            final = cancelled.get('claim', {})
            record('claim-owner-cancel', cancelled, cancelled=cancel_code == 200 and final.get('status') == 'cancelled'
                   and final.get('revision') == created['revision'] + 1)
            retry_code, retry = call(url, address, cancel, token)
            record('claim-cancel-retry', retry, same=retry_code == 200 and retry.get('claim') == final)

    summary = dict(panel_sha256=PIN, total=len(results), passed=sum(r['passed'] for r in results),
                   failed=[r['id'] for r in results if not r['passed']])
    for name, data in (('summary', summary), ('trace', results)):
        (out/f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(summary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--host', type=Path, default=HERE)
    args = parser.parse_args()
    run(args.host.resolve(), args.out.resolve())
