"""Short-lived public catalogue context bound to the active installed profile."""
import hashlib
import hmac
import json
import re
import secrets
import time

from commerce_errors import CommerceError


SKU = re.compile(r"[a-z0-9][a-z0-9_.-]{2,79}\Z")
# These are the packaged v123 brand facts and source registry from the original release.
LEGACY_HASHES = {
    "facts.jsonl": "4e49c95682e9457e7e325f8e18a60e35de080494cd70e2614270c094d18fdb74",
    "sources.json": "dabf47c5a666b10c6d548a355126c00cf67e404c3b6fe4cdeb2f98d827dfca78",
}
TOKEN = re.compile(r"([a-z0-9][a-z0-9_.-]{2,79})~([0-9]{1,12})~([0-9a-f]{64})\Z")


class PublicPageSelections:
    def __init__(self, catalogue, profile, fact_paths, ttl=300, clock=time.time):
        self.catalogue = catalogue
        self.ttl = ttl
        self.clock = clock
        self.key = secrets.token_bytes(32)
        self.version = catalogue.version
        self.profile_hash = hashlib.sha256(profile.read_bytes()).hexdigest()
        approved = set()
        for path in fact_paths:
            for line in path.read_bytes().splitlines():
                if line.strip():
                    approved.add(json.loads(line)["id"].removeprefix("PUBLIC/"))
        legacy_dir = profile.parent / "v7_catalog"
        legacy = {}
        declarations = {}
        if all((legacy_dir / name).is_file() and hashlib.sha256((legacy_dir / name).read_bytes()).hexdigest() == digest
               for name, digest in LEGACY_HASHES.items()):
            legacy = {row["id"]: row for row in map(json.loads, (legacy_dir / "facts.jsonl").read_bytes().splitlines())}
            declarations = {row["product_id"]: row for row in json.loads(
                (legacy_dir / "sources.json").read_bytes())["sources"]}
        self.pages = {}
        for sku, entry in catalogue.products.items():
            facts = entry["facts"]
            if not SKU.fullmatch(sku) or not facts:
                continue
            records = [catalogue.catalogue_records[row["id"]] for row in facts]
            archived = all(row["id"].removeprefix("PUBLIC/") in approved and r.issuer == "manufacturer" and
                           r.document_id and r.source_sha256 and r.publisher_id
                           for row, r in zip(facts, records, strict=True))
            if archived:
                publisher_ids = {r.publisher_id for r in records}
                source_authority = "hash_registered_manufacturer_archive"
            else:
                declared = declarations.get(sku)
                if (not declared or not all(
                        (fixed := legacy.get(row["id"].removeprefix("PUBLIC/"))) and
                        fixed["product_id"] == sku and fixed == {**row, "id": fixed["id"]} and
                        fixed["source_url"] == declared["source_url"] and
                        fixed["source_group"] == declared["source_group"] and
                        r.issuer == "manufacturer" and r.region
                        for row, r in zip(facts, records, strict=True))):
                    continue
                publisher_ids = {declared["source_group"]}
                source_authority = "packaged_manufacturer_record_no_original_hash"
            if len(publisher_ids) != 1:
                continue
            scopes = {(r.region, r.revision, r.year, r.quarter, r.month) for r in records}
            if len(scopes) != 1:
                continue
            market, revision, year, quarter, month = scopes.pop()
            # A hardware edition is model identity, independent of a source document's revision.
            edition = re.search(r"-(v\d+(?:\.\d+)*)$", sku)
            if edition and not re.search(r"\b" + re.escape(edition[1]) + r"$", entry["name"], re.I):
                continue
            self.pages[sku] = {
                "public_sku": sku, "publisher": next(iter(publisher_ids)), "catalogue_version": self.version,
                "source_authority": source_authority,
                "original_archive_hash_available": archived,
                "market": market, "market_scope": "declared" if market else "not_stated_in_source",
                "hardware_revision": edition[1].upper() if edition else None,
                "hardware_revision_scope": "declared" if edition else "not_stated_in_source",
                "publication_revision": revision, "publication_year": year,
                "publication_quarter": quarter, "publication_month": month,
            }

    def signature(self, payload):
        signed = f"public-page-v1\n{self.profile_hash}\n{self.version}\n{payload}".encode("ascii")
        return hmac.new(self.key, signed, hashlib.sha256).hexdigest()

    def issue(self, payload):
        if (not isinstance(payload, dict) or payload.keys() != {"public_sku"} or
                not isinstance(payload["public_sku"], str) or not SKU.fullmatch(payload["public_sku"])):
            raise CommerceError(400, "invalid_public_sku", "请提供目录中完整的公开商品编号。")
        sku = payload["public_sku"]
        if sku not in self.catalogue.products:
            raise CommerceError(404, "unknown_public_sku", "未找到该公开商品。")
        if sku not in self.pages:
            raise CommerceError(409, "public_page_scope_unconfirmed", "请确认原厂资料所对应的地区和版次。")
        expires = int(self.clock()) + self.ttl
        value = f"{sku}~{expires}"
        return {"page_selection": f"{value}~{self.signature(value)}", "expires_at": expires, **self.pages[sku]}

    def apply(self, payload, web):
        if not isinstance(payload, dict) or "page_selection" not in payload:
            return payload
        token = payload["page_selection"]
        if not isinstance(token, str) or len(token) > 160 or not (match := TOKEN.fullmatch(token)):
            raise CommerceError(400, "invalid_page_selection", "商品页上下文无效，请重新打开商品页。")
        sku, expires, mac = match.groups()
        if sku not in self.pages or not hmac.compare_digest(self.signature(f"{sku}~{expires}"), mac):
            raise CommerceError(400, "invalid_page_selection", "商品页上下文无效，请重新打开商品页。")
        if int(expires) <= int(self.clock()):
            raise CommerceError(409, "expired_page_selection", "商品页上下文已过期，请重新打开商品页。")
        result = {key: value for key, value in payload.items() if key != "page_selection"}
        if web:
            context = result.get("context", {})
            if not isinstance(context, dict):
                raise CommerceError(400, "invalid_page_selection", "会话上下文格式无效。")
            if (context.get("knowledge_variant") is not None or context.get("knowledge_product_id") is not None or
                    context.get("public_product_id") not in (None, sku)):
                raise CommerceError(400, "conflicting_page_selection", "商品页上下文不能与另选版次同时提交。")
            result["context"] = {**context, "public_product_id": sku}
        else:
            if result.get("variant") is not None or result.get("product_id") not in (None, sku):
                raise CommerceError(400, "conflicting_page_selection", "商品页上下文不能与另选版次同时提交。")
            result["product_id"] = sku
        return result
