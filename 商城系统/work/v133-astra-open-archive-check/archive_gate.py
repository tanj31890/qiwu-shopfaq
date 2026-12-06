"""Source-only gate. The HTTP client must never control confirmed identity or attestations."""
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

from originals import check_original,require

DEFAULT_BUNDLE=Path(__file__).resolve().parent.parent/"v133-source-bridge"/"bundle"
PINS={
 "source-scope.jsonl":"cab0b63bbf1da15dd7e257f3bea43ea63852fdf6eca85f94312c9a3dac4e767a",
 "source-conflicts.json":"63dceebdc2cfca3ad5cd82eef31a780e015a11ed1d3f9cac4d48f832c3839924",
 "facts.jsonl":"e567e0413b3a08e3b6127ab60c9ab0468783e68bd0b69d8340cff5030a151796",
 "catalogue-records.json":"75f19bb5ecc9b319b3ca264e5c9c8df24173a8eba6c2a5cabc7fa66d6b991a2d",
 "source-inventory.json":"4b93e6c3e283e6e5d1ba730b46fbdecc78eb5b53e4ce01cdd5e4c0f883baa624"}
FIELDS={"subject","measure","document","axes","open_conditions","reading","review_state"}
STATES={"buyer_uncertain","legacy_unsupported","unclassified"}
# One canonical meaning for each admitted source axis; no opaque answer or citation slots.
ALIASES={"source_location":"location","measurement_origin":"relative_to","pivot_basis":"config",
         "arm_design":"arms","dimension_order":"dimension_axes"}
VOCAB={
 "year":"year","month":"month","ambient_c":"decimal","noncondensing":"boolean","approximate":"boolean",
 "quantity_basis":{"effective","total"},"power_state":{"operating","storage_transport"},
 "bound":{"max","min"},"relative_to":{"armrest_pair","whole_product","seat","floor"},
 "location":{"table","diagram"},"arms":{"adjustable"},"region":{"apac"},
 "config":{"including_pivot","standard_row"},"mounting_bracket":{"included","excluded"},
 "accessories":{"included","excluded","bracket_included"},"dimension_axes":{"ordered_wlh","ordered_whd","ordered_wdh","printed_order","three_dimensions"},
 "furniture_type":{"chair","stool"},"environmental_quantity":{"temperature","altitude","humidity"},
 "requested_precision":{"approximation_allowed","exact"},"requested_unit":{"g","in","mm","m","°C","%","pixels"}}
DOCS={"any":None,"manual":"manual","product_page":"product_page","specification_sheet":"specification","specification":"specification","brochure":"brochure","catalogue":"catalogue"}
SUBJECTS={"imaging_sensor","armrest","armrest_pair","product","operating_environment"}
MEASURES={"pixels","height","separation","temperature","humidity","altitude","mass","dimensions"}
UNKNOWN={"unknown","unspecified","undecided"}
def digest(data):return sha256(data).hexdigest()
def same(a,b):return type(a) is type(b) and a==b
def pairs(items):
    if type(items) is not list or len(items)>40 or any(type(it) is not dict or set(it)!={"key","value"} or type(it["key"]) is not str for it in items):
        raise ValueError("invalid_condition_shape")
    raw={}
    for it in items:
        if it["key"] in raw:raise ValueError("duplicate_condition")
        raw[it["key"]]=it["value"]
    return raw

def normalize(raw):
    out={}
    for requested,v in raw:
        k=ALIASES.get(requested,requested)
        if k in {"revision","document_number","document_id"}:raise ValueError("publication_identifier_not_attested")
        rule=VOCAB.get(k)
        if rule is None:raise ValueError("unregistered_condition")
        if type(v) is str and v in UNKNOWN:raise ValueError("unspecified_condition")
        if rule=="boolean":valid=type(v) is bool
        elif rule=="year":valid=type(v) is str and bool(re.fullmatch(r"[1-9][0-9]{3}",v))
        elif rule=="month":valid=type(v) is str and bool(re.fullmatch(r"[1-9]|1[0-2]",v))
        elif rule=="decimal":valid=type(v) is str and bool(re.fullmatch(r"-?(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,2})?",v))
        else:valid=type(v) is str and v in rule
        if not valid:raise ValueError("unregistered_condition_value")
        if k in out and not same(out[k],v):raise ValueError("contradictory_condition")
        out[k]=v
    return out

def decision(status,reason,**detail):
    return dict(status=status,reason=reason,allowed_source_refs=[],evidence=None,runtime_authorized=False,**detail)

