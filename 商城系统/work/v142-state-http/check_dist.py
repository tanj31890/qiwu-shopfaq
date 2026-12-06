"""Replay from a fresh extraction of the three exact shipped archives."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
PRODUCT=HERE.parent.parent/"outputs/ShopFAQ-v140-本地成品.zip"
EXPECTED="605bd126caccc73a402a670403e973b700fcb24510ce48b7ce666f7fd3efe24f"


if __name__=="__main__":
    out=Path(sys.argv[1]).resolve()
    out.mkdir(exist_ok=False)
    dist=HERE/"distribution"
    files={PRODUCT:EXPECTED}
    files.update({dist/r["file"]:r["sha256"] for r in json.loads((dist/"manifest.json").read_bytes())})
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        for path,digest in files.items():
            assert sha256(path.read_bytes()).hexdigest()==digest
            with ZipFile(path) as z:z.extractall(root)
        overlay=root/"work/v142-state-http"
        for suite in ("independent","fresh"):
            subprocess.run([sys.executable,"-B","-X","utf8",str(overlay/"verify.py"),"--suite",suite,"--mode","verified",
                            "--out",str(out/suite)],cwd=root,check=True)
            assert json.loads((out/suite/"summary.json").read_bytes())==json.loads((HERE/("release-"+suite)/"summary.json").read_bytes())
    result=dict(archives={p.name:s for p,s in files.items()},independent_matches=True,fresh_matches=True)
    (out/"verified.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
