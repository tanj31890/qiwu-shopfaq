"""Verify published containment relations and device sizes against a sealed PDF column."""
from decimal import Decimal
import re

from ground_state import Verifier as PreviousVerifier,CLAUSE,UNRESOLVED
from catalogue_scope_certificate import UNSAFE
from catalogue_context import requirements
from catalogue_reading import CatalogueConstraints
from product_guidance import norm


POLITE=r"(?:(?:请问|我想问|我想核实|请核对|请|按|据|根据|看|原厂|厂商|厂家|官方|官网|公开|规格表|规格|参数表|参数|技术资料|资料|页面|标称|标注|公布|配置|上|的|说|写)[ ，,:：]*)*"
ITEM=r"(?:(?:这|那|该)(?:一个|一只|一款|个|只|款)?(?:背包|包)?|它)?"
SIDE=r"(?:侧边|侧面|两侧|侧)(?:的)?(?:网状|网眼|网)?(?:口袋|袋子|网袋|网兜|袋|兜)"
BOTTLE=r"(?:水瓶|水壶|饮水瓶)"
SLEEVE=r"(?:内置|内部|里面|内侧|内)?(?:的)?(?:电脑夹层|笔记本夹层|夹层|隔层|内套|收纳套|套袋)"
COMPUTER=r"(?:笔记本电脑|笔记本|手提电脑|laptop)"
SIZE=r'(?P<size>\d{1,2}(?:\.\d+)?)\s*(?:英[寸吋]|inches?|inch|["″])'
END=r"(?:的吗|的么|的吗|的|吗|么|呢|呀|用的|用)?[？?。\s]*"
CONTAINER=re.compile(POLITE+ITEM+r"(?:里面|内部|上|的)?"+SIDE+
    r"(?:是否|是不是|是|可不可以|可以|能否|能不能|能|可|用来|用于|用以|专门|主要|为)*(?:装|放|收纳|盛放|放置)"+BOTTLE+END,re.I)
NAMED_BOTTLE=re.compile(POLITE+ITEM+r"(?:上|的)?(?:有没有|是否有|是否带有|有|带有)(?:用于|能|可)?(?:放|装)?"+BOTTLE+r"(?:用)?的?"+SIDE+END,re.I)
SIZED_SLEEVE=[
    re.compile(POLITE+ITEM+r"(?:内部|里面|里|内)?(?:有没有|是否有|是否带有|有|带有|设有|配有)(?:能放|能装|可装|用于|供)?"+SIZE+r"(?:的)?"+COMPUTER+r"(?:用|的|用的)?"+SLEEVE+END,re.I),
    re.compile(POLITE+ITEM+r"(?:内部|里面|里|内|的)?"+SLEEVE+r"(?:能不能|可不可以|能否|是否能|是否可|可否|可以|能|可)?(?:容纳|装下|放下|装|放)"+SIZE+r"(?:的)?"+COMPUTER+END,re.I)]
AMBIENT=re.compile(r"(?:(?:我|我们|目前|现在|还|仍然|还是|正在|在|只|主要|想|希望|打算|计划|准备|先|再|要|继续)*"
                   r"(?:(?:日常|平时|通勤|上下班|上班|上学|出差|旅行|平日)*(?:随身)?(?:携带|带|放|装)(?:笔记本电脑|电脑|平板电脑|平板|水瓶|水壶)"
                   r"|(?:比|对比|比较|核对|确认|查阅|查看|看)(?:原厂|官网|厂商|公开)?(?:参数|规格|配置|写法|资料|说明)))")
FIELD_MARK=re.compile(SIDE+"|"+BOTTLE+"|"+SLEEVE+"|"+COMPUTER,re.I)


def relation(query):
    for pattern in (CONTAINER,NAMED_BOTTLE):
        if pattern.fullmatch(query.strip()):return "water_bottle_pockets",None
    for pattern in SIZED_SLEEVE:
        m=pattern.fullmatch(query.strip())
        if m:return "sleeve_capacity",Decimal(m["size"])


class Verifier(PreviousVerifier):
    def owners(self,turns,layout,index):
        old=super().owners(turns,layout,index)
        if old:return old
        question=turns[-1][slice(*layout[index].target)]
        if not relation(question):return []
        # These source-neutral uses do not select a SKU. Keep original indices
        # intact for owner validation and preserve original turns for proof.
        before=[CLAUSE.sub(lambda m:"，"*len(m[0]) if AMBIENT.fullmatch(m[0].strip()) else m[0],t) for t in turns[:-1]]
        return super().owners([*before,turns[-1]],layout,index)

    def field(self,entry,focus,field,context):
        if super().field(entry,focus,field,context):return True
        proposal=relation(focus)
        if not proposal or not FIELD_MARK.search(field):return False
        kind,size=proposal
        doc=entry.contract.get("product_document",{})
        if doc.get("kind")!=kind or not isinstance(doc.get("location"),dict) or entry.contract.get("conditions"):return False
        claim=self.claims.get(entry.ref)
        if not claim or not claim.allowed(focus,context,entry.record):return False
        if any(UNRESOLVED.search(t) or UNSAFE.search(t) for t in [*context,focus]):return False
        if any(not req.permits(self.judge.catalogue,entry.row) for t in [*context,focus] for req in requirements(t,self.judge.catalogue)):return False
        if not all(CatalogueConstraints.from_request(norm(t)).permits(entry.row,None,entry.record) for t in [*context,focus]):return False
        quote=doc["quote"].casefold()
        if kind=="water_bottle_pockets":
            return bool(re.fullmatch(r"(?:dual|two|single|a)?\s*water bottle side mesh pockets?",quote))
        published=re.fullmatch(r'multifunctional (?:padded )?interior sleeve for hydration reservoir, (\d+(?:\.\d+)?)" laptop or tablet',quote)
        return bool(published and Decimal(published[1])==size)