class ArchiveGate:
    def __init__(self,bundle=DEFAULT_BUNDLE):
        self.bundle=Path(bundle)
        blobs={}
        for name,pin in PINS.items():
            data=(self.bundle/name).read_bytes();require(digest(data)==pin,"Bundle pin mismatch: "+name);blobs[name]=data
        scopes=list(map(json.loads,blobs["source-scope.jsonl"].splitlines()))
        facts={"PUBLIC/"+f["id"]:f for f in map(json.loads,blobs["facts.jsonl"].splitlines())}
        declarations=json.loads(blobs["catalogue-records.json"]); docs=declarations["documents"]
        inv=json.loads(blobs["source-inventory.json"])["sources"]
        require(declarations["catalog_sha256"]==PINS["facts.jsonl"] and set(inv)==set(docs),"Unbound document inventory")
        self.rows=defaultdict(list);self.archives={};self.cells={}
        keys={s["ref"] for s in scopes};require(len(keys)==len(scopes)==len(facts) and keys==set(facts),"Missing original rows")
        conflicts=json.loads(blobs["source-conflicts.json"])
        self.conflicts=conflicts["groups"]+conflicts["independent_axes"]
        for group in self.conflicts:require(set(group["refs"])<=keys,"Unbound source conflict")
        for doc_id,record in docs.items():
            manifest=inv[doc_id];path=self.bundle/manifest["archive"]
            require(all(same(manifest.get(k),v) for k,v in record.items()),"Document mismatch")
            raw=path.read_bytes();require(digest(raw)==record["source_sha256"] and len(raw)==manifest["byte_count"],"Changed manufacturer original")
            self.archives[doc_id]=(path,record["source_sha256"]);members=[s for s in scopes if s["document"]==doc_id]
            require({(r["ref"],r["product_id"],r["source_section"]) for r in manifest["facts"]}==
                    {(s["ref"],s["product"],s["locator"]) for s in members},"Wrong document-cell link")
            self.cells.update(check_original(path,members))
            for s in members:
                f=facts[s["ref"]]
                require(all(s[a]==f[b] for a,b in (("product","product_id"),("document","source_record"),("locator","source_section"),
                        ("normalized_value","value"),("unit","unit"),("condition","qualifier"))),"Fact/scope row conflict")
                require(s["document_sha256"]==record["source_sha256"] and s["publisher"]==record["publisher_id"]
                        and f["source_url"]==record["source_url"] and record["issuer"]=="manufacturer","Original provenance mismatch")
                require(all(s["axes"].get(k)==v for k,v in record.items() if k in {"year","month","region"}),"Unbound publication axes")
                require(not s["permit_general"],"Unexpected unconditioned source record")
                self.rows[s["product"]].append((s,record))
        require(self.cells.keys()==keys,"Missing original witnesses")

    def _fresh(self,doc_id):
        path,expected=self.archives[doc_id]
        try:
            return digest(path.read_bytes())==expected and all(digest((self.bundle/n).read_bytes())==p for n,p in PINS.items())
        except OSError:return False

    def resolve(self,confirmed_product_id,buyer,*,verified_open_conditions=None):
        """Return an archive candidate, never a release decision or a buyer-text verifier.

        verified_open_conditions is a server-side attestation from an independent
        raw-span checker covering all residual conditions. Never populate it by copying a model output in production.
        """
        if type(confirmed_product_id) is not str or confirmed_product_id not in self.rows:return decision("unsupported","unconfirmed_product")
        if type(buyer) is not dict or set(buyer)!=FIELDS:return decision("unsupported","invalid_request_shape")
        state=buyer["review_state"]
        if type(state) is not dict or set(state)!=STATES or type(state["legacy_unsupported"]) is not bool or type(state["unclassified"]) is not bool or not (state["buyer_uncertain"] is None or type(state["buyer_uncertain"]) is bool):
            return decision("unsupported","invalid_review_state")
        if state["unclassified"]:return decision("unsupported","unclassified_request")
        if state["buyer_uncertain"] is not False:return decision("ambiguous","buyer_uncertainty_not_cleared")
        if buyer["reading"] not in ("nominal","verbatim"):return decision("unsupported","not_a_nominal_or_printed_reading")
        subject,measure,doc=buyer["subject"],buyer["measure"],buyer["document"]
        if not all(type(x) is str for x in (subject,measure,doc)) or subject not in SUBJECTS or measure not in MEASURES or doc not in DOCS:
            return decision("unsupported","unregistered_subject_measure_or_document")
        if type(buyer["axes"]) is not dict or any(type(k) is not str for k in buyer["axes"]):
            return decision("unsupported","invalid_axes")
        typed=dict(buyer["axes"])
        try:
            opened=pairs(buyer["open_conditions"]);witnessed=pairs([] if verified_open_conditions is None else verified_open_conditions)
            if opened.keys()!=witnessed.keys() or any(not same(v,witnessed[k]) for k,v in opened.items()):
                return decision("unsupported","open_conditions_lack_independent_witness")
            if "other" in typed:
                if typed["other"]!="unknown" or not state["legacy_unsupported"]:return decision("unsupported","uncovered_legacy_axis")
                typed.pop("other")
            if state["legacy_unsupported"] and not opened:return decision("unsupported","uncovered_legacy_axis")
            conditions=normalize([*typed.items(),*opened.items()])
        except ValueError as exc:
            reason=str(exc)
            return decision("ambiguous" if reason=="unspecified_condition" else "unsupported",reason)
        # A pair of arms is distinct from a single arm's height.
        if subject=="armrest" and measure=="separation" and conditions.get("relative_to")=="armrest_pair":subject="armrest_pair"
        possible=[];missing={}
        for r,record in self.rows[confirmed_product_id]:
            if r["subject"]!=subject or r["measure"]!=measure or DOCS[doc] not in (None,record["publication"]):continue
            facts=dict(r["axes"]);required=set(facts)-{"approximate","dimension_axes"}
            facts["requested_unit"]=r["unit"]
            if subject=="product":facts["relative_to"]="whole_product"
            if subject=="armrest_pair":facts["relative_to"]="armrest_pair"
            if confirmed_product_id in ("steelcase-series1-chair","steelcase-series1-stool"):
                facts["furniture_type"]=confirmed_product_id.rsplit("-",1)[1]
            if subject=="operating_environment":facts["environmental_quantity"]=measure
            if facts.get("approximate"):facts["requested_precision"]="approximation_allowed"
            mismatch=False
            for key,val in conditions.items():
                if key=="dimension_axes" and val in {"printed_order","three_dimensions"} and "dimension_axes" in r["axes"]:continue
                if key not in facts or not same(val,facts[key]):mismatch=True;break
            if mismatch:continue
            possible.append((r,record))
            missing[r["ref"]]=sorted(required-conditions.keys())
        if not possible:return decision("unsupported","no_source_for_submitted_conditions")
        union=sorted({k for vals in missing.values() for k in vals})
        if len(possible)!=1 or union:
            ids={r["ref"] for r,_ in possible}
            matches=[g.get("id",g.get("axis")) for g in self.conflicts if len(ids.intersection(g["refs"]))>1]
            return decision("ambiguous","missing_or_conflicting_source_selectors",missing_conditions=union,
                            candidate_count=len(possible),conflicts=matches)
        row,record=possible[0]
        if not self._fresh(row["document"]):return decision("unsupported","archive_changed")
        out=decision("unique","unique_verified_manufacturer_row")
        out["allowed_source_refs"]=[row["ref"]]
        out["evidence"]=deepcopy(dict(source_ref=row["ref"],product=row["product"],source_sha256=row["document_sha256"],
              document=row["document"],publication=record["publication"],source_url=record["source_url"],locator=row["locator"],
              printed_value=self.cells[row["ref"]]["text"],compiled_display=row["printed_value"],normalized_value=row["normalized_value"],unit=row["unit"],published_axes=row["axes"],
              condition=row["condition"],source_limitation=row["unresolved_reason"],original_witness=self.cells[row["ref"]]))
        return out

def accepted_contract():
    return dict(confirmed_products=["cisco-cbw150ax","sony-ilce-6400","steelcase-series1-chair","steelcase-series1-stool"],request_fields=sorted(FIELDS),review_state_fields=sorted(STATES),subjects=sorted(SUBJECTS),measures=sorted(MEASURES),
        documents=sorted(DOCS),readings=["nominal","verbatim"],open_conditions="list of {key,value}",aliases=ALIASES,
        condition_values={k:sorted(v) if isinstance(v,set) else v for k,v in VOCAB.items()},
        blocked_publication_identifiers=["revision","document_number","document_id"],
        rule="Explicit unknowns and unregistered values block. For tagged edition, location, configuration, environment and reference surface supply all required source axes. Approximation and a printed dimension order can be disclosed from the original. Each open condition requires independent server attestation. A source result does not verify user text, permissions or final delivery.")
