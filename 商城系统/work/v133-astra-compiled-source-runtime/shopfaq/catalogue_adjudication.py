"""Adjudicate a buyer's atomic public question against an archived source proposition."""
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from catalogue_candidate_plan import PHYSICAL, SECRET, Identity, PublicCandidatePlan
from catalogue_contents import asks_actual_contents
from catalogue_context import ACTUAL, Requirement, requirements
from catalogue_field_contracts import seal
from catalogue_instance import COMPLETED, DENIAL, INSTALLED
from catalogue_objects import SENTENCE, UNKNOWN, UNCERTAIN, WITHDRAW
from catalogue_reading import CatalogueConstraints
from catalogue_reviewed_terms import ReviewedReading
from catalogue_withdrawal import Withdrawal
from catalogue_property_scope import PropertyHistory, ScopedRegister
from catalogue_defined_field import DefinedFields
from catalogue_question_positions import positions, packet, navigation
from catalogue_categorical import verify as categorical_witness, publication_selection, ORIGINAL_COMMAND
from catalogue_typed_facts import Proposition, FORBIDDEN as TYPED_FORBIDDEN, SOURCE as TYPED_SOURCE, compact as typed_text
from catalogue_scoped_objects import QuestionOwners, Register, QUESTION_OWNER, ORD_REFERENCE, compact
from inquiry_parts import MODEL_GUESS, MODEL_HYPOTHESIS, MODEL_OWNER, UNCONFIRMED_SELECTION
from product_guidance import norm
from public_catalog import _has_extension
from public_scope_shadow import ORDER_REFERENCE, PRIVATE, admitted_public_turns
from semantic_measurement import UNIT_BY_NAME, UNITS, canonical


@dataclass(frozen=True)
class Operation:
    label: str
    question: str
    dimension: str


# Ordinary measurement operations; the measured part is derived from each source
# label and has to bind to a separate noun in the actual buyer clause.
OPS = {
    "height":Operation("高度|外高","高度|外高|多高","length"),
    "width":Operation("宽度|外宽","宽度|外宽|多宽","length"),
    "depth":Operation("深度|进深","深度|进深|多深","length"),
    "length":Operation("长度","长度|多长","length"),
    "capacity":Operation("容量|容积","容量|容积|能装|装","volume"),
    "weight":Operation("净重|重量|自重","净重|重量|自重|多重|多沉","mass"),
    "material":Operation("材料|材质","材料|材质|料","material"),
}
RELATION={"nominal_length":"length","product_weight":"weight","product_mass":"weight","net_weight":"weight"}
REPORT=r"(?:官方网站|官网|官方|原厂|厂家|厂商|原装|原配|标称|额定|规格表|产品表|技术表|资料|规格)"
GRAM=r"(?:的|这款|该款|那款|这只|本身|自己|原本|外形|前后|整机|这个型号|请问|另外|再问|先问|又|上)"
CONNECT=r"(?:的|是|为|有|用|采用|使用|写|列|标|标示|标注|标的|标为|公布|给出|列出|列的|要求)"
ASK=r"(?:多少|几|什么|哪种)"
UNITS_RX="|".join(re.escape(t) for t in sorted(UNIT_BY_NAME,key=len,reverse=True))
MACHINE={"产品","整机","机器","设备","整台"}
WHOLE=MACHINE|{"本体","机身","整杯","杯体"}
BACKGROUND_ACTUAL=re.compile(r"实测|实际|现场|验收|手头|换装|改装|副厂|第三方")
ACTIVE_SCOPE=re.compile(r"只|仅|改按|改填|改查|要按|要填|要查|为准|按.+(?:条件|口径|资料|记录)")
PRIVATE_SOURCE=re.compile(r"内部|售后|私有|门店|台账|订单|截图|施工单|维修单|验收单")
ASK_SOURCE=re.compile(REPORT)
INACTIVE=re.compile(r"不按|不用|别用|别按|不要|并非|不是|排除|假设|假如|如果|可能|尚未确认|不确定|不用再|不再按|先撤回")
ATOM=re.compile(r"[a-z0-9]+",re.I)
CN_SUBJECT=re.compile(r"[\u4e00-\u9fff]{1,16}")
ORIGINAL_COMPONENT=re.compile(r"(?:原配|原装|原厂)([\u4e00-\u9fff]{1,7}?)(?=口径|时|下|为准|。|[，,；;]|$)")
PUBLIC_TOPICS={"public_specification","specification","specs","general","unknown","product"}


def clean(text):
    return re.sub(r"\s+","",canonical(text)).strip("，,。？?；;！!")


def code(text):
    return "".join(ATOM.findall(canonical(text)))


