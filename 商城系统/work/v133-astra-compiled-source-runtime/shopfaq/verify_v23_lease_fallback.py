"""Check 107 lease backup when the newest checkpoint is damaged at the cutoff."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

import torch

from check_resume import checkpoint, identical, train
from commerce_backup import sha256
from verify_cross_lease import command, source_groups


def damage(path):
    with path.open("r+b") as stream:
        stream.write(b"invalid checkpoint")


def replay(work, profile):
    first = work / "ending-lease"
    recovered = work / "next-lease"
    expected_run = work / "uninterrupted"
    archive = work / "recovery.tar"
    command(first, "init")
    groups = first / "groups"
    options = ["--selection-metric", "all-evidence-at-3"]
    if profile:
        subprocess.run([sys.executable, "-X", "utf8", "stage_model_profile.py", "--source", str(profile),
                        "--root", str(first)], check=True)
        rows = json.loads((groups / "profile-stage.json").read_bytes())["files"]["train.jsonl"]["rows"]
        updates_per_epoch = (rows + 15) // 16
        options.extend(["--batch-size", "16", "--microbatch", "4", "--max-length", "512",
                        "--eval-every", str(updates_per_epoch),
                        "--save-every", "15", "--lr", "0.00001", "--seed", "17"])
        last, prior = 16, 15
    else:
        source_groups(groups)
        last, prior = 4, 3
    expected = train(groups, expected_run, *options)
    stopped = train(groups, first / "train", *options, "--stop-after-step", str(last))
    assert stopped["step"] == last
    current_name, prior_name = f"step-{last:08d}", f"step-{prior:08d}"

    checkpoint_root = first / "train" / "checkpoints"
    damage(checkpoint_root / current_name / "state.pt")
    source_snapshot = {name: (first / name).read_bytes() for name in (
        f"train/checkpoints/{current_name}/state.pt", "train/result.json", "train/export/best.json",
    )}
    handoff = subprocess.run(
        [sys.executable, "-X", "utf8", "gpu_job.py", "--root", str(first), "backup", str(archive)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert handoff.returncode == 0, handoff.stderr
    assert current_name in handoff.stderr and prior_name in handoff.stderr
    for name, original in source_snapshot.items():
        assert (first / name).read_bytes() == original, name

    assert archive.is_file() and archive.with_suffix(".tar.sha256").is_file()
    archive_hash = sha256(archive)
    command(first, "backup", archive, expect_success=False)
    assert sha256(archive) == archive_hash
    with tarfile.open(archive) as bundle:
        entries = bundle.getnames()
        assert f"train/checkpoints/{prior_name}/state.pt" in entries
        assert all(not entry.startswith(f"train/checkpoints/{current_name}") for entry in entries)
        assert f"train/development/{current_name}.json" not in entries
        assert "train/result.json" not in entries
    restored = json.loads(command(recovered, "restore", archive))
    assert restored["checkpoint_steps"] == [prior] and restored["run"] == expected["fingerprint"]
    resumed = train(recovered / "groups", recovered / "train", *options)
    assert resumed["status"] == "complete" and resumed["step"] == expected["step"]
    identical(checkpoint(expected_run, expected["step"]), checkpoint(recovered / "train", resumed["step"]))
    def model(result):
        return torch.load(Path(result["best_model_dir"]) / "tiny.pt", map_location="cpu", weights_only=True)
    identical(model(expected), model(resumed), "selected model export")

    # An invalid frozen input or a second bad generation invalidates the handoff.
    training_file = groups / "train.jsonl"
    training = training_file.read_bytes()
    training_file.write_bytes(training + b"\n")
    invalid = work / "invalid-input.tar"
    command(first, "backup", invalid, expect_success=False)
    assert not invalid.exists() and not invalid.with_suffix(".tar.sha256").exists()
    training_file.write_bytes(training)
    damage(checkpoint_root / prior_name / "state.pt")
    broken = work / "no-generation.tar"
    command(first, "backup", broken, expect_success=False)
    assert not broken.exists() and not broken.with_suffix(".tar.sha256").exists()
    return {
        "device": "CPU tiny", "profile": profile.name if profile else None,
        "stopped_at": last, "restored_at": prior, "finished_at": expected["step"],
        "full_state_exact": True, "model_export_exact": True, "source_run_unmodified": True,
        "order_sha256": resumed["order_sha256"],
        "train_sha256": sha256(groups / "train.jsonl"), "dev_sha256": sha256(groups / "dev.jsonl"),
        "invalid_input_rejected": True, "all_generations_damaged_rejected": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=Path.cwd().parent, prefix="shopfaq-lease-fallback-") as directory:
        print(json.dumps(replay(Path(directory), args.profile)))
