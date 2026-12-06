"""Compile and verify paired Chinese retail catalogue examples."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "v161-training"))
from build_extension import CARD, SPLITS, add_groups, menu_for_verifier, normalized
from current_request import confirm


SOURCES = ("round-1.txt", "round-2.txt")
SWAPS = ("source", "sku", "revision", "condition")
REVISION = "R165"
ORIGIN = "v165_authored_simulated"
FAMILIES_PER_SPLIT = {"train": 14, "calibration": 6, "dev": 4}
AXES = ("object", "reference", "measurement", "state")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def catalog_card(scope, field, value):
    return ("模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。"
            + field + "：" + value + "。").format(**scope)


def load_families(path):
    families = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cells = [part.strip() for part in line.split("|")]
        if len(cells) == 5 and all(cells):
            families.append((cells, []))
        else:
            check(len(cells) == 7 and families and all(cells), f"Malformed authoring line: {line}")
            families[-1][1].append(cells)
    return families


def emit_pairs(header, questions, offset):
    split, family, category, condition, alternate = header
    check(len(questions) == 3, f"Expected three different asks in {family}")
    roles = {name: dict(zip(AXES, descriptions))
             for name, *descriptions, value, question in questions}
    check(len(roles) == len(questions), f"Repeated field in {family}")
    fields = {field: f'{role["object"]}以{role["reference"]}为参照，所指规格为{role["measurement"]}，状态为{role["state"]}'
              for field, role in roles.items()}
    source = category + "规格附页"
    scope = dict(source=source, sku=family, revision=REVISION, condition=condition)
    alternatives = dict(source=category + "经销记录", sku="QNZ" + family[3:],
                        revision="R164", condition=alternate)
    for index, (field, *_, value, question) in enumerate(questions):
        pair = f"v165-{family.lower()}-{index + 1}"
        axis = SWAPS[(offset + index) % len(SWAPS)]
        alternate_scope = dict(scope, **{axis: alternatives[axis]})
        supported = catalog_card(scope, field, value)
        replacement = catalog_card(alternate_scope, field, value)
        shared = [catalog_card(scope, name, other_value)
                  for name, *_, other_value, _question in questions if name != field]
        shared.extend([
            catalog_card(dict(scope, revision="R163"), field, value),
            catalog_card(dict(scope, sku="WZG" + family[3:]), field, value),
        ])
        turns = [f"我在看型号 {family} 的 {REVISION}。工况为{condition}。",
                 f"请以《{source}》为准。", question]
        arms = []
        for suffix, card in (("p", supported), ("m", replacement)):
            menu = {f"v165c-{sha256(text.encode()).hexdigest()[:24]}": text
                    for text in sorted([*shared, card])}
            arms.append(dict(
                id=f"{pair}-{suffix}", pair_id=pair, category=category, family=family,
                split=split, target_field=field, roles=roles, turns=turns,
                fields=fields, menu=menu, supporting_card_ids=[key for key, body in menu.items()
                                                             if body == supported],
                origin=ORIGIN, authority_swap=axis))
        yield pair, arms


def verify_pair(arms):
    positive, missing = arms
    pair = positive["pair_id"]
    removed = positive["menu"].keys() - missing["menu"].keys()
    inserted = missing["menu"].keys() - positive["menu"].keys()
    check(len(removed) == len(inserted) == 1, f"Expected one card swap: {pair}")
    for row in arms:
        check(len(row["menu"]) == 5, f"Card count changed: {row['id']}")
        expected = row["supporting_card_ids"]
        check(expected == row["supporting_card_ids"], f"Incorrect scope-derived label: {row['id']}")
        proof = confirm(row["turns"], menu_for_verifier(row["menu"]), row["target_field"])
        checked = [proof.get("card_id")] if proof["action"] == "cite" else []
        check(checked == expected, f"Catalogue verification differs: {row['id']}: {proof}")
    original = CARD.fullmatch(positive["menu"][next(iter(removed))]).groupdict()
    replaced = CARD.fullmatch(missing["menu"][next(iter(inserted))]).groupdict()
    changed = {key for key in original if original[key] != replaced[key]}
    check(changed == {positive["authority_swap"]} and len(positive["supporting_card_ids"]) == 1
          and not missing["supporting_card_ids"], f"Inexact authority contrast: {pair}")


def fitted_overlap(rows):
    """Compare only previously fitted v164 groups and exposed authoring data."""
    families = {normalized(row["family"]) for row in rows}
    categories = {normalized(row["category"]) for row in rows}
    questions = {normalized(row["turns"][-1]) for row in rows}
    for name in ("train.jsonl", "dev.jsonl"):
        path = WORK / "v164-training/dataset" / name
        with path.open(encoding="utf-8") as source:
            for line in source:
                old = json.loads(line)
                check(normalized(old.get("scope_family", "")) not in families,
                      f"Existing fitted family in {name}")
                check(normalized(old["turns"][-1]) not in questions,
                      f"Existing fitted last turn in {name}")
    for exposed in ("v159-model/combined", "v161-data", "v164-data"):
        with (WORK / exposed / "cases.jsonl").open(encoding="utf-8") as source:
            for line in source:
                old = json.loads(line)
                check(normalized(old["category"]) not in categories, f"Existing category in {exposed}")
                check(normalized(old["family"]) not in families, f"Existing family in {exposed}")
                check(normalized(old["turns"][-1]) not in questions, f"Existing question in {exposed}")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def build(out, check_fitted):
    groups = {}
    round_counts = {}
    family_splits, category_splits, query_pairs = {}, {}, {}
    card_texts = {}
    offset = 0
    for filename in SOURCES:
        entries = load_families(HERE / filename)
        check(len(entries) == 12, f"Unexpected round cardinality in {filename}")
        before = len(groups)
        for header, questions in entries:
            split, family, category, *_ = header
            check(family not in family_splits and category not in category_splits,
                  f"Family or category reused: {family}")
            check(split in {*SPLITS, "dev"}, f"Unknown split: {split}")
            family_splits[family] = split
            category_splits[category] = split
            for pair, arms in emit_pairs(header, questions, offset):
                query = normalized(arms[0]["turns"][-1])
                check(query and query not in query_pairs, f"Repeated question: {pair}")
                query_pairs[query] = pair
                verify_pair(arms)
                for row in arms:
                    for card_id, text in row["menu"].items():
                        check(card_texts.setdefault(card_id, text) == text, f"Card ID reused: {card_id}")
                groups[pair] = arms
            offset += 1
        round_counts[filename] = dict(families=len(entries), pairs=len(groups) - before)
    rows = [row for arms in groups.values() for row in arms]
    check(len({row["id"] for row in rows}) == len(rows) == 144, "Unexpected row count")
    check(Counter(family_splits.values()) == FAMILIES_PER_SPLIT, "Unexpected family partitions")
    if check_fitted:
        fitted_overlap(rows)
    normalized_groups = {pair: [dict(row, menu=menu_for_verifier(row["menu"])) for row in arms]
                         for pair, arms in groups.items() if arms[0]["split"] in SPLITS}
    rank_groups, count_groups = add_groups(normalized_groups, {})
    reserve_families = {family for family, split in family_splits.items() if split == "dev"}
    check(not any(row["scope_family"] in reserve_families
                  for split_rows in rank_groups.values() for row in split_rows),
          "Reserve family entered fitting")
    payload = b"".join(json_bytes(row) for row in rows)
    pins = {name: sha256((HERE / name).read_bytes()).hexdigest() for name in SOURCES}
    pins["cases.jsonl"] = sha256(payload).hexdigest()
    receipt = dict(rounds=round_counts, rows=len(rows), families=len(family_splits), pairs=len(groups),
                   counts=count_groups, families_by_split=Counter(family_splits.values()),
                   rows_by_split=Counter(row["split"] for row in rows),
                   swaps=Counter(arms[0]["authority_swap"] for arms in groups.values()),
                   authority_checks=len(rows), sha256=pins["cases.jsonl"])
    out.mkdir(parents=True, exist_ok=True)
    (out / "cases.jsonl").write_bytes(payload)
    (out / "receipt.json").write_bytes(json_bytes(receipt))
    (out / "seal.json").write_bytes(json_bytes({"files_sha256": pins}))
    print(receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    parser.add_argument("--check-fitted", action="store_true")
    args = parser.parse_args()
    build(args.out, args.check_fitted)
