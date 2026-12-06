"""Build the combined v169 continuation inputs in a fresh directory without training."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from build_click_fit import build as build_extension


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "v169-fit/dataset"


def digest(path):
    result = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def materialize(target):
    if target.exists():
        raise FileExistsError(target)
    stable = json.loads((SOURCE / "receipt.json").read_bytes())
    files = stable["files"]
    if set(files) != {"train.jsonl", "dev.jsonl", "cards.json", "descriptions.json"}:
        raise ValueError("Unexpected v169 data layout")
    extension, summary = build_extension()
    if extension != (HERE / "click-fit.jsonl").read_bytes():
        raise ValueError("The verified extension did not reproduce the frozen copy")
    with TemporaryDirectory(dir=target.parent, prefix=".v169-fit-") as scratch:
        staging = Path(scratch) / "data"
        staging.mkdir()
        for name, expected in files.items():
            copied = staging / name
            shutil.copyfile(SOURCE / name, copied)
            if digest(copied) != expected:
                raise ValueError(f"Changed source data: {name}")
        train = staging / "train.jsonl"
        with train.open("r+b") as stream:
            stream.seek(-1, 2)
            if stream.read(1) != b"\n":
                raise ValueError("Expected a newline at the end of the inherited table")
            stream.write(extension)
        receipt = dict(
            purpose="v169 consolidated continuation preparation",
            files={name: digest(staging / name) for name in files},
            inherited_v169=files,
            parent_data_receipt_sha256=digest(SOURCE / "receipt.json"),
            extension=summary,
            rows=dict(train=stable["rows"]["train"]["total"] + summary["rows"],
                      dev=stable["rows"]["dev"]["total"]),
            release_training_authorization=False,
        )
        (staging / "receipt.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf8", newline="\n")
        staging.rename(target)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(materialize(args.out), ensure_ascii=False, sort_keys=True))
