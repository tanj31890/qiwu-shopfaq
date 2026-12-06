"""Explicit buyer confirmation of a versioned, public, documented measurement."""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import secrets
from threading import Lock
from time import monotonic

from catalogue_candidate_plan import PHYSICAL, SECRET, PublicCandidatePlan
from catalogue_contents import asks_actual_contents
from catalogue_context import ACTUAL, Requirement, requirements
from catalogue_field_contracts import seal
from catalogue_objects import SELECT_DECLARATION, SENTENCE
from catalogue_reading import CatalogueConstraints
from catalogue_scoped_objects import Register
from inquiry_parts import MODEL_HYPOTHESIS, MODEL_GUESS, UNCONFIRMED_SELECTION
from product_guidance import norm
from public_catalog import ReviewedChoice, _has_extension
from public_scope_shadow import ORDER_REFERENCE, PRIVATE, admitted_public_turns
from semantic_measurement import AXES, DURATION, MEASURES, NUMBERS, PER_MINUTE, PROPERTY_TAGS, RATE_UNITS, TERMS, TOKENS, UNIT_BY_NAME, canonical


PREFIX = "确认公开资料选项"
HANDLE = re.compile(re.escape(PREFIX) + r"〔([A-Za-z0-9_-]{32})〕")
PRIVATE_SOURCE = re.compile(r"内部|售后|台账|验收|私有|私下|实拍|实测|实际|改装|换装|另装|加装|现场|到货|签收")
NEGATION = re.compile(r"并非|不是|不用|不要|排除|未经|不确定|不能确定|待确认|还没|未确认")
NUM_UNIT = re.compile(r"(?<![a-z\d])\d+(?:\.\d+)?\s*(?:℃|°c|°f|伏|v|hz|公斤|千克|英寸|毫米|厘米|bar|psi|%)(?![a-z])",re.I)
ALLOWED_TOPICS = {"public_specification","specification","specs","general","unknown","product"}
ALT_PREFIX = re.compile(r"(?:(?:我|我们|我的|手上|这台|这件|这款|这只|这个|的|候选|目标|商品|型号|货号|"
                        r"只知道|看中|看的是|考虑|记得|可能|不确定|尚未确认|还没确定|不是很确定|是|为|在))*")
ALT_STATUS = re.compile(r"(?:(?:我|具体|商品|型号|还|暂时|尚|还没|没|没有|未|不能|不|确定|确认|定下|选定|核实|待定|二选一|两个型号))*")


