"""Locate immutable manufacturer assertions inside their actual HTML structure."""
from functools import cached_property
from hashlib import sha256
from html.parser import HTMLParser
import re
import unicodedata

from catalogue_typed_facts import FORBIDDEN

def norm(text):
    s=unicodedata.normalize("NFKC",str(text)).casefold().translate(str.maketrans("‐‑–’","---'")).replace("®","")
    return re.sub(r"\s+([,.;:!?])",r"\1"," ".join(s.split()).strip())

def squash(text):return norm(text).replace(" ","").strip(" 。？！?!，,")

BLOCK={"p","div","section","article","tr","th","td","ul","ol","li","br","dt","dd","h1","h2","h3","h4","h5","h6"}
VOID={"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
HIDDEN={"script","style","template","svg","noscript","sup"}

class Node:
    def __init__(self,tag,attrs,parent):
        self.tag=tag;self.attrs=dict(attrs);self.parent=parent;self.parts=[];self.children=[]

    @cached_property
    def text(self):
        if self.tag in HIDDEN:return ""
        return norm("".join((" "+x.text+" " if x.tag in BLOCK else x.text) if isinstance(x,Node) else x for x in self.parts))

    def up(self):
        node=self
        while node:
            yield node
            node=node.parent

    def role(self,name):
        tags={"row":{"tr"},"cell":{"td","th","dt","dd"},"heading":{"h1","h2","h3","h4","h5","h6"}}
        return self.tag in tags.get(name,()) or self.attrs.get("role")==name or (
            name in {"row","cell"} and name in re.split(r"[^a-z]+",self.attrs.get("class","").lower()))

class Page(HTMLParser):
    def __init__(self,blob):
        super().__init__(convert_charrefs=True)
        self.root=Node("root",[],None);self.at=self.root;self.nodes=[]
        self.feed(blob);self.close()

    def handle_starttag(self,tag,attrs):
        if tag in {"li","p","td","th","tr","dt","dd"} and self.at.tag==tag:self.at=self.at.parent
        n=Node(tag,attrs,self.at)
        self.at.parts.append(n);self.at.children.append(n);self.nodes.append(n)
        if tag not in VOID:self.at=n

    def handle_endtag(self,tag):
        for n in self.at.up():
            if n.tag==tag:
                self.at=n.parent or self.root;break

    def handle_data(self,data):self.at.parts.append(data)

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)

    @classmethod
    def load(cls,path,digest):
        data=path.read_bytes()
        if sha256(data).hexdigest()!=digest:raise ValueError("Changed source claim archive")
        return cls(data.decode("utf-8"))

    @cached_property
    def headings(self):
        return {n for n in self.nodes if n.role("heading") or n.attrs.get("role")=="rowheader"}

    def headings_for(self,item):
        names=set()
        for child in item.up():
            parent=child.parent
            if not parent:break
            level=8
            for sib in reversed(parent.children[:parent.children.index(child)]):
                if sib in self.headings:
                    rank=int(sib.tag[1]) if re.fullmatch(r"h[1-6]",sib.tag) else 7
                    if rank>=level:break
                    names.add(sib.text);level=rank
                    continue
                if sib.tag in {"header","hgroup"}:
                    names.update(n.text for n in sib.children if n in self.headings);break
                if sib.role("row") or sib.tag in {"article","section"}:break
        return names

    def locations(self,form,key,quote):
        found=[]
        for n in self.nodes:
            if form=="list_item" and (n.tag=="li" or n.attrs.get("role")=="listitem") and n.text==quote:
                if key in self.headings_for(n):found.append(n)
            elif form=="list_item" and n.attrs.get("role")=="cell" and n.text==quote:
                if key in self.headings_for(n) and any(c.tag in {"ul","ol"} for c in n.children):found.append(n)
            elif form=="table_row":
                children=n.children
                if len(children)!=2 or children[0].text!=key or children[1].text!=quote:continue
                if (n.role("row") and all(c.role("cell") or c.attrs.get("role") in {"rowheader","columnheader"} for c in children)
                    or [c.tag for c in children] in (["dt","dd"],["p","p"])):found.append(children[1])
            elif form=="sentence" and n.tag in {"p","li"} and quote in n.text and (
                    key in self.headings_for(n) or key==n.text or key==quote):
                # A substring beginning after an arbitrary word cannot drop
                # the subject, conditional or negation of a statement.
                if any((m.start()==0 or re.search(r"[.!?。！？]\s*$",n.text[:m.start()])) and
                       (m.end()==len(n.text) or quote[-1] in ".!?。！？" or n.text[m.end()] in ".!?。！？")
                       for m in re.finditer(re.escape(quote),n.text)):
                    found.append(n)
        return found

    def variant(self,nodes,form,key,quote,row):
        if form=="sentence":
            titles=getattr(self,"product_names",())
            if len(titles)<=1:return True
            def models(title):
                full=norm(title);words=full.split();values={full}
                if len(words)>=3:values.add(" ".join(words[1:]))
                # Some component catalogue names append a measured length.
                values.update(re.sub(r"\s*\([^)]*\)$","",v) for v in list(values))
                return values
            wanted=models(row["product_name"])
            def present(term,text):
                return bool(re.search(r"(?<![a-z0-9])"+re.escape(term)+r"(?![a-z0-9-])",text))
            for n in nodes:
                for text in (quote," ".join(self.headings_for(n))):
                    named={title for title in titles if any(present(t,text) for t in models(title))}
                    if named=={row["product_name"]}:return True
                # The subject clause itself can identify a component described
                # in the manufacturer's article about its parent product.
            return False
        if form=="table_row":
            groups=[n.children[1] for n in self.nodes if len(n.children)==2 and n.children[0].text==key and
                    (n.role("row") or [c.tag for c in n.children] in (["p","p"],["dt","dd"]))]
        else:
            groups=[n for n in self.nodes if n.tag in {"ul","ol"} and key in self.headings_for(n)
                    and not any(p.tag in {"ul","ol"} for p in list(n.up())[1:])]
        if len({n.text for n in groups})<=1:return True
        title=norm(row["product_name"]);names={title,*(norm(v) for v in row.get("aliases",()))}
        if len(title.split())>=3:names.add(title.split(" ",1)[1])
        return any(names.intersection(self.headings_for(n)) for n in nodes)