@dataclass(frozen=True)
class Property:
    operation: str
    subject: str
    whole: bool

    @classmethod
    def read(cls,contract,row):
        op=RELATION.get(contract["relation"],contract["relation"])
        if op not in OPS:return
        if op=="material":
            if row["unit"]:return
        else:
            unit=UNIT_BY_NAME.get(canonical(row["unit"]))
            if not unit or UNITS[unit][0]!=OPS[op].dimension:return
        source=clean(row["label"])
        tail=re.search(r"(?:"+OPS[op].label+r")$",source)
        if not tail:return
        subject=re.sub(r"^(?:"+REPORT+")+","",source[:tail.start()])
        subject=re.sub(r"(?:(?:标称|额定|外形|标示|的))+$","",subject)
        if subject and not CN_SUBJECT.fullmatch(subject):return
        whole=subject in WHOLE or not subject and contract["subject"]=="product"
        if not subject and not whole:return
        if subject.startswith(("最高","最大","最低","最小")):return
        return cls(op,subject,whole)

    def witnesses(self,query,unit,condition_terms,*,implicit=False):
        """A full match binds an independent raw subject, operation, and optional unit."""
        text=clean(query)
        directions={"前后":"depth","左右":"width","上下":"height"}
        if any(term in text and axis!=self.operation for term,axis in directions.items()):return False
        for phrase in sorted(condition_terms,key=len,reverse=True):
            text=re.sub(re.escape(phrase)+r"(?:口径下|口径|条件下|时|下)", "",text)
        prefix=rf"(?:(?:{GRAM})|(?:{REPORT}))*"
        connectors=rf"(?:(?:{REPORT})|(?:{CONNECT})|(?:的|本身|自己|外形|前后|又))*"
        subjects={self.subject} if self.subject else set()
        if self.subject in MACHINE or not self.subject:subjects|=MACHINE
        noun="(?:"+"|".join(re.escape(s) for s in sorted(subjects,key=len,reverse=True))+")"
        op="(?:"+OPS[self.operation].question+")"
        # Unit-only short forms need an explicit grammatical subject and quantity
        # operation. A bare numeral cue never selects an unknown component.
        shape=rf"(?:{op}{connectors}(?:{ASK})?|{connectors}{ASK}{op})"
        if self.whole and self.operation=="weight":
            shape=rf"(?:{shape}|{ASK}(?=(?:{UNITS_RX})$))"
        pattern=rf"{prefix}{noun}{connectors}{shape}(?P<unit>{UNITS_RX})?(?:呢|呀)?"
        found=re.fullmatch(pattern,text)
        if not found and implicit:
            found=re.fullmatch(rf"{prefix}{connectors}{op}{connectors}(?:{ASK})?(?P<unit>{UNITS_RX})?(?:呢|呀)?",text)
        if not found:return False
        asked=found["unit"]
        if asked and UNIT_BY_NAME[asked]!=UNIT_BY_NAME.get(canonical(unit)):return False
        return bool(re.search(ASK+"|多[高宽深长重沉]",text))


def physical(t):
    return bool(asks_actual_contents(t) or PHYSICAL.search(t) or ACTUAL.search(t)
                or (COMPLETED.search(t) or INSTALLED.search(t)) and not DENIAL.search(t))


def condition_check(contract,row,record,text):
    selected=[]
    for k,v in contract["conditions"].items():
        if k=="axis" and v==contract["relation"]:continue
        if k=="component" and v=="whole_product" and contract["subject"]=="product":continue
        if k=="measurement_basis" and v=="net" and "净重" in row["label"]:continue
        if k=="configuration":
            # A model-and-market code is an identity only when both are carried
            # by this archived row. Assembly/kit/accessory variants never qualify.
            models={code(x) for x in [row.get("article_or_style",""),*row.get("aliases",())]
                    if re.fullmatch(r"[a-z0-9][a-z0-9.\-/]*",canonical(x)) and any(t.isdigit() for t in x)}
            regions={record.region} if record.region else set()
            locale=re.match(r"^/[a-z]{2}-([a-z]{2})(?:/|$)",urlsplit(row["source_url"]).path.lower())
            if locale:regions.add(locale[1])
            if any(code(v)==model+region for model in models for region in regions):continue
            return
        if k in {"includes","excludes","included_component","excluded_component"}:
            # The term itself must appear in both the reviewed publication row and
            # the actual request with the same explicit inclusion polarity.
            term=re.escape(canonical(v))
            member=re.compile(rf"(排除|(?:不|未|无)?(?:包含|包括|含有|含|装有|装上|装|带有|带))\s*{term}(?![a-z0-9])")
            def signed(text):
                return [(m[0],not m[1].startswith(("排除","不","未","无"))) for m in member.finditer(text)]
            polarity=k in {"includes","included_component"}
            loc=canonical(row["label"]+"。"+row.get("qualifier","")+"。"+row["source_section"])
            requested=signed(canonical(text))
            if any(INACTIVE.search(t) and signed(t) for t in re.split(r"[。，；;,]",text)):return
            if {p for _,p in requested}!={polarity} or {p for _,p in signed(loc)}!={polarity}:return
            selected.extend(t for t,_ in requested)
            continue
        if k=="gender" and {"men":"男款","women":"女款"}.get(v,"\0") in row["product_name"]:
            opposite="女款" if v=="men" else "男款"
            if opposite in text:return
            continue
        if k=="market" and v in {record.region,{"jp":"japan","us":"united_states"}.get(record.region)}:continue
        if k=="published_release":
            parts=re.fullmatch(r"(\d{4})[-_](\d{2})[-_](\d{2})",v)
            if parts:
                y,m,d=map(int,parts.groups())
                if f"{y}年{m}月{d}日" in clean(row.get("qualifier","")):continue
            return
        if k in {"fitting","fill_limit"} and "original" in v:
            source=row["label"]+"。"+row.get("qualifier","")
            matches=[m[0] for m in ORIGINAL_COMPONENT.finditer(source) if m[0] in text]
            if not matches:return
            if any(INACTIVE.search(t) and any(p in t for p in matches) for t in re.split(r"[。，；;,]",text)):return
            selected.extend(matches)
            continue
        if k in {"catalogue_edition","mounting"}:
            pieces=ATOM.findall(canonical(v))
            expr=r"(?<![a-z0-9])"+r"[\s/_.-]*".join(map(re.escape,pieces))+r"(?![a-z0-9])"
            if not pieces or not re.search(expr,canonical(text)):
                return
            if any(INACTIVE.search(t) and re.search(expr,canonical(t)) for t in re.split(r"[。，；;,]",text)):return
            if k=="catalogue_edition" and code(v) not in code(record.revision or ""):return
            continue
        return
    return selected


