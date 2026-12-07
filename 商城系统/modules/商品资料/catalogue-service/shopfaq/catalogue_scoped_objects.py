"""Object-specific source and test-condition inheritance for public catalogue questions."""
import re

from catalogue_candidate_plan import PHYSICAL, SECRET
from catalogue_contents import REVISION, asks_actual_contents, contents_inquiry
from catalogue_context import ACTUAL, YEAR, Scopes, literal_answer, requirements
from catalogue_dialogue import COMPARISON
from catalogue_reading import CatalogueConstraints
from inquiry_parts import MODEL_GUESS, MODEL_HYPOTHESIS, MODEL_OWNER, UNCONFIRMED_SELECTION
from product_guidance import norm
from public_catalog import _has_extension
from public_scope_shadow import ORDER_REFERENCE, PRIVATE, admitted_public_turns
from catalogue_objects import (Register as BaseRegister, ObjectIdentity as BaseIdentity, object_name as base_object_name,
                              SENTENCE, CATEGORIES, ORDINAL, NUM, ASSIGN, LOCATIVE, ORD_REFERENCE, ASKER, REQUEST_OWNER, OWN_CHOICE, RETAIN, SPEECH, UNCERTAIN, WITHDRAW, CONTINUED_ASSIGNMENT, SELECT_DECLARATION, NEG, TAG_DENY, NAME, ID_CUE, DEMONSTRATIVE, Binding, UNKNOWN, compact)


ADOPT = re.compile(r"(?:就|确定|决定|改为|改成)?(?:采纳|听|按|照)(?:他|她|对方|朋友|家人|同事)(?:们)?(?:的)?(?:推荐|建议|选择|意见)")

GROUP_SUBJECTS = re.compile(r"^(?:(?:我|我们)?(?:把|将)\s*)?([\w -]{2,13}?)(?:和|与|以及|、)([\w -]{2,13}?)(?=的|里|内|都|各|均)")

DISTRIBUTE = re.compile(r"(?:都|均|各自|各).{0,18}(?:录|记|写|填|确认|核实|为|是|装)")

OBJECT_NOUN = re.compile(r"^(.{1,15}?)(?:这|那|另一)(?:一)?[" + CATEGORIES + r"]([\u4e00-\u9fff]{0,5})$")
QUESTION_OWNER = re.compile(r"^([\w-]{1,16}?)(?:的)?(?:这|那)(?:一)?[" + CATEGORIES + r"]")
OWNER_HEAD = re.compile(r"^(?:的)?(?:(?:这|那)(?:一)?[" + CATEGORIES + r"])?(?:的)?")
IDENTIFIER = re.compile(r"^(?:机身)?(?:铭牌|底标|底部标签|机身标签|型号标签|标签|便签|型号|货号|款号)")
AFFIRM_IDENTIFIER = re.compile(r"(?:(?:已经|重新|现在|后来|刚刚|刚|已|再)?(?:确认|确定|查明|核实|核对|复核|"
                               r"登记|标注|标明|标示|标为|标成|标的是|显示|写|记|改成|改为|更正为|对应|是|为))"
                               r"(?:过|了|的|为|是|作|着|写|有|[:：]|\s)*$")


