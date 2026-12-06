"""Run the offline CPU resume acceptance test in a new, isolated directory."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import torch


def train(data, root, *more):
    cmd = [sys.executable, str(Path(__file__).with_name("train.py")),
           "--train", str(data / "train.jsonl"), "--dev", str(data / "dev.jsonl"),
           "--run-root", str(root), "--device", "cpu", "--tiny",
           "--epochs", "2", "--batch-size", "3", "--microbatch", "2",
           "--max-length", "64", "--save-every", "1", "--eval-every", "2",
           "--lr", "0.003", *more]
    subprocess.run(cmd, check=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": ""})
    return json.loads((root / "result.json").read_text(encoding="utf-8"))


def identical(a, b, where="state"):
    if isinstance(a, torch.Tensor):
        same = isinstance(b, torch.Tensor) and a.dtype == b.dtype and torch.equal(a, b)
    elif isinstance(a, dict):
        same = isinstance(b, dict) and a.keys() == b.keys()
        if same:
            for key in a:
                identical(a[key], b[key], f"{where}.{key}")
    elif isinstance(a, (tuple, list)):
        same = type(a) == type(b) and len(a) == len(b)
        if same:
            for i, (left, right) in enumerate(zip(a, b)):
                identical(left, right, f"{where}[{i}]")
    else:
        same = a == b
    if not same:
        raise AssertionError(f"Resume diverged at {where}")


def checkpoint(root, step):
    return torch.load(root / "checkpoints" / f"step-{step:08d}" / "state.pt",
                      map_location="cpu", weights_only=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, required=True, help="New directory; intentionally damages its own test checkpoint")
    args = parser.parse_args()
    root = args.work_dir.resolve()
    root.mkdir(parents=True, exist_ok=False)
    for split, size in (("train", 8), ("dev", 3)):
        with (root / f"{split}.jsonl").open("w", encoding="utf-8") as stream:
            for i in range(size):
                positive = [f"policy {i}"] + ([f"additional policy {i}"] if i % 2 else [])
                record = {"id": f"{split}-{i}", "query": f"which policy {i}?",
                          "positive": positive, "negative": [f"other {i}", f"unrelated {i}"]}
                stream.write(json.dumps(record) + "\n")
    continuous, resume = root / "continuous", root / "resume"
    expected = train(root, continuous)
    stopped = train(root, resume, "--stop-after-step", "3")
    if stopped["status"] != "stopped" or stopped["step"] != 3:
        raise AssertionError("Stop did not occur at optimizer boundary 3")
    # A restored persistent disk may mount at a new absolute path.
    relocated = root / "restored-elsewhere"
    resume.rename(relocated)
    resume = relocated
    resumed = train(root, resume)
    identical(checkpoint(continuous, expected["step"]), checkpoint(resume, resumed["step"]))
    # Simulate both an incomplete generation and corrupted latest committed state.
    orphan = resume / "checkpoints" / ".stage-acceptance"
    orphan.mkdir()
    (orphan / "state.pt").write_bytes(b"interrupted write")
    with (resume / "checkpoints" / f"step-{resumed['step']:08d}" / "state.pt").open("r+b") as stream:
        stream.write(b"damaged")
    repaired = train(root, resume)
    identical(checkpoint(continuous, expected["step"]), checkpoint(resume, repaired["step"]))
    keys = ("order_sha256", "last_ids", "next_lr", "best", "step", "status")
    for key in keys:
        identical(expected[key], repaired[key], key)
    identical(torch.load(Path(expected["best_model_dir"]) / "tiny.pt", weights_only=True),
              torch.load(Path(repaired["best_model_dir"]) / "tiny.pt", weights_only=True), "best export")
    if not repaired["recovery_warnings"] or orphan.exists():
        raise AssertionError("Corruption fallback or staging cleanup missing")
    if len(list((resume / "checkpoints").glob("step-*"))) != 2:
        raise AssertionError("Checkpoint rotation failed")
    summary = {"passed": True, "device": "cpu", "steps": expected["step"], "resumed_at": stopped["step"],
               "full_state_exact_match": True, "relocated_resume": True, "order_sha256": repaired["order_sha256"],
               "fallback": repaired["recovery_warnings"], "best_step": expected["best"]["step"]}
    (root / "acceptance.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
