"""Compare the three model arms under a whole-menu calibration threshold."""

import argparse
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from calibrate import calibrate
from authority_metrics import coverage,panel_oracle


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
_path = sys.path[:]
try:
    sys.path.insert(0,str(WORK/'v165-training'))
    spec = importlib.util.spec_from_file_location('v165_postflight',WORK/'v165-training/postflight.py')
    previous = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    from panels import load,public_digests,export_public
finally:
    sys.path[:] = _path
core = previous.core
COMPANION = WORK/'v165-training/companion'
CALIBRATION = HERE/'calibration'


def sealed_fit():
    return core.read(HERE/'dataset/receipt.json')


def calibration_rows(path,render,mask,axes):
    cases,catalogue,_ = core.load_panel(path,labels=True)
    raw = core.lines(path/'labels.jsonl')
    labels = {r['id']:r for r in raw}
    if len(labels)!=len(raw) or set(labels)!={r['id'] for r in cases}:
        raise ValueError('Unexpected calibration label IDs')
    expected = panel_oracle(cases,labels)
    cards,rows,groups = core.requested(cases,catalogue,render,mask,axes)
    result = []
    offset = 0
    for key,fields,originals in groups:
        offset += 1
        for field in fields:
            question,ids,_,task = rows[offset]
            selected = frozenset(item for item,ref in zip(ids,originals,strict=True) if ref in expected[key][2][field])
            result.append((question,ids,selected,task))
            offset += 1
    if offset!=len(rows):
        raise ValueError('Incomplete calibration group extraction')
    return result,cards


def run_models(args, folder, fit):
    sys.path.insert(0,str(WORK/'v160-training'))
    from build import AXES,masked
    from evaluate_scope import top_and_margin
    from train_entry import engine,use_null
    from peft import set_peft_model_state_dict
    from transformers import AutoModelForSequenceClassification,AutoTokenizer
    import torch

    cases,catalogue,pins = core.load_panel(folder)
    engine.use_null = use_null
    torch.set_num_threads(4)
    base = engine.metadata(args.base)
    if base!=core.read(WORK/'v151-maturity/bge.json')['files']:
        raise ValueError('Expected the pinned BGE base')
    for name in ('dev.jsonl','cards.json','descriptions.json'):
        if core.digest(args.data/name)!=fit['files'][name]:
            raise ValueError('The calibration inputs changed')
    tokenizer = AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    dev_cards = engine.catalogue(args.data)
    historical = [r for r in engine.prepare(args.data/'dev.jsonl',dev_cards) if r[3]=='v160_scope_proof']
    all_clicks,click_cards = calibration_rows(CALIBRATION,engine.render,masked,AXES)
    cards,rows,groups = core.requested(cases,catalogue,engine.render,masked,AXES)
    options = SimpleNamespace(device=args.device,length=256,eval_batch=4)
    data_v151 = core.read(WORK/'v151-maturity/dataset/receipt.json')['hashes']

    def margins(values):
        out = []
        for score,wanted,task in values:
            rank,margin = top_and_margin(score,task)
            out.append((margin,rank in wanted))
        return out

    result = {}
    for name,path in zip(core.ARMS,(None,args.incumbent,args.candidate),strict=True):
        checkpoint_pin = None
        if path is None:
            model = AutoModelForSequenceClassification.from_pretrained(args.base,local_files_only=True,num_labels=1).to(args.device)
        else:
            checkpoint_pin = core.digest(path)
            run = core.read(path.with_name('training.json'))
            state = torch.load(path,map_location='cpu',weights_only=True)
            cfg = state['config']
            if (cfg['files']!=(fit['files'] if name=='candidate' else data_v151) or cfg['base']!=base or cfg['rank']!=32 or
                    run['weights_sha256']!=checkpoint_pin or run['selected_step']!=state['step']):
                raise ValueError(f'Unexpected training origin or receipt: {name}')
            model = engine.model_for(args.base,32,args.device)
            if set_peft_model_state_dict(model,state['model']).unexpected_keys:
                raise ValueError(f'Unexpected adapter tensors: {name}')
        threshold,measure = calibrate(margins(engine.predict(model,historical,dev_cards,tokenizer,options)),
                                      margins(engine.predict(model,all_clicks,click_cards,tokenizer,options)))
        decisions = core.decisions(groups,engine.predict(model,rows,cards,tokenizer,options),threshold,top_and_margin)
        result[name] = dict(checkpoint_sha256=checkpoint_pin,threshold=threshold,calibration=measure,rows=decisions)
        del model
    core.write(args.out,dict(arms=result,public_pins=pins,data=fit['files'],
                             all_click_calibration_rows=len(all_clicks),legacy_calibration_rows=len(historical)))


