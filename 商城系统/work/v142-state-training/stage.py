"""Stage fixed official Chinese RBT3 weights using bounded, resumable HTTP ranges."""
import json
from pathlib import Path
import sys
from urllib.request import urlopen

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'v141-training'))
from protocol import digest
from stage_qwen import ranged

MODEL='hfl/rbt3'
REV='0aa0527ff4170f29e1dfd3eb6ef60dc67e1bf75c'
FILES={'config.json','pytorch_model.bin','special_tokens_map.json','tokenizer.json','tokenizer_config.json','vocab.txt','added_tokens.json'}

def main(target):
    target.mkdir(parents=True,exist_ok=True)
    with urlopen(f'https://huggingface.co/api/models/{MODEL}/revision/{REV}?blobs=true',timeout=35) as response:
        book=json.load(response)
    if book['sha']!=REV:
        raise ValueError('Unexpected revision')
    verified={}
    for r in book['siblings']:
        name=r['rfilename']
        if name not in FILES:
            continue
        dest=target/name
        expected=r.get('lfs',{}).get('sha256')
        staging=dest.with_suffix(dest.suffix+'.stage')
        if not dest.is_file() or dest.stat().st_size!=r['size'] or expected and digest(dest)!=expected:
            url=f'https://huggingface.co/{MODEL}/resolve/{REV}/{name}?download=true'
            partial=None
            if expected:
                partial=ranged(url,staging,r['size'])
            else:
                with urlopen(url,timeout=50) as response:
                    staging.write_bytes(response.read())
            if staging.stat().st_size!=r['size'] or expected and digest(staging)!=expected:
                raise ValueError(f'Bad staged file: {name}')
            staging.replace(dest)
            if partial:
                for segment in partial.iterdir():
                    segment.unlink()
                partial.rmdir()
        verified[name]=digest(dest)
        print(name,dest.stat().st_size,flush=True)
    if verified.keys()!=FILES:
        raise ValueError('Missing model files')
    (target/'model-manifest.json').write_text(json.dumps(dict(model=MODEL,revision=REV,files=verified),indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    main(Path(sys.argv[1]))
