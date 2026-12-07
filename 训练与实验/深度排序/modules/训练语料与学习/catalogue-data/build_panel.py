"""Build a sealed fictional panel from independently written product questions."""
import argparse
import hashlib
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
AXES = ("source", "sku", "revision", "condition")
SOURCES = ("制造方出厂检验记录", "制造方技术图册", "制造方运行测定表", "制造方安装手册")
WRONG_CONDITIONS = (
    "卸载待机", "满载运转", "空载调试", "工具拆下后", "旧包装状态", "换装备用工装后",
)


def canonical(scope):
    return "｜".join((
        scope["source"], "型号 " + scope["sku"], "修订 " + scope["revision"],
        "适用工况：" + scope["condition"],
    ))


def card(scope, field, value):
    return "虚构商品资料｜" + canonical(scope) + "。" + field + "：" + value + "。"


def turns(product, ask, scope, old, shape):
    sku, revision = scope["sku"], scope["revision"]
    source, condition = scope["source"], scope["condition"]
    if shape == 0:
        return [f"我问{product} {sku}，请查{revision}版{source}里{condition}时记的数。{ask}"]
    if shape == 1:
        return [f"手里这个是{product}，铭牌 {sku}。只查{condition}。", f"用{source}的{revision}版。{ask}"]
    if shape == 2:
        return [
            f"{product} {sku}先按{old['revision']}版{source}看看。{ask}",
            f"我看错资料页码了，改用{revision}版，{condition}那一栏。前面的问题照旧。",
        ]
    return [
        f"{product}的{sku}，{source} {revision}版，请看{old['condition']}那栏。",
        f"工况改一下，现场其实是{condition}。{ask}",
    ]


def build():
    catalogue, cases, labels = {}, [], []
    for index, row in enumerate((HERE / "families.txt").read_text(encoding="utf-8").splitlines(), 1):
        category, product, condition, *items = row.split("|")
        family = f"wf163-{index:02d}"
        fields, entries = {}, []
        for field, obj, quantity, value, ask_a, ask_b in (items[:6], items[6:]):
            fields[field] = {
                "object": obj, "reference": product + "在" + condition + "时" + obj + "的" + quantity,
                "measurement": quantity, "state": condition,
            }
            entries.append((field, value, (ask_a, ask_b)))
        catalogue[family] = fields
        scope = {
            "source": SOURCES[(index - 1) % len(SOURCES)],
            "sku": f"ZU{800 + index}", "revision": f"C{6 + index % 3}", "condition": condition,
        }
        old = {
            "source": "经销商转述便笺", "sku": f"ZU{800 + index}M",
            "revision": f"C{5 + index % 3}", "condition": WRONG_CONDITIONS[(index - 1) % len(WRONG_CONDITIONS)],
        }
        for field_index, (field, value, asks) in enumerate(entries):
            sibling, sibling_value, _ = entries[1 - field_index]
            for phrasing, ask in enumerate(asks):
                ordinal = 2 * field_index + phrasing
                pair = f"{family}-q{ordinal + 1}"
                missing_axis = AXES[(index + ordinal) % len(AXES)]
                near_axis = AXES[(index + ordinal + 1) % len(AXES)]
                binding = turns(product, ask, scope, old, (index + ordinal) % 4)
                ids = [f"m{n}" for n in range(1, 5)]
                random.Random(pair).shuffle(ids)
                target, control, alternative, mixed = ids
                negative_scope = dict(scope, **{missing_axis: old[missing_axis]})
                near_scope = dict(scope, **{near_axis: old[near_axis]})
                menu = {
                    target: card(scope, field, value),
                    control: card(scope, sibling, sibling_value),
                    alternative: card(near_scope, field, value),
                    mixed: card(dict(scope, revision=old["revision"]), sibling, sibling_value),
                }
                positive_index = random.Random(pair + "-authority").randrange(2)
                for arm in range(2):
                    case_id = f"{pair}-{arm}"
                    positive = arm == positive_index
                    current_menu = menu.copy()
                    if not positive:
                        current_menu[target] = card(negative_scope, field, value)
                    cases.append({
                        "id": case_id, "category": category, "family": family, "turns": binding,
                        "menu": current_menu, "fields": {name: axes["reference"] for name, axes in fields.items()},
                    })
                    labels.append({
                        "id": case_id, "pair_id": pair, "target_field": field,
                        "supporting_card_ids": [target] if positive else [],
                    })
    return cases, catalogue, labels


def write_json(path, payload, *, compact=False):
    records = payload if compact else [payload]
    indent = None if compact else 2
    path.write_bytes(("".join(json.dumps(record, ensure_ascii=False, sort_keys=True, indent=indent) + "\n"
                              for record in records)).encode("utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=HERE)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    cases, catalogue, labels = build()
    write_json(out / "cases.jsonl", cases, compact=True)
    write_json(out / "catalogue.json", catalogue)
    write_json(out / "labels.jsonl", labels, compact=True)
    names = ("cases.jsonl", "catalogue.json", "labels.jsonl")
    write_json(out / "seal.json", {"files_sha256": {
        name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in names
    }})


if __name__ == "__main__":
    main()

