"""Build and replay the portable CPU experiment for after-sales scope recognition."""

import argparse
from hashlib import file_digest, sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import sys
from zipfile import ZIP_DEFLATED, ZipFile


SOURCES = (
    'train_after_scope.py','train_after_intent.py','train_after_evidence.py','train_claim_semantic.py',
    'claim_semantic.py','claim_current.py','train_claim_issue.py','claim_issue.py','train_claim_language.py',
    'claim_language.py','fit_route.py','boundary_model.py','boundary_intent.py',
    'after-intent-head.json','after-evidence-train.jsonl','after-intent-train.jsonl','after-scope-train.jsonl',
    'after-evidence-blind.jsonl','after-intent-blind.jsonl','after-scope-blind.jsonl',
)
ENCODER_FILES = ('config.json','model.safetensors','special_tokens_map.json','tokenizer_config.json','tokenizer.json','vocab.txt')
REPORT_FIELDS = ('count','baseline','model','ungated','correct_evidence_pairs','gate','scope_threshold','type_thresholds',
                 'eligible_for_read_only_trial')


def digest(path):
    with path.open('rb') as handle:
        return file_digest(handle,'sha256').hexdigest()


def json_bytes(data):
    return (json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode('utf8')


def build(output,encoder):
    here=Path(__file__).resolve().parent
    members={f'work/v169-recovery/{name}':(here/name).read_bytes() for name in SOURCES}
    members['reference-report.json']=(here/'after-scope-report.json').read_bytes()
    members['after_scope_reproduce.py']=Path(__file__).read_bytes()
    env={name:version(name) for name in ('torch','transformers','tokenizers','safetensors')}
    members['environment.json']=json_bytes(dict(python=platform.python_version(),platform=platform.system(),device='cpu',packages=env))
    members['encoder.json']=json_bytes(dict(repository='BAAI/bge-small-zh-v1.5',revision='7999e1d3359715c523056ef9478215996d62a620',
                                           files={name:digest(encoder/name) for name in ENCODER_FILES}))
    members['README.md']='''# 售后咨询范围识别

environment.json 给出 CPU 环境；encoder.json 列出编码器所需的文件。work 目录保存训练数据、盲测题和源程序，reference-report.json 给出对照结果。

解压后在本目录运行 `python after_scope_reproduce.py run --encoder 本地中文编码器目录`。程序对 160 道盲测题重新评分，结果写入 reproduction-result.json；metrics_match 表示本地指标是否与参考结果一致。
'''.encode('utf8')
    manifest={name:sha256(body).hexdigest() for name,body in members.items()}
    with ZipFile(output,'x',ZIP_DEFLATED,compresslevel=6) as archive:
        for name,body in members.items():
            archive.writestr(name,body)
        archive.writestr('SHA256.json',json_bytes(manifest))
    with ZipFile(output) as archive:
        assert set(archive.namelist())==set(manifest)|{'SHA256.json'}
        assert all(sha256(archive.read(name)).hexdigest()==signature for name,signature in manifest.items())
    print(output,digest(output),flush=True)


def run(encoder):
    root=Path(__file__).resolve().parent
    manifest=json.loads((root/'SHA256.json').read_bytes())
    for name,signature in manifest.items():
        if digest(root/name)!=signature:
            raise ValueError(f'Input changed: {name}')
    for name,signature in json.loads((root/'encoder.json').read_bytes())['files'].items():
        if digest(encoder/name)!=signature:
            raise ValueError(f'Encoder asset changed: {name}')
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',CUDA_VISIBLE_DEVICES='-1')
    source=root/'work/v169-recovery'
    sys.path.insert(0,str(source))
    import claim_semantic
    claim_semantic.BASE=encoder.resolve()
    from train_after_scope import fit,assess
    fit()
    assess()
    expected=json.loads((root/'reference-report.json').read_bytes())
    actual=json.loads((source/'after-scope-report.json').read_bytes())
    differences=[field for field in REPORT_FIELDS if expected[field]!=actual[field]]
    result=dict(metrics_match=not differences,differences=differences,
                checkpoint_sha256_matches=expected['head_sha256']==actual['head_sha256'],blind_sha256=actual['blind_sha256'])
    (root/'reproduction-result.json').write_bytes(json_bytes(result))
    print(result,flush=True)
    if differences:
        raise SystemExit(1)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('build','run'))
    parser.add_argument('--encoder',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.action=='build':
        if args.output is None:
            parser.error('build needs --output')
        build(args.output,args.encoder)
    else:
        run(args.encoder)
