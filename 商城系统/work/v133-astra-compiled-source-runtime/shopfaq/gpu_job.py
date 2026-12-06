"""Manual 107 job launcher. All mutable files belong to one persistent project root."""

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

from engine import ROOT

MODELS = {
    "reranker": ("BAAI/bge-reranker-v2-m3", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"),
    "embedding": ("BAAI/bge-m3", "5617a9f61b028005a4858fdac845db406aefb181"),
    "qwen": ("Qwen/Qwen3.8-27B", "37561816e66b5b9153b1b64c10968c18c1e6f4a0"),
}
PATTERNS = ["*.json", "*.safetensors", "*.model", "*.jinja", "vocab.*", "merges.txt", "LICENSE"]


def install_environment(root):
    os.environ["HF_HOME"] = str(root / "hf")
    os.environ["HF_HUB_CACHE"] = str(root / "hf" / "hub")
    os.environ["HF_XET_CACHE"] = str(root / "hf" / "xet")
    os.environ["TRITON_CACHE_DIR"] = str(root / "cache" / "triton")
    os.environ["TORCHINDUCTOR_CACHE_DIR"] = str(root / "cache" / "inductor")
    os.environ["VLLM_CACHE_ROOT"] = str(root / "cache" / "vllm")
    os.environ["XDG_CACHE_HOME"] = str(root / "cache")
    os.environ["PYTHONUTF8"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"


def model_path(root, name):
    repo, revision = MODELS[name]
    return root / "hf" / "hub" / ("models--" + repo.replace("/", "--")) / "snapshots" / revision


def model_ready(root, name):
    path = model_path(root, name)
    if not (path / "config.json").is_file() or not (path / "tokenizer_config.json").is_file():
        raise ValueError(f"Run download for {name} first: {path}")
    weight = "pytorch_model.bin" if name == "embedding" else "model.safetensors"
    index = path / (weight + ".index.json")
    shards = set(json.loads(index.read_text(encoding="utf-8"))["weight_map"].values()) if index.is_file() else {weight}
    if any(not (path / shard).is_file() or not (path / shard).stat().st_size for shard in shards):
        raise ValueError(f"Model snapshot {name} is missing one or more weight files")
    return path


def run_owned(command, cutoff):
    posix = os.name == "posix"
    child = subprocess.Popen(command, cwd=ROOT, start_new_session=posix)
    try:
        timeout = max(0, (cutoff - datetime.now(timezone.utc)).total_seconds())
        status = child.wait(timeout=timeout)
    except (KeyboardInterrupt, subprocess.TimeoutExpired):
        if posix:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        else:
            child.terminate()
        try:
            child.wait(timeout=180)
        except subprocess.TimeoutExpired:
            if posix:
                os.killpg(child.pid, signal.SIGKILL)
            else:
                child.kill()
            child.wait()
        raise SystemExit("Stopped the owned job at the requested boundary.")
    if status:
        raise subprocess.CalledProcessError(status, command)


def subprocess_python(cutoff, script, *arguments):
    run_owned([sys.executable, "-X", "utf8", str(ROOT / script), *map(str, arguments)], cutoff)


def lease_deadline(args):
    if not args.expires_at:
        raise ValueError("Pass the platform's absolute expiry via --expires-at.")
    expires = datetime.fromisoformat(args.expires_at)
    minutes = args.reserve_minutes
    if minutes is None:
        minutes = args.reserve_hours * 60 if args.reserve_hours is not None else 90
    if expires.utcoffset() is None or not math.isfinite(minutes) or minutes < 5:
        raise ValueError("Use a time zone offset and a positive export allowance.")
    return expires - timedelta(minutes=minutes)


def lease(args):
    if not args.gpu or not re.fullmatch(r"GPU-[a-fA-F0-9-]+", args.gpu):
        raise ValueError("Pass the assigned GPU UUID via --gpu.")
    deadline = lease_deadline(args)
    if datetime.now(timezone.utc) >= deadline:
        raise ValueError(f"Reached the planned run cutoff {deadline.isoformat()}; export or back up now.")
    gpu = subprocess.check_output(
        ["nvidia-smi", "-i", args.gpu,
         "--query-gpu=uuid,name,memory.total,memory.free", "--format=csv,noheader,nounits"],
        text=True).strip().split(",")
    uuid, name, total, free = [part.strip() for part in gpu]
    if uuid.lower() != args.gpu.lower() or "A100" not in name or int(total) < 76000:
        raise ValueError("The assigned device is not the expected 80GB A100.")
    inherited = os.environ.get("CUDA_VISIBLE_DEVICES")
    if inherited is not None:
        visible = [part.strip().lower() for part in inherited.split(",")]
        if not any(part.startswith("gpu-") and uuid.lower().startswith(part) for part in visible):
            probe = subprocess.run(
                [sys.executable, "-c",
                 "import torch; print(*(str(torch.cuda.get_device_properties(i).uuid)"
                 " for i in range(torch.cuda.device_count())))"],
                capture_output=True, text=True, check=True)
            if not any(row.strip().lower().removeprefix("gpu-") == uuid.lower().removeprefix("gpu-")
                       for row in probe.stdout.split()):
                raise ValueError("The assigned UUID was not verified within the inherited CUDA visibility.")
    needs_card = args.command in ("mine", "train", "qwen") or (
        args.command == "measure" and args.scorer_device == "cuda")
    if needs_card:
        processes = subprocess.check_output(
            ["nvidia-smi", "-i", uuid, "--query-compute-apps=pid", "--format=csv,noheader"], text=True)
        if any(line.strip().isdigit() for line in processes.splitlines()):
            raise ValueError("The allocated card still has a compute process. Check and stop your own job first.")
    print(f"GPU {uuid} | {name} | free {free}/{total} MiB | hard cutoff {deadline.isoformat()}", flush=True)
    os.environ["CUDA_VISIBLE_DEVICES"] = uuid
    return deadline


def backup(root, output):
    from commerce_backup import publish, sha256

    output = Path(output).resolve()
    sidecar = output.with_suffix(output.suffix + ".sha256")
    if output.is_relative_to(root) or output.exists() or os.path.lexists(sidecar):
        raise ValueError("Choose a new archive path outside the run root, on your transfer disk.")
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = [folder for folder in ("groups", "train", "reports") if (root / folder).is_dir()]
    if not payload:
        raise ValueError("No run outputs available")
    with tempfile.TemporaryDirectory(prefix=".shopfaq-archive-", dir=output.parent) as scratch:
        stage = Path(scratch)
        temporary = stage / "backup.tar"
        if "train" in payload:
            from train_support import run_lock

            with run_lock(root / "train"):
                steps, skipped = write_archive(root, temporary, payload)
        else:
            steps, skipped = write_archive(root, temporary, payload)
        verify_archive_payload(temporary)
        with temporary.open("rb+") as tar:
            os.fsync(tar.fileno())
        digest = stage / "backup.sha256"
        with digest.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(f"{sha256(temporary)}  {output.name}\n")
            stream.flush()
            os.fsync(stream.fileno())
        # Publish the archive last, after its checksum is durable.
        publish(digest, sidecar)
        try:
            publish(temporary, output)
        except OSError:
            sidecar.unlink()
            raise
    if skipped:
        for name, reason in skipped.items():
            print(f"Excluded {name}: {reason}", file=sys.stderr)
        print(f"Newest verified checkpoint in archive: step-{max(steps):08d}", file=sys.stderr)
    print(output)


def verify_archive_payload(temporary):
    from lease_archive import safe_name

    with tarfile.open(temporary, mode="r:") as archive:
        entries = archive.getmembers()
        if not entries:
            raise ValueError("Empty backup")
        names = set()
        for entry in entries:
            name = safe_name(entry.name)
            folded = entry.name.casefold()
            if folded in names or not (entry.isfile() or entry.isdir()):
                raise ValueError(f"Conflicting or unsupported archive member: {entry.name}")
            names.add(folded)
            if not entry.isfile() or name.name != "complete.json":
                continue
            with archive.extractfile(entry) as metadata:
                committed = json.load(metadata)
            for relative, expected in committed["files"].items():
                item = safe_name(f"{name.parent.as_posix()}/{relative}").as_posix()
                checksum = hashlib.sha256()
                with archive.extractfile(item) as data:
                    for chunk in iter(lambda: data.read(8 * 1024 * 1024), b""):
                        checksum.update(chunk)
                if checksum.hexdigest() != expected:
                    raise ValueError(f"Archive checksum mismatch: {item}")


def write_archive(root, temporary, payload):
    from lease_archive import GENERATION, STAGING_PREFIXES, inspect_project

    result, _, kept, skipped = inspect_project(root, recover=True)
    steps = result["checkpoint_steps"]

    def include(entry):
        path = PurePosixPath(entry.name)
        if path.name == ".run.lock" or path.name.startswith(STAGING_PREFIXES):
            return None
        parts = path.parts
        if len(parts) >= 3 and parts[0] == "train":
            folder, name = parts[1:3]
            if folder in {"checkpoints", "export"} and name not in {"owner.json", "best.json"}:
                if (folder, name) not in kept:
                    return None
            if skipped and folder == "development":
                match = GENERATION.fullmatch(PurePosixPath(name).stem)
                if match and int(match["step"]) > max(steps):
                    return None
        if skipped and parts in {("train", "result.json"), ("train", "export", "best.json")}:
            return None
        return entry

    with tarfile.open(temporary, mode="x") as archive:
        for folder in payload:
            archive.add(root / folder, arcname=folder, filter=include)
    return steps, skipped


def training_options(root, args):
    receipt = None
    groups = root / "groups"
    if has_model_profile(root):
        from stage_model_profile import verify_installed

        receipt = verify_installed(groups)
        if receipt["mode"] == "long_probe":
            probe = receipt["probe"]
            if (not args.run_name.startswith("probe-") or args.stop_after_step != 1
                    or args.batch_size != probe["batch_size"] or args.microbatch != probe["microbatch"]
                    or probe["max_length"] != 512 or probe["seed"] != args.seed):
                raise ValueError("Long probe requires its staged batch sizes, the default 512 tokens and seed 17, "
                                 "a probe-* run name, and --stop-after-step 1.")
    if args.eval_every == "epoch":
        if receipt:
            rows = receipt["files"]["train.jsonl"]["rows"]
        else:
            with (groups / "train.jsonl").open(encoding="utf-8-sig") as source:
                rows = sum(bool(line.strip()) for line in source)
        eval_steps = math.ceil(rows / args.batch_size)
    else:
        eval_steps = int(args.eval_every)
    if eval_steps < 1:
        raise ValueError("Evaluation cadence and group count must be positive.")
    selection_metric = args.selection_metric or ("all-evidence-at-3" if receipt else "ndcg-at-10")
    return ["--epochs", str(args.epochs), "--lr", str(args.lr), "--eval-every", str(eval_steps),
            "--seed", str(args.seed), "--save-every", str(args.save_every),
            "--selection-metric", selection_metric]


def has_model_profile(root):
    return any((root / "groups" / name).exists() for name in ("profile-stage.json", "source-manifest.json"))


def main():
    parser = argparse.ArgumentParser(formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--root", required=True, type=Path, help="Explicit persistent shopfaq directory")
    parser.add_argument("--gpu", help="Assigned 107 GPU UUID")
    parser.add_argument("--expires-at", help="Absolute ISO time with zone, from 107")
    reserve = parser.add_mutually_exclusive_group()
    reserve.add_argument("--reserve-minutes", type=float, help="Per-lease checkpoint and export allowance (default 90)")
    reserve.add_argument("--reserve-hours", type=float, help="Per-lease allowance in hours")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    download = commands.add_parser("download")
    download.add_argument("models", choices=list(MODELS), nargs="+")
    commands.add_parser("preflight")
    commands.add_parser("mine")
    train = commands.add_parser("train")
    train.add_argument("--microbatch", type=int, default=8)
    train.add_argument("--batch-size", type=int, default=16)
    train.add_argument("--run-name", default="train")
    train.add_argument("--stop-after-step", type=int)
    train.add_argument("--epochs", type=int, default=2)
    train.add_argument("--lr", type=float, default=1e-5)
    train.add_argument("--seed", type=int, default=17)
    train.add_argument("--save-every", type=int, default=15)
    train.add_argument("--eval-every", default="100", help="Positive optimizer update interval, or epoch")
    train.add_argument("--selection-metric", choices=("all-evidence-at-3", "ndcg-at-10", "safe-source-at-1", "safe-action-at-1"),
                       help="Override checkpoint selection for a controlled comparison")
    serve = commands.add_parser("qwen")
    serve.add_argument("--port", default=8000, type=int)
    serve.add_argument("--vram", default=.90, type=float)
    serve.add_argument("--context-length", type=int, choices=(4096, 8192), default=4096)
    measure = commands.add_parser("measure")
    measure.add_argument("--split", choices=("dev", "test"), default="dev")
    measure.add_argument("--use-tuned", action="store_true", help="Select tuned weights based on dev evidence")
    measure.add_argument("--llm-url")
    measure.add_argument("--scorer-device", choices=("cpu", "cuda"), default="cuda")
    backup_command = commands.add_parser("backup")
    backup_command.add_argument("archive", type=Path)
    restore_command = commands.add_parser("restore")
    restore_command.add_argument("archive", type=Path, help="Trusted own run backup with adjacent SHA-256 file")
    args = parser.parse_args()
    root = args.root.expanduser().resolve()
    manifest = root / ".shopfaq-workspace"
    if args.command == "restore":
        from lease_archive import restore

        if root == ROOT or root.is_relative_to(ROOT) or ROOT.is_relative_to(root):
            raise ValueError("Restore outside the repository to a fresh run directory.")
        result = restore(args.archive, root)
        print(json.dumps(result, ensure_ascii=False))
        return
    if args.command == "init":
        if root.exists() and any(root.iterdir()) and not manifest.is_file():
            raise ValueError("Initialize a new, empty shopfaq-only directory.")
        root.mkdir(parents=True, exist_ok=True)
        manifest.touch(exist_ok=True)
        print(f"{root} | {shutil.disk_usage(root).free / 2**30:.1f} GiB free")
        return
    if not manifest.is_file() or root == ROOT or root.is_relative_to(ROOT) or ROOT.is_relative_to(root):
        raise ValueError("Run init in a dedicated persistent run directory outside the repo.")
    install_environment(root)
    if args.command == "download":
        from huggingface_hub import snapshot_download

        for name in args.models:
            repo, revision = MODELS[name]
            patterns = PATTERNS + (["pytorch_model.bin"] if name == "embedding" else [])
            snapshot_download(repo, revision=revision, allow_patterns=patterns, max_workers=3)
            print(model_ready(root, name), flush=True)
        return
    if args.command == "backup":
        backup(root, args.archive)
        return
    if args.command == "mine" and has_model_profile(root):
        raise ValueError("Frozen model profile already installed. Mine into a separate run directory.")
    options = []
    if args.command == "train":
        if (not re.fullmatch(r"(?:train|probe-[a-z0-9-]+)", args.run_name)
                or not 1 <= args.microbatch <= args.batch_size or args.epochs < 1
                or not math.isfinite(args.lr) or args.lr <= 0
                or args.save_every < 1 or not 0 <= args.seed < 2**32):
            raise ValueError("Use a valid run name, positive epochs/LR, and microbatch <= batch-size.")
        options = training_options(root, args)
    deadline = lease(args)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if args.command == "preflight":
        import torch
        from transformers.utils.import_utils import check_torch_load_is_safe

        check_torch_load_is_safe()
        if torch.cuda.device_count() != 1 or not torch.cuda.is_bf16_supported():
            raise ValueError("Expected exactly one visible CUDA device with BF16 support.")
        print(f"PyTorch {torch.__version__} | CUDA {torch.version.cuda} | BF16 available")
        for name in MODELS:
            try:
                print(name, model_ready(root, name))
            except ValueError:
                print(name, "pending")
        print(f"Persistent free storage {shutil.disk_usage(root).free / 2**30:.1f} GiB")
    elif args.command == "mine":
        from stage_model_profile import reserve_mining_groups

        reserve_mining_groups(root)
        for split in ("train", "dev"):
            subprocess_python(deadline, "mine.py", "--cases", ROOT / "data" / "cases" / f"{split}.jsonl",
                              "--output", root / "groups" / f"{split}.jsonl",
                              "--embedding", model_ready(root, "embedding"), "--device", "cuda")
    elif args.command == "train":
        optional = ["--stop-after-step", str(args.stop_after_step)] if args.stop_after_step is not None else []
        subprocess_python(deadline + timedelta(minutes=3), "train.py", "--train", root / "groups" / "train.jsonl", "--dev",
                          root / "groups" / "dev.jsonl", "--run-root", root / args.run_name, "--device", "cuda",
                          "--model-dir", model_ready(root, "reranker"), "--stop-at", deadline.isoformat(),
                          "--batch-size", args.batch_size, "--microbatch", args.microbatch,
                          "--max-length", 512, *options, *optional)
    elif args.command == "qwen":
        if not .70 <= args.vram <= .95:
            raise ValueError("Keep Qwen reservation within 0.70–0.95 of the card.")
        run_owned(["vllm", "serve", str(model_ready(root, "qwen")), "--host", "127.0.0.1",
                        "--port", str(args.port), "--served-model-name", MODELS["qwen"][0], "--dtype", "bfloat16",
                        "--language-model-only", "--gpu-memory-utilization", str(args.vram),
                        "--max-model-len", str(args.context_length),
                        "--max-num-seqs", "16"], deadline)
    elif args.command == "measure":
        baseline = model_ready(root, "reranker")
        try:
            manifest_path = root / "train" / "export" / "best.json"
            best = manifest_path.parent / json.loads(manifest_path.read_text(encoding="utf-8"))["directory"]
        except (OSError, KeyError, ValueError):
            best = None
        chosen = best if best and args.use_tuned else baseline
        both = ["--base-reranker", str(baseline)] if args.use_tuned and best else []
        if args.use_tuned and not best:
            raise ValueError("No compatible tuned export is available")
        report = root / "reports" / (args.split + ("-tuned.json" if both else "-base.json"))
        if args.split == "test":
            dev = report.with_name(report.name.replace("test-", "dev-", 1))
            if not dev.is_file():
                raise ValueError("Run the matching development comparison before opening the sealed test.")
            if any(report.parent.joinpath(name).is_file() for name in ("test-base.json", "test-tuned.json")):
                raise ValueError("The sealed test already has a report. Preserve the result and the Dev decision.")
        optional = ["--llm-url", args.llm_url] if args.llm_url else []
        subprocess_python(deadline, "evaluate.py", "--device", args.scorer_device, "--embedding", model_ready(root, "embedding"),
                          "--cases", ROOT / "data" / "cases" / f"{args.split}.jsonl", "--reranker", chosen,
                          "--output", report, "--label", "模型对照 " + args.split,
                          "--hardware", "A100 80GB" if args.scorer_device == "cuda" else "107 CPU",
                          *both, *optional)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