KINDS={"membership":{"included","inclusion","membership"},"included_name":{"included_model","included_name","included_display_name"},
       "component_model":{"included_model","component_model"},"product_number":{"product_number"},
       "count":{"included_count","count"},"length":{"length","nominal_length"},"power":{"wireless_charge_power","power","rated_power"},
       "compatible_bool":{"compatible","compatible_bool"},"compatible_target":{"compatible","compatible_target"},
       "functions":{"port_requirement","functions","port_functions"}}
AXES={"package_variant","product_id","port_family","charging_standard","maximum","power_requirement","lens_mount","adapter"}
PACKAGE=re.compile(r"\b(?:includes?|in the box|box contents|package contents|what's included|supplied accessories)\b|标准配件|包装清单|随附")
FIT=re.compile(r"\b(?:works with|compatible with|supports?|fits?)\b|兼容|适配")
COMPATIBLE_LIST=re.compile(r"(?:compatible|supported) (?:lenses|accessories|chargers|batteries|components|devices|equipment)")
EXCLUDE=re.compile(r"does (?:not|n't) (?:include|contain)|(?:not included|sold separately)|不(?:随附|包含)|另售")
UNIT={"m":"m|metres?|meters?|米","cm":"cm|centimetres?|厘米","mm":"mm|millimetres?|毫米","w":"w|watts?|瓦"}

def unit_value(quote,value,unit):
    units=UNIT.get(norm(unit))
    return bool(units and re.search(r"(?<![\d.])"+re.escape(str(value))+r"\s*(?:"+units+r")(?![a-z0-9])",quote))

def has_subject(contract,row,source):
    # The review may translate the buyer aliases, but not transfer a source
    # proposition to another fact whose registered topic is different.
    if source==norm(row["value"]):return True
    def tokens(s):return re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+",norm(s))
    head=tokens(source);basis=tokens(contract["subject"].replace("_"," "))
    label=tokens(row["label"])
    return bool(head and (all(t in label for t in head) or all(t in head for t in basis)))


