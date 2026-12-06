"""Locate actual published product titles and complete rows in archived HTML."""

from dataclasses import dataclass
from functools import cached_property
from pathlib import PurePosixPath
import re
from urllib.parse import unquote, urlsplit

from catalogue_defined_field import DefinedFields
from catalogue_reading import CatalogueConstraints
from catalogue_source_claims import Node, Page
from catalogue_source_measure import CONTEXT_WORDS, FILLER, NEUTRAL, footnote, hidden, literal, norm, surface


@dataclass(frozen=True)
class TableRow:
    label: str
    value: str
    section: str
    lines: tuple[str, ...]
    has_footnote: bool


def visible_children(node):
    return [child for child in node.children if not hidden(child)]


def compact(text):
    return re.sub(r"[^a-z0-9]", "", norm(text))


def published_text(node):
    if hidden(node):
        return ""
    return surface(" ".join(published_text(part) if isinstance(part, Node) else part for part in node.parts))


def bind_title(page, row, publisher):
    headers = [node for node in page.nodes if node.tag == "h1" and not any(map(hidden, node.up()))]
    if len(headers) != 1:
        raise ValueError("Expected one visible product heading")
    header = headers[0]
    name = norm(row["product_name"])
    title = norm(published_text(header))
    if title == name:
        return header
    stem = compact(PurePosixPath(unquote(urlsplit(row["source_url"]).path)).stem)
    if not re.fullmatch(r"(?=.*\d)(?=.*[a-z])[a-z0-9]{4,}", stem):
        raise ValueError("URL lacks an exact product identifier")
    merchant, separator, model = name.partition(" ")
    if not separator or compact(merchant) != compact(publisher):
        raise ValueError("Registered name does not identify the manufacturer")
    if compact(model) == stem and title.startswith(name + " "):
        return header

    # Some manufacturer titles are generic. A model control immediately
    # before the title may identify a single active version. Its alternatives
    # are separate nodes and cannot stand in for the selected label.
    base = re.sub(r"\s+v\d+(?:\.\d+)*$", "", model)
    siblings = visible_children(header.parent) if header.parent else []
    position = siblings.index(header) if header in siblings else 0
    if not position or compact(base) != stem:
        raise ValueError("Published title does not match the exact model")
    adjacent = siblings[position - 1]
    if adjacent.tag == "div" and len(visible_children(adjacent)) == 1:
        adjacent = visible_children(adjacent)[0]
    if adjacent.tag == "label":
        parts = visible_children(adjacent)
        if len(parts) != 2 or parts[0].tag != "p" or parts[1].tag != "ul":
            raise ValueError("Model selector has no isolated active label")
        adjacent = parts[0]
    if adjacent.tag not in {"p", "span"} or norm(published_text(adjacent)) != model:
        raise ValueError("Active catalog variant differs from the fact")
    return header




def norm_key(text):
    return " ".join(norm(text).replace("‡","").replace("†","").split())


def lines_of(cell):
    """A text callback or an inline emphasis element is not a line break."""
    chunks = [[]]
    def visit(node):
        for part in node.parts:
            if isinstance(part,str):
                chunks[-1].append(part)
            elif part.tag in {"br","hr"}:
                chunks.append([])
            elif not hidden(part):
                block = part.tag in {"p","li","div"}
                if block:chunks.append([])
                visit(part)
                if block:chunks.append([])
    visit(cell)
    return tuple(line for parts in chunks if (line:=surface(" ".join(parts))))


NOTE_SECTIONS={"conditions","disclaimers","notes","footnotes","specification notes","disclaimers disclaimers"}


