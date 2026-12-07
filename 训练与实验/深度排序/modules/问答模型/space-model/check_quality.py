"""Exercise the published grade path with two independently constructed synthetic panels."""

from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from quality_gate import attach


HERE = Path(__file__).resolve().parent
WORK = HERE.parent


def old_runner():
    path = WORK / "v167-training/postflight.py"
    sys.path.insert(0, str(path.parent))
    try:
        spec = importlib.util.spec_from_file_location("v167_grade_fixture", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.evaluator()
    finally:
        sys.path.pop(0)


def panel_fixture(name, families, intents, width):
    cases, labels, perfect = [], {}, {}
    fields = {f"字段{i}":f"测试量{i}" for i in range(width)}
    catalogue = {}
    for index in range(families):
        family = f"synthetic-{name}-{index}"
        catalogue[family] = {field:{"reference":ref} for field,ref in fields.items()}
        for intent in range(intents):
            target = list(fields)[intent % width]
            for present in (True, False):
                key = f"{family}-{intent}-{int(present)}"
                case = dict(id=key, family=family, category="测试", fields=fields,
                            turns=[f"测试第{intent}个问题"], menu={})
                answers = {}
                for i, field in enumerate(fields):
                    valid = present or field != target
                    revision = "现版" if valid else "旧版"
                    evidence = f"卡{i}-{revision}"
                    case["menu"][evidence] = (
                        f"虚构商品资料｜测试作者｜型号 {family}｜修订 {revision}｜适用工况：测试。{field}：{40+i}。")
                    answers[field] = evidence if valid else None
                cases.append(case)
                labels[key] = dict(id=key, target_field=target, pair_id=str(intent),
                                   supporting_card_ids=[answers[target]] if present else [])
                perfect[key] = dict(field=target, evidence_by_field=answers)
    return dict(cases=cases, labels=labels, catalogue=catalogue), perfect


def reports(folder):
    old = old_runner()
    panels, reference = {}, {}
    for name, n, intents, width in (("primary",29,4,2), ("companion",4,3,3)):
        panels[name], rows = panel_fixture(name, n, intents, width)
        reference.update(rows)
    public = {name:{k:panel[k] for k in ("cases","catalogue")} for name,panel in panels.items()}
    public_pins = old.public_digests(public)
    seals = {name:"synthetic-" + name for name in panels}
    data = {"fixture":"synthetic"}
    access = []
    def load_fixture(_companion, with_labels=False):
        if not with_labels:
            raise AssertionError("Fixture labels are only requested by grade")
        access.append(True)
        return panels

    def configure(runner):
        runner.previous.checked = lambda _companion: (public, seals)
        runner.sealed_fit = lambda: {"files":data}
        runner.load = load_fixture
        return runner

    old = configure(old)
    new = attach(configure(old_runner()))
    incumbent = deepcopy(reference)
    for case in panels["primary"]["cases"]:
        row = incumbent[case["id"]]
        row["evidence_by_field"][row["field"]] = None

    options = {k:deepcopy(reference) for k in ("full", "target_only", "companion_loss", "wrong_card")}
    for row in options["target_only"].values():
        for field in row["evidence_by_field"]:
            if field != row["field"]:
                row["evidence_by_field"][field] = None
    for case in panels["companion"]["cases"]:
        row = options["companion_loss"][case["id"]]
        row["evidence_by_field"] = dict.fromkeys(row["evidence_by_field"])
    case = panels["primary"]["cases"][1]
    row = options["wrong_card"][case["id"]]
    row["evidence_by_field"][row["field"]] = next(iter(case["menu"]))
    options["tie"] = deepcopy(incumbent)

    def score(scenario, runner, tag, candidate):
        prefix = folder / f"{scenario}-{tag}"
        args = SimpleNamespace(predictions=prefix.with_suffix(".predictions"), receipt=prefix.with_suffix(".receipt"),
                               out=prefix.with_suffix(".grade"))
        arms = {arm:dict(rows=rows, threshold=0.5, calibration={"fixture":True}) for arm,rows in (
            ("candidate",candidate), ("incumbent",incumbent), ("frozen",reference))}
        runner.core.write(args.predictions, dict(arms=arms, public_pins=public_pins, data=data))
        runner.core.write(args.receipt, runner.receipt(args.predictions, public_pins, seals))
        runner.grade(args)
        return args, runner.core.read(args.out)

    results = {}
    for scenario, candidate in options.items():
        _, prior = score(scenario, old, "v167", candidate)
        args, current = score(scenario, new, "v168", candidate)
        comp = current["quality_gate"]["comparisons"]
        assert current["pooled"]["shadow_quality_passed"] == current["shadow_quality_passed"]
        assert comp["pooled"]["population"] == dict(rows=256, supported_targets=128, eligible_clicks=408, clicks=536)
        assert comp["primary"]["population"]["rows"] == 232 and comp["companion"]["population"]["rows"] == 24
        assert comp["pooled"]["incumbent"]["eligible_clicks_correct"] == 292
        flags = prior["pooled"]["shadow_quality_passed"], current["shadow_quality_passed"]
        assert flags == {"full":(True, True), "tie":(False, False), "target_only":(True, False),
                         "companion_loss":(True, False), "wrong_card":(False, False)}[scenario]
        results[scenario] = dict(v167=flags[0], v168=flags[1],
            correct_clicks=comp["pooled"]["candidate"]["eligible_clicks_correct"],
            eligible=comp["pooled"]["population"]["eligible_clicks"],
            regressions={k:v["regressed"] for k,v in comp.items()})
        if scenario == "full":
            assert not prior["panels"]["companion"]["shadow_quality_passed"] and current["shadow_quality_passed"]
            assert comp["pooled"]["candidate"]["eligible_clicks_correct"] == 408
        if scenario == "target_only":
            assert comp["pooled"]["candidate"]["eligible_clicks_correct"] == 128
            assert comp["pooled"]["regressed"] == ["eligible_clicks_correct"]
        if scenario == "companion_loss":
            assert comp["pooled"]["passed"] and comp["primary"]["passed"] and not comp["companion"]["passed"]
            assert comp["companion"]["candidate"]["eligible_clicks_correct"] == 0
            assert comp["companion"]["incumbent"]["eligible_clicks_correct"] == 60
        if scenario == "tie":
            count = len(access)
            original = new.core.read(args.receipt)
            assert original["quality_gate_sha256"] == new.core.digest(HERE/"quality_gate.py")
            for i, stamp in enumerate((old.receipt(args.predictions, public_pins, seals),
                                       dict(original, quality_gate_sha256="wrong"))):
                path = folder / f"bad-{i}.receipt"
                new.core.write(path, stamp)
                try:
                    new.grade(SimpleNamespace(predictions=args.predictions, receipt=path, out=folder/f"bad-{i}.grade"))
                except ValueError as exc:
                    assert "after locking" in str(exc) and len(access)==count
                else:
                    raise AssertionError("Accepted a different scoring policy after locking predictions")
    return dict(protocol="synthetic_predictions_only", baseline_correct_clicks=292,
                release_labels_read=False, legacy_or_changed_policy_receipts_rejected=2, cases=results)


def guard(event, args):
    if event == "open" and isinstance(args[0], (str,bytes)):
        if Path(os.fsdecode(args[0])).name.lower() == "labels.jsonl":
            raise AssertionError("No on-disk labels may be opened by this synthetic test")


if __name__ == "__main__":
    sys.addaudithook(guard)
    with TemporaryDirectory() as tmp:
        print(json.dumps(reports(Path(tmp)), indent=2, sort_keys=True))
