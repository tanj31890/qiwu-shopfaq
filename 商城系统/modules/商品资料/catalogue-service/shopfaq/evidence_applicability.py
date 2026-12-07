"""Applicability declared by the source of a versioned specification."""

from dataclasses import dataclass
import re

from product_guidance import norm
from reviewed_scope import matches_reviewed_scope, measures_a_different_part
from spec_intent import applies_only_under_extra_conditions, has_special_scope, normalize_terms


NEGATED = re.compile(r"(?:不是|并非|无|没有|未用|不用|未装|不要|排除|移除|不能|无法|不允许|必须避免|不|没)\s*$")
NEGATED_SUFFIX = re.compile(r"^\s*(?:不了|不行|以外|之外|被取消|被拆掉|不能)")
LITERAL_ID = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}$")
NOT_ASKING = re.compile(r"(?:^|[，,。；;!?！？])\s*(?:我)?(?:不是|并非|不想|不必|不用|不再|不需要|没想|别)\s*(?:再)?[问查看].*?(?=[，,。；;!?！？]|$)")
OWNED_PART = re.compile(r"(?:我(?:的|这块|这台|这只|这张|目前的)?|手头这(?:件|款|台|把)|手上的)(?:屏幕|显示器|挂板).{0,6}(?:自带|后面|背后|背部|本身)")
REAL_DELIVERY = re.compile(r"(?:我(?:(?:的货|这单|这箱)(?:刚)?|刚|已经)?(?:签收|拆箱|开箱|拆开|拿到|收到)|刚签收的那箱|我收到的|我这箱|这次到手)")
BOX_ASK = re.compile(r"(?:箱|包|底座|固定件|配件|螺丝|脚|轮).{0,18}(?:里面|里|预装|附送|带了|缺|少|有没有|是哪个)|(?:箱里|到底|是否|有没有).{0,12}(?:配件|少|缺|附|装)")
CURRENT_CONTENTS = re.compile(r"实际(?:到手|带了|有|装|少|缺)|我(?:这箱|这个包裹).{0,8}(?:缺|少|有)|(?:到底|是不是|是否)(?:缺|少|漏发|漏装)|现装的是")
DOCUMENTED = re.compile(r"(?:原厂|官方|出厂|标配|额定|标称).{0,8}(?:清单|规格|记录|配置|额定|孔距|重量|高度)|(?:按|照|查|看).{0,10}(?:规格|说明书|手册|清单|原厂)|原(?:盒|箱)(?:清单|有)")
REVIEWED_PARTS = r"(?:挂板|转接板|底座|立杆|气杆|气压杆|升降杆|腰撑|头枕|衣架|脚轮|扶手)"
REPLACED_PART = re.compile(
    r"(?:刚|已(?:经)?|给它|把它)?(?:自(?:己|行)?(?:更?换|改装)|更换|换(?:了|过|上|成)|改装了?|接上|加装)"
    r"(?:了|个|一块|新的?)?[^，,。；;!?！？]{0,12}" + REVIEWED_PARTS
)
UNREVIEWED_PART = re.compile(r"(?:第三方|非原厂|非原装|副厂)(?:的)?\s*(?:vesa\s*)?" + REVIEWED_PARTS)
UNDOCUMENTED_CONFIGURATION = re.compile(r"(?:非标|非原厂|第三方|定制|加长|长行程|特殊)(?:的)?(?:气杆|气压杆|升降杆)")
LIVE_LOAD = re.compile(r"(?:人|我|孩子|我们)?坐上(?:去|来)?(?:了)?(?:时|后|以后)|我坐(?:着|上|在上面)|人体负载|加上我(?:的)?体重")
MOTION = re.compile(r"挪|滑|移动|平移|推|拉|走|调节|升降|抬")
EXTENT = re.compile(r"多(?:远|少|长|大)|几(?:毫米|厘米|寸|英寸)|行程|范围")
HOW = re.compile(r"怎么|如何|怎样|咋")
AXES = (re.compile(r"前后|(?:往|向)前|(?:往|向)后|纵深"), re.compile(r"上下|升降|(?:往|向)上|(?:往|向)下|垂直"))
SHIPPING = re.compile(r"发货|出货|交付|出厂|随发")
ASSEMBLY = re.compile(r"装|附|带|配|随箱")
MEASURE_ASK = re.compile(r"多(?:高|宽|长|厚|重|深|远)|(?:多少|几)\s*(?:厘米|公分|毫米|英寸|寸|磅|公斤|千克|度|瓦)")
METHOD_ASK = re.compile(r"(?:怎么|怎样|如何|咋).{0,12}(?:调|装|拆|按|升|降|拧|推|拉|换|切)|(?:哪个|哪处|哪里).{0,5}(?:按钮|手柄|旋钮|按键)")
SUBJECT_WORD = re.compile(r"[\u3400-\u9fff]+|[a-z]{3,}")
SCOPE_KEYS = {"subject", "subject_terms", "ask_terms", "assumptions"}
SCOPE_OPTIONAL = {"kind", "conflict_terms", "required_subject_terms", "selection"}
SCOPE_KINDS = {"measurement", "method", "configuration", "compatibility", "options", "setting", "material"}