class TablePage(Page):
    def handle_endtag(self,tag):
        # A stray </br> has the HTML tree-builder meaning of <br>. Source
        # text on either side remains independent even in this older syntax.
        if tag=="br":
            self.handle_starttag("br",[])
        else:
            super().handle_endtag(tag)

    @cached_property
    def by_id(self):
        lookup={}
        for node in self.nodes:
            key=node.attrs.get("id")
            if key:lookup.setdefault(key,[]).append(node)
        return lookup

    def section_for(self,node,header,notes):
        lineage=list(node.up())
        if any(p.tag in {"aside","nav","footer"} for p in lineage):return
        article=next((p for p in header.up() if p.tag=="article"),None)
        if article and article not in lineage:return
        table=next((p for p in lineage if p.tag=="table"),None)
        if not table:return
        # Section identity must belong to this table or its immediate named
        # disclosure. A heading in a different accordion is not evidence.
        names=NOTE_SECTIONS if notes else NEUTRAL
        enclosure=next((p for p in lineage if p.tag in {"section","div","article","main"} and
                        (norm(p.attrs.get("id","")) in names or
                         set(norm(p.attrs.get("class","")).split()) & names or
                         any(c.tag in {"h2","h3","h4"} and norm(published_text(c)) in names
                             for c in visible_children(p)))),None)
        if not enclosure:return
        for container in lineage[:lineage.index(enclosure)]:
            # A nested product scope is a separate publisher assertion, even
            # if the parent page has one H1 and a valid catalogue URL.
            if (container.attrs.get("itemtype","").rstrip("/").lower().endswith("/product")
                    or any(k in container.attrs for k in ("data-sku","data-model","data-variant"))):
                return
            if container.tag in {"section","article"} and any(
                    c.role("heading") and norm(published_text(c)) not in names for c in visible_children(container)):
                return
        region=next((p for p in lineage if p.attrs.get("role")=="region"),None)
        if region:
            panels=self.by_id.get(region.attrs.get("id"),[])
            buttons=self.by_id.get(region.attrs.get("aria-labelledby"),[])
            if (panels!=[region] or len(buttons)!=1 or buttons[0].tag!="button" or
                    buttons[0].attrs.get("aria-controls")!=region.attrs.get("id") or
                    buttons[0].attrs.get("aria-expanded") not in {"true","false"} or
                    any(hidden(p) for p in buttons[0].up()) or enclosure not in buttons[0].up()):
                return
            for ancestor in lineage:
                if hidden(ancestor) and not (region in ancestor.children and
                        not hidden(region) and all(p is region or p.tag in {"style","script"} for p in ancestor.children)):
                    return
            return norm(published_text(buttons[0]))
        if any(hidden(p) for p in lineage):return
        caps=[p for p in visible_children(table) if p.tag=="caption"]
        tops=[p for p in visible_children(table) if p.tag=="thead"]
        if len(tops)==1:
            rows=visible_children(tops[0])
            if len(rows)==1 and rows[0].tag=="tr":
                labels=visible_children(rows[0])
                if len(labels)==1 and labels[0].tag=="th" and labels[0].attrs.get("colspan")=="2":
                    caps.extend(labels)
        if caps:return norm(published_text(caps[0])) if len(caps)==1 else None
        headings=self.headings_for(node)
        return next(iter(headings & names)) if len(headings & names)==1 and not headings-names else None

    def lookup(self,header,key,notes=False):
        result=[]
        for node in self.nodes:
            if node.tag!="tr":continue
            cells=[c for c in node.children if c.tag not in {"style","script"}]
            if len(cells)!=2:continue
            left,right=cells
            if (left.tag not in {"th","td"} or right.tag!="td" or hidden(left) or hidden(right) or
                    any(set(c.attrs) & {"rowspan","colspan"} for c in (left,right)) or
                    norm(published_text(left))!=norm(key)):continue
            section=self.section_for(node,header,notes)
            if section:
                result.append(TableRow(published_text(left),published_text(right),section,lines_of(right),
                                       footnote(node) or bool(re.search(r"[‡†*]",published_text(node)))))
        return result


def key_parts(text):
    return [scope_key(p) for p in re.split(r"\s+/\s+",text)]


def scope_key(key):
    # Before the same head, paper input capacity and input paper capacity
    # preserve both the direction and the material. Never sort arbitrary
    # words; "input of X" and "X of input" need not have equivalent roles.
    return re.sub(r"\b(input|output) (paper|sheet|media) (?=capacity\b)",r"\2 \1 ",norm_key(key))


def validate_notes(page,header,found,notes):
    if not isinstance(notes,list) or len(notes)>4 or bool(notes)!=found.has_footnote:
        raise ValueError("condition: unresolved or invented source footnote")
    if not notes:return
    observed=[]
    for note in notes:
        if not isinstance(note,dict) or set(note)!={"section","key","cell"}:
            raise ValueError("condition: invalid note locator")
        if not all(isinstance(t,str) and 0<len(t)<=1200 for t in note.values()):
            raise ValueError("condition: invalid note text")
        records=page.lookup(header,note["key"],True)
        if (len(records)!=1 or records[0].section!=norm(note["section"]) or
                records[0].value!=surface(note["cell"]) or scope_key(found.label) not in key_parts(note["key"])):
            raise ValueError("condition: footnote is not this printed key and full value")
        observed.append((records[0].section,norm_key(records[0].label),records[0].value))
    # A source may put more than one note under the same or a compound key.
    # Missing one could turn a limited measurement into an unconditional value.
    expected=set()
    for node in page.nodes:
        if node.tag!="tr":continue
        cells=[c for c in node.children if c.tag not in {"style","script"}]
        if len(cells)!=2:continue
        left,right=cells
        if scope_key(found.label) not in key_parts(published_text(left)):continue
        section=page.section_for(node,header,True)
        if section:expected.add((section,norm_key(published_text(left)),published_text(right)))
    if len(observed)!=len(set(observed)) or set(observed)!=expected:
        raise ValueError("condition: incomplete notes for this property")


