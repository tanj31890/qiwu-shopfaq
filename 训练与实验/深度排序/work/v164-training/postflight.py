"""Predict on the locked v163 panel and audit all possible field clicks after scoring."""

import argparse
import importlib.util
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import sys

from authority_metrics import coverage


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
_saved_path = sys.path[:]
try:
    sys.path.insert(0,str(WORK/'v163-training'))
    spec = importlib.util.spec_from_file_location('v163_postflight',WORK/'v163-training/postflight.py')
    v163 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v163)
finally:
    sys.path[:] = _saved_path
core = v163.previous


def receipt(predictions,pins,panel):
    return {'prediction_sha256':core.digest(predictions),'public_files':pins,'panel_seal_sha256':panel,
            'runner_sha256':core.digest(Path(__file__)),'coverage_sha256':core.digest(HERE/'authority_metrics.py')}


def manifest():
    return core.read(HERE/'dataset/receipt.json')


def predict(args):
    panel = v163.checked_panel(args.panel)
    if (args.out.exists() or args.receipt.exists() or args.out.resolve()==args.receipt.resolve()):
        raise ValueError('Prediction and receipt paths must be distinct and new')
    expected = manifest()
    if core.read(args.data/'receipt.json')!=expected:
        raise ValueError('Expected the frozen v164 data publication')
    groups = expected['rows']['train']['total']
    completed = core.read(args.candidate.with_name('training.json'))
    if completed['train_groups']!=groups or completed['optimizer_steps']!=2*((groups+23)//24):
        raise ValueError('Expected a completed v164 run')
    v163.validate_files(args.base,[args.incumbent,args.candidate])
    with TemporaryDirectory(dir=args.out.parent,prefix='shopfaq-public-panel-') as temp:
        folder = Path(temp)
        for filename in ('cases.jsonl','catalogue.json','seal.json'):
            shutil.copyfile(args.panel/filename,folder/filename)
        core.predict(SimpleNamespace(**dict(vars(args),panel=folder)))
    result = core.read(args.out)
    core.write(args.receipt,receipt(args.out,result['public_pins'],panel))


def grade(args):
    panel = v163.checked_panel(args.panel)
    report = core.read(args.predictions)
    locked = core.read(args.receipt)
    if locked!=receipt(args.predictions,report['public_pins'],panel) or report['data']!=manifest()['files']:
        raise ValueError('Prediction receipt or training data does not match the release')
    cases,_,pins = core.load_panel(args.panel,labels=True)
    if report['public_pins']!={k:pins[k] for k in core.FILES[:2]} or report['code_sha256']!=core.digest(Path(core.__file__)):
        raise ValueError('Unexpected public panel input or model scoring code')
    raw = core.lines(args.panel/'labels.jsonl')
    labels = {r['id']:r for r in raw}
    if len(labels)!=len(raw):
        raise ValueError('Repeated model label')
    metrics = core.assess(cases,labels,report['arms'])
    additional = coverage(cases,labels,report['arms'])
    metrics['standard_shadow_quality_passed'] = metrics['shadow_quality_passed']
    metrics['shadow_quality_passed'] &= additional['candidate']['click_options']['overall']['unsafe']==0
    core.write(args.out,dict(metrics,all_field_authority=additional,panel_seal_sha256=panel,
                             predictions_sha256=locked['prediction_sha256'],labels_sha256=pins['labels.jsonl']))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command',required=True)
    pred,score = sub.add_parser('predict'),sub.add_parser('grade')
    for parser,names in ((pred,'base data panel incumbent candidate out receipt'),(score,'panel predictions receipt out')):
        for key in names.split():
            parser.add_argument('--'+key,type=Path,required=True)
    pred.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    args = p.parse_args()
    {'predict':predict,'grade':grade}[args.command](args)
