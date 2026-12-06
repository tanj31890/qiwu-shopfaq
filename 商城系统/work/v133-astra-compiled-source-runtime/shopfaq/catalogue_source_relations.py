"""Reconstruct scoped compatibility and explicit exclusions from complete source entries."""
from dataclasses import dataclass
from pathlib import PurePosixPath
import re
from urllib.parse import unquote, urlsplit

from catalogue_defined_field import DefinedFields
from catalogue_reading import CatalogueConstraints
from catalogue_source_claims import norm
from catalogue_withdrawal import submitted_code

CODE=r"[a-z0-9]+(?:-[a-z0-9]+)*"
KEYS={"lens":"compatible lenses","media":"recording media"}
KINDS={"direct_family":"lens","adapted_family":"lens","excluded_family":"lens",
       "supported_media":"media","excluded_media":"media","qualified_battery":"battery"}


@dataclass(frozen=True)
class Assertion:
    kind:str
    targets:tuple
    condition:dict
    excluded:tuple
    value:str

    def declaration(self,locator):
        return dict(kind=self.kind,targets=list(self.targets),condition=self.condition,
                    excluded=list(self.excluded),locator=locator)


def assertions(key,entry,publisher):
    """A partial match cannot drop an alternative, negative or conditional branch."""
    p=re.escape(publisher)
    if key==KEYS["lens"]:
        values=[]
        direct_targets=set()
        for clause in re.split(r"\s+(?=when using )",entry):
            base=re.fullmatch(p+rf" ({CODE}) lens group(?: \(including ({CODE}) lenses\))?",clause)
            if base:
                main,extra=base.groups()
                targets=(main,extra) if extra else (main,)
                if direct_targets or len(set(targets))!=len(targets):return []
                direct_targets.update(targets)
                value=f"{publisher} {main} lens group"+(f", including {extra} lenses" if extra else "")
                values.append(Assertion("direct_family",targets,{},(),value))
                continue
            adapted=re.fullmatch(r"when using (mount adapter [a-z0-9-]+(?: [a-z0-9-]+)*): "+p+
                       rf" ({CODE}(?: or {CODE})*) lenses(?: \(excluding ({CODE}) lenses\))?",clause)
            if not adapted:return []
            adapter,positive,negative=adapted.groups()
            targets=tuple(positive.split(" or "))
            if set(targets)&direct_targets or len(set(targets))!=len(targets) or negative in set(targets)|direct_targets:return []
            cond={"adapter":adapter}
            values.append(Assertion("adapted_family",targets,cond,(negative,) if negative else (),
                                    f"{publisher} {positive} lenses; {adapter} required"))
            if negative:
                values.append(Assertion("excluded_family",(negative,),cond,(),f"{negative} lenses excluded"))
        return values
    elif key==KEYS["media"]:
        head,*items=entry.split(" • ")
        slot=re.fullmatch(rf"\(one\) ({CODE}) card slot",head)
        if not slot or not items:return []
        out=[]
        for item in items:
            supported=re.fullmatch(rf"compatible with ({CODE})\.?",item)
            if supported:
                standard=supported[1]
                out.append(Assertion("supported_media",(standard,),{"slot":slot[1]},(),
                               f"one {slot[1]} card slot; compatible with {standard}"))
                continue
            negative=re.fullmatch(r"(.+) (?:are|is) not supported\.?",item)
            if not negative:return []
            targets=[]
            for name in negative[1].split(" and "):
                m=re.fullmatch(rf"({CODE}) cards?(?: \(({CODE})\))?",name)
                if not m:return []
                targets.extend(x for x in m.groups() if x)
            out.append(Assertion("excluded_media",tuple(targets),{},(),item.rstrip(".")))
        positive={t for a in out if a.kind=="supported_media" for t in a.targets}
        return [] if any(positive.intersection(a.targets) for a in out if a.kind=="excluded_media") else out
    elif key=="features":
        found=re.fullmatch("compatible with "+p+r" (\d+(?:\.\d+)?)v ([a-z]+(?:-[a-z]+)*) batteries with a "
                           r"([a-z]+) symbol \(battery sold separately\)",entry)
        if found:
            voltage,chemistry,mark=found.groups()
            value=f"{publisher} {voltage}v {chemistry} batteries with a {mark} symbol"
            return [Assertion("qualified_battery",("battery",),dict(publisher=publisher,volts=voltage,
                    chemistry=chemistry,mark=mark),(),value)]
    return []


