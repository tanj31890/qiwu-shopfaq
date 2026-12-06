"""Check offline launch modes without opening ports or using an existing account."""
from contextlib import redirect_stdout
from hashlib import file_digest
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
pins = json.loads((root / "work/v169-model/bge.json").read_bytes())
base = root / "models/bge-reranker-v2-m3"
for name, digest in pins["files"].items():
    with (base / name).open("rb") as stream:
        assert file_digest(stream, "sha256").hexdigest() == digest, name

def launch(state, flags=(), missing=False):
    launcher = runpy.run_path(str(root / "start.py"))
    def installed(name):
        return None if missing and name == "peft" else object()
    with (patch.object(sys, "argv", ["start.py", "--demo-login", "--state-dir", str(state), *flags]),
          patch.dict(os.environ, {"SHOPFAQ_FIELD_BGE_BASE": "old-path", "SHOPFAQ_FIELD_MANIFEST": "old-manifest"}),
          patch.dict(launcher["main"].__globals__, {"find_spec": installed}),
          patch("subprocess.call", return_value=0) as child,
          redirect_stdout(StringIO()) as message):
        assert launcher["main"]() == 0
        return child.call_args.kwargs["env"], message.getvalue()

with TemporaryDirectory() as temp:
    env, _ = launch(temp)
    assert Path(env["SHOPFAQ_FIELD_BGE_BASE"]) == base
    trained = json.loads(Path(env["SHOPFAQ_FIELD_MANIFEST"]).read_bytes())
    assert trained["base"] == pins["files"]
    with (root / "work/v169-targeted-panel/selected.pt").open("rb") as adapter:
        assert trained["weights_sha256"] == file_digest(adapter, "sha256").hexdigest()
    env, _ = launch(temp, ["--catalogue-only"])
    assert not any(k in env for k in ("SHOPFAQ_FIELD_BGE_BASE","SHOPFAQ_FIELD_MANIFEST","SHOPFAQ_FIELD_MANIFEST_SHA256"))
    env, message = launch(temp, missing=True)
    assert "SHOPFAQ_FIELD_BGE_BASE" not in env and "requirements-model.txt" in message and "peft" in message
print("Bundled base verified, trained adapter bound by default, catalogue-only and missing dependency paths passed")
