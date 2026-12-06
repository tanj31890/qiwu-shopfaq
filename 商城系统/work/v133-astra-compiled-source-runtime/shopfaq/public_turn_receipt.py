"""Short-lived receipts for successful anonymous publication-only questions.

Only digests, catalogue references, and original coordinates live in memory.
The receipt never identifies a shop customer or an order. Issuance and redemption
only call the already loaded local catalogue and its deterministic field verifier.
"""
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import secrets
from threading import Lock
import time

from catalogue_adjudication import PUBLIC_TOPICS
from catalogue_question_positions import positions
from catalogue_pdf_specs import PdfSpecQuestion
from catalogue_source_table import TableQuestion
from public_scope_shadow import admitted_public_turns, PRIVATE, ORDER_REFERENCE
from catalogue_candidate_plan import SECRET

TOKEN=re.compile(r"[A-Za-z0-9_-]{43}")


def fingerprint(route,turns):
    return sha256(json.dumps([route,*turns],ensure_ascii=False,separators=(",",":")).encode()).digest()


@dataclass(frozen=True)
class Completed:
    turn: int
    sku: str
    ref: str
    sha: str
    anchors: tuple


@dataclass(frozen=True)
class Entry:
    expires: float
    transcript: bytes
    version: str
    chain: tuple


class PublicTurnReceipts:
    def __init__(self,judge,*,ttl=180,clock=time.monotonic,limit=512):
        self.judge=judge
        self.catalogue=judge.catalogue
        self.ttl=ttl
        self.clock=clock
        self.limit=limit
        self.lock=Lock()
        self.cache=OrderedDict()

    def active(self,ref,expected=None):
        r=self.catalogue.evidence(ref,self.catalogue.version)
        if not r or r.get("id")!=ref or r.get("version")!=self.catalogue.version:return
        rec=r.get("source_record",{})
        h=rec.get("source_sha256")
        if isinstance(h,str) and re.fullmatch(r"[a-f0-9]{64}",h) and (expected is None or h==expected):return h

    def lookup(self,token,route,history):
        if not isinstance(token,str) or not TOKEN.fullmatch(token):return
        with self.lock:
            e=self.cache.get(token)
            if not e or e.expires<=self.clock() or e.version!=self.catalogue.version:return
        if (e.transcript!=fingerprint(route,history) or not e.chain or len(e.chain)>4
                or not all(self.active(p.ref,p.sha) for p in e.chain)):return
        return e.chain

    def issue(self,route,turns,chain):
        now=self.clock()
        with self.lock:
            while self.cache and (len(self.cache)>=self.limit or next(iter(self.cache.values())).expires<=now):
                self.cache.popitem(last=False)
            key=secrets.token_urlsafe(32)
            self.cache[key]=Entry(now+self.ttl,fingerprint(route,turns),self.catalogue.version,chain)
        return key

    def closable(self,claim,witness):
        # A completed row with operands specific to an assembly, footnote,
        # range selector, material or other active scope cannot be repurposed
        # as a general product selection for a later question.
        if witness.restrictions or any(a.role=="other_explicit_ask" for a in witness.anchors):return False
        if isinstance(claim,TableQuestion):
            s=claim.spec
            return (s["projection"]=="whole" and not s["selector"] and not s.get("quote_only")
                    and not s.get("notices") and not s.get("footnotes"))
        return isinstance(claim,PdfSpecQuestion) and claim.kind in {"lens_mount","effective_pixels","total_pixels","pixel_pitch"}

    def apply(self,route,payload,reply,token=None):
        admitted=admitted_public_turns(self.catalogue,route,payload)
        if not admitted or admitted[1]:return reply
        messages=payload.get("messages",payload.get("history",()))
        if any(m["role"]!="user" and any(rx.search(m["content"]) for rx in (SECRET,PRIVATE,ORDER_REFERENCE))
               for m in messages):return reply
        seq=tuple(admitted[0]); raw=seq[-1]
        if any(p.get("topic") not in PUBLIC_TOPICS for p in reply.get("parts") or [reply]):return reply
        layout=positions(seq,combine_axes=self.judge.quantity_source,project_pairs=True)
        if len(layout)!=1 or layout[0].premises:return reply
        chain=()
        if token is not None:
            chain=self.lookup(token,route,seq[:-1])
            if not chain:return reply
        if len(chain)>=4:return reply
        parts=reply.get("parts") or [reply]
        if len(parts)!=1:return reply
        old=parts[0]
        prev_sku=chain[-1].sku if chain else None
        w=self.judge.original_witnesses.read(seq,layout,0,prev_sku,chain)
        if not w or chain and w.sku!=prev_sku:return reply
        answer=self.judge.original_witnesses.proof(self.judge,seq,layout,0,prev_sku,completed=chain)
        if not answer:return reply
        citation=answer["citations"][0]
        published=self.active(citation["id"])
        if not published:return reply
        same_doc=any(a.role=="prior_publication" for a in w.anchors if a.turn==len(seq)-1)
        if same_doc:
            if not chain or published!=chain[-1].sha:return reply
            earlier=self.catalogue.catalogue_records[chain[-1].ref.removeprefix("PUBLIC/")]
            current=self.catalogue.catalogue_records[citation["id"].removeprefix("PUBLIC/")]
            if earlier!=current:return reply
        prior=old.get("citations",[])
        if prior:
            if (len(prior)!=1 or (prior[0]["id"],prior[0]["version"])!=(citation["id"],citation["version"])
                    or old.get("action")!="answer"):return reply
        elif chain and old.get("action") in {"clarify","uncovered"}:
            # Only a matching, issued prior proof can repair this missing
            # public answer. The current field is freshly read above.
            resolved_slots={"product_id","public_product_id"}
            if same_doc:resolved_slots.add("source_version")
            if old.get("action")=="clarify" and set(old.get("missing",[]))-resolved_slots:return reply
            reply={**reply,**answer}
            if "parts" in reply:reply["parts"]=[answer]
            if route=="/api/commerce/knowledge":reply["decision"]="public_specification"
        else:return reply
        claim=self.judge.claims[citation["id"].removeprefix("PUBLIC/")]
        if self.closable(claim,w):
            local=tuple(a for a in w.anchors if a.turn==len(seq)-1)
            completed=Completed(len(seq)-1,w.sku,citation["id"],published,local)
            reply={**reply,"public_turn_receipt":self.issue(route,seq,(*chain,completed))}
        return reply
