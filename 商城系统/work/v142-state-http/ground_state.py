"""Check the meaning of copied spans against the buyer's whole request and sealed source."""
from collections import defaultdict
import re

from catalogue_original_witness import DECLARATION
from catalogue_scope_certificate import PURPOSE,SOURCE_STANCE,UNSAFE
from catalogue_pdf_panels import PdfPanelQuestion,FEATURES
from catalogue_product_document import ProductDocumentQuestion,PARAMETERS,PDF_FEATURES
from catalogue_html_specs import HtmlSpecQuestion,MATERIALS
from catalogue_context import requirements
from catalogue_reading import CatalogueConstraints
from product_guidance import norm
from public_catalog import _has_extension


CLAUSE=re.compile(r"[^，,。；;！？?!\n]+")
OWNER_PREFIX=re.compile(r"(?:(?:我|我们|自己|现在|目前|最终|最后|刚|这次|只|就|已经|还是|在|正在|想|这款|这台|商品|产品|型号|说|看中|看|选择|选中|选定|选|确定|确认|定|改看|核对|查|考虑|的|是|为|了|[ ：:])+)")
OWNER_TAIL=re.compile(r"(?:这款|这台|这个型号|的原厂规格|的厂商资料|的公开资料|的官方规格|的产品页|的规格|[\s])*")
RETIRED=re.compile(r"(?:只是|仅是|是|只|仅|我|我们|先前|之前|此前|曾经|当时|刚才|刚刚|原先|拿来|用来|用于|做|作|比较|对比|对照|参考|看过|比较过|对比过|过|的|款|型号|商品|产品|了|[\s])+")
RETRO_WORD=re.compile(r"比较|对比|对照|参考|看过")
COMPARE_LABEL=re.compile(r"(?:另一|另外一|备选|备查|候选|对照|之前的|原来的|旧|普通|标准)(?:的|款|版|型号|产品|商品)*")
REFOCUS=re.compile(r"(?:回到|回头看|关于|还是问)(?:我)?(?:已|最后|刚才|最终)?(?:选定|选|确认|定)(?:的)?(?:那|这)(?:款|只|台|个|件)(?:商品|型号)?")
UNRESOLVED=re.compile(r"没定|待定|犹豫|未定|不清楚|不确定|拿不准|还没|没想好|不知道|撤回|作废|并非|不是|没有选|或是|或者|二选一|假如|假设|假定|举例|比如|例如|听说|据说|声称|好像|以为|可能|样机|样品|实物|这批|定制|换过|损坏|[“”「」『』]|\b(?:example|hypothetical|maybe)\b",re.I)
FIELD_GRAMMAR=re.compile(r"原厂|官方|官网|厂商|厂家|产品页|产品表|规格表|规格|页面|手册|标称|公开|资料|标注|标的|列出的|公布|列出|请问|请查|请|问|这款|这只|该型号|它|这个|的|是|为|有|标|写|列|多少|多大|几|什么|哪个|哪种|哪些|规定|数值|总|呢|吗|呀|[，,。！？?!：:\s]",re.I)
MEASURE_UNIT={"l":r"升|\bl\b","oz":r"盎司|\boz\b","lb":r"磅|\blbs?\b","in":r"英寸|\bin\b","bar":r"巴|\bbar\b"}
REFERENT=re.compile(r"(?:请问)?(?:那|这|上述|刚才)(?:一|个)?(?:栏|项|字段)(?:的)?(?:数值|值|数据)?(?:应当|应该|要|原厂)?(?:是|为|填|写|标|记|列)?(?:的|作|了)?(?:什么|多少|怎么写|怎么填)?[呢吗呀？?。\s]*")
FIELD_DECL=re.compile(r"(?:我(?:们)?(?:现在|目前|只|这次|接下来|想|要)*|本次|当前)?(?:核对|核实|查|问|登记|填写|记录)(?:的字段|的项目|的那栏|的这栏|的)?(?:是|为)?\s*(?P<field>[^。；;！？?!，,]{2,90})[。\s]*")


def span_text(turns,span):
    i,a,b=span
    return turns[i][a:b]


