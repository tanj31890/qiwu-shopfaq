"""Lossless original-span projection for documentary questions.

The grammar certifies the residue surrounding an untouched question. Only the existing
manufacturer-specific proof may determine the field, quantity, conditions and citation.
"""
from dataclasses import dataclass
import re
from catalogue_context import Requirement, requirements
from catalogue_defined_field import DefinedFields
from catalogue_reading import CatalogueConstraints
from catalogue_source_table import GLOSS
from product_guidance import norm
from semantic_measurement import UNIT_BY_NAME,canonical


HARD = re.compile(r"[^。！？?!；;\n]+")
CLAUSES = re.compile(r"[^，,。！？?!；;\n]+")
SPACE = re.compile(r"\s+")
SOURCE = r"(?:原厂|厂家|厂商|制造商|官网|官方)"
DOCUMENT = r"(?:公开)?(?:产品|技术|出厂)?(?:说明书|规格书|规格表|参数表|资料页|产品页|技术表|手册|资料|规格|参数|页面|原文)"
DOC = rf"(?:{SOURCE}(?:公布|发布|列出|给出|提供|印刷|标注|写)?(?:的)?(?:{DOCUMENT})?|{DOCUMENT})"
DEST = r"(?:(?:采购|设备|产品|选型|资产|选购|参数|规格|对比|对照|登记|技术|项目|内部|办公|清点){0,4}(?:清单|登记表|台账|表格|笔记|记录表|档案|表))"
RECORD = r"(?:登记|录入|记录|整理|填写|填|抄录|抄写|抄|写|对照|核对)"
ACTOR = r"(?:(?:我|我们|这次|本次|现在|先|只|想|要|准备|正在|在|需要|打算|仅|就|请|还是|打算|打个){0,6})"
SOURCE_STANCE = re.compile(rf"{ACTOR}(?:(?:按|按照|以|参照|参考|对照|核实|核对|查阅|查询|看|查|问|取|用|根据)\s*)?"
                           rf"{DOC}(?:(?:里|中|上)?(?:列出|写明|提供|给出|规定|公布|标明)(?:的)?(?:测试条件|条件|口径|数值|数据|参数)?)?"
                           r"(?:来(?:查|看|填|核对)|为准|就行|即可)?")
PURPOSE = re.compile(rf"{ACTOR}(?:在|做|编制|编|准备|制作|填写|整理|补充|核对|登记|更新|填){{1,2}}(?:一份|一张|个|份)?{DEST}"
                     rf"|{ACTOR}(?:把|将)?(?:这款|这个型号|该产品)?(?:的)?{DOC}(?:的)?(?:参数|规格|数值|数据|信息)?"
                     rf"{RECORD}(?:入|进|到|在)(?:我的|我们这份|这份|这张|一份)?{DEST}(?:里|中|上)?")
CONDITION = re.compile(r"(?:这次|本次|本项)?(?:只按|按照|只用|按|以)\s*(.{2,170}?)\s*(?:这一|这个|的)?(?:工况|条件|口径)(?:为准|来核对)?")
OWNER_BEFORE = re.compile(rf"{ACTOR}(?:(?:正看|看中|看|想查|想问|关心|选|选定|选择|确认|核实|核对|对照|说|查|问|用|抄|登记|研究)(?:的)?|"
                           r"(?:这个|这台|这件|这款|当前|这次|产品|商品|设备|机身|本体|型号|货号|牌子|是|为|就是|叫|选的是|的是|那款|：|:))*")
OWNER_AFTER = re.compile(r"(?:这一款|这款|这个型号|这一台|这台|这一件|这件|这个|的|款)?")
Q_START = re.compile(r"(?:(?:(?:能不能|能否|可不可以|可以)(?=(?:请|帮|替我|告诉我|查|核对|确认|看))|麻烦(?:你)?|请你|请|帮(?:我)?|帮忙|替我|想请你|我想|我还想|再|顺便|另外|那么|那|然后|还|先|接着|也|"
                     r"查一下|查一查|查下|查查|核对一下|核对下|核对|确认一下|确认下|确认|告诉我|看一下|看看|看下|查|问一下|问下|问问|问)[ \t]*)+")
Q_END = re.compile(r"(?:呢|吗|呀|啊|谢谢|就好|就行|即可|麻烦了|谢谢你|谢谢了)+$")
SOURCE_LEAD = re.compile(rf"(?:(?:按|按照|在|对照|根据|查|看|核对|从)?{DOC}(?:上|里|中)?(?:列出|公布|写明|标注|写|标|说)?(?:的)?)[ \t]*")
TRIM = " \t\r\n。！？?!，,；;：:"
UNSAFE = re.compile(r"假如|假设|如果|可能|不确定|不一定|还没|未确认|没有核实|没核实|好像|据说|听说|"
                    r"撤回|作废|改口|改为|改成|改装|换过|拆过|上一版|旧版|新版|其它版本|其他版本|"
                    r"实际|实测|实收|不是|并非|并不|不按|不含|不带|不算|别按|要不要|或者|\b(?:if|unless|instead|actual|previous|older)\b",re.I)


