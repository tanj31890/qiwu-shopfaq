"""Prove legacy render collisions with the pinned local BGE tokenizer."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re

from tokenizers import Tokenizer

HERE = Path(__file__).resolve().parent
WORK = HERE.parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def legacy_render():
    path = WORK / "v151-maturity/engine.py"
    tree = ast.parse(path.read_bytes())
    method = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "render")
    namespace = {}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), namespace)
    return namespace["render"]


def variants(case):
    for edit, gold, label in zip(case["edit"], case.get("gold", [0, 1]), case["labels"]):
        correction = edit + case.get("long_tail", "")
        yield [case["before"], correction, *case["later"], case["question"]], gold, label


def check(base):
    pin = read(WORK / "v151-maturity/bge.json")["files"]["tokenizer.json"]
    tokenizer_file = base / "tokenizer.json"
    assert hashlib.sha256(tokenizer_file.read_bytes()).hexdigest() == pin
    tokenizer = Tokenizer.from_file(str(tokenizer_file))
    tokenizer.enable_truncation(max_length=256, strategy="longest_first")
    render = legacy_render()
    cases_file = HERE / "cases.json"
    cases = read(cases_file)
    report = []
    for case in cases:
        left, right = variants(case)
        assert left[1] != right[1] and left[0][-1] == right[0][-1]
        prompts = [render(turns, turns[-1]) for turns, _, _ in (left, right)]
        assert prompts[0] == prompts[1]
        assert all(edit not in prompts[0] for edit in case["edit"])
        for _, gold, label in (left, right):
            assert label in case["cards"][gold]
        lengths = []
        for card in case["cards"]:
            a, b = [tokenizer.encode(prompt, card) for prompt in prompts]
            assert (a.ids, a.type_ids, a.attention_mask) == (b.ids, b.type_ids, b.attention_mask)
            assert not a.overflowing and not b.overflowing
            lengths.append(len(a.ids))
        report.append(dict(axis=case["axis"], family=case["family"], gold_indices=[left[1], right[1]],
                           focus=left[0][-1], lengths=lengths,
                           loss="turn_window" if case["later"] else "per_turn_character_cap"))

    fitting = WORK / "v168-fit/dataset"
    families = {case["family"] for case in cases}
    model_codes = set(re.findall(r"[A-Z]{4}-\d+", str(cases)))
    assert len(families) == 4 and len(model_codes) == 5
    heldout_focus = {case["question"] for case in cases}
    heldout_turns = {tuple(turns) for case in cases for turns, _, _ in variants(case)}
    fit_corrections = []
    for name in ("train.jsonl", "dev.jsonl", "cards.json"):
        content = (fitting / name).read_bytes()
        assert all(key.encode("utf-8") not in content for key in families | model_codes), name
        if name.endswith(".jsonl"):
            for line in content.splitlines():
                row = json.loads(line)
                turns = tuple(row["turns"])
                assert turns not in heldout_turns and turns[-1] not in heldout_focus, name
                if "correction_axis" in row:
                    fit_corrections.append(turns)
    assert len(fit_corrections) == 240 and {len(turns) for turns in fit_corrections} == {3}
    return dict(challenges=report, identical_prompt_pairs=len(report),
                identical_same_card_encodings=sum(len(row["lengths"]) for row in report),
                tokenizer_sha256=pin, identical_pair_both_correct_possible=0,
                case_sha256=hashlib.sha256(cases_file.read_bytes()).hexdigest(),
                matching_fit_families_models_foci_or_turns=0,
                v168_added_correction_groups=len(fit_corrections), v168_added_correction_turn_counts=[3])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, type=Path)
    print(json.dumps(check(parser.parse_args().base), ensure_ascii=False, indent=2))

