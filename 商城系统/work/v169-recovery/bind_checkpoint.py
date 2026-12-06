"""Use the privately validated adapter without changing default service configuration."""

from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def binding(work,state,base,checkpoint):
    path=work/"v169-targeted-panel/result.json"
    if not path.is_file():
        path=work/"v169-memory-panel/result.json"
    report=json.loads(path.read_bytes())
    selected=report["selected_weight"]
    pin=report["arms"][selected]
    adapter=checkpoint.resolve()
    if digest(adapter)!=pin:
        raise ValueError("训练权重与成品验收回执不一致。")
    model_dir=state/"verified-model"/pin
    model_dir.mkdir(parents=True,exist_ok=True)
    target=model_dir/"selected.pt"
    if not target.exists():
        with NamedTemporaryFile(dir=model_dir,delete=False) as stream:
            staged=Path(stream.name)
            with adapter.open("rb") as source:
                shutil.copyfileobj(source,stream)
        if digest(staged)!=pin:
            staged.unlink()
            raise ValueError("复制后的训练权重摘要不一致。")
        staged.replace(target)
    elif digest(target)!=pin:
        raise ValueError("会话目录中的训练权重摘要不一致。")
    runtime=work/"v169-model/field_suggestions.py"
    pins=json.loads((runtime.with_name("bge.json")).read_bytes())["files"]
    content=json.dumps(dict(scope="shopfaq-v169-compare-field-order",base=pins,
                            weights_sha256=pin,runtime_sha256=digest(runtime)),sort_keys=True).encode()
    manifest=model_dir/"manifest.json"
    with NamedTemporaryFile(dir=model_dir,delete=False) as stream:
        stream.write(content)
        staged_manifest=Path(stream.name)
    staged_manifest.replace(manifest)
    return dict(SHOPFAQ_FIELD_BGE_BASE=str(base.resolve()),SHOPFAQ_FIELD_MANIFEST=str(manifest),
                SHOPFAQ_FIELD_MANIFEST_SHA256=sha256(content).hexdigest())
