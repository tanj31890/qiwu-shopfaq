"""Verify the authored publication from public turns and raw evidence."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
AUTHORITY = ("source", "sku", "revision", "condition")
ROLE_KEYS = {"object", "reference", "measurement", "state"}


def require(condition, context):
    if not condition:
        raise ValueError(context)


def read_scope(turns):
    product = re.fullmatch(r"我在看型号 (\S+) 的 (\S+)。工况为([^。]+)。", turns[0])
    source = re.fullmatch(r"请以《([^》]+)》为准。", turns[1])
    require(product and source and len(turns) == 3 and turns[2], "Invalid public request scope")
    return (source[1], *product.groups())


def read_card(body):
    marker, source, sku, revision, tail = body.split("｜")
    condition, field_value, end = tail.split("。")
    field, value = field_value.split("：")
    require(marker == "模拟资料" and sku.startswith("型号 ") and revision.startswith("修订 ")
            and condition.startswith("适用工况：") and not end and source and field and value, body)
    return source, sku[3:], revision[3:], condition[5:], field, value


def verify_row(row):
    scope = read_scope(row["turns"])
    roles = row["roles"]
    expected_fields = set(roles)
    target = row["target_field"]
    cards = {key: read_card(body) for key, body in row["menu"].items()}
    require(row["family"] == scope[1] and row["origin"] == "v165_authored_simulated", row["id"])
    require(len(expected_fields) == 3 and expected_fields == set(row["fields"])
            and target in expected_fields and len(cards) == 5, row["id"])
    require(all(set(role) == ROLE_KEYS and all(role.values()) for role in roles.values()), row["id"])
    matching = [key for key, card in cards.items() if card[:4] == scope and card[4] == target]
    distractors = [card[4] for card in cards.values() if card[:4] == scope and card[4] != target]
    require(Counter(distractors) == Counter(expected_fields - {target}), row["id"])
    require(all(card[4] in expected_fields for card in cards.values()), row["id"])
    require(matching == row["supporting_card_ids"], f"Incorrect authority label: {row['id']}")
    return cards


def verify_pair(rows):
    require(len(rows) == 2, "Pair missing arm")
    available, missing = sorted(rows, key=lambda row: not row["supporting_card_ids"])
    common = ("pair_id", "category", "family", "split", "target_field", "roles", "fields",
              "turns", "origin", "authority_swap")
    require(all(available[key] == missing[key] for key in common), available["pair_id"])
    with_cards, without_cards = map(verify_row, (available, missing))
    removed = with_cards.keys() - without_cards.keys()
    added = without_cards.keys() - with_cards.keys()
    shared = with_cards.keys() & without_cards.keys()
    require(len(shared) == 4 and all(with_cards[key] == without_cards[key] for key in shared),
            available["pair_id"])
    require(set(removed) == set(available["supporting_card_ids"]) and len(removed) == len(added) == 1
            and not missing["supporting_card_ids"], available["pair_id"])
    old_card = with_cards[next(iter(removed))]
    new_card = without_cards[next(iter(added))]
    differences = [index for index, (old, new) in enumerate(zip(old_card, new_card)) if old != new]
    require(differences == [AUTHORITY.index(available["authority_swap"])], available["pair_id"])
    return available


def verify_release(path):
    pins = json.loads((path / "seal.json").read_bytes())["files_sha256"]
    data = (path / "cases.jsonl").read_bytes()
    digest = sha256(data).hexdigest()
    require(digest == pins["cases.jsonl"], "Released case seal differs")
    groups = defaultdict(list)
    ids = set()
    for line in data.splitlines():
        row = json.loads(line)
        require(row["id"] not in ids, row["id"])
        ids.add(row["id"])
        groups[row["pair_id"]].append(row)
    families = defaultdict(list)
    for arms in groups.values():
        row = verify_pair(arms)
        families[row["family"]].append(row)
    partitions = Counter()
    reserved_swaps = Counter()
    categories = set()
    for family, rows in families.items():
        split = rows[0]["split"]
        category = rows[0]["category"]
        require(len(rows) == 3 and set(row["split"] for row in rows) == {split}
                and set(row["category"] for row in rows) == {category} and category not in categories,
                family)
        require(len({row["target_field"] for row in rows}) == 3, family)
        categories.add(category)
        partitions[split] += 1
        if split == "dev":
            reserved_swaps.update(row["authority_swap"] for row in rows)
    require(len(ids) == 144 and partitions == {"train": 14, "calibration": 6, "dev": 4}
            and reserved_swaps == dict.fromkeys(AUTHORITY, 3), "Release partitions differ")
    print(json.dumps({"rows": len(ids), "pairs": len(groups), "families": dict(partitions),
                      "reserve_pairs_by_axis": dict(reserved_swaps), "sha256": digest},
                     ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE)
    verify_release(parser.parse_args().source)
