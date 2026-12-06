"""Compose separately authorized, read-only order and public catalogue answers."""
import re

from catalogue_candidate_plan import SECRET
from catalogue_adjudication import ASK_SOURCE, BACKGROUND_ACTUAL, PUBLIC_TOPICS, physical
from catalogue_defined_field import DefinedFields
from catalogue_original_witness import ASK_SUFFIX, DOC
from catalogue_reading import CatalogueConstraints
from catalogue_question_positions import Question, positions, trimmed
from catalogue_withdrawal import final_withdrawal
from commerce_api import (PAYMENT_FRAME_WORDS, PRIVATE_LOOKUP_OBJECT, READ_RESUMPTION,
                          requested_order_operations)
from commerce_fulfillment import physical_record_gap
from inquiry_parts import (ORDER_REFERENCE, PERSONAL_ORDER, REQUEST_VERB, active_customer_text,
                           inquiry_partition, contains_parts_transaction, parts_service_request,
                           private_order_topic)
from public_scope_shadow import PRIVATE, admitted_public_turns, compact, fingerprint
from product_guidance import norm
from transaction_target import QUERY, REFUND, SHIP, published_time_rule, transaction_target

SIGNED = re.compile(r"(?:[?&]|\b)(?:sig(?:nature)?|x-amz-signature)\s*=", re.I)
ORDER_SCOPE = re.compile(r"订单|[这那]笔[\u3400-\u9fff]{0,5}单|我(?:自己|实际|当时)?(?:订购|购买|买)[的过]")
GENERIC_ORDER=r"(?:(?:某|任何)(?:个|笔|一笔)?|特定(?:的)?|具体(?:的)?)?(?:(?:个人|卖家|商家|店铺)(?:的)?)?订单(?:问题|话题|记录)?"
DISMISS_ORDER=re.compile(r"(?:我(?:们)?|这里|这次|这次我)?(?:说的|问的|要查的|想问的)?"
    r"(?:(?:并非|并不是|不是)(?:在问|问|指|说|要查|查)?|(?:先|暂时|现在)?(?:不问|不查|不讨论|不涉及|不用查))"
    +GENERIC_ORDER+r"|"+GENERIC_ORDER+r"(?:这件事|这一项|这(?:个|一)(?:话题|问题))?(?:我)?(?:先|暂时)?(?:不问|不查|不讨论|不用查)(?:了)?")
CLAUSES=re.compile(r"[^，,。；;！？?!\r\n]+")
REPORTED=re.compile(r"[“”「」『』\"]|(?<![a-z])['‘’]|['‘’](?![a-z])|转述|举例|假设|假如|如果",re.I)
RESUME_TOPIC=re.compile(r"(?:改口|还是|改回|恢复|继续|接着|重新)(?:想|要|按|查|问|看|刚才|之前|前面)|"
                        r"(?:按|照|依)(?:刚才|之前|前面|上面|引用)(?:的|那)|(?:那件事|那一项|上一个问题)(?:继续|恢复)")
ADOPT_REPORTED=re.compile(r"(?:我|这件事我)(?:现在|这次)?(?:就|也|要|想)*(?:按|照)(?:他|她|对方)(?:刚才)?(?:说|问)的(?:来)?(?:查|问|查一下|查询)")
STANCE_ONLY=re.compile(r"(?:我)?(?:改口|更正|改回|改变主意)(?:了)?")
RECEIVED_ITEM=re.compile(r"(?:我(?:自己)?(?:实际|已经|当时)?(?:签收|收到)|(?:卖家|商家)(?:实际|已经)?(?:寄来|发来)|实际寄来)"
                         r"的(?:这|那)?(?:只|件|个|款|台|箱|箱子|包裹|商品|实物|东西)")
DOCUMENT_SCOPE=re.compile(ASK_SOURCE.pattern+r"|(?:产品|商品)?页面(?:上)?(?:写|列|标|公布|记载)|(?:产品|商品)页(?:的|上)")
OTHER_OWNER=re.compile(r"朋友|别人|同事|对方|另一|另一个|别的|前一款|之前那款|换成|改成|更正|撤回|没确定")
PRIVATE_PAGE=re.compile(r"卖家|商家|订单|账户|账号|会员|内部|截图|实物|实测|我收到")
ABSENT_RECORD=r"(?:订单号|订单编号|收货照片|签收记录|授权记录|购买凭证)"
PURCHASE_DECLARATION=re.compile(r"^(?:我|我们)(?:自己)?(?:买|购买|选购)的(?:型号|商品)?(?:是|为)\s*"
    r"(?P<name>[^，,。；;！!?？\r\n]{1,160}?)(?:\s*[,，]\s*(?:但|不过)?(?:我)?(?:没有|没|未提供)"
    +ABSENT_RECORD+r"(?:(?:或|和|、|以及)"+ABSENT_RECORD+r")*)?\s*[。.!！]?\s*$")

