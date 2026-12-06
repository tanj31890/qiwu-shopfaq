"""Test the published overlay and holdout in a fresh v140 extraction."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

root = Path(__file__).resolve().parents[2]
outputs = root / 'outputs'
with TemporaryDirectory() as temp:
    base = Path(temp)
    for source in (outputs / 'ShopFAQ-v140-本地成品.zip', Path(sys.argv[1]), Path(sys.argv[2])):
        with ZipFile(source) as archive:
            archive.extractall(base)
    for args in (['work/v141-model-http/replay.py','--suite','smoke','--out','smoke'],
                 ['work/v141-data/new-independent/replay.py','eval']):
        subprocess.run([sys.executable,'-B','-X','utf8',*args], cwd=base, check=True, timeout=220)
    print('Fresh extraction passed both HTTP routes and frozen holdout replay.')