# A complete printed key is universally usable. Compositional bilingual
# terms add question forms without changing a field's physical meaning.
GLOSS={
    "wifi":("WiFi","无线","Wi-Fi"),"wi-fi":("WiFi","无线","Wi-Fi"),
    "speeds":("速度","速率"),"speed":("速度","速率"),"wireless":("无线",),
    "standards and protocols":("标准和协议","无线标准","协议标准","协议"),
    "ethernet ports":("以太网接口","以太网端口","端口","网口"),
    "ports":("端口","接口"),"port":("端口","接口"),"processor":("处理器","CPU"),
    "dimensions":("尺寸","三维尺寸"),"unit":("整机","机身","本机"),
    "carton":("外箱","纸箱","包装箱"),"power source":("供电规格","电源规格","电源要求"),
    "power":("供电规格","电源规格"),"print":("打印",),"printing":("打印",),
    "resolution":("分辨率",),"standard":("标准",),"interface":("接口",),
    "package content":("包装清单","原厂随箱清单","包装内容"),
    "memory":("内存",),"weight":("重量",),"certified":("认证",),
    "automatic":("自动",),"duplex":("双面",),"paper":("纸张","纸"),
    "handling size for":("尺寸","规格"),"input":("输入","进纸"),"output":("输出","出纸"),
    "capacity":("容量","容量上限"),"recommended":("推荐","建议"),
    "monthly":("月","每月"),"maximum":("最大","最高"),"duty cycle":("负荷","负荷量"),
    "volume":("量",),"first page out time":("首页输出时间","首页打印时间"),
    "black":("黑白","黑色"),"print speed":("打印速度","打印速率"),
    "usb support":("USB支持","USB接口规格"),"range":("覆盖范围",),
    "antenna":("天线",),"antennas":("天线",),
}


def field_forms(label):
    import itertools
    # Parentheses carrying a unit or explicitly printed dimension order are
    # rendered verbatim in the answer. Other parenthetic qualifiers remain.
    text=norm_key(label)
    text=re.sub(r"\s*\((?:w[×x]d[×x]h|sheets)\)$","",text)
    if text.endswith("(max. ppm)") or text.endswith("(max. sec.)"):
        text="maximum "+text[:text.rfind("(")].strip()
    original=text
    groups=[]
    while text:
        token=next((k for k in sorted(GLOSS,key=len,reverse=True) if text==k or text.startswith(k+" ")),None)
        if token is None:return {surface(label)}
        groups.append(GLOSS[token]);text=text[len(token):].strip()
    forms={surface(label)," ".join(original.split()),*("".join(p) for p in itertools.product(*groups))}
    return forms


def literal_selector(value):
    return re.compile(r"(?<![A-Za-z0-9.])"+re.escape(surface(value)).replace(r"\ ",r"\s*")+r"(?![A-Za-z0-9.])",re.I)


def check_units(unit,key,value):
    if not unit:return
    if unit=="boolean":
        if not re.fullmatch(r"(?:yes|no)(?:\s*\([^()]+\))?",value,re.I):
            raise ValueError("unit: source is not a published boolean")
        return
    actual=norm(key+" "+value)
    for piece in re.sub(r"\s*\(as printed\)$","",unit).split(";"):
        token=norm(piece)
        if token=="in" and '"' in value:continue
        if token=="seconds" and re.search(r"\bsec\.",actual):continue
        if token=="pages/month" and "monthly" in actual and re.search(r"\bpages?\b",actual):continue
        if any(re.search(r"(?<![a-z])"+re.escape(t)+r"(?![a-z])",actual) for t in {token,token.rstrip("s")}):continue
        raise ValueError("unit: unit is not printed in this label and value")


def conflicting_dimensions(value):
    # This is only a contradiction check. Nothing computed here is delivered
    # as a manufacturer value. Intervals follow the printed decimal precision.
    from decimal import Decimal
    number=r"(\d+(?:\.\d+)?)"
    triple=r"\s*[×x]\s*".join([number]*3)
    m=re.fullmatch(triple+r"\s*in\s*\("+triple+r"\s*mm\)",value,re.I)
    if not m:return False
    def interval(number,scale):
        mid=Decimal(number);half=Decimal(1).scaleb(mid.as_tuple().exponent)/2
        return (mid-half)*scale,(mid+half)*scale
    for inch,mm in zip(m.groups()[:3],m.groups()[3:]):
        a,b=interval(inch,Decimal("25.4"));c,d=interval(mm,Decimal(1))
        if b<c or d<a:return True
    return False


