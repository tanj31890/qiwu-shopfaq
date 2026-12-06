"""Run the final held-out consult panel with the established scope audit rubric."""

from collections import Counter
import csv
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
PANEL = HERE / "panel.tsv"
PANEL_SHA256 = "b23b71616f312299c3f3fd97dda14acbe4144800216f9737c166d67e5c989a27"


def main():
    helper = HERE.parent / "scope-audit" / "eval.py"
    spec = spec_from_file_location("consult_release_scope_runner", helper)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)

    def cases_for(coverage):
        raw = PANEL.read_bytes()
        if sha256(raw).hexdigest() != PANEL_SHA256:
            raise RuntimeError("Frozen release consultation panel changed")
        owners = {order: account for account, orders in coverage.ORDERS.items() for order in orders}
        cases = []
        for row in csv.reader(raw.decode("utf8").splitlines(), delimiter="\t"):
            if not row or row[0].startswith("#"):
                continue
            topic, order, line, mode, question, field, objects, *need = row
            if topic == "packaging":
                group = "listed_package" if mode == "fact" else "unlisted_package"
            else:
                group = runner.TOPICS[topic]
            cases.append(dict(id=f"R{len(cases) + 1:02d}", topic=topic, group=group, order=order, line=line,
                              account=owners[order], mode=mode, question=question, field=field,
                              objects=objects.split("|"), need=need[0].split("|") if need else []))
        assert Counter(case["group"] for case in cases) == dict(
            listed_package=3, unlisted_package=3, capacity=2, usage=4, order_service=6)
        return cases

    runner.PANEL_SHA256 = PANEL_SHA256
    runner.cases_for = cases_for
    runner.ADDITIONAL_MISSING["size_missing"] = re.compile(r"尺寸|胸围|长度|宽度|测量|规格|型号")
    runner.__file__ = __file__
    runner.main()


if __name__ == "__main__":
    main()
