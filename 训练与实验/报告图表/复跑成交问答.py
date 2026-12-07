r"""Replay the sealed purchased-item panels in base and released LoRA modes.

From the workspace root, create a Python 3.14 environment and install the
released Windows CPU dependencies, including the PDF catalogue parser:

    py -3.14 -m venv .venv-paired
    .venv-paired\Scripts\python.exe -m pip install -r requirements-windows-cpu.txt
    .venv-paired\Scripts\python.exe -X utf8 训练与实验/报告图表/复跑成交问答.py --output paired.json

The bundled BGE and approved LoRA weight files must be present. Use --output
to preserve an earlier run. Use --parallel only for verdicts, as concurrent
CPU work may affect timings. Generalization runs at the component boundary.
Validation and coverage use the loopback HTTP service and isolated demo accounts.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import file_digest
from importlib.metadata import version
from importlib.util import find_spec, module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep


HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "商城系统"
CHECKS = APP / "checks"
WORK = APP / "work"
RECEIPT = WORK / "v169-targeted-panel/result.json"
RELEASE_RESULTS = WORK / "v169-runtime/purchased-model-results.json"
MODEL_FILES = WORK / "v169-model/bge.json"
PANELS = {"generalization": 30, "validation": 48, "coverage": 64}
ARMS = ("base", "tuned")
RUNTIME_SOURCES = ("work/v169-runtime/host.py", "work/v169-recovery/bind_checkpoint.py",
                   "work/v169-model/bge.json")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def comparison_runner():
    spec = spec_from_file_location("comparison", CHECKS / "purchased-model-comparison.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def source_fingerprints(comparison):
    return {**comparison.fingerprints(), **{name: digest(APP / name) for name in RUNTIME_SOURCES}}


def execute(root, panel, arm, *arguments):
    raw = root / f"{panel}-{arm}.json"
    print(f"Starting {panel} {arm}", flush=True)
    subprocess.run([sys.executable, "-B", "-X", "utf8", str(CHECKS / f"purchased-model-{panel}.py"),
                    *arguments, "--output", str(raw)], env={k: v for k, v in os.environ.items()
                    if not k.startswith("SHOPFAQ_")}, check=True)
    return read(raw)


def scored(row):
    answer = row["response"].get("product_answer") or {}
    return dict(verdict=row["verdict"], ms=row["ms"], method=answer.get("method", "no_answer"),
                answered_field=answer.get("field"))


def checked(panel, runs, expected, comparison, source_pins):
    references = ("panel_sha256", "purchased_snapshot_sha256")
    expected_cases = [row["case"] for row in expected["rows"]]
    arms = {}
    for arm, run in runs.items():
        before, after = run["model_status_before"], run["model_status_after"]
        if not (run["complete"] and before == after and comparison.matches(before, arm)
                and before["model"] == expected["model_status_before"]["model"]):
            raise RuntimeError(f"{panel} {arm} model or run state differs")
        if any(run[key] != expected[key] for key in references):
            raise RuntimeError(f"{panel} {arm} panel or purchase snapshot differs from the release")
        if [row["case"] for row in run["rows"]] != expected_cases or len(run["rows"]) != PANELS[panel]:
            raise RuntimeError(f"{panel} {arm} case sequence differs from the release")
        if panel == "generalization":
            if (run["transport"] != expected["transport"]
                    or run["product_reply_sha256"] != source_pins["work/v169-recovery/purchased_answers.py"]):
                raise RuntimeError(f"{panel} {arm} answer component differs from the current checkout")
        elif not run["access_isolation_verified"] or run["snapshot_by_account"] != expected["snapshot_by_account"]:
            raise RuntimeError(f"{panel} {arm} access isolation or account snapshots differ")
        arms[arm] = dict(model_status_before=before, model_status_after=after, summary=run["summary"])
    rows = [dict(case=base["case"], base=scored(base), tuned=scored(tuned))
            for base, tuned in zip(runs["base"]["rows"], runs["tuned"]["rows"], strict=True)]
    return dict(transport=expected.get("transport", "loopback_http"), **{key: expected[key] for key in references},
                arms=arms, rows=rows)


def save(path, result):
    staged = path.with_suffix(path.suffix + ".staged")
    staged.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    staged.replace(path)


def checkout_commit():
    git = subprocess.run(["git", "-C", str(APP), "rev-parse", "HEAD"],
                         capture_output=True, text=True, check=True)
    return git.stdout.strip()


def wait_for_collected(path):
    deadline = monotonic() + 900
    while monotonic() < deadline:
        try:
            result = read(path)
            if result["complete"]:
                return result
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        sleep(0.2)
    raise RuntimeError(f"Collected run did not complete: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panels", nargs="+", choices=PANELS, default=list(PANELS))
    parser.add_argument("--output", type=Path, default=HERE / "端到端同题结果.json")
    parser.add_argument("--parallel", action="store_true")
    parser.add_argument("--collected-generalization", type=Path, nargs=2, metavar=("BASE", "TUNED"),
                        help="Wait for, check and package two independently started component runs")
    parser.add_argument("--collected-http", type=Path,
                        help="Wait for, check and package existing raw HTTP records named PANEL-ARM.json")
    args = parser.parse_args()
    http_panels = [panel for panel in args.panels if panel != "generalization"]
    if http_panels and not args.collected_http and find_spec("pdfplumber") is None:
        parser.error("HTTP panels require the parser in requirements-windows-cpu.txt")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1",
                      OMP_NUM_THREADS="6", MKL_NUM_THREADS="6", TOKENIZERS_PARALLELISM="false")
    comparison = comparison_runner()
    expected = read(RELEASE_RESULTS)
    receipt = read(RECEIPT)
    release_results_sha256 = digest(RELEASE_RESULTS)
    pins = source_fingerprints(comparison)
    adapter = receipt["arms"][receipt["selected_weight"]]
    if pins["work/v169-targeted-panel/selected.pt"] != adapter:
        raise RuntimeError("Adapter file differs from the release receipt")
    result = dict(complete=False, device="cpu", torch_threads=6, parallel_panels=args.parallel,
                  checkout_commit=checkout_commit(),
                  environment=dict(python=platform.python_version(), system=platform.platform(),
                                   packages={name: version(name) for name in ("torch", "transformers", "peft")}),
                  base_sha256=read(MODEL_FILES)["files"], selected_weight=receipt["selected_weight"],
                  adapter_sha256=adapter, release_receipt_sha256=digest(RECEIPT),
                  source_sha256=pins, panels={})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="shopfaq-paired-") as temporary:
        root = Path(temporary)
        if os.name == "nt":
            os.environ["LOCALAPPDATA"] = str(root / "profile")

        def generalization():
            if args.collected_generalization:
                runs = dict(zip(ARMS, map(wait_for_collected, args.collected_generalization), strict=True))
            else:
                runs = {arm: execute(root, "generalization", arm, *comparison.MODES[arm]) for arm in ARMS}
            return {"generalization": runs}

        def http(panels):
            if args.collected_http:
                return {panel: {arm: wait_for_collected(args.collected_http / f"{panel}-{arm}.json")
                                for arm in ARMS} for panel in panels}
            runs = {panel: {} for panel in panels}
            for arm in ARMS:
                with comparison.server(root, arm) as origin:
                    for panel in panels:
                        runs[panel][arm] = execute(root, panel, arm, origin)
            return runs

        with ThreadPoolExecutor(max_workers=2 if args.parallel else 1) as executor:
            jobs = []
            if "generalization" in args.panels:
                jobs.append(executor.submit(generalization))
            if http_panels:
                jobs.append(executor.submit(http, http_panels))
            for job in as_completed(jobs):
                for panel, runs in job.result().items():
                    result["panels"][panel] = checked(panel, runs, expected[panel]["tuned"], comparison, pins)
                save(args.output, result)
    if (pins != source_fingerprints(comparison) or result["checkout_commit"] != checkout_commit()
            or result["release_receipt_sha256"] != digest(RECEIPT)
            or release_results_sha256 != digest(RELEASE_RESULTS)):
        raise RuntimeError("Release sources changed during measurement")
    result["complete"] = True
    save(args.output, result)


if __name__ == "__main__":
    main()
