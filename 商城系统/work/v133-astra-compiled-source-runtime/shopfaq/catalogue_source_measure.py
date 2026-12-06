"""A source-verified, nominal measurement with an independently witnessed subject and property."""
from io import BytesIO
from pathlib import PurePosixPath
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from catalogue_defined_field import DefinedFields
from catalogue_pdf_specs import PdfSpecs
from catalogue_reading import CatalogueConstraints
from catalogue_source_claims import HIDDEN, Node, Page


def surface(text):
    return " ".join(unicodedata.normalize("NFKC",text).split()).strip()


def norm(text):
    return surface(text).casefold().replace("’","'")


# These relations belong to the measurement system. Manufacturer IDs, field
# IDs and product categories never select a question rule.
PROPERTIES={
    "mass":("mass|weight|质量|重量","质量|重量|多重|净重","kg g lb oz"),
    "capacity":("capacity|volume|容量|容积","容量|容积|能装多少|可容纳多少","L mL fl_oz oz m3"),
    "length":("length|长度","长度|多长","mm cm m in ft"),
    "width":("width|宽度","宽度|多宽","mm cm m in ft"),
    "height":("height|高度","高度|多高","mm cm m in ft"),
    "depth":("depth|深度","深度|多深","mm cm m in ft"),
    "diameter":("diameter|直径","直径","mm cm m in"),
    "thickness":("thickness|厚度","厚度|多厚","mm cm m in"),
    "power":("power|wattage|功率","功率|瓦数","W kW mW"),
    "voltage":("voltage|电压","电压","V mV kV"),
    "current":("current|电流","电流","A mA"),
    "pressure":("pressure|压力","压力|压强","Pa kPa MPa bar psi"),
    "duration":("duration|time|时长","时长|时限|持续时间|多久","s min h"),
    "temperature":("temperature|温度","温度|多少摄氏度","°C °F"),
    "frequency":("frequency|频率","频率|频数","Hz kHz MHz GHz"),
    "speed":("speed|velocity|速度","速度|速率","m/s km/h mph rpm"),
    "angle":("angle|角度","角度|几度","°"),
    "count":("count|number|数量","数量|个数|有几个|有多少个|几件","count"),
    "resolution":("resolution|分辨率","分辨率","px"),
}
UNIT_ALIASES={
    "kg":("kilograms","公斤","千克"),"g":("grams","克"),"lb":("lbs","pounds","磅"),
    "oz":("ounces","盎司"),"fl_oz":("fl oz","fl. oz.","fluid ounces","液体盎司"),
    "L":("l","liters","litres","升"),"mL":("ml","milliliters","millilitres","毫升"),
    "m3":("m³","立方米"),"mm":("millimeters","毫米"),"cm":("centimeters","厘米"),
    "m":("meters","米"),"in":("inches","inch","英寸"),"ft":("feet","英尺"),
    "W":("watts","瓦","瓦特"),"kW":("kilowatts","千瓦"),"mW":("milliwatts","毫瓦"),
    "V":("volts","伏","伏特"),"kV":("kilovolts","千伏"),"mV":("millivolts","毫伏"),
    "A":("amperes","安","安培"),"mA":("milliamperes","毫安"),"Pa":("帕斯卡",),
    "kPa":("千帕",),"MPa":("兆帕",),"bar":("巴",),"psi":(),"s":("seconds","秒"),
    "min":("minutes","分钟"),"h":("hours","小时"),"°C":("℃","摄氏度"),"°F":("℉","华氏度"),
    "Hz":("hertz","赫兹"),"kHz":("kilohertz","千赫兹","千赫"),"MHz":("megahertz","兆赫兹","兆赫"),
    "GHz":("gigahertz","吉赫兹","吉赫"),"m/s":("米每秒",),"km/h":("km/hr","公里每小时"),
    "mph":("英里每小时",),"rpm":("r/min","转每分钟","转/分"),"°":("degrees","degree","度"),
    "count":("个","件"),"px":("pixels","像素"),
}
SUBJECT_GLOSS={
    "pump":{"泵","水泵"},"water container":{"水箱","储水容器"},"water tank":{"水箱","储水箱"},
    "reservoir":{"储液槽","储液罐"},"battery":{"电池"},"motor":{"电机","马达"},
    "input":{"输入"},"output":{"输出"},"screen":{"屏幕"},"display":{"显示屏"},
    "body":{"机身","本体"},"sensor":{"传感器"},"filter":{"滤芯","过滤器"},
}
QUALIFIERS={"maximum":("maximum","max","最大","最高","上限"),"minimum":("minimum","min","最小","最低","下限"),
    "rated":("rated","额定"),"nominal":("nominal","标称"),"net":("net","净"),"native":("native","原生")}