def validate_notices(page,spec,key,value):
    notices=spec.get("notices",[])
    if not isinstance(notices,list) or len(notices)>8 or any(not isinstance(t,str) or not 8<len(t)<=2400 for t in notices):
        raise ValueError("condition: invalid publication notice")
    if len(set(notices))!=len(notices):raise ValueError("condition: repeated publication notice")
    # Notices may only constrain. They cannot supply units, justify a line
    # projection, pick a product, or establish an unsupported answer.
    for note in notices:
        hits=[n for n in page.nodes if n.tag=="p" and published_text(n)==surface(note)
              and not any(hidden(a) or a.tag in {"aside","nav","footer"} for a in n.up())]
        if len(hits)!=1:raise ValueError("condition: notice is not a unique full visible paragraph")
    # For a published data rate, do not remove the manufacturer's identified
    # nominal-vs-actual or client capability caveats from the answer.
    must=set()
    if re.search(r"\b(?:rates?|speeds?)\b",key,re.I) and re.search(r"\b[KMGT]bps\b",value,re.I):
        for n in page.nodes:
            if n.tag!="p" or any(hidden(a) or a.tag in {"aside","nav","footer"} for a in n.up()):continue
            if not any(re.search(r"(?:^|[-_ ])(?:notes?|disclaimers?|footnotes?)(?:[-_ ]|$)",a.attrs.get("class",""),re.I) for a in n.up()):continue
            paragraph=published_text(n)
            if (re.search(r"\b(?:actual|maximum)\b.{0,35}\b(?:speed|rate)s?\b",paragraph,re.I)
                or any(t.lower() in paragraph.lower() for t in re.findall(r"\b[A-Z]{2,}\d{2,}\b",value))):
                must.add(paragraph)
    if must!={surface(t) for t in notices}:
        raise ValueError("condition: missing or unrelated published rate caveat")


def validate(contract,row,record,page,owners):
    spec=contract["source_table"]
    if (not isinstance(spec,dict) or set(spec)-{"aliases","footnotes","quote_only","notices"}!={"section","key","cell","projection","selector"} or
        any(not isinstance(spec[k],str) or len(spec[k])>1800 for k in ("section","key","cell","projection","selector"))):
        raise ValueError("row: invalid table contract")
    if record.issuer!="manufacturer" or record.publication not in {"product_page","specification"} or owners!={row["product_id"]}:
        raise ValueError("owner: needs a single archived manufacturer product")
    if contract["conditions"] or row.get("qualifier"):
        raise ValueError("condition: unverified external scope")
    if "quote_only" in spec and spec["quote_only"] is not True:
        raise ValueError("projection: quote_only must be explicitly true")
    if spec.get("quote_only") and spec["projection"]!="whole":
        raise ValueError("projection: literal quoting requires a complete published row")
    header=bind_title(page,row,record.publisher_id)
    key=spec["key"];selector=spec["selector"];mode=spec["projection"]
    if norm(key)!=norm(row["label"]):raise ValueError("row: different catalog field")
    rows=page.lookup(header,key)
    if len(rows)!=1:raise ValueError("row: absent or competing published rows")
    found=rows[0]
    if found.section!=norm(spec["section"]):raise ValueError("section: different printed section")
    if surface(spec["cell"])!=found.value:raise ValueError("row: full printed cell differs")
    value=surface(row["value"])
    if re.search(r"\b(?:v(?:er(?:sion)?)?\.?\s*\d+(?:\.\d+)*)\b",value,re.I):
        versions=lambda t:{x.lower().replace(" ","") for x in re.findall(r"\bV\d+(?:\.\d+)*\b",t,re.I)}
        if not versions(value) or versions(value)!=versions(row["product_name"]):
            raise ValueError("owner: incompatible published version in value")
    if mode=="whole":
        if selector or value!=found.value:raise ValueError("projection: expected the complete cell")
    elif mode=="line":
        if (not selector or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .-]{0,48}:?",selector) or
            len(found.lines)<2 or found.lines.count(value)!=1 or
            [line for line in found.lines if literal_selector(selector).search(line)]!=[value]):
            raise ValueError("projection: not one complete uniquely identified structural line")
        # Detached text may govern subsequent lines. Never detach a row-wide
        # configuration or exclusion from the property it restricts.
        if any(re.search(r"\b(?:except|unless|only|when|without|provided|requires?|subject to|for use)\b|[†‡*]",line,re.I)
               for line in found.lines if line!=value):
            raise ValueError("condition: a sibling line may limit this item")
    else:raise ValueError("projection: unknown projection method")
    if (not spec.get("quote_only") and ((not row["unit"] and re.fullmatch(r"[\d.,]+",value))
                                       or conflicting_dimensions(value))):
        raise ValueError("unit: ambiguous source scale requires explicit whole-row quotation")
    validate_notices(page,spec,key,value)
    check_units(row["unit"],key,value)
    validate_notes(page,header,found,spec.get("footnotes",[]))
    aliases=spec.get("aliases",[])
    if (not isinstance(aliases,list) or len(aliases)>16 or
            any(not isinstance(a,str) or a not in field_forms(key) for a in aliases)):
        raise ValueError("row: alias is not independently grounded in the printed key")