@dataclass(frozen=True)
class Anchor:
    turn: int
    start: int
    end: int
    role: str

    def describe(self):
        return {"turn": self.turn, "start": self.start, "end": self.end, "role": self.role}


def trimmed(text, a, b):
    while a < b and text[a] in TRIM:a += 1
    while b > a and text[b-1] in TRIM:b -= 1
    return a,b


def accepted_condition(request,contract):
    """A complete approved predicate, or the whole numerical operand of an explicit archive footnote."""
    wanted=norm(request)
    phrases={norm(s) for m in contract.get("reading",{}).get("members",[]) for s in m.get("phrases",[])}
    if wanted in phrases:return True
    for note in contract.get("source_table",{}).get("footnotes",[]):
        cell=note["cell"]
        if wanted==norm(cell):return True
        condition=re.fullmatch(r"[^.\n;]{0,70}\bbased on (?:using )?(\d+(?:\.\d+)?)\s+([a-z]+)\.?\s+([a-z]+)\.",cell,re.I)
        if not condition:continue
        number,unit,operand=condition.groups()
        dimension=UNIT_BY_NAME.get(canonical(unit))
        if not dimension:continue
        units=[name for name,code in UNIT_BY_NAME.items() if code==dimension]
        nouns=(operand,*GLOSS.get(operand.lower(),()))
        literal=r"\s*"+re.escape(number)+r"\s*(?:"+"|".join(map(re.escape,units))+r")\.?\s*(?:的\s*)?(?:"+"|".join(map(re.escape,nouns))+r")\s*"
        if re.fullmatch(literal,wanted,re.I):return True
    return False


