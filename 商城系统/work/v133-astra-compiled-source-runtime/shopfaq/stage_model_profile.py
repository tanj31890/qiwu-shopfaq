"""Publish a verified train/dev pair to an initialized gpu_job workspace."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import random
import tempfile


PROJECT = Path(__file__).resolve().parent
SPLITS = ("train", "dev")
SEED = 17
MAX_LENGTH = 512


@contextmanager
def publication_lock(root):
    # Reuse init's existing marker. The byte range may extend beyond EOF.
    marker = Path(root) / ".shopfaq-workspace"
    if marker.is_symlink() or not marker.is_file():
        raise ValueError("Missing initialized workspace marker")
    with marker.open("r+b") as lock:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def reserve_mining_groups(root):
    groups = Path(root) / "groups"
    with publication_lock(root):
        if groups.is_symlink() or any((groups / marker).exists() for marker in ("source-manifest.json", "profile-stage.json")):
            raise ValueError("Staged groups are frozen. Use a different workspace for mining.")
        # stage() never takes over an existing directory, including an empty one.
        groups.mkdir(exist_ok=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def regular_bytes(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected regular file: {path}")
    return path.read_bytes()


def parse_split(data, name):
    rows, ids = [], set()
    for n, line in enumerate(data.decode("utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            key, query = item["id"], item["query"]
            if not all(isinstance(x, str) and x.strip() for x in (key, query)) or key in ids:
                raise ValueError("missing or duplicate id, or empty query")
            positive, negative = item["positive"], item["negative"]
            if not all(isinstance(x, list) and x for x in (positive, negative)):
                raise ValueError("need nonempty positive and negative lists")
            texts = positive + negative
            if not all(isinstance(x, str) and x.strip() for x in texts):
                raise ValueError("invalid passage")
            if len({" ".join(x.split()) for x in texts}) != len(texts):
                raise ValueError("candidate conflict")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{name}:{n}: {exc}") from exc
        rows.append(item)
        ids.add(key)
    if not rows:
        raise ValueError(f"{name} has no training groups")
    return rows, ids


def inspect_pair(blobs):
    rows, stats, seen = {}, {}, set()
    for name in SPLITS:
        file = name + ".jsonl"
        groups, ids = parse_split(blobs[file], file)
        if ids & seen:
            raise ValueError("train/dev group IDs overlap")
        seen.update(ids)
        rows[name] = groups
        stats[file] = {"sha256": sha(blobs[file]), "rows": len(groups)}
    return rows, stats


def declared(manifest_bytes):
    try:
        splits = json.loads(manifest_bytes)["splits"]
        result = {}
        for name in SPLITS:
            record = splits[name]
            filename = name + ".jsonl"
            if record["file"] != filename or type(record["rows"]) is not int or record["rows"] <= 0:
                raise ValueError("invalid split declaration")
            result[filename] = {"rows": record["rows"], "sha256": record["sha256"]}
        return result
    except (TypeError, KeyError, ValueError) as error:
        raise ValueError("Invalid model-data manifest") from error


def probe_groups(rows, tokenizer, batch_size, microbatch):
    if not 1 <= microbatch <= batch_size <= len(rows):
        raise ValueError("Require 1 <= probe microbatch <= batch size <= train group count")
    lengths, counts = {}, {}
    by_id = {row["id"]: row for row in rows}
    for key, row in by_id.items():
        pairs = [(row["query"], passage) for passage in row["positive"] + row["negative"]]
        tokens = tokenizer(pairs, truncation=True, max_length=MAX_LENGTH, padding=False)["input_ids"]
        lengths[key] = max(map(len, tokens))
        counts[key] = len(tokens)
    # For every possible longest row, add the largest remaining candidate counts.
    # One such choice maximizes padded pair-tokens over all real microbatches.
    by_count = sorted(by_id, key=lambda key: (-counts[key], -lengths[key], key))
    top = by_count[:microbatch]
    largest = None
    for anchor in by_id:
        first = [anchor] + [key for key in top if key != anchor][:microbatch - 1]
        n_pairs = sum(counts[k] for k in first)
        longest = max(lengths[k] for k in first)
        shape = (n_pairs * longest, longest, n_pairs)
        if largest is None or shape > largest:
            largest, selected = shape, first
    selected_ids = set(selected)
    extras = sorted((k for k in by_id if k not in selected_ids), key=lambda k: (-counts[k] * lengths[k], k))
    selected = selected + extras[:batch_size - microbatch]
    # train.run shuffles indices independently each epoch. Make the first forward
    # pass consume the selected worst microbatch, without changing the trainer.
    order = list(range(batch_size))
    random.Random(SEED << 32).shuffle(order)
    arranged = [None] * batch_size
    for index, key in zip(order, selected):
        arranged[index] = by_id[key]
    payload = b"".join((json.dumps(row, ensure_ascii=False) + "\n").encode() for row in arranged)
    return payload, dict(batch_size=batch_size, microbatch=microbatch, max_length=MAX_LENGTH, seed=SEED,
                         first_batch_ids=selected, first_microbatch_padded_tokens=largest[0],
                         first_microbatch_length=largest[1], first_microbatch_pairs=largest[2])


def verify_installed(groups):
    groups = Path(groups)
    if groups.is_symlink() or not groups.is_dir():
        raise ValueError("Expected installed groups directory")
    receipt = json.loads(regular_bytes(groups / "profile-stage.json"))
    manifest = regular_bytes(groups / "source-manifest.json")
    blobs = {n + ".jsonl": regular_bytes(groups / (n + ".jsonl")) for n in SPLITS}
    rows, info = inspect_pair(blobs)
    expected = declared(manifest)
    if (not isinstance(receipt, dict) or receipt.get("format") != 1 or
            receipt.get("source_manifest_sha256") != sha(manifest) or receipt.get("files") != info or
            info["dev.jsonl"] != expected["dev.jsonl"]):
        raise ValueError("Staged group hashes or counts do not match the receipt")
    if receipt.get("mode") == "formal":
        if info != expected or receipt.get("probe") is not None:
            raise ValueError("Formal groups differ from the source manifest")
    elif receipt.get("mode") == "long_probe":
        probe = receipt.get("probe")
        if not isinstance(probe, dict):
            raise ValueError("Missing probe specification")
        size = len(rows["train"])
        ids = [r["id"] for r in rows["train"]]
        random.Random(SEED << 32).shuffle(ids)
        if (probe.get("batch_size") != size or type(probe.get("microbatch")) is not int or
                not 1 <= probe["microbatch"] <= size or probe.get("max_length") != MAX_LENGTH or
                probe.get("seed") != SEED or ids != probe.get("first_batch_ids")):
            raise ValueError("Probe batches differ from the first-update contract")
    else:
        raise ValueError("Unknown staged profile mode")
    return receipt


def stage(source, root, batch_size=None, microbatch=None, tokenizer_dir=None):
    source, root = Path(source).resolve(), Path(root).resolve()
    marker = root / ".shopfaq-workspace"
    if (not marker.is_file() or marker.is_symlink() or root == root.parent or
            root.is_relative_to(PROJECT) or PROJECT.is_relative_to(root) or root.is_relative_to(source) or
            source.is_relative_to(root)):
        raise ValueError("Initialize a dedicated workspace outside the project and the source via gpu_job.py init")
    manifest = regular_bytes(source / "manifest.json")
    blobs = {n + ".jsonl": regular_bytes(source / (n + ".jsonl")) for n in SPLITS}
    rows, files = inspect_pair(blobs)
    if files != declared(manifest):
        raise ValueError("Source counts or SHA256 differ from the manifest")
    probe = None
    if any(value is not None for value in (batch_size, microbatch, tokenizer_dir)):
        if None in (batch_size, microbatch, tokenizer_dir):
            raise ValueError("Supply --probe-batch, --probe-microbatch and --tokenizer-dir together")
        from transformers import AutoTokenizer

        if not Path(tokenizer_dir).is_dir():
            raise ValueError("Probe requires a local reranker tokenizer snapshot")
        tokenizer = AutoTokenizer.from_pretrained(str(tokenizer_dir), local_files_only=True, trust_remote_code=False)
        blobs["train.jsonl"], probe = probe_groups(rows["train"], tokenizer, batch_size, microbatch)
        files["train.jsonl"] = {"rows": batch_size, "sha256": sha(blobs["train.jsonl"])}
    receipt = dict(format=1, mode="long_probe" if probe else "formal", source_manifest_sha256=sha(manifest),
                   files=files, probe=probe)
    dest = root / "groups"

    def identical():
        if verify_installed(dest) != receipt:
            raise ValueError("A different profile is already installed; initialize a new root")
        return receipt, False

    if dest.exists() or dest.is_symlink():
        return identical()
    if (root / "train").exists() or any(root.glob("probe-*")):
        raise ValueError("A training or probe run already exists; refusing to introduce data")
    with tempfile.TemporaryDirectory(prefix=".stage-profile-", dir=root) as temp:
        pending = Path(temp) / "groups"
        pending.mkdir()
        for name, data in dict(blobs, **{"source-manifest.json": manifest, "profile-stage.json": encoded(receipt)}).items():
            with (pending / name).open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        verify_installed(pending)
        with publication_lock(root):
            if dest.exists() or dest.is_symlink():
                return identical()
            if (root / "train").exists() or any(root.glob("probe-*")):
                raise ValueError("Training started during staging; refusing to introduce data")
            pending.rename(dest)
    return receipt, True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=PROJECT / "model-data")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--probe-batch", type=int)
    parser.add_argument("--probe-microbatch", type=int)
    parser.add_argument("--tokenizer-dir", type=Path)
    args = parser.parse_args()
    receipt, created = stage(args.source, args.root, args.probe_batch, args.probe_microbatch, args.tokenizer_dir)
    print(json.dumps({"created": created, **receipt}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, ImportError) as error:
        raise SystemExit(str(error)) from error
