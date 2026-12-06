"""Freeze listwise and evidence-witness data from audited v141/v142 product cases."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import unicodedata

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
BASE = WORK / "v141-data"
EXT = WORK / "v142-product-data"

V142_WITHDRAWALS = {
    "giga-clock": "我把主核擦掉了",
    "nano-memory": "后来圈被划了",
    "giga-voltage": "我把 VIN 的选择取消",
    "nano-pwm": "最后型号刚被撤回",
    "giga-bus": "我划掉了 I2C",
    "pico-second-headers": "把with headers的选择撤了",
    "camera-two-widths": "广角方案刚撤回",
    "camera-video": "我把旧方案的选择删了",
}
ARM_STATE = dict(choose_first="confirmed", switch="confirmed_other", undecided="unresolved",
                 withdraw="withdrawn", unpublished_combination="no_evidence")


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def read_rows(path):
    return [json.loads(r) for r in path.read_bytes().splitlines()]


def write_rows(path, rows):
    path.write_bytes("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode())


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def dialogue(row):
    return tuple(map(normalized, row["turns"]))


def literal(turns, turn, phrase):
    assert turns[turn].count(phrase) == 1, (turn, phrase)
    offset = turns[turn].index(phrase)
    return [turn, offset, offset + len(phrase)]


def native_key(row):
    return f"{row['dataset']}/{row['id']}/{row['index']}"


def state_supervision(row, legacy, extension):
    key, turns = row["id"], row["turns"]
    null_fields = ("owner_name", "owner_selection", "field", "condition", "state_span", "withdrawal_signal")
    output = {k: None for k in null_fields}
    output.update(source=None, state=None, source_selected=[])
    if key in extension:
        reading = extension[key]
        output.update(owner_name=reading.get("owner_name"), owner_selection=reading.get("owner_selection"),
                      field=reading["spans"].get("field"), condition=reading["spans"].get("condition"),
                      state_span=reading["state_span"], state=reading["state"],
                      source_selected=reading["selected_evidence"],
                      mentions=reading["state_mentions"], source="v142_reviewed_spans")
        if reading["state"] == "withdrawn":
            name = row["group"].rsplit("/", 1)[1]
            output["withdrawal_signal"] = literal(turns, 1, V142_WITHDRAWALS[name])
    elif key in legacy:
        reading = legacy[key]
        assert reading["turns"] == turns and reading["focus"] == row["focus"]
        subject, measure, _, _, axes, conditions, flags, witnesses = reading["targets"][0][1]
        output.update(source="v141_native_spans", subject=subject, measure=measure, axes=axes,
                      open_conditions=conditions, flags=flags, native_witnesses=witnesses)
        # A subject mention does not certify ownership. A generic scope
        # mention does not certify a still-active condition.
        measures = [span for role, *span in witnesses if role == "measure"]
        if len(measures) == 1:
            output["field"] = measures[0]
    elif "arm" in row:
        output.update(state=ARM_STATE[row["arm"]], source="v141_authored_counterfactual")
        if row["arm"] == "withdraw":
            output["withdrawal_signal"] = literal(turns, 1, "撤回这个选择")
            output["state_span"] = [1, 0, len(turns[1])]
    # v141 dev contrast carries manually verified candidate axes but no owner
    # selection pointer. It is not a generic state pointer training source.
    for label in null_fields:
        if output[label] is None:
            continue
        t, lo, hi = output[label]
        assert 0 <= t < len(turns) and 0 <= lo < hi <= len(turns[t]), (key, label)
    for marker in output.get("mentions", ()):
        t, lo, hi = marker["span"]
        assert turns[t][lo:hi] == marker["text"]
    return output


def ranking(row):
    positives, negatives, masked = [], [], []
    ids, texts = set(), set()
    for c in row["candidates"]:
        assert c["id"].startswith("PUBLIC/") and c["id"] not in ids
        assert c["source_sha256"] in row["original_documents"]
        assert len(c["text"].splitlines()) == 6
        ids.add(c["id"])
        if c["supervised"] and c["label"] == "support":
            positives.append(c["id"])
            texts.add(c["text"])
        elif c["supervised"] and c["label"] == "conflict":
            negatives.append(c["id"])
            texts.add(c["text"])
        else:
            masked.append(c["id"])
    eligible = bool(positives and negatives)
    if eligible:
        assert len(texts) == len(positives) + len(negatives), row["id"]
    return dict(positives=positives, negatives=negatives, masked=masked, eligible=eligible)


def buckets(rows, axis):
    if axis == "group":
        return {row["group"] for row in rows}
    if axis == "dialogue":
        return {dialogue(row) for row in rows}
    return {value.casefold() for row in rows for value in row[axis]}


def main():
    base_sources = {base: BASE / (base + ".jsonl") for base in
                    ("train", "dev", "test", "train-synthetic", "dev-contrast")}
    extra = EXT / "train-synthetic.jsonl"
    base_receipt = json.loads((BASE / "receipt.json").read_bytes())
    contrast_receipt = json.loads((BASE / "dev-contrast-receipt.json").read_bytes())
    ext_receipt = json.loads((EXT / "receipt.json").read_bytes())
    for name, path in base_sources.items():
        receipt = contrast_receipt["sha256"] if name == "dev-contrast" else base_receipt["output_sha256"]
        assert fingerprint(path) == receipt[path.name]
    contrast_audit = BASE / "dev-contrast-audit.jsonl"
    assert fingerprint(contrast_audit) == contrast_receipt["sha256"][contrast_audit.name]
    audit = {
        (r["query_id"], r["ref"]): r for r in read_rows(contrast_audit)
    }
    assert fingerprint(extra) == ext_receipt["hashes"][extra.name]
    span_source = [BASE / (s + "-spans.jsonl") for s in ("train", "dev", "test")]
    legacy = {}
    for p in span_source:
        assert fingerprint(p) == base_receipt["output_sha256"][p.name]
        for row in read_rows(p):
            key = native_key(row)
            assert key not in legacy
            legacy[key] = row
    ext_spans = EXT / "train-spans.jsonl"
    assert fingerprint(ext_spans) == ext_receipt["hashes"][ext_spans.name]
    extension = {r["id"]: r for r in read_rows(ext_spans)}
    frozen = BASE / "new-independent/cases.json"
    freeze_file = BASE / "new-independent/freeze.json"
    freeze = json.loads(freeze_file.read_bytes())
    assert fingerprint(frozen) == freeze["cases_sha256"]
    reserved_dialogues = {dialogue(member) for group in json.loads(frozen.read_bytes()) for member in group["pair"]}
    reserved_docs = {entry["sha256"] for entry in freeze["originals"].values()}

    split_sources = {
        "train": [base_sources["train"], base_sources["train-synthetic"], extra],
        "dev": [base_sources["dev"], base_sources["dev-contrast"]],
        "test": [base_sources["test"]],
    }
    specs, data, by_group = {}, {}, defaultdict(list)
    for split, files in split_sources.items():
        entries = []
        for path in files:
            for row in read_rows(path):
                row["ranking"] = ranking(row)
                row["state_supervision"] = state_supervision(row, legacy, extension)
                assert dialogue(row) not in reserved_dialogues
                assert not reserved_docs.intersection(row["original_documents"])
                if row["id"] in extension:
                    assert row["ranking"]["positives"] == row["state_supervision"]["source_selected"]
                if path == base_sources["dev-contrast"]:
                    assert split == "dev" and row["ranking"]["eligible"]
                    for c in row["candidates"]:
                        source = audit[(row["id"], c["id"])]
                        assert source["label"] == c["label"] and source["locator"] and source["printed"]
                by_group[split, row["group"]].append(row)
                entries.append(row)
        assert len({r["id"] for r in entries}) == len(entries)
        data[split] = entries
        specs[split] = dict(rows=len(entries), groups=len({r["group"] for r in entries}),
                            positives_present=sum(bool(r["ranking"]["positives"]) for r in entries),
                            listwise_rows=sum(r["ranking"]["eligible"] for r in entries),
                            listwise_groups=len({r["group"] for r in entries if r["ranking"]["eligible"]}),
                            withdrawals_with_witness=sum(
                                r["state_supervision"]["withdrawal_signal"] is not None for r in entries),
                            provenance_counts=dict(Counter(r["provenance"] for r in entries)))
    for a, b in (("train", "dev"), ("train", "test"), ("dev", "test")):
        for axis in ("dialogue", "group", "families", "publishers", "original_documents"):
            assert not buckets(data[a], axis) & buckets(data[b], axis), (a, b, axis)
    # Every training ranking pair was reviewed in both directions within its
    # original contrast group. Do not infer negatives across group boundaries.
    for (split, group), entries in by_group.items():
        supervised = {p for r in entries for p in r["ranking"]["positives"]}
        for row in entries:
            if row["ranking"]["eligible"]:
                assert set(row["ranking"]["negatives"]) <= supervised, (group, row["id"])
    for split, entries in data.items():
        write_rows(HERE / (split + ".jsonl"), entries)

    sources = [*base_sources.values(), *span_source, extra, ext_spans, frozen, freeze_file, contrast_audit,
               BASE / "receipt.json", BASE / "dev-contrast-receipt.json", EXT / "receipt.json"]
    receipt = dict(splits=specs, protected_dialogues_used=0, cross_split_overlap=0,
                   inputs={p.relative_to(WORK).as_posix(): fingerprint(p) for p in sources},
                   outputs={s + ".jsonl": fingerprint(HERE / (s + ".jsonl")) for s in data},
                   builder_sha256=fingerprint(Path(__file__)))
    (HERE / "receipt.json").write_bytes((json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode())
    print(json.dumps(specs, ensure_ascii=False))


if __name__ == "__main__":
    main()
