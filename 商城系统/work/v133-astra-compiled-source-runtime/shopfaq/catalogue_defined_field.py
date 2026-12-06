"""Verify what a published column measures against an independent raw buyer question."""
import re

from catalogue_reviewed_terms import FILL, INACTIVE, UNIT_RX, normalized
from catalogue_property_scope import UNRESOLVED
from semantic_measurement import UNIT_BY_NAME, UNITS, canonical


PUBLISHED=re.compile(r"官(?:方|网|表)|原厂|厂方|厂商|厂家|出厂|标称|品牌规格|规格[表页书]|产品表|说明书|手册")
DENY_SOURCE=re.compile(r"(?:不(?:再|用|按|看|填|是)|别(?:用|按|看)).{0,8}(?:官|厂|规格|说明书|手册|产品表)")
PRIVATE_OR_ACTUAL=re.compile(r"实物|实测|实际|现场|内部|店内|手写|验收单|这次收到|称过|量过|换过|刚换|改装|重新装|维修")
CHANGE=re.compile(r"改为|改成|改看|改按|改算|改记|更正为|重新确认")
DIMENSION={"net_weight":"mass","gross_weight":"mass","weight":"mass","product_weight":"mass","product_mass":"mass",
           "height":"height","width":"width","depth":"depth","diameter":"diameter","length":"length"}
DIRECTION={"width":r"横向|横着|左右", "height":r"上下|从底到顶", "depth":r"前后|从前到后"}
QUANTITY=re.compile(r"是多少|多少|几|多重|多沉|多宽|多高|多深|多长|什么|哪种")
RELATIVE_EDITION=re.compile(r"旧版|老版|新版|最新版|最初版|初版|首版|上一版|前一版|改版前|改版后")
NUMBERED_EDITION=re.compile(r"(?:第\s*)?([0-9]{1,4})(?:年)?\s*版")
GRAMMAR=re.compile(r"(?:自己|本身|本体|单体|单件|单独|这一栏|那一栏|这栏|那栏|这一项|那一项|"
                   r"这一格|那一格|那格|这格|要留|需要留|预留|要占|占|留|填入|该填|应填|"
                   r"厂家|厂方|厂商|官表|官方|出厂|标称|那行|这一行|的|是|有|为|写|标|填|上|呢|呀|\s)+")


class DefinedFields:
    def __init__(self,contracts,readings):
        self.rows=[(c,readings.get(c["fact_id"])) for c in contracts]

    def context_for(self,c,reading,focus,context):
        family=DIMENSION.get(c["relation"],c["relation"])
        peers=[(o,r) for o,r in self.rows if r and DIMENSION.get(o["relation"],o["relation"])==family]
        local={o["subject"] for o,r in peers if r.subject.search(normalized(focus))}
        selected=[]
        for t in context:
            normed=normalized(t)
            relations={DIMENSION.get(o["relation"],o["relation"]) for o,r in self.rows if r and r.relation.search(normed)}
            if len(relations)==1 and family not in relations:continue
            if relations=={family} and len(local)==1:
                # A positively named subject in noun position owns its own
                # measurement. A member appearing after the relation may instead
                # constrain the current assembly, so keep the whole clause.
                heads={o["subject"] for o,r in peers for m in r.subject.finditer(normed)
                       if r.relation.match(normed[m.end():].removeprefix("的"))}
                if len(heads)==1 and not heads.intersection(local):continue
            selected.append(t)
        return selected

    def ground(self,c,reading,row,focus,context):
        """Return false unless subject, measure and public reporting scope each have a buyer witness."""
        family=DIMENSION.get(c["relation"],c["relation"])
        peers=[(other,r) for other,r in self.rows if DIMENSION.get(other["relation"],other["relation"])==family]
        if (any(r is None for _,r in peers) or
                any(other["subject"]==c["subject"] and any(other["conditions"].get(m["axis"])!=m["value"]
                        for i,m in enumerate(reading.members) if i in reading.definitions)
                    for other,_ in peers if other["fact_id"]!=c["fact_id"])):return False
        qualifier=re.match(r"^([\u4e00-\u9fffA-Za-z ]{2,28}?)(?:英文|中文|日文)?(?:产品页|规格页|官方网站|官网)",row.get("qualifier",""))
        public=False
        for text in [*context,focus]:
            if DENY_SOURCE.search(text):public=False
            elif not PRIVATE_OR_ACTUAL.search(text) and (PUBLISHED.search(text) or
                    qualifier and qualifier[1]+"页" in text):public=True
        if not public or PRIVATE_OR_ACTUAL.search(focus) or INACTIVE.search(focus):return False
        remaining=reading.scope(focus,context,use_definition=True)
        if remaining is None:return False
        # The entire buyer phrase must be attributable. The suggested field
        # label is never inserted into it.
        asked=UNIT_RX.findall(remaining)
        original_unit=UNIT_BY_NAME.get(canonical(row["unit"]))
        if any(UNIT_BY_NAME[u]!=original_unit for u in asked):return False
        explicit=reading.relation.search(remaining)
        direction=re.compile(DIRECTION[family]) if family in DIRECTION else None
        oriented=direction and direction.search(remaining)
        physical_dimension=UNITS[original_unit][0] if original_unit else None
        unit_bound=bool(asked and (family=="mass" and physical_dimension=="mass" or
            oriented and physical_dimension=="length"))
        if not QUANTITY.search(remaining) or not (explicit or unit_bound):return False
        def subjects(text):
            return {other["subject"] for other,r in peers if r.subject.search(text)}
        local=subjects(remaining)
        inherited=set()
        for text in map(normalized,context):
            if not any(r.relation.search(text) for _,r in peers):continue
            if UNRESOLVED.search(text):return False
            possible=subjects(text)
            if not possible:continue
            if INACTIVE.search(text) or PRIVATE_OR_ACTUAL.search(text):return False
            if CHANGE.search(text):inherited=set()
            inherited.update(possible)
        expected={c["subject"]}
        if (local and local!=expected) or (inherited and inherited!=expected) or not (local or inherited):return False
        rest=reading.subject.sub("",remaining)
        rest=reading.relation.sub("",rest)
        if family=="mass":rest=re.sub(r"(?:称重|秤重)(?=(?:那|这|一)[栏格项])","",rest)
        if direction:rest=direction.sub("",rest)
        rest=QUANTITY.sub("",rest)
        rest=UNIT_RX.sub("",rest)
        return not GRAMMAR.sub("",FILL.sub("",rest))

    @staticmethod
    def edition_supported(text,record):
        if RELATIVE_EDITION.search(text):return False
        return all(m[1] in {record.year,record.revision} for m in NUMBERED_EDITION.finditer(text))
