"""Verify a 107 handoff archive and restore it into a fresh run directory."""

import hashlib
import json
import re
import shutil
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

from commerce_backup import publish, sha256


ROOTS = {"groups", "train", "reports"}
MANIFEST = "complete.json"
GENERATION = re.compile(r"step-(?P<step>[0-9]+)")
STAGING_PREFIXES = (".stage-", ".displaced-", ".json-")
INVALID_WINDOWS_NAME = re.compile(r'[:<>"|?*\\\x00-\x1f]|^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)', re.I)


def verify_digest(archive_path):
    sidecar = archive_path.with_suffix(archive_path.suffix + ".sha256")
    try:
        recorded, filename = sidecar.read_text(encoding="utf-8").rstrip("\n").split("  ", 1)
    except (OSError, ValueError) as exc:
        raise ValueError("A valid .sha256 file must accompany the archive.") from exc
    if filename != archive_path.name or sha256(archive_path) != recorded:
        raise ValueError("Archive SHA-256 or recorded filename differs.")


def safe_name(name):
    path = PurePosixPath(name)
    if (not path.parts or path.parts[0] not in ROOTS or name != path.as_posix()
            or any(part.endswith((".", " ")) or INVALID_WINDOWS_NAME.search(part) for part in path.parts)):
        raise ValueError(f"Unsafe archive member: {name}")
    return path


def unpack(archive_path, target):
    verify_digest(archive_path)
    seen = set()
    with tarfile.open(archive_path, mode="r:") as archive:
        for member in archive:
            path = safe_name(member.name)
            key = member.name.casefold()
            if key in seen or not (member.isfile() or member.isdir()):
                raise ValueError(f"Conflicting or unsupported archive member: {member.name}")
            seen.add(key)
            out = target.joinpath(*path.parts)
            if member.isdir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as data, out.open("xb") as stream:
                shutil.copyfileobj(data, stream)
    if not seen:
        raise ValueError("Empty backup.")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def generation(root, folder, name, fingerprint):
    match = GENERATION.fullmatch(name)
    if not match:
        raise ValueError(f"Invalid generation name: {name}")
    folder = root / folder / name
    record = read(folder / MANIFEST)
    if record["fingerprint"] != fingerprint or record["step"] != int(match["step"]) or not record["files"]:
        raise ValueError(f"Inconsistent generation metadata: {name}")
    for relative, expected in record["files"].items():
        path = safe_name(f"train/{relative}")
        if sha256(folder.joinpath(*path.parts[1:])) != expected:
            raise ValueError(f"Generation checksum mismatch: {name}/{relative}")
    return record


def inspect_project(root, *, recover=False):
    """Read verified training generations and the model exports they require."""
    groups = root / "groups"
    training = root / "train"
    if (groups / "profile-stage.json").is_file() or (groups / "source-manifest.json").is_file():
        from stage_model_profile import verify_installed

        verify_installed(groups)
    if not training.is_dir():
        return {"run": None, "checkpoint_steps": []}, None, set(), {}
    run = read(training / "run.json")
    config = run["config"]
    fingerprint = run["fingerprint"]
    owner = read(training / "export" / "owner.json")
    if owner != {"run_id": run["run_id"], "fingerprint": fingerprint}:
        raise ValueError("The exported model directory belongs to a different experiment.")
    encoded = json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if hashlib.sha256(encoded).hexdigest() != fingerprint:
        raise ValueError("Training configuration does not match its fingerprint.")
    for split in ("train", "dev"):
        if sha256(groups / f"{split}.jsonl") != config[f"{split}_sha256"]:
            raise ValueError(f"Restored {split} data do not match the training fingerprint.")
    checkpoints = []
    exports = {}
    kept = set()
    skipped = {}
    for item in sorted((training / "checkpoints").iterdir(), reverse=True):
        if recover and item.name.startswith(STAGING_PREFIXES):
            continue
        try:
            meta = generation(training, "checkpoints", item.name, fingerprint)
            if "state.pt" not in meta["files"]:
                raise ValueError("Missing optimizer state.")
            name = meta["metadata"]["best"]
            if name not in exports:
                exports[name] = generation(training, "export", name, fingerprint)
            if exports[name]["step"] > meta["step"]:
                raise ValueError("Checkpoint references a later model export.")
        except (OSError, TypeError, KeyError, ValueError) as exc:
            if not recover:
                raise
            skipped[item.name] = str(exc)
            continue
        checkpoints.append(meta)
        kept.update({("checkpoints", item.name), ("export", name)})
    if not checkpoints:
        details = "; ".join(f"{name}: {reason}" for name, reason in skipped.items())
        raise ValueError(f"The running experiment has no complete checkpoint. {details}".rstrip())
    name = max(checkpoints, key=lambda meta: meta["step"])["metadata"]["best"]
    committed = exports[name]
    best = {"directory": name, "step": committed["step"], "metrics": committed["metadata"]}
    result = {"run": fingerprint, "checkpoint_steps": sorted(meta["step"] for meta in checkpoints),
              "best_step": best["step"]}
    return result, best, kept, skipped


def verify_project(root):
    result, best, _, _ = inspect_project(root)
    # A process can stop after committing state but before publishing this pointer.
    if best is not None:
        (root / "train" / "export" / "best.json").write_text(json.dumps(best, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def restore(archive, destination):
    archive = archive.resolve(strict=True)
    target = destination.absolute()
    if target.exists() or target.is_symlink() or not target.parent.is_dir():
        raise ValueError("Choose a fresh run directory whose parent exists.")
    if archive.is_relative_to(target):
        raise ValueError("Keep the input archive outside the destination.")
    with tempfile.TemporaryDirectory(prefix=".shopfaq-restore-", dir=target.parent) as scratch:
        stage = Path(scratch) / "workspace"
        stage.mkdir()
        unpack(archive, stage)
        result = verify_project(stage)
        (stage / ".shopfaq-workspace").touch()
        publish(stage, target)
    return result
