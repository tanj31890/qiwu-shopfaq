"""Exercise the revised trainer and resume guard with a real four-step CPU fixture."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import torch
from transformers import BertConfig,BertForSequenceClassification,BertTokenizerFast

from completion import config_for,inherited


HERE=Path(__file__).resolve().parent
RECIPE='--rank 2 --length 128 --batch 2 --epochs 2 --lr 0.0002 --seed 148 --negatives 8 --eval-every 2 --eval-batch 4 --checkpoint-every 1'.split()


def run(root):
    base,data=(root/name for name in ('base','data'))
    base.mkdir();data.mkdir()
    torch.manual_seed(169)
    (base/'vocab.txt').write_text('[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\nwidth\nsize\n',encoding='utf8')
    BertTokenizerFast(vocab_file=str(base/'vocab.txt')).save_pretrained(base)
    cfg=BertConfig(vocab_size=7,hidden_size=16,intermediate_size=24,num_hidden_layers=1,
                   num_attention_heads=2,num_labels=1)
    BertForSequenceClassification(cfg).save_pretrained(base)
    (data/'cards.json').write_text('{"a":"width","b":"size"}',encoding='utf8')
    (data/'descriptions.json').write_text('{}',encoding='utf8')
    rows=[dict(turns=['型号 FOO-12','修订 R2','谢谢','先等等','啊好的',q],focus=q,
               ids=['a','b'],gold=gold,scenario='v160_scope_proof')
          for q,gold in [('width',['a']),('size',['b']),('size',[]),('width',[])]]
    body=''.join(json.dumps(row)+'\n' for row in rows)
    for name in ('train.jsonl','dev.jsonl'):
        (data/name).write_text(body,encoding='utf8')
    split,continuous=(root/name for name in ('split','continuous'))

    def train(out,*flags):
        cmd=[sys.executable,'-B',str(HERE/'train_entry.py'),'train','--base',str(base),'--data',str(data),
             '--out',str(out),'--threads','1','--device','cpu','--microbatch','1',*RECIPE,*flags]
        subprocess.run(cmd,check=True,stdout=sys.stderr)

    train(split,'--stop-step','2')
    train(split,'--resume')
    train(continuous)
    def read(out):
        return torch.load(out/'selected.pt',map_location='cpu',weights_only=True)
    a,b=read(split),read(continuous)
    assert a['model'].keys()==b['model'].keys() and all(torch.equal(t,b['model'][name]) for name,t in a['model'].items())
    cfg=a['config']
    plan=dict(recipe=RECIPE,update_budget=4,weights_sha256=None,data=cfg['files'],config_sha256='cpu-fixture')
    (split/'recipe.sha256').write_text(plan['config_sha256'],encoding='utf8')
    expected=config_for(plan,1,cfg['base'],'cpu')
    assert inherited.verify(split,plan,4,expected,'cpu')['optimizer_steps']==4
    try:
        inherited.verify(split,plan,4,dict(expected,entrypoint='legacy'), 'cpu')
    except ValueError:
        pass
    else:
        raise AssertionError('Legacy entrypoint was accepted for v169')
    (split/'selected.pt').write_bytes(b'interrupted')
    train(split,'--resume')
    assert inherited.read(split/'training.json')['session_steps']==0
    assert inherited.verify(split,plan,4,expected,'cpu')['optimizer_steps']==4
    return dict(device='cpu',steps=4,resumed_at=2,selected_tensors_bitwise_equal=True,
                wrong_history_entrypoint_rejected=True,reexport_additional_updates=0)


if __name__=='__main__':
    with TemporaryDirectory() as temp:
        print(json.dumps(run(Path(temp)),sort_keys=True))
