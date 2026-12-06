"""Resolve buyer-named objects before a public catalogue field is evaluated."""
from dataclasses import dataclass
import re

from catalogue_candidate_plan import PHYSICAL, SECRET
from catalogue_contents import REVISION, asks_actual_contents
from catalogue_dialogue import COMPARISON
from catalogue_reading import CatalogueConstraints
from inquiry_parts import MODEL_GUESS, MODEL_HYPOTHESIS, MODEL_OWNER, UNCONFIRMED_SELECTION
from product_guidance import norm
from public_catalog import _has_extension
from public_scope_shadow import ORDER_REFERENCE, PRIVATE, admitted_public_turns


SENTENCE = re.compile(r"[^。；;？！?!\n]+[。；;？！?!\n]*")
CATEGORIES = "台把支款件个盒套组项只"
ORDINAL = re.compile(r"第([一二两三四五六七八1-8])[" + CATEGORIES + "]")
NUM = dict(zip("一二三四五六七八", range(1, 9)), 两=2)
ASSIGN = re.compile(r"^(.{1,22}?)(?:的?(?:铭牌|货号|型号|便签|标签))?\s*"
                    r"(?:已经|已|后来|刚|再|重新|暂时|先)?(?:确认|确定|核实|核对|查明|登记|记下|暂写|暂记|"
                    r"标记|对应|改成|改为|更正为|放着|放|摆着|摆|装着|装|写着|用的|为|是)"
                    r"(?:过|了|的|为|是|成|作|着|有|:|：|\s)*$")
LOCATIVE = re.compile(r"(?:靠[\w\u4e00-\u9fff]{1,3}|[左右前后上下](?:手)?[格边侧方排]|[\w\u4e00-\u9fff]{1,3}[边旁侧])$")
ORD_REFERENCE = re.compile(r"^(?:那|再|另|请问|先问|再问|然后|另外|还有|至于|查|看|问|\s)*")
ASKER = re.compile(r"(?:我|我们)(?:自己)?(?:还是|仍然|仍|继续|现在|决定)?(?:选|挑|要|想看|想查|决定|看中)|我(?:们)?的选择|新选这|现选这")
REQUEST_OWNER = re.compile(r"(?:我|我们)(?:自己)?(?:选(?:定|中)?|挑(?:好|中)?|看中|决定要|要)的|我(?:们)?的选择|新选这|现选这")
OWN_CHOICE = re.compile(r"(?:我|我们)[^,，。；;？！?!]{0,24}?(?:选|挑|改查|确定换成|确定改为|看的是|选的是|看中|决定用|要的是)")
RETAIN = re.compile(r"(?:之前|先前|前面|原先|原来|刚才|上次)(?:提|说|选|定|看|提到|说过|看中)?(?:过|的|好|那|一|这)*[" + CATEGORIES + r"]|原(?:先)?(?:的)?选择")
ADOPT = re.compile(r"(?:就|确定|决定|改为|改成)?(?:采纳|听|按)(?:他|她|对方|朋友|家人|同事)(?:们)?(?:的)?(?:推荐|建议|选择|意见)")
SPEECH = re.compile(r"提|说|推荐|建议|转述|听说|举例")
UNCERTAIN = re.compile(r"可能|大概|暂记|暂写|猜|不确定|没(?:有)?确认|没(?:有)?核实|没(?:有)?决定|未决定|没定|待定|未定|没选|没看清|磨掉|作废|撤回|撕掉|不算数|别按")
WITHDRAW = re.compile(r"作废|撤回|撕掉|不算数|取消|不再选")
CONTINUED_ASSIGNMENT = re.compile(r"^(?:它|这台|那个|型号|货号|标签|铭牌|只知道|现在|最终|核实|确认|看清|改|更正|可能|是|为|成|[:：]|\s)*$")
SELECT_DECLARATION = re.compile(r"(?:后来|这次|现在|最终|最后|其实)*我(?:们)?(?:现在|自己|最后|最终|还是|已经|决定|确定)*"
                                r"(?:改选|选定|选择|改查|改为|换成|改成|选|挑)\s*")