NEUTRAL={"specifications","technical specifications","technical data","specs","product specifications",
    "specification","general specifications","general","measurements","dimensions","技术规格","技术参数","规格","参数","规格表"}
MEDIA_PREFIX={"product page","manufacturer page","specification","specifications","datasheet","data sheet","产品页","规格表"}
SCOPE_MODIFIER=re.compile(r"\b(?:with|without|when|if|under|at|per|except|including|excluding|installed|unloaded|"
                         r"loaded|only|optional|maximum|minimum|rated|nominal|default|revised|regional|revision|"
                         r"estimated|approximate|packaged|shipping|packed|wet|dry|empty|full|no[- ]load)\b|"
                         r"含|不含|安装|拆除|负载|修订|地区|出口|选配|配置|空载|满载|约|额定|最大|最小|运输|包装",re.I)
NUMBER=r"-?(?:0|[1-9]\d*)(?:\.\d+)?"
MATRIX=r"[1-9]\d*\s*[×xX]\s*[1-9]\d*"
FILLER=re.compile(r"(?:(?:我的问题是|我只查|只查|我想知道|我想查|我问|我查|请问|请查|麻烦查下|这款产品|"
    r"这款|该款|这台|这个|这件|该产品|产品|整机|整件|商品|设备|本体|它|其|制造商|生产商|原厂|厂家|厂商|"
    r"官方网站|官网|官方|公开|资料|规格表|规格|说明书|产品页|页面|原文|表中|上面|给出|给的|标注|标明|"
    r"列出|列的|写的|写了|写|标|显示|公布|参数|数值|值|一下|具体|分别|是|为|有|的|按|看|查|里|中|上|"
    r"多少|什么|几|呢|吗|呀|[？?。\s])+)")
CONTEXT_WORDS=re.compile(r"(?:我|我们|这次|刚才|现在|已经|想|要|确定|确认|核对|选择|选定|购买|买|问|查|看|的是|是|为|"
    r"型号|商品|产品|设备|的|这款|整机|公开|原厂|官网|厂家|厂商|官方|资料|规格表|规格|说明书|产品页|技术参数|"
    r"只|按|标称|[。,.，:：;；\s])+")
UNSAFE=re.compile(r"如果|假设|不是|并非|没有|不要|不含|排除|取消|撤回|换成|更正|改口|改装|组装|实物|实际|"
                  r"实测|收到|实收|订单|店铺|卖家|商家|第三方|适合|保证|合计|相差|换算|左右为准|"
                  r"据说|朋友|同事|不确定|可能|不知道|旧版|新版|最新版|套装|包装|运输")


def unit_id(text):
    raw=surface(text)
    return next((key for key,words in UNIT_ALIASES.items() if raw in {key,*map(surface,words)}),None)


def raw_text(node):
    if node.tag in HIDDEN:return ""
    return surface(" ".join(raw_text(p) if isinstance(p,Node) else p for p in node.parts))


def footnote(node):
    return (node.tag in {"sup","sub"} or node.tag=="a" and node.attrs.get("href","").startswith("#")
            or any(footnote(child) for child in node.children))

