"""Independent buyer witnesses for official package membership or an included item identifier."""
import re
from catalogue_defined_field import DENY_SOURCE, PRIVATE_OR_ACTUAL, PUBLISHED
from catalogue_reviewed_terms import normalized

ORIGINAL=re.compile(r"原配|原厂|出厂|随箱|随附|原装|标配|标准配套|配套|配的")
ORIGINAL_COMMAND=re.compile(r"按|只查|只看|抄|要填|记|写")
NEGATED=re.compile(r"没定|不确定|别查|不查|不看|不要|不是|撤回|假设|假如")
EXISTS=re.compile(r"有没有|带不带|配不配|有吗|有么|吗$|么$")
IDENTITY=re.compile(r"什么型号|型号.{0,4}(?:哪个|哪款|什么)|(?:是|配)(?:哪一个|哪个|哪款)|哪种|哪款")
NEUTRAL=re.compile(r"(?:的|这款|该款|原来|原厂|厂商|厂家|官网|原配|出厂|标配|原装|标准|随箱|随附|配套|"
                   r"配的|配置|清单|上|里|有|配|会|带|附带|型号|该填|填|写|是|哪一个|哪个|什么|各|分别|又|也|吗|么|呢|\s)+")

def publication_selection(text):
    return bool(not DENY_SOURCE.search(text) and not NEGATED.search(text) and
                (PUBLISHED.search(text) or ORIGINAL.search(text)))

def verify(c,reading,focus,context,predicate=""):
    if c["relation"] not in {"included","inclusion","included_model"} or not reading.definitions:return False
    if any(m["state"] not in {"original","published"} for m in reading.members):return False
    if c["unit"] or not reading.subject.search(normalized(focus)):return False
    texts=[focus,predicate] if predicate else [focus]
    if any(PRIVATE_OR_ACTUAL.search(t) or NEGATED.search(t) for t in texts):return False
    public=False
    for t in [*context,focus]:
        if DENY_SOURCE.search(t) or (NEGATED.search(t) and ORIGINAL.search(t)):public=False
        elif publication_selection(t):public=True
    if not public:return False
    inquiry=normalized(predicate or focus)
    if c["relation"]=="included_model":
        if not (IDENTITY.search(inquiry) or predicate and reading.relation.search(normalized(focus)) and re.search(r"什么|哪",inquiry)):return False
    elif not EXISTS.search(inquiry):return False
    # Each operand is independently checked; a shared predicate is never
    # copied into the buyer's source text or treated as a second subject.
    qualifier=None
    for t in texts:
        rest=reading.subject.sub("",normalized(t))
        rest=reading.relation.sub("",rest)
        rest=EXISTS.sub("",rest)
        rest=IDENTITY.sub("",rest)
        if not NEUTRAL.sub("",rest):continue
        # An attributive clause can narrow the requested item. The archival
        # proposition establishes membership only, never that extra property.
        # Accept only a standalone, positive existential with a final,
        # positively named head. Unknown or dual heads have no projection.
        if predicate or c["relation"] not in {"included","inclusion"}:return False
        line=normalized(t)
        ask=EXISTS.search(line)
        heads=list(reading.subject.finditer(line))
        if not ask or len(heads)!=1 or heads[0].end()!=len(line):return False
        qualifier=line[ask.end():heads[0].start()]
        if (not qualifier.endswith("的") or len(qualifier)<3 or len(qualifier)>32 or
                NEUTRAL.sub("",line[:ask.start()]) or re.search(r"[不没未无否或和与、，,？?]",qualifier)):return False
    if reading.scope(reading.subject.sub("",EXISTS.sub("",normalized(focus))),context,use_definition=True) is None:return False
    return "membership_only" if qualifier else True
