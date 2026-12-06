"""Resolve measured specifications in ruled manufacturer tables and their nested matrices."""
from io import BytesIO
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from catalogue_defined_field import DefinedFields
from catalogue_manual_cells import ManualArchive
from catalogue_quantity_claims import ACTUAL, BODY
from catalogue_reading import CatalogueConstraints


def canonical(value):
    text=unicodedata.normalize("NFKC",value or "").casefold()
    text=re.sub(r"(?<=\d)\s*(?=mm\b|cm\b|kg\b|g\b|μm\b|in\b)"," ",text)
    return " ".join(text.split())


# Entries describe a manufacturer's table key and the request's measured
# property. Product names and catalogue IDs do not participate.
FIELDS={
    "effective_pixels":("Effective Pixels",r"有效(?:感光)?像素(?:数|数量)?|effective\s*pixels"),
    "total_pixels":("Total Pixels",r"总像素(?:数|数量)?|像素总数|total\s*pixels"),
    "pixel_pitch":("Pixel Unit",r"像素单元(?:尺寸|大小)?|像元(?:尺寸|大小|间距)|单(?:个|颗)像素(?:尺寸|大小)|pixel\s*unit"),
    "lens_mount":("Lens Mount",r"镜头卡口(?:类型)?|卡口(?:类型|规格|系统)?|lens\s*mount"),
    "dimensions":("Dimensions (W x H x D)",r"(?:机身|整机|外形)?尺寸|机身三围|宽[、,，及和与 ]*高[、,，及和与 ]*深|长宽高|dimensions"),
    "temperature":("Working Temperature Range",r"(?:工作|运行|使用|操作|环境)温度(?:范围|区间)?|working\s*temperature(?:\s*range)?"),
    "humidity":("Working Humidity Range",r"(?:工作|运行|使用|操作|环境)湿度(?:上限|范围)?|working\s*humidity(?:\s*range)?"),
    "mass":("Weight",r"机身重量|重量|质量|多重|多沉|weight"),
}
SOURCE_KEYS={canonical(k):name for name,(k,_) in FIELDS.items()}
SIMPLE={kind: re.compile(pattern,re.I) for kind,(_,pattern) in FIELDS.items()}
REQUEST_UNITS={
    "effective_pixels":r"百万像素|megapixels?|\bmp\b", "total_pixels":r"百万像素|megapixels?|\bmp\b",
    "pixel_pitch":r"微米|μm", "dimensions":r"毫米|英寸|\bmm\b|inches",
    "temperature":r"摄氏度|华氏度|[°度][cf]?|℃|℉", "humidity":r"百分比|%",
    "mass":r"克|\bg\b",
}
COLORS={"black":"黑色","white":"白色","silver":"银色","red":"红色","blue":"蓝色"}
COLOR=re.compile("|".join([*COLORS,*[v[0]+r"(?:色|款|机身)" for v in COLORS.values()]]),re.I)
CHANGE=re.compile(r"改成|改为|改按|换成|更正|纠正|撤回|不再|后来|重新确认|instead|changed",re.I)
ASSEMBLED=re.compile(r"(?:装(?:入|有|上|了)?|包含|包括|含|带(?:上)?|连同|计入)\s*(?:原厂)?电池\s*(?:以及|和|与|及|、|跟)\s*(?:存储|储存|内存|记忆|sd)?卡",re.I)
BARE_BODY=re.compile("(?:"+BODY.pattern+"|单机身)",BODY.flags)
DECLARATION=r"^(?:(?:我|我们)?(?:现在|这次|本次)?(?:想|要)?(?:咨询|查|问|核对|核实|确认|选择|选定)(?:的(?:商品|产品|型号)?)?(?:是|为)?\s*)?"
NEGATIVE=re.compile(r"实际|实测|改装|第三方|另配|包装|配件|镜头盖|维修|截图|序列号|不是|并非|不算|不含|不带|不装|没有|若是|假设|撤回|不确定|不清楚")
FILLER=re.compile(r"(?:原厂|官网|官方|厂家|产品|资料|规格(?:表)?|说明书|表格|手册|标称|标示|标注|公开|"
                  r"这台|这款|该款|相机|机身|所列|列出|写的|给出|公布|请问|请查|查一下|想知道|"
                  r"按|在|中|里|的|其|它|约|大约|大概|为|是|有|多少|什么|哪种|何种|具体|"
                  r"分别|各|又|呢|吗|么|[?？。:：,，、\s])+")


def inside(outer,inner):
    return outer[0]<=inner[0] and outer[1]<=inner[1] and inner[2]<=outer[2] and inner[3]<=outer[3]