NEG = re.compile(r"不是|并非|不要|不再|别选|别查|别问|先不|不考虑")
TAG_DENY = re.compile(r"我|他|她|朋友|家人|同事|别人|如果|假如|可能|不是|不确定|之前|先前|卖家|订单|退货|手册|规格|参数")
NAME = re.compile(r"^(?:名为|叫作|叫做|叫|标作|记作)?[「『“\"]?([\w\-\u4e00-\u9fff ]{1,20})[」』”\"]?$")
ID_CUE = re.compile(r"铭牌|型号|货号|便签|标签|指的|核实|查清|对过|作废|撤回|撕掉")
DEMONSTRATIVE = re.compile(r"(?:的)?(?:这|那)(?:一)?[" + CATEGORIES + r"](?:设备|机器|商品)?$")


@dataclass(frozen=True)
class Binding:
    status: str
    sku: str | None = None
    candidates: tuple = ()


UNKNOWN = Binding("unconfirmed")


def compact(text):
    return re.sub(r"\s+", "", norm(text))


def object_name(text):
    label = DEMONSTRATIVE.sub("", compact(text))
    ordinal = ORDINAL.fullmatch(label)
    if ordinal:
        n = int(ordinal[1]) if ordinal[1].isdigit() else NUM[ordinal[1]]
        return "#" + str(n)
    return label


class Register:
    def __init__(self, catalogue):
        self.catalogue = catalogue
        self.objects = {}
        self.order = []
        self.buyer = UNKNOWN
        self.reported = None
        self.personal_event = False
        self.report_pending = False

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

    def remember(self, label, binding):
        if label not in self.objects:
            if len(self.objects) >= 8:
                return
            self.order.append(label)
        self.objects[label] = binding

    def read(self, sentence, *, current=False):
        if sentence.rstrip().endswith(("?", "？")):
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
            # A mention belongs to its speaker. Choosing it later is a separate event.
            if MODEL_OWNER.search(prefix) and SPEECH.search(prefix) and not OWN_CHOICE.search(prefix):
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
            selected_label = self.referent(prefix)
            match = ASSIGN.fullmatch(prefix.strip()) if hits else None
            if hits and match:
                label = match[1].strip()
                cleaned = NAME.fullmatch(label)
                if cleaned and not TAG_DENY.search(label):
                    named = object_name(cleaned[1])
                    if selected_label is None or self.referent(named) != selected_label:
                        selected_label = named
                    elif named != selected_label and not ORDINAL.match(compact(label)):
                        # A different noun inside an object's description can
                        # have its own SKU; it cannot silently replace the parent.
                        if named not in {m[0] for m in LOCATIVE.finditer(selected_label)}:
                            selected_label = named
            if not selected_label and pending and (tentative or hits and CONTINUED_ASSIGNMENT.fullmatch(prefix)):
                selected_label = pending
            if selected_label:
                if tentative or hits and (match or pending == selected_label):
                    self.remember(selected_label, binding)
                pending = selected_label if ID_CUE.search(fragment) or tentative else None
                continue
            pending = None
            if tentative and (ASKER.search(fragment) or re.search(r"选择|决定|两台|两款|两个", fragment)):
                self.buyer = binding
                self.report_pending = False
                self.personal_event |= current
            elif sku and (OWN_CHOICE.search(prefix) or (not prefix.strip() and fragment[hits[-1][1]:].strip() == "")):
                self.buyer = binding
                self.report_pending = False
                self.personal_event |= current
            elif ASKER.search(fragment) and RETAIN.search(fragment):
                self.report_pending = False
                self.personal_event |= current
            elif ADOPT.search(fragment):
                self.buyer = Binding("confirmed", self.reported) if self.reported and not tentative else UNKNOWN
                self.report_pending = False
                self.personal_event |= current


