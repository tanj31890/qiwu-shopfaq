"""Run the purchased-item panel with three ranking modes against isolated local stores."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import file_digest
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
MODES = {"off": ["--catalogue-only"], "base": ["--ablate-adapter"], "tuned": []}
SOURCES = ("start.py", "work/v169-runtime/store_field_roles.py", "work/v169-recovery/purchased_answers.py", "work/v169-recovery/service_guide.py",
           "work/v169-model/field_suggestions.py", "work/v169-recovery/field_ranking_cache.py",
           "work/v169-targeted-panel/selected.pt", "checks/purchased-model-impact.py", "checks/purchased-model-transfer.py",
           "checks/purchased-model-impact-panel.tsv", "checks/purchased-model-transfer-panel.tsv",
           "checks/purchased-model-comparison.py", "checks/purchased-model-coverage.py",
           "checks/purchased-model-coverage-panel.tsv","checks/purchased-model-validation.py",
           "checks/purchased-model-validation-panel.tsv",
           "checks/purchased-model-generalization.py", "checks/purchased-model-generalization-panel.tsv")


def fingerprints():
    values = {}
    for name in SOURCES:
        with (PROJECT/name).open("rb") as stream:
            values[name] = file_digest(stream, "sha256").hexdigest()
    return values


def matches(status, arm):
    return (status.get("enabled") is (arm != "off") and status.get("ready") is (arm != "off")
            and bool(status.get("adapter_ablated")) == (arm == "base"))


@contextmanager
def server(root, arm):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    command = [sys.executable, "-B", str(PROJECT/"start.py"), "--demo-login", "--port", str(port),
               "--state-dir", str(root/arm), *MODES[arm]]
    env = {k:v for k,v in os.environ.items() if not k.startswith("SHOPFAQ_")}
    with (root/(arm+".log")).open("w", encoding="utf8") as log:
        process = subprocess.Popen(command, env=env, cwd=PROJECT, stdout=log, stderr=log,
                                   start_new_session=os.name != "nt")
        try:
            end = time.monotonic()+240
            while time.monotonic() < end and process.poll() is None:
                try:
                    with urlopen(origin+"/api/commerce/field-suggestions",timeout=3) as response:
                        if matches(json.load(response), arm):
                            break
                except OSError:
                    pass
                time.sleep(.7)
            else:
                message = (root/(arm+".log")).read_text(encoding="utf8",errors="replace")[-2000:]
                raise RuntimeError(f"{arm} failed to prepare: {message}")
            yield origin
        finally:
            if process.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],stdout=subprocess.DEVNULL,check=True)
                else:
                    os.killpg(process.pid,signal.SIGTERM)
                process.wait(timeout=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-coverage", type=Path, help="Coverage run from the previous release, defaults to bundled record")
    parser.add_argument("--previous-validation", type=Path, help="Independent validation from the previous release")
    parser.add_argument("--previous-generalization", type=Path, help="Held-out catalogue component run from the previous release")
    parser.add_argument("--parallel", action="store_true", help="Run catalogue/base and tuned servers concurrently if memory permits")
    args = parser.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    panels = {"impact": {}, "transfer": {}}
    pins = fingerprints()
    references = {}
    with TemporaryDirectory(dir=args.output.resolve().parent, prefix="rank-panel-") as directory:
        root = Path(directory)
        def collect(name, arm, run):
            expected = "tuned" if arm == "previous" else arm
            if not run["complete"] or not all(matches(run[key],expected) for key in
                                               ("model_status_before","model_status_after")):
                raise RuntimeError(f"{arm} changed model state during the run")
            run.pop("origin", None)
            panel = (run["panel_sha256"],run["purchased_snapshot_sha256"], [row["case"] for row in run["rows"]])
            if name in references and references[name] != panel:
                raise RuntimeError("Product snapshot or case list differs across arms")
            references[name] = panel
            panels.setdefault(name, {})[arm] = run

        def execute(name, arm, *arguments):
            result = root/f"{arm}-{name}.json"
            script = HERE/f"purchased-model-{name}.py"
            subprocess.run([sys.executable, "-B", "-X", "utf8", str(script), *arguments, "--output", str(result)],
                           check=True, stdout=subprocess.DEVNULL)
            return name, arm, json.loads(result.read_bytes())

        def evaluate(group):
            results = []
            for arm in group:
                if arm == "component":
                    results.append(execute("generalization", "tuned"))
                    continue
                with server(root, arm) as origin:
                    names = ("impact","transfer","coverage","validation") if arm == "tuned" else ("impact","transfer")
                    for name in names:
                        results.append(execute(name, arm, origin))
            return results

        with ThreadPoolExecutor(2 if args.parallel else 1) as pool:
            for batch in pool.map(evaluate, (("tuned",), ("component","off","base"))):
                for row in batch:
                    collect(*row)
        for name, path in (("coverage", args.previous_coverage), ("validation", args.previous_validation),
                           ("generalization", args.previous_generalization)):
            if path is not None:
                previous = json.loads(path.read_bytes())
            else:
                bundled = PROJECT/"work/v169-runtime/purchased-model-results.json"
                previous = json.loads(bundled.read_bytes())[name]["previous"]
            collect(name, "previous", previous)
    if pins != fingerprints():
        raise RuntimeError("Source or model changed during evaluation")
    result = {"source_sha256":pins,"runs":panels.pop("impact"),**panels}
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