def source_entry(spec,row,record,archive,owners):
    loc=spec["locator"]
    medium=loc.get("form") if isinstance(loc,dict) else None
    subject=KINDS.get(spec["kind"]) if isinstance(spec["kind"],str) else None
    if (owners!={row["product_id"]} or record.issuer!="manufacturer" or not subject or row["unit"]):
        raise ValueError("Unresolved manufacturer assertion owner, relation or unit")
    if medium=="pdf_row":
        if (not callable(getattr(archive,"row",None)) or set(loc)!={"form","page","section","key","entry"} or type(loc["page"]) is not int or
                not all(isinstance(loc[k],str) and 0<len(loc[k])<=1200 for k in ("section","key","entry")) or
                subject not in KEYS or norm(loc["key"])!=KEYS[subject] or record.publication!="specification"):
            raise ValueError("Invalid PDF relation locator")
        parts=[norm(t) for t in row["source_section"].split("/")]
        if (not re.search(r"\bp(?:age)?\.?\s*"+str(loc["page"])+r"\b",parts[0]) or parts[-1]!=norm(loc["key"])
                or len(parts)>2 and parts[-2]!=norm(loc["section"])):
            raise ValueError("PDF relation disagrees with the registered page and key")
        model=norm(row["product_name"]).removeprefix(norm(record.publisher_id)+" ")
        words=re.findall(r"[a-z0-9]+",model)
        filename=unquote(PurePosixPath(urlsplit(row["source_url"]).path).name).casefold()
        if not words or not re.fullmatch("[-_ ]+".join(map(re.escape,words))+
                              r"(?:[-_ ]+(?:technical|data|spec|specs|sheet|specifications))*\.pdf",filename):
            raise ValueError("PDF relation lacks a model-bound source")
        _,entry=archive.row(loc)
    elif medium=="html_feature":
        if (not hasattr(archive,"nodes") or set(loc)!={"form","key","entry"} or not isinstance(loc["entry"],str) or
                not 0<len(loc["entry"])<=1000 or loc["key"]!="features" or subject!="battery" or record.publication!="product_page"
                or row["source_section"].split("/")[0].strip().casefold()!="features"):
            raise ValueError("Invalid HTML feature locator")
        model=norm(row["product_name"]).split()[-1]
        exact=re.compile(r"(?<![a-z0-9-])-?"+re.escape(model)+r"(?![a-z0-9-])")
        if (not re.fullmatch(r"(?=.*\d)[a-z0-9-]+",model) or
                not any(exact.search(n.text) for n in archive.nodes if n.tag=="title") or
                not exact.search(norm(urlsplit(row["source_url"]).path))):
            raise ValueError("HTML relation lacks its exact model in both title and URL")
        found=[n.text for n in archive.nodes if n.tag=="li" and n.text==norm(loc["entry"])
               and n.parent and n.parent.tag in {"ul","ol"} and (
               "features" in archive.headings_for(n) or re.search(r"(?:^|[\s_-])features(?:$|[\s_-])",
                    n.parent.attrs.get("class",""),re.I))]
        if not found:
            raise ValueError("Missing complete manufacturer feature list item")
        entry=found[0]
    else:
        raise ValueError("Unknown source relation form")
    if entry!=norm(loc["entry"]):
        raise ValueError("Relation locator does not contain the complete source entry")
    return assertions(norm(loc["key"]),entry,norm(record.publisher_id))


def validate(contract,row,record,archive,owners):
    spec=contract["source_relation"]
    if not isinstance(spec,dict) or set(spec)!={"kind","locator","targets","condition","excluded"}:
        raise ValueError("Invalid source relation declaration")
    records=source_entry(spec,row,record,archive,owners)
    matched=[a for a in records if a.declaration(spec["locator"])==spec and a.value==norm(row["value"])]
    expected="explicit_exclusion" if spec["kind"].startswith("excluded") else "compatible_target"
    if len(matched)!=1 or contract["relation"]!=expected or contract["conditions"]!=matched[0].condition:
        raise ValueError("Relation polarity, operands, conditions or registered value differ")
    if spec["kind"]=="qualified_battery" and norm(row["qualifier"]).rstrip(".")!="battery sold separately":
        raise ValueError("Published sale qualification differs")