class QuestionOwners:
    """Evidence for places named as distinct grammatical subjects in this buyer turn."""
    def __init__(self,catalogue,turns,*,require_assignment=True):
        self.catalogue=catalogue
        self.proven={}
        candidates=set()
        for m in SENTENCE.finditer(turns[-1]):
            if m[0].strip().endswith(("?","？")):
                name=QUESTION_OWNER.match(ORD_REFERENCE.sub("",compact(m[0])))
                if name and not TAG_DENY.search(name[1]) and not ORDINAL.match(name[1]):
                    candidates.add(name[1])
        self.names=()
        if not 2<=len(candidates)<=8 or any(a!=b and a.startswith(b) for a in candidates for b in candidates):
            return
        declarations=[fragment.strip() for turn in turns for m in SENTENCE.finditer(turn)
                      if not m[0].strip().endswith(("?","？")) for fragment in re.split(r"[,，]",norm(m[0]))]
        if not require_assignment:
            grounded={name for name in candidates if any(t.startswith(name) for t in declarations)}
            if len(grounded)>=2:self.names=tuple(sorted(grounded))
            return
        if all(any(t.startswith(name) for t in declarations) for name in candidates):
            # Activation needs at least one explicit owner/identifier assignment.
            if any(self.event(t,name) is not None for name in candidates for t in declarations):
                self.names=tuple(sorted(candidates))

    def event(self,fragment,name):
        if not fragment.startswith(name):
            return
        rest=OWNER_HEAD.sub("",fragment[len(name):],count=1).strip(" 。；;")
        marker=IDENTIFIER.match(rest)
        predicate=rest[marker.end():] if marker else rest
        hits=self.catalogue._dialogue_mentions(predicate)
        if any(rx.search(predicate) for rx in (UNCERTAIN, NEG, WITHDRAW, MODEL_HYPOTHESIS, MODEL_GUESS, UNCONFIRMED_SELECTION)):
            # A nested accessory can have its own model. Only a predicate on the
            # named object itself or its own identity mark can withdraw its SKU.
            if marker or re.match(r"^(?:原先|之前|现在|已经|已|仍然|仍|也)?(?:不|未|没|可能|暂|撤回|作废|取消)",predicate):
                return Binding("withdrawn") if WITHDRAW.search(predicate) else Binding("tentative")
            return
        if len(hits)!=1:
            return
        a,b,keys=hits[0]
        if (len(keys)==1 and not _has_extension(predicate,a,b) and not predicate[b:].strip()
                and AFFIRM_IDENTIFIER.fullmatch(predicate[:a].strip())):
            return Binding("confirmed",next(iter(keys)))

    def observe(self,sentence,ledger,before):
        for name in self.names:
            evidence=None
            for f in re.split(r"[,，]",norm(sentence)):
                event=self.event(f.strip(),name)
                if event is not None:evidence=event
            if evidence is not None:
                self.proven[name]=evidence
            elif name in self.proven and before.get(name)!=ledger.objects.get(name):
                # The existing register also handles split assignments such as
                # a buyer reading a location's label, then stating its SKU. A
                # fresh event on this exact owner supersedes the earlier one.
                self.proven.pop(name)
            if name in self.proven:
                ledger.remember(name,self.proven[name])

UNCERTAIN_SUBJECT = re.compile(r"^(.{1,15}?(?:这|那|另一)(?:一)?[" + CATEGORIES + r"])(?:.{0,5})?(?:可能|暂记|待确认|没确定|没有确认)")

RECIPIENT = re.compile(r"^(.{1,10}?)(?:那|这)(?:一)?(?:份|款|件|套|台)(?:我|我们)(?:已经|也|决定|确认|确定)*(?:选|挑|买)(?:了|定)?\s*$")

OWN_INTENT = re.compile(r"(?:我|我们)(?:自己)?(?:准备|打算|已|已经|明确|自己|决定|确定)*(?:买|改买|佩戴|使用|定的是)|"
                        r"(?:我家|家里).{0,12}(?:确定是|选定|挑的)|(?:我|我们).{0,10}(?:确认|核实).{0,6}的是")

def object_name(text, category=""):
    label = base_object_name(text)
    if m := OBJECT_NOUN.fullmatch(label):
        noun = m[2]
        # Only a classifier or its documented product type can describe the
        # existing object; a possessive noun phrase denotes a separate owner.
        if not noun or ("的" not in noun and compact(category).endswith(noun)):
            return m[1]
    return label

