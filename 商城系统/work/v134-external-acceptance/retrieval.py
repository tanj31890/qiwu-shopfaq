"""Retrieve cited product records. Scores nominate candidates; they cannot authorize answers."""
from hashlib import sha256
import json
from pathlib import Path
import re
import unicodedata

from vendor.rank_bm25 import BM25Okapi


def digest(data):
    return sha256(data).hexdigest()


def installed_records(site):
    """Load exactly the fact sheets and document records bound to the installed profile."""
    profile = json.loads((site / "native-catalogue-profile.json").read_bytes())
    records = {}
    for block in profile["catalogues"]:
        def checked(key):
            data = (site / block[key]["path"]).read_bytes()
            if digest(data) != block[key]["sha256"]:
                raise ValueError(f"Installed {key} changed")
            return data

        facts = checked("facts")
        metadata = json.loads(checked("records"))
        if metadata["catalog_sha256"] != digest(facts):
            raise ValueError("Catalogue is detached from its documents")
        for raw in facts.splitlines():
            fact = json.loads(raw)
            ref = "PUBLIC/" + fact["id"]
            doc = metadata["documents"][fact["source_record"]]
            if ref in records or doc["source_url"] != fact["source_url"]:
                raise ValueError(f"Duplicate ref or inconsistent document for {ref}")
            records[ref] = dict(**fact, document_sha256=doc["source_sha256"])
    return records


NUMERALS = str.maketrans("〇零一二三四五六七八九", "00123456789")


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[〇零一二三四五六七八九]{4}(?=年)", lambda m: m[0].translate(NUMERALS), text)
    result = []
    for run in re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", text):
        if run.isascii():
            result.append(run)
        else:
            result.extend(run)
            result.extend(run[i:i + 2] for i in range(len(run) - 1))
    return result


def passage(row):
    parts = [row["product_name"], *row.get("aliases", []), row["label"], *row.get("field_aliases", []),
             row["qualifier"], row["source_section"], row["unit"]]
    return " ".join(p for p in parts if p)


class CandidateIndex:
    def __init__(self, records):
        if not records:
            raise ValueError("Empty candidate corpus")
        self.records = dict(sorted(records.items()))
        self.engine = BM25Okapi([tokens(passage(r)) for r in self.records.values()])

    def retrieve(self, turns, *, confirmed_sku=None, limit=8):
        """Provide a confirmed scope only from the caller's trusted runtime context."""
        if not turns or not all(isinstance(t, str) and t.strip() for t in turns) or limit < 1:
            raise ValueError("Invalid query or candidate limit")
        scores = self.engine.get_scores(tokens(" ".join(turns)))
        eligible = [(ref, float(score)) for (ref, record), score in zip(self.records.items(), scores)
                    if confirmed_sku is None or record["product_id"] == confirmed_sku]
        return sorted(eligible, key=lambda pair: (-pair[1], pair[0]))[:limit]
