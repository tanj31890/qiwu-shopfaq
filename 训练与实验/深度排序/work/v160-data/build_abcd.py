"""Rebuild the customer-only ABCD v1.1 train/dev import using Python 3.7+."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata

COMMIT = "6b8700ce67c6b37b062dd7a60abc76d7ef832a97"
SOURCE = "https://github.com/asappresearch/abcd"
CHECKSUMS = {
    "data/abcd_v1.1.json.gz": "2bdf53ac359543dcdc38d55bc6513e78df120363f8f44870716e909f4606de15",
    "data/ontology.json": "c9ef551f700bb8c4abcb8f18eb9fbd5083031c52137ef67b216341ca0f54445f",
    "LICENSE": "1a917ec609c902c077cee3aeaa8485144bed67a424ec047184e59cddd2900e60",
}
SENSITIVE = {
    "customer_name", "username", "email", "phone", "street_address",
    "full_address", "city", "state", "zip_code", "order_id", "account_id",
    "pin_number", "security_answer", "password", "payment_method",
}
CONTACT = re.compile(
    r"\b(?:e[ -]?mail|phone|mobile|(?:first |last |full |customer )?name|"
    r"user[ -]?name|address|zip|postal|password|passcode|pin|security (?:answer|question)|"
    r"(?:order|account|tracking|card|reference|confirmation)\s*(?:id|number|no\.?|#))\b"
    r"|\b(?:verify|confirm|provide|give|send)\b.{0,30}\b(?:identity|details|info(?:rmation)?)\b"
    r"|\b(?:i am|i'm|this is)\s+(?:mr|ms|mrs|dr)\.?\b"
    r"|\b(?:i go by|call me|reach me at|contact me at|my id|last four)\b",
    re.I,
)
PLACEHOLDER = re.compile(r"<[^<>\n]{1,80}>")
IDENTIFIER = re.compile(r"\d|@|https?[:/]|www\.|\b[a-z0-9-]+\.(?:com|org|net|edu)\b", re.I)
ROLEPLAY_FIELDS = ("personal", "order")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def dump(handle, obj):
    handle.write(json.dumps(obj, sort_keys=True, ensure_ascii=False) + "\n")


def private_literals(record, slots):
    literals = set()
    for section in ROLEPLAY_FIELDS:
        for key, value in record["scenario"][section].items():
            if key in SENSITIVE and isinstance(value, str):
                literals.add(normalized(value))
                if key == "customer_name":
                    literals.update(normalized(value).split())
    for turn in record["delexed"]:
        if turn["speaker"] == "action":
            _, _, action, args, _ = turn["targets"]
            if SENSITIVE.intersection(slots.get(action, ())):
                literals.update(normalized(value) for value in args if isinstance(value, str))
    words = sorted((re.escape(value) for value in literals if len(value) >= 2),
                   key=lambda value: (-len(value), value))
    return re.compile(r"(?<!\w)(?:" + "|".join(words) + r")(?!\w)") if words else None


def clean(raw, previous_agent, literals, audit):
    text = normalized(raw)
    if not text:
        audit["empty_customer_turns"] += 1
        return None
    if CONTACT.search(text) or CONTACT.search(previous_agent):
        audit["removed_contact_context_turns"] += 1
        return None
    if IDENTIFIER.search(text):
        audit["removed_identifier_turns"] += 1
        return None
    if PLACEHOLDER.search(text) or (literals and literals.search(text)):
        audit["removed_known_scenario_or_placeholder_turns"] += 1
        return None
    return text


def build_split(records, output, split, flows, slots):
    counts = Counter()
    intent_counts = Counter()
    action_counts = Counter()
    ids = set()
    full = set()
    openings = set()
    prefixes = set()
    prefix_rows = Counter()
    files = {kind: output / (split + "." + kind + ".jsonl")
             for kind in ("dialogue", "action")}
    with files["dialogue"].open("w", encoding="utf-8", newline="\n") as dialogue, \
            files["action"].open("w", encoding="utf-8", newline="\n") as actions:
        for record in records:
            cid = record["convo_id"]
            if type(cid) is not int or cid in ids:
                raise ValueError("Invalid or duplicate source dialogue ID")
            ids.add(cid)
            flow = record["scenario"]["flow"]
            subflow = record["scenario"]["subflow"]
            if flow == "storewide_query" and re.fullmatch(r"[a-z]+_[1-4]", subflow):
                subflow = subflow.rsplit("_", 1)[0]
                counts["mapped_numbered_intents"] += 1
            elif flow == "single_item_query" and re.fullmatch(r"[a-z]+_(?:how|other)_[1-4]", subflow):
                subflow = subflow.split("_", 1)[0]
                counts["mapped_numbered_intents"] += 1
            if subflow not in flows[flow]:
                if (flow, subflow) not in {("subscription_inquiry", "status_questions"),
                                           ("order_issue", "status_delivery_date")}:
                    raise ValueError("Unknown source intent")
                counts["excluded_undeclared_intent_dialogues"] += 1
                continue
            common = {"dialogue_id": "abcd:" + str(cid), "flow": flow, "intent": subflow}
            turns = record["delexed"]
            literals = private_literals(record, slots)
            customer = []
            previous_agent = ""
            usable_cutoff = None
            for index, turn in enumerate(turns):
                speaker = turn["speaker"]
                if speaker == "customer":
                    counts["source_customer_turns"] += 1
                    text = clean(turn["text"], previous_agent, literals, counts)
                    if text:
                        customer.append(text)
                        usable_cutoff = index + 1
                    else:
                        usable_cutoff = None
                elif speaker == "agent":
                    previous_agent = normalized(turn["text"])
                elif speaker == "action":
                    _, annotation, action, _, _ = turn["targets"]
                    if annotation != "take_action" or action not in slots:
                        raise ValueError("Unknown source action")
                    if usable_cutoff is not None:
                        dump(actions, dict(common, customer_turns=customer,
                                           cutoff_source_turn=usable_cutoff,
                                           action_source_turn=index + 1, action=action))
                        action_counts[action] += 1
                        prefix = tuple(customer)
                        prefixes.add(prefix)
                        prefix_rows[prefix] += 1
                        usable_cutoff = None
                else:
                    raise ValueError("Unknown speaker")
            if customer:
                dump(dialogue, dict(common, customer_turns=customer))
                full.add(tuple(customer))
                openings.add(customer[0])
                intent_counts[subflow] += 1
                counts["retained_customer_turns"] += len(customer)
    counts["source_dialogues"] = len(ids)
    counts["dialogue_rows"] = sum(intent_counts.values())
    counts["action_rows"] = sum(action_counts.values())
    return {
        "counts": dict(counts), "intents": dict(intent_counts), "actions": dict(action_counts),
        "files": {path.name: sha(path) for path in files.values()},
    }, ids, full, openings, prefixes, prefix_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="checkout of asappresearch/abcd")
    parser.add_argument("output", type=Path)
    paths = parser.parse_args()
    for name, expected in CHECKSUMS.items():
        if sha(paths.source / name) != expected:
            raise ValueError("Pinned source checksum mismatch: " + name)
    ontology = json.loads((paths.source / "data/ontology.json").read_text(encoding="utf-8"))
    flows = ontology["intents"]["subflows"]
    slots = {action: fields for group in ontology["actions"].values()
             for action, fields in group.items()}
    with gzip.open(paths.source / "data/abcd_v1.1.json.gz", "rt", encoding="utf-8") as source:
        data = json.load(source)
    paths.output.mkdir(parents=True, exist_ok=True)
    (paths.output / "ABCD-LICENSE.txt").write_bytes((paths.source / "LICENSE").read_bytes())
    manifest = {
        "source": SOURCE, "commit": COMMIT, "source_sha256": CHECKSUMS,
        "license": "MIT", "paper": "https://aclanthology.org/2021.naacl-main.239/",
        "corpus": "human roleplay for a fictional retailer",
        "taxonomy": {"flow_intents": flows, "action_names": sorted(slots)},
        "splits": {},
    }
    split_metadata = []
    for split in ("train", "dev"):
        report, ids, full, openings, prefixes, prefix_rows = build_split(data[split], paths.output, split, flows, slots)
        manifest["splits"][split] = report
        split_metadata.append((ids, full, openings, prefixes, prefix_rows))
    train, dev = split_metadata
    if train[0] & dev[0]:
        raise ValueError("Source dialogue ID appears in both splits")
    manifest["cross_split"] = {
        "shared_source_dialogue_ids": 0,
        "shared_unique_full_customer_sequences": len(train[1] & dev[1]),
        "shared_unique_opening_turns": len(train[2] & dev[2]),
        "dev_action_rows_with_exact_train_action_prefix": sum(
            dev[4][prefix] for prefix in train[3] & dev[3]
        ),
    }
    with (paths.output / "manifest.json").open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(manifest, sort_keys=True, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