class Register(BaseRegister):
    def referent(self, text):
        text = ORD_REFERENCE.sub("", compact(text))
        ordinal = ORDINAL.match(text)
        if ordinal:
            exact = object_name(ordinal[0])
            if exact in self.objects:
                return exact
            n = int(ordinal[1]) if ordinal[1].isdigit() else NUM[ordinal[1]]
            if n <= len(self.order) and not any(label.startswith("#") for label in self.order):
                return self.order[n - 1]
        matches = []
        for label in self.objects:
            aliases = {label}
            # Parallel labels can share a generic noun. A shorter spoken form
            # must preserve the distinguishing prefix and remain unique.
            for other in self.objects:
                if label==other:
                    continue
                size=0
                for lchar,rchar in zip(reversed(label),reversed(other)):
                    if lchar!=rchar:
                        break
                    size+=1
                if size and len(label)-size>=2:
                    stem=label[:-size]
                    aliases.update((stem,stem+label[-1]))
            loc = LOCATIVE.search(label)
            if loc:
                aliases.add(loc[0])
            for alias in aliases:
                if text.startswith(alias):
                    matches.append((len(alias), label))
        if not matches:
            return None
        strongest = max(n for n, _ in matches)
        winners = {k for n, k in matches if n == strongest}
        return next(iter(winners)) if len(winners) == 1 else None

    def local_label(self, text):
        if label := self.referent(text):
            return label
        clean = compact(text)
        matches = {label for label in self.objects if not label.startswith("#") and label in clean}
        return next(iter(matches)) if len(matches)==1 else None

    def read(self, sentence, *, current=False):
        if sentence.rstrip().endswith(("?", "？")):
            return
        text = norm(sentence).strip("。；; ")
        names = GROUP_SUBJECTS.match(text)
        if names and DISTRIBUTE.search(text) and not (UNCERTAIN.search(text) or NEG.search(text)):
            hits = self.catalogue._dialogue_mentions(text)
            if len(hits)==1 and len(hits[0][2])==1 and not _has_extension(text,*hits[0][:2]):
                labels = tuple(object_name(s) for s in names.groups())
                if len(set(labels))==2 and not any(TAG_DENY.search(label) for label in labels):
                    for label in labels:
                        self.remember(label,Binding("confirmed",next(iter(hits[0][2]))))
                    return
        pending = None
        for fragment in re.split(r"[,，、]", norm(sentence).strip("。；;？！?! ")):
            fragment = fragment.strip()
            if not fragment:
                continue
            hits = self.catalogue._dialogue_mentions(fragment)
            keys = set().union(*(ids for _, _, ids in hits)) if hits else set()
            legal = (len(keys) == 1 and not any(_has_extension(fragment, a, b) for a, b, _ in hits))
            sku = next(iter(keys)) if legal else None
            prefix = fragment[:hits[0][0]] if hits else fragment
            if sku:
                title = compact(self.catalogue.products[sku]["name"])
                brand = re.search(r"(?:是|为|选)\s*([a-z\u4e00-\u9fff]{2,12})\s*$",prefix)
                if brand and compact(brand[1]) in title:
                    prefix = prefix[:brand.start(1)]
            if sku and (recipient:=RECIPIENT.fullmatch(prefix)) and not UNCERTAIN.search(fragment) and not NEG.search(fragment):
                self.remember(compact(recipient[1]),Binding("confirmed",sku))
                continue
            # A mention belongs to its speaker. Choosing it later is a separate event.
            if MODEL_OWNER.search(prefix) and SPEECH.search(prefix) and not (OWN_CHOICE.search(prefix) or OWN_INTENT.search(prefix)):
                self.reported = sku
                self.report_pending = True
                if current:
                    self.personal_event = True
                pending = None
                continue
            tentative = bool(UNCERTAIN.search(fragment) or WITHDRAW.search(fragment) or NEG.search(fragment) or MODEL_GUESS.search(fragment)
                             or MODEL_HYPOTHESIS.search(fragment) or UNCONFIRMED_SELECTION.search(fragment))
            binding = (Binding("confirmed", sku) if sku and not tentative else
                       Binding("withdrawn") if WITHDRAW.search(fragment) else Binding("tentative", candidates=tuple(sorted(keys))))
            selected_label = self.local_label(prefix) if ID_CUE.search(fragment) or any(t in fragment for t in ("底标","底盖")) else self.referent(prefix)
            if not selected_label and not hits and (uncertain := UNCERTAIN_SUBJECT.search(fragment)):
                selected_label = object_name(uncertain[1])
            match = ASSIGN.fullmatch(prefix.strip()) if hits else None
            deictic = bool(pending and (CONTINUED_ASSIGNMENT.fullmatch(prefix) or re.fullmatch(
                r"(?:那|这)(?:台|件|只)(?:应|应该)?(?:改为|改成|是)\s*",prefix)))
            if deictic:
                selected_label = pending
            elif hits and match:
                label = match[1].strip()
                cleaned = NAME.fullmatch(label)
                if cleaned and not TAG_DENY.search(label):
                    category = self.catalogue.products[sku]["facts"][0]["category"] if sku else ""
                    named = object_name(cleaned[1], category)
                    if selected_label is None or self.referent(named) != selected_label:
                        selected_label = named
                    elif named != selected_label and not ORDINAL.match(compact(label)):
                        # A different noun inside an object's description can
                        # have its own SKU; it cannot silently replace the parent.
                        if named not in {m[0] for m in LOCATIVE.finditer(selected_label)}:
                            selected_label = named
            if not selected_label and pending and (tentative or hits and (
                    CONTINUED_ASSIGNMENT.fullmatch(prefix) or re.fullmatch(r"(?:那|这)(?:台|件|只)(?:应|应该)?(?:改为|改成|是)\s*", prefix))):
                selected_label = pending
            if selected_label:
                if (tentative and (hits or ID_CUE.search(fragment) or not requirements(fragment,self.catalogue))
                        or hits and (match or pending == selected_label)):
                    self.remember(selected_label, binding)
                pending = selected_label if ID_CUE.search(fragment) or tentative or any(t in fragment for t in ("底标","底盖")) else None
                continue
            pending = None
            if tentative and (ASKER.search(fragment) or re.search(r"选择|决定|两台|两款|两个", fragment)):
                self.buyer = binding
                self.report_pending = False
                self.personal_event |= current
            elif sku and (OWN_CHOICE.search(prefix) or OWN_INTENT.search(prefix) or ADOPT.search(prefix) or
                          (not prefix.strip() and fragment[hits[-1][1]:].strip() == "")):
                self.buyer = binding
                self.report_pending = False
                self.personal_event |= current
            elif (ASKER.search(fragment) or re.search(r"我(?:还是|仍然|仍)买",fragment)) and (
                    RETAIN.search(fragment) or re.search(r"(?:之前|原先|原来|先前)(?:选|挑|定|看中)的$",fragment)):
                self.report_pending = False
                self.personal_event |= current
            elif ADOPT.search(fragment):
                self.buyer = Binding("confirmed", self.reported) if self.reported and not tentative else UNKNOWN
                self.report_pending = False
                self.personal_event |= current