def _terms(values, *, limit=12):
    if (not isinstance(values, list) or len(values) > limit
            or any(not isinstance(value, str) or not norm(value) or len(value) > 60 for value in values)):
        raise ValueError("Invalid specification applicability terms")
    return tuple(dict.fromkeys(normalize_terms(norm(value)) for value in values))


@dataclass(frozen=True)
class Applicability:
    target: str
    target_terms: tuple
    conditions: tuple

    @classmethod
    def load(cls, raw):
        if (not isinstance(raw, dict) or raw.keys() != {"target", "target_terms", "conditions"}
                or not isinstance(raw["target"], str) or not LITERAL_ID.fullmatch(raw["target"])
                or not isinstance(raw["conditions"], list) or len(raw["conditions"]) > 8):
            raise ValueError("Invalid specification applicability")
        target_terms = _terms(raw["target_terms"])
        conditions = tuple(_terms(group) for group in raw["conditions"])
        if (raw["target"] == "product") == bool(target_terms) or any(not group for group in conditions):
            raise ValueError("Missing or unexpected specification applicability terms")
        if len(set(term for group in conditions for term in group)) != sum(map(len, conditions)):
            raise ValueError("An applicability condition alias names multiple conditions")
        return cls(raw["target"], target_terms, conditions)

    @property
    def condition_terms(self):
        return frozenset(term for group in self.conditions for term in group)

    @property
    def measure_basis(self):
        # Use the documented subject type and canonical terms for comparison.
        return (self.target, tuple(sorted(group[0] for group in self.conditions)))

    def to_reply(self):
        return {"target": self.target, "target_terms": list(self.target_terms),
                "conditions": [list(group) for group in self.conditions]}

    def permits(self, query, requested_target, requested_conditions, *, nominal=False):
        if self.target == "product":
            if requested_target:
                return False
        elif not requested_target or not requested_target.issubset(self.target_terms):
            return False
        if self.conditions and not requested_conditions and not nominal:
            return False
        if requested_conditions:
            if not requested_conditions.issubset(self.condition_terms):
                return False
            if not all(requested_conditions.intersection(group) for group in self.conditions):
                return False
        terms = requested_target | requested_conditions
        remaining = query
        if terms:
            pattern = "|".join(map(re.escape, sorted(terms, key=lambda term: (-len(term), term))))
            remaining = re.sub(pattern, " ", query)
        return not has_special_scope(remaining) and not applies_only_under_extra_conditions(remaining)


def observed_terms(text, terms):
    """Read candidate-owned aliases from the explicit request."""
    observations = set()
    candidates = [(match.start(), match.end(), term) for term in terms
                  for match in re.finditer(re.escape(term), text)]
    end_of_match = 0
    for start, end, term in sorted(candidates, key=lambda item: (item[0], -item[1], item[2])):
        if start >= end_of_match:
            # Include negated aliases in scope detection, but never as support.
            observations.add(term)
            if NEGATED.search(text[:start]) or NEGATED_SUFFIX.search(text[end:]):
                observations.add("!" + term)
            end_of_match = end
    return frozenset(observations)


def _affirmed(text, terms):
    return any(_affirmed_match(text, match) for term in terms for match in re.finditer(re.escape(term), text))


def _affirmed_match(text, match):
    return not (NEGATED.search(text[:match.start()]) or NEGATED_SUFFIX.search(text[match.end():]))


@dataclass(frozen=True)
class ScopeSelection:
    axis: str
    value: str
    terms: tuple
    default: bool

    @classmethod
    def load(cls, raw):
        if (not isinstance(raw, dict) or raw.keys() != {"axis", "value", "terms", "default"}
                or not all(isinstance(raw[key], str) and LITERAL_ID.fullmatch(raw[key]) for key in ("axis", "value"))
                or type(raw["default"]) is not bool):
            raise ValueError("Invalid reviewed configuration selection")
        terms = _terms(raw["terms"])
        if not terms:
            raise ValueError("Missing reviewed configuration terms")
        return cls(raw["axis"], raw["value"], terms, raw["default"])

    def mentioned(self, text):
        return _affirmed(NOT_ASKING.sub(" ", text), self.terms)

    def excluded(self, text):
        active = NOT_ASKING.sub(" ", text)
        return any(NEGATED.search(active[:match.start()]) or NEGATED_SUFFIX.search(active[match.end():])
                   for term in self.terms for match in re.finditer(re.escape(term), active))