TABLE_UNSAFE=re.compile(r"如果|假设|并非|不是|不含|不确定|撤销|撤回|说错|换成|改成|改装|加装|"
                        r"实物|实际|实测|收到|实收|订单|卖家|商家|店铺|第三方|保证|兼容|合计|"
                        r"相差|换算|据说|旧版|新版|最新版|(?:if|unless|actual|modified|measured|without)\b",re.I)
NOMINAL=re.compile(r"原厂|官网|制造商|厂商|标称|官方|规格表|技术表|原表|资料表",re.I)
OPEN_FILLER=re.compile(r"标称|官方公布|资料页|原表|一项|这一栏|一栏|列为|标的是|是多少|怎么写|是怎样的|"
                       r"是什么|有几个|几个|有几|有哪些|有哪些项目|列了哪些|列的什么|能否|是否|支持吗|"
                       r"给我|告诉我|请告诉|请列出|[，,:：;；]")
HEADING_UNIT=re.compile(r"\(\s*(?:max\.\s*)?([a-z]+)\s*\)$",re.I)


QUOTE_REQUEST=re.compile(r"(?:原表数值|原始数值|原表数字|原文整行|原表整行|原表原值|(?:按原表)?原样(?:列出|抄写|抄录))")



# The request can use the source's head noun when a *different* required
# operand is explicit. A frequency alone can never select a rate or protocol.
def request_terms(spec):
    key=spec["key"]
    stem=norm_key(key)
    physical_axis=re.search(r"\(\s*([wdh]\s*[×x]\s*[wdh]\s*[×x]\s*[wdh])\s*\)$",stem)
    forms=set(field_forms(key))
    if physical_axis:
        stem=stem[:physical_axis.start()].strip()
        for label in field_forms(stem):
            forms.update([label+"("+physical_axis[1]+")",label+" ("+physical_axis[1]+")"])
    plain=re.sub(r"\s*\((?:sheets|ppm|sec\.?)\)$","",stem)
    forms.add(plain)
    # In Chinese the directional verb already includes the paper noun.
    if re.search(r"\b(?:paper (?:input|output)|(?:input|output) paper)\b",plain):
        for form in field_forms(key):
            for direction in ("进纸","出纸"):
                for material in GLOSS["paper"]:
                    forms.add(form.replace(direction+material,direction).replace(material+direction,direction))
    fit=re.fullmatch(r"(.+?) (?:handling )?size for (.+)",plain)
    if fit and fit[1] in GLOSS:
        for purpose in field_forms(fit[2]):
            for subject in GLOSS[fit[1]]:
                forms.update((purpose+subject+"尺寸",purpose+subject+"规格",purpose+subject+"型"))
    if spec["selector"]:
        if " and " in plain:
            for term in plain.split(" and "):
                forms.add(term)
            if re.search(r"\bstandards?\b",plain):forms.add("标准")
        head=plain.split()[-1]
        if head in {"rates","rate","speeds","speed"}:forms.update(("速率","速度",head))
    if re.search(r"\bpower(?: (?:input|source))?$",plain) and spec["projection"]=="whole" and re.search(r"\bV\b",spec["cell"]):
        forms.update(("电源输入","供电输入","输入电源规格"))
    return forms,physical_axis


# Only nominal speech, not properties, values, physical/conditional states,
# or a new model, can disappear from the original request.
SPEECH=re.compile(r"(?:(?:请帮我|请把|我想问|我想看|我要查|请告诉我|怎么标|如何标注|"
                  r"原样|如实|原文|列(?:了|有|出)?|哪些(?:东西|项目|规格)?|又|分别|各|"
                  r"上面|写着|指的|按|[，,:：;；。？?\s])+)")
SHARED_PREDICATE=re.compile(r"(?:(?:分别|各|各自)\s*)?(?:(?:是|为|有)?多少|是什么|怎么(?:标|写)|"
                            r"如何(?:标注|列出)|有(?:哪些|几个))(?:数值|项目)?[？?]?")
HISTORY_SPEECH=re.compile(r"正在|在|比较|比对|查阅|核查|使用|用|标明|写明|所指|页面|网页|那台|这台|这个|那款|"
                          r"此款|关于|对应|这一个|手边|看中|看的|只对照|对照")
NON_ACTUAL=re.compile(r"(?:不是|并非|不问|不查|不看)(?:我(?:的|这台)?|个人)?(?:实测|实物|实际测量|当前实物|个人订单)")
OTHER=re.compile(r"(?:不是|并非|不问|不查|不看)\s*(.+)")
SCOPE_SPLIT=re.compile(r"[，,。；;：:]")




