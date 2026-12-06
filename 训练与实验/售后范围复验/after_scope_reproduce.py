"""Build and replay the portable CPU experiment for v169 after-sales scope."""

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
    members['README.md']='''# ShopFAQ v169 售后范围续训复验

本包提供独立训练、校准和盲测语料、续训起点、源程序及参考实验报告。`environment.json` 记录参考 CPU 环境。`encoder.json` 固定基座的提交和文件摘要。

解压后，在已安装参考依赖的 Python 3.12 环境运行 `python -B after_scope_reproduce.py run --encoder 本地中文BGE目录`。程序先校验全部输入，再离线续训并重跑 160 条盲测。基座目录须包含 `encoder.json` 列出的文件。

结果写入 `work/v169-recovery/after-scope-report.json`，并用 `reproduction-result.json` 报告指标和权重摘要的对比。参考指标有差异时程序返回失败；不同平台产生的权重逐字节差异单独列出。用户数据均为模拟话术，不需要店铺账号。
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