class ObjectIdentity:
    def __init__(self, catalogue):
        self.catalogue = catalogue

    def physical_premises(self, premises):
        retained = []
        for sentence in premises:
            for fragment in re.split(r"[,，。；;]", norm(sentence)):
                fragment = fragment.strip()
                hits = self.catalogue._dialogue_mentions(fragment)
                if len(hits) == 1:
                    a, b, owners = hits[0]
                    if (len(owners) == 1 and SELECT_DECLARATION.fullmatch(fragment[:a]) and
                            not fragment[b:].strip() and not _has_extension(fragment, a, b)):
                        # The buyer chose a different complete SKU. Physical
                        # component changes in every other clause still apply.
                        continue
                retained.append(fragment)
        return retained

    def answer(self, commerce, route, payload, original):
        admitted = admitted_public_turns(self.catalogue, route, payload)
        if not admitted:
            return
        turns, _ = admitted
        messages = payload.get("messages", payload.get("history", ()))
        if (len(turns) < 2 or any(SECRET.search(t) for t in turns)
                or any(m["role"] != "user" and any(rx.search(m["content"]) for rx in (PRIVATE, ORDER_REFERENCE, SECRET))
                       for m in messages)):
            return
        old = original.get("parts") or [original]
        if any(p.get("topic") not in {"public_specification", "specification", "specs", "general", "unknown", "product"}
               or any(not c["id"].startswith("PUBLIC/") for c in p.get("citations", [])) for p in old):
            return
        ledger = Register(self.catalogue)
        history = [dict(role="user", content=t) for t in turns[:-1]]
        for prior in turns[:-1]:
            for m in SENTENCE.finditer(prior):
                ledger.read(m[0])
        final = turns[-1]
        blocks = [m[0].strip() for m in SENTENCE.finditer(final) if m[0].strip()]
        positions = [n for n, text in enumerate(blocks) if text.endswith(("?", "？"))]
        if not positions or positions != list(range(positions[0], len(blocks))) or len(positions) > 8:
            return
        premises = blocks[:positions[0]]
        # A source, measurement or test basis may govern several questions.
        # The original catalogue resolver retains those cross-sentence scopes.
        for raw in [*turns[:-1], *premises]:
            if CatalogueConstraints.from_request(norm(raw)).present() or REVISION.search(norm(raw)):
                return
        for premise in premises:
            ledger.read(premise, current=True)
        changed = self.catalogue.modified_dialogue_item(history)
        changed = self.catalogue._instance_scopes(self.physical_premises(premises), previous=changed)
        parts = []
        touched = False
        for index, position in enumerate(positions):
            raw = blocks[position]
            ask = norm(raw)
            if COMPARISON.search(ask) or sum(label in compact(ask) for label in ledger.objects) > 1:
                return
            label = ledger.referent(ask)
            if label:
                owner = ledger.objects[label]
            elif ledger.objects and ORDINAL.match(ORD_REFERENCE.sub("", compact(ask))):
                owner = UNKNOWN
            elif (ledger.personal_event or ledger.buyer != UNKNOWN or ledger.report_pending) and REQUEST_OWNER.search(ask):
                owner = UNKNOWN if ledger.report_pending else ledger.buyer
            else:
                if len(old) != len(positions):
                    return
                parts.append(old[index])
                continue
            # Explicit current SKU or an entirely different topic retains its
            # normal routing. A proposed label by itself cannot authorize a field.
            if self.catalogue._dialogue_mentions(ask) or not self.catalogue._is_request(ask):
                return
            touched = True
            if not owner.sku:
                part = self.catalogue._reply("clarify", "请确认这项所指商品的型号。", missing=["product_id"])
            elif asks_actual_contents(raw) or PHYSICAL.search(raw):
                part = self.catalogue._reply("uncovered", "公开规格无法确认这件实物的当前状态。", owner.sku)
            else:
                part = self.catalogue._single(ask, owner.sku, scope_source=ask, changed_item=changed)
                if (len(old) == len(positions) and part["action"] == "uncovered" and owner.sku not in changed
                        and old[index].get("citations") and old[index].get("facts", {}).get("public_product_id") == owner.sku
                        and not CatalogueConstraints.from_request(ask).present()):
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