UNSAFE=re.compile(r"实际|实物|实测|我手头|我的这|改装|第三方|副厂|万能|卖家|假设|如果|序列号|批次|保修|可保证|转卖")
INTRO=re.compile(r"^(?:(?:请问|我想问|再问|只问|请查|原厂|官网|官方|厂商|厂家|资料|说明书|规格表|规格|"
                 r"清单|列表|标注|标明|列的|列出|显示|登记|记载|规定|按|上|中|里|的|这台相机|这台工具|这款机身|机身|它)\s*)*")
OP=r"(?:能不能|可不可以|是否能|能否|可否|可以|能|可|是否|是|有)?(?:直接|正常)?(?:使用|用|安装|装|搭配|支持|兼容|适配|接)?"
TAIL=r"(?:吗|么|呢|不|不行|可以吗|行吗)?"
NOUN={"lens":r"(?:系列|卡口)?(?:镜头|lenses?)?","media":r"(?:标准|规格)?(?:存储卡|记忆卡|卡|cards?)?"}
NEG=r"(?:列为|明确|是否)?(?:不支持|不兼容|排除|不能用|不适用)"


def exact_token(text,term,mark):
    return re.sub(r"(?<![a-z0-9._-])"+re.escape(term)+r"(?![a-z0-9._-])",mark,text,flags=re.I)