EDITION=r"(?:硬件|产品|设备)?(?:版本|版次|修订号)"
UNKNOWN_REVISION=re.compile(r"(?:(?:还|尚)?(?:没|未)(?:有)?(?:看到|查到|核实|确认|标明|核对)?|不知道|不确定|不清楚)\s*"+EDITION+
                            "|"+EDITION+r"\s*(?:不详|不明|未知|未核实|未确认|不确定|没看到)")
VERSION_MODEL=re.compile(r"\s+(?:(?:version|revision|rev\.?)\s*|v)\d+(?:\.\d+)*$",re.I)
SCOPE_INTEREST=re.compile(r"(?:也|另外|同时)?(?:我)?(?:也)?(?:想|希望)(?:核对|核实|看一下|查查)(?:自己|我)?(?:买到|收到)的(?:那|这)?一?(?:件|台|个)")
def current_edition(history,ask,versions):
    """An unresolved model version is local to its named series. Only a
    later affirmative, complete model declaration can retire that event."""
    if not any(UNKNOWN_REVISION.search(t) for t in (*history,ask)):return set(),set()
    pending=set();stale=set()
    for index,sentence in enumerate((*history,ask)):
        for sku,claim in versions.items():
            if not claim.family.search(sentence):continue
            if UNKNOWN_REVISION.search(sentence):
                pending.add(sku)
                # Only retire a pure identity statement. A withdrawn, private,
                # physical, or differently conditioned statement stays active.
                rest=claim.family.sub(" ",norm(sentence))
                rest=UNKNOWN_REVISION.sub(" ",rest)
                rest=re.sub(r"我|手头|只|知道|是|型号|款|这台|硬件|[，,。；;\s]","",rest)
                if not rest:stale.add((sku,index))
            elif claim.owners.search(sentence) and not re.search(r"不|没|未|可能|或者|还是|如果|朋友|同事|听说|据说|[?？]",sentence):
                residue=claim.owners.sub(" ",norm(sentence))
                if not CONTEXT_WORDS.sub("",HISTORY_SPEECH.sub("",residue)).strip():
                    pending.discard(sku)
    retired={i for sku,i in stale if sku not in pending}
    return pending,retired



def registered_table_names(registry,catalogue):
    names={}
    for sku,items in registry.by_product.items():
        if not any("source_table" in c for c in items):continue
        title=norm(catalogue.products[sku]["name"])
        words=title.split()
        terms={title," ".join(words[1:])}
        terms.update(w for w in words[1:] if re.fullmatch(r"(?=.*[a-z])(?=.*\d)[a-z0-9-]{3,}",w))
        for term in terms-{""}:names.setdefault(term,set()).add(sku)
    return names


