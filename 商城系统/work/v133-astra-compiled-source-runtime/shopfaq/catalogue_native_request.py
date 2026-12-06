"""Research-only bridge from an original request into a pinned open archive."""
from concurrent.futures import Future
from hashlib import sha256
import json
from pathlib import Path
import sys
from queue import Empty, Queue
from threading import Lock, Thread
from time import monotonic

from catalogue_native_grounding import load_terms, raw_scope
from catalogue_reviewed_request import fingerprint
from catalogue_document_integrity import requests, permits

SITE=Path(__file__).resolve().parent
WORK=SITE.parent.parent
ARCHIVE=WORK/"v133-astra-open-archive-check"
LEARNING=WORK/"v133-astra-native-request-profile"
sys.path[:0]=[str(ARCHIVE),str(LEARNING)]
from archive_gate import ArchiveGate, normalize, same
from compile import decode


class NativeArchiveRequest:
    def __init__(self,judge,kind):
        self.kind=kind
        self.judge=judge
        self.archive=ArchiveGate(SITE/"supplemental")
        self.lexemes=load_terms(ARCHIVE/"source-lexemes.json")
        self.by_product={}
        for sku,rows in self.archive.rows.items():
            registered={}
            for record,_ in rows:
                ref=record["ref"];row=judge.catalogue.docs[ref.removeprefix("PUBLIC/")]
                original=judge.catalogue.evidence(ref,judge.catalogue.version)
                if (row["product_id"]!=sku or original["source_record"]["source_sha256"]!=record["document_sha256"]
                        or original["source_section"]!=record["locator"]):
                    raise ValueError("Installed evidence differs from the scoped original")
                registered[ref]=row
            self.by_product[sku]=registered
        self.refs=set().union(*(set(x) for x in self.by_product.values()))
        self.counter={};self.cache={};self.lock=Lock()
        if kind=="reviewed-ceiling":
            input_file=LEARNING/"v1/profile.jsonl"
            if sha256(input_file.read_bytes()).hexdigest()!="e978ef137e089401e9f934a6c536dfaa848e1fed02154a4339ff90a21896b20e":
                raise ValueError("Unrecognized human frame ceiling")
            for row in map(json.loads,input_file.read_bytes().splitlines()):
                if row["dataset"]=="source-conditioned":
                    self.cache[(fingerprint(row["turns"]),tuple(row["focus"]),row["index"])]=decode(
                        row["targets"][0][1],row["turns"],row["focus"],row["index"])
        elif kind in {"learned","frozen-base"}:
            sys.path.insert(0,str(LEARNING/"native_trial"))
            from runtime import load
            self.generator=load(with_adapter=kind=="learned")
            self.jobs=Queue(64)
            Thread(target=self.infer_batches,daemon=True).start()
        elif kind=="source-options":
            from catalogue_condition_options import ConditionOptions
            self.options=ConditionOptions(self)
        elif kind!="archive-only":
            raise ValueError("Unexpected local research mode")

    def note(self,key):
        self.counter[key]=self.counter.get(key,0)+1

    def check_returned(self,commerce,route,reply):
        parts=reply.get("parts") or [reply]
        kept=[]
        for part in parts:
            selected={r["id"] for r in part.get("citations",[]) if r.get("id") in self.refs}
            mark=part.get("facts",{}).get("native_archive",{})
            if selected and selected!={mark.get("source_ref")}:
                kept.append(self.judge.catalogue._reply("uncovered","需要核对该原件是否覆盖指定条件。"))
            else:kept.append(part)
        if kept==parts:return reply
        result=commerce._public_catalogue_response(dict(facts={},parts=kept))
        if "public_question_plan" in reply:result["public_question_plan"]=reply["public_question_plan"]
        if route=="/api/commerce/knowledge":
            result.update(decision="multi_scope" if len(kept)>1 else "uncovered",strategy="rules")
        return result

    def proposal(self,turns,focus,index):
        key=fingerprint(turns),tuple(focus),index
        if self.kind in {"archive-only","reviewed-ceiling"}:return self.cache.get(key)
        with self.lock:
            future=self.cache.get(key)
            if future is None:
                future=Future()
                if len(self.cache)>=128:
                    finished=next((k for k,f in self.cache.items() if f.done()),None)
                    if finished:self.cache.pop(finished)
                    else:return
                self.cache[key]=future
                self.jobs.put((dict(turns=turns,focus=focus,index=index),future))
        return future.result()

    def infer_batches(self):
        while True:
            batch=[self.jobs.get()];deadline=monotonic()+0.18
            while len(batch)<8 and monotonic()<deadline:
                try:batch.append(self.jobs.get(timeout=max(0.001,deadline-monotonic())))
                except Empty:break
            try:
                results=self.generator.generate_many([p for p,_ in batch])
                if len(results)!=len(batch):raise ValueError("Incomplete generated batch")
                for (_,future),o in zip(batch,results):
                    self.note("actual_decode_"+o["status"])
                    future.set_result(o.get("frame") if o["status"]=="ok" else None)
            except Exception as error:
                for _,future in batch:
                    if not future.done():future.set_exception(error)

    def answer(self,sku,turns,layout,index):
        self.note("eligible_owner")
        cell=layout[index]
        if self.kind=="source-options":
            inquiry,frame=self.options.read(sku,turns,layout,index)
            if inquiry:return inquiry
        else:
            frame=self.proposal(turns,[len(turns)-1,*cell.target],index)
        if not frame:return
        self.note("valid_frame")
        if frame["review_state"]["buyer_uncertain"] is not False or frame["review_state"]["unclassified"]:
            self.note("buyer_status_not_cleared");return
        declared=self.by_product[sku]
        validation,reason=raw_scope(self.judge.catalogue,sku,turns,layout,index,frame,self.lexemes,declared)
        if validation is None:self.note(reason);return
        hits,exact,seen=validation
        proposed=dict((k,frame[k]) for k in ("subject","measure","document","axes","reading","review_state"))
        opens=[];attested=[]
        def value_matches(key,val,hit):
            item=hit[0]
            if item["role"]!="axis":return False
            try:
                actual=normalize([(item["key"],item["value"])])
                wanted=normalize([(key,val)])
            except ValueError:return False
            return actual.keys()==wanted.keys() and all(same(actual[k],wanted[k]) for k in wanted)
        for key,val,t,a,b in frame["open_conditions"]:
            opens.append(dict(key=key,value=val))
            if any(ht==t and ha<b and hb>a and value_matches(key,val,h)
                   for h in hits for _,ht,ha,hb in [h]):
                attested.append(dict(key=key,value=val))
        proposed["open_conditions"]=opens
        if not all(k=="other" or any(value_matches(k,v,h) for h in hits) for k,v in frame["axes"].items()):
            self.note("unattested_core_axis");return
        source=self.archive.resolve(sku,proposed,verified_open_conditions=attested)
        if source["status"]!="unique":self.note(source["reason"]);return
        ref,=source["allowed_source_refs"];entry=source["evidence"]
        proof={e["role"] for e,_,_,_ in hits if e.get("source_ref")==ref and e["role"] in ("subject","measure")}
        if ref not in exact and proof!={"subject","measure"}:self.note("not_grounded_subject_or_quantity");return
        if any(e.get("source_ref") in declared and e["role"]=="document" and
               frame["document"]!=e["value"] for e,_,_,_ in hits):
            self.note("unaccounted_document");return
        # Every separately expressed reviewed selector must be compatible,
        # even when the learned frame failed to present that selector.
        actual=[]
        for e,_,_,_ in hits:
            if e["role"]=="axis" and (e["key"],e["value"]) not in actual:
                actual.append((e["key"],e["value"]))
        try:explicit=normalize([*frame["axes"].items(),*actual])
        except ValueError:self.note("unaccounted_raw_axis");return
        verify=dict(proposed,axes=explicit)
        recheck=self.archive.resolve(sku,verify,verified_open_conditions=attested)
        if recheck.get("allowed_source_refs")!=[ref]:self.note("unaccounted_raw_scope");return
        rec=self.judge.catalogue.catalogue_records[ref[7:]]
        if not permits(rec,requests(self.judge.catalogue,turns,sku,index+1)):
            self.note("document_mismatch");return
        ev=self.judge.catalogue.evidence(ref,self.judge.catalogue.version)
        if (not ev or ev["source_record"]["source_sha256"]!=entry["source_sha256"] or
                ev["source_section"]!=entry["locator"]):
            self.note("readback_failed");return
        text=f"{entry['printed_value']}。{entry['condition']}"
        result=self.judge.catalogue._reply("answer",text,sku,[ev])
        result["facts"]["native_archive"]={"mode":self.kind,"source_sha256":entry["source_sha256"],
                                           "source_ref":ref,"focus":list(cell.target)}
        self.note("released")
        return result