class Verifier:
    def __init__(self,judge):
        self.judge=judge
        self.browser=judge.manufacturer_browser
        names=defaultdict(set)
        for mapping in (self.browser.names,judge.registry.panel_aliases,judge.registry.product_document_aliases):
            for word,ids in mapping.items():names[norm(word)].update(ids)
        self.names=names
        patterns=[]
        for name in sorted(names,key=len,reverse=True):
            if len(name)<3:continue
            patterns.append(re.escape(name).replace("'","['’]").replace(r"\ ",r"\s+"))
        self.pattern=re.compile(r"(?<![a-zA-Z0-9])(?:"+"|".join(patterns)+r")(?![a-zA-Z0-9])",re.I)
        self.claims={}
        for sku,rows in self.browser.by_sku.items():
            for ref,e in rows.items():
                for key,cls in (("product_document",ProductDocumentQuestion),("pdf_panel",PdfPanelQuestion),("html_spec",HtmlSpecQuestion)):
                    if key in e.contract:
                        self.claims[ref]=cls(e.contract,e.row)
                        break

    def hits(self,text):
        found=[]
        for m in self.pattern.finditer(text):
            name=norm(m[0].replace("’","'"))
            ids=self.names[name]
            # Short textual heads shared by full sibling names cannot select
            # a variant even if an old alias happens to list only one.
            contained={k for k in self.browser.by_sku if re.search(r"(?<![a-z0-9])"+re.escape(name)+r"(?![a-z0-9])",norm(self.judge.catalogue.products[k]["name"]))}
            ids=ids|contained
            found.append((m,ids))
        return found

    def owners(self,turns,layout,index):
        current=turns[-1]
        focus=layout[index].target
        covered={i for cell in layout for i in range(*cell.target)}
        # Non-target pieces of the latest turn (including shared premises)
        # must themselves be fully accounted for as background or selection.
        carried=self.carried(turns,layout,index)
        parts=[(i,m.start(),m.group()) for i,t in enumerate(turns[:-1]) if not carried or i!=carried[0] for m in CLAUSE.finditer(t)]
        for m in CLAUSE.finditer(current):
            if all(i in covered for i in range(*m.span())):continue
            r="".join(" " if i in covered else current[i] for i in range(*m.span()))
            if r.strip():parts.append((len(turns)-1,m.start(),r))
        active=[]
        for ti,offset,s in parts:
            s=s.rstrip()
            hits=self.hits(s)
            if hits:
                if len(hits)!=1:return []
                m,ids=hits[0]
                if len(ids)!=1 or _has_extension(norm(s),m.start(),m.end()):return []
                left,right=s[:m.start()].strip(),s[m.end():].strip()
                if RETRO_WORD.search(left+right) and (RETIRED.fullmatch(left+right)
                        or COMPARE_LABEL.fullmatch(left) and RETIRED.fullmatch(right)):continue
                if not ((not left or OWNER_PREFIX.fullmatch(left) or DECLARATION.fullmatch(left)) and OWNER_TAIL.fullmatch(right)):return []
                active.append((next(iter(ids)),[ti,offset+m.start(),offset+m.end()]))
            elif not (PURPOSE.fullmatch(s.strip()) or SOURCE_STANCE.fullmatch(s.strip()) or REFOCUS.fullmatch(s.strip())):
                return []
        # Current-question identities are also allowed in an explicit heading.
        for m,ids in self.hits(current[slice(*focus)]):
            if len(ids)!=1:return []
            active.append((next(iter(ids)),[len(turns)-1,focus[0]+m.start(),focus[0]+m.end()]))
        owners={sku for sku,_ in active}
        if len(owners)!=1:return []
        if any(ids!=owners for other in layout for _,ids in self.hits(current[slice(*other.target)])):return []
        return active

    def carried(self,turns,layout,index):
        if len(turns)<3 or len(layout)!=1 or not REFERENT.fullmatch(turns[-1].strip()):return None
        m=FIELD_DECL.fullmatch(turns[-2])
        if not m or self.hits(m["field"]) or UNRESOLVED.search(turns[-2]) or UNSAFE.search(turns[-2]):return None
        return [len(turns)-2,m.start("field"),m.end("field")]

    def field(self,entry,focus,field,context):
        claim=self.claims.get(entry.ref)
        if not claim:return False
        query=focus
        if self.hits(query):query=self.pattern.sub("",query)
        if any(UNRESOLVED.search(t) or UNSAFE.search(t) for t in [*context,query]):return False
        if any(not req.permits(self.judge.catalogue,entry.row) for t in [*context,query] for req in requirements(t,self.judge.catalogue)):
            return False
        if not all(CatalogueConstraints.from_request(norm(t)).permits(entry.row,None,entry.record) for t in [*context,query]):
            return False
        if not claim.allowed(query,context,entry.record):return False
        # Exact source-field names are independent witnesses (in any language).
        # Any surrounding words still have to be a documentary question.
        heading=entry.row["label"].strip()
        rex=re.compile(re.escape(heading),re.I)
        if rex.search(field) and rex.search(query) and not FIELD_GRAMMAR.sub("",rex.sub("",query)).strip():
            return True
        if not claim.matches(query):return False
        if isinstance(claim,PdfPanelQuestion) and claim.kind=="features":
            # The original source parser consumes its entire feature question.
            return bool(re.search(FEATURES[claim.entity],field))
        if isinstance(claim,ProductDocumentQuestion):
            kind=claim.kind
            if kind=="pack_volume":syntax=r"背包容量|包体容积|总容量|总容积|标称容积|容量|容积|多少升|几升"
            elif kind in PARAMETERS:syntax=PARAMETERS[kind][2]
            else:return False
        elif isinstance(claim,HtmlSpecQuestion) and claim.field=="material_capacity":
            syntax=r"钻孔|孔径|打孔|直径"
        else:return False
        pattern=re.compile(syntax,re.I)
        if not pattern.search(field):return False
        remainder=FIELD_GRAMMAR.sub("",pattern.sub("",query))
        if isinstance(claim,HtmlSpecQuestion):
            remainder=re.sub(MATERIALS[claim.material],"",remainder,flags=re.I)
            remainder=re.sub(r"钻孔|打孔|孔径|直径|最大|上限|在|上","",remainder)
        elif kind=="pack_volume" or kind.endswith("_capacity"):
            remainder=re.sub(r"容量|容积","",remainder)
        unit=MEASURE_UNIT.get(entry.row["unit"].lower())
        if unit:remainder=re.sub(unit,"",remainder,flags=re.I)
        return not remainder.strip()

    def condition_values(self,entry,turns,focus):
        conditions=entry.contract["conditions"]
        if not conditions:return []
        # Dynamic axes need an independent source-specific literal converter.
        # The first admitted converter is the original material-capacity proof.
        claim=self.claims.get(entry.ref)
        if not (isinstance(claim,HtmlSpecQuestion) and claim.field=="material_capacity" and set(conditions)=={"material"}):return None
        t,a,b=focus
        matches=[(v,m) for v,pattern in MATERIALS.items() for m in re.finditer(pattern,turns[t][a:b],re.I)]
        if len(matches)!=1 or matches[0][0]!=conditions["material"]:return None
        v,m=matches[0]
        return [dict(axis="material",value=v,span=[t,a+m.start(),a+m.end()])]

    def options(self,turns,layout,index,owner,field):
        ti=len(turns)-1
        a,b=layout[index].target
        focus=[ti,a,b]
        carried=self.carried(turns,layout,index)
        source=carried or focus
        if field[0]!=source[0] or not source[1]<=field[1]<field[2]<=source[2]:return []
        active=self.owners(turns,layout,index)
        named=self.hits(span_text(turns,owner))
        span=next(((s,pos) for s,pos in active if owner[0]==pos[0] and
                   (owner[1]<=pos[1] and pos[2]<=owner[2] or pos[1]<=owner[1] and owner[2]<=pos[2])
                   and len(named)==1 and named[0][1]=={s}),None)
        if not span:return []
        sku=span[0]
        anchor=[len(turns),a,b,index+1]
        eligible=self.browser.applicable(sku,turns,anchor)
        reftext=span_text(turns,field)
        ask=span_text(turns,source)
        context=[*turns[:-1],*(turns[-1][p:q] for p,q in layout[index].premises)]
        # Reject edition/document selectors which the real row does not support.
        result=[]
        for entry in eligible.values():
            if not self.field(entry,ask,reftext,context):continue
            conditions=self.condition_values(entry,turns,source)
            if conditions is not None:result.append((entry,conditions))
        return result