class TableQuestion:
    kind="archived_table"
    def __init__(self,contract,row,other_models=None):
        self.row=row
        self.spec=spec=contract["source_table"]
        self.entity=spec["key"]+" "+spec["selector"]
        self.other_models=other_models or {}
        terms,self.axes=request_terms(spec)
        self.terms=literal(terms)
        self.selector=literal_selector(spec["selector"].rstrip(":")) if spec["selector"] else None
        self.count_name=None
        value=surface(row["value"])
        if self.selector and re.fullmatch(r"\d+\s*[×x]\s+.{1,95}",value,re.I):
            # An explicit multiplier counts only the object on the same
            # source line. The network role and connector must both survive.
            selector=spec["selector"]
            head=value.rsplit(" ",1)[-1].lower()
            head_terms={"port":("口","端口","接口","网口"),"ports":("口","端口","接口","网口"),
                        **{h:GLOSS[h] for h in ("antenna","antennas")}}.get(head,())
            self.count_name=literal(head_terms) if head_terms else None
            self.selector_is_head=bool(re.search(r"\b"+re.escape(head)+r"$",selector,re.I))
            self.simple_count_head=(self.selector_is_head and head in {"antenna","antennas"})
        product=surface(row["product_name"])
        # Names stripped to the manufacturer model must still retain the
        # complete version; marketing-series aliases are not owner evidence.
        self.owners=literal([product,product.partition(" ")[2]] if " " in product else [product])
        base=VERSION_MODEL.sub("",product)
        self.family=literal([base,base.partition(" ")[2]]) if base!=product and " " in base else None
        self.raw_number=not row["unit"] and bool(re.fullmatch(r"[\d.,]+",value))

    def matches(self,focus,predicate="",previous=None):
        if predicate and not SHARED_PREDICATE.fullmatch(surface(predicate)) or TABLE_UNSAFE.search(focus):return False
        text=surface(focus)
        text=QUOTE_REQUEST.sub(" ",text)
        text=re.sub(r"(?:标注|标明|列出|列示)的","",text)
        text=re.sub(r"哪些(?:东西|项目)","哪些",text)
        if self.axes:
            # The printed axis order may also appear beside its Chinese name.
            # Distinct axis orders and single-axis questions retain their text.
            axis_order=r"\s*[×x]\s*".join(re.findall(r"[wdh]",self.axes[1],re.I))
            text=re.sub(r"\(\s*"+axis_order+r"\s*\)"," ",text,flags=re.I)
            if self.spec["key"].strip().lower().startswith("dimensions"):
                text=re.sub(r"(?:整机|机身|本体)(?=\s*尺寸)","",text)
        maximum=surface(self.spec["key"]).lower().endswith(("(max. ppm)","(max. sec.)"))
        if maximum:
            text,n=re.subn(r"最高|最大|上限","",text)
            if n==1:text="最高"+text
            if n>1:return False
        field_match=self.terms.search(text)
        if field_match:text=self.terms.sub(" ",text,count=1)
        if self.selector:
            text,n=self.selector.subn(" ",text)
            if not n and self.count_name and self.simple_count_head:
                text,n=self.count_name.subn(" ",text)
            if not n and self.count_name and self.selector_is_head:
                # A partial interface family is enough for a nominal spec
                # only if the complete cell contains exactly one such object.
                family=self.spec["selector"].split(" ")[0]
                wording=self.spec["cell"]
                if (len(family)>1 and family.isascii() and family.isalpha() and
                    literal_selector(family).search(self.spec["key"]) and
                    len(re.findall(r"\bports?\b",wording,re.I))==1 and
                    re.search(r"规格|参数|原表",text) and self.count_name.search(text)):
                    text,n=literal_selector(family).subn(" ",text)
                    field_match=n==1
            if n!=1:return False
            if self.count_name:
                modifiers=re.fullmatch(r"\d+\s*[×x]\s+(.+?)\s+"+re.escape(self.spec["selector"])+r"\s+Ports?",surface(self.row["value"]),re.I)
                if modifiers and re.fullmatch(r"[A-Za-z][A-Za-z -]{1,30}",modifiers[1]):
                    text=literal([modifiers[1]]).sub(" ",text,count=1)
                text,h=self.count_name.subn(" ",text)
                if h>1:return False
                counted=bool(re.search(r"数量|几个|几根|几条|几个|多少(?:个|根|条)",text))
                text=re.sub(r"数量|个数|有多少个|有几个|几个|几根|几条|多少(?:个|根|条)"," ",text)
                if not field_match and not (counted and (h or self.selector_is_head)):return False
            elif not field_match:return False
        elif not field_match:return False
        if re.search(r"标称|原表",text):text=NOMINAL.sub(" ",text)
        return not FILLER.sub("",SPEECH.sub("",OPEN_FILLER.sub("",text))).strip()

    def allowed_ask(self,focus,context,record,original,premises,predicate=""):
        # A distributed "how is it printed" may apply to a complete source
        # axis list. The nominal checker still refuses reordered axes, unit
        # conversions and the actual dimensions of a buyer's own device.
        axis_quote=bool(self.axes and re.search(r"[wdh]\s*[×x]\s*[wdh]\s*[×x]\s*[wdh]",original,re.I)
            and re.search(r"(?:怎么|如何)(?:标|写|列)",original+" "+predicate)
            and self.matches(original,predicate))
        if self.spec.get("quote_only") and not (axis_quote or QUOTE_REQUEST.search(original) or
            any(QUOTE_REQUEST.fullmatch(t.strip("。，,；; ")) for t in premises)):return False
        if not any(self.owners.search(s) for s in (*context,original)):return False
        if TABLE_UNSAFE.search(focus):return False
        for part in (*context,focus):
            if (not DefinedFields.edition_supported(part,record) or
                    not CatalogueConstraints.from_request(norm(part)).permits(self.row,None,record)):return False
        anchored=any(self.owners.search(s) for s in (*context,original))
        for sentence in context:
            for clause in SCOPE_SPLIT.split(surface(sentence)):
                if (NOMINAL.search(original) and self.owners.search(sentence) and NOMINAL.search(sentence)
                        and SCOPE_INTEREST.fullmatch(clause.strip())):continue
                if not clause:continue
                if sentence in premises and QUOTE_REQUEST.fullmatch(clause.strip()):continue
                if anchored and NON_ACTUAL.fullmatch(clause.strip()):continue
                # Only an explicitly negated other catalogue model can be
                # excluded. A source condition, owner correction, or actual
                # state still blocks this row even after an earlier title.
                excluded=OTHER.fullmatch(clause.strip())
                if anchored and excluded:
                    ids=self.other_models.get(norm(excluded[1]),set())
                    if len(ids)==1 and self.row["product_id"] not in ids:continue
                if TABLE_UNSAFE.search(clause):return False
                text,n=self.owners.subn(" ",norm(clause))
                if n>1 or CONTEXT_WORDS.sub("",HISTORY_SPEECH.sub("",text)).strip():return False
        return bool(anchored)

    def customer_matches(self, focus, predicate):
        """Consume an explicit question operator only when the printed field licenses its type."""
        text=surface(focus)
        if TABLE_UNSAFE.search(text) or self.spec.get("quote_only"):return False
        if self.matches(text,predicate):return True
        if self.row["unit"]=="boolean":
            # Negated, conditional and different capabilities must leave unmatched text.
            m=re.fullmatch(r"(?:它|这款|这台)?(?:会|能|可不可以|能不能|是否会|是否能)(.+?)(?:吗|么|呢)?[?？]?",text)
            return bool(m and self.matches(m[1],predicate))
        unit=HEADING_UNIT.search(norm_key(self.spec["key"]))
        if unit and unit[1]=="sheets":
            m=re.fullmatch(r"(.+?)(?:多少|几)\s*(?:张|sheets?)[?？]?",text,re.I)
            return bool(m and self.matches(m[1],predicate))
        if unit and unit[1]=="ppm" and "max." in norm_key(self.spec["key"]):
            # ppm supplies the rate relation. Colour and operation still have to
            # be present in the raw question and the source heading.
            m=re.fullmatch(r"(.+?)每分钟(?:能|可)?(?:打印|输出)?(?:多少|几)页[?？]?",text)
            if m and not predicate:
                head=norm_key(self.spec["key"]).partition("(")[0].strip()
                if not head.endswith(" speed"):return False
                words=field_forms(head.removesuffix(" speed"))
                field=literal(words)
                remainder,n=field.subn(" ",m[1])
                remainder=NOMINAL.sub("",remainder)
                return n==1 and bool(re.fullmatch(r"\s*(?:最大|最高|上限|峰值)\s*",remainder))
        if self.selector and re.search(r"\b(?:rates?|speeds?)\b",self.spec["key"],re.I):
            if any(re.search(r"\bmaximum\b.{0,45}\brates?\b",note,re.I) for note in self.spec.get("notices",())):
                text,n=re.subn(r"最大|最高|峰值", "",text)
                return n==1 and self.matches(text,predicate)
        return False

    def single_choice(self,sentence):
        # A single buyer assertion can explicitly identify A and exclude B.
        # This cannot establish an option discussed by someone else, resolve a
        # comparison between objects, or extrapolate from a model suffix.
        clauses=[c.strip() for c in SCOPE_SPLIT.split(surface(sentence)) if c.strip()]
        if len(clauses)!=2:return False
        positive,negative=clauses
        rest,count=self.owners.subn(" ",norm(positive))
        denial=OTHER.fullmatch(negative)
        if not denial or count!=1 or TABLE_UNSAFE.search(positive):return False
        if CONTEXT_WORDS.sub("",HISTORY_SPEECH.sub("",rest)).strip():return False
        excluded=self.other_models.get(norm(denial[1]),set())
        return len(excluded)==1 and self.row["product_id"] not in excluded

    def continues(self,focus,predicate,prior):
        # A bare parallel selector inherits only a previously proven field
        # on the same product, document and exact source row.
        if (not isinstance(prior,TableQuestion) or predicate or not self.selector or
                not prior.selector or self.entity==prior.entity or
                self.row["product_id"]!=prior.row["product_id"] or self.row["source_record"]!=prior.row["source_record"] or
                any(self.spec[k]!=prior.spec[k] for k in ("key","cell","section")) or TABLE_UNSAFE.search(focus)):
            return False
        rest,count=self.selector.subn(" ",surface(focus))
        return count==1 and not re.sub(r"[\s。？?]|呢|那|那么","",rest)

    def decorate(self,answer):
        spec=self.spec
        text,proof=table_evidence(self.row,spec)
        answer["facts"]["manufacturer_table"]=proof
        answer["text"]=text


def table_evidence(row,spec):
    notes=[n["cell"] for n in spec.get("footnotes",())]
    proof={k:spec[k] for k in ("section","key","cell","projection","selector")}
    proof.update(value=row["value"],conditions=notes,notices=list(spec.get("notices",())),
                 quote_only=spec.get("quote_only",False))
    text=f'{row["product_name"]} 的厂商规格表「{spec["key"]}」列为 {row["value"]}。'
    # If the unit is only printed in the heading, the quoted heading must
    # remain alongside the number; the catalog metadata is not a second unit.
    if not row["unit"] and re.fullmatch(r"[\d.,]+",surface(row["value"])):
        text+=" 该原表行未注明单位。"
    if proof["quote_only"] and conflicting_dimensions(surface(row["value"])):
        text+=" 以上两组尺寸均按厂家原表抄录，未作单位换算。"
    if notes:text+=" 厂商注明的适用条件："+" ".join(notes)
    if proof["notices"]:text+=" 厂商页面另有以下说明："+" ".join(proof["notices"])
    return text,proof
