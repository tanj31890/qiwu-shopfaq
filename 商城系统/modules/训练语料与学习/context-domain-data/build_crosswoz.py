"""Convert only official CrossWOZ annotations to prefix-to-state supervision."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import unicodedata
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REVISION = "df82c9fdff91b9b130f2d6b89110d3870ba6260e"
URL = f"https://raw.githubusercontent.com/thu-coai/CrossWOZ/{REVISION}/"
FILES = {
    "train": ("b81f6a0845011bb4593d21dd58e2d76af4dd5d52e300ecc68cb8dee17ccc3cf8", 5012, 42346),
    "val": ("b2b717990f6f0a1c98daaf5dc465e61d42f7de69c0d31e88e674275b1f34c94c", 500, 4229),
    "test": ("e57703894995211bba8638f130dc7df81e8992b71f3c05c10022ad23d6ca5310", 500, 4238),
}
LICENSE = "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4"
ROLES = {"usr": "user", "sys": "assistant"}


def digest(path):
    with path.open("rb") as src:
        return sha256(src.read()).hexdigest()


def encoded(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def normalized_dialogue(messages):
    return sha256(encoded([
        (message["role"], "".join(char for char in unicodedata.normalize("NFKC", message["content"]).casefold()
                                  if char.isalnum()))
        for message in messages
    ])).hexdigest()


def packed(flat):
    result = {}
    for (domain, slot), value in sorted(flat.items()):
        result.setdefault(domain, {})[slot] = value
    return result


def state_of(message):
    result = {}
    for domain, slots in message["sys_state_init"].items():
        for slot, value in slots.items():
            if slot == "selectedResults":
                continue
            if not isinstance(value, str):
                raise ValueError("Unexpected state schema")
            if value.strip():
                result[(domain, slot)] = value
    return result


def changes(previous, current):
    result = []
    for domain, slot in sorted(previous.keys() | current.keys()):
        key = domain, slot
        if previous.get(key) == current.get(key):
            continue
        update = {"domain": domain, "slot": slot}
        if key in current:
            update.update(op="set", value=current[key])
        else:
            update.update(op="clear")
        result.append(update)
    replay = previous.copy()
    for row in result:
        key = row["domain"], row["slot"]
        if row["op"] == "set":
            replay[key] = row["value"]
        else:
            del replay[key]
    if replay != current:
        raise ValueError("Delta does not reconstruct source snapshot")
    return result


def main():
    assert digest(HERE / "raw/LICENSE.CrossWOZ.txt") == LICENSE
    known_ids, completed = set(), {}
    stats, inputs, outputs = {}, {}, {}
    split_alias = {"train": "train", "val": "dev", "test": "test"}
    for upstream, (expected_hash, expected_dialogues, expected_turns) in FILES.items():
        name = split_alias[upstream]
        archive = HERE / "raw" / (upstream + ".json.zip")
        assert digest(archive) == expected_hash
        inputs[archive.name] = {"sha256": expected_hash, "url": URL + "data/crosswoz/" + archive.name}
        with ZipFile(archive) as source:
            dialogues = json.loads(source.read(upstream + ".json"))
        assert len(dialogues) == expected_dialogues
        assert not known_ids.intersection(dialogues)
        known_ids.update(dialogues)
        counters = Counter()
        slot_occurrences = Counter()
        output = HERE / f"crosswoz-{name}.jsonl"
        with output.open("wb") as stream:
            for identifier in sorted(dialogues, key=int):
                messages = dialogues[identifier]["messages"]
                signature = normalized_dialogue(messages)
                assert signature not in completed or completed[signature] == name, "Cross-split dialogue duplicate"
                completed[signature] = name
                assert len(messages) % 2 == 0
                turns, previous = [], {}
                for index in range(0, len(messages), 2):
                    user, assistant = messages[index:index + 2]
                    assert (user["role"], assistant["role"]) == ("usr", "sys")
                    turns.append({"role": ROLES[user["role"]], "content": user["content"]})
                    current = state_of(assistant)
                    updates = changes(previous, current)
                    for key in current:
                        slot_occurrences["/".join(key)] += 1
                    counters["rows"] += 1
                    counters["state_nonempty"] += bool(current)
                    counters["update_turns"] += bool(updates)
                    counters["clear_turns"] += any(r["op"] == "clear" for r in updates)
                    counters["slot_additions"] += len(current.keys() - previous.keys())
                    counters["slot_replacements"] += sum(previous[k] != current[k] for k in previous.keys() & current.keys())
                    for row in updates:
                        counters[row["op"] + "_ops"] += 1
                    sample = dict(id=f"crosswoz/{identifier}/{index}", dialogue_id=identifier,
                                  turn_index=index, task="crosswoz_state", turns=turns,
                                  state=packed(current), updates=updates)
                    stream.write(encoded(sample) + b"\n")
                    turns.append({"role": ROLES[assistant["role"]], "content": assistant["content"]})
                    previous = current
        assert counters["rows"] == expected_turns
        outputs[output.name] = {"sha256": digest(output), "bytes": output.stat().st_size}
        stats[name] = dict(counters, original_split=upstream, dialogues=len(dialogues),
                           distinct_slots=len(slot_occurrences), slot_occurrences=dict(sorted(slot_occurrences.items())))
    receipt = dict(revision=REVISION, dataset="CrossWOZ", license="Apache-2.0",
                   license_sha256=LICENSE, license_url=URL + "LICENSE",
                   source_type="human-human Wizard-of-Oz simulated task conversations",
                   role_history="full prefix ending with current user; excludes its following assistant turn",
                   state_target="next system annotation sys_state_init, dropping blank values and selectedResults",
                   update_target="diff of consecutive snapshots; observed clears do not establish spoken withdrawal",
                   train_only_for_fitting=True, split_ids_disjoint=True, cross_split_full_dialogue_duplicates=0,
                   builder_sha256=digest(Path(__file__)), inputs=inputs, outputs=outputs, splits=stats)
    (HERE / "crosswoz-receipt.json").write_bytes(encoded(receipt) + b"\n")
    print(json.dumps({k: {k: v for k, v in s.items() if k != "slot_occurrences"}
                      for k, s in stats.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()