OWN_ITEM=re.compile(r"(?:我(?:们)?(?:自己)?|自己)?(?:购买|购入|买到|买来|收到|签收)的(?:那|这)?一?(?:台|件|个|只|款)")
PERSONAL_SHIPMENT=re.compile(r"(?:我(?:的|这|那)(?:一?(?:笔|个|件))?(?:订单|单)|本人(?:的)?订单)")
FULFILLED=re.compile(r"实际.{0,8}(?:寄|发|装|送)|(?:寄出|寄来|发出|发来|装箱)的")
ITEM_PURPOSE=re.compile(r"(?:也|还|另外|同时)?(?:我(?:们)?)?(?:也|还)?(?:想|希望|要)(?:核对|核实|查看|查|确认)(?:一下)?"+OWN_ITEM.pattern)
DOC_WORDS=re.compile(r"我|我们|在|正|现|这个|这款|这台|产品|商品|选定|选择|确认|核实|核对|问|看|查|的是|是|为|只|想|要|的|型号|制造商|厂商|厂家|官方|官网|原厂|公开|资料|规格|参数|技术|说明书|页面|网页|产品页|表|\s")

def masked_topic(text):
    """Only a complete impersonal topic exclusion has no private operand.

    Leave separators and character positions intact for the question plan.
    Reported speech, order references and requests cannot be removed here.
    """
    if "订单" not in text or REPORTED.search(text):return text
    return CLAUSES.sub(lambda m:" "*len(m[0]) if DISMISS_ORDER.fullmatch(m[0].strip()) else m[0],text)

def resumed_topic(text):
    return any(READ_RESUMPTION.fullmatch(s[0].strip()) or RESUME_TOPIC.search(s[0])
               for s in CLAUSES.finditer(text))

def transaction(text):
    text = norm(text)
    target=transaction_target(text)
    if target:
        return target.scope=="order_record" or bool(ORDER_REFERENCE.search(text))
    return bool(private_order_topic(text) or ORDER_REFERENCE.search(text) or PERSONAL_ORDER.search(text)
                or ORDER_SCOPE.search(text) or contains_parts_transaction(text) or requested_order_operations(text)
                or physical_record_gap(text))


def independent_order_read(text):
    """Every word must belong to a standalone order read, including its subject.

    This check only decides whether the prior *public* context survives a
    private question. Its text, identifiers and results never become context.
    """
    text = norm(text).strip(" 。！？?!")
    if (not text or SECRET.search(text) or SIGNED.search(text) or REPORTED.search(text)
            or requested_order_operations(text)
            or not (ORDER_REFERENCE.search(text) or PERSONAL_ORDER.search(text) or ORDER_SCOPE.search(text))):
        return False
    if not (private_order_topic(text) or SHIP.search(text) or REFUND.search(text)):
        return False
    # Reuse the actual store's full field/session-neutral payment grammar.
    # A SKU, quantity, unit, changed model, assembly, or free modifier is residue.
    rest = ASK_SUFFIX.sub(" ", text)
    rest = PRIVATE_LOOKUP_OBJECT.sub(" ", rest)
    rest = ORDER_REFERENCE.sub(" ", rest)
    rest = PERSONAL_ORDER.sub(" ", rest)
    rest = SHIP.sub(" ", REFUND.sub(" ", rest))
    rest = QUERY.sub(" ", rest)
    return not PAYMENT_FRAME_WORDS.sub("", rest).strip()