class PdfSpecs(ManualArchive):
    def tables(self,number):
        if number not in self.pages:
            import pdfplumber
            with pdfplumber.open(BytesIO(self.data)) as doc:
                if not 1<=number<=len(doc.pages):
                    raise ValueError("PDF specification page out of range")
                tables=[]
                for table in doc.pages[number-1].find_tables():
                    rows=tuple(tuple((cell, canonical(text)) for cell,text in zip(shape.cells,texts,strict=True))
                               for shape,texts in zip(table.rows,table.extract(),strict=True))
                    tables.append((table.bbox,rows))
                self.pages[number]=tables
        return self.pages[number]

    def row(self,loc):
        tables=self.tables(loc["page"])
        found=[]
        for box,rows in tables:
            section=None
            for row in rows:
                if len(row)!=2:
                    continue
                (label_box,label),(value_box,value)=row
                if (label_box and not value_box and label_box[0]==box[0] and label_box[2]==box[2]):
                    section=label
                elif (label_box and value_box and section==canonical(loc["section"])
                        and label==canonical(loc["key"])):
                    found.append((value_box,value))
        if len(found)!=1:
            raise ValueError("PDF specification section or row is ambiguous")
        return found[0]

    def matrix(self,loc,parent):
        selected=[]
        for box,rows in self.tables(loc["page"]):
            if not inside(parent,box) or len(rows)<2 or len(rows[0])!=4:
                continue
            heads=rows[0]
            if heads[1][1]!="exterior color" or heads[2][1]!="weight" or not heads[1][0] or not heads[2][0]:
                continue
            for row in rows[1:]:
                if len(row)!=4 or not row[1][0] or row[1][1]!=canonical(loc["color"]):
                    continue
                color_box=row[1][0]
                if not heads[1][0][0]<=color_box[0]<color_box[2]<=heads[1][0][2]:
                    continue
                y=(color_box[1]+color_box[3])/2
                groups=[key for other in rows[1:] for r,key in other[:1] if r and r[1]<y<r[3]]
                if groups!=[canonical(loc["configuration"])]:
                    continue
                for cell,word in row[2:]:
                    if (cell and cell[1]<=y<=cell[3] and heads[2][0][0]<=cell[0]<cell[2]<=heads[2][0][2]
                            and word==canonical(loc["cell"])):
                        selected.append(word)
        if len(selected)!=1:
            raise ValueError("PDF specification matrix conditions or value disagree")
        return selected[0]


def configuration(source):
    name=re.sub(r"\s*\*\d+$","",canonical(source))
    return {"body only":"body_only","body (including battery and card)":"including_battery_and_card"}.get(name)


def validate(contract,row,record,pdf,owners):
    spec=contract["pdf_spec"]
    if not isinstance(spec,dict) or set(spec)!={"kind","locator"} or spec["kind"] not in FIELDS:
        raise ValueError("Invalid PDF specification declaration")
    kind=spec["kind"]
    loc=spec["locator"]
    required={"page","section","key","cell"}|({"color","configuration"} if kind=="mass" else set())
    if (not isinstance(loc,dict) or set(loc)!=required or type(loc["page"]) is not int
            or any(not isinstance(loc[k],str) or not 1<=len(loc[k])<=600 for k in required-{"page"})):
        raise ValueError("Invalid PDF specification locator")
    if (record.issuer!="manufacturer" or record.publication!="specification" or owners!={row["product_id"]}
            or canonical(loc["key"])!=canonical(FIELDS[kind][0])):
        raise ValueError("PDF specification has the wrong publication, owner or key")
    # A one-product source must identify the complete model on its own
    # published document URL. Adjacent model suffixes remain significant.
    model=canonical(row["product_name"]).removeprefix(canonical(record.publisher_id)+" ")
    tokens=re.findall(r"[a-z0-9]+",model)
    filename=unquote(urlsplit(row["source_url"]).path.rsplit("/",1)[-1]).casefold()
    if not tokens or not re.fullmatch(r"(?:(?:[a-z0-9]+)[_-])*"+"[-_ ]+".join(map(re.escape,tokens))+
                                      r"(?:[-_ ]+(?:spec|specs|technical|data|sheet|specifications))*\.pdf",filename):
        raise ValueError("PDF source does not identify one complete model")
    path=[canonical(t) for t in row["source_section"].split("/")]
    page=re.search(r"\bp(?:age)?\.?\s*(\d+)\b",path[0])
    key=canonical(loc["key"])
    scoped_label=(len(path)==2 and path[-1]==canonical(loc["section"]) and canonical(row["label"])==key)
    if (not page or int(page[1])!=loc["page"] or len(path)<2 or not (scoped_label or path[-1] in {key,key.split(" (")[0]})
            or len(path)>2 and path[-2]!=canonical(loc["section"])):
        raise ValueError("PDF locator disagrees with the sealed fact section")
    box,cell=pdf.row(loc)
    value=canonical(row["value"]+" "+row["unit"])
    if kind=="mass":
        cfg=configuration(loc["configuration"])
        color=canonical(loc["color"])
        label=canonical(row["label"])
        if (not cfg or color not in COLORS or contract["conditions"]!={"configuration":cfg,"exterior_color":color}
                or label!=("body only" if cfg=="body_only" else "body including battery and card")+", "+color
                or not re.fullmatch(r"(?:approx\.?\s+)?[\d.]+\s*(?:g|kg|lb|lbs\.?)",value)
                or pdf.matrix(loc,box)!=value):
            raise ValueError("PDF specification mass disagrees with both conditions or unit")
    else:
        if (contract["conditions"] or canonical(row["label"])!=key or canonical(loc["cell"])!=cell
                or value!=cell.split(" • ")[0]):
            raise ValueError("PDF specification value, quantity, unit or qualifier disagrees")
        if " • " in cell and canonical(row.get("qualifier","")).rstrip(".")!=cell.split(" • ",1)[1].rstrip("."):
            raise ValueError("PDF specification footnote differs from registered qualification")


