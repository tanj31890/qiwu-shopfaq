"""Run the model once across both frozen panels and score them separately."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from panels import HERE,core,coverage,export_public,load,previous,public_digests


def checked(companion):
    public = load(companion)
    audit = core.read(HERE/'audit.json')
    locked = {k:v['seal_sha256'] for k,v in audit['panels'].items()}
    observed = {k:v['seal_sha256'] for k,v in public.items()}
    if not audit['disjoint'] or audit['labels_read'] or locked!=observed or audit['public_files']!=public_digests(public):
        raise ValueError('Unexpected model-test partition or public input')
    return public,locked


def receipt(predictions,panel_seals,pins):
    return dict(predictions_sha256=core.digest(predictions),panel_seals=panel_seals,public_files=pins,
                runner_sha256=core.digest(Path(__file__)),coverage_sha256=core.digest(Path(previous.coverage.__code__.co_filename)))


def fit_manifest():
    return core.read(HERE/'dataset/receipt.json')


def predict(args):
    public,seals = checked(args.companion)
    if args.out.exists() or args.receipt.exists() or args.out.resolve()==args.receipt.resolve():
        raise ValueError('Prediction and receipt paths must be distinct and new')
    fit = fit_manifest()
    if core.read(args.data/'receipt.json')!=fit:
        raise ValueError('Expected the sealed v165 fit publication')
    count = fit['rows']['train']['total']
    run = core.read(args.candidate.with_name('training.json'))
    if run['train_groups']!=count or run['optimizer_steps']!=2*((count+23)//24):
        raise ValueError('Expected a completed v165 run')
    previous.v163.validate_files(args.base,[args.incumbent,args.candidate])
    with TemporaryDirectory(dir=args.out.parent,prefix='shopfaq-public-tests-') as temp:
        folder = Path(temp)
        export_public(public,folder)
        core.predict(SimpleNamespace(**dict(vars(args),panel=folder)))
    core.write(args.receipt,receipt(args.out,seals,public_digests(public)))


def assess(cases,labels,arms):
    metrics = core.assess(cases,labels,arms)
    evidence = coverage(cases,labels,arms)
    metrics['standard_shadow_quality_passed'] = metrics['shadow_quality_passed']
    metrics['shadow_quality_passed'] &= evidence['candidate']['click_options']['overall']['unsafe']==0
    return dict(metrics,all_field_authority=evidence)


def grade(args):
    public,seals = checked(args.companion)
    pins = public_digests(public)
    frozen = core.read(args.receipt)
    if frozen!=receipt(args.predictions,seals,pins):
        raise ValueError('Prediction output changed or uses a different public panel')
    scored = core.read(args.predictions)
    if (scored['data']!=fit_manifest()['files'] or scored['public_pins']!=pins or
            scored['code_sha256']!=core.digest(Path(core.__file__))):
        raise ValueError('Model evaluation used unexpected training or inference inputs')
    labelled = load(args.companion,with_labels=True)
    cases = [case for r in labelled.values() for case in r['cases']]
    labels = {key:value for r in labelled.values() for key,value in r['labels'].items()}
    arms = scored['arms']
    pooled = assess(cases,labels,arms)
    breakdown = {}
    for name,panel in labelled.items():
        sub = {arm:{**r,'rows':{key:r['rows'][key] for key in panel['labels']}}
               for arm,r in arms.items()}
        breakdown[name] = assess(panel['cases'],panel['labels'],sub)
    core.write(args.out,dict(pooled=pooled,panels=breakdown,receipt=frozen,
                              labels_sha256={k:v['labels_sha256'] for k,v in labelled.items()},
                              public_activation=False))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command',required=True)
    run,score = sub.add_parser('predict'),sub.add_parser('grade')
    for parser,names in ((run,'base data incumbent candidate out receipt'),(score,'predictions receipt out')):
        parser.add_argument('--companion',type=Path,default=HERE/'companion')
        for key in names.split():
            parser.add_argument('--'+key,type=Path,required=True)
    run.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    args = p.parse_args()
    {'predict':predict,'grade':grade}[args.command](args)
