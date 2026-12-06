"""Repeat the v142 public route problem in a clean unpacked installation."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
base=['ShopFAQ-v140-本地成品.zip','ShopFAQ-v141-上卡准备.zip','ShopFAQ-v141-独立评估.zip']
with TemporaryDirectory() as tmp:
    app=Path(tmp)
    for source in [*(ROOT/'outputs'/name for name in base),Path(sys.argv[1]).resolve()]:
        with ZipFile(source) as archive:
            archive.extractall(app)
    cmd=[sys.executable,'-B','-X','utf8','work/v142-state-http/verify.py','--suite','independent','--mode','verified','--out','checked']
    subprocess.run(cmd,cwd=app,check=True,timeout=170)
    outcomes=json.loads((app/'checked/summary.json').read_bytes())['routes']
    assert all(row['http_200']==24 and row['direct_exact_readback']==15 and not row['wrong_public_citations'] for row in outcomes.values())
    print('Clean v142 extraction passed both public HTTP routes')