class PdfSpecQuestion:
    def __init__(self,contract,row):
        spec=contract["pdf_spec"]
        self.row=row
        self.kind=spec["kind"]
        self.entity=canonical(spec["locator"]["key"])
        self.loc=spec["locator"]
        self.conditions=contract["conditions"]
        # Only the complete published name may head an affirmative declaration.
        # Its trailing color/configuration words still undergo the ordinary
        # proof; candidate mentions and model suffixes cannot lend a color.
        self.declared_owner=re.compile(DECLARATION+re.escape(canonical(row["product_name"]))+r"(?![a-z0-9._-])\s*")

    def matches(self,focus,predicate="",previous=None):
        text=canonical(focus+" "+predicate)
        op=SIMPLE[self.kind]
        if not op.search(text) or NEGATIVE.search(text):
            return False
        if self.kind=="mass":
            text=COLOR.sub("",BARE_BODY.sub("",ASSEMBLED.sub("",text)))
        text=op.sub("",text)
        if self.kind in REQUEST_UNITS:
            text=re.sub(REQUEST_UNITS[self.kind],"",text,flags=re.I)
        if self.kind in {"effective_pixels","total_pixels","pixel_pitch"}:
            text=text.replace("图像传感器","").replace("传感器","")
        return not FILLER.sub("",text)

    def continues(self, focus, predicate, previous):
        # A coordinated field may omit the common working-environment scope.
        # Only the explicit shared question operator licenses this reading.
        if not isinstance(previous, PdfSpecQuestion) or not re.fullmatch(r"(?:各|分别)(?:是|为)?(?:多少|什么)", predicate):
            return False
        shorthand={"temperature":r"温度(?:范围|区间)?","humidity":r"湿度(?:上限|范围)?"}
        return (self.kind in shorthand and previous.kind in shorthand and self.kind != previous.kind
                and bool(re.fullmatch(shorthand[self.kind],canonical(focus))))

    def allowed(self,focus,context,record):
        for t in (*context,focus):
            if (ACTUAL.search(t) or not DefinedFields.edition_supported(t,record)
                    or not CatalogueConstraints.from_request(canonical(t)).permits(self.row,None,record)):
                return False
        if self.kind!="mass":
            return True
        raw="。".join((*context,focus))
        # For a matrix query, inheriting a missing operand requires a positive
        # witness in the last contiguous statement. An unrecognized later
        # variant cannot silently leave the earlier color/configuration active.
        recent=next((s for t in reversed(context) for s in reversed(re.split(r"[,，;；。]",t)) if s.strip()),"")
        local=recent+"。"+focus
        residue=COLOR.sub("",raw)
        inheriting=not COLOR.search(focus) or not (BARE_BODY.search(focus) or ASSEMBLED.search(focus))
        statement=self.declared_owner.sub("",canonical(recent),count=1)
        statement=COLOR.sub("",BARE_BODY.sub("",ASSEMBLED.sub("",statement)))
        statement=re.sub(r"我|已经|已|确认|核实|核对|选择|选|只查|先查|查|外观|外壳|颜色|配色|称量口径|口径|配置|[.。]","",statement)
        if (CHANGE.search(raw) or "色" in re.sub(r"颜色|配色|色号","",residue)
                or inheriting and FILLER.sub("",statement).strip()
                or not COLOR.search(local) or not (BARE_BODY.search(local) or ASSEMBLED.search(local))):
            return False
        colors={k for k,v in COLORS.items() if any(
            m[0].casefold()==k or m[0].startswith(v[0]) for m in COLOR.finditer(raw))}
        configs={name for name,pattern in (("body_only",BARE_BODY),("including_battery_and_card",ASSEMBLED)) if pattern.search(raw)}
        return (not NEGATIVE.search(raw) and colors=={self.conditions["exterior_color"]}
                and configs=={self.conditions["configuration"]})

    def decorate(self,answer):
        evidence={"page":self.loc["page"],"section":self.loc["section"],"key":self.loc["key"]}
        if self.kind=="mass":
            evidence.update(color=self.loc["color"],configuration=self.loc["configuration"])
        answer["facts"]["pdf_specification"]=evidence
        answer["text"]+=f" 依据原厂规格表第 {self.loc['page']} 页的 {self.loc['key']} 栏。"