def hidden(node):
    return (node.tag in HIDDEN or "hidden" in node.attrs or node.attrs.get("aria-hidden","").lower()=="true" or
            re.search(r"(?:display:\s*none|visibility:\s*hidden)",node.attrs.get("style",""),re.I) or
            set(node.attrs.get("class","").split()) & {"hidden","visually-hidden","sr-only"})

def published_branch(page,node):
    lineage=list(node.up())
    for index,ancestor in enumerate(lineage):
        if not hidden(ancestor):continue
        # A collapsed disclosure remains published only when the same neutral
        # region and a visible button reciprocally identify one another.
        regions=[r for r in lineage[:index+1] if r.attrs.get("role")=="region" and r.attrs.get("id")]
        if len(regions)!=1 or not regions[0].attrs.get("aria-labelledby"):return False
        region=regions[0]
        buttons=[b for b in page.nodes if b.tag=="button" and b.attrs.get("id")==region.attrs.get("aria-labelledby")
                 and b.attrs.get("aria-controls")==region.attrs["id"] and b.attrs.get("aria-expanded") in {"true","false"}
                 and b.text in NEUTRAL and not any(hidden(a) for a in b.up())]
        if len(buttons)!=1 or sum(t.attrs.get("id")==region.attrs["id"] for t in page.nodes)!=1:return False
    return True


def local_pair(page,form,section,key):
    found=[]
    h1=next(n for n in page.nodes if n.tag=="h1")
    owner_article=next((a for a in h1.up() if a.tag=="article"),None)
    for node in page.nodes:
        children=[c for c in node.children if c.tag not in {"script","style"}]
        if node.tag=="dl" and form=="html_row" and len(children)%2==0:
            pairs=list(zip(children[::2],children[1::2]))
            if any(lhs.tag!="dt" or rhs.tag!="dd" for lhs,rhs in pairs):continue
        elif len(children)==2:
            lhs,rhs=children
            if form=="html_row":
                structural=((node.role("row") and all(c.role("cell") or c.attrs.get("role")=="rowheader" for c in children))
                            or lhs.tag=="dt" and rhs.tag=="dd")
            else:
                structural=bool(re.fullmatch(r"h[2-6]",lhs.tag)) and rhs.tag in {"p","span","div"}
            if not structural:continue
            pairs=[(lhs,rhs)]
        else:
            continue
        matches=[p for p in pairs if p[0].text==norm(key)]
        if not matches:continue
        headings=page.headings_for(node)
        if norm(section) not in headings:continue
        if (next((a for a in node.up() if a.tag=="article"),None) is not owner_article or
                any(h not in NEUTRAL and h not in {norm(n) for n in page.product_names} for h in headings)):
            raise ValueError("Conditioned or foreign measurement section")
        for lhs,rhs in matches:
            if (footnote(lhs) or footnote(rhs) or not published_branch(page,node) or
                    any(hidden(c) or footnote(c) for c in [lhs,rhs,*lhs.children,*rhs.children])):
                raise ValueError("Hidden or footnoted measurement row")
            if any("rowspan" in c.attrs or "colspan" in c.attrs for c in (lhs,rhs)):
                raise ValueError("Merged measurement cells")
            if any(c.tag not in {"b","strong","span","i","em"} or c.children for c in [*lhs.children,*rhs.children]):
                raise ValueError("Measurement has a nested item")
            found.append((raw_text(lhs),raw_text(rhs)))
    if len(found)!=1:raise ValueError("Measurement must identify one structural row")
    return found[0]