def list_compatibility(page, cells, key, head, value):
    """For a compatibility table, bind one complete subordinate list entry."""
    if not COMPATIBLE_LIST.fullmatch(key) or value.split(";",1)[0].strip()!=head:
        return ""
    canonical=lambda text: re.sub(r"\s+"," ",re.sub(r"[();]"," ",text)).strip()
    entries={node.text for node in page.nodes if (node.tag=="li" or node.attrs.get("role")=="listitem")
             and any(parent in cells for parent in node.up()) and canonical(node.text)==canonical(value)}
    return next(iter(entries)) if len(entries)==1 else ""

def validate(contract,row,page):
    claim=contract["claim"];kind=claim.get("kind") if isinstance(claim,dict) else None
    keys={"kind","subject","locator","qualifiers"}|({"direction"} if kind in {"compatible_bool","compatible_target"} else set())
    if (kind not in KINDS or set(claim)!=keys or contract["relation"] not in KINDS[kind] or
        ("direction" in claim and claim["direction"]!="product_uses_accessory")):raise ValueError("Invalid source claim kind")
    name=claim["subject"];loc=claim["locator"];qs=claim["qualifiers"]
    if (not isinstance(name,dict) or set(name)!={"source","aliases"} or not isinstance(name["aliases"],list) or
        not 1<=len(name["aliases"])<=24 or any(not isinstance(a,str) or not a.strip() or len(a)>120 or
            re.search(r"[#!?!？，,;；\n]",a) for a in name["aliases"]) or not isinstance(name["source"],str) or
        not name["source"].strip() or not isinstance(loc,dict) or set(loc)!={"form","key","quote"} or
        any(not isinstance(x,str) or not x.strip() or len(x)>2000 for x in loc.values()) or
        loc["form"] not in {"list_item","table_row","sentence"} or not isinstance(qs,list) or len(qs)>12):
        raise ValueError("Malformed source claim locator")
    form=loc["form"];key=norm(loc["key"]);quote=norm(loc["quote"]);head=norm(name["source"]);value=norm(row["value"])
    nodes=page.locations(form,key,quote)
    if not nodes:raise ValueError("Source claim missing exact scoped DOM location")
    if not page.variant(nodes,form,key,quote,row):raise ValueError("Source claim belongs to an unresolved archive variant")
    if head not in quote+" "+key and not (kind=="product_number" and head in norm(row["product_name"])):
        raise ValueError("Source claim has no named source operand")
    item=list_compatibility(page,nodes,key,head,value) if kind=="compatible_target" and form=="table_row" else ""
    if kind not in {"power","product_number","functions"} and not (item or has_subject(contract,row,head)):
        raise ValueError("Source claim topic mismatch")
    negative=value in {"no","否","不含","不随附"}
    if kind in {"membership","included_name","count"}:
        if negative:
            # The named member must be one of the negative clause's operands.
            match=EXCLUDE.search(quote)
            if not match or form!="sentence":raise ValueError("Source claim lacks explicit package exclusion")
            members=quote[match.end():] if "include" in match[0] and "not included" not in match[0] else quote[:match.start()].rsplit(";",1)[-1]
            if head not in members or re.search(r"\b(?:but|except|however)\b|但是|除外",members):raise ValueError("Source claim misbound exclusion")
        elif (form not in {"list_item","table_row"} or not PACKAGE.search(key) or head not in quote or EXCLUDE.search(quote)):
            raise ValueError("Source claim lacks affirmative package entry")
        if kind=="included_name" and (value not in quote or head not in value):
            raise ValueError("Source claim display name does not identify the selected item")
        if kind=="count" and not re.search(r"\("+re.escape(value)+r"(?:x)?\)\s*"+re.escape(head)+r"(?!\w)|"+
                 re.escape(head)+r"\s*\("+re.escape(value)+r"x?\)",quote):raise ValueError("Source claim count is not attached to item")
    elif kind in {"component_model","product_number"}:
        label=(r"model (?:number|no\.)|m/n|型号" if kind=="component_model" else r"part (?:number|no\.)|order number|sku|mpn|货号|料号|订货号")
        if (form!="table_row" or not re.search(label,key)
            or quote!=value):raise ValueError("Source claim requires identifier key and exact value")
    elif kind in {"length","power"}:
        if not unit_value(quote,value,row["unit"]):raise ValueError("Source claim missing quantity/unit")
        if kind=="length" and (head not in quote or form=="table_row" and not re.search(r"length|长度",key)):
            raise ValueError("Source claim length not bound to item")
    elif kind.startswith("compatible"):
        scope=(item or FIT.search(key)) if form=="table_row" else FIT.search(quote)
        if not scope or form=="list_item":raise ValueError("Source claim lacks directional compatibility")
        if form=="table_row":
            if kind=="compatible_target" and not item and (head not in quote or not re.search(re.escape(head)+r"\s*[,：:–-]?\s*"+re.escape(value)+r"(?![a-z0-9])",quote)):
                raise ValueError("Source claim target not paired to named accessory")
        elif kind=="compatible_target":
            owner=norm(contract["subject"].replace("_"," ")).replace("-"," ")
            if not any(owner in quote[:m.start()].replace("-"," ") and
                       re.match(r"\s*(?:the\s+)?"+re.escape(value)+r"(?!\w)",quote[m.end():]) and
                       (head==value or head in quote[:m.start()]) for m in FIT.finditer(quote)):
                raise ValueError("Source claim compatibility roles disagree")
        if kind=="compatible_bool":
            is_no=value in {"no","否","不兼容"}
            if not is_no and value not in {"yes","是","兼容"}:raise ValueError("Nonboolean compatibility claim")
            if form=="sentence" and (head not in quote[scope.end():] or
                bool(re.search(r"(?:not\s+|cannot\s+|不)$",quote[:scope.start()]))!=is_no):
                raise ValueError("Source claim accessory direction or sign mismatch")
            if form=="table_row" and (is_no or head not in quote):raise ValueError("Unattested source claim compatibility target")
        if (re.search(r"except|unless|incompatible|但|除外",quote) or kind=="compatible_target" and
                re.search(r"(?:not\s+|cannot\s+|不)(?:compatible|fit|support|兼容|适配)",quote)):
            raise ValueError("Unsupported mixed compatibility claim")
    elif kind=="functions":
        cleaned=lambda text:re.sub(r"[()]", "",text)
        if head not in quote+" "+key or not all(cleaned(v.strip()) in cleaned(quote) for v in value.split(";")):raise ValueError("Source claim function list is incomplete")
    qualifiers={}
    for entry in qs:
        if (not isinstance(entry,dict) or set(entry)!={"axis","quote"} or entry["axis"] not in AXES or
            not isinstance(entry["quote"],str) or not 1<=len(entry["quote"].strip())<=600 or entry["axis"] in qualifiers):
            raise ValueError("Invalid source claim qualifier")
        q=norm(entry["quote"])
        if not any(q in n.text for n in page.nodes if n in page.headings or n.tag in {"p","li","h1","h2","h3","title","td","span","strong"}):
            raise ValueError("Source claim qualifier absent from archive")
        qualifiers[entry["axis"]]=q
    if not set(contract["conditions"])<=qualifiers.keys():raise ValueError("Source claim has unverified condition axes")
    if "lens_mount" in contract["conditions"]:
        if not item or norm(contract["conditions"]["lens_mount"]) not in head or qualifiers["lens_mount"] not in item:
            raise ValueError("Source claim mount refers to a separate compatibility entry")
    if "adapter" in contract["conditions"]:
        if (not item or norm(contract["conditions"]["adapter"])!="required" or qualifiers["adapter"] not in item
                or not re.search(r"(?:mount )?adapt(?:er|or) required", item)):
            raise ValueError("Source claim lacks the adapter requirement for the selected item")
    if "package_variant" in contract["conditions"]:
        variant=norm(contract["conditions"]["package_variant"]).replace("_"," ").replace("-"," ")
        scope=(qualifiers["package_variant"]+" "+row["product_name"]).replace("-"," ")
        registered=re.sub(r"[^a-z0-9]","",norm(row["product_name"]))
        if any(t not in scope and t not in registered and t not in {"standard","package","bundle","original","manufacturer"}
               for t in variant.split()):raise ValueError("Source claim package variant lacks a registered witness")
    for axis in {"product_id","charging_standard","port_family"}.intersection(contract["conditions"]):
        value_text=norm(contract["conditions"][axis]).replace("_"," ")
        if (value_text not in qualifiers[axis] or axis=="product_id" and value_text not in norm(row["product_name"])
                or axis=="charging_standard" and (value_text not in quote or value_text not in head)
                or axis=="port_family" and value_text not in key+" "+quote):
            raise ValueError("Source claim qualifier disagrees with registered value")
    if kind=="power" and re.search(r"up to|maximum|最高|上限",quote):
        if "maximum" not in qualifiers:raise ValueError("Source claim loses maximum qualifier")
        # A linked footnote can narrow the nominal number.
        for node in nodes:
            for sup in (n for n in page.nodes if n.tag=="sup" and node in n.up()):
                for link in (n for n in sup.children if n.tag=="a"):
                    href=link.attrs.get("href","")
                    targets=[n for n in page.nodes if href.startswith("#") and n.attrs.get("id")==href[1:]]
                    for n in targets:
                        first=n.text.split(". ",1)[0]
                        if head in first and re.search(r"adapter|adaptor|适配器",first) and (
                            "power_requirement" not in qualifiers or qualifiers["power_requirement"] not in n.text):
                            raise ValueError("Source claim drops a linked power requirement")

