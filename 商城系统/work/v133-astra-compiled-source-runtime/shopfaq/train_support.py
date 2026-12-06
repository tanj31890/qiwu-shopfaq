"""Durable, checksummed state for the single-process reranker trainer."""

import contextlib
import hashlib
import json
import os
import random
import shutil
import tempfile
import uuid
from pathlib import Path

import numpy as np
import torch


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def file_sha(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 << 20), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def sync_directory(directory):
    if os.name != "nt":
        fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def write_json(path, value):
    path = Path(path)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".json-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump(value, output, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        sync_directory(path.parent)
    finally:
        Path(temporary).unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@contextlib.contextmanager
def run_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    if not (root / "run.json").exists():
        unexpected = {p.name for p in root.iterdir()} - {".run.lock"}
        if unexpected:
            raise ValueError("New run requires an isolated empty --run-root")
    with (root / ".run.lock").open("a+b") as lock:
        lock.seek(0, os.SEEK_END)
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def generations(parent):
    return sorted((p for p in parent.glob("step-[0-9]*")
                   if p.is_dir() and p.name[5:].isdigit()), reverse=True)


def verified(path, fingerprint):
    manifest = read_json(path / "complete.json")
    if manifest["fingerprint"] != fingerprint or manifest["step"] != int(path.name[5:]):
        raise ValueError("run fingerprint or generation number differs")
    files = manifest["files"]
    if not files:
        raise ValueError("empty manifest")
    for relative, expected in files.items():
        candidate = path / relative
        if not candidate.is_file() or file_sha(candidate) != expected:
            raise ValueError(f"checksum mismatch for {candidate.name}")
    return manifest


def commit_generation(parent, step, fingerprint, writer, metadata=None):
    parent.mkdir(parents=True, exist_ok=True)
    final = parent / f"step-{step:08d}"
    stage = Path(tempfile.mkdtemp(dir=parent, prefix=".stage-"))
    try:
        writer(stage)
        files = {}
        for item in sorted(stage.rglob("*")):
            if item.is_file():
                with item.open("rb+") as stream:
                    os.fsync(stream.fileno())
                files[item.relative_to(stage).as_posix()] = file_sha(item)
        write_json(stage / "complete.json", dict(step=step, fingerprint=fingerprint,
                                                 files=files, metadata=metadata or {}))
        if final.exists():
            # Replaying an older fallback may reach the same generation number.
            displaced = parent / (".displaced-" + uuid.uuid4().hex)
            final.rename(displaced)
        else:
            displaced = None
        stage.rename(final)
        sync_directory(parent)
        if displaced:
            shutil.rmtree(displaced)
        return final
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def capture_rng(on_cuda):
    kind, keys, pos, gaussian, cached = np.random.get_state()
    return dict(python=random.getstate(), numpy=(kind, keys.tolist(), pos, gaussian, cached),
                torch=torch.get_rng_state(), cuda=torch.cuda.get_rng_state() if on_cuda else None)


def restore_rng(rng):
    random.setstate(rng["python"])
    kind, keys, pos, gaussian, cached = rng["numpy"]
    np.random.set_state((kind, np.asarray(keys, dtype=np.uint32), pos, gaussian, cached))
    torch.set_rng_state(rng["torch"])
    if rng["cuda"] is not None:
        torch.cuda.set_rng_state(rng["cuda"])


class Checkpoints:
    def __init__(self, root, exports, fingerprint, run_id):
        self.root = root
        self.folder = root / "checkpoints"
        self.exports = exports
        self.fingerprint = fingerprint
        self.current = None
        self.previous = None
        self.folder.mkdir(exist_ok=True)
        exports.mkdir(parents=True, exist_ok=True)
        owner = exports / "owner.json"
        identity = {"run_id": run_id, "fingerprint": fingerprint}
        if owner.exists():
            if read_json(owner) != identity:
                raise ValueError("Export directory belongs to a different run")
        elif any(exports.iterdir()):
            raise ValueError("New export destination must be empty")
        else:
            write_json(owner, identity)
        # An interrupted writer can leave an unpublished temporary generation.
        for parent in (self.folder, exports):
            for orphan in list(parent.glob(".stage-*")) + list(parent.glob(".displaced-*")):
                if orphan.is_dir():
                    shutil.rmtree(orphan)

    def load(self):
        failures = []
        for path in generations(self.folder):
            try:
                manifest = verified(path, self.fingerprint)
                if "state.pt" not in manifest["files"]:
                    raise ValueError("missing training state in manifest")
                state = torch.load(path / "state.pt", map_location="cpu", weights_only=True)
                if state["step"] != manifest["step"] or state["fingerprint"] != self.fingerprint:
                    raise ValueError("checkpoint state differs from manifest")
                best = state["best"]
                verified(self.exports / best["directory"], self.fingerprint)
            except (OSError, ValueError, KeyError, EOFError, RuntimeError) as exc:
                failures.append(f"{path.name}: {exc}")
                continue
            self.current = path
            self.publish_best(best)
            return state, failures
        if failures:
            raise RuntimeError("No verified checkpoint remains: " + " | ".join(failures))
        return None, []

    def save_best(self, step, metrics, writer):
        path = commit_generation(self.exports, step, self.fingerprint, writer, metrics)
        return {"directory": path.name, "step": step, "metrics": metrics}

    def publish_best(self, best):
        write_json(self.exports / "best.json", best)

    def save(self, state):
        if self.current and int(self.current.name[5:]) == state["step"]:
            return
        path = commit_generation(self.folder, state["step"], self.fingerprint,
                                 lambda stage: torch.save(state, stage / "state.pt"),
                                 {"best": state["best"]["directory"]})
        self.previous, self.current = self.current, path
        self.publish_best(state["best"])
        keep_best = {state["best"]["directory"]}
        if self.previous:
            keep_best.add(read_json(self.previous / "complete.json")["metadata"]["best"])
        for old in generations(self.folder):
            if old not in (self.current, self.previous):
                shutil.rmtree(old)
        for old in generations(self.exports):
            if old.name not in keep_best:
                shutil.rmtree(old)
