"""Run a CPU end-to-end 107 backup, new-volume restore, and continuation check."""

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from check_resume import checkpoint, identical, train
from gpu_job import lease_deadline


def command(root, *args, expect_success=True):
    result = subprocess.run([sys.executable, "-X", "utf8", "gpu_job.py", "--root", str(root), *map(str, args)],
                            text=True, encoding="utf-8", capture_output=True)
    if expect_success:
        result.check_returncode()
    elif result.returncode == 0:
        raise AssertionError("Invalid restore unexpectedly succeeded.")
    return result.stdout


def source_groups(path):
    path.mkdir()
    for split, size in (("train", 8), ("dev", 3)):
        with (path / f"{split}.jsonl").open("w", encoding="utf-8") as file:
            for i in range(size):
                row = {"id": f"{split}-{i}", "query": f"Which policy {i}?",
                       "positive": [f"policy {i}", f"required condition {i}"],
                       "negative": [f"other {i}", f"unrelated {i}"]}
                file.write(json.dumps(row) + "\n")


def main():
    with tempfile.TemporaryDirectory(dir=Path.cwd().parent, prefix="shopfaq-lease-") as scratch:
        work = Path(scratch)
        first, next_root = work / "first-lease", work / "next-lease"
        command(first, "init")
        source_groups(first / "groups")
        continuous = work / "continuous"
        uninterrupted = train(first / "groups", continuous, "--selection-metric", "all-evidence-at-3")
        first_run = train(first / "groups", first / "train", "--selection-metric", "all-evidence-at-3",
                          "--stop-after-step", "3")
        assert first_run["step"] == 3 and first_run["status"] == "stopped"
        # Prototype an interrupted pointer update after state and model commit.
        (first / "train/export/best.json").unlink()
        archive = work / "lease-one.tar"
        command(first, "backup", archive)
        restore = json.loads(command(next_root, "restore", archive))
        assert restore["run"] == first_run["fingerprint"] and max(restore["checkpoint_steps"]) == 3
        best = json.loads((next_root / "train/export/best.json").read_text(encoding="utf-8"))
        assert best == first_run["best"]
        continued = train(next_root / "groups", next_root / "train", "--selection-metric", "all-evidence-at-3")
        assert continued["step"] == uninterrupted["step"] == 6
        identical(checkpoint(continuous, 6), checkpoint(next_root / "train", 6))
        command(next_root, "restore", archive, expect_success=False)
        with archive.open("ab") as file:
            file.write(b"corrupt local fixture")
        rejected = work / "rejected-archive"
        command(rejected, "restore", archive, expect_success=False)
        assert not rejected.exists()

    args = SimpleNamespace(expires_at="2026-11-24T22:00:00+08:00", reserve_hours=None, reserve_minutes=45)
    first_cutoff = lease_deadline(args)
    args.expires_at = "2026-11-27T22:00:00+08:00"
    assert lease_deadline(args) == first_cutoff + timedelta(days=3)
    assert first_cutoff == datetime.fromisoformat("2026-11-24T21:15:00+08:00")
    print(json.dumps({"passed": True, "device": "CPU tiny", "checkpoint_step": 3, "completed_step": 6,
                      "full_state_equal": True, "corruption_rejected": True, "existing_root_preserved": True,
                      "missing_best_pointer_rebuilt": True,
                      "new_lease_time_changes_cutoff_only": True}))


if __name__ == "__main__":
    main()
