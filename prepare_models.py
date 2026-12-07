"""Download the two pinned public encoder weights used by the storefront."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent / "商城系统"
NAME = "model.safetensors"


def prepare(destination, repo, revision, digest, endpoint):
    if destination.is_file():
        with destination.open("rb") as existing:
            if hashlib.file_digest(existing, "sha256").hexdigest() == digest:
                print(f"{repo} 已就绪", flush=True)
                return
    url = f"{endpoint.rstrip('/')}/{repo}/resolve/{revision}/{NAME}"
    print(f"正在下载 {repo}", flush=True)
    with NamedTemporaryFile(dir=destination.parent, suffix=".partial", delete=False) as temporary:
        path = Path(temporary.name)
    try:
        checksum = hashlib.sha256()
        with urlopen(Request(url, headers={"User-Agent": "qiwu-shopfaq/1.0"}), timeout=120) as response, path.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
                checksum.update(chunk)
        if checksum.hexdigest() != digest:
            raise ValueError(f"{repo} 下载文件不完整，请重新运行")
        path.replace(destination)
    finally:
        path.unlink(missing_ok=True)


def main():
    from prepare_layout import prepare as prepare_layout
    prepare_layout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="https://huggingface.co", help="Hugging Face 下载站或兼容镜像")
    args = parser.parse_args()
    ranker = json.loads((ROOT / "work/v169-model/bge.json").read_bytes())
    dialogue = ROOT / "models/bge-small-zh-dialogue"
    head = json.loads((dialogue / "intent.json").read_bytes())
    prepare(ROOT / "models/bge-reranker-v2-m3" / NAME, ranker["repo"], ranker["revision"],
            ranker["files"][NAME], args.endpoint)
    prepare(dialogue / NAME, "BAAI/bge-small-zh-v1.5", "7999e1d3359715c523056ef9478215996d62a620",
            head["encoder_sha256"][NAME], args.endpoint)


if __name__ == "__main__":
    main()