OPERATORS={
 "membership":r"是否(?:包含|随附)|含不含|带不带|有没有|不包含|不带|没有|随箱|随盒|随附|配有|附带|包含|盒中有|盒内有|盒里有|有|含|带",
 "included_name":r"显示名|品名|名称|叫什么|哪(?:一)?(?:根|条|个|款|支)|随附|随箱|随盒|附带|有没有|包含|有|含|带",
 "component_model":r"modelnumber|m/n|型号编号|型号|编号",
 "product_number":r"partnumber|订货号|零件号|货号|料号|商品编号|sku",
 "count":r"数量|件数|几个|几件|几只|几块|多少[只个件块]|(?:一|两|二|三|[0-9]+)[个只件块]",
 "length":r"长度|多长|几米|多少米|几厘米|多少厘米",
 "power":r"功率|瓦数|多少瓦|几瓦|多少w|几w",
 "compatible_target":r"适配附件|适配|兼容|能搭配|能用|支持|可用|能装|workswith",
 "compatible_bool":r"适配附件|适配|兼容|能搭配|能用|支持|可用|能装",
 "functions":r"支持哪些功能|支持什么功能|有哪些功能|有什么功能|支持哪些|具备哪些功能|功能",
}
GRAMMAR=re.compile(r"(?:原厂|官方|厂家|厂商|标称|标示|原配|原装|标准|出厂|盒装|包装|盒内|盒里|盒中|随附|随盒|"
    r"这(?:种|支|条|根|台|款|个|套)|那(?:种|支|条|根|台|款|个|套)|技术表|规格表|规格|资料|清单|页面|列出的|列出|列为|"
    r"说明|配置|附件|这支工具|工具|本体|套装|套件|裸机|原包装|"
    r"按|先问|请问|请|另按|另外|再问|还|又|也|最多|最高|峰值|上限|的|称为|记为|写为|是|为|有|含|带|"
    r"标|能|它|这|那|一|个|以|在|盒|箱|内|里|中|到|配|吗|么|呢|什么|哪个|哪款|多少|哪些|几|[?？#()（）\s])+")
