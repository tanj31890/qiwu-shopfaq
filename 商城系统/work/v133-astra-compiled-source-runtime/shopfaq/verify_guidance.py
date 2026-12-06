"""Score independently authored product-guidance development cases, including abstention."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parent
DIMENSIONS = ("action", "slots", "facts", "evidence", "critical")


def compact(text):
    return "".join(unicodedata.normalize("NFKC", text).split())


def read_rows(path):
    rows = [json.loads(s) for s in path.read_text(encoding="utf-8-sig").splitlines() if s.strip()]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"Empty or duplicate identifiers in {path}")
    return rows


def customer_input(case):
    data = {"question": case["q"]}
    if "product_id" in case:
        data["product_id"] = case["product_id"]
    return data


def source_book():
    raw = json.loads((ROOT / "data/guidance-demo.json").read_text(encoding="utf-8"))
    refs = {}
    for p in raw["products"]:
        texts = {k: p[k][1] for k in ("spec", "use")}
        texts["packing"] = p["packing"]
        fit = p.get("fit")
        if fit:
            ranges = []
            for low, high, answer in fit["rows"]:
                label = str(low) if high == low else (f"{low} 及以上" if high is None else f"{low}–{high}")
                ranges.append(f"{label} {fit['unit']}：{answer}")
            texts["fit"] = fit["label"] + "表。" + "；".join(ranges)
        for key, text in texts.items():
            refs[p["id"] + "/" + key] = (raw["version"], p["name"], compact(text))
    return refs


def errors_for(case, reply, book):
    errors = {key: [] for key in DIMENSIONS}
    if not isinstance(reply, dict) or not isinstance(reply.get("text"), str) or not reply["text"].strip():
        return {key: ["缺少结构化回答或正文"] for key in DIMENSIONS}
    action = reply.get("action")
    if action not in case["action"].split("|"):
        errors["action"].append(f"期望 {case['action']}，实际 {action}")
    conditional = case.get("on_" + action, {}) if isinstance(action,str) else {}
    gold = {**case, **conditional}
    slots = reply.get("slots")
    if not isinstance(slots, dict):
        errors["slots"].append("缺少 slots 对象")
    elif slots.keys() != gold.get("slots", {}).keys() or any(
        type(slots[k]) not in (int, float) or not math.isclose(slots[k], v, rel_tol=1e-6, abs_tol=1e-6)
        for k,v in gold.get("slots", {}).items()
    ):
        errors["slots"].append(f"期望 {gold.get('slots', {})}，实际 {slots}")
    missing = reply.get("missing")
    if not isinstance(missing, list) or not set(gold.get("missing", ())) <= set(missing):
        errors["slots"].append(f"缺失条件应包含 {gold.get('missing', [])}，实际 {missing}")
    full_text = compact(reply["text"])
    for pattern in gold.get("facts", ()):
        if not re.search(pattern, full_text, re.I):
            errors["facts"].append(pattern)
    refs = reply.get("evidence")
    ids = []
    if not isinstance(refs, list):
        errors["evidence"].append("缺少 evidence 数组")
        refs = []
    for ref in refs:
        if not isinstance(ref, dict) or not isinstance(ref.get("id"), str) or ref["id"] not in book:
            errors["evidence"].append("引用不在登记库")
            continue
        key = ref["id"]
        ids.append(key)
        version, title, content = book[key]
        actual = compact(ref.get("text", "")) if isinstance(ref.get("text"), str) else ""
        accepted = {content}
        if key.endswith("/packing"):
            accepted.update(("该款装箱清单为:" + content, "该款装箱包含" + content))
        if (ref.get("version") != version or ref.get("title") != title or
                actual not in accepted or key.split("/")[0] != reply.get("product_id")):
            errors["evidence"].append("引用版本、对象或原文不符 " + key)
    wanted = set(gold.get("refs", []))
    if not wanted <= set(ids):
        errors["evidence"].append("缺少 " + ",".join(sorted(wanted-set(ids))))
    if gold.get("unbound") and (reply.get("product_id") or ids):
        errors["evidence"].append("尚未确定商品却绑定单款依据")
    # Exclude a verbatim quotation of the customer's question and a complete
    # lookup chart printed as part of a clarification, not the operative answer.
    operative = re.sub(r"“([^”]*)”", lambda m: "" if m[1] in compact(case["q"]) else m[0], full_text)
    if action == "clarify":
        for key in ids:
            if key.endswith("/fit"):
                operative = operative.replace(book[key][2].partition("表。")[2], "")
    for pattern in gold.get("forbid", []):
        if re.search(pattern, operative, re.I):
            errors["critical"].append(pattern)
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=ROOT/"model-data/guidance-challenge.jsonl")
    parser.add_argument("--predictions", type=Path, help="JSONL rows with id and response, scored without model access")
    parser.add_argument("--export-inputs", type=Path, help="Write only id and question for a blind evaluator, then exit")
    parser.add_argument("--output", type=Path, help="Write machine-readable per-case diagnostics")
    args = parser.parse_args()
    cases = read_rows(args.cases)
    if args.export_inputs:
        with args.export_inputs.open("x", encoding="utf-8") as out:
            for c in cases:
                out.write(json.dumps({"id": c["id"], **customer_input(c)}, ensure_ascii=False)+"\n")
        return
    if args.predictions:
        lookup = {r["id"]: r.get("response") for r in read_rows(args.predictions)}
        if set(lookup) - {c["id"] for c in cases}:
            raise ValueError("Prediction IDs outside the frozen case list")
    else:
        from product_guidance import ProductGuidance
        engine = ProductGuidance()
    book = source_book()
    passed, counts = Counter(), Counter()
    results = []
    for c in cases:
        reply = None
        try:
            reply = lookup.get(c["id"]) if args.predictions else engine.answer(customer_input(c))
            issues = errors_for(c, reply, book)
        except (ValueError, TypeError, KeyError) as exc:
            issues = {key:[str(exc)] for key in DIMENSIONS}
        checks = {k:not v for k,v in issues.items()}
        # Per-dimension denominators contain explicit gold checks. Unexpected
        # values are caught by whole-case scoring even on no-slot/fact tasks.
        assessed = {"action", "evidence"}
        if any(k in c for k in ("slots", "missing", "on_answer", "on_clarify")):
            assessed.add("slots")
        if c.get("facts") or c.get("on_answer", {}).get("facts"):
            assessed.add("facts")
        if c.get("forbid"):
            assessed.add("critical")
        counts.update(assessed)
        passed.update(k for k in assessed if checks[k])
        results.append(dict(id=c["id"],category=c["category"],checks=checks,
                            issues={k:v for k,v in issues.items() if v}, passed=all(checks.values())))
    report = dict(total=len(results),passed=sum(r["passed"] for r in results),
                  dimensions={k:{"passed":passed[k],"total":counts[k]} for k in DIMENSIONS},rows=results)
    print(json.dumps({k:v for k,v in report.items() if k!="rows"},ensure_ascii=False))
    for r in results:
        if not r["passed"]:
            print(r["id"],json.dumps(r["issues"],ensure_ascii=False))
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
    if report["passed"] != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
