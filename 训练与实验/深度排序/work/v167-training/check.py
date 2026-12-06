"""Check the candidate plan and evaluation wiring without a GPU or held-out labels."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from plan import authorize, core, DATA, describe, OLD, WORK
from postflight import evaluator


def denies(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError('Expected the changed run to be rejected')


def checks():
    fit = core.read(OLD/'dataset/receipt.json')
    base_fixture = dict(data=fit['files'], recipe=core.RECIPE,
                        base='fixture-only', weights_sha256='fixture-only', config_sha256='fixture-only',
                        calibration_seal_sha256=fit['calibration_seal_sha256'],
                        model_panel_seals={name:p['seal_sha256'] for name,p in core.read(OLD/'audit.json')['panels'].items()})
    eligible = describe(base_fixture, DATA)
    assert eligible['update_budget'] == 4456
    assert eligible['recipe'][eligible['recipe'].index('--eval-every')+1] == '2228'
    pin = eligible['config_sha256']
    expected = dict(eligible)
    expected.pop('config_sha256')
    assert sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest() == pin
    receipt = dict(scope='shopfaq-v167-final-training', user_approved=True, config_sha256=pin, expires_at_epoch=3700)
    assert authorize(receipt, pin, 2900, 1100) == 1500
    denies(lambda:authorize(dict(receipt,scope='shopfaq-v166-final-training'),pin,2900,1100))
    denies(lambda:authorize(dict(receipt,user_approved=False),pin,2900,1100))
    denies(lambda:authorize(receipt,'other',2900,1100))
    denies(lambda:authorize(receipt,pin,1200,1100))
    denies(lambda:describe(dict(base_fixture,model_panel_seals={}),DATA))

    runner = evaluator()
    frozen = runner.sealed_fit()
    assert frozen['files'] == eligible['data']
    source = WORK/'v167-data/disjointness.json'
    stamp = runner.receipt(source, {}, {})
    assert stamp['fit_receipt_sha256'] == eligible['fit_receipt_sha256']
    assert stamp['completion_guard_sha256'] == eligible['files']['v167-trainfix/completion.py']
    assert stamp['release_runner_sha256'] == eligible['files']['v167-training/postflight.py']
    _path = sys.path[:]
    try:
        sys.path.insert(0,str(WORK/'v160-training'))
        from build import AXES,masked
        public, _ = runner.previous.checked(runner.COMPANION)
        with TemporaryDirectory() as folder:
            path = Path(folder)
            runner.export_public(public, path)
            cases, catalogue, _ = runner.core.load_panel(path)
            _, rows, groups = runner.core.requested(cases, catalogue, lambda turns, focus: focus, masked, AXES)
    finally:
        sys.path[:] = _path
    assert len(groups) == 256 and len(rows) - len(groups) == 536
    return dict(step_budget=eligible['update_budget'], fit_total=frozen['rows']['train']['total'],
                public_cases=len(groups), visible_candidates=len(rows)-len(groups), approval_rejections=4,
                source_stamps_verified=True, blind_labels_read=False, full_warm_start_examined=False)


if __name__ == '__main__':
    print(json.dumps(checks(), sort_keys=True))
