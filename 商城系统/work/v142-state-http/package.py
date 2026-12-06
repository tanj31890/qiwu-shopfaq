"""Package the v140 runtime overlay separately from authors' offline evaluation."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED,ZipFile,ZipInfo

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent


def pack(path,files):
    hashes={}
    with ZipFile(path,"x",compression=ZIP_DEFLATED) as z:
        def write(name,blob):
            info=ZipInfo(name,(2026,11,26,0,0,0))
            info.compress_type=ZIP_DEFLATED
            info.external_attr=0o644<<16
            z.writestr(info,blob)
        for f in sorted(set(files)):
            name=f.relative_to(ROOT).as_posix()
            raw=f.read_bytes()
            hashes[name]=sha256(raw).hexdigest()
            write(name,raw)
        write(path.stem+"-sha256.json",(json.dumps(hashes,indent=2,sort_keys=True)+"\n").encode())
    with ZipFile(path) as z:
        assert not z.testzip() and all(sha256(z.read(k)).hexdigest()==v for k,v in hashes.items())
    return dict(file=path.name,files=len(hashes),sha256=sha256(path.read_bytes()).hexdigest(),bytes=path.stat().st_size)


if __name__=="__main__":
    out=Path(sys.argv[1]).resolve()
    out.mkdir(exist_ok=False)
    v141=HERE.parent/"v141-model-http"
    runtime=[HERE/f for f in ("README.md","host.py","ground_state.py","state_wire.py")]+[v141/"candidate_text.py",v141/"rank_client.py"]
    verify=[HERE/f for f in ("verify.py","report.py","controls.py","acceptance.json","package.py")]+[v141/"replay.py"]
    for d in ("release-controls","release-fresh","release-historical","release-independent"):
        verify.extend(f for f in (HERE/d).rglob("*") if f.is_file() and f.suffix in (".json",".jsonl"))
    verify.extend(f for f in (v141/"evaluation-only").rglob("*") if f.is_file())
    verify.extend(v141/(s+"-off")/"responses.jsonl" for s in ("historical","independent"))
    fresh=HERE.parent/"v141-data/new-independent"
    verify.extend([fresh/"cases.json",fresh/"freeze.json",fresh/"v140-baseline/score.json"])
    result=[pack(out/"ShopFAQ-v142-state-http.zip",runtime),pack(out/"ShopFAQ-v142-state-checks.zip",verify)]
    (out/"manifest.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result))
