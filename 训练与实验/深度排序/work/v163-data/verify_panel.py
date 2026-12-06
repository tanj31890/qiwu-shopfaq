"""Validate authority pairs through the postflight reader and an independent text oracle."""
import argparse
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "v161-training"))
from postflight import lines, load_panel, requested

CARD = re.compile(
    r"虚构商品资料｜([^｜]+)｜型号 ([A-Z0-9]+)｜修订 (C\d+)｜适用工况：([^。]+)。([^：]+)：([^。]+)。"
)
SOURCES = ("制造方出厂检验记录", "制造方技术图册", "制造方运行测定表", "制造方安装手册")
NAMES = ("catalogue.json", "cases.jsonl", "labels.jsonl", "seal.json")


def verify(folder):
    cases, catalogue, _ = load_panel(folder, labels=True)
    labels = {row["id"]: row for row in lines(folder / "labels.jsonl")}
    source_rows = (HERE / "families.txt").read_text(encoding="utf-8").splitlines()
    assert len(source_rows) == len(catalogue) == 29
    assert len(cases) == len(labels) == 232
    assert len({row.split("|")[1] for row in source_rows}) == len(source_rows)
    pairs = defaultdict(list)
    shifts = Counter()
    asks = set()
    for case in cases:
        label = labels[case["id"]]
        number = int(case["family"].rsplit("-", 1)[1])
        category, product, state, *details = source_rows[number - 1].split("|")
        field_a, field_b = details[:6], details[6:]
        assert case["category"] == category and set(case["fields"]) == {field_a[0], field_b[0]}
        assert all(product in ref and state in ref for ref in case["fields"].values())
        conversation = " ".join(case["turns"])
        matching_intents = [(field[0], field[3], ask) for field in (field_a, field_b)
                            for ask in field[4:] if ask in conversation]
        assert len(matching_intents) == 1
        field, value, ask = matching_intents[0]
        asks.add(ask)
        assert len(re.findall(r"ZU\d+", conversation)) == 1
        model = re.search(r"ZU\d+", conversation)[0]
        official = [name for name in SOURCES if name in conversation]
        assert len(official) == 1
        final_revision = re.findall(r"C\d+", conversation)[-1]
        assert state in case["turns"][-1] or state in case["turns"][0]
        scope = (official[0], model, final_revision, state)
        parsed = {}
        for key, entry in case["menu"].items():
            match = CARD.fullmatch(entry)
            assert match
            parsed[key] = match.groups()
        assert {row[4] for row in parsed.values()} == set(case["fields"])
        assert len(parsed) == 4 and len(set(parsed.values())) == 4
        oracle = sorted(key for key, row in parsed.items() if row == (*scope, field, value))
        other_field = field_b[0] if field == field_a[0] else field_a[0]
        assert sum(row[:4] == scope and row[4] == other_field for row in parsed.values()) == 1
        assert label["target_field"] == field and sorted(label["supporting_card_ids"]) == oracle
        pairs[label["pair_id"]].append((case, parsed, oracle))
    for pair in pairs.values():
        assert len(pair) == 2
        positive, negative = sorted(pair, key=lambda item: not item[2])
        a, cards_a, gold = positive
        b, cards_b, missing = negative
        assert len(gold) == 1 and not missing
        assert {k: v for k, v in a.items() if k not in ("id", "menu")} == {
            k: v for k, v in b.items() if k not in ("id", "menu")
        }
        assert cards_a.keys() == cards_b.keys()
        assert [key for key in cards_a if cards_a[key] != cards_b[key]] == gold
        changed = [i for i, (x, y) in enumerate(zip(cards_a[gold[0]], cards_b[gold[0]], strict=True)) if x != y]
        assert len(changed) == 1 and changed[0] < 4
        shifts[changed[0]] += 1
    assert len(pairs) == len(asks) == 116 and shifts == {0: 29, 1: 29, 2: 29, 3: 29}
    axes = {"object": "测量部件", "reference": "参照边界", "measurement": "测量方向和量", "state": "测量状态"}
    cards, rows, groups = requested(cases, catalogue, lambda turns, focus: " ".join(turns + [focus]),
                                   lambda turns, _: turns, axes)
    assert len(cards) == 6 * len(cases) and len(rows) == 3 * len(cases) and len(groups) == len(cases)
    print(f"{len(source_rows)} families, {len(asks)} unique asks, {len(cases)} sealed cases, 29 pairs per authority axis")


def main():
    from build_panel import main as build_main

    parser = argparse.ArgumentParser()
    parser.add_argument("--panel", type=Path, default=HERE)
    folder = parser.parse_args().panel
    verify(folder)
    with tempfile.TemporaryDirectory() as directory:
        rebuild = Path(directory)
        sys.argv = [sys.argv[0], "--out", str(rebuild)]
        build_main()
        assert all((rebuild / name).read_bytes() == (folder / name).read_bytes() for name in NAMES)
    print("Rebuild matches all four sealed files byte-for-byte.")


if __name__ == "__main__":
    main()

