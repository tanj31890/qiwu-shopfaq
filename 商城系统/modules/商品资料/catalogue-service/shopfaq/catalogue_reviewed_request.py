"""Offline ceiling for a reviewed interpretation of an exact buyer conversation.

The request reader cannot name a product, field, citation, answer or value.
The normal router resolves the owner and handles permission and withdrawal.
Only an independently verified archive proposition can supply the response.
"""
import hashlib
import json
from pathlib import Path

from catalogue_context import requirements
from catalogue_defined_field import DefinedFields
from catalogue_reading import CatalogueConstraints
from product_guidance import norm


def fingerprint(turns):
    data = json.dumps(turns, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def matches(frame, source):
    if (frame["unresolved"] or frame["reading"] not in {"nominal", "verbatim"}
            or frame["measure"] == "other" or frame["subject"] == "other"):
        return False
    if (source["subject"], source["measure"]) != (frame["subject"], frame["measure"]):
        return False
    if frame["document"] not in {"any", source["document"]} or frame["document"] == "other":
        return False
    if source["unit_policy"] == "verbatim_only" and frame["reading"] != "verbatim":
        return False
    have, want = source["axes"], frame["axes"]
    if "other" in want or not set(source["needs"]) <= want.keys():
        return False
    for name, value in want.items():
        if name == "dimension_axes" and value in {"printed_order", "three_dimensions"}:
            if source["measure"] != "dimensions" or name not in have:
                return False
            continue
        if name not in have or value != have[name]:
            return False
    return True


class ReviewedRequest:
    mode = "sealed_human_ceiling"
    def __init__(self, judge, path):
        bundle = json.loads(Path(path).read_bytes())
        self.catalogue = judge.catalogue
        if (bundle["schema"] != "open-request-frame-1"
                or bundle["catalogue_version"] != self.catalogue.version):
            raise ValueError("Reviewed request schema or catalogue snapshot mismatch")
        self.frames = bundle["requests"]
        self.by_product = {}
        loaded = set()
        for record in bundle["sources"]:
            ref = record["ref"]
            if ref in loaded or ref not in judge.claims:
                raise ValueError("Proposition must have one previously verified archive claim")
            loaded.add(ref)
            row = self.catalogue.docs[ref]
            doc = self.catalogue.evidence("PUBLIC/" + ref, self.catalogue.version)
            if (not doc or doc["source_record"]["source_sha256"] != record["source_sha256"]
                    or doc["source_section"] != row["source_section"]
                    or any(row[k] != record[k] for k in ("product_id", "field", "value", "unit", "source_section"))
                    or not set(record["needs"]) <= record["axes"].keys()):
                raise ValueError("Archive contract does not agree with the live evidence")
            self.by_product.setdefault(row["product_id"], []).append(record)

    def lookup(self, judge, sku, turns, layout, index):
        return self.frames.get(fingerprint(turns))

    def extra_checks(self, judge, sku, frame, target, turns, layout, index):
        return True

    def answer(self, judge, sku, turns, layout, index):
        frames = self.lookup(judge, sku, turns, layout, index)
        if not frames or sku not in self.by_product:
            return
        raw = turns[-1]
        cell = layout[index]
        # A whole co-ordinated phrase with an incompletely mapped predicate is
        # deliberately left to the ordinary parser. Do not swap two recipients.
        selected = [f for f in frames if f["index"] == index
                    and f["focus"]["turn"] == len(turns) - 1
                    and f["focus"]["start"] <= cell.target[0] < cell.target[1] <= f["focus"]["end"]]
        if len(selected) != 1:
            return
        frame = selected[0]
        if not (0 <= frame["focus"]["start"] < frame["focus"]["end"] <= len(raw)):
            return
        if sum(frame["focus"]["start"] <= q.target[0] < q.target[1] <= frame["focus"]["end"] for q in layout) != 1:
            return
        witnesses = []
        roles = set()
        for span in frame["witnesses"]:
            t, a, b = (span[k] for k in ("turn", "start", "end"))
            if any(type(x) is not int for x in (t, a, b)) or not (0 <= t < len(turns) and 0 <= a < b <= len(turns[t])):
                return
            roles.add(span["role"])
            witnesses.append(turns[t][a:b])
        if not {"subject", "measure"} <= roles or "unresolved" in roles:
            return
        from catalogue_adjudication import PRIVATE_SOURCE, physical
        current = raw[frame["focus"]["start"]:frame["focus"]["end"]]
        if physical(current) or PRIVATE_SOURCE.search(current):
            return
        if any(physical(t) or PRIVATE_SOURCE.search(t) for t in witnesses):
            return
        targets = [source for source in self.by_product[sku] if matches(frame, source)]
        if len(targets) != 1:
            return
        target = targets[0]
        if not self.extra_checks(judge, sku, frame, target, turns, layout, index):
            return
        row = self.catalogue.docs[target["ref"]]
        record = self.catalogue.catalogue_records[target["ref"]]
        for t in (current, *witnesses):
            if (not DefinedFields.edition_supported(t, record)
                    or not CatalogueConstraints.from_request(norm(t)).permits(row, None, record)
                    or any(not req.permits(self.catalogue, row) for req in requirements(t, self.catalogue))):
                return
        evidence = self.catalogue.evidence("PUBLIC/" + target["ref"], self.catalogue.version)
        if (not evidence or evidence["source_record"]["source_sha256"] != target["source_sha256"]
                or evidence["source_section"] != target["source_section"]):
            return
        result = self.catalogue._render_fields(sku, {row["field"]: [row]})
        judge.claims[row["id"]].decorate(result)
        result["facts"]["reviewed_request"] = {
            "schema": "open-request-frame-1", "mode": self.mode,
            "question": [frame["focus"]["start"], frame["focus"]["end"]],
            "source_sha256": target["source_sha256"],
        }
        return result
