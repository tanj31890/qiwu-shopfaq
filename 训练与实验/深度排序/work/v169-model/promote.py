"""Issue a local field-order adapter only after training, panel and menu checks."""
import argparse
from collections import Counter
import gc
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import field_suggestions as lane


HERE = Path(__file__).resolve().parent
WORK = HERE.parent


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(value, output, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        output.write('\n')


def pins_for(run):
    return {name: lane.digest(run / name) for name in (
        'selected.pt', 'completion.json', 'predictions.json', 'prediction-receipt.json', 'grade.json')}


def approval_for(pins):
    return dict(scope=lane.SCOPE, approved=True, files_sha256=pins,
                runtime_sha256=lane.source_pin(), issuer_sha256=lane.digest(__file__),
                menu_check_sha256=lane.digest(HERE/'check_fields.py'))


def check_approval(actual, expected):
    if actual != expected or actual.get('approved') is not True:
        raise ValueError('Expected separate field-order release approval for these exact artifacts')


def check_reports(completed, predictions, grade, expected_pin, incumbent_pin):
    if (completed['weights_sha256'] != expected_pin or predictions['arms']['candidate']['checkpoint_sha256'] != expected_pin
            or predictions['arms']['incumbent']['checkpoint_sha256'] != incumbent_pin):
        raise ValueError('Graded arms differ from the verified training artifacts')
    if (grade['shadow_quality_passed'] is not True or grade['pooled']['shadow_quality_passed'] is not True
            or grade['quality_gate']['passed'] is not True or grade['public_activation'] is not False):
        raise ValueError('The official release grade has not passed its shadow gate')
    parts = grade['quality_gate']['comparisons']
    if set(parts) != {'pooled','primary','companion'} or any(x['passed'] is not True for x in parts.values()):
        raise ValueError('A per-panel nonregression check is missing')


def menu_grade(base, base_pins, selected):
    from check_fields import CASES, catalogue

    docs = catalogue()
    counts = {}
    for name, adapter in (('frozen', None), ('candidate', selected)):
        scorer = lane.offline_scorer(base, base_pins, adapter)
        by_product = Counter()
        for (product, condition), cases in CASES.items():
            fields = sorted({f for d in docs if d['status']=='active' and d['product']==product
                             and d['condition']==condition for f in d['fields']})
            for question, expected in cases:
                scores = scorer(fields, condition, question)
                first = min(zip(fields, scores), key=lambda pair:(-pair[1], pair[0]))[0]
                by_product[product] += int(first==expected)
        counts[name] = dict(by_product)
        del scorer
        gc.collect()
    # Retain the frozen public check's 21 correct top choices and avoid per-product loss.
    if (sum(counts['frozen'].values()) < 21 or
            any(counts['candidate'][k] < v for k,v in counts['frozen'].items())):
        raise ValueError('The release failed the live comparison menu replay')
    return counts


def issue(args):
    if args.out.exists():
        raise FileExistsError(args.out)
    run = args.run.resolve()
    pins = pins_for(run)
    expected = approval_for(pins)
    check_approval(read(args.approval), expected)
    sys.path.insert(0, str(WORK/'v169-training'))
    import postflight

    base_pins = lane.verify_base(args.base)
    plan = postflight.plan(SimpleNamespace(base=args.base, adapter=args.incumbent, data=postflight.DATA))
    guard = postflight.load('v169_completion_for_field_issuance', postflight.GUARD)
    completed = guard.verify_run(run, plan, postflight.DATA)
    if completed != read(run/'completion.json'):
        raise ValueError('The training completion receipt is stale')
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        root = Path(tmp)
        receipt = run/'prediction-receipt.json'
        predictions = run/'predictions.json'
        grade_path = run/'grade.json'
        verified_path = root/'official.json'
        postflight.evaluator().grade(SimpleNamespace(predictions=predictions, receipt=receipt, out=verified_path))
        if read(verified_path) != read(grade_path):
            raise ValueError('Supplied grade differs from the current official scoring')
        check_reports(completed, read(predictions), read(verified_path), pins['selected.pt'], lane.digest(args.incumbent))
        bundle = root/'release'
        bundle.mkdir()
        selected = bundle/'selected.pt'
        shutil.copyfile(run/'selected.pt', selected)
        if lane.digest(selected) != pins['selected.pt']:
            raise ValueError('Selected weights changed during issuance')
        results = menu_grade(args.base, base_pins, selected)
        if pins != pins_for(run) or read(args.approval) != expected:
            raise ValueError('Approval or run artifacts changed during issuance')
        write(bundle/'manifest.json', dict(scope=lane.SCOPE, base=base_pins, runtime_sha256=lane.source_pin(),
              weights_sha256=pins['selected.pt'], approval_sha256=lane.digest(args.approval),
              files_sha256=pins, plan_sha256=plan['config_sha256'], menu_correct_by_product=results))
        os.rename(bundle, args.out)
    return lane.digest(args.out/'manifest.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    describe = sub.add_parser('inputs', help='Inspect the required approval pins without granting approval')
    publish = sub.add_parser('issue')
    describe.add_argument('--run', type=Path, required=True)
    for key in ('base','incumbent','run','approval','out'):
        publish.add_argument('--'+key, type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'inputs':
        document = approval_for(pins_for(args.run))
        document['approved'] = False
        print(json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2))
    else:
        print(issue(args))