def digest(turns):
    return sha256(json.dumps(turns,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


class LocalChoiceRanker:
    """Frozen CPU cross-encoder. Outputs can reorder offers but cannot resolve them."""
    def __init__(self,folder):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        import torch
        directory=Path(folder).resolve(strict=True)
        self.tokenizer=AutoTokenizer.from_pretrained(directory,local_files_only=True)
        self.model=AutoModelForSequenceClassification.from_pretrained(directory,local_files_only=True).cpu().eval()
        torch.set_num_threads(min(torch.get_num_threads(),6))
        self.torch=torch
        self.lock=Lock()

    def rank(self,raw,rows):
        descriptions=[row["label"]+"。适用口径　"+row.get("qualifier","") for row in rows]
        scores=[]
        with self.lock,self.torch.inference_mode():
            for start in range(0,len(descriptions),8):
                batch=descriptions[start:start+8]
                data=self.tokenizer([raw]*len(batch),batch,padding=True,truncation=True,max_length=128,return_tensors="pt")
                scores.extend(self.model(**data).logits.flatten().tolist())
        if len(scores)!=len(rows) or not all(math.isfinite(x) for x in scores):
            return []
        return [r["id"] for v,r in sorted(zip(scores,rows),key=lambda it:(-it[0],it[1]["id"]))]


@dataclass(frozen=True)
class Offered:
    choice: ReviewedChoice
    ref: str
    version: str
    route: str
    conversation: str
    start: int
    end: int
    group: str
    expires: float


class PublicFieldChoices:
    def __init__(self,catalogue,ttl=300,ranker=None):
        self.catalogue=catalogue
        self.registry=catalogue.semantic_contracts
        if self.registry is None or not 1 <= ttl <= 900:
            raise ValueError("Field choices require reviewed source contracts and 1–900 seconds of validity")
        self.planner=PublicCandidatePlan(catalogue)
        self.ttl=ttl
        self.ranker=ranker
        self.offers=OrderedDict()
        self.lock=Lock()

    def valid_source(self,contract,choice):
        identifier=contract["fact_id"]
        row=self.catalogue.docs[identifier]
        record=self.catalogue.catalogue_records[identifier]
        if ((seal(row),record,seal(contract))!=self.registry.sealed[identifier] or record.issuer!="manufacturer"
                or row["product_id"]!=choice.product_id or row["field"]!=choice.field
                or identifier in self.catalogue.applicability or identifier in self.catalogue.scope_proofs):
            return False
        raw=canonical(choice.query)
        tags={TERMS[m[0]] for m in TOKENS.finditer(raw)}
        units={t[5:] for t in tags if t.startswith("unit:")}
        units.update(RATE_UNITS[m[1]] for m in PER_MINUTE.finditer(raw))
        measure=MEASURES.get(contract["relation"])
        if measure and (tags & PROPERTY_TAGS) - measure[2]:
            return False
        if units and units!={UNIT_BY_NAME.get(canonical(row["unit"]))}:
            return False
        for text in (choice.query,*choice.source_context.split("\n")):
            normalized=canonical(text)
            if PRIVATE_SOURCE.search(text) or NEGATION.search(text) or PHYSICAL.search(text) or asks_actual_contents(text):
                return False
            typed=CatalogueConstraints.from_request(norm(text))
            if typed.edition or not typed.permits(row,None,record) or not Requirement(norm(text),"document").permits(self.catalogue,row):
                return False
            if not all(r.permits(self.catalogue,row) for r in requirements(text,self.catalogue)):
                return False
            for match in DURATION.finditer(normalized):
                hours=str(NUMBERS.get(match[1],match[1]))
                if contract["conditions"].get("duration_h")!=hours:
                    return False
            for (axis,val),words in AXES.items():
                if any(canonical(word) in normalized for word in words.split()):
                    # Affirmed selectors can veto incompatible documented rows. A
                    # missing axis is also insufficient to satisfy this choice.
                    if axis=="load" and val=="loaded" and ("无负载" in normalized):
                        continue
                    if contract["conditions"].get(axis)!=val:
                        return False
            document=canonical(" ".join([row["label"],row["source_section"],row.get("qualifier","")])).replace(" ","")
            if any(canonical(m[0]).replace(" ","") not in document for m in NUM_UNIT.finditer(normalized)):
                return False
        ev=self.catalogue.evidence("PUBLIC/"+identifier,self.catalogue.version)
        return bool(ev and ev.get("source_section")==contract["source_section"]
                    and ev.get("source_record",{}).get("source_sha256")==record.source_sha256)

    def resolve(self,commerce,route,turns):
        def notice():
            return self.reply(commerce,route,self.catalogue._reply("clarify","该资料选项已失效，请重新发送原问题并选择当前资料。",missing=["field"]))
        m=HANDLE.fullmatch(turns[-1].strip())
        if not m:
            return notice()
        prior=list(turns[:-1])
        used=[]
        while prior and (earlier:=HANDLE.fullmatch(prior[-1].strip())):
            used.append(earlier[1]);prior.pop()
        with self.lock:
            offer=self.offers.get(m[1])
            completed=[self.offers.get(token) for token in used]
        if (offer is None or offer.route!=route or offer.version!=self.catalogue.version or offer.expires<=monotonic()
                or offer.conversation!=digest(prior) or any(r is None or r.group!=offer.group for r in completed)):
            return notice()
        if any(r.start==offer.start and r.end==offer.end for r in completed):
            return notice()
        if not prior or prior[-1][offer.start:offer.end]!=offer.choice.query:
            return notice()
        key=offer.choice.product_id
        contract=next((c for c in self.registry.by_product[key] if c["fact_id"]==offer.ref),None)
        if not contract or not self.valid_source(contract,offer.choice):
            return notice()
        row=self.catalogue.docs[offer.ref]
        part=self.catalogue._render_fields(key,{row["field"]:[row]})
        result=self.reply(commerce,route,part)
        done={(r.start,r.end) for r in [offer,*completed]}
        with self.lock:
            result["next_actions"].extend(self.action(k,r) for k,r in self.offers.items()
                                         if r.group==offer.group and (r.start,r.end) not in done and r.expires>monotonic())
        return result

    @staticmethod
    def reply(commerce,route,part):
        result=commerce._public_catalogue_response(part)
        if route=="/api/commerce/knowledge":
            result.update(decision="public_specification" if part["action"]=="answer" else "clarify_field",strategy="rules")
        return result

    def action(self,token,offer):
        row=self.catalogue.docs[offer.ref]
        contract=next(c for c in self.registry.by_product[offer.choice.product_id] if c["fact_id"]==offer.ref)
        conditions=contract["conditions"]
        scope="、".join(k+"="+v for k,v in conditions.items())
        record=self.catalogue.catalogue_records[offer.ref]
        locator=" / ".join(str(v) for v in (record.document_id,record.region,record.revision,row["source_section"]) if v)
        label=f"「{offer.choice.query}」 {row['product_name']} · {row['label']}（原厂 {locator}）"
        if scope:
            label+=" · "+scope
        return dict(kind="reply",label=label,text=PREFIX+"〔"+token+"〕",catalogue_choice=dict(
            product_id=offer.choice.product_id,field=row["field"],ref="PUBLIC/"+offer.ref,start=offer.start,end=offer.end,
            version=offer.version,source_record=record.document_id,source_section=row["source_section"],conditions=dict(conditions)))

    def alternatives(self, history, slots, asks, final, original):
        """Only an explicit disjunction about one subject may prompt a SKU selection."""
        if len(slots)!=1 or len(asks)!=1 or original.get("citations"):
            return []
        keys=None
        scope=[]
        for h in history:
            for phrase in re.split(r"[,，;；。]",norm(h)):
                phrase=phrase.strip()
                if not phrase:continue
                hits=self.catalogue._dialogue_mentions(phrase)
                if not hits:
                    if not ALT_STATUS.fullmatch(phrase):scope.append(phrase)
                    continue
                if keys or len(hits)!=2 or any(len(ids)!=1 or _has_extension(phrase,a,b) for a,b,ids in hits):
                    return []
                (a,b,one),(c,d,two)=hits
                if (not ALT_PREFIX.fullmatch(phrase[:a].strip()) or not ALT_STATUS.fullmatch(phrase[d:].strip())
                        or phrase[b:c].strip() not in {"或","或者","还是","/"}):
                    return []
                keys=one|two
        if not keys or len(keys)!=2 or len({self.catalogue.products[k]["family"] for k in keys})!=1:
            return []
        slot=slots[0]
        raw=final[slot["start"]:slot["end"]]
        if self.catalogue._dialogue_mentions(raw) or not any(TERMS[m[0]] in PROPERTY_TAGS for m in TOKENS.finditer(canonical(raw))):
            return []
        scope.append(final[asks[0].start():slot["start"]])
        if final[slot["end"]:asks[0].end()].strip("。？！?! "):return []
        eligible={}
        for key in keys:
            found={}
            for c in self.registry.by_product.get(key,()):
                choice=ReviewedChoice(key,c["field"],raw,final,"\n".join(scope))
                if c["relation"] not in MEASURES or not self.valid_source(c,choice):continue
                signature=(c["subject"],c["relation"],c["unit"],tuple(sorted(c["conditions"].items())))
                found.setdefault(signature,[]).append((slot,c["fact_id"],choice))
            eligible[key]=found
        common=set.intersection(*(set(v) for v in eligible.values()))
        if len(common)!=1:return []
        signature,=common
        if any(len(eligible[k][signature])!=1 for k in keys):return []
        return [eligible[k][signature][0] for k in sorted(keys)]

    def offer(self,commerce,route,payload,original):
        admitted=admitted_public_turns(self.catalogue,route,payload)
        if not admitted:return original
        turns,_=admitted
        messages=payload.get("messages",payload.get("history",()))
        if (any(SECRET.search(t) for t in turns) or any(m["role"]!="user" and any(rx.search(m["content"])
                for rx in (SECRET,PRIVATE,ORDER_REFERENCE)) for m in messages)):
            return original
        if PREFIX in turns[-1]:
            return self.resolve(commerce,route,turns)
        old=original.get("parts") or [original]
        if any(p.get("topic") not in ALLOWED_TOPICS for p in old):
            return original
        planned=self.planner.plan(route,payload)
        if not planned or not planned[1]["parts"]:
            return original
        slots=planned[1]["parts"]
        if len(slots)!=len(old) and any(p.get("citations") for p in old):
            return original
        final=turns[-1]
        boundaries=[m for m in SENTENCE.finditer(final) if m[0].strip()]
        asks=[m for m in boundaries if m[0].strip().endswith(("?","？"))]
        if len(asks)!=len(slots) or any(not (m.start()<=p["start"]<p["end"]<=m.end()) for m,p in zip(asks,slots)):
            return original
        first=asks[0].start()
        if any(m.start()>first and m not in asks for m in boundaries):
            return original
        history=[*turns[:-1],final[:first]]
        active_start=0
        for i,h in enumerate(history):
            t=norm(h).strip("。？！?! ")
            ms=self.catalogue._dialogue_mentions(t)
            if (len(ms)==1 and len(ms[0][2])==1 and SELECT_DECLARATION.fullmatch(t[:ms[0][0]])
                    and not t[ms[0][1]:].strip() and not _has_extension(t,*ms[0][:2])):
                active_start=i
        history=history[active_start:]
        ledger=Register(self.catalogue)
        for h in history:
            for clause in SENTENCE.finditer(h):ledger.read(clause[0])
        if ledger.report_pending or len(ledger.objects)>1:
            return original
        mentions={sku for h in history for _,_,ids in self.catalogue._dialogue_mentions(norm(h)) for sku in ids}
        if len(mentions)>1:
            found=self.alternatives(history,slots,asks,final,original)
            return self.publish(found,route,turns,original)
        if any(rx.search(h) for h in history for rx in (MODEL_GUESS,MODEL_HYPOTHESIS,UNCONFIRMED_SELECTION)):
            return original
        modified=self.catalogue._instance_scopes(history)
        offers=[]
        for i,(slot,ask) in enumerate(zip(slots,asks)):
            old_part=old[i] if len(old)==len(slots) else {}
            if old_part.get("citations") or old_part.get("action")=="answer":continue
            sku=slot["product_id"]
            if not sku or sku not in self.registry.by_product or sku in modified or slot["scope"]=="physical":continue
            if not self.ranker and slot["scope"]!="public":continue
            local=final[slot["start"]:slot["end"]]
            prefix=final[ask.start():slot["start"]]
            suffix=final[slot["end"]:ask.end()].strip("。？！?! ")
            if suffix:continue
            explicit=self.catalogue._dialogue_mentions(norm(local))
            if any(len(ids)!=1 or sku not in ids or _has_extension(norm(local),a,b) for a,b,ids in explicit):continue
            old_owner=old_part.get("facts",{}).get("public_product_id")
            if old_owner and old_owner!=sku:continue
            if not explicit and (mentions!={sku} or not old_owner and ledger.buyer.sku!=sku and
                                 not any(b.sku==sku for b in ledger.objects.values())):continue
            if any(b.sku!=sku for b in ledger.objects.values()) or ledger.buyer.sku not in (None,sku):continue
            contracts=self.registry.by_product[sku]
            if len(contracts)>64:continue
            candidates={}
            for c in contracts:
                choice=ReviewedChoice(sku,c["field"],local,final,"\n".join([*history,prefix]))
                if self.valid_source(c,choice):candidates[c["fact_id"]]=choice
            if not candidates:continue
            if self.ranker:
                ordered=self.ranker.rank(local,[self.catalogue.docs[k] for k in candidates])
            else:
                ordered=[ref.removeprefix("PUBLIC/") for ref in slot["candidate_refs"]]
            for ref in [k for k in ordered if k in candidates][:min(3,6-len(offers))]:
                offers.append((slot,ref,candidates[ref]))
            if len(offers)>=6:break
        return self.publish(offers,route,turns,original)

    def publish(self,offers,route,turns,original):
        if not offers:return original
        group=secrets.token_urlsafe(16)
        stamp=digest(turns)
        now=monotonic()
        actions=[]
        with self.lock:
            while self.offers and (len(self.offers)+len(offers)>1024 or next(iter(self.offers.values())).expires<=now):
                self.offers.popitem(last=False)
            for slot,ref,choice in offers:
                token=secrets.token_urlsafe(24)
                item=Offered(choice,ref,self.catalogue.version,route,stamp,slot["start"],slot["end"],group,now+self.ttl)
                self.offers[token]=item
                actions.append(self.action(token,item))
        return dict(original,next_actions=[*actions,*original.get("next_actions",[])])