def verify_html_owner(page,row):
    headers=[n for n in page.nodes if n.tag=="h1"]
    name=norm(row["product_name"])
    if len(headers)!=1 or any(hidden(n) for n in headers[0].up()):raise ValueError("Manufacturer identity is ambiguous")
    h=headers[0]
    if h.text==name:return
    # The URL's complete published model code must also be printed beside
    # the product title. A code in a recommendation or a footer cannot bind.
    stem=norm(PurePosixPath(unquote(urlsplit(row["source_url"]).path)).stem)
    aliases={norm(x) for x in row.get("aliases",[])}
    if (stem not in aliases or not re.fullmatch(r"(?=[a-z0-9-]{4,}$)(?=.*\d)(?=.*[a-z])[a-z0-9-]+",stem)
            or stem not in name.split()):raise ValueError("Missing exact product header")
    unit=h
    while unit.parent and unit.parent.text==h.text:unit=unit.parent
    siblings=unit.parent.children if unit.parent else []
    after=[n for n in siblings[siblings.index(unit)+1:] if n.tag not in {"style","script"}] if siblings else []
    if not after or after[0].tag not in {"p","span"} or len(after[0].text)>160 or not re.search(
            r"(?:^|\s[-–]\s|\bsku\s*:\s*|\bmodel\s*:\s*)"+re.escape(stem)+r"$",after[0].text):
        raise ValueError("Product title does not own the published code")


class MeasuredPdf(PdfSpecs):
    def entry(self,loc,row):
        box,_=self.row(loc)
        import pdfplumber
        with pdfplumber.open(BytesIO(self.data)) as pdf:
            page=pdf.pages[loc["page"]-1]
            if norm(row["product_name"]) not in {norm(t) for t in page.extract_text().splitlines()}:
                raise ValueError("The measurement page lacks the complete model heading")
            found=[(t,vals) for t in page.find_tables() for r,vals in zip(t.rows,t.extract(),strict=True)
                   if len(r.cells)==2 and r.cells[1]==box]
            if len(found)!=1:raise ValueError("No isolated PDF quantity cell")
            table,vals=found[0]
            x0,y0,x1,y1=table.bbox
            outside=page.filter(lambda obj: not (x0<=obj["x0"] and obj["x1"]<=x1 and
                                y0<=obj["top"] and obj["bottom"]<=y1)).extract_text()
            if any(norm(s) not in NEUTRAL|{norm(row["product_name"])} and
                   not re.fullmatch(r"(?:page\s*)?\d+(?:\s*/\s*\d+)?",norm(s)) for s in outside.splitlines() if s.strip()):
                raise ValueError("PDF has an unbound neighboring title, condition or note")
        return tuple(surface(v or "") for v in vals)


def measure_options(prop):
    if not isinstance(prop,str) or prop not in PROPERTIES:raise ValueError("Unsupported quantity relation")
    return PROPERTIES[prop]


def measure_key(prop,subject,key):
    op,_,_=measure_options(prop)
    match=re.fullmatch(r"(.+?)(?:\s*\(([^()]+)\))?",surface(key))
    if not match:raise ValueError("Invalid source measurement label")
    label=norm(match[1])
    # A complete source label must be consumed; this cannot silently discard
    # an assembly qualifier or an attribute of a neighboring component.
    whole=["","product ","overall "] if not subject else [norm(subject)+" "]
    for qualifier,words in [("",("",)),*QUALIFIERS.items()]:
        for word in words:
            prefix=word+" " if word else ""
            for noun in whole:
                for term in op.split("|"):
                    examples={prefix+noun+term,noun+prefix+term}
                    if noun.strip():examples.add(prefix+term+" of "+noun.strip())
                    if any(label==e or not e.isascii() and label==e.replace(" ","") for e in examples):
                        return qualifier,unit_id(match[2]) if match[2] else None
    raise ValueError("Source label does not establish this subject and property")


