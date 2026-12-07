"""Append original simulated revision, quantity and unit contrasts to v166 fitting data."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "v165-training"))
from assemble import digest, normalized, read, write
from catalog import CARD
from current_request import confirm

SOURCE = HERE / "catalogue.txt"
BASE = WORK / "v166-training" / "dataset"
QUANTITY = re.compile(r"(\d+(?:\.\d+)?)([A-Za-z\u4e00-\u9fff°²³/]+)")
UNITS = {"mm/圈": "毫米每圈", "cm/圈": "厘米每圈", "cm²": "平方厘米",
         "mm²": "平方毫米", "cm³": "立方厘米", "mm/格": "毫米每格",
         "mm/步": "毫米每步", "cm/步": "厘米每步", "g/m²": "克每平方米",
         "L/min/路": "升每分钟每路", "mL/min/路": "毫升每分钟每路"}
CONVERSION = {
    "mm": ("length", 1), "cm": ("length", 10),
    "mm²": ("area", 1), "cm²": ("area", 100),
    "mL": ("volume", 1), "cm³": ("volume", 1),
    "g": ("mass", 1), "kg": ("mass", 1000),
    "mm/圈": ("pitch", 1), "cm/圈": ("pitch", 10),
    "mL/min/路": ("flow", 1), "L/min/路": ("flow", 1000),
}


def read_catalogue():
    families = {}
    for number, line in enumerate(SOURCE.read_text(encoding="utf-8").splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        cells = tuple(line.split("|"))
        if len(cells) == 3 and all(cells) and cells not in families:
            header = cells
            families[header] = []
        elif len(cells) == 5 and all(cells) and families:
            families[header].append(cells)
        else:
            raise ValueError(f"Malformed authoring record at line {number}")
    if not families or any(len(fields) != 3 for fields in families.values()):
        raise ValueError("Each simulated catalogue must have three sibling fields")
    return families


def card(scope, field, value):
    return ("模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。"
            .format(**scope) + f"{field}：{value}。")


def parsed(text):
    match = CARD.fullmatch(text)
    if match is None:
        raise ValueError(f"Unsupported evidence syntax: {text}")
    return match.groupdict()


def stored_id(text):
    return "v167-proof/" + sha256(text.encode("utf-8")).hexdigest()


def verification_menu(candidates):
    """Render compound units in legacy verifier syntax without changing their meaning."""
    menu = {}
    for key, text in candidates.items():
        details = parsed(text)
        match = QUANTITY.fullmatch(details["value"])
        if match is None:
            raise ValueError(f"Unexpected simulated quantity: {text}")
        number, unit = match.groups()
        suffix = UNITS.get(unit, unit.replace("/", "每") if re.search(r"[\u4e00-\u9fff]", unit) else unit)
        field = details.pop("field")
        details.pop("value")
        menu[key] = card(details, field, number + suffix)
    return menu


def comparable_value(quantity):
    amount, unit = QUANTITY.fullmatch(quantity).groups()
    dimension, ratio = CONVERSION[unit]
    return dimension, Decimal(amount) * ratio


def contrasts():
    rows, cards, questions, categories = [], {}, set(), set()
    counts = Counter()
    for number, ((category, condition, alternative), facts) in enumerate(read_catalogue().items(), 1):
        family = f"JXE{number:03}"
        if category in categories or len({item[0] for item in facts}) != len(facts):
            raise ValueError(f"Repeated category or field: {family}")
        categories.add(category)
        source = category + "规格附页"
        scope = dict(source=source, sku=family, revision="R207", condition=condition)
        alternates = dict(source=category + "备货抄页", sku=f"JXF{number:03}",
                          revision="R206", condition=alternative)
        # Every supported question in this family sees precisely the same set of cards.
        menu = {stored_id(text): text for text in (
            card(scope, field, value) for field, value, *_ in facts
        )}
        for index, (field, value, near_value, axis, question) in enumerate(facts, 1):
            query = normalized(question)
            if query in questions:
                raise ValueError(f"Duplicate authored question: {question}")
            questions.add(query)
            turns = [f"我在看型号 {family} 的 R207。工况为{condition}。",
                     f"请以《{source}》为准。", question]
            target = card(scope, field, value)
            replacement = card(scope | {axis: alternates[axis]}, field, near_value)
            if axis == "revision" and (value == near_value or comparable_value(value) != comparable_value(near_value)):
                raise ValueError(f"Revision contrast must preserve the quantity across units: {family}/{field}")
            original, updated = parsed(target), parsed(replacement)
            changed = {key for key in original if original[key] != updated[key]}
            expected = {axis, "value"} if value != near_value else {axis}
            if changed != expected or stored_id(replacement) in menu:
                raise ValueError(f"Invalid evidence replacement: {family}/{field}: {changed}")
            gold = stored_id(target)
            near = stored_id(replacement)
            missing = {key: text for key, text in menu.items() if key != gold}
            missing[near] = replacement
            for candidates, labels in ((menu, [gold]), (missing, [])):
                proof = confirm(turns, verification_menu(candidates), field)
                verified = [proof["card_id"]] if proof["action"] == "cite" else []
                if verified != labels or len(candidates) != 3:
                    raise ValueError(f"Proof disagrees with authored result: {family}/{field}: {proof}")
                rows.append(dict(turns=turns, focus="顾客想核对商品规格。" + question,
                                 scenario="v160_scope_natural_proof", scope_family=family,
                                 scope_intent=f"v167-{family.lower()}-{index}", comparison_menu=family,
                                 ids=sorted(candidates), gold=labels))
            cards.update(missing)
            counts[axis] += 1
        cards.update(menu)
    return rows, cards, counts


def build(out):
    earlier = read(BASE / "receipt.json")
    for name, expected in earlier["files"].items():
        if digest(BASE / name) != expected:
            raise ValueError(f"V166 input changed: {name}")
    appended, new_cards, counts = contrasts()
    families = {row["scope_family"] for row in appended}
    queries = {normalized(row["turns"][-1]) for row in appended}
    old_cards = read(BASE / "cards.json")
    if old_cards.keys() & new_cards.keys() or set(old_cards.values()) & set(new_cards.values()):
        raise ValueError("An authored evidence card overlaps previously fitted content")
    for name in ("train.jsonl", "dev.jsonl"):
        with (BASE / name).open(encoding="utf-8") as file:
            for item in map(json.loads, file):
                if (item.get("scope_family") in families or normalized(item["turns"][-1]) in queries
                        or normalized(item.get("focus", "")) in queries):
                    raise ValueError(f"An authored family or question overlaps {name}")
    out.mkdir(parents=True, exist_ok=False)
    write(out / "cards.json", old_cards | new_cards)
    for name in ("dev.jsonl", "descriptions.json"):
        (out / name).write_bytes((BASE / name).read_bytes())
    inherited = (BASE / "train.jsonl").read_bytes()
    extra = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in appended)
    (out / "train.jsonl").write_bytes(inherited.removesuffix(b"\n") + b"\n" + extra.encode("utf-8"))
    old_count = earlier["rows"]["train"]["total"]
    receipt = dict(
        files={name: digest(out / name) for name in earlier["files"]},
        inherited_v166=earlier["files"], catalogue_sha256=digest(SOURCE),
        authored_cards=len(new_cards), contrast_pairs_by_axis=dict(counts),
        rows={"train": dict(from_v166=old_count, total=old_count + len(appended),
                            added=len(appended), families=len(families)),
              "dev": dict(from_v166=earlier["rows"]["dev"]["total"], added=0,
                          total=earlier["rows"]["dev"]["total"])},
        calibration_rows=earlier["calibration_rows"],
        calibration_seal_sha256=earlier["calibration_seal_sha256"],
        model_holdout_rows_in_fitting=0,
    )
    write(out / "receipt.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    build(parser.parse_args().out)
