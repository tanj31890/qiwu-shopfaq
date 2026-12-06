"""Build and seal the independent fictional workflow panel."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent

SOURCES = ("装配页", "质检尺寸单", "附件样本页", "工装量测表", "规格插页")
SCOPE_STYLES = (
    "型号 {sku}，修订 {revision}，工况是{condition}，只看《{source}》。",
    "手上的型号是 {sku}，版本 {revision}。按{condition}查，资料用《{source}》。",
    "请以《{source}》为准，这单是型号 {sku}，修订 {revision}，工况是{condition}。",
    "工况是{condition}。我需要《{source}》的型号 {sku}，修订 {revision}。",
)
AXES = ("source", "sku", "revision", "condition")
ARM_SPACE = (" ", "\u00a0", "\u202f")
QUERY_LEAD = ("我找的是{product}。", "手边这件是{product}。", "我来确认{product}的资料。")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, payload):
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2)
    path.write_bytes((serialized + "\n").encode("utf-8"))


def write_jsonl(path, payload):
    serialized = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
                         for row in payload)
    path.write_bytes(serialized.encode("utf-8"))


def card(scope, field, value):
    return ("模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。"
            .format(**scope) + field + "：" + value + "。")


def alternate_value(value):
    number, unit = value.split(" ")
    replacement = int(number.replace("−", "-")) + 3
    return str(replacement).replace("-", "−") + " " + unit


def turns_for(index, variant, product, prompt, scope):
    lead = QUERY_LEAD[(index + variant) % len(QUERY_LEAD)].format(product=product)
    binding = SCOPE_STYLES[(index + variant) % len(SCOPE_STYLES)].format(**scope)
    if variant == 0:
        return [lead + " " + binding, prompt]
    if index % 3 == 0:
        return [lead + " " + prompt, binding]
    if index % 3 == 1:
        return [lead, "先把资料范围核一下。" + binding, prompt]
    return [lead + " " + binding + " " + prompt]


def build():
    raw = (HERE / "families.txt").read_text(encoding="utf-8-sig").splitlines()
    assert len(raw) == 50
    catalogue, cases, labels = {}, [], []
    categories, missing_axes, scope_shapes, spacing = Counter(), Counter(), Counter(), Counter()
    intents = set()
    definitions = set()
    sku_sources = set()
    for index, row in enumerate(raw, start=1):
        category, product, condition, *items = row.split("|")
        assert len(items) == 12
        family = "wf160-%02d" % index
        entries = (items[:6], items[6:])
        roles = {}
        values = {}
        for field, obj, quantity, value, prompt_a, prompt_b in entries:
            reference = product + "在" + condition + "时，" + obj + "的" + quantity
            assert field not in roles and reference not in definitions
            definitions.add(reference)
            roles[field] = {
                "object": obj, "reference": reference, "measurement": quantity, "state": condition,
            }
            values[field] = value
            for prompt in (prompt_a, prompt_b):
                assert prompt not in intents
                intents.add(prompt)
        catalogue[family] = roles
        categories[category] += 1
        scope = {
            "source": SOURCES[(index - 1) % len(SOURCES)],
            "sku": "NH%03d" % (730 + index),
            "revision": "R" + str(3 + index % 6),
            "condition": condition,
        }
        assert scope["sku"] not in sku_sources
        sku_sources.add(scope["sku"])
        for field_index, (field, _, _, value, *prompts) in enumerate(entries):
            sibling = entries[1 - field_index][0]
            for variant, prompt in enumerate(prompts):
                ordinal = field_index * 2 + variant
                pair = family + "-p" + str(ordinal + 1)
                scope_shape = ("scope_first", "scope_last", "scope_middle", "one_turn")[
                    0 if variant == 0 else 1 + index % 3
                ]
                scope_shapes[scope_shape] += 1
                selected_axis = AXES[(index + ordinal) % len(AXES)]
                missing_axes[selected_axis] += 1
                mismatch = {
                    "source": "复核便签",
                    "sku": scope["sku"] + "X",
                    "revision": "R19",
                    "condition": "备用包装态",
                }
                wrong_scope = dict(scope, **{selected_axis: mismatch[selected_axis]})
                sibling_scope = dict(scope, revision="R21")
                value_space = ARM_SPACE[(index + variant + field_index) % len(ARM_SPACE)]
                spacing[repr(value_space)] += 1
                target_value = value.replace(" ", value_space)
                choices = ["c1", "c2", "c3", "c4"]
                random.Random(pair).shuffle(choices)
                target_id, sibling_id, sibling_wrong_id, target_wrong_id = choices
                another_axis = AXES[(AXES.index(selected_axis) + 1) % len(AXES)]
                target_wrong_scope = dict(scope, **{another_axis: mismatch[another_axis]})
                menu = {
                    target_id: card(scope, field, target_value),
                    sibling_id: card(scope, sibling, values[sibling]),
                    sibling_wrong_id: card(sibling_scope, sibling, alternate_value(values[sibling])),
                    target_wrong_id: card(target_wrong_scope, field, alternate_value(value)),
                }
                question = {
                    "category": category, "family": family,
                    "turns": turns_for(index, variant, product, prompt, scope),
                    "fields": {name: spec["reference"] for name, spec in roles.items()},
                }
                positive_suffix = "a" if (index + ordinal // 2) % 2 == 0 else "b"
                for suffix in ("a", "b"):
                    positive = suffix == positive_suffix
                    case_id = pair + "-" + suffix
                    case_menu = dict(menu)
                    if not positive:
                        case_menu[target_id] = card(wrong_scope, field, alternate_value(value))
                    cases.append(dict(question, id=case_id, menu=case_menu))
                    labels.append({"id": case_id, "pair_id": pair, "target_field": field,
                                   "supporting_card_ids": [target_id] if positive else []})
    assert len(intents) == 200 and len(definitions) == 100
    return catalogue, cases, labels, {
        "families": len(raw), "families_per_category": dict(categories),
        "authored_field_definitions": len(definitions), "authored_request_phrasings": len(intents),
        "paired_intents": len(intents), "supporting_cases": 200, "missing_cases": 200,
        "missing_authority_axes": dict(missing_axes),
        "scope_shapes": dict(scope_shapes), "supported_target_si_spaces": dict(spacing),
    }


def check(catalogue, cases, labels):
    assert len(cases) == len(labels) == 400
    assert len({row["id"] for row in cases}) == len(cases)
    for index in range(0, len(cases), 2):
        a, b = cases[index:index + 2]
        x, y = labels[index:index + 2]
        assert x["id"] == a["id"] and y["id"] == b["id"]
        assert x["pair_id"] == y["pair_id"] and x["target_field"] == y["target_field"]
        assert a["turns"] == b["turns"] and a["fields"] == b["fields"]
        assert a["family"] == b["family"] and a["category"] == b["category"]
        assert set(a["menu"]) == set(b["menu"]) and len(a["menu"]) == 4
        assert set(a["fields"]) == set(catalogue[a["family"]])
        assert len(a["fields"]) == 2 and x["target_field"] in a["fields"]
        changed = [key for key in a["menu"] if a["menu"][key] != b["menu"][key]]
        assert len(changed) == 1
        assert sorted((x["supporting_card_ids"], y["supporting_card_ids"])) == [[], changed]
        for row in (a, b):
            assert set(row) == {"id", "category", "family", "turns", "menu", "fields"}


def main():
    catalogue, cases, labels, counts = build()
    check(catalogue, cases, labels)
    write_json(HERE / "catalogue.json", catalogue)
    write_jsonl(HERE / "cases.jsonl", cases)
    write_jsonl(HERE / "labels.jsonl", labels)
    names = ("cases.jsonl", "labels.jsonl", "catalogue.json", "families.txt", "build_panel.py")
    write_json(HERE / "seal.json", {
        "format": "shopfaq-independent-workflow-v1",
        "counts": counts,
        "files_sha256": {name: digest(HERE / name) for name in names},
    })


if __name__ == "__main__":
    main()