def verified_subjects(subject,row,prop):
    if not isinstance(subject,dict) or set(subject)!={"source","aliases"}:raise ValueError("Invalid source subject")
    name=subject["source"];aliases=subject["aliases"]
    if (not isinstance(name,str) or len(name)>60 or not isinstance(aliases,list) or len(aliases)>12 or
            any(not isinstance(a,str) or not re.fullmatch(r"[\u3400-\u9fff]{1,16}",a) for a in aliases)
            or not name and aliases or len(set(aliases))!=len(aliases)):
        raise ValueError("Invalid reviewed subject aliases")
    if name and (not re.fullmatch(r"[A-Za-z\u3400-\u9fff]+(?:[ -][A-Za-z\u3400-\u9fff]+){0,4}",name)
                 or SCOPE_MODIFIER.search(name) or norm(name) in {"overall","product"} or any(SCOPE_MODIFIER.search(a) for a in aliases)):
        raise ValueError("Conditions cannot be encoded as a source subject")
    existing={norm(v) for v in row.get("field_aliases",[])}
    ops=PROPERTIES[prop][1].split("|")
    for alias in aliases:
        if alias not in SUBJECT_GLOSS.get(norm(name),set()) and not any(alias+op in existing for op in ops):
            raise ValueError("Subject translation not independently registered on this field")
    return [s for s in (name,*aliases) if s]


def validate(contract,row,record,archive,owners):
    spec=contract["source_measure"]
    if not isinstance(spec,dict) or set(spec)!={"property","subject","locator"}:
        raise ValueError("Invalid source measurement contract")
    prop=spec["property"];_,_,units=measure_options(prop)
    if (contract["relation"]!=prop or contract["conditions"] or row.get("qualifier") or
            record.issuer!="manufacturer" or owners!={row["product_id"]}):
        raise ValueError("Measurement needs one unconditional registered manufacturer assertion")
    verified_subjects(spec["subject"],row,prop)
    loc=spec["locator"]
    if not isinstance(loc,dict):raise ValueError("Invalid measurement locator")
    pdf=loc.get("form")=="pdf_row"
    if (set(loc)!=({"form","section","key","cell","page"} if pdf else {"form","section","key","cell"}) or
            any(not isinstance(loc[k],str) or not 0<len(loc[k])<=200 for k in ("form","section","key","cell")) or
            norm(loc["section"]) not in NEUTRAL):
        raise ValueError("Missing registered measurement section")
    parts=[norm(p) for p in row["source_section"].split("/")]
    if (len(parts)<2 or norm(loc["section"]) not in parts[:-1] or parts[-1]!=norm(loc["key"]) or
            any(p not in NEUTRAL|MEDIA_PREFIX and not re.fullmatch(r"(?:pdf )?p(?:age)?\.?\s*\d+",p) for p in parts[:-1])):
        raise ValueError("Measurement scope disagrees with registered section")
    if pdf:
        if (not isinstance(archive,MeasuredPdf) or type(loc["page"]) is not int or
                not re.fullmatch(r"(?:pdf )?p(?:age)?\.?\s*"+str(loc["page"]),parts[0]) or record.publication!="specification"):
            raise ValueError("Invalid measurement page")
        key,cell=archive.entry(loc,row)
    else:
        if (loc["form"] not in {"html_row","html_label"} or not isinstance(archive,Page) or
                record.publication not in {"product_page","specification"}):
            raise ValueError("Invalid manufacturer measurement row")
        verify_html_owner(archive,row)
        key,cell=local_pair(archive,loc["form"],loc["section"],loc["key"])
    if norm(key)!=norm(row["label"]) or norm(key)!=norm(loc["key"]) or surface(cell)!=surface(loc["cell"]):
        raise ValueError("The registered label or full source value differs")
    qualifier,from_key=measure_key(prop,spec["subject"]["source"],key)
    if any(measure_key(prop,spec["subject"]["source"],k)!=(qualifier,from_key) for k in (loc["key"],row["label"])):
        raise ValueError("Measurement locator unit differs")
    actual=re.fullmatch(r"("+ (MATRIX if prop=="resolution" else NUMBER)+r")\s*(.*)",surface(cell))
    actual_unit=unit_id(actual[2]) if actual and actual[2] else None
    expected=unit_id(row["unit"])
    if (not actual or expected not in units.split() or actual[2] and actual_unit!=expected or
            "(" in key and not from_key or from_key and from_key!=expected or
            not (from_key or actual_unit or prop=="count" and spec["subject"]["source"]) or
            surface(actual[1])!=surface(row["value"])):
        raise ValueError("Measurement value, unit or scale is not the published quantity")
    if prop=="count" and (not spec["subject"]["source"] or not re.fullmatch(r"\d+",actual[1])):
        raise ValueError("A count requires one named counted entity and an integer")
    if actual[1].startswith("-") and prop!="temperature":raise ValueError("Negative nominal quantity")


