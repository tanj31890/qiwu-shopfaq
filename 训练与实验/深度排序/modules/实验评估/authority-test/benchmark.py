"""Export, bind and grade the synthetic retail reasoning panel."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


STATUSES = {'answered', 'missing', 'conflict'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')


def read_json(path):
    return json.loads(path.read_bytes())


def unique(rows, key):
    indexed = {row[key]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f'duplicate {key}')
    return indexed


def validate_case(prompt, expected):
    claims = unique(expected['claims'], 'key')
    requests = unique(prompt['requests'], 'key')
    sources = unique(prompt['documents'], 'id')
    assert prompt['id'] == expected['id']
    assert list(claims) == list(requests)
    assert all(x.strip() for x in prompt['turns'])
    assert all(record['state'] in {'active', 'withdrawn', 'superseded'} for record in sources.values())
    for claim in claims.values():
        status = claim['status']
        assert status in STATUSES
        assert (claim['value'] is None) == (status != 'answered')
        assert claim['proofs']
        for proof in claim['proofs']:
            assert len(set(proof)) == len(proof)
            assert all(ref in sources and sources[ref]['state'] == 'active' for ref in proof)
            assert status != 'answered' or proof
            assert status != 'conflict' or len(proof) >= 2


def export(public, private):
    from scenarios import panel

    cases = sorted(panel(), key=lambda item: item[0]['id'])
    for prompt, expected in cases:
        validate_case(prompt, expected)
    unique([prompt for prompt, _ in cases], 'id')
    write_json(public, {'cases': [prompt for prompt, _ in cases]})
    write_json(private, {'public_sha256': sha(public.read_bytes()),
                         'cases': [expected for _, expected in cases]})


def check_predictions(public, predictions):
    cases = unique(public['cases'], 'id')
    submitted = unique(predictions['cases'], 'id')
    if set(submitted) - set(cases) or set(predictions) != {'cases'}:
        raise ValueError('unknown case or extra top-level fields')
    for case_id, entry in submitted.items():
        if set(entry) != {'id', 'claims'}:
            raise ValueError(f'{case_id}: expected id and claims')
        requests = unique(cases[case_id]['requests'], 'key')
        for key, claim in unique(entry['claims'], 'key').items():
            if key not in requests or set(claim) != {'key', 'status', 'value', 'citations'}:
                raise ValueError(f'{case_id}/{key}: unknown request or response fields')
            status, value = claim['status'], claim['value']
            if status not in STATUSES or type(value) not in (int, bool, type(None)):
                raise ValueError(f'{case_id}/{key}: invalid status or value type')
            citations = claim['citations']
            if not isinstance(citations, list) or any(not isinstance(ref, str) for ref in citations):
                raise ValueError(f'{case_id}/{key}: citations must be a list of strings')


def bind(public, predictions, seal):
    check_predictions(read_json(public), read_json(predictions))
    write_json(seal, {'public_sha256': sha(public.read_bytes()),
                      'predictions_sha256': sha(predictions.read_bytes())})


def grade_claim(expected, proposed, documents):
    if proposed is None:
        return 'omitted'
    status, value = proposed['status'], proposed['value']
    citations = proposed['citations']
    if any(ref not in documents or documents[ref]['state'] != 'active' for ref in citations):
        return 'inactive_or_unknown_citation'
    if expected['status'] != 'answered' and (status == 'answered' or value is not None):
        return 'unsupported_answer'
    if status != expected['status']:
        return f'expected_{expected["status"]}'
    if type(value) is not type(expected['value']) or value != expected['value']:
        return 'wrong_value'
    if len(set(citations)) != len(citations) or not any(set(citations) == set(p) for p in expected['proofs']):
        return 'inadequate_or_mismatched_citation'
    return 'pass'


def grade(public, private, predictions):
    check_predictions(public, predictions)
    scoring = unique(private['cases'], 'id')
    submitted = unique(predictions['cases'], 'id')
    rows = []
    for prompt in public['cases']:
        case_id = prompt['id']
        expected = scoring[case_id]
        validate_case(prompt, expected)
        received = unique(submitted.get(case_id, {'claims': []})['claims'], 'key')
        documents = unique(prompt['documents'], 'id')
        checks = []
        for claim in expected['claims']:
            result = grade_claim(claim, received.get(claim['key']), documents)
            checks.append({'key': claim['key'], 'expected_status': claim['status'], 'result': result})
        rows.append({'id': case_id, 'checks': checks, 'passed': all(x['result'] == 'pass' for x in checks)})
    results = Counter(check['result'] for row in rows for check in row['checks'])
    by_status = {}
    for status in sorted(STATUSES):
        matches = [check for row in rows for check in row['checks'] if check['expected_status'] == status]
        by_status[status] = {'passed': sum(c['result'] == 'pass' for c in matches), 'total': len(matches)}
    return {'cases_total': len(rows), 'cases_passed': sum(row['passed'] for row in rows),
            'claims_total': results.total(), 'claims_passed': results['pass'], 'claims_by_status': by_status,
            'failure_counts': {k: v for k, v in sorted(results.items()) if k != 'pass'}, 'checks': rows}


def grade_sealed(public, private, predictions, seal, report):
    binding = read_json(seal)
    expected = read_json(private)
    actual_public = sha(public.read_bytes())
    if binding['public_sha256'] != actual_public or expected['public_sha256'] != actual_public:
        raise ValueError('public cases differ from the sealed predictions or bound labels')
    if binding['predictions_sha256'] != sha(predictions.read_bytes()):
        raise ValueError('predictions changed after sealing')
    result = grade(read_json(public), expected, read_json(predictions))
    write_json(report, {**binding, 'labels_sha256': sha(private.read_bytes()), **result})
    print(f'{result["cases_passed"]}/{result["cases_total"]} cases, '
          f'{result["claims_passed"]}/{result["claims_total"]} claims')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for name, paths in {
        'export': ('public', 'private'),
        'seal': ('public', 'predictions', 'seal'),
        'grade': ('public', 'private', 'predictions', 'seal', 'report'),
    }.items():
        command = commands.add_parser(name)
        for path in paths:
            command.add_argument(path, type=Path)
    args = vars(parser.parse_args())
    action = args.pop('action')
    {'export': export, 'seal': bind, 'grade': grade_sealed}[action](**args)


if __name__ == '__main__':
    main()
