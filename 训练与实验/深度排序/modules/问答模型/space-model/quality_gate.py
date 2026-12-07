"""Require retained useful answers on each sealed model panel."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace


def panel_comparison(report):
    arms = report["arms"]
    authority = report["all_field_authority"]
    counts = {}
    for name in ("incumbent", "candidate"):
        metrics = arms[name]["metrics"]["overall"]
        options = authority[name]["click_options"]["overall"]
        counts[name] = dict(
            rows=metrics["rows"], supported_targets=metrics["supported"],
            eligible_clicks=options["eligible"], clicks=options["options"],
            field_correct=metrics["field_correct"],
            supported_target_clicks_correct=metrics["clicked_proof_correct"],
            eligible_clicks_correct=options["correct_answered"],
        )
    before, after = counts["incumbent"], counts["candidate"]
    population = ("rows", "supported_targets", "eligible_clicks", "clicks")
    if any(before[k] != after[k] for k in population):
        raise ValueError("Compared arms have different evaluation populations")
    deltas = {k: after[k] - before[k] for k in (
        "field_correct", "supported_target_clicks_correct", "eligible_clicks_correct")}
    deltas["family_mean_joint_pair_gain"] = report["joint_pair_gain"]["incumbent"]["mean_gain"]
    failed = [k for k, delta in deltas.items() if delta < 0]
    return dict(population={k:before[k] for k in population},
                incumbent={k:v for k,v in before.items() if k not in population},
                candidate={k:v for k,v in after.items() if k not in population},
                delta=deltas, regressed=failed, passed=not failed)


def apply_quality_gate(report):
    panels = report["panels"]
    if panels.keys() != {"primary", "companion"}:
        raise ValueError("Expected independent primary and companion panels")
    comparisons = {name:panel_comparison(panel) for name,panel in panels.items()}
    comparisons["pooled"] = panel_comparison(report["pooled"])
    for measure, count in comparisons["pooled"]["population"].items():
        if count != sum(comparisons[name]["population"][measure] for name in panels):
            raise ValueError("Panel populations do not add up to the pooled evaluation")
    inherited = report["pooled"]["shadow_quality_passed"]
    passed = inherited and all(panel["passed"] for panel in comparisons.values())
    pooled = dict(report["pooled"], shadow_quality_passed=passed)
    panel_reports = {name:dict(panel, shadow_quality_passed=(
        panel["shadow_quality_passed"] and comparisons[name]["passed"]))
        for name,panel in panels.items()}
    return dict(report, pooled=pooled, panels=panel_reports,
                shadow_quality_passed=passed, public_activation=False,
                quality_gate=dict(pooled_prior_criteria_passed=inherited,
                                  comparisons=comparisons, passed=passed))


def attach(runner):
    """Bind the criterion before prediction and apply it to the verified grade."""
    previous_receipt, previous_grade = runner.receipt, runner.grade

    def receipt(*args):
        return dict(previous_receipt(*args),
                    quality_gate_sha256=runner.core.digest(Path(__file__)))

    def grade(args):
        if args.out.exists():
            raise FileExistsError(args.out)
        with TemporaryDirectory(dir=args.out.parent) as folder:
            prior_output = Path(folder) / "verified-report.json"
            previous_grade(SimpleNamespace(**{**vars(args), "out":prior_output}))
            verified = runner.core.read(prior_output)
        runner.core.write(args.out, apply_quality_gate(verified))

    runner.receipt = receipt
    runner.grade = grade
    return runner