def literal(words, *, ignore_case=True):
    branches=[]
    for word in sorted(set(words),key=len,reverse=True):
        expression=re.escape(surface(word))
        if re.match(r"[a-zA-Z0-9]",word):expression=r"(?<![a-zA-Z0-9_-])"+expression
        if re.search(r"[a-zA-Z0-9]$",word):expression+=r"(?![a-zA-Z0-9_-])"
        branches.append(expression)
    return re.compile("|".join(branches),re.I if ignore_case else 0)


class SourceMeasureQuestion:
    def __init__(self,contract,row):
        self.row=row
        spec=contract["source_measure"]
        self.kind=spec["property"]
        self.loc=spec["locator"]
        subject=spec["subject"]
        self.qualifier,_=measure_key(self.kind,subject["source"],self.loc["key"])
        subjects=verified_subjects(subject,row,self.kind)
        self.subject=literal(subjects) if subjects else None
        self.entity=(subject["source"]+" "+self.kind).strip()
        source_terms,ask_terms,_=PROPERTIES[self.kind]
        self.property=literal([*source_terms.split("|"),*ask_terms.split("|")])
        self.unit=unit_id(row["unit"])
        self.asked_unit=literal([self.unit,*UNIT_ALIASES[self.unit]],ignore_case=False)
        # Length units are shared by several relations, as are ounces. A unit
        # alone cannot choose an axis or distinguish capacity from mass.
        self.unit_identifies=sum(self.unit in units.split() for _,_,units in PROPERTIES.values())==1
        names={norm(row["product_name"]),*(norm(a) for a in row.get("aliases",[]) if len(a)>=3)}
        title=norm(row["product_name"]).split()
        if len(title)>1 and title[-1] in names:names.add(title[0]+" "+title[-1])
        self.names=literal(names)

    def matches(self,focus,predicate="",previous=None):
        if predicate or UNSAFE.search(focus):return False
        text=surface(focus)
        if any(x in text for x in "{}@#"):return False
        if self.subject:
            text,count=self.subject.subn(" ",text)
            if count!=1:return False
        if self.qualifier:
            text,count=literal(QUALIFIERS[self.qualifier]).subn(" ",text)
            if count!=1:return False
            if self.qualifier=="net" and self.kind=="mass":text=text.replace("重","重量",1) if "重量" not in text else text
        # A remaining qualifier cannot be transferred to the measured row.
        if any(literal(words).search(text) for words in QUALIFIERS.values()):return False
        open_amount=bool(re.search(r"多少|几|多大",text))
        text,unit_count=self.asked_unit.subn(" ",text)
        text,properties=self.property.subn(" ",text)
        if unit_count>1 or properties>2:return False
        if not properties and not (unit_count==1 and self.unit_identifies and open_amount):return False
        return not FILLER.sub("",text).strip()

    def allowed(self,focus,context,record):
        for part in (*context,focus):
            if (UNSAFE.search(part) or not DefinedFields.edition_supported(part,record) or
                    not CatalogueConstraints.from_request(norm(part)).permits(self.row,None,record)):
                return False
        # A different configuration, owner, region, or date in a prior buyer
        # statement cannot be silently overwritten by the nominal source row.
        for part in context:
            remainder,count=self.names.subn(" ",norm(part))
            if count>1 or CONTEXT_WORDS.sub("",remainder).strip():return False
        return True

    def decorate(self,answer):
        answer["facts"]["manufacturer_measurement"]=dict(property=self.kind,source_subject=self.entity,
            key=self.loc["key"],section=self.loc["section"],qualifier=self.qualifier,unit=self.row["unit"])
