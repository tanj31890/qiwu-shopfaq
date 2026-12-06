"""Run the final model panel with separate, sealed prediction and scoring inputs."""

import argparse
import importlib.util
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from adapter_validation import validate_files


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
PANEL = WORK/'v163-data'
spec = importlib.util.spec_from_file_location('v161_postflight',WORK/'v161-training/postflight.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)


def checked_panel(folder):
    stamp = previous.digest(PANEL/'seal.json')
    if previous.digest(folder/'seal.json')!=stamp:
        raise ValueError('Expected the newly authored v163 model-only panel')
    return stamp


def receipt(pins, predictions, panel):
    return {'prediction_sha256':previous.digest(predictions),'panel_seal_sha256':panel,
            'public_files':pins,'runner_sha256':previous.digest(Path(__file__))}


def verify_receipt(record, predictions, panel):
    if any(record[key]!=value for key,value in receipt(record['public_files'],predictions,panel).items()):
        raise ValueError('Prediction output or runner changed after recording its receipt')


def predict(args):
    panel = checked_panel(args.panel)
    if args.out.exists() or args.receipt.exists() or args.out.resolve()==args.receipt.resolve():
        raise ValueError('Prediction and receipt paths must be distinct and new')
    report = previous.read(args.candidate.with_name('training.json'))
    publish = previous.read(args.data/'receipt.json')
    tally = publish['rows']['train']
    groups = tally['from_v161']+tally['added']
    if report['train_groups']!=groups or report['optimizer_steps']!=2*((groups+23)//24):
        raise ValueError('Expected the completed v163 fixed-budget training receipt')
    validate_files(args.base,[args.incumbent,args.candidate])
    with TemporaryDirectory(dir=args.out.parent,prefix='shopfaq-public-panel-') as name:
        directory = Path(name)
        for filename in ('cases.jsonl','catalogue.json','seal.json'):
            shutil.copyfile(args.panel/filename,directory/filename)
        previous.predict(SimpleNamespace(**dict(vars(args),panel=directory)))
    output = previous.read(args.out)
    previous.write(args.receipt,receipt(output['public_pins'],args.out,panel))


def grade(args):
    panel = checked_panel(args.panel)
    record = previous.read(args.receipt)
    verify_receipt(record,args.predictions,panel)
    result = previous.read(args.predictions)
    if record['public_files']!=result['public_pins']:
        raise ValueError('Prediction receipt does not describe these public inputs')
    cases, _, pins = previous.load_panel(args.panel,labels=True)
    if result['public_pins']!={k:pins[k] for k in previous.FILES[:2]} or result['code_sha256']!=previous.digest(Path(previous.__file__)):
        raise ValueError('Predictions have different inputs or model scoring code')
    raw = previous.lines(args.panel/'labels.jsonl')
    labels = {r['id']:r for r in raw}
    if len(labels)!=len(raw):
        raise ValueError('Repeated evaluation label')
    scores = previous.assess(cases,labels,result['arms'])
    previous.write(args.out,dict(scores,protocol='v163 new product-family model panel',
                                 prediction_receipt_sha256=previous.digest(args.receipt),
                                 predictions_sha256=record['prediction_sha256'],labels_sha256=pins['labels.jsonl'],
                                 panel_seal_sha256=panel))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command',required=True)
    run, score = sub.add_parser('predict'),sub.add_parser('grade')
    for subparser,keys in ((run,('base','data','panel','incumbent','candidate','out','receipt')),
                           (score,('panel','predictions','receipt','out'))):
        for key in keys:
            subparser.add_argument('--'+key,type=Path,required=True)
    run.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    args = p.parse_args()
    {'predict':predict,'grade':grade}[args.command](args)
