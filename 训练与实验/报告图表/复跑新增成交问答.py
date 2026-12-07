r"""Replay the 40 impact and 24 transfer questions in both released CPU modes.

From the workspace root with the project's Windows CPU dependencies installed:

    python -B -X utf8 训练与实验/报告图表/复跑新增成交问答.py

By default the two arms run sequentially. --parallel runs separate servers at
the same time for a faster verdict comparison, with possible CPU contention
in the recorded request timings. --raw-dir also preserves the raw responses.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from importlib.util import find_spec, module_from_spec, spec_from_file_location
import os
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
import unicodedata


HERE = Path(__file__).resolve().parent
PANELS = {"impact": ("runs", 40), "transfer": ("transfer", 24)}
ARMS = ("base", "tuned")


def load_replay():
    spec = spec_from_file_location("paired_replay", HERE / "复跑成交问答.py")
    replay = module_from_spec(spec)
    spec.loader.exec_module(replay)
    return replay


def build_panel(name, runs, release, row_count, comparison, scored):
    references = ("panel_sha256", "purchased_snapshot_sha256")
    expected_cases = [row["case"] for row in release["rows"]]
    arms = {}
    for arm in ARMS:
        run = runs[arm][name]
        before, after = run["model_status_before"], run["model_status_after"]
        if not (run["complete"] and before == after and comparison.matches(before, arm)
                and before["model"] == release["model_status_before"]["model"]):
            raise RuntimeError(f"{name} {arm} failed model-state verification")
        if any(run[key] != release[key] for key in references):
            raise RuntimeError(f"{name} {arm} differs from the frozen panel or purchased snapshot")
        actual_cases = [row["case"] for row in run["rows"]]
        if actual_cases != expected_cases or len(actual_cases) != row_count:
            raise RuntimeError(f"{name} {arm} differs from the frozen question list")
        if name == "transfer" and (run["demo_account"] != "demo-02" or not run["access_isolation_verified"]):
            raise RuntimeError(f"{name} {arm} failed second-account isolation")
        arms[arm] = dict(model_status_before=before, model_status_after=after, summary=run["summary"])
    base, tuned = (runs[arm][name]["rows"] for arm in ARMS)
    rows = [dict(case=base_row["case"], base=scored(base_row), tuned=scored(tuned_row))
            for base_row, tuned_row in zip(base, tuned, strict=True)]
    return dict(transport="loopback_http", **{key: release[key] for key in references}, arms=arms, rows=rows)


def normalized(question):
    return "".join(unicodedata.normalize("NFKC", question).split()).casefold()


def questions(panels):
    return [normalized(row["case"]["question"]) for panel in panels.values() for row in panel["rows"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "新增问答配对.json")
    parser.add_argument("--reference", type=Path, default=HERE / "端到端同题结果.json")
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--parallel", action="store_true")
    parser.add_argument("--threads", type=int, choices=range(1, 7), default=3)
    args = parser.parse_args()
    if find_spec("pdfplumber") is None:
        parser.error("Install the catalogue parser in requirements-windows-cpu.txt")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
                      OMP_NUM_THREADS=str(args.threads), MKL_NUM_THREADS=str(args.threads),
                      TOKENIZERS_PARALLELISM="false")
    replay = load_replay()
    comparison = replay.comparison_runner()
    release = replay.read(replay.RELEASE_RESULTS)
    receipt = replay.read(replay.RECEIPT)
    retained = replay.read(args.reference)
    base_hashes = replay.read(replay.MODEL_FILES)["files"]
    pins = replay.source_fingerprints(comparison)
    release_hash = replay.digest(replay.RELEASE_RESULTS)
    receipt_hash = replay.digest(replay.RECEIPT)
    reference_hash = replay.digest(args.reference)
    adapter = receipt["arms"][receipt["selected_weight"]]
    if pins["work/v169-targeted-panel/selected.pt"] != adapter:
        raise RuntimeError("Adapter file differs from the release receipt")
    if not retained["complete"] or base_hashes != retained["base_sha256"] or adapter != retained["adapter_sha256"]:
        raise RuntimeError("Existing paired evaluation did not use the same released weights")
    commit = replay.checkout_commit()
    if args.raw_dir:
        args.raw_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="shopfaq-paired-extra-") as temporary:
        root = Path(temporary)
        if os.name == "nt":
            os.environ["LOCALAPPDATA"] = str(root / "profile")

        def execute(arm):
            with comparison.server(root, arm) as origin:
                return {panel: replay.execute(args.raw_dir or root, panel, arm, origin) for panel in PANELS}

        with ThreadPoolExecutor(max_workers=2 if args.parallel else 1) as pool:
            runs = dict(zip(ARMS, pool.map(execute, ARMS), strict=True))

    panels = {name: build_panel(name, runs, release[key]["tuned"], count, comparison, replay.scored)
              for name, (key, count) in PANELS.items()}
    extra_questions = questions(panels)
    if len(set(extra_questions)) != sum(count for _, count in PANELS.values()):
        raise RuntimeError("Extra questions contain duplicates after normalizing Unicode and whitespace")
    if set(extra_questions).intersection(questions(retained["panels"])):
        raise RuntimeError("Extra questions overlap the previous paired evaluation")
    if (pins != replay.source_fingerprints(comparison) or commit != replay.checkout_commit()
            or receipt_hash != replay.digest(replay.RECEIPT) or release_hash != replay.digest(replay.RELEASE_RESULTS)
            or reference_hash != replay.digest(args.reference)):
        raise RuntimeError("Evaluation sources or reference results changed during measurement")
    result = dict(complete=True, device="cpu", torch_threads=args.threads, parallel_arms=args.parallel,
                  checkout_commit=commit, reference_sha256=reference_hash, reference_overlap=0,
                  environment=dict(python=platform.python_version(), system=platform.platform(),
                                   packages={name: version(name) for name in ("torch", "transformers", "peft")}),
                  base_sha256=base_hashes, selected_weight=receipt["selected_weight"],
                  adapter_sha256=adapter, release_receipt_sha256=receipt_hash,
                  release_results_sha256=release_hash, source_sha256=pins, panels=panels)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    replay.save(args.output, result)


if __name__ == "__main__":
    main()