class RelationQuestion:
    def __init__(self,contract,row):
        self.row=row
        self.spec=contract["source_relation"]
        self.kind=self.spec["kind"]
        self.subject=KINDS[self.kind]
        self.condition=self.spec["condition"]
        self.entity=self.kind+" "+"/".join(self.spec["targets"])

    def matches(self,focus,predicate="",previous=None):
        if predicate or UNSAFE.search(focus) or re.search(r"[@#~]|(?:功率|电流|价格|数量|几件|随箱|随附|包装|长度|重量)",focus):
            return False
        text=INTRO.sub("",norm(focus)).strip(" ?？。")
        if self.subject=="battery":
            return self.battery(text)
        prior=previous==(self.row["product_id"],self.entity)
        if prior and self.kind=="adapted_family" and re.fullmatch(
            r"(?:是否|还|一定|必须|要不要|需不需要|需要|要)+(?:用|加|另配)?(?:卡口)?转接(?:环|器)?(?:呢|吗)?",text):
            return True
        if not re.search(r"适配|兼容|支持|装|用|配|排除",text):
            return False
        adapter=self.condition.get("adapter")
        if adapter:
            for name in (adapter,adapter.removeprefix("mount adapter ")):
                text=exact_token(text,name,"~")
            if "直接" in text or re.search(r"免转接|不(?:加|用|需要|装)|没有转接",text):
                return False
        for term in sorted(self.spec["targets"],key=len,reverse=True):
            text=exact_token(text,term,"@")
        if "@" not in text:return False
        if adapter:
            text=re.sub(r"^(?:在|通过|用|装上|使用|搭配)\s*(?:转接环|适配器)?\s*~\s*(?:转接环|转接器|适配器)?\s*(?:后|时|下)?[，, ]*","",text)
        text=re.sub(r"\s+","",text)
        noun=NOUN[self.subject]
        arg=r"@"+noun
        args=arg+r"(?:(?:及|和|或|、|与)"+arg+r")*"
        # Both active voice and the passive installation construction have the
        # product as host. An accessory cannot become host by token proximity.
        forms=[OP+args+TAIL,args+r"(?:也|是否)?"+OP+TAIL,args+
               r"(?:能否|可否|可以|能|可)(?:用于|装在|装到|用在)(?:这台|该款)(?:相机|机身|设备)(?:上)?"+TAIL]
        if self.kind.startswith("excluded"):
            forms.extend([NEG+args+TAIL,args+NEG+TAIL])
        return any(re.fullmatch(f,text) for f in forms)

    def battery(self,text):
        # A question about the declared category can receive the whole
        # prerequisite. A proposed item must supply the complete nominal tuple.
        if re.fullmatch(r"(?:能用|适配|支持|兼容|可用|能搭配)(?:哪些|哪种|哪类|什么)(?:型号的|的)?电池(?:呢|吗)?",text):
            return True
        c=self.condition
        for word,marker in ((c["publisher"],"@p"),(c["chemistry"],"@c")):
            text=exact_token(text,word,marker)
        if c["chemistry"]=="lithium-ion":text=text.replace("锂离子","@c")
        text=re.sub(r"(?<![\d.])"+re.escape(c["volts"])+r"\s*(?:v(?![a-z])|伏(?:特)?)","@v",text)
        if c["mark"]=="star":text=re.sub(r"星形标记|星形符号|星标(?:志)?|star\s*(?:symbol|标志|标记)","@m",text)
        text=re.sub(r"\s+","",text)
        if not all(text.count(x)==1 for x in ("@p","@v","@c","@m")):return False
        return bool(re.fullmatch(OP+r"(?:带(?:有)?@m的?)?@p@v@c电池(?:带(?:有)?@m)?"+TAIL,text) or
                    re.fullmatch(r"(?:带(?:有)?@m的?)?@p@v@c电池(?:带(?:有)?@m)?"+OP+TAIL,text))

    def allowed(self,focus,context,record):
        # A product assignment can name a multiword variant absent from the
        # catalogue. Its prefix must never reauthorize an older registered SKU.
        # Keep the existing declaration grammar and compare complete names.
        selected=True
        product=norm(self.row["product_name"])
        names={product,product.removeprefix(norm(record.publisher_id)+" "),product.split()[-1]}
        for t in (*context,focus):
            for clause in re.split(r"[,，。；;]",norm(t)):
                operand=re.search(r"[a-z0-9][a-z0-9._/-]*(?:\s+[a-z0-9][a-z0-9._/-]*)*\s*$",clause)
                if operand and submitted_code(clause[:operand.start()]+operand[0].strip().replace(" ","-"),None):
                    selected=operand[0].strip() in names
            if (UNSAFE.search(t) or not DefinedFields.edition_supported(t,record) or
                    not CatalogueConstraints.from_request(norm(t)).permits(self.row,None,record)):
                return False
            if self.condition.get("adapter"):
                adapter=self.condition["adapter"].removeprefix("mount adapter ")
                scoped=exact_token(norm(t),adapter,"~")
                noun=r"(?:转接环|转接器|mount adapter)"
                if re.search(r"(?:不用|免|不带|不装|没有|无)(?:任何|原厂)?\s*~?\s*(?:卡口)?转接",scoped):return False
                if re.search(noun+r".{0,12}(?:未知|不知|不清楚|没确认|未确认|待定)",scoped):return False
                # Check the equipment name on either side of its role noun.
                # Replacing the exact published name leaves every foreign name visible.
                if (re.search(r"[a-z0-9-]+\s*(?:的)?(?:转接环|转接器)",scoped)
                        or re.search(noun+r"\s*(?:型号是|型号为|是|为|[:：])?\s*[a-z0-9]",scoped)):
                    return False
            if self.subject=="battery" and t!=focus and re.search(r"电池|batter(?:y|ies)",t,re.I):
                # A user's stated pack specification can constrain a question
                # about fit. Never silently drop an unresolved pack premise.
                if re.search(r"不确定|没确认|未知|未核实|不带|没有|[0-9]\s*(?:v|伏)|星标|symbol|锂|镍",t,re.I):
                    if not self.battery(INTRO.sub("",norm(t)).strip(" 。?？")):return False
        return selected

    def decorate(self,answer):
        info={k:self.spec[k] for k in ("kind","targets","condition","excluded")}
        answer["facts"]["manufacturer_relation"]=info
        if "adapter" in self.condition:
            answer["text"]+=" 此项限于原厂列明的 "+self.condition["adapter"]+" 转接组合。"
        if self.spec["excluded"]:
            answer["text"]+=" 该组合明确排除 "+", ".join(self.spec["excluded"])+"。"
        if self.subject=="battery":
            answer["text"]+=" 厂商注明电池单独销售。"
