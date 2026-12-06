"""Compile manually authored synthetic development catalogue contrasts."""
from collections import Counter, defaultdict
from hashlib import sha256
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("v160_builder", ROOT.parent / "v160-training/build.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

groups = defaultdict(list)
for line in (ROOT / "authoring.txt").read_text(encoding="utf-8-sig").splitlines():
    if not line.strip():
        continue
    parts = line.split("|")
    if len(parts) == 5:
        split, family, category, condition, other_condition = parts
        definitions = {}
        values = []
    else:
        field, obj, reference, measurement, state, value, query = parts
        definitions[field] = dict(object=obj, reference=reference, measurement=measurement, state=state)
        values.append((field, value, query))
        if len(values) != 2:
            continue
        for index, (target, value, query) in enumerate(values):
            sibling, sibling_value, _ = values[1-index]
            source = category + "规格附页"
            alternate = category + "调试记录"
            pair = f"v161-{family.lower()}-{index+1}"
            shape = "source" if (index + int(family[-1])) % 2 else "condition"
            def card(field, qty, doc=source, model=family, revision="R61", scope=condition):
                return f"模拟资料｜{doc}｜型号 {model}｜修订 {revision}｜适用工况：{scope}。{field}：{qty}。"
            shared = [card(sibling, sibling_value), card(target, value, revision="R60"),
                      card(target, value, model=family+"D")]
            supported = card(target, value)
            replacement = card(target, value, doc=alternate) if shape == "source" else card(target, value, scope=other_condition)
            turns = [f"我在看型号 {family} 的 R61。工况为{condition}。",
                     f"请以《{source}》为准。", query]
            for suffix, active in (("p", supported), ("m", replacement)):
                menu = {f"v161c-{sha256(text.encode()).hexdigest()[:24]}": text
                        for text in sorted([*shared, active])}
                positive = [key for key, text in menu.items() if text == supported]
                groups[pair].append(dict(
                    id=f"{pair}-{suffix}", pair_id=pair, category=category, family=family,
                    split=split, target_field=target, roles=definitions.copy(), turns=turns,
                    fields={key: f'{role["object"]}以{role["reference"]}为参照，测量{role["measurement"]}，状态为{role["state"]}'
                            for key, role in definitions.items()},
                    menu=menu, supporting_card_ids=positive, origin="v161_authored_simulated",
                    authority_swap=shape))
rows = [row for arms in groups.values() for row in arms]
assert len({row["id"] for row in rows}) == len(rows)
assert len({arms[0]["turns"][-1] for arms in groups.values()}) == len(groups)
assert all(len(set(a["menu"]) ^ set(b["menu"])) == 2 for a, b in groups.values())
assert all({a["split"] for a in rows if a[key] == row[key]} == {row["split"]}
           for key in ("category", "family") for row in rows)
# Read eligibility before accessing inherited development content. Skip sealed splits.
prior = []
with (ROOT.parent / "v159-model/combined/cases.jsonl").open(encoding="utf-8") as stream:
    for raw in stream:
        item = json.loads(raw)
        if item["split"] in builder.SPLITS:
            prior.append(item)
for field in ("id", "pair_id", "family", "category"):
    assert not {row[field] for row in rows} & {row[field] for row in prior}, field
assert not {row["turns"][-1] for row in rows} & {row["turns"][-1] for row in prior}
def verified_menu(menu):
    return {key: re.sub(r"(?<=\d) (?=[A-Za-z°])", "", value.replace("−", "-"))
            for key, value in menu.items()}

for row in rows:
    menu = verified_menu(row["menu"])
    proof = builder.confirm(row["turns"], menu, row["target_field"])
    gold = row["supporting_card_ids"]
    assert (proof.get("card_id") in gold) if gold else proof["action"] != "cite", (row["id"], proof)
_, counts = builder.add_groups({pair: [dict(row, menu=verified_menu(row["menu"])) for row in arms]
                                 for pair, arms in groups.items() if arms[0]["split"] in builder.SPLITS}, {})
payload = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)
(ROOT / "cases.jsonl").write_bytes(payload.encode())
receipt = {"rows": len(rows), "families": len({row["family"] for row in rows}),
           "swaps": dict(Counter(arms[0]["authority_swap"] for arms in groups.values())),
           "counts": counts, "sha256": sha256(payload.encode()).hexdigest()}
(ROOT / "receipt.json").write_bytes((json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())
(ROOT / "seal.json").write_text(json.dumps({"files_sha256": {"cases.jsonl": receipt["sha256"]}}, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(receipt, ensure_ascii=False))