def receipt(predictions,pins,seals):
    return dict(predictions_sha256=core.digest(predictions),public_files=pins,panel_seals=seals,
                calibration_seal_sha256=core.digest(CALIBRATION/'seal.json'),runner_sha256=core.digest(Path(__file__)),
                threshold_code_sha256=core.digest(HERE/'calibrate.py'),authority_code_sha256=core.digest(HERE/'authority_metrics.py'))


def assess(cases,labels,arms):
    main = core.assess(cases,labels,arms)
    checked = coverage(cases,labels,arms)
    main['standard_shadow_quality_passed'] = main['shadow_quality_passed']
    main['shadow_quality_passed'] &= checked['candidate']['click_options']['overall']['unsafe']==0
    return dict(main,all_field_authority=checked)


def predict(args):
    public,seals = previous.checked(COMPANION)
    fit = sealed_fit()
    if core.read(args.data/'receipt.json')!=fit or core.digest(CALIBRATION/'seal.json')!=fit['calibration_seal_sha256']:
        raise ValueError('The requested v166 fit/calibration inputs changed')
    if args.out.exists() or args.receipt.exists() or args.out.resolve()==args.receipt.resolve():
        raise ValueError('Expected distinct new output and receipt paths')
    count = fit['rows']['train']['total']
    trained = core.read(args.candidate.with_name('training.json'))
    if trained['train_groups']!=count or trained['optimizer_steps']!=2*((count+23)//24):
        raise ValueError('Expected the finalized v166 model receipt')
    previous.previous.v163.validate_files(args.base,[args.incumbent,args.candidate])
    with TemporaryDirectory(dir=args.out.parent,prefix='shopfaq-public-tests-') as directory:
        folder = Path(directory)
        export_public(public,folder)
        run_models(args,folder,fit)
    core.write(args.receipt,receipt(args.out,public_digests(public),seals))


def grade(args):
    public,seals = previous.checked(COMPANION)
    pins = public_digests(public)
    stamped = core.read(args.receipt)
    if stamped!=receipt(args.predictions,pins,seals):
        raise ValueError('Prediction, calibration or evaluator changed after locking')
    output = core.read(args.predictions)
    if output['public_pins']!=pins or output['data']!=sealed_fit()['files']:
        raise ValueError('Predicted model inputs differ from the release')
    scored = load(COMPANION,with_labels=True)
    cases = [r for p in scored.values() for r in p['cases']]
    labels = {key:value for p in scored.values() for key,value in p['labels'].items()}
    arms = output['arms']
    parts = {name:assess(panel['cases'],panel['labels'],{
        arm:{**value,'rows':{k:value['rows'][k] for k in panel['labels']}} for arm,value in arms.items()})
        for name,panel in scored.items()}
    core.write(args.out,dict(pooled=assess(cases,labels,arms),panels=parts,receipt=stamped,
                            calibration={name:r['calibration'] for name,r in arms.items()},public_activation=False))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command',required=True)
    perf,score = sub.add_parser('predict'),sub.add_parser('grade')
    for command,fields in ((perf,'base data incumbent candidate out receipt'),(score,'predictions receipt out')):
        for key in fields.split():
            command.add_argument('--'+key,type=Path,required=True)
    perf.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    args = p.parse_args()
    {'predict':predict,'grade':grade}[args.command](args)