class PublicAdjudicator:
    def __init__(self,catalogue,ranker=None,replay=None,coverage=False,typed=False,claims=False,question_frames=False,pdf_specs=False,
                 source_relations=False,scope_certificates=False):
        self.catalogue=catalogue
        self.registry=catalogue.semantic_contracts
        if pdf_specs and self.registry is not None:
            catalogue.bind_verified_aliases(self.registry.panel_aliases)
        if source_relations and self.registry is not None:
            catalogue.bind_verified_aliases(self.registry.product_document_aliases)
        if not self.registry:raise ValueError("Public adjudication requires archived field contracts")
        self.plan=PublicCandidatePlan(catalogue)
        self.ranker=ranker
        self.replay=replay
        self.coverage=coverage
        self.scope_certificates=None
        self.original_witnesses=None
        if scope_certificates:
            from catalogue_scope_certificate import ScopeCertificates
            from catalogue_original_witness import OriginalWitnesses
            self.scope_certificates=ScopeCertificates(catalogue,self.registry)
            self.original_witnesses=OriginalWitnesses(self.scope_certificates)
        self.typed={}
        self.claims={}
        self.quantity_source=False
        self.published_names={}
        self.table_versions={}
        table_names={}
        if source_relations:
            from catalogue_source_table import registered_table_names
            table_names=registered_table_names(self.registry,catalogue)
        self.properties={}
        self.readings={}
        for items in self.registry.by_product.values():
            for c in items:
                row=catalogue.docs[c["fact_id"]]
                prop=Property.read(c,row)
                if prop:self.properties[row["id"]]=prop
                if "reading" in c:self.readings[row["id"]]=ReviewedReading(c)
                if typed:
                    proposition=Proposition(c,row)
                    if proposition.kind:self.typed[row["id"]]=proposition
                if claims and ({"claim","manual_cell","quantity_claim","html_spec"} & c.keys() or pdf_specs and {"pdf_spec","pdf_panel"} & c.keys()
                               or source_relations and {"source_relation","product_document","source_measure","source_table"} & c.keys()):
                    if "source_table" in c:
                        from catalogue_source_table import TableQuestion
                        proof=TableQuestion(c,row,table_names)
                        if proof.family:self.table_versions[row["product_id"]]=proof
                    elif "source_measure" in c:
                        from catalogue_source_measure import SourceMeasureQuestion
                        proof=SourceMeasureQuestion(c,row)
                    elif "product_document" in c:
                        from catalogue_product_document import ProductDocumentQuestion
                        proof=ProductDocumentQuestion(c,row)
                    elif "source_relation" in c:
                        from catalogue_source_relations import RelationQuestion
                        proof=RelationQuestion(c,row)
                    elif "pdf_panel" in c:
                        from catalogue_pdf_panels import PdfPanelQuestion
                        proof=PdfPanelQuestion(c,row)
                    elif "pdf_spec" in c:
                        from catalogue_pdf_specs import PdfSpecQuestion
                        proof=PdfSpecQuestion(c,row)
                        if proof.kind=="dimensions":self.quantity_source=True
                    elif "manual_cell" in c:
                        from catalogue_manual_cells import ManualQuestion
                        proof=ManualQuestion(c,row)
                    elif "quantity_claim" in c:
                        from catalogue_quantity_claims import QuantityQuestion
                        proof=QuantityQuestion(c,row)
                        self.quantity_source=True
                    elif "html_spec" in c:
                        from catalogue_html_specs import HtmlSpecQuestion
                        proof=HtmlSpecQuestion(c,row)
                        self.quantity_source |= row["field"]=="packaging_dimensions"
                    else:
                        from catalogue_source_claims import ClaimQuestion
                        proof=ClaimQuestion(c,row)
                    self.claims[row["id"]]=self.typed[row["id"]]=proof
                    issuer=catalogue.catalogue_records[row["id"]].publisher_id
                    title=norm(row["product_name"])
                    aliases={title}
                    if title.startswith(norm(issuer)+" "):aliases.add(title.split(" ",1)[1])
                    for name in aliases:self.published_names.setdefault(name,set()).add(row["product_id"])
        self.frames=None
        if question_frames:
            from catalogue_question_frames import QuestionFrames
            self.frames=QuestionFrames(self.claims)
        self.property_history={key:PropertyHistory(items,self.readings,catalogue.products[key]["facts"])
                               for key,items in self.registry.by_product.items()}
        self.defined_fields={key:DefinedFields(items,self.readings) for key,items in self.registry.by_product.items()
                             if any(self.readings[c["fact_id"]].definitions for c in items if c["fact_id"] in self.readings)}

    def owner(self,ask,history,ledger,parallel):
        normed=norm(ask)
        if self.claims:
            lead=re.match(r"^(?:(?:另按|按|只问|再问|请问|我问|关于|就)\s*)*",normed).end()
            possible=[(len(name),keys) for name,keys in self.published_names.items() if normed.startswith(name,lead) and
                      re.match(r"\s*(?:的|标准|原厂|官方|随附|标称|规格|产品表|资料|技术表)",normed[lead+len(name):])]
            if possible:
                width=max(size for size,_ in possible)
                selected=set().union(*(keys for size,keys in possible if size==width))
                if len(selected)==1:return next(iter(selected)),ask[lead+width:].lstrip(" 的")
        local=self.catalogue._dialogue_mentions(normed)
        if local:
            if self.claims and len(local)==1 and len(local[0][2])==1:
                a,b,keys=local[0]
                if not _has_extension(normed,a,b) and re.fullmatch(r"(?:另按|按|只问|再问|请问|我问|关于|就|\s)*",normed[:a]):
                    return next(iter(keys)),ask[b:].lstrip(" 的")
            if len(local)==1 and len(local[0][2])==1 and not _has_extension(normed,*local[0][:2]) and not normed[:local[0][0]].strip():
                return next(iter(local[0][2])),ask[local[0][1]:]
            return None,ask
        head=QUESTION_OWNER.match(ORD_REFERENCE.sub("",compact(ask)))
        named=ledger.referent(ask)
        if head and head[1] in parallel.names:named=head[1]
        if named:
            owner=ledger.objects[named].sku
            reference=ledger.reference(ask)
            if reference and reference[0]==named:return owner,reference[1]
            if head and clean(ask).startswith(head[0]):return owner,ask[len(head[0]):]
            if ask.startswith(named):return owner,ask[len(named):].lstrip("的")
            return owner,ask
        if len(ledger.objects)>1 or ledger.report_pending:return None,ask
        keys={sku for t in history for _,_,ids in self.catalogue._dialogue_mentions(norm(t)) for sku in ids}
        if len(keys)!=1:return None,ask
        sku=next(iter(keys))
        property_scope=self.property_history.get(sku)
        if property_scope and ledger.buyer.sku==sku:
            # A withdrawal of a uniquely named property scope has no effect on
            # an independently confirmed product. Preserve it for field proof.
            history=[t for t in history if not (WITHDRAW.search(t) and len(property_scope.labels(t))==1
                     and not self.catalogue._dialogue_mentions(norm(t)) and not re.search(r"型号|货号|铭牌|选择|选定|选的",t))]
        for t in history:
            if self.catalogue._dialogue_mentions(norm(t)):
                if any(r.search(t) for r in (MODEL_OWNER,MODEL_GUESS,MODEL_HYPOTHESIS,UNCERTAIN,WITHDRAW,UNCONFIRMED_SELECTION)):
                    return None,ask
            elif WITHDRAW.search(t) or UNCONFIRMED_SELECTION.search(t):return None,ask
        states=[*ledger.objects.values(),ledger.buyer]
        if any(s!=UNKNOWN and s.sku!=sku for s in states):return None,ask
        previous=[dict(role="user",content=t) for t in history]
        agreed,conflict=self.catalogue.dialogue_product(normed,previous)
        if conflict and self.typed:
            # A confirmed, published identifier in a named component's model
            # slot is not a declaration about the parent SKU. Suppress only
            # that value for owner resolution; field proof keeps the full text.
            component_rows=[(self.typed[c["fact_id"]],str(self.catalogue.docs[c["fact_id"]]["value"])) for c in
                            self.registry.by_product.get(sku,()) if c["fact_id"] in self.typed
                            and getattr(self.typed[c["fact_id"]],"kind",None)=="component_model"]
            inputs=[]
            for t in history:
                projected=[]
                for clause in re.split(r"([，,。；;])",t):
                    declarative=re.sub(r"^(?:我(?:们)?|已经|已|刚|确认|核实|核对|确定|\s)+","",clause)
                    for proposition,value in component_rows:
                        if proposition.matches(declarative) and declarative.strip().casefold().endswith(value.casefold()):
                            clause=re.sub(re.escape(value)+r"\s*$","",clause,flags=re.I);break
                    projected.append(clause)
                inputs.append(dict(role="user",content="".join(projected)))
            agreed,conflict=self.catalogue.dialogue_product(normed,inputs)
        if conflict and ledger.buyer.sku==sku:
            # The legacy model-ID detector also sees named accessories. Remove
            # only attested accessory identifiers from its identity-only view.
            # Field and condition proof below still consumes the original text.
            codes={t for c in self.registry.by_product.get(sku,()) if c["fact_id"] in self.readings
                   for m in c["reading"]["members"] for t in m["aliases"]
                   if re.fullmatch(r"[a-z0-9][a-z0-9._-]*",canonical(t)) and any(ch.isdigit() for ch in t)}
            if codes:
                member_code=re.compile(r"(?<![a-z0-9])(?:"+"|".join(re.escape(t) for t in sorted(codes,key=len,reverse=True))+r")(?![a-z0-9-])",re.I)
                related=lambda t:member_code.sub("",t) if re.search(r"装|含|包括|带|算|计|拆|与|和|、",t) else t
                inputs=[dict(role="user",content=related(t)) for t in history]
                agreed,conflict=self.catalogue.dialogue_product(related(normed),inputs)
        if conflict:return None,ask
        state=Identity()
        for t in history:
            hits=self.catalogue._dialogue_mentions(norm(t))
            if any(_has_extension(norm(t),a,b) or ids!={sku} for a,b,ids in hits):return None,ask
            if any(re.search(r"(?:兼容|适配|用于|配套设备|配件|换上|装上|另配|另购)\s*$",norm(t)[:a]) for a,_,_ in hits):
                return None,ask
            state=self.plan.bind(state,t)
        return (sku if agreed==sku or state.product==sku or any(s.sku==sku for s in states) else None),ask

    def prove(self,sku,focus,context,scope_unknown,*,original=None,suggestions=None,predicate="",previous_claim=None,
              frame_history=None,inherited_proof=None,current_premises=(),certified_scope=False,original_witness=None):
        if not sku or physical(focus) or PRIVATE_SOURCE.search(focus) or scope_unknown:return
        props=self.registry.by_product.get(sku,())
        if not props or len(props)>64:return
        raw=original if original is not None else focus
        if self.ranker and original_witness is None:
            rows=[self.catalogue.docs[c["fact_id"]] for c in props]
            nominated={"PUBLIC/"+k for k in self.ranker.rank(raw,rows)[:8]}
        else:
            nominated=set(self.plan.candidates(sku,raw," ".join(context)))
        if suggestions:
            nominated.update(suggestions)
            props=sorted(props,key=lambda c:"PUBLIC/"+c["fact_id"] not in suggestions)
        valid=[];limited=set();typed_refs=set();matched_frames={}
        for c in props:
            ident=c["fact_id"]; prop=self.properties.get(ident)
            reading=self.readings.get(ident)
            proposition=self.typed.get(ident)
            if (not prop and not reading and not proposition) or ident in self.catalogue.scope_proofs or ident in self.catalogue.applicability:continue
            row=self.catalogue.docs[ident];record=self.catalogue.catalogue_records[ident]
            if record.issuer!="manufacturer" or (seal(row),record,seal(c))!=self.registry.sealed[ident]:continue
            if original_witness is not None:
                if (ident not in self.claims or not original_witness.closed_claim(self.claims[ident]) or not original_witness.permits(self.catalogue,c)
                        or original_witness.boolean_question and not original_witness.matches(self.claims[ident])):
                    continue
            if ident in self.claims:
                claim=self.claims[ident]
                matches=claim.matches(focus,predicate,previous_claim)
                if certified_scope and not matches and hasattr(claim,"customer_matches"):
                    matches=claim.customer_matches(focus,predicate)
                if not matches and original_witness is not None:
                    matches=original_witness.matches(claim)
                if not matches and inherited_proof is not None and hasattr(claim,"continues"):
                    matches=claim.continues(focus,predicate,inherited_proof)
                if not matches and self.frames and not predicate and original_witness is None:
                    matches=self.frames.matches(claim,focus,context,previous_claim,owner_history=frame_history)
                    if matches:
                        matched_frames[ident]=matches
                source_context=(*context,*(frame_history or ())) if {"source_measure","source_table"} & c.keys() else context
                if not matches:continue
                if "source_table" in c:
                    if not claim.allowed_ask(focus,source_context,record,raw,current_premises,predicate):continue
                elif not claim.allowed(focus,source_context,record):continue
                if not all(r.permits(self.catalogue,row) for t in [*context,focus] for r in requirements(t,self.catalogue)):continue
                ev=self.catalogue.evidence("PUBLIC/"+ident,self.catalogue.version)
                if ev and ev.get("source_section")==row["source_section"] and ev.get("source_record",{}).get("source_sha256")==c["source_sha256"]:
                    valid.append(row);typed_refs.add("PUBLIC/"+ident)
                continue
            subjects={p.subject for fact,p in self.properties.items() if self.catalogue.docs[fact]["product_id"]==sku and p.subject}
            targeted=[]
            blocked=False
            prior=self.defined_fields[sku].context_for(c,reading,focus,context) if reading and reading.definitions else context
            source_at=max((i for i,t in enumerate(prior) if self.coverage and publication_selection(t)
                           and ORIGINAL_COMMAND.search(t) and not physical(t)),default=-1)
            for ti,t in enumerate(prior):
                parts={s for s in subjects if s in t}
                local_property=self.property_history[sku].labels(t)=={c["relation"]}
                # A raw label prefix may describe configuration ("without the
                # base") rather than an adjacent grammatical subject. Preserve
                # a clause already independently owned by this exact property.
                if parts and prop and prop.subject not in parts and not (reading and (
                        local_property or reading.subject.search(clean(t)))):continue
                if PRIVATE_SOURCE.search(t) and ACTIVE_SCOPE.search(t):blocked=True;break
                if physical(t) or BACKGROUND_ACTUAL.search(t):
                    if self.coverage and ti<source_at and not ACTIVE_SCOPE.search(t):continue
                    if ACTIVE_SCOPE.search(t) or not ASK_SOURCE.search(focus):blocked=True;break
                    continue
                targeted.append(t)
            if blocked:continue
            text="。".join([*targeted,focus])
            remaining=c if not reading else dict(c,conditions={k:v for k,v in c["conditions"].items() if k not in reading.covered})
            conditions=condition_check(remaining,row,record,text)
            if conditions is None:continue
            # Only independently attested, wholly published definitions may use
            # a catalogue type. Dynamic axes still require the original verifier.
            published=(not c["conditions"] or reading and reading.covered==set(c["conditions"]) and
                       len(reading.definitions)==len(reading.members) and
                       all(m["state"] in {"original","published"} for m in reading.members))
            typed_match=bool(proposition and published and proposition.matches(focus,predicate) and
                not any(TYPED_FORBIDDEN.search(t) or physical(t) for t in [*targeted,focus]) and
                (TYPED_SOURCE.search("。".join([*targeted,focus])) or
                 any(typed_text(row["product_name"]) in typed_text(t) for t in targeted)) and
                all(DefinedFields.edition_supported(t,record) and CatalogueConstraints.from_request(norm(t)).permits(row,None,record)
                    for t in [*targeted,focus]))
            group=[other for other in props if other["fact_id"] in self.properties
                   and self.properties[other["fact_id"]]==prop and other["fact_id"]!=ident]
            implicit_axes={"component","axis","configuration","measurement_basis","market","gender","published_release"}
            if not reading and any(c["conditions"].get(k)!=other["conditions"].get(k)
                   for other in group for k in set(other["conditions"])|set(c["conditions"])
                   if k not in c["conditions"] or k in implicit_axes):
                continue
            if typed_match:
                typed_refs.add("PUBLIC/"+ident)
            elif reading:
                # A unit alone cannot choose among length, height, width and depth
                # (and cannot select a second field with the same dimension).
                unit=UNIT_BY_NAME.get(canonical(row["unit"]))
                dim=UNITS[unit][0] if unit else None
                peers=[other for other in props if (u:=UNIT_BY_NAME.get(canonical(other["unit"]))) and UNITS[u][0]==dim]
                if reading.subject.search(clean(focus)):
                    peers=[p for p in peers if p["fact_id"] not in self.readings or self.readings[p["fact_id"]].subject.search(clean(focus))]
                unique_relation=len({RELATION.get(o["relation"],o["relation"]) for o in peers})==1
                if reading.definitions:
                    if not self.defined_fields[sku].ground(c,reading,row,focus,targeted):
                        verdict=self.coverage and categorical_witness(c,reading,focus,targeted,predicate)
                        if not verdict:continue
                        if verdict=="membership_only":limited.add(ident)
                    if not all(DefinedFields.edition_supported(t,record) for t in [*targeted,focus]):continue
                    if not all(CatalogueConstraints.from_request(norm(t)).permits(row,None,record) for t in targeted):continue
                elif not reading.matches(focus,targeted,row["unit"],unique_relation):continue
            elif prop:
                rivals=[p for ident,p in self.properties.items() if self.catalogue.docs[ident]["product_id"]==sku and p.operation==prop.operation]
                implicit=prop.whole and all(p.subject==prop.subject for p in rivals)
                if not prop.witnesses(focus,row["unit"],conditions,implicit=implicit):continue
            else:continue
            if not all(r.permits(self.catalogue,row) for t in [*targeted,focus] for r in requirements(t,self.catalogue)):continue
            if not CatalogueConstraints.from_request(norm(focus)).permits(row,None,record):continue
            ev=self.catalogue.evidence("PUBLIC/"+ident,self.catalogue.version)
            if ev and ev.get("source_section")==row["source_section"] and ev.get("source_record",{}).get("source_sha256")==c["source_sha256"]:
                valid.append(row)
        if len(valid)==1 and "PUBLIC/"+valid[0]["id"] in nominated|typed_refs:
            row=valid[0]
            result=self.catalogue._render_fields(sku,{row["field"]:[row]})
            if row["id"] in self.claims:self.claims[row["id"]].decorate(result)
            if row["id"] in matched_frames:
                result["facts"]["public_question_frame"]=matched_frames[row["id"]]
                if matched_frames[row["id"]]=="listed_item_identifier":
                    result["text"]+=" 此标识来自厂商列出的随附配件名称。"
            if row["id"] in limited:
                result["text"]+=" 该条资料只核实了这件配件随附。你问到的附加条件仍缺少资料。"
                result["facts"]["public_evidence_scope"]={"supported":"package_membership","unverified":"item_qualifier"}
            return result

    def answer(self,commerce,route,payload,reply,*,prior=None):
        from catalogue_document_integrity import final_document_check
        resolved=self._catalogue_answer(commerce,route,payload,reply,prior=prior)
        if getattr(self,"native_study",None):
            resolved=self.native_study.check_returned(commerce,route,resolved)
        if getattr(self,"final_scope",None):
            resolved=self.final_scope.apply(self,commerce,route,payload,resolved)
        return final_document_check(self,commerce,route,payload,resolved)

    def _catalogue_answer(self,commerce,route,payload,reply,*,prior=None):
        admitted=admitted_public_turns(self.catalogue,route,payload)
        if not admitted:return reply
        turns,_=admitted;messages=payload.get("messages",payload.get("history",()))
        if (any(SECRET.search(t) for t in turns) or any(m["role"]!="user" and any(rx.search(m["content"])
                for rx in (PRIVATE,ORDER_REFERENCE,SECRET)) for m in messages)):return reply
        old=reply.get("parts") or [reply]
        if any(p.get("topic") not in PUBLIC_TOPICS for p in old):return reply
        original_refs=[r for p in old for r in p.get("citations",[])]
        merchant_fallback=any(not r["id"].startswith("PUBLIC/") for r in original_refs)
        if merchant_fallback:
            if (not self.frames or not any(ASK_SOURCE.search(t) for t in turns)
                    or not all(r.get("version")=="catalog" and r["id"] in commerce.public_shop.products
                               for r in original_refs)):
                return reply
            if any(commerce.public_shop._product_mentions(norm(t)) for t in turns):return reply
            old=[]
        audited_refs={ref["id"] for p in old for ref in p.get("citations",[])
                      if (rd:=self.readings.get(ref["id"].removeprefix("PUBLIC/"))) and rd.definitions}
        raw=turns[-1]
        project_pairs=self.frames is not None
        layout=positions(turns, combine_axes=self.quantity_source, project_pairs=project_pairs) if self.coverage else None
        if self.coverage:
            existing={r["id"].removeprefix("PUBLIC/") for p in old for r in p.get("citations",[])}
            if not layout or (len(old)>len(layout) and existing
                              and not (project_pairs and existing <= self.claims.keys())):return reply
            spans=[part.target for part in layout];asks=[raw[a:b] for a,b in spans]
            leading=[]
        else:
            blocks=[m[0].strip() for m in SENTENCE.finditer(raw) if m[0].strip()]
            asks=[s for s in blocks if s.endswith(("?","？"))]
            if not 1<=len(asks)<=8 or blocks[blocks.index(asks[0]):]!=asks:return reply
            leading=blocks[:blocks.index(asks[0])]
            spans=[(m.start()+len(m[0])-len(m[0].lstrip()),m.end()-len(m[0])+len(m[0].rstrip()))
                   for m in SENTENCE.finditer(raw) if m[0].strip().endswith(("?","？"))]
        previous=[s[0].strip() for turn in turns[:-1] for s in SENTENCE.finditer(turn) if not s[0].strip().endswith(("?","？"))]
        parts=[];improved=bool(self.coverage or audited_refs and len(asks)!=len(old))
        cache={};proven={};all_public_owners=True
        for i,ask in enumerate(asks):
            local=tuple(raw[a:b] for a,b in layout[i].premises) if layout else tuple(leading)
            if local not in cache:
                history=[*previous,*local];ledger=ScopedRegister(self.catalogue)
                anchors=QuestionOwners(self.catalogue,turns,require_assignment=False)
                for label in anchors.names:ledger.remember(label,UNKNOWN)
                withdrawals=Withdrawal(self.catalogue,typed=bool(self.typed));epochs={};previous_skus={}
                for offset,sentence in enumerate(history):
                    before=ledger.objects.copy();withdrawals.observe(sentence,ledger);ledger.read(sentence);anchors.observe(sentence,ledger,before)
                    for key,binding in ledger.objects.items():
                        if binding.sku and previous_skus.get(key) not in (None,binding.sku):epochs[key]=offset+1
                        if binding.sku:previous_skus[key]=binding.sku
                cache[local]=(history,ledger,anchors,withdrawals,epochs)
            history,ledger,anchors,withdrawals,epochs=cache[local]
            predicate=raw[slice(*layout[i].predicate)] if layout and layout[i].predicate!=layout[i].target else ""
            lookup=spans[i]
            if self.replay is not None and layout:
                lookup=navigation(raw,layout[i],self.replay.intervals(turns))
            suggestions=self.replay.lookup(turns,*lookup) if self.replay is not None else None
            original=old[i] if len(asks)==len(old) else None
            if self.table_versions and not physical(ask) and not PRIVATE_SOURCE.search(ask):
                from catalogue_source_table import current_edition
                pending,retired=current_edition(history,ask,self.table_versions)
                if retired:history=[t for i,t in enumerate(history) if i not in retired]
            else:pending=set()
            sku,focus=self.owner(ask,history,ledger,anchors)
            if (not sku and getattr(self,"family_bindings",None) and not ledger.report_pending
                    and not ledger.objects and not anchors.names):
                sku=self.family_bindings.resolve([*turns[:-1],*local],ask)
            if pending and (sku in pending or
                    (not sku and not anchors.names and len(pending)==1 and
                     all(ids<=pending for _,_,ids in self.catalogue._dialogue_mentions(norm(ask))))):
                parts.append(self.catalogue._reply("clarify","请核对铭牌上的完整型号和硬件版本。",missing=["product_id","hardware_revision"]))
                improved=True
                continue
            if (not sku and history and (not ledger.objects or len(history)==1) and not ledger.report_pending
                    and not self.catalogue._dialogue_mentions(norm(ask))):
                # Only the latest complete, unambiguous buyer selection may
                # recover a table owner from a contrast with one other product.
                candidates={i for _,_,ids in self.catalogue._dialogue_mentions(norm(history[-1])) for i in ids}
                confirmed={i for i in candidates for c in self.registry.by_product.get(i,()) if "source_table" in c and
                           (claim:=self.claims.get(c["fact_id"])) and claim.single_choice(history[-1]) and claim.matches(ask,predicate)}
                if len(confirmed)==1:sku=confirmed.pop()
            if not sku and self.frames and not ledger.report_pending and not ledger.objects:
                projected=self.frames.owner_history(history)
                if projected!=history:
                    candidate,_=self.owner("",projected,ledger,anchors)
                    if candidate and any(self.frames.matches(self.claims[c["fact_id"]],ask,history,None)
                            for c in self.registry.by_product.get(candidate,()) if c["fact_id"] in self.claims):
                        sku=candidate
            if not sku and self.typed and not ledger.report_pending and len(ledger.objects)<=1:
                # A complete source-bound operand or compared identifier can
                # itself look like a second SKU. Independently establish the
                # owner from the buyer's earlier statements, then require a
                # complete typed question in the untouched experimental proof.
                prior_sku,_=self.owner("",history,ledger,anchors)
                if prior_sku and not any(TYPED_FORBIDDEN.search(t) for t in history) and any(
                        self.typed[c["fact_id"]].matches(ask,predicate) for c in self.registry.by_product.get(prior_sku,())
                        if c["fact_id"] in self.typed):
                    sku=prior_sku
            changed,restored=withdrawals.for_question(ask,ledger)
            if changed:
                sku=restored
            all_public_owners&=bool(sku and sku in self.registry.by_product)
            label=ledger.referent(ask)
            context=[];unknown=False;unowned=[]
            recovered=withdrawals.restored_by.get(label or "@buyer") if self.typed and changed and restored else None
            for s in ([recovered] if recovered else [] if changed else history[epochs.get(label,0):]):
                for clause in re.split(r"[,，]",s):
                    named=ledger.local_label(clause)
                    ids={key for _,_,keys in self.catalogue._dialogue_mentions(norm(clause)) for key in keys}
                    if (label and named and label!=named) or (ids and sku not in ids):continue
                    if len(ledger.objects)>1 and not named and not ids and (requirements(clause,self.catalogue) or physical(clause)):
                        if not re.search(r"统一|均|都|全部",clause):unowned.append(clause)
                    if len(ledger.objects)>1 and not named and not re.search(r"统一|均|都|全部",clause):
                        # A shared SKU cannot transfer a particular object's
                        # assembly or handling premise to its neighbour.
                        if not ids or not label or sum(obj.sku==sku for obj in ledger.objects.values())>1:continue
                    context.append(clause)
            if sku in self.property_history:
                context,blocked=self.property_history[sku].select(focus,context,label)
                unknown = blocked or bool(self.property_history[sku].select(focus,unowned,label)[0])
            else:unknown=bool(unowned)
            if predicate and (physical(raw[slice(*layout[i].host)]) or PRIVATE_SOURCE.search(raw[slice(*layout[i].host)])):
                unknown=True
            native=getattr(self,"native_study",None)
            if native and sku in native.by_product:
                safe=not (unknown or changed or ledger.report_pending or predicate or len(ledger.objects)>1)
                addition=native.answer(sku,turns,layout,i) if safe else None
                parts.append(addition or self.catalogue._reply("uncovered","当前资料还不能核实这个条件下的数值。",sku))
                improved=True
                continue
            if original and original.get("citations"):
                requested="。".join([*context,focus])
                scoped_keys={"fitting","fill_limit","includes","excludes","included_component","excluded_component","mounting","catalogue_edition"}
                denied=bool(predicate and unknown)
                for ref in original["citations"]:
                    ident=ref["id"].removeprefix("PUBLIC/")
                    if changed and (not sku or self.catalogue.docs.get(ident,{}).get("product_id")!=sku):
                        denied=True;break
                    if ident in self.typed:
                        denied=True;break
                    if ident not in self.properties and ident not in self.readings:continue
                    row=self.catalogue.docs[ident]
                    contract=next((c for c in self.registry.by_product[row["product_id"]] if c["fact_id"]==ident),None)
                    reading=self.readings.get(ident)
                    if reading:
                        if reading.definitions:
                            # Re-establish the complete row with the same raw
                            # proof as a new answer, even on a legacy hit.
                            denied=True;break
                        remaining=dict(contract,conditions={k:v for k,v in contract["conditions"].items() if k not in reading.covered})
                        if (sku!=row["product_id"] or unknown or physical(focus) or reading.scope(focus,context) is None
                                or condition_check(remaining,row,self.catalogue.catalogue_records[ident],requested) is None):
                            denied=True;break
                    if contract and not reading and scoped_keys.intersection(contract["conditions"]) and (
                            sku!=row["product_id"] or unknown or
                            condition_check(contract,row,self.catalogue.catalogue_records[ident],requested) is None):
                        denied=True;break
                if not denied:
                    parts.append(original);continue
                original=None
                improved=True
            previous_claim=None
            if self.claims and parts and len(refs:=parts[-1].get("citations",[]))==1 and (seen:=self.claims.get(refs[0]["id"][7:])):
                if layout[i].premises==layout[i-1].premises:
                    previous_claim=(seen.row["product_id"],seen.entity)
            inherited=None
            prior_proof=proven.get(i-1)
            if (project_pairs and prior_proof and prior_proof.row["product_id"]==sku and not changed
                    and layout[i].premises==layout[i-1].premises):
                inherited=prior_proof
            answer=self.prove(sku,focus,context,unknown,original=ask,suggestions=suggestions,predicate=predicate,
                              previous_claim=previous_claim,frame_history=history,inherited_proof=inherited,current_premises=local)
            if (not answer and self.scope_certificates and layout and not changed and not ledger.report_pending
                    and len(ledger.objects)<=1 and not predicate and not (original and original.get("citations"))):
                answer=self.scope_certificates.proof(self,turns,layout,i,sku)
                if not answer:
                    answer=self.original_witnesses.proof(self,turns,layout,i,sku)
                if not answer and not unknown and getattr(self,"reviewed_request",None):
                    answer=self.reviewed_request.answer(self,sku,turns,layout,i)
            if answer:
                improved=True
                refs=answer.get("citations",[])
                if len(refs)==1 and (claim:=self.claims.get(refs[0]["id"].removeprefix("PUBLIC/"))):
                    proven[i]=claim
            if not answer:
                if (project_pairs and sku in self.registry.by_product and not unknown
                        and not (physical(focus) or PRIVATE_SOURCE.search(focus)) and original
                        and original.get("action")=="clarify" and set(original.get("missing",[]))=={"product_id"}):
                    # The known catalogue owner satisfies an upstream
                    # product-identification prompt, even without a matching field.
                    original=None
                answer=original or (self.catalogue._reply("uncovered","缺少能核实该项的资料。",sku) if sku else
                                    self.catalogue._reply("clarify","请确认这项所指的商品型号。",missing=["product_id"]))
            parts.append(answer)
        if not improved or merchant_fallback and not all_public_owners:return reply
        # A shape-changing upstream gate can drop a valid sibling. Restore its
        # exact rendering only after the new atomic proof independently agrees.
        prior_parts=(prior or {}).get("parts",[])
        if self.coverage and len(prior_parts)==len(parts) and len(prior_parts)>len(old):
            for i,(earlier,current) in enumerate(zip(prior_parts,parts)):
                if (earlier.get("topic") in PUBLIC_TOPICS and current.get("citations") and
                        earlier.get("citations")==current["citations"] and earlier.get("facts")==current.get("facts")):
                    parts[i]=earlier
        if len(asks)!=len(old):
            assigned=set()
            for previous in old:
                refs=previous.get("citations")
                if not refs:continue
                matches=[i for i,p in enumerate(parts) if p.get("citations")==refs
                         and p.get("facts",{}).get("public_product_id")==previous.get("facts",{}).get("public_product_id")
                         and p.get("facts",{}).get("public_fields")==previous.get("facts",{}).get("public_fields")]
                if len(matches)!=1 or matches[0] in assigned:
                    # A previously merged row cannot restore a definition
                    # reference that failed independent subquestion proof.
                    if (all(r["id"] in audited_refs for r in refs) if self.coverage else bool(audited_refs)):continue
                    if project_pairs and all(r["id"].removeprefix("PUBLIC/") in self.claims for r in refs):continue
                    return reply
                assigned.add(matches[0]);parts[matches[0]]=previous
        result=commerce._public_catalogue_response(dict(facts={},parts=parts))
        if route == "/api/commerce/knowledge":
            decision = "multi_scope" if len(parts) > 1 else "public_specification"
            if len(parts) == 1:
                part = parts[0]
                clarification = part.get("decision")
                if (part.get("topic") == "specification" and part.get("action") == "clarify"
                        and clarification in {"clarify_product", "clarify_variant", "clarify_value"}):
                    decision = clarification
            result.update(decision=decision, strategy="rules")
        if self.coverage:
            result["public_question_plan"]=packet(turns, combine_axes=self.quantity_source, project_pairs=project_pairs)
        return result