REFERENT=re.compile(r"^(?:这|那|该)(?:种|支|根|条|个|款)(?:线|配件|工具|附件)(?:的)?")

class ClaimQuestion:
    def __init__(self,contract,row):
        self.data=contract["claim"];self.kind=self.data["kind"];self.row=row
        subject=self.data["subject"];self.entity=norm(subject["source"])
        terms={self.entity,*map(norm,subject["aliases"])}
        if self.kind in {"included_name","compatible_target"}:
            terms.add(norm(row["value"]))
            if self.kind=="included_name" and re.match(r"(?=[a-z0-9-]*[0-9])[a-z0-9]+[-][a-z0-9-]+\b",norm(row["value"])):
                terms.add(norm(row["value"]).split()[0])
        self.names=sorted({squash(v) for v in terms if v},key=len,reverse=True)
        self.operator=re.compile(OPERATORS[self.kind])
        self.limits={q["axis"]:q["quote"] for q in self.data["qualifiers"]}
        self.conditions=contract["conditions"]

    def matches(self,focus,predicate="",previous=None):
        if FORBIDDEN.search(focus+predicate) or re.search(r"假如|假设|售后|能确定我|这单|实收|改装|序列号",focus):return False
        original=squash(focus)
        if "#" in original:return False
        text=original
        # A following reference may inherit only the exact item established by
        # a preceding successfully cited sibling, within the same active SKU.
        if previous and previous[0]==self.row["product_id"] and previous[1]==self.entity and REFERENT.match(text):
            text=REFERENT.sub("#",text,count=1)
        found="#" in text
        for name in self.names:
            if name not in text:continue
            text=text.replace(name,"#");found=True
        if self.kind=="product_number":
            # "Part number" is the question's relation and is often also the
            # source-side label. A second manufacturer's product is never implied.
            if found:text=text.replace("#","partnumber")
        elif not found:return False
        if self.kind=="compatible_target":
            if original.startswith(tuple(self.names)) and re.search(r"能(?:装|用)|支持",original) and not original.endswith(("吗","么")):return False
            # An explicitly named target before a transitive verb cannot
            # silently become its object when another subject follows it.
            if re.search(r"#(?:是否|也)?(?:能装|能用|支持|兼容|适配)[^#吗么呢?？]+",text):return False
        if predicate:text+=re.sub(r"^(?:分别|各自|各)(?:都)?","",squash(predicate))
        if not self.operator.search(text):return False
        text=self.operator.sub("",text)
        if self.kind in {"component_model","product_number"}:
            text=re.sub(r"(?<=[是为])[a-z0-9][a-z0-9./-]{1,40}(?=[吗呢么]?$)","",text)
        if self.kind=="count":text=re.sub(r"(?:几|多少|[一二两三四五六七八九十0-9]+)(?:个|件|块|只|支|套)","",text)
        return not GRAMMAR.sub("",text)

    def allowed(self,focus,context,record):
        from catalogue_defined_field import DefinedFields
        from catalogue_reading import CatalogueConstraints
        texts=[*context,focus]
        if any(not DefinedFields.edition_supported(t,record) or not CatalogueConstraints.from_request(t).permits(self.row,None,record)
               for t in texts):return False
        for t in texts:
            if re.search(r"不含(?:店铺|卖家)赠品",t):
                t=re.sub(r"不含(?:店铺|卖家)赠品","",t)
            if FORBIDDEN.search(t) or re.search(r"(?:(?:实测|装上|改装|另配|退货|换货|二手)|不是原厂|不按原厂)",t):return False
            if "adapter" in self.conditions and re.search(r"(?:不带|不装|不加|不用|没有|无)(?:原厂)?(?:转接环|转接器|适配器)",t):return False
        if "power_requirement" in self.limits:
            watts=re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:w|瓦)",norm(self.limits["power_requirement"]))
            if len(watts)<2:return False
            threshold=float(watts[-1])
            for t in texts:
                if re.search(r"适配器|电源|充电头|adapter",t,re.I) and any(float(v)<threshold for v in re.findall(
                        r"(\d+(?:\.\d+)?)\s*(?:w|瓦)",norm(t))):return False
        return True

    def decorate(self,reply):
        if "adapter" in self.conditions:
            reply["text"]+=" 原厂资料注明须使用卡口转接环，并保留原表中的适用限制。"
        if re.search(r"(?:vary|differ) by (?:country|area|region)",norm(self.conditions.get("package_variant",""))):
            reply["text"]+=" 原厂清单注明，随机配件会随国家或地区而异。"
        if self.kind=="membership" and norm(self.row["value"]) in {"no","否","不含","不随附"}:
            reply["text"]+=" 厂商资料明确说明标准包装不随附此项。"
        if self.kind=="power":
            if "maximum" in self.limits:reply["text"]+=" 资料给出的是最高标称功率。"
            if "power_requirement" in self.limits:reply["text"]+=" 原厂条件为“"+self.limits["power_requirement"]+"”。"
        if self.limits:reply["facts"]["publication_qualifiers"]=self.limits.copy()
