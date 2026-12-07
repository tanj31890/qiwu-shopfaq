"""Verify scoring, evidence provenance, and tamper rejection with synthetic responses."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark import bind, export, grade, grade_sealed, read_json, write_json


def reference_predictions(labels):
    return {'cases': [{'id': case['id'], 'claims': [
        {'key': x['key'], 'status': x['status'], 'value': x['value'], 'citations': x['proofs'][0]}
        for x in case['claims']]} for case in labels['cases']]}


def demonstrate():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        public, private = root / 'public.json', root / 'private.json'
        predictions, seal, report = (root / name for name in ('predictions.json', 'seal.json', 'report.json'))
        export(public, private)
        input_rows, labels = read_json(public), read_json(private)
        reference = reference_predictions(labels)
        write_json(predictions, reference)
        bind(public, predictions, seal)
        grade_sealed(public, private, predictions, seal, report)
        assert read_json(report)['claims_passed'] == 32
        assert read_json(report)['cases_passed'] == 16

        candidates = deepcopy(reference)
        by_name = {row['scenario']: indexed for indexed, row in enumerate(labels['cases'])}
        changes = [
            ('JNP-withdrawal', 0, {'status': 'answered', 'value': True, 'citations': ['JNP-4']}),
            ('JNP-exact-mating', 0, {'value': 1}),
            ('QMD-equivalent', 0, {'citations': ['QMD-1']}),
            ('QMD-conflict', 0, {'status': 'answered', 'value': 120, 'citations': ['QMD-1']}),
            ('YGC-conditions-mismatch', 0, {'status': 'conflict', 'citations': ['YGC-1', 'YGC-3']}),
            ('YGC-current-correction', 1, {'value': True, 'citations': ['YGC-1']}),
            ('FLK-incompatible', 1, {'value': 7}),
            ('MXK-unknown-connector', 0, {'status': 'answered', 'value': True, 'citations': ['MXK-3', 'MXK-4']}),
        ]
        for name, at, change in changes:
            candidates['cases'][by_name[name]]['claims'][at].update(change)
        candidates['cases'][by_name['FLK-unconfirmed']]['claims'].pop()
        result = grade(input_rows, labels, candidates)
        assert result['claims_passed'] == 23 and result['cases_passed'] == 7
        assert result['failure_counts'] == {
            'expected_missing': 1, 'inactive_or_unknown_citation': 2, 'inadequate_or_mismatched_citation': 1,
            'omitted': 1, 'unsupported_answer': 2, 'wrong_value': 2,
        }
        with predictions.open('ab') as stream:
            stream.write(b' ')
        try:
            grade_sealed(public, private, predictions, seal, root / 'tampered.json')
        except ValueError as error:
            assert 'changed after sealing' in str(error)
        else:
            raise AssertionError('edited predictions were accepted')

        export(root / 'second-public.json', root / 'second-private.json')
        assert public.read_bytes() == (root / 'second-public.json').read_bytes()
        assert private.read_bytes() == (root / 'second-private.json').read_bytes()
        print('九项误判按预期扣分、改预测字节拒绝、两次导出逐字节一致。')


if __name__ == '__main__':
    demonstrate()