class ScopeCertificates:
    def __init__(self,catalogue,registry):
        self.catalogue=catalogue
        names={}
        for sku in registry.by_product:
            for c in registry.by_product[sku]:
                row=catalogue.docs[c["fact_id"]]
                title=row["product_name"]
                names.setdefault(title.casefold(),set()).add(sku)
                # A shortened form must retain the manufacturer's entire product designation.
                publisher=catalogue.catalogue_records[row["id"]].publisher_id.replace("-"," ")
                if title.casefold().startswith(publisher.casefold()+" "):
                    names.setdefault(title[len(publisher)+1:].casefold(),set()).add(sku)
        self.names={k:next(iter(v)) for k,v in names.items() if len(v)==1}
        self.pattern=re.compile(r"(?<![a-z0-9_.-])(?:"+"|".join(re.escape(k) for k in sorted(self.names,key=len,reverse=True))+r")(?![a-z0-9_.-])",re.I)

    def proof(self,judge,turns,layout,index,existing_sku):
        q=layout[index];raw=turns[-1]
        # A quoted question or tentative identification is not a confirmed declaration.
        if any("?" in t or "？" in t for t in turns[:-1]):return None
        a,b=trimmed(raw,*q.target)
        if a==b or q.host!=q.target or q.predicate!=q.target:return None
        host=next((m for m in HARD.finditer(raw) if m.start()<=a and b<=m.end()),None)
        if not host:return None
        own_end=trimmed(raw,*host.span())[1]
        if own_end!=b:return None
        # Any leading words in the same physical sentence must be attached as
        # premises by the official splitter, and certified just like older turns.
        covered=list(range(a,b))
        for l,h in q.premises:covered.extend(range(l,h))
        cset=set(covered)
        if any(raw[k] not in TRIM and k not in cset for k in range(host.start(),host.end())):return None
        prior=[(t,m.start(),m.end()) for t,s in enumerate(turns[:-1]) for m in CLAUSES.finditer(s)]
        # A standalone statement in the final utterance may set a shared condition.
        # If the partitioner did not attach it, it cannot be discarded as a sibling.
        bounds=[p.host for p in layout]
        for block in HARD.finditer(raw):
            l,h=trimmed(raw,*block.span())
            if l>=h or any(bl<=l and h<=bh for bl,bh in bounds):continue
            if any(lx<=l and h<=hx for lx,hx in q.premises):continue
            if h<=a and (not bounds or all(h<=bl or bh<=l for bl,bh in bounds)):return None
        for l,h in q.premises:
            prior.extend((len(turns)-1,l+m.start(),l+m.end()) for m in CLAUSES.finditer(raw[l:h]))
        projections=[];anchors=[];owners=set();conditions=[]
        def keep(t,l,h,role,send=False):
            if h<=l:return
            anchors.append(Anchor(t,l,h,role))
            if send:projections.append(turns[t][l:h])
        for t,l,h in prior:
            s=turns[t];l,h=trimmed(s,l,h)
            clause=s[l:h]
            if not clause:continue
            if UNSAFE.search(clause):return None
            mentions=list(self.pattern.finditer(clause))
            if mentions:
                if len(mentions)!=1:return None
                hit=mentions[0]
                if re.search(r"(?:请|想|正在)(?:你|帮我)?(?:确认|核实)",clause[:hit.start()]):return None
                if not OWNER_BEFORE.fullmatch(clause[:hit.start()].strip()) or not OWNER_AFTER.fullmatch(clause[hit.end():].strip()):return None
                keep(t,l,l+hit.start(),"identity_declaration")
                keep(t,l+hit.start(),l+hit.end(),"declared_product",True)
                keep(t,l+hit.end(),h,"identity_declaration")
                owners.add(self.names[hit[0].casefold()])
            elif SOURCE_STANCE.fullmatch(clause):
                keep(t,l,h,"manufacturer_source_request")
            elif PURPOSE.fullmatch(clause):
                keep(t,l,h,"record_purpose")
            elif witness:=CONDITION.fullmatch(clause):
                conditions.append(witness[1].strip())
                keep(t,l,h,"requested_source_condition")
            else:
                return None
        word=raw[a:b]
        if UNSAFE.search(word):return None
        idx=len(turns)-1
        # Peel only explicit speech and documentary wrappers at the edges.
        # Every content character of the remaining query goes to the old proof.
        for _ in range(5):
            strip=Q_START.match(raw,a,b)
            if strip:
                keep(idx,a,strip.end(),"request_wrapper");a=strip.end();continue
            lead=SOURCE_LEAD.match(raw,a,b)
            if lead:
                keep(idx,a,lead.end(),"manufacturer_source_request");a=lead.end();continue
            item=self.pattern.match(raw,a,b)
            if item:
                owners.add(self.names[item[0].casefold()])
                keep(idx,a,item.end(),"declared_product",True);a=item.end()
                glue=re.match(r"[ \t]*(?:这一款|这个型号|这台|这款)?(?:的)?[ \t]*",raw[a:b])
                keep(idx,a,a+glue.end(),"identity_declaration");a+=glue.end();continue
            break
        tail=Q_END.search(raw[a:b])
        if tail:
            keep(idx,a+tail.start(),b,"request_wrapper");b=a+tail.start()
        a,b=trimmed(raw,a,b)
        if a>=b or len(owners)!=1:return None
        sku=next(iter(owners))
        if existing_sku and existing_sku!=sku:return None
        core=raw[a:b]
        if self.pattern.search(core):return None
        if any(p.role=="record_purpose" for p in anchors) and not any(
                re.search(SOURCE,turns[p.turn][p.start:p.end]) for p in anchors if p.role=="manufacturer_source_request") and not re.search(SOURCE,core):
            return None
        from catalogue_adjudication import PRIVATE_SOURCE, physical
        if physical(core) or PRIVATE_SOURCE.search(core):return None
        keep(idx,a,b,"asked_property_and_applicability")
        hints=[*projections,*conditions]
        result=judge.prove(sku,core,hints,False,original=core,frame_history=hints,certified_scope=True)
        if not result and conditions:
            result=judge.prove(sku,core,projections,False,original=core,frame_history=projections,certified_scope=True)
        if not result or len(result.get("citations",[]))!=1:return None
        citation=result["citations"][0]
        fact=citation["id"].removeprefix("PUBLIC/")
        if (fact not in judge.claims or citation.get("version")!=self.catalogue.version
                or self.catalogue.docs[fact]["product_id"]!=sku):return None
        row=self.catalogue.docs[fact];record=self.catalogue.catalogue_records[fact]
        for anchor in anchors:
            s=turns[anchor.turn][anchor.start:anchor.end]
            if anchor.role=="manufacturer_source_request":
                if not Requirement(norm(s),"document").permits(self.catalogue,row):return None
                if re.search(r"官网|网页|页面|产品页|资料页",s) and record.publication!="product_page":return None
                if re.search(r"说明书|手册",s) and record.publication!="manual":return None
                if re.search(r"技术表|参数表",s) and not Requirement("规格表","document").permits(self.catalogue,row):return None
                if not DefinedFields.edition_supported(s,record):return None
            if anchor.role=="asked_property_and_applicability" and (
                    not CatalogueConstraints.from_request(norm(s)).permits(row,None,record)
                    or not all(req.permits(self.catalogue,row) for req in requirements(s,self.catalogue))):return None
        if conditions:
            c=next(c for c in judge.registry.by_product[sku] if c["fact_id"]==fact)
            # Only whole independently archived restrictions or reviewed complete
            # member predicates can certify an extra requested condition.
            if not all(accepted_condition(s,c) for s in conditions):return None
        result["facts"]["scope_certificate"]={"schema":1,"product_id":sku,"source_version":self.catalogue.version,
              "anchors":[r.describe() for r in sorted(anchors,key=lambda x:(x.turn,x.start,x.end))]}
        return result