class ScopedObjectIdentity(BaseIdentity):
    def final_owner_answer(self,commerce,route,payload,reply):
        admitted=admitted_public_turns(self.catalogue,route,payload)
        if not admitted:return reply
        turns,_=admitted
        messages=payload.get("messages",payload.get("history",()))
        if any(SECRET.search(t) for t in turns) or any(m["role"]!="user" and any(rx.search(m["content"])
                for rx in (PRIVATE,ORDER_REFERENCE,SECRET)) for m in messages):
            return reply
        olds=reply.get("parts") or [reply]
        if any(p.get("topic") not in {"public_specification","specification","specs","general","unknown","product"}
               or any(not c["id"].startswith("PUBLIC/") for c in p.get("citations",[])) for p in olds):
            return reply
        # Distinct grounded names rule out the global SKU even when their
        # affirmative assignments cannot be parsed. This test is independent
        # of how the upstream router obtained or retained the answer.
        owners=QuestionOwners(self.catalogue,turns,require_assignment=False)
        if not owners.names:return reply
        final=[m[0].strip() for m in SENTENCE.finditer(turns[-1]) if m[0].strip()]
        asks=[s for s in final if s.endswith(("?","？"))]
        if not 2<=len(asks)<=8:return reply
        ledger=Register(self.catalogue)
        for name in owners.names:ledger.remember(name,UNKNOWN)
        history=[m[0] for t in turns[:-1] for m in SENTENCE.finditer(t) if not m[0].strip().endswith(("?","？"))]
        history.extend(final[:final.index(asks[0])])
        for s in history:
            before=ledger.objects.copy()
            ledger.read(s)
            owners.observe(s,ledger,before)
        changed=self.catalogue._instance_scopes(self.physical_premises(history))
        history_rules=[r for s in history for r in requirements(s,self.catalogue)]
        trailing=final[final.index(asks[0]):]!=asks
        aligned=len(olds)==len(asks)
        results=[]
        edited=not aligned
        for i,raw in enumerate(asks):
            name=QUESTION_OWNER.match(ORD_REFERENCE.sub("",compact(raw)))
            key=name[1] if name and name[1] in owners.names else None
            old=olds[i] if aligned else None
            clarify=self.catalogue._reply("clarify","请确认这一项所指商品的型号。",missing=["product_id"])
            if not key:
                results.append(old if old is not None else clarify)
                continue
            binding=ledger.objects[key]
            sku=binding.sku
            if not sku:
                part=clarify
            elif asks_actual_contents(raw) or PHYSICAL.search(raw) or ACTUAL.search(raw) or sku in changed:
                part=self.catalogue._reply("uncovered","请核对该件实物的记录或测量结果。",sku)
            else:
                refs=(old or {}).get("citations",[])
                local=requirements(raw,self.catalogue)
                def own(ref):
                    row=self.catalogue.docs.get(ref["id"].removeprefix("PUBLIC/"))
                    return (row is not None and row["product_id"]==sku and
                            self.catalogue.evidence(ref["id"],ref.get("version"))==ref and
                            all(rule.permits(self.catalogue,row) for rule in local))
                if (refs and old.get("facts",{}).get("public_product_id")==sku and all(own(c) for c in refs)):
                    part=old
                elif trailing or history_rules:
                    # A previous source or condition might belong to this
                    # specific object. Never synthesize a fresh nominal value
                    # when the old answer cannot prove the owner's source.
                    part=self.catalogue._reply("uncovered","缺少对应此商品和所选口径的资料。",sku)
                else:
                    part=self.catalogue._single(norm(raw),sku,scope_source=norm(raw),changed_item=changed)
                    if part.get("citations") and not all(own(c) for c in part["citations"]):
                        part=self.catalogue._reply("uncovered","资料无法证明这一项的商品与属性。",sku)
            results.append(part)
            edited |= old!=part
        if not edited:return reply
        answer=commerce._public_catalogue_response(dict(facts={},parts=results))
        if route=="/api/commerce/knowledge":answer.update(decision="multi_scope",strategy="rules")
        return answer

    def answer(self, commerce, route, payload, original):
        baseline = super().answer(commerce, route, payload, original)
        inherited = baseline if baseline is not None else original
        amended = self.scoped_answer(commerce, route, payload, inherited)
        return amended if amended is not None else baseline

    def physical_premises(self, premises):
        retained = []
        for sentence in premises:
            for fragment in re.split(r"[,，。；;]", norm(sentence)):
                fragment = fragment.strip()
                hits = self.catalogue._dialogue_mentions(fragment)
                if len(hits) == 1:
                    a, b, owners = hits[0]
                    refers_to_model = re.fullmatch(r"(?:那|这)(?:台|件|只|款)(?:的)?(?:型号|货号|款号)?"
                                                   r"(?:应|应该|现在|要)?(?:更正为|改为|改成)\s*",fragment[:a])
                    if (len(owners) == 1 and (SELECT_DECLARATION.fullmatch(fragment[:a]) or refers_to_model) and
                            not fragment[b:].strip() and not _has_extension(fragment, a, b)):
                        # The buyer chose a different complete SKU. Physical
                        # component changes in every other clause still apply.
                        continue
                retained.append(fragment)
        return retained

    def scoped_answer(self, commerce, route, payload, original):
        admitted = admitted_public_turns(self.catalogue, route, payload)
        if not admitted:
            return
        turns, _ = admitted
        messages = payload.get("messages", payload.get("history", ()))
        contracts = getattr(self.catalogue,"semantic_contracts",None)
        if (len(turns) < 2 and contracts is None or any(SECRET.search(t) for t in turns)
                or any(m["role"] != "user" and any(rx.search(m["content"]) for rx in (PRIVATE, ORDER_REFERENCE, SECRET))
                       for m in messages)):
            return
        old = original.get("parts") or [original]
        listed_price = any(p.get("topic")=="price" for p in old)
        if any(p.get("topic") not in {"public_specification", "specification", "specs", "general", "unknown", "product","price"}
               or any(not c["id"].startswith("PUBLIC/") for c in p.get("citations", [])) for p in old):
            return
        ledger = Register(self.catalogue)
        named_owners=QuestionOwners(self.catalogue,turns)
        for name in named_owners.names:
            ledger.remember(name,UNKNOWN)
        history = [dict(role="user", content=t) for t in turns[:-1]]
        scopes = Scopes()
        def learn(sentence, current):
            before = ledger.objects.copy()
            ledger.read(sentence,current=current)
            named_owners.observe(sentence,ledger,before)
            for name,binding in ledger.objects.items():
                if before.get(name)!=binding:
                    scopes.clear(("object",name))
            target = ledger.local_label(sentence)
            mentions = self.catalogue._dialogue_mentions(norm(sentence))
            ids = set().union(*(keys for _,_,keys in mentions))
            for clause in re.split(r"[,，]",sentence):
                rules = requirements(clause,self.catalogue)
                if not rules:
                    continue
                local = ledger.local_label(clause)
                owner = local or target
                if owner:
                    scope_key = ("object",owner)
                elif len(ids)==1:
                    scope_key = ("sku",next(iter(ids)))
                elif not current and ledger.buyer.sku and not ledger.report_pending:
                    scope_key = ("sku",ledger.buyer.sku)
                elif len(ledger.objects)==1:
                    scope_key = ("object",next(iter(ledger.objects)))
                elif current and ledger.buyer.sku and not ledger.objects and not ledger.report_pending:
                    scope_key = ("sku",ledger.buyer.sku)
                elif re.search(r"都|均|所有|统一",clause) or (current and all(r.kind=="document" for r in rules)
                        and re.match(r"^(?:这次|现在|请)?(?:只|仅)?(?:按|照|依据|参照)",norm(clause).strip())):
                    scope_key = None
                else:
                    # A historical source with no identifiable owner cannot
                    # establish a shared source for future named questions.
                    scopes.uncertain.update(ledger.objects)
                    continue
                for rule in rules:
                    scopes.add(scope_key,rule)
        for prior in turns[:-1]:
            for m in SENTENCE.finditer(prior):
                if not m[0].rstrip().endswith(("?","？")):
                    learn(m[0],False)
        final = turns[-1]
        blocks = [m[0].strip() for m in SENTENCE.finditer(final) if m[0].strip()]
        positions = [n for n, text in enumerate(blocks) if text.endswith(("?", "？"))]
        if not positions or positions != list(range(positions[0], len(blocks))) or len(positions) > 8:
            return
        if len(old)!=len(positions) and any(p.get("citations") for p in old):
            return
        # Assembly and packing-list questions use their own component,
        # quantity and printed-revision contracts in the existing responder.
        known_contents = {sku for t in turns for _,_,keys in self.catalogue._dialogue_mentions(norm(t)) for sku in keys
                          if sku in self.catalogue.contents_products}
        if known_contents and (any(contents_inquiry(norm(b)) or any(self.catalogue._asks_contents(k,norm(b)) for k in known_contents)
                                   for b in blocks) or REVISION.search(norm(final))):
            return
        premises = blocks[:positions[0]]
        for premise in premises:
            learn(premise,True)
        changed = self.catalogue.modified_dialogue_item(history)
        changed = self.catalogue._instance_scopes(self.physical_premises(premises), previous=changed)
        parts = []
        touched = False
        for index, position in enumerate(positions):
            raw = blocks[position]
            ask = norm(raw)
            # A direct, leading SKU needs no history. Grant this additional entry
            # only to the contract verifier; legacy routes keep their old behavior.
            direct = None
            if contracts and len(raw) == len(ask):
                hits = self.catalogue._dialogue_mentions(ask)
                if (len(hits)==1 and len(hits[0][2])==1 and not ask[:hits[0][0]].strip()
                        and not _has_extension(ask,*hits[0][:2])):
                    direct = (next(iter(hits[0][2])), hits[0][1])
            label = ledger.referent(ask)
            plain = not (COMPARISON.search(ask) or sum(l in compact(ask) for l in ledger.objects)>1)
            if direct:
                owner = Binding("confirmed",direct[0])
            elif label:
                owner = ledger.objects[label]
            elif ledger.objects and ORDINAL.match(ORD_REFERENCE.sub("", compact(ask))):
                owner = UNKNOWN
            elif (ledger.personal_event or ledger.buyer != UNKNOWN or ledger.report_pending) and REQUEST_OWNER.search(ask):
                owner = UNKNOWN if ledger.report_pending else ledger.buyer
            elif ACTUAL.search(ask) and re.search(r"我(?:的|手|腕|身|家|房)",ask) and ledger.buyer.sku:
                owner = ledger.buyer
            else:
                current_history = [*history,*(dict(role="user",content=p) for p in premises)]
                confirmed, conflict = self.catalogue.dialogue_product(ask,current_history)
                if conflict and re.search(r"(?:装|带|含|用|配)(?:这|那)(?:一)?(?:块|根|张|颗|组件|配件)",ask):
                    # A component selected for this measurement is not a new
                    # product identifier. All other identity premises remain.
                    identity_context = [p for p in premises if self.catalogue._dialogue_mentions(norm(p))
                                        or not any(r.codes for r in requirements(p,self.catalogue))]
                    confirmed, conflict = self.catalogue.dialogue_product(
                        ask,[*history,*(dict(role="user",content=p) for p in identity_context)])
                owners = set(ledger.objects.values())
                if len(owners)>1 or owners and ledger.buyer.sku and owners-{ledger.buyer}:
                    confirmed=None
                if not confirmed and not conflict and not ledger.report_pending:
                    if ledger.buyer.sku and not (owners-{ledger.buyer}):
                        confirmed = ledger.buyer.sku
                    elif len(ledger.objects)==1 and len(owners)==1:
                        confirmed = next(iter(owners)).sku
                owner = Binding("confirmed",confirmed) if confirmed else None
            if (not plain or owner is None or (not direct and self.catalogue._dialogue_mentions(ask))
                    or label in scopes.uncertain and not requirements(ask,self.catalogue)):
                if len(old)==len(positions):
                    parts.append(old[index])
                else:
                    parts.append(self.catalogue._reply("clarify","请确认这项所指商品的型号。",missing=["product_id"]))
                continue
            if direct or len(turns)<2:
                restored = old[index] if len(old)==len(positions) else None
                if not restored:
                    return
                part = restored
                if (direct and not listed_price and not part.get("citations") and
                        part.get("action") in {"uncovered","clarify"}):
                    evidence = self.contract_part(raw[direct[1]:], owner.sku, ledger, turns[:-1], premises,
                                                  requirements(ask,self.catalogue), changed)
                    if evidence:
                        part = evidence
                        touched = True
                parts.append(part)
                continue
            touched = True
            local = requirements(ask,self.catalogue)
            ambiguous_sku = sum(b.sku==owner.sku for b in ledger.objects.values())>1
            subject = label
            if not subject and len(ledger.objects)==1:
                name, binding = next(iter(ledger.objects.items()))
                if binding.sku and binding.sku==owner.sku:
                    subject = name
            rules = scopes.for_question(subject,owner.sku,local,allow_sku=not ambiguous_sku)
            if listed_price and not any(r.kind=="document" and YEAR.search(r.raw) and "目录" in r.raw for r in rules):
                return
            inherited = tuple(r for r in rules if r not in local)
            if not owner.sku:
                part = self.catalogue._reply("clarify", "请确认这项所指商品的型号。", missing=["product_id"])
            elif asks_actual_contents(raw) or PHYSICAL.search(raw) or ACTUAL.search(raw):
                part = self.catalogue._reply("uncovered", "公开规格无法确认这件实物的当前状态。", owner.sku)
            else:
                context = "，".join(r.raw for r in inherited)
                part = (self.catalogue._single(ask, owner.sku, scope_source=ask, source_context=context, changed_item=changed)
                        if not listed_price and self.catalogue._is_request(ask) else self.catalogue._reply("uncovered","资料不足以确认所问属性。",owner.sku))
                if part.get("citations") and not all(
                        rule.permits(self.catalogue,self.catalogue.docs[c["id"].removeprefix("PUBLIC/")])
                        for c in part["citations"] for rule in rules):
                    part = self.catalogue._reply("uncovered","已登记的来源或工况与这条规格证据不一致。",owner.sku)
                if part["action"]=="uncovered":
                    focus = ask
                    if label and not label.startswith("#") and label in focus:
                        left,_,right = focus.partition(label)
                        if not ORD_REFERENCE.sub("",compact(left)):
                            focus=right
                    if listed_price and not literal_answer(self.catalogue,owner.sku,focus,(),changed):
                        # The request itself must name an archived catalogue
                        # property. A live price query retains the shop route.
                        return
                    literal = literal_answer(self.catalogue,owner.sku,focus,rules,changed)
                    if literal:
                        part=literal
                    elif contracts and not listed_price and not (len(old)==len(positions) and old[index].get("citations")):
                        # Read only the actual clause and its attested subject's
                        # context. Preserve previous answers and their citations.
                        start = len(label) if label and raw.startswith(label) else 0
                        evidence = self.contract_part(raw[start:],owner.sku,ledger,turns[:-1],premises,rules,changed)
                        if evidence:
                            part=evidence
                if (len(old) == len(positions) and part["action"] == "uncovered" and owner.sku not in changed
                        and old[index].get("citations") and old[index].get("facts", {}).get("public_product_id") == owner.sku
                        and not ACTUAL.search(raw)
                        and all(r.permits(self.catalogue,self.catalogue.docs[ref["id"].removeprefix("PUBLIC/")])
                                for ref in old[index]["citations"] for r in rules)):
                    part = old[index]
            parts.append(part)
        if not touched:
            return
        key = parts[-1].get("facts", {}).get("public_product_id")
        context = {k:v for k,v in original.get("context", {}).items() if k=="as_of"}
        if key:
            context["public_product_id"] = key
        result = commerce.public_shop._reply(parts, context)
        result["mode"] = {"generator": "rules", "reranker": "none"}
        if route == "/api/commerce/knowledge":
            result.update(decision="multi_scope" if len(parts)>1 else
                          "clarify_product" if parts[0]["action"]=="clarify" else "public_specification", strategy="rules")
        return result

    def contract_part(self, raw, sku, ledger, previous, premises, rules, changed):
        from catalogue_field_contracts import bound_context
        if ledger.report_pending or len(ledger.objects)>1:
            return
        context = bound_context(self.catalogue,sku,previous,premises,ledger)
        if context is None:
            return
        proof = self.catalogue.semantic_contracts.verify(sku,raw,context=context,requirements=rules,changed=changed)
        if proof["reason"] == "verified":
            row = self.catalogue.docs[proof["ref"].removeprefix("PUBLIC/")]
            return self.catalogue._render_fields(sku, {row["field"]:[row]})