class MixedAuthority:
    def __init__(self, commerce, adjudicator, identity):
        self.commerce = commerce
        self.catalogue = commerce.public_catalog
        self.adjudicator = adjudicator
        self.identity = identity
        self.public_names={}
        for sku,product in self.catalogue.products.items():
            name=norm(product["name"]).replace("’","'")
            spellings={name}
            brand,_,code=name.partition(" ")
            code=code.rsplit(" ",1)[-1]
            if (re.fullmatch(r"(?=[a-z0-9-]{4,}$)(?=.*[a-z])(?=.*\d)[a-z0-9-]+",code) and
                    any(code==norm(alias) for row in product["facts"] for alias in row.get("aliases",[]))):
                spellings.add(brand+" "+code)
            for spelling in spellings:self.public_names.setdefault(spelling,set()).add(sku)

    def separate_document_owner(self,text):
        # Both independent purposes must be fully consumed. The purchase
        # clause contributes neither identity nor facts to the catalogue.
        if (not OWN_ITEM.search(text) or REPORTED.search(text) or SECRET.search(text) or
                SIGNED.search(text) or PRIVATE.search(norm(text)) or ORDER_REFERENCE.search(text)):
            return None
        clauses=[m[0].strip() for m in CLAUSES.finditer(text)]
        if len(clauses)!=2 or not any(ITEM_PURPOSE.fullmatch(c) for c in clauses):return None
        public=[c for c in clauses if not ITEM_PURPOSE.fullmatch(c)]
        if len(public)!=1 or not DOCUMENT_SCOPE.search(public[0]):return None
        claim=norm(public[0])
        mentions=self.catalogue._dialogue_mentions(claim)
        if len(mentions)!=1:return None
        start,end,ids=mentions[0]
        if len(ids)!=1:return None
        sku=next(iter(ids))
        title=norm(self.catalogue.products[sku]["name"])
        if claim[start:end] not in {title,title.partition(" ")[2]}:return None
        if DOC_WORDS.sub("",claim[:start]+claim[end:]).strip():return None
        return sku

    def declared_public_product(self,history,question,layout,kinds):
        # Only the last buyer declaration can supply an identifier. A named
        # order, account or foreign object cannot implicitly select a product.
        turns=[m["content"] for m in history if m["role"]=="user"]
        if not turns:return None
        match=PURCHASE_DECLARATION.fullmatch(turns[-1].strip())
        separate=self.separate_document_owner(turns[-1])
        if not match and not separate:return None
        ids={separate} if separate else self.public_names.get(norm(match["name"]).replace("’","'"),set())
        if len(ids)!=1 or any(p.premises for p in layout):return None
        # A projected identifier cannot erase an earlier source condition.
        if separate and any(norm(t) not in self.public_names or not self.public_names[norm(t)]<=ids
                            for t in turns[:-1]):return None
        if any(SECRET.search(t) or SIGNED.search(t) or ORDER_REFERENCE.search(t) for t in [question,*(m["content"] for m in history)]):
            return None
        for m in history:
            if PRIVATE.search(norm(m["content"])):return None
        for part,private in zip(layout,kinds):
            if not private:continue
            text=question[slice(*part.target)]
            if (OTHER_OWNER.search(text) or re.search(r"[a-z0-9]",norm(text)) or
                    PRIVATE.search(norm(text).replace("签收","").replace("包裹","")) or
                    self.catalogue._dialogue_mentions(norm(text))):return None
        return next(iter(ids))

    def observable(self, route, payload):
        if not admitted_public_turns(self.catalogue, route, payload):
            return False
        rows = payload.get("messages", payload.get("history", []))
        texts = [row["content"] for row in rows]
        if "question" in payload:
            texts.append(payload["question"])
        return not any(SECRET.search(text) or SIGNED.search(text) or PRIVATE.search(norm(text)) or RECEIVED_ITEM.search(text) or OWN_ITEM.search(text)
                       or transaction(text) or any(target and target.scope=="order_record" for target in
                           (transaction_target(clause) for clause in re.split(r"[。；;！？?!\n]",text))) for text in texts)

    def public_request(self, route, payload, *, verified_page_sku=None):
        if route == "/api/chat":
            rows = payload["messages"]
            if rows[-1]["role"] != "user":
                return
            question,history=rows[-1]["content"],rows[:-1]
            knowledge=False
        else:
            question, history, _, variant = self.commerce.knowledge.request_inputs(payload)
            if variant is not None:
                return None
            knowledge=True
        if (active_customer_text(question)==question and not any(
            SECRET.search(t) or SIGNED.search(t) for t in [question,*(m["content"] for m in history)])
                and (message:=physical_record_gap(question))):
            response=self.commerce.public_shop._reply([self.unconfirmed_physical(message)],{})
            response.update(mode={"generator":"rules","reranker":"none"})
            if knowledge:response.update(decision="private_order",strategy="rules")
            return response
        masked=masked_topic(question)
        if masked!=question and transaction(masked) and not resumed_topic(masked):
            # The remaining order request still follows its normal private
            # branch. Spaces retain the original offsets of both requests.
            composed=self.compose(masked,history,knowledge=knowledge,masked_exclusion=True,
                                  verified_page_sku=verified_page_sku)
            if composed:return composed
        composed=self.compose(question,history,knowledge=knowledge,verified_page_sku=verified_page_sku)
        if composed:return composed
        target=transaction_target(question,history)
        if target and not any(SECRET.search(t) or SIGNED.search(t) for t in [question,*(m["content"] for m in history)]):
            if target.scope=="order_record" or ORDER_REFERENCE.search(question):
                part=self.authorization_required(question)
            else:
                part=self.policy_part(target.topic,question)
            response=self.commerce.public_shop._reply([part],{})
            response.update(mode={"generator":"rules","reranker":"none"})
            if knowledge:response.update(decision="private_order" if part.get("missing")==["order_id"] else "policy",strategy="rules")
            return response
        # A single private fulfilment question can otherwise fall through to
        # a public shipping-time policy. It needs the normal authorised order
        # read just as the same clause would in a mixed turn.
        if (active_customer_text(question)==question and PERSONAL_SHIPMENT.search(question)
                and FULFILLED.search(question) and len(positions([question]))==1
                and not any(SECRET.search(t) or SIGNED.search(t) for t in [question,*(m["content"] for m in history)])
                and not (REPORTED.search(question) or DISMISS_ORDER.search(question) or DOCUMENT_SCOPE.search(question)
                         or re.search(r"政策|一般|通常|按规定|按规则|如果",question))):
            reply=self.commerce.public_shop._reply([self.authorization_required(question)],{})
            reply.update(mode={"generator":"rules","reranker":"none"})
            if knowledge:reply.update(decision="private_order",strategy="rules")
            return reply
        since_dismissal=any(m["role"]=="user" and masked_topic(m["content"])!=m["content"] for m in history)
        clauses=[s[0].strip() for s in CLAUSES.finditer(question)]
        active=active_customer_text(masked)
        adopted=bool(clauses and ADOPT_REPORTED.fullmatch(clauses[-1]) and REPORTED.search(question))
        if (since_dismissal and (adopted or transaction(active) and (
                resumed_topic(active) or private_order_topic(active) or requested_order_operations(active)))
                and any(transaction(t) for t in clauses) and
                all(transaction(t) or STANCE_ONLY.fullmatch(t) or ADOPT_REPORTED.fullmatch(t) for t in clauses)):
            reply=self.commerce.public_shop._reply([self.authorization_required(question)],{})
            reply.update(mode={"generator":"rules","reranker":"none"})
            if knowledge:reply.update(decision="private_order",strategy="rules")
            return reply

    @staticmethod
    def dispatched_contents(question):
        text=question.strip(" \r\n。！？?!")
        return bool(PERSONAL_SHIPMENT.search(text) and FULFILLED.search(text)
                    and re.search(r"包(?:装|裹)|箱(?:子|内|中)|装箱",text)
                    and re.search(r"(?:装|放|发|寄|包含)(?:了|的|出|有)?(?:哪些|什么)|装箱(?:清单|明细)",text)
                    and not re.search(r"[，,。；;?!！？]|退件|退货|换新|补发|原厂|官网|假设|如果|(?:实际)?收到|开箱|验收|实测",text)
                    and not REPORTED.search(text) and active_customer_text(text)==text)

    @staticmethod
    def unconfirmed_physical(message):
        return {"topic":"order","action":"uncovered","text":message,"facts":{},"citations":[],"missing":[]}

    @staticmethod
    def authorization_required(text):
        missing=["order_id","order_line"] if parts_service_request(text) else ["order_id"]
        return {"topic":private_order_topic(text) or "order","action":"clarify",
                "text":"请在店铺用已授权的顾客会话选择本人订单，核对此项记录。",
                "next_action": {"kind": "customer_portal"},
                "missing":missing,"facts":{},"citations":[]}

    def policy_part(self,topic,text):
        shop=self.commerce.public_shop
        if published_time_rule(topic,text):
            # Only the policy topic crosses into the source reader. It gets no
            # original buyer words, account, order ID or purchase line.
            return shop._answer(topic,{"as_of":shop.as_of},"")
        return shop._part(topic,"uncovered","当前店铺资料不能核实这一项一般规则。")

    def clean(self, text):
        return self.observable("/api/chat", {"messages": [{"role": "user", "content": text}]})

    def retired_request(self,route,payload):
        # The handler calls this only after the original anonymous request has
        # passed schema, origin and credential checks. Observers use the raw
        # envelope and retain their original conservative admission rules.
        web=route=="/api/chat"
        rows=(payload["messages"] if web else [*payload.get("history",[]),{"role":"user","content":payload["question"]}])
        separated_read=False
        if len(rows)>1 and (DOC.search(rows[-1]["content"]) or DOCUMENT_SCOPE.search(rows[-1]["content"])) and self.clean(rows[-1]["content"]):
            retained=[]
            challenge=None
            for m in rows[:-1]:
                if m["role"]=="user" and independent_order_read(m["content"]):
                    challenge=self.authorization_required(m["content"])["text"]
                    continue
                if m["role"]=="assistant" and m["content"]==challenge:
                    challenge=None
                    continue
                retained.append(m)
                challenge=None
            if len(retained)<len(rows)-1 and all(self.clean(m["content"]) for m in retained) and any(
                    m["role"]=="user" and self.catalogue._dialogue_mentions(norm(m["content"])) for m in [*retained,rows[-1]]):
                rows=[*retained,rows[-1]]
                separated_read=True
        if any(SECRET.search(m["content"]) or SIGNED.search(m["content"]) or PRIVATE.search(norm(m["content"]))
               or ORDER_REFERENCE.search(m["content"]) for m in rows):
            return None
        safe=[]
        changed=separated_read
        for index,m in enumerate(rows):
            text=m["content"]
            if m["role"]=="user":
                if (index<len(rows)-1 and DOCUMENT_SCOPE.search(rows[-1]["content"])
                        and not transaction(rows[-1]["content"]) and (sku:=self.separate_document_owner(text))):
                    changed=True
                    text=self.catalogue.products[sku]["name"]
                viewed=masked_topic(text)
                if (changed or text!=viewed) and resumed_topic(viewed):return None
                changed |= viewed!=text
                text=viewed
            safe.append(dict(m,content=text))
        if not changed or (not separated_read and not any(ASK_SOURCE.search(m["content"]) for m in safe if m["role"]=="user")):
            return None
        # An active private history is never a source of a public product.
        # A later, separately sourced identification may start a new exchange.
        dirty=[i for i,m in enumerate(safe[:-1]) if transaction(m["content"])]
        if dirty:
            safe=safe[dirty[-1]+1:]
            if not any(m["role"]=="user" and ASK_SOURCE.search(m["content"]) and
                       self.catalogue._dialogue_mentions(norm(m["content"])) for m in safe):
                return None
        clean=(dict(payload,messages=safe) if web else dict(payload,history=safe[:-1],question=safe[-1]["content"]))
        if not self.observable(route,clean):return None
        if not web:return clean,self.commerce.knowledge.answer(clean)
        question=safe[-1]["content"]
        answer=self.commerce.public_chat(question,clean.get("context",{}),safe[:-1])
        if answer is None:
            answer=self.commerce._public_catalogue_response(self.catalogue._reply("uncovered","请告诉我想核对哪项原厂规格。"))
        return clean,answer

    @staticmethod
    def restore_plan(route,original,answer):
        plan=answer.get("public_question_plan")
        if plan is not None:
            rows=original["messages"] if route=="/api/chat" else [*original.get("history",[]),{"role":"user","content":original["question"]}]
            turns=[m["content"] for m in rows if m["role"]=="user"]
            plan.update(turn=len(turns)-1,turns_sha256=fingerprint(compact(turns)))
        return answer

    def public_part(self, text, history, *, selected=None):
        # This is the same public catalogue and final scope verifier, invoked
        # on a new envelope that cannot carry an order ID, session or slots.
        context = {"public_product_id": selected} if selected else {}
        payload = {"messages": [*history, {"role": "user", "content": text}], "context": context}
        if not self.observable("/api/chat", payload):
            return None
        prior = self.commerce.public_chat(text, context, history)
        if prior is None:
            prior = self.catalogue._reply("uncovered", "缺少能核实该项的公开资料。")
        reply = self.identity.final_owner_answer(self.commerce, "/api/chat", payload, prior)
        reply = self.adjudicator.answer(self.commerce, "/api/chat", payload, reply, prior=prior)
        reply = final_withdrawal(self.commerce, "/api/chat", payload, reply,
                                 coverage=True, typed=bool(self.adjudicator.typed))
        parts = reply.get("parts") or [reply]
        if len(parts) != 1 or parts[0].get("topic") not in PUBLIC_TOPICS:
            return None
        part = parts[0]
        refs = part.get("citations", [])
        if part.get("action") == "answer" and (not refs or any(
                not self.catalogue.evidence(c.get("id",""), c.get("version")) for c in refs)):
            return self.catalogue._reply("uncovered","缺少能核实该项的公开资料。")
        if any(not c.get("id", "").startswith("PUBLIC/") for c in refs):
            return None
        return part

    def page_source_applies(self, ref, owner, turns):
        fid=ref.removeprefix("PUBLIC/")
        row=self.catalogue.docs.get(fid)
        if not row or row["product_id"]!=owner:return False
        record=self.catalogue.catalogue_records[fid]
        return all(not physical(t) and not BACKGROUND_ACTUAL.search(t) and DefinedFields.edition_supported(t,record)
                   and CatalogueConstraints.from_request(norm(t)).permits(row,self.catalogue.scope_proofs.get(fid),record)
                   for t in turns)

    def compose(self, question, history=(), *, private_read=None, knowledge=False,masked_exclusion=False,
                verified_page_sku=None):
        turns = [question, *(m["content"] for m in history)]
        active=active_customer_text(question)
        unchanged=(active.strip(" ，,。；;")==question.strip(" ，,。；;") if masked_exclusion else active==question)
        def is_transaction(text):
            target=transaction_target(text,history)
            if target:return target.scope=="order_record" or bool(ORDER_REFERENCE.search(text))
            return transaction(text) or private_read is None and bool(RECEIVED_ITEM.search(text))
        if any(SECRET.search(t) or SIGNED.search(t) for t in turns) or not unchanged:
            return None
        layout = positions([question])
        # The public pointer excludes standalone imperative order requests.
        # Reuse the shop's request partition when it identifies more requests.
        raw=inquiry_partition(question,lambda s: bool(requested_order_operations(s) or
                                                     is_transaction(s) and REQUEST_VERB.search(s)),
                              raw_ranges=True)
        if len(raw)>len(layout):
            ranges=[trimmed(question,*span) for span in raw]
            layout=[Question(span,span,span,()) for span in ranges]
        if not 2 <= len(layout) <= 8 or any(p.target != p.predicate for p in layout):
            return None
        kinds = [is_transaction(question[slice(*q.target)]) for q in layout]
        if all(kinds) or not any(kinds):
            return None
        declared=self.declared_public_product(history,question,layout,kinds) if private_read is None else None
        # Only a contiguous, entirely public provenance may carry identity.
        # After a private statement the buyer must publicly identify the item again.
        prior = []
        for m in history:
            text=m["content"]
            if m["role"]=="user" and not (SECRET.search(text) or SIGNED.search(text) or PRIVATE.search(norm(text))):
                text=masked_topic(text)
            if m["role"]=="user" and independent_order_read(text):
                continue
            if not self.clean(text):
                prior.clear()
                verified_page_sku=None
            elif m["role"] == "user":
                prior.append(dict(role="user", content=text))
        page_history=list(prior)
        parts = []
        seen = set()
        catalogue_request = any(
            private and (target:=transaction_target(question[slice(*q.target)],history)) and target.scope=="order_record"
            for q,private in zip(layout,kinds))
        for q, is_private in zip(layout, kinds):
            for span in q.premises:
                if span in seen:
                    continue
                seen.add(span)
                premise=question[slice(*span)]
                if not self.clean(premise):
                    prior.clear()
                    verified_page_sku=None
                else:
                    prior.append(dict(role="user", content=premise))
                    page_history.append(prior[-1])
            span=q.target
            host=question[slice(*q.host)]
            if (not is_private and sum(p.host==q.host for p in layout)==1 and self.clean(host)):
                span=q.host
            text=question[slice(*span)]
            if is_private:
                if private_read:
                    part=private_read(text)
                elif message:=physical_record_gap(text):
                    part=self.unconfirmed_physical(message)
                else:
                    part=self.authorization_required(text)
                if not independent_order_read(text):
                    prior.clear()
            else:
                policy=transaction_target(text)
                if policy and policy.scope=="policy" and not ORDER_REFERENCE.search(text):
                    part=self.policy_part(policy.topic,text)
                    part=dict(part,span={"start":span[0],"end":span[1]})
                    parts.append(part)
                    catalogue_request=True
                    continue
                if not self.clean(text):
                    return None
                part = self.public_part(text, prior[-8:])
                if (verified_page_sku and len(page_history)<=8 and not (part and part.get("citations"))):
                    # A page identifies a default product for the public clause only. Keep
                    # public corrections and conditions across intervening private siblings.
                    owner, conflict=self.catalogue.dialogue_product(text,page_history,verified_page_sku)
                    if owner and not conflict:
                        scoped={"public_product_id":owner}
                        sources=self.commerce._public_sources(text,page_history,scoped)
                        if sources <= {"public_specification"}:
                            candidate=self.public_part(text,page_history,selected=owner)
                            if candidate:
                                refs=candidate.get("citations",[])
                                scoped_turns=[m["content"] for m in page_history]+[text]
                                if refs and all(self.page_source_applies(c["id"],owner,scoped_turns) for c in refs):
                                    part=candidate
                                    catalogue_request=True
                                elif sources or refs:
                                    part=self.catalogue._reply("uncovered","缺少适用于该问题的公开资料。",owner)
                                    catalogue_request=True
                if verified_page_sku:
                    page_history.append(dict(role="user",content=text))
                public_purpose=bool(DOCUMENT_SCOPE.search(text) and not PRIVATE_PAGE.search(text))
                if (declared and public_purpose and
                        not OTHER_OWNER.search(text) and not self.catalogue._dialogue_mentions(norm(text)) and
                        (not part or not part.get("citations") or part.get("facts",{}).get("public_product_id")!=declared)):
                    # Only the registered public name crosses the boundary.
                    # The recipient re-reads the field and the source normally.
                    identifier={"role":"user","content":self.catalogue.products[declared]["name"]}
                    bound=self.public_part(text,[identifier])
                    part=self.catalogue._reply("uncovered","缺少能核实该商品这一项的公开资料。",declared)
                    if bound and bound.get("citations") and bound.get("facts",{}).get("public_product_id")==declared:
                        if all(self.catalogue.docs[c["id"][7:]]["product_id"]==declared for c in bound["citations"]):
                            part=bound
                elif (declared and not public_purpose and not (part and part.get("citations"))
                        and re.match(r"^(?:这款|该款|该型号|这台|这件|它)",text)):
                    part=self.catalogue._reply("clarify","这一项是问原厂公开规格，还是收到的实物？",missing=["source_scope"])
                    catalogue_request=True
                if part is None:
                    return None
                catalogue_request |= bool(part.get("citations") or public_purpose or
                    self.commerce._public_sources(text,prior,{}) & {"public_specification","specification"})
            # Keep the original spelling and positions internal to the turn.
            part=dict(part,span={"start":span[0],"end":span[1]})
            part.setdefault("facts", {})
            part.setdefault("citations", [])
            part.setdefault("missing", [])
            parts.append(part)
        if not catalogue_request:
            return None
        actions={p["action"] for p in parts}
        result={"action":"clarify" if "clarify" in actions else "answer" if "answer" in actions else "uncovered",
                "text":"\n\n".join(p["text"] for p in parts),"parts":parts,"facts":{},
                "citations":[c for p,private in zip(parts,kinds) if not private for c in p.get("citations",[])],
                "missing":list(dict.fromkeys(k for p in parts for k in p["missing"])),
                "next_actions":[p["next_action"] for p in parts if "next_action" in p]}
        if not private_read:
            result.update(mode={"generator":"rules","reranker":"none"}, context={"pending":[]})
            public_parts=[part for part,private in zip(parts,kinds) if not private]
            if verified_page_sku and public_parts and all(
                    part.get("citations") and all(c["id"].startswith("PUBLIC/") and self.catalogue.docs[c["id"][7:]]["product_id"]==verified_page_sku
                                                  for c in part["citations"]) for part in public_parts):
                result["context"]["public_product_id"]=verified_page_sku
        if knowledge:
            result.update(decision="multi_scope", strategy="rules")
        return result
