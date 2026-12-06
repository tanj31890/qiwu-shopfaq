"""A signed merchant product page can offer source rows for an explicit reader choice."""
from collections import OrderedDict
import re
from time import monotonic

from catalogue_adjudication import PUBLIC_TOPICS,physical
from catalogue_choices import PublicFieldChoices,PREFIX,HANDLE,digest
from catalogue_candidate_plan import SECRET
from catalogue_objects import UNCERTAIN,WITHDRAW
from catalogue_question_positions import positions
from catalogue_original_witness import manual_words,source_words
from commerce_mixed_authority import SIGNED,transaction
from public_catalog import ReviewedChoice, _has_extension
from public_scope_shadow import admitted_public_turns,ORDER_REFERENCE,PRIVATE
from product_guidance import norm


READ="查看这条厂商原件"
NONE="这些资料都不匹配"
EDIT="更正要查的项目"
COMMAND=re.compile(f"({READ}|{NONE}|{EDIT})〔([A-Za-z0-9_-]{{32}})〕")


def marked(text):
    return any(prefix in text for prefix in (READ+"〔",NONE+"〔",EDIT+"〔"))


class PageMaterials(PublicFieldChoices):
    def __init__(self,judge,ranker,ttl):
        super().__init__(judge.catalogue,ttl,ranker)
        self.judge=judge
        self.cards={}
        self.rank_cache=OrderedDict()
        # Human-readable source and operational conditions accompany each choice.
        for sku,rows in self.registry.by_product.items():
            for c in rows:
                ident=c["fact_id"]
                claim=judge.claims.get(ident)
                if not claim:continue
                r=self.catalogue.docs[ident];rec=self.catalogue.catalogue_records[ident]
                s=c.get("source_table",{})
                scope=dict(subject=c["subject"],relation=c["relation"],unit=r["unit"],source=rec.publication,
                           edition=rec.revision,region=rec.region,section=r["source_section"],conditions=c["conditions"],
                           witness=s.get("selector",""),footnotes=[n["cell"] for n in s.get("footnotes",())],
                           notices=list(s.get("notices",())),qualifier=r.get("qualifier",""),raw_only=bool(s.get("quote_only")))
                # No values, prices or orders are ranking inputs. Conditions
                # are read from this verified proposition, not adjacent cells.
                self.cards[ident]=dict(id=ident,label=r["label"],qualifier=" ".join(str(v) for v in scope.values() if v),scope=scope)

    def ranked(self,sku,raw,candidates):
        # In-memory digests only, bounded, no conversation persistence.
        key=(self.catalogue.version,sku,digest([raw]),tuple(candidates))
        with self.lock:
            seen=self.rank_cache.get(key)
            if seen is not None:return seen
        ranking=self.ranker.rank(raw,[self.cards[i] for i in candidates])
        with self.lock:
            if len(self.rank_cache)>=128:self.rank_cache.popitem(last=False)
            self.rank_cache[key]=ranking
        return ranking

    def actual(self,text):
        return bool(physical(text) or PRIVATE.search(text) or ORDER_REFERENCE.search(text)
                    or SIGNED.search(text) or SECRET.search(text) or transaction(text))

    def valid_source(self,contract,choice):
        if not super().valid_source(contract,choice):return False
        text=choice.source_context+"\n"+choice.query
        source=self.catalogue.catalogue_records[contract["fact_id"]].publication
        return not (manual_words.search(text) and source!="manual" or source_words.search(text) and source!="product_page")

    def action(self,token,offer):
        info=super().action(token,offer)
        row=self.catalogue.docs[offer.ref]
        info["text"]=READ+"〔"+token+"〕"
        info["label"]=row["product_name"]+" · "+row["label"]
        info["public_material_scope"]=self.cards[offer.ref]["scope"]
        info["kind"]="reply"
        return info

    def options_for_page(self,route,payload,original,sku):
        if not sku or sku not in self.registry.by_product:return original
        admitted=admitted_public_turns(self.catalogue,route,payload)
        if not admitted or admitted[1]!=sku:return original
        ts,_=admitted
        if any(self.actual(t) or UNCERTAIN.search(t) or WITHDRAW.search(t) or marked(t) for t in ts):return original
        ms=payload.get("messages",payload.get("history",()))
        if any(m["role"]!="user" and self.actual(m["content"]) for m in ms):return original
        for turn in ts:
            text=norm(turn)
            if any(ids!={sku} or _has_extension(text,a,b) for a,b,ids in self.catalogue._dialogue_mentions(text)):return original
        layout=positions(ts,combine_axes=self.judge.quantity_source,project_pairs=True)
        old=original.get("parts") or [original]
        if not layout or len(layout)!=len(old):return original
        contracts=self.registry.by_product[sku]
        offers=[]
        for p,answer in zip(layout,old):
            if answer.get("citations") or answer.get("action")=="answer" or answer.get("topic") not in PUBLIC_TOPICS:continue
            a,b=p.target;focus=ts[-1][a:b]
            if self.actual(focus) or p.target!=p.host or p.target!=p.predicate:continue
            before=[*ts[:-1],*(ts[-1][l:h] for l,h in p.premises)]
            # An unattached statement in the final turn can restrict all
            # fields. Do not drop it just because the planner found a question.
            from catalogue_scope_certificate import HARD,trimmed
            if any(not any(x.host[0]<=l and h<=x.host[1] for x in layout)
                   and not any(x<=l and h<=y for x,y in p.premises)
                   for block in HARD.finditer(ts[-1]) for l,h in [trimmed(ts[-1],*block.span())]):continue
            candidates={}
            for c in contracts:
                k=c["fact_id"]
                if k not in self.cards:continue
                choice=ReviewedChoice(sku,c["field"],focus,ts[-1],"\n".join(before))
                if self.valid_source(c,choice):candidates[k]=choice
            if not candidates:continue
            ranked=self.ranked(sku,"。".join([*before,focus]),tuple(sorted(candidates)))
            offers.extend((dict(start=a,end=b),k,candidates[k]) for k in ranked[:min(3,6-len(offers))])
            if len(offers)>=6:break
        if not offers:return original
        result=self.publish(offers,route,ts,original)
        first=result["next_actions"][0]
        token=COMMAND.fullmatch(first["text"])[2]
        result["next_actions"]+=[dict(kind="reply",label=label,text=label+"〔"+token+"〕") for label in (NONE,EDIT)]
        return result

    def clicked(self,commerce,route,payload,page_sku):
        body=payload["messages"][-1]["content"] if route=="/api/chat" else payload["question"]
        m=COMMAND.fullmatch(body.strip())
        if not m:return None
        def notice():
            return self.reply(commerce,route,self.catalogue._reply("clarify","请重新打开商品页并选择要查看的厂商资料。",missing=["field"]))
        admitted=admitted_public_turns(self.catalogue,route,payload)
        if not admitted:return None
        turns,selected=admitted
        if not m or any(self.actual(s) for s in turns[:-1]):return notice()
        ms=payload.get("messages",payload.get("history",()))
        if any(msg["role"]!="user" and self.actual(msg["content"]) for msg in ms):return notice()
        prior=list(turns[:-1]);used=[]
        while prior and (earlier:=COMMAND.fullmatch(prior[-1].strip())) and earlier[1]==READ:
            used.append(earlier[2]);prior.pop()
        # Reader actions cannot create order identity or convert a different
        # product page to the one represented by this option.
        with self.lock:
            offer=self.offers.get(m[2])
            earlier_offers=[self.offers.get(k) for k in used]
        if (not offer or offer.route!=route or offer.expires<=monotonic() or offer.version!=self.catalogue.version
                or (page_sku and page_sku!=offer.choice.product_id) or (selected and selected!=offer.choice.product_id)
                or any(e is None or e.group!=offer.group for e in earlier_offers) or offer.conversation!=digest(prior)):return notice()
        if m[1] in {NONE,EDIT}:
            with self.lock:
                for key,item in list(self.offers.items()):
                    if item.group==offer.group:self.offers.pop(key,None)
            text="请说明想查的部件、属性或使用条件。" if m[1]==EDIT else "已跳过这组厂商资料。请补充要核实的项目。"
            return self.reply(commerce,route,self.catalogue._reply("clarify",text,missing=["field"]))
        # Reuse the existing server-issued choice, original buyer positions,
        # TTL, live archive/version and full source applicability checks.
        encoded=[PREFIX+"〔"+k+"〕" for k in reversed(used)]
        resolved=super().resolve(commerce,route,[*prior,*encoded,PREFIX+"〔"+m[2]+"〕"])
        refs=resolved.get("citations",[])
        if len(refs)!=1 or refs[0]["id"]!="PUBLIC/"+offer.ref:return resolved
        row=self.catalogue.docs[offer.ref]
        part=self.catalogue._render_fields(offer.choice.product_id,{row["field"]:[row]})
        self.judge.claims[offer.ref].decorate(part)
        part["text"]="你选择查看的原厂资料给出以下内容。"+part["text"]
        part["facts"]["public_material_scope"]=self.cards[offer.ref]["scope"]
        part["facts"]["explicit_material_selection"]=True
        result=self.reply(commerce,route,part)
        pending=[v for v in resolved.get("next_actions",[]) if v.get("public_material_scope")]
        if pending:
            handle=COMMAND.fullmatch(pending[0]["text"])[2]
            result["next_actions"]=[*pending,*[dict(kind="reply",label=x,text=x+"〔"+handle+"〕") for x in (NONE,EDIT)]]
        return result