@dataclass(frozen=True)
class ScopeProof:
    """A reviewed description of what a row alone can establish."""

    subject: str
    subject_terms: tuple
    ask_terms: tuple
    assumptions: tuple
    kind: str
    conflict_terms: tuple
    required_subject_terms: tuple
    selection: ScopeSelection | None

    @classmethod
    def load(cls, raw):
        if (not isinstance(raw, dict) or not SCOPE_KEYS <= raw.keys() <= SCOPE_KEYS | SCOPE_OPTIONAL
                or not isinstance(raw["subject"], str) or not LITERAL_ID.fullmatch(raw["subject"])
                or not isinstance(raw.get("kind", "measurement"), str) or raw.get("kind", "measurement") not in SCOPE_KINDS):
            raise ValueError("Invalid reviewed evidence scope")
        subject_terms = _terms(raw["subject_terms"], limit=32)
        ask_terms = _terms(raw["ask_terms"], limit=32)
        assumptions = _terms(raw["assumptions"])
        conflicts = _terms(raw.get("conflict_terms", []), limit=32)
        required = raw.get("required_subject_terms", [])
        if not isinstance(required, list) or len(required) > 3:
            raise ValueError("Invalid reviewed evidence operands")
        operands = tuple(_terms(group) for group in required)
        if not subject_terms or not ask_terms or any(not group for group in operands):
            raise ValueError("Missing reviewed evidence subject or request cues")
        selection = ScopeSelection.load(raw["selection"]) if "selection" in raw else None
        return cls(raw["subject"], subject_terms, ask_terms, assumptions, raw.get("kind", "measurement"), conflicts, operands, selection)

    @property
    def measure_basis(self):
        configuration = (self.selection.axis, self.selection.value) if self.selection else ()
        return self.subject, self.kind, self.assumptions, configuration

    def asks(self, text, labels):
        active = NOT_ASKING.sub(" ", text)
        if any(not _affirmed(active, group) for group in self.required_subject_terms):
            return False
        if not self._compatible_kind(active):
            return False
        return (matches_reviewed_scope(self.subject, active)
                or _affirmed(active, labels)
                or _affirmed(active, self.subject_terms)
                and (_affirmed(active, self.ask_terms) or self._paraphrased_predicate(active)))

    def _compatible_kind(self, text):
        method = bool(METHOD_ASK.search(text))
        measure = bool(MEASURE_ASK.search(text))
        return not ((self.kind == "measurement" and method and not measure)
                    or (self.kind == "method" and measure and not method))

    def suggestion_score(self, text):
        """Rank clarification labels from reviewed subject phrases; never authorize a citation."""
        active = NOT_ASKING.sub(" ", text)
        subjects = {word[index:index + 2] for term in self.subject_terms for word in SUBJECT_WORD.findall(term)
                    for index in range(len(word) - 1)}
        overlap = sum(_affirmed(active, (term,)) for term in subjects)
        return (overlap, sum(_affirmed(active, (term,)) for term in self.ask_terms)) if overlap else (0, 0)

    def _paraphrased_predicate(self, text):
        cues = "、".join(self.ask_terms)
        if self.kind == "configuration":
            return bool(SHIPPING.search(cues) and SHIPPING.search(text) and ASSEMBLY.search(text))
        if self.kind not in {"measurement", "method"} or not MOTION.search(text):
            return False
        question = EXTENT if self.kind == "measurement" else HOW
        return bool(question.search(text) and any(axis.search(cues) and axis.search(text) for axis in AXES))

    def permits(self, text):
        active = NOT_ASKING.sub(" ", text)
        if (not self._compatible_kind(active) or CURRENT_CONTENTS.search(active) or OWNED_PART.search(active)
                or _affirmed(active, self.conflict_terms)
                or measures_a_different_part(self.subject, active)
                or self.kind == "measurement" and LIVE_LOAD.search(active)):
            return False
        if self.selection and UNDOCUMENTED_CONFIGURATION.search(active):
            return False
        if any(_affirmed_match(active, match) for match in UNREVIEWED_PART.finditer(active)):
            return False
        if REPLACED_PART.search(active) and not DOCUMENTED.search(active):
            return False
        return not (REAL_DELIVERY.search(active) and BOX_ASK.search(active) and not DOCUMENTED.search(active))

    def to_reply(self):
        result = {"subject": self.subject, "kind": self.kind, "assumptions": list(self.assumptions)}
        if self.selection:
            result["selection"] = {"axis": self.selection.axis, "value": self.selection.value}
        return result

