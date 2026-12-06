"""Offline, operator-supplied annotations tied to immutable public source records."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from catalogue_reading import CatalogueConstraints
from catalogue_context import Requirement
from product_guidance import norm
from semantic_measurement import describe, matches


KEYS = set("fact_id product_id field subject relation conditions unit source_record source_sha256 source_section".split())


IDENTITY = re.compile(r"(?:(?:我|我们)(?:自己|手里|手头)?(?:这次|已经|已|也|现在)?(?:确定|确认|选定|选中|选择|选|购买|买)?"
                      r"(?:型号|货号)?(?:为|是|了|的)?|(?:这|那|该)(?:件|台|款|只|把|个)(?:商品|设备)?"
                      r"(?:的)?(?:型号|货号)?(?:为|是)|(?:型号|货号)(?:为|是|写为)|(?:为|是))?")


def bound_context(catalogue, sku, previous, premises, ledger):
    """Only one attested owner may contribute scope; uncertain historical text is retained.

    Remove only a complete positive identity declaration; any other buyer words
    have to pass the same closed grammar as the current question.
    """
    if any(b.sku != sku for b in ledger.objects.values()) or ledger.buyer.sku not in (None,sku):
        return
    result = []
    for turn in (*previous,*premises):
        for text in re.split(r"[。；;，,\n]",turn):
            text=text.strip()
            if not text:
                continue
            normalized = norm(text)
            hits = catalogue._dialogue_mentions(normalized)
            if hits:
                if len(hits)!=1 or hits[0][2]!={sku}:
                    return
                a,b,_=hits[0]
                left=normalized[:a].strip()
                right=normalized[b:].strip()
                for label in ledger.objects:
                    if left.startswith(label):
                        left=left[len(label):].strip()
                        break
                if right or not IDENTITY.fullmatch(left):
                    return
            else:
                result.append(text)
    return tuple(result)


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate key in public field evidence")
    return result


def read(blob):
    return json.loads(blob, object_pairs_hook=unique_object)


def seal(row):
    return sha256(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",", ":")).encode()).digest()


def original_records(paths, archive_paths=None):
    """Verify archived bytes once, then bind each existing section to its publication."""
    indexed = {}
    for path in map(Path, paths):
        manifest = read(path.read_bytes())
        if manifest.get("schema_version") != 1:
            raise ValueError("Unknown archive inventory format")
        for item in manifest["sources"].values():
            raw = (path.parent / item["archive"]).resolve()
            if not raw.is_relative_to(path.parent.resolve()) or not raw.is_file():
                raise ValueError("Missing local public source archive")
            document = raw.read_bytes()
            digest = sha256(document).hexdigest()
            if digest != item["source_sha256"] or len(document) != item["byte_count"]:
                raise ValueError("Changed public source archive")
            if archive_paths is not None:archive_paths[digest]=raw
            for fact in item["facts"]:
                identifier = fact["ref"]
                identity = (digest, item["source_url"], fact["product_id"], fact["source_section"])
                if identifier in indexed and indexed[identifier] != identity:
                    raise ValueError("Conflicting archived public fact")
                indexed[identifier] = identity
    return indexed


class SemanticContracts:
    def __init__(self, catalogue, paths, inventories, blobs):
        self.catalogue = catalogue
        self.by_product = defaultdict(list)
        self.panel_aliases = defaultdict(set)
        self.product_document_aliases = defaultdict(set)
        self.sealed = {}
        self.source_tables = {}
        archive_paths={};texts={};claim_pages={};manual_archives={};spec_archives={};panel_archives={};product_archives={};measure_archives={};claim_tables={}
        originals = original_records(inventories,archive_paths)
        catalogs = {sha256(blob).hexdigest(): {read(line)["id"] for line in blob.splitlines() if line.strip()}
                    for _, blob in blobs}
        signatures = []
        seen = set()
        for path in map(Path, paths):
            data = path.read_bytes()
            manifest = read(data)
            if (set(manifest) != {"schema_version", "catalog_sha256", "contracts"}
                    or type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
                    or manifest["catalog_sha256"] not in catalogs or not isinstance(manifest["contracts"], list)):
                raise ValueError("Invalid public field contract manifest")
            for contract in manifest["contracts"]:
                if (not isinstance(contract, dict) or set(contract)-{"reading","typed","claim","manual_cell","quantity_claim","pdf_spec","html_spec","source_relation","pdf_panel","product_document","source_measure","source_table"}!=KEYS
                        or len({"claim","typed","manual_cell","quantity_claim","pdf_spec","html_spec","source_relation","pdf_panel","product_document","source_measure","source_table"}.intersection(contract))>1
                        or any(type(contract[k]) is not str or not contract[k].strip() for k in KEYS - {"conditions", "unit"})
                        or type(contract["unit"]) is not str or not isinstance(contract["conditions"], dict)
                        or not all(isinstance(v, str) and v and k for k, v in contract["conditions"].items())):
                    raise ValueError("Invalid public field contract")
                identifier = contract["fact_id"].removeprefix("PUBLIC/")
                contract = dict(contract, fact_id=identifier)
                if identifier in seen or identifier not in catalogs[manifest["catalog_sha256"]]:
                    raise ValueError("Duplicate or misplaced public contract")
                seen.add(identifier)
                row = catalogue.docs[identifier]
                record = catalogue.catalogue_records[identifier]
                if "reading" in contract:
                    from catalogue_reviewed_terms import validate
                    validate(contract["reading"],contract,row)
                if (any(contract[k] != row.get(k) for k in ("product_id", "field", "unit", "source_record", "source_section"))
                        or not record.document_id or contract["source_sha256"] != record.source_sha256
                        or originals.get("PUBLIC/" + identifier) != (record.source_sha256, row["source_url"],
                                                                   row["product_id"], row["source_section"])):
                    raise ValueError("Contract does not identify an archived public fact")
                if "typed" in contract:
                    from catalogue_typed_facts import original_text,validate as validate_typed
                    digest=record.source_sha256
                    if digest not in texts:texts[digest]=original_text(archive_paths[digest],digest)
                    validate_typed(contract,row,texts[digest])
                if {"claim","quantity_claim","html_spec"} & contract.keys():
                    from catalogue_source_claims import Page,validate as validate_claim
                    digest=record.source_sha256
                    if digest not in claim_pages:
                        page=Page.load(archive_paths[digest],digest)
                        page.product_names={catalogue.docs[ref[7:]]["product_name"] for ref,source in originals.items()
                                            if source[0]==digest and ref[7:] in catalogue.docs}
                        claim_pages[digest]=page
                    if "html_spec" in contract:
                        from catalogue_html_specs import validate as validate_html_spec
                        validate_html_spec(contract,row,claim_pages[digest])
                    elif "quantity_claim" in contract:
                        from catalogue_quantity_claims import validate as validate_quantity
                        validate_quantity(contract,row,claim_pages[digest])
                    else:
                        validate_claim(contract,row,claim_pages[digest])
                if "manual_cell" in contract:
                    from catalogue_manual_cells import ManualArchive, validate as validate_cell
                    digest=record.source_sha256
                    if digest not in manual_archives:
                        manual_archives[digest]=ManualArchive(archive_paths[digest],digest)
                    validate_cell(contract,row,record,manual_archives[digest])
                if "pdf_spec" in contract:
                    from catalogue_pdf_specs import PdfSpecs,validate as validate_pdf_spec
                    digest=record.source_sha256
                    if digest not in spec_archives:
                        owners={source[2] for source in originals.values() if source[0]==digest}
                        spec_archives[digest]=PdfSpecs(archive_paths[digest],digest),owners
                    validate_pdf_spec(contract,row,record,*spec_archives[digest])
                if "source_relation" in contract:
                    from catalogue_source_relations import validate as validate_relation
                    from catalogue_pdf_specs import PdfSpecs
                    from catalogue_source_claims import Page
                    digest=record.source_sha256
                    owners={src[2] for src in originals.values() if src[0]==digest}
                    if archive_paths[digest].suffix.lower()==".pdf":
                        if digest not in spec_archives:
                            spec_archives[digest]=PdfSpecs(archive_paths[digest],digest),owners
                        archive=spec_archives[digest][0]
                    else:
                        if digest not in claim_pages:
                            archive=Page.load(archive_paths[digest],digest)
                            archive.product_names={catalogue.docs[ref[7:]]["product_name"] for ref,src in originals.items()
                                                   if src[0]==digest and ref[7:] in catalogue.docs}
                            claim_pages[digest]=archive
                        archive=claim_pages[digest]
                    validate_relation(contract,row,record,archive,owners)
                if "pdf_panel" in contract:
                    from catalogue_pdf_panels import PdfPanels,validate as validate_panel
                    digest=record.source_sha256
                    if digest not in panel_archives:
                        owners={source[2]:catalogue.docs[ref.removeprefix("PUBLIC/")]["product_name"]
                                for ref,source in originals.items() if source[0]==digest}
                        panel_archives[digest]=PdfPanels(archive_paths[digest],digest),owners
                    validate_panel(contract,row,record,*panel_archives[digest])
                    if len(panel_archives[digest][1])>1:
                        # Here the printed header has been tied by the archive
                        # validator to this exact named product variant.
                        heading=contract["pdf_panel"]["heading"]
                        for alias in (heading,record.publisher_id+" "+heading):
                            self.panel_aliases[norm(alias)].add(row["product_id"])
                if "source_table" in contract:
                    from catalogue_source_table import TablePage, validate as validate_table
                    digest=record.source_sha256
                    if digest not in claim_tables:
                        source=archive_paths[digest]
                        if source.suffix.lower() not in {".htm",".html"}:
                            raise ValueError("Expected a manufacturer HTML table")
                        owners={entry[2] for entry in originals.values() if entry[0]==digest}
                        claim_tables[digest]=(TablePage.load(source,digest),owners)
                    validate_table(contract,row,record,*claim_tables[digest])
                    self.source_tables[identifier]=contract
                if "source_measure" in contract:
                    from catalogue_source_measure import MeasuredPdf,Page,validate as validate_measure
                    digest=record.source_sha256
                    if digest not in measure_archives:
                        path=archive_paths[digest]
                        document=MeasuredPdf(path,digest) if path.suffix.lower()==".pdf" else Page.load(path,digest)
                        owners={entry[2] for entry in originals.values() if entry[0]==digest}
                        if isinstance(document,Page):document.product_names={catalogue.products[k]["name"] for k in owners}
                        measure_archives[digest]=(document,owners)
                    validate_measure(contract,row,record,*measure_archives[digest])
                if "product_document" in contract:
                    from catalogue_product_document import ColumnArchive,product_model,validate as validate_product_document
                    from catalogue_source_claims import Page
                    digest=record.source_sha256
                    if digest not in product_archives:
                        path=archive_paths[digest]
                        document=ColumnArchive(path,digest) if path.suffix.lower()==".pdf" else Page.load(path,digest)
                        owners={entry[2] for entry in originals.values() if entry[0]==digest}
                        product_archives[digest]=(document,owners)
                    document,owners=product_archives[digest]
                    validate_product_document(contract,row,record,document,owners)
                    if isinstance(document,Page):
                        brand=norm(row["product_name"]).split()[0]
                        if re.sub(r"[^a-z0-9]","",brand)==re.sub(r"[^a-z0-9]","",norm(record.publisher_id)):
                            model=product_model(row)
                            for spelling in {brand.replace("’","'"),brand.replace("'","’")}:
                                self.product_document_aliases[f"{spelling} {model}"].add(row["product_id"])
                self.by_product[row["product_id"]].append(contract)
                self.sealed[identifier] = (seal(row),record,seal(contract))
            signatures.append(sha256(data).digest())
        self.digest = sha256(b"".join(sorted(signatures))).hexdigest()

    def verify(self, sku, raw, context=(), requirements=(), changed=(), field=None):
        """Return a decision, semantic witnesses and a single official ref, never model text."""
        if sku in changed or sku not in self.by_product:
            return {"reason": "unavailable_or_modified"}
        request = describe(raw, context)
        if request.get("reason") != "complete":
            return request
        valid = []
        for contract in self.by_product[sku]:
            identifier = contract["fact_id"]
            row = self.catalogue.docs[identifier]
            record = self.catalogue.catalogue_records[identifier]
            if (seal(row), record, seal(contract)) != self.sealed[identifier]:
                return dict(request,reason="changed_catalogue_evidence")
            # Existing typed applicability and scope records retain their own proof rules.
            if (identifier in self.catalogue.applicability or identifier in self.catalogue.scope_proofs
                    or not matches(request, contract) or not all(r.permits(self.catalogue, row) for r in requirements)):
                continue
            texts = (raw, *context)
            if not all(CatalogueConstraints.from_request(t).permits(row, None, record)
                       and Requirement(norm(t),"document").permits(self.catalogue,row)
                       for t in texts):
                continue
            if record.issuer != "manufacturer":
                continue
            valid.append(contract)
        if len(valid) != 1 or (field is not None and valid[0]["field"] != field):
            return dict(request, reason="no_unique_supported_frame")
        candidate, = valid
        ref = "PUBLIC/" + candidate["fact_id"]
        archived = self.catalogue.evidence(ref, self.catalogue.version)
        if (not archived or archived.get("source_record", {}).get("source_sha256") != candidate["source_sha256"]
                or archived.get("source_section") != candidate["source_section"]):
            return dict(request, reason="source_readback")
        return dict(request, reason="verified", ref=ref, version=self.catalogue.version,
                    proof={k:candidate[k] for k in ("subject","relation","conditions","unit",
                                                      "source_record","source_section","source_sha256")})
