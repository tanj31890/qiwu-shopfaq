"""Read-only, model-independent candidate observation for anonymous catalogue dialogue."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from threading import Lock

from catalogue_contents import REVISION, asks_actual_contents
from catalogue_reading import CatalogueConstraints
from inquiry_parts import (MODEL_GUESS, MODEL_HYPOTHESIS, MODEL_OWNER, REQUEST_VERB, STRONG_QUESTION,
                           UNKNOWN_MODEL_IDENTITY, UNCONFIRMED_SELECTION, _hide_reported_quotes,
                           active_customer_text, model_identity_request, turn_spans)
from product_guidance import norm
from public_catalog import ARTICLE_REFERENCE, IDENTITY_RESET, _has_extension
from public_scope_shadow import ORDER_REFERENCE, PRIVATE, admitted_public_turns, compact, fingerprint


VERSION = "public-candidate-plan-v1"
CARD_LIMIT = 8
PART_LIMIT = 8
TRIM = " \t\r\n,，。；;？！?!：:"
PUNCT = re.compile(r"[,，。；;？！?!\r\n]")
CODE = re.compile(r"(?<![a-z0-9.-])[a-z0-9]+(?:[.-][a-z0-9]+)*(?![a-z0-9.-])")
ORDERED = re.compile(r"(?:第([一二两三四五六七八1-8])(?:个|件|款|支|台|盒|种|套|项)|"
                     r"(前|后)(?:[面边头]?(?:那|这|一)(?:个|件|款|支|台|种|套)|者)|(?:最后|最末)(一(?:个|件|款|支|台|种)))")
DEFERRED = re.compile(r"暂缓|待定|先保留|先放着|稍后|以后再|先不(?:查|看|问|用)|暂时不(?:查|看|问|用)")
LOCATION = re.compile(r"(?P<label>(?:[a-z0-9]{1,5}|[甲乙丙丁戊己庚辛壬癸左右前后东西南北上下])\s*"
                      r"[\u4e00-\u9fff]{1,5}?)(?:对应的?(?:商品|设备|型号)?|(?:放|摆|装|记|登记)(?:着|的|为|的是)|"
                      r"用的是|的是|是|为|[:：])\s*$")
ASSIGN_LABEL = re.compile(r"^(?:在)?(?P<label>[a-z0-9\u4e00-\u9fff][a-z0-9\u4e00-\u9fff -]{1,9}?)"
                          r"(?:对应|放着|摆着|写着|标的是|用的是|的是|是|为|[:：])\s*$")
NUMERALS = dict(zip("一二三四五六七八", range(1, 9)), 两=2)
DOUBT = re.compile(r"拿不准|说不准|分不清|不确定.{0,10}(?:哪|型号)|没(?:有)?(?:抄|核|看清).{0,5}(?:型号|货号|款号|盒标)|"
                   r"等.{0,5}确定.{0,8}哪款|(?:型号|款号|货号|盒标).{0,5}(?:作废|没核|不清|未确认)")
RESET = re.compile(r"(?:刚才|前面|上面|之前|上次|那条|这条).{0,8}(?:作废|撤回|删掉|划掉|记错|报错)")
CHANGE_TO = re.compile(r"(?:更正(?:为|成)?|改成|改为|改查|改问|换查|实际是|核实是|确认为|查的是|只选|选定)\s*")
SKIP = re.compile(r"(?:不再|不用|不必|先别|不要)(?:再)?(?:查|问|管|看|录)|(?:取消|撤回|作废|删掉|划掉|移除)(?:了)?\s*$|"
                  r"^(?:我)?(?:不问|不查|不是问|不是说)|(?:先不用管|先不管|就算了)$")
QUESTION = re.compile(r"哪(?:个|项|款|档|些|几|种|家|一)|什么|怎样|几(?:根|只|种|把|件|条|个|套|档)|"
                      r"在不在|还在吗|能否|是否|是.{1,25}还是|[呢吗么]\s*$")
COMMAND = re.compile(r"(?:^|帮我|给我|请|再|先|也|还要|想|需要|麻烦)(?:记录|登记|列出|列明|填(?:上|写)?|录(?:入)?|写(?:下|上)?)"
                     r"|(?:录|填|记|写)(?:一下|下来|上去)$")
COMMAND_OBJECT = re.compile(r"型号|货号|资料|尺寸|款式|配置|类型|成分|配方|材质|名称|范围|标准|数值|数量|规格")
SETUP_ONLY = re.compile(r"^(?:我|我们|先|再|继续|请|本次|这次|现在|仍然|还是|改|只|就|先后|仅|要|想|拿|做|用|查|看|核|按|选|定|问|确认|核对|改核)*"
                        rf"(?:{ORDERED.pattern})(?:做(?:换算|核对)|为准)?$")
PENDING_DECISION = re.compile(r"等.{0,6}(?:决定|确定|确认|选定)|(?:没|未|还在)(?:有)?决定|暂不确定")
CONTEXT_OBJECT = re.compile(r"(?:那|这|一)(?:栏|列|页|行|份表)|送检单|登记表|申请表")
FOLLOW_ON = re.compile(r"(?:再问|另问|还想问|以及|并且)")
MANUAL = re.compile(r"原厂|出厂|厂标|原配|标配|额定|官网|厂家|厂商|指南|资料|手册|清单|规格表|尺码表|标称")
PHYSICAL = re.compile(r"实测|我(?:买到|具体买到|实际|换上|装上|车上|车架上)|(?:换|装)(?:进|上|进去|上去)(?:来|去)?的|当前.{0,5}(?:袋|盒|实物)|"
                      r"(?:这|那)(?:一)?(?:件|份|瓶|套|对|根|支|个).{0,5}(?:实测|实际|剩)|"
                      r"(?:手头|手里|手上|换上|混出|拆出|丢掉|别人配|改装后|换装后|维修后|替换后)")
SECRET = re.compile(r"(?:密码|密钥|口令|验证码|token|api[-_ ]?key|authorization|credential|passw(?:or)?d)"
                    r"\s*[：:=]|\b(?:basic|bearer)\s+\S+|\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.", re.I)
FIELD_INTRO = re.compile(r"^(?:(?:请问|我想知道|想核对|这台|这款|这件|该款|该型号|官方|官网|原厂|厂家|厂商|"
                         r"规格(?:中|里|上)?|指南中|手册中|资料中|说的|给|的))*")
FIELD_END = re.compile(r"(?:又|究竟|到底)?(?:是|为)?(?:多少|什么|哪些|几多)(?:呢)?$")
BOUND_MODIFIERS = ("最大", "最小", "最高", "最低", "额定", "标称")


def text_terms(text):
    normalized = norm(text)
    result = set(re.findall(r"[a-z0-9]+", normalized))
    for run in re.findall(r"[\u3400-\u9fff]+", normalized):
        result.update(run[i:i + 2] for i in range(len(run) - 1))
    return result


def spans(text):
    """Return actual asks with original offsets. Leading premises remain available to bind them."""
    visible = _hide_reported_quotes(text)
    parts = []
    pending = None
    for span in turn_spans(visible):
        if span.kind == "inactive":
            pending = None
            continue
        raw = visible[span.start:span.end]
        body = raw.strip(TRIM)
        if not body or SKIP.search(body) or SETUP_ONLY.fullmatch(body) or PENDING_DECISION.search(body):
            pending = None
            continue
        asks = (STRONG_QUESTION.search(body) or QUESTION.search(body) or "?" in raw or "？" in raw
                or COMMAND.search(body) and (COMMAND_OBJECT.search(body) or len(body) >= 7)
                or REQUEST_VERB.search(body) and COMMAND_OBJECT.search(body))
        if not asks:
            if re.search(r"[。;；!！?？]\s*$", raw):
                pending = None
            continue
        # A command can introduce the next predicate ("请核对某一栏，…多少？").
        # Its object is context unless a sentence end closes the command.
        closed = bool(re.search(r"[。;；!！?？]\s*$", raw)) or span.end == len(text)
        start = span.start + raw.index(body)
        if not closed and not (STRONG_QUESTION.search(body) or QUESTION.search(body)):
            if COMMAND_OBJECT.search(body) and not CONTEXT_OBJECT.search(body):
                pending = start
            continue
        end = start + len(body)
        left = start if pending is None else pending
        pending = None
        for joint in FOLLOW_ON.finditer(body):
            a = body[:joint.start()]
            b = body[joint.end():]
            if (STRONG_QUESTION.search(a) or QUESTION.search(a)) and (STRONG_QUESTION.search(b) or QUESTION.search(b)):
                parts.append((left, start + joint.start()))
                left = start + joint.end()
        parts.append((left, end))
    return parts


@dataclass(frozen=True)
class Identity:
    choices: tuple = ()
    product: str | None = None
    labels: tuple = ()

    @property
    def state(self):
        return "confirmed" if self.product else "ambiguous" if self.choices else "unknown"


class PublicCandidatePlan:
    def __init__(self, catalogue, log=None):
        self.catalogue = catalogue
        self.log = Path(log).resolve() if log is not None else None
        if self.log is not None and self.log.suffix.lower() != ".jsonl":
            raise ValueError("候选计划应使用独立的 JSONL 文件")
        if self.log is not None:
            self.log.parent.mkdir(parents=True, exist_ok=True)
        if self.log is not None and self.log.exists() and self.log.stat().st_size:
            with self.log.open("rb") as stream:
                if json.loads(stream.readline(1 << 20)).get("schema") != VERSION:
                    raise ValueError("候选计划日志格式不同")
        if self.log is not None:
            self.log.touch(exist_ok=True)
        self.lock = Lock()
        self.lexicon = {}
        self.titles = {}
        for key, product in catalogue.products.items():
            self.titles[key] = text_terms(product["name"] + " " + product.get("family", ""))
            for row in product["facts"]:
                labels = " ".join((row["label"], *row.get("field_aliases", ())))
                self.lexicon[row["id"]] = (text_terms(labels), text_terms(row.get("source_section", "")))

    def mentions(self, text):
        found = list(self.catalogue._dialogue_mentions(text))
        for match in CODE.finditer(text):
            code = match[0]
            owners = self.catalogue.article_models.get(code)
            if not owners or any(a <= match.start() and match.end() <= b for a, b, _ in found):
                continue
            clause = PUNCT.split(text[:match.start()])[-1] + " " + PUNCT.split(text[match.end():], 1)[0]
            terms = text_terms(clause) - {code, "the", "edition", "standard"}
            nearby = set()
            for key in owners:
                overlap = self.titles[key] & terms
                # A model number in a measurement is not an identity. Require
                # a name fragment or an explicit article heading for bare codes.
                if len(overlap) >= 2 or any(len(word) >= 3 and word.isascii() and not word.isdigit() for word in overlap):
                    nearby.add(key)
            if nearby or re.search(r"(?:货号|型号|款号|品号)\s*(?:是|为)?\s*$", text[:match.start()]):
                found.append((match.start(), match.end(), nearby or owners))
        return sorted(found, key=lambda item: item[0])

    def bind(self, state, text):
        q = active_customer_text(norm(text))
        if not q:
            return state
        hits = self.mentions(q)
        changes = list(CHANGE_TO.finditer(q))
        if changes and (new := [h for h in hits if h[0] >= changes[-1].end()]):
            hits = new
            q = q[changes[-1].end():]
            hits = self.mentions(q)
        choices = tuple(dict.fromkeys(frozenset(keys) for _, _, keys in hits))
        uncertain = (UNKNOWN_MODEL_IDENTITY.search(q) or DOUBT.search(q) or MODEL_GUESS.search(q)
                     or UNCONFIRMED_SELECTION.search(q.strip(TRIM)))
        if (uncertain or any(_has_extension(q, a, b) for a, b, _ in hits) or
                model_identity_request(q, self.mentions) is None):
            return Identity(choices or state.choices)
        if (not hits and (RESET.search(q) or IDENTITY_RESET.search(q) or ARTICLE_REFERENCE.search(q))):
            return Identity()
        if hits:
            key = self.catalogue._buyer_subject(q)
            if not key and len(choices) == 1 and len(choices[0]) == 1:
                prefix = PUNCT.split(q[:hits[0][0]])[-1]
                suffix = PUNCT.split(q[hits[0][1]:], 1)[0]
                third_party = re.search(r"(?:是|属于|归).{0,3}(?:朋友|同事|别人|家人|同学)的", suffix)
                if not (MODEL_OWNER.search(prefix) or third_party or MODEL_HYPOTHESIS.search(q) or
                        re.search(r"(?:示例|举例|假设|不是|先前|之前|曾经).{0,16}$", prefix)):
                    key, = choices[0]
            labels = []
            for start, _, keys in hits:
                lead = PUNCT.split(q[:start])[-1]
                assignment = LOCATION.search(lead) or ASSIGN_LABEL.fullmatch(lead.strip())
                if assignment and len(keys) == 1:
                    label = re.sub(r"\s+", "", assignment["label"])
                    if not re.search(r"我|型号|货号|这款|那款|候选|可能|听说", label):
                        labels.append((label, next(iter(keys))))
            if len(choices) > 1:
                # Keep only one-to-one labels that the buyer explicitly paired
                # with different products in this statement.
                bindings = {}
                for label, owner in labels:
                    bindings.setdefault(label, set()).add(owner)
                labels = [(k, next(iter(v))) for k, v in bindings.items() if len(v) == 1]
                labels = tuple(labels) if len({owner for _, owner in labels}) >= 2 else ()
                state = Identity(choices, key, labels)
            elif choices[0] in state.choices and not changes:
                state = Identity(state.choices, key, state.labels)
            else:
                state = Identity(choices, key)
        # Numbered introductions enumerate available goods. Only a later
        # selector can choose between them ("first A, second B" is no choice).
        selector_start = hits[-1][1] if len(choices) > 1 else 0
        mentioned_selectors = list(ORDERED.finditer(q, selector_start))
        selectors = []
        for match in mentioned_selectors:
            clause = PUNCT.split(q[:match.start()])[-1] + match[0] + PUNCT.split(q[match.end():], 1)[0]
            if not (SKIP.search(clause) or DEFERRED.search(clause)):
                selectors.append(match)
        if selectors and state.choices:
            ordinal = selectors[-1]
            index = (int(ordinal[1]) if ordinal[1] and ordinal[1].isascii() else NUMERALS.get(ordinal[1], 0)) - 1
            if not ordinal[1]:
                index = 0 if ordinal[2] == "前" else len(state.choices) - 1
            if 0 <= index < len(state.choices) and len(state.choices[index]) == 1:
                return Identity(state.choices, next(iter(state.choices[index])), state.labels)
            return Identity(state.choices, labels=state.labels)
        if mentioned_selectors and not selectors:
            return Identity(state.choices, labels=state.labels)
        if not hits and state.labels:
            named = set()
            for clause in PUNCT.split(q):
                if SKIP.search(clause) or DEFERRED.search(clause):
                    continue
                compact_clause = re.sub(r"\s+", "", clause)
                hits_here = [(label, owner) for label, owner in state.labels if label in compact_clause]
                named.update(owner for label, owner in hits_here if not any(
                    label != other and label in other for other, _ in hits_here))
            if named:
                return Identity(state.choices, next(iter(named)) if len(named) == 1 else None, state.labels)
        return state

    def candidates(self, key, request, premise):
        rows = self.catalogue.products[key]["facts"]
        requested, context = text_terms(request), text_terms(premise)

        def order(row):
            label, section = self.lexicon[row["id"]]
            score = 4 * len(requested & label) + 2 * len(requested & section) + len(context & label)
            return -score, row["id"]

        refs = []
        for row in sorted(rows, key=order)[:CARD_LIMIT]:
            ref = "PUBLIC/" + row["id"]
            if self.catalogue.evidence(ref, self.catalogue.version):
                refs.append(ref)
        return refs

    def plan(self, route, payload):
        admitted = admitted_public_turns(self.catalogue, route, payload)
        if admitted is None:
            return
        turns, selected = admitted
        raw = payload.get("messages", payload.get("history", []))
        if any(SECRET.search(t) for t in turns) or any(
                item["role"] != "user" and (PRIVATE.search(item["content"]) or ORDER_REFERENCE.search(item["content"])
                                            or SECRET.search(item["content"])) for item in raw):
            return
        state = Identity()
        for turn in turns[:-1]:
            state = self.bind(state, turn)
        if not state.choices and selected and len(turns) == 1:
            state = Identity((frozenset((selected,)),), selected)
        final = turns[-1]
        ranges = spans(final)
        if not ranges and not self.mentions(norm(final)) and not state.choices:
            return
        parts = []
        last = 0
        if len(ranges) <= PART_LIMIT:
            for start, end in ranges:
                premise, ask = final[last:start], final[start:end]
                state = self.bind(state, premise)
                state = self.bind(state, ask)
                own = asks_actual_contents(ask) or PHYSICAL.search(ask) or (
                    not MANUAL.search(ask) and PHYSICAL.search(premise))
                refs = self.candidates(state.product, ask, premise) if state.product and not own else []
                terms = text_terms(ask + " " + premise)
                identifiable_field = any(terms & self.lexicon[ref.removeprefix("PUBLIC/")][0] for ref in refs)
                scope = ("physical" if own else "public" if state.product and (MANUAL.search(ask + premise)
                         or identifiable_field) else "uncertain")
                context_spans = []
                for span in turn_spans(_hide_reported_quotes(premise)):
                    fragment = premise[span.start:span.end].strip(TRIM)
                    if fragment and span.kind != "inactive" and not SKIP.search(fragment):
                        context_spans.append(dict(start=last+span.start, end=last+span.end))
                parts.append(dict(start=start, end=end, product_id=state.product, identity=state.state,
                                  scope=scope, candidate_refs=refs, support="not_evaluated", premises=context_spans))
                if state.product:
                    for label, owner in sorted(state.labels, key=lambda pair: -len(pair[0])):
                        if owner == state.product:
                            pattern = r"\s*".join(re.escape(ch) for ch in label)
                            prefix = re.match(pattern + r"(?:\s*(?:机器|设备|商品|那台|这台))?\s*的?", ask, re.I)
                            if prefix:
                                parts[-1]["selector_prefix_end"] = start + prefix.end()
                                break
                last = end
        row = dict(schema=VERSION, route=route, turns_sha256=fingerprint(compact(turns)),
                   catalogue_version=self.catalogue.version, status="part_limit" if len(ranges) > PART_LIMIT
                   else "ok" if parts else "no_active_asks", parts=parts)
        return turns, row

    def reviewed_answer(self, commerce, route, payload, original):
        """Recover independently verifiable public subanswers. Ranking never establishes support."""
        planned = self.plan(route, payload)
        if not planned:
            return original
        turns, plan = planned
        parts = plan["parts"]
        if plan["status"] != "ok" or not parts or not any(p["product_id"] for p in parts):
            return original
        old_parts = original.get("parts", [original])
        if any(p.get("topic") not in {"general", "unknown", "product", "specs", "specification", "public_specification"}
               for p in old_parts):
            return original
        # Product suggestions, policy and merchant evidence retain their original authority.
        if any(not c.get("id", "").startswith("PUBLIC/") for c in original.get("citations", [])):
            return original
        final = turns[-1]
        history = [dict(role="user", content=t) for t in turns[:-1]]
        altered = self.catalogue.modified_dialogue_item(history)
        for turn in turns:
            text = norm(turn)
            constraint = CatalogueConstraints.from_request(text)
            if constraint.sources or constraint.edition or REVISION.search(text):
                # A local question span can omit a source or revision in its
                # premise. Preserve the complete original dialogue decision.
                return original
        answers = []
        for p in parts:
            key = p["product_id"]
            ask = norm(final[p["start"]:p["end"]])
            premise = "，".join(final[m["start"]:m["end"]] for m in p["premises"])
            if key is None:
                answer = self.catalogue._reply("clarify", "请确认这项要查的商品型号。", missing=["product_id"])
            elif p["scope"] == "physical":
                answer = self.catalogue._reply("uncovered", "原厂资料无法确认这件实物的当前状态。请核对实物标识或实测记录。", key)
            elif p["scope"] == "public":
                source = norm(final[:p["end"]])
                context = norm(premise)
                answer = self.catalogue._single(ask, key, scope_source=source, source_context=context, changed_item=altered)
                verified_question = ask
                if answer["action"] == "uncovered":
                    field_ask = final[p.get("selector_prefix_end",p["start"]):p["end"]]
                    surface = self.registered_surface(key, field_ask, p["candidate_refs"])
                    if surface and (not altered.get(key) or MANUAL.search(ask)):
                        verified_question = ("原厂记录的" if MANUAL.search(ask) else "") + surface + "是什么"
                        # Keep the complete original request when checking source, edition,
                        # conditions and measurement basis on the canonical catalogue lookup.
                        answer = self.catalogue._single(verified_question, key, scope_source=source,
                            source_context="，".join(filter(None,(context,ask))), changed_item=altered)
                if answer["action"] == "answer" and not self.verified(answer, p, verified_question):
                    answer = self.catalogue._reply("uncovered", "现有资料不足以核对所问规格。", key)
            else:
                answer = self.catalogue._reply("uncovered", "请补充这项规格对应的部件或使用条件。", key)
            answers.append(answer)
        if not any(a["citations"] for a in answers):
            return original
        old_cited = [i for i,p in enumerate(old_parts) if p.get("citations")]
        if old_cited and len(old_parts) != len(parts):
            return original
        for i in old_cited:
            before, after = old_parts[i], answers[i]
            if (before["citations"] != after["citations"]
                    or before.get("facts", {}).get("public_product_id") != parts[i]["product_id"]
                    or before.get("facts", {}).get("public_fields") != after["facts"].get("public_fields")):
                return original
            answers[i] = before
        if len(old_cited) == sum(bool(a["citations"]) for a in answers):
            return original
        key = answers[-1]["facts"].get("public_product_id")
        context = {k:v for k,v in original.get("context", {}).items() if k == "as_of"}
        if key:
            context["public_product_id"] = key
        result = commerce.public_shop._reply(answers, context)
        result["mode"] = {"generator": "rules", "reranker": "none"}
        if route == "/api/commerce/knowledge":
            result.update(decision="multi_scope" if len(answers)>1 else "public_specification", strategy="rules")
        return result

    def registered_surface(self, key, request, candidates):
        """Recognize a whole field phrase, allowing a bound already documented on that same row."""
        focus = re.sub(r"\s+", "", norm(request)).strip(TRIM)
        focus = FIELD_INTRO.sub("", focus)
        focus = FIELD_END.sub("", focus).strip("的")
        if len(focus) < 2:
            return None
        split = re.fullmatch(r"(.{2,20}?)(?:列了|列出|标了|给出)(?:哪些|什么)(.{2,15})", focus)
        matches = {}
        for ref in candidates:
            row = self.catalogue.docs[ref.removeprefix("PUBLIC/")]
            record = self.catalogue.catalogue_records[row["id"]]
            if row["product_id"] != key or not record.source_sha256:
                continue
            label = re.sub(r"\s+", "", norm(row["label"]))
            names = [re.sub(r"\s+", "", norm(n)) for n in (row["label"], *row.get("field_aliases",()))]
            plain = focus
            for bound in BOUND_MODIFIERS:
                if bound in label:
                    plain = plain.replace(bound, "")
            if focus in names or plain in names:
                matches[row["field"]] = row["label"]
            elif split and any(n.startswith(split[1]) for n in names) and any(
                    n.endswith(split[2]) and len(n) > len(split[2])+1 and split[1].startswith(n[:-len(split[2])])
                    for n in names):
                matches[row["field"]] = row["label"]
        return next(iter(matches.values())) if len(matches) == 1 else None

    def verified(self, answer, part, ask):
        key = part["product_id"]
        refs = answer["citations"]
        if (re.search(r"以及|还有|和|与|并且", ask) or
                answer["facts"].get("public_product_id") != key or len(refs) != 1 or
                answer.get("strategy") not in ("rules", None) or not self.catalogue._field_in_span(key, ask)):
            return False
        citation, = refs
        ref = citation["id"]
        if ref not in part["candidate_refs"] or citation != self.catalogue.evidence(ref, self.catalogue.version):
            return False
        row = self.catalogue.docs[ref.removeprefix("PUBLIC/")]
        return (row["product_id"] == key and answer["facts"].get("public_fields") == {
            row["field"]: {"value": row["value"], "unit": row["unit"]}})

    def observe(self, route, payload):
        planned = self.plan(route, payload)
        if self.log is None or planned is None:
            return
        _, row = planned
        with self.lock, self.log.open("a", encoding="utf8", newline="\n") as stream:
            stream.write(compact(row) + "\n")
