"""Verify the submitted training files and the active offline models without running training."""

from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
DEEP = HERE / "深度排序"
MALL = HERE.parent / "商城系统"
SELECTED = "7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662"


def read(path):
    return json.loads(path.read_bytes())


def verify(path, expected):
    with path.open("rb") as stream:
        actual = file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"{path.name} 的 SHA-256 不符，得到 {actual}。")


def pinned(directory, files):
    for name, expected in files.items():
        verify(directory / name, expected)


def main():
    parent = DEEP / "work/v169-fit/dataset"
    current = DEEP / "work/v169-recovery/conversation-fit"
    extension = DEEP / "107续训增量"
    material = read(extension / "data-manifest.json")
    pinned(parent, material["input"])
    pinned(current, material["output"])
    pinned(current, read(current / "receipt.json")["files"])

    counts = {}
    for split in ("train", "dev"):
        with (current / f"{split}.jsonl").open("rb") as stream:
            counts[split] = sum(1 for line in stream if line.strip())
    if counts != {"train": 56628, "dev": 1506}:
        raise ValueError(f"当前训练、开发组数不符，得到 {counts}。")
    print(f"当前排序资料通过。训练 {counts['train']} 组，开发 {counts['dev']} 组。")

    for experiment in ("107续训增量", "107续训对照", "107定向对照", "107字段别名对照"):
        directory = DEEP / experiment
        for line in (directory / "INPUTS.sha256").read_text(encoding="utf-8").splitlines():
            expected, name = line.split(maxsplit=1)
            verify(directory / name, expected)
    print("107 实验原始输入通过。")

    verify(MALL / "work/v169-targeted-panel/selected.pt", SELECTED)
    ranker = read(DEEP / "work/v151-maturity/bge.json")
    pinned(MALL / "models/bge-reranker-v2-m3", ranker["files"])
    dialogue = MALL / "models/bge-small-zh-dialogue"
    head = read(dialogue / "intent.json")
    pinned(dialogue, head["encoder_sha256"])
    categories = Counter({label: len(rows) for label, rows in head["training_rows"].items()})
    if categories != Counter(recent=122, older=21, assistant=67, recheck=29, business=65):
        raise ValueError(f"现行意图分类训练条数不符，得到 {dict(categories)}。")
    print("运行适配器、两个离线基座及 304 条对话意图样本通过。")


if __name__ == "__main__":
    main()

