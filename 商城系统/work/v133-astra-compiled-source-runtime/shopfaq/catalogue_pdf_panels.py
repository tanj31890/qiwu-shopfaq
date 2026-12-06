"""Validate published measurements and statements within a PDF's named visual panel."""

from io import BytesIO
import re
import unicodedata

from catalogue_defined_field import DefinedFields
from catalogue_manual_cells import ManualArchive
from catalogue_reading import CatalogueConstraints


def canonical(value):
    value=unicodedata.normalize("NFKC",value).casefold().translate(str.maketrans("“”–—−","\"\"---"))
    return re.sub(r"\s*-\s*","-"," ".join(value.split()))


DIMENSION = r"\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?"
SCALAR = r"\d+(?:\.\d+)?"
METRIC = DIMENSION+r'\s*mm\s*\(\s*'+DIMENSION+r'\s*"(?:-'+SCALAR+r'\s*")?\s*\)'
INCH = DIMENSION+r'\s*"'
AXES = ("overall_width","overall_depth","overall_height")
VECTORS = (
    re.compile(r"dimensions:\s*w:\s*(?P<overall_width>"+METRIC+r")\s*x\s*d:\s*(?P<overall_depth>"
               +METRIC+r")\s*x\s*h:\s*(?P<overall_height>"+METRIC+r")"),
    re.compile(r"(?<!\w)h:\s*(?P<overall_height>"+INCH+r")\s+d:\s*(?P<overall_depth>"+INCH
               +r")\s+w:\s*(?P<overall_width>"+INCH+r")"),
)
VERTICAL=r"(?:的|能否|可否|可以|能|可)?(?:升降|上下(?:调节|调|移动|行程|距离|位移|(?=多少|多远|[？?]|$))|高度调节|垂直(?:调节|行程|距离|位移))"
MEASURES = {
    "product_weight": (r"weight:\s*(?P<value>"+SCALAR+r"\s*kg\s*\("+SCALAR+r"\s*lbs?\.\))", "kg / lb",
                       r"整椅(?:净)?重|椅子(?:净)?重|自重|净重|重量|多重"),
    "recline_range": (r"self-locking recline mechanism with (?P<value>\d+ degrees) of movement", "degree",
                      r"后仰(?:角度|范围|幅度)|后倾(?:角度|范围)"),
    "back_tilt": (r"pivoting backrest with (?P<value>seven-degree) back tilt", "degree",
                  r"椅背(?:本身)?(?:倾斜|倾角|后倾)|靠背(?:转动|旋转|倾斜|倾角)"),
    "arm_vertical_adjustment": (r"synchronous arms attach to the back frame with (?P<value>"+METRIC
                                +r") vertical adjustment", "mm / in", r"扶手"+VERTICAL),
    "arm_length": (r"\barm length is (?P<value>"+METRIC+r")", "mm / in", r"扶手(?:的)?(?:长度|多长)"),
    "arm_spacing": (r"\bwith (?P<value>"+METRIC+r") distance between each synchronous arm", "mm / in",
                    r"扶手(?:间距|之间|距离)|两扶手(?:间距|相距|隔)"),
    "headrest_vertical_adjustment": (r"dynamic headrest with (?P<value>"+METRIC+r") vertical adjustment", "mm / in",
                                    r"(?:头枕|头靠)"+VERTICAL),
}
WHOLE=r"(?:整体|整椅|整把椅子|成椅|椅身|椅子)(?:的|整体)?"
AXIS_QUERIES = {field:WHOLE+orientation+axis+"|总"+axis+"|多"+axis for field,orientation,axis in
                (("overall_width","(?:左右)?","宽"),("overall_depth","(?:前后)?","深"),("overall_height","(?:上下)?","高"))}
FEATURES = {"forward tilt":r"前倾|向前倾", "synchronized tilt":r"同步倾仰|同步后仰|三点(?:倾仰|倾斜)",
            "back stop":r"(?:后仰|靠背|椅背).{0,5}(?:锁止|锁定|限位|档位)",
            "lumbar support":r"腰托|腰靠", "arm configurations":r"扶手.{0,8}(?:选项|可选|哪些|配置)|有无扶手",
            "upholstery materials":r"(?:面料|椅面材质|包覆)(?:.{0,6})(?:可选|类型|哪些|是什么)",
            "cleanability options":r"防污.{0,6}(?:可选|选项)|防潮.{0,6}(?:可选|选项)|清洁.{0,6}(?:可选|选项)"}
SOURCE_FEATURE = {"forward tilt":r"^forward tilt", "synchronized tilt":r"^synchronized (?:\d+-point )?tilt",
                  "back stop":r"^(?:\d+-position )?back stop", "lumbar support":r"^[\w-]+ lumbar support",
                  "arm configurations":r"^fixed arms,.*\barmless options available",
                  "upholstery materials":r"^available in.*\b(?:woven )?materials",
                  "cleanability options":r"\bstain repellent\b.*\bcleanability\b"}
OUTSIDE = re.compile(r"实测|实物|实际|改装|替换|代用|定制|同款别版|换算|折合|合计|加起来|相差|差多少|"
                     r"店铺|卖家|批次|订单|收到的|开箱|二手|配件编号|零件号|适合我|能承重|承重多少")
SEAT_PARTS = re.compile(r"座面|坐面|椅座|座垫|坐垫|座盘|座高|坐高|扶手|头枕|滚轮|脚轮|椅脚|椅背|靠背|底座|包装|外箱")

# A feature list mixes qualitative predicates, enumerations and measured
# properties. Bind the operation in the question to the predicate in the
# published item. A number modifying another noun is never transferable.
FEATURE_TERMS={
    "lumbar support": r"腰托|腰靠|腰部支撑|高度|上下|升降|垂直|可调节|调节|可调|调",
    "forward tilt": r"座面|坐面|座盘|向前|前倾|倾斜|倾角|角度|角|度|°",
    "synchronized tilt": r"同步|倾仰|后仰|倾斜|三点|几个点|几点|点式|点",
    "back stop": r"靠背|椅背|后仰|限位|档位|挡位|锁定|锁止|档|挡",
    "arm configurations": r"扶手|配置|款式|选项|种类|类型",
    "upholstery materials": r"面料|椅面材质|包覆|材料|材质|选项|种类|类型",
    "cleanability options": r"防污|防潮|清洁|选项|种类|类型",
}
QUESTION_WORDS=re.compile(r"(?:(?:原厂|官方|厂商|产品|资料|规格表|规格|所列|列出|标注|标明|标称|请问|请查|查询|"
    r"可以|可否|能否|是否|是不是|有没有|有无|能不能|可不可以|支持|具备|提供|"
    r"有哪几种|哪几种|有哪些|哪些|哪种|什么|可选|多少|具体|几个|几|"
    r"它|这款|这把椅子|这张椅子|椅子|椅|能|可|为|是|有|的|标|吗|呢|么|[？?。\s])+)")
QUANTITY_ASK=re.compile(r"多少|多大|多长|多高|多远|行程|距离|范围|毫米|厘米|英寸|斤|克|磅|度数|"
                        r"(?<!哪)几(?:档|挡|个|度|级|种|毫米|厘米|点)|[0-9]")
REQUESTED_UNITS=(("mm",r"毫米|(?<![a-z])mm\b"),("in",r"英寸|吋"),("cm",r"厘米|公分"),
                 ("kg",r"千克|公斤|(?<![a-z])kg\b"),("lb",r"磅|(?<![a-z])lbs?\b"),
                 ("degree",r"几度|多少度|角度|度数|°"),("position",r"几档|几挡|档数|多少档|多少挡"),
                 ("g",r"(?<!千)克|(?<!公)斤"))
PERSONAL=re.compile(r"(?:适合|适用|保证|保障|确保|适配)(?:所有|任何|每|每一|所有身高|所有体重|本人|我|孩子|儿童|老人|这类)|"
                    r"适用人群|适合人群|我的(?:身高|体重|腰)|每个人|任何人|所有人")
DISMISSED_PHYSICAL=re.compile(r"(?:我|这里|这次)?(?:不问|不查|不用查|不用核对)(?:某个|特定|具体|手头的)?"
                              r"(?:实物|实测值|实测数据)(?:情况)?")
OPTION_OR_COUNT=re.compile(r"哪些配置|什么配置|哪些选项|能否选配|是否可选|有无|有没有|是否(?:配备|带有|具备|支持)|"
                           r"(?:哪|几|多少)(?:几)?(?:种|款|项|档|挡|级)")
ADJUSTMENT=re.compile(r"调节|调整|可调|能调|可以调|调成|调高|调低|设定")
MOVEMENT={"arm_vertical_adjustment","headrest_vertical_adjustment","recline_range","back_tilt"}

def feature_supports(label,query,value):
    if not re.search(FEATURES[label],query):
        return False
    proposed=re.findall(r"\d+(?:\.\d+)?(?=\s*(?:°|度|档|挡|点))",query)
    if len(proposed)>1:return False
    wording=re.sub(r"\d+(?:\.\d+)?(?=\s*(?:°|度|档|挡|点))","",query)
    # Count requests differ from a request to list the available options.
    residue=QUESTION_WORDS.sub("",re.sub(FEATURE_TERMS[label],"",wording))
    if residue:
        return False
    value=canonical(value)
    if (label=="lumbar support" and re.search(r"调|上下|升降|垂直|高度",query) and
            not re.search(r"\bheight-adjustable lumbar support\b",value)):
        return False
    if label=="synchronized tilt" and "三点" in query and not re.search(r"\b3-point tilt\b",value):
        return False
    quantitative=QUANTITY_ASK.search(re.sub(r"哪几种","哪些",query)) or (
        label=="forward tilt" and re.search(r"角|度",query))
    if not quantitative:
        return True
    measured=None
    if label=="forward tilt" and re.search(r"角|度|°",query):
        measured=re.search(r"\btilt\s+(\d+(?:\.\d+)?)\s*(?:°|degrees?)\s+forward\b",value)
    elif label=="back stop" and re.search(r"档|挡",query):
        measured=re.search(r"\b(\d+)-position back stop\b",value)
    elif label=="synchronized tilt" and "点" in query:
        measured=re.search(r"\b(\d+)-point tilt\b",value)
    return bool(measured and (not proposed or proposed[0]==measured[1]))


class PdfPanels(ManualArchive):
    def panel(self,page_number,heading,right,shared=False):
        key=(page_number,heading,right,shared)
        if key not in self.pages:
            import pdfplumber
            with pdfplumber.open(BytesIO(self.data)) as pdf:
                if not 1<=page_number<=len(pdf.pages):
                    raise ValueError("PDF panel page is out of bounds")
                page=pdf.pages[page_number-1]
                rows={}
                for word in page.extract_words(x_tolerance=2,y_tolerance=2):
                    y=next((top for top in rows if abs(top-word["top"])<=2),word["top"])
                    rows.setdefault(y,[]).append(word)

                def heading_words(text):
                    tokens=text.split()
                    found=[]
                    for words in rows.values():
                        words=sorted(words,key=lambda word:word["x0"])
                        for i in range(len(words)-len(tokens)+1):
                            cell=words[i:i+len(tokens)]
                            if canonical(" ".join(w["text"] for w in cell))==text:
                                found.append(cell)
                    if len(found)!=1:
                        raise ValueError("PDF panel heading is missing or ambiguous")
                    return found[0]

                start=heading_words(heading)
                y=max(w["bottom"] for w in start)
                left=max(0,start[0]["x0"]-2)
                neighbor=heading_words(right) if right else None
                if shared and ((not neighbor and start[0]["x0"]<page.width/2)
                               or (neighbor and abs(neighbor[0]["top"]-start[0]["top"])>3)):
                    raise ValueError("A shared PDF requires neighboring headings on the same line")
                edge=neighbor[0]["x0"]-3 if neighbor else page.width
                if edge<=start[-1]["x1"]:
                    raise ValueError("PDF panel would cross a neighboring heading")

                def style(word):
                    chars=[c for c in page.chars if abs(c["x0"]-word["x0"])<1 and abs(c["top"]-word["top"])<3]
                    return (chars[0]["fontname"],round(chars[0]["size"],1)) if chars else None

                heading_style=style(start[0])
                cutoff=page.height
                if heading_style:
                    for top,words in sorted(rows.items()):
                        if top<=y:
                            continue
                        first=min((w for w in words if left<=w["x0"]<edge),key=lambda w:w["x0"],default=None)
                        if first and abs(first["x0"]-start[0]["x0"])<=8 and style(first)==heading_style:
                            cutoff=top
                            break
                crop=page.crop((left,y,edge,cutoff))
                self.pages[key]=crop.extract_text(x_tolerance=2,y_tolerance=2)
        return self.pages[key]


def extracted_values(text,field,label):
    word=canonical(text)
    lines=[canonical(line).removeprefix("• ").strip() for line in text.splitlines()]
    if field in AXES:
        # Keep the axes within a single source item. Align the label of each
        # dimension before selecting its span, independent of display order.
        for pattern,unit in zip(VECTORS,("mm / in","in"),strict=True):
            for i,line in enumerate(lines):
                if not line.startswith(("dimensions:","h:")):
                    continue
                matched=pattern.match(canonical(" ".join(lines[i:i+3])))
                if matched:
                    yield (matched[0],matched[field],unit)
    elif field=="product_weight":
        pattern,unit,_=MEASURES[field]
        for line in lines:
            matched=re.fullmatch(pattern,line)
            if matched:
                yield (matched[0],matched["value"],unit)
    elif field in MEASURES:
        pattern,unit,_=MEASURES[field]
        for matched in re.finditer(pattern,word):
            yield (matched[0],matched["value"],unit)
    elif field=="features" and label in FEATURES:
        for bullet in text.split("•")[1:]:
            value=canonical(bullet)
            if re.search(SOURCE_FEATURE[label],value):
                yield (value,value,"")


def validate(contract,row,record,archive,owners):
    spec=contract["pdf_panel"]
    required={"page","heading","right","quote"}
    if (not isinstance(spec,dict) or set(spec)!=required or type(spec["page"]) is not int
            or any(not isinstance(spec[part],str) or len(spec[part])>800 for part in required-{"page"})):
        raise ValueError("Malformed PDF panel locator")
    path=[canonical(part) for part in row["source_section"].split("/")]
    page=re.fullmatch(r"pdf p\.(\d+)",path[0])
    header=canonical(spec["heading"])
    if (not page or spec["page"]!=int(page[1]) or len(path)<3 or header!=path[-2]
            or record.issuer!="manufacturer" or record.publication!="specification"):
        raise ValueError("PDF panel does not match the sealed source section")
    if len(owners)>1:
        manufacturer=canonical(record.publisher_id)+" "
        names={key:canonical(value).removeprefix(manufacturer) for key,value in owners.items()}
        name=names[row["product_id"]]
        if len(owners)!=2 or header.removeprefix("standard ")!=name:
            raise ValueError("PDF panel belongs to a different named variant")
        if spec["right"] and canonical(spec["right"]).removeprefix("standard ") not in set(names.values())-{name}:
            raise ValueError("PDF panel boundary does not name the registered neighboring variant")
    if contract["conditions"]:
        raise ValueError("PDF panel cannot drop registered conditions")
    text=archive.panel(spec["page"],header,canonical(spec["right"]),len(owners)>1)
    rows=list(extracted_values(text,row["field"],canonical(row["label"])))
    exact=[s for s in rows if s==(canonical(spec["quote"]),canonical(row["value"]),row["unit"])]
    if len(exact)!=1 or len(rows)!=1:
        raise ValueError("PDF panel value or measurement is missing or ambiguous")


class PdfPanelQuestion:
    def __init__(self,contract,row):
        self.row=row
        self.kind=row["field"]
        self.entity=canonical(row["label"])
        declaration=contract["pdf_panel"]
        self.heading=canonical(declaration["heading"])
        self.page=declaration["page"]
        self.matcher=AXIS_QUERIES.get(self.kind) or (MEASURES[self.kind][2] if self.kind in MEASURES
                                                    else FEATURES[self.entity])

    def matches(self,focus,predicate="",previous=None):
        query=canonical(focus+" "+predicate)
        if OUTSIDE.search(query) or PERSONAL.search(query):return False
        if self.kind=="features":
            return feature_supports(self.entity,query,self.row["value"])
        # A published measurement is not a statement that the specification
        # can be configured, adjusted, or purchased in multiple variants.
        if OPTION_OR_COUNT.search(query) or (ADJUSTMENT.search(query) and self.kind not in MOVEMENT):
            return False
        subject=(re.sub(r"(?:有|无|没有|带有|带|不带)(?:的)?扶手","",query)
                 if "with or without arms" in self.heading else query)
        if (self.kind in AXES or self.kind=="product_weight") and SEAT_PARTS.search(subject):
            # With the named chair edition already bound, these fields still
            # describe the whole chair, never the height or weight of a part.
            return False
        units=set(self.row["unit"].split(" / "))
        if any(name not in units and re.search(pattern,query) for name,pattern in REQUESTED_UNITS):
            return False
        return bool(re.search(self.matcher,subject))

    def allowed(self,focus,context,record):
        active=["".join(part for part in re.split(r"([，,。；;])",t)
                        if not DISMISSED_PHYSICAL.fullmatch(part.strip())) for t in context]
        if any(OUTSIDE.search(t) or PERSONAL.search(t) or not DefinedFields.edition_supported(t,record)
               or not CatalogueConstraints.from_request(canonical(t)).permits(self.row,None,record)
               for t in (*active,focus)):
            return False
        if "with or without arms" not in self.heading and re.search(r"去掉|拆掉|不带扶手|没扶手|改装|加装",focus):
            return False
        return True

    def decorate(self,answer):
        answer["facts"]["pdf_specification"]={"page":self.page,"heading":self.heading,"key":self.row["label"]}
        if self.kind=="features":
            value=self.row["value"]
            factual=re.sub(r"\s+(?:accommodates|suits|fits)\s+(?:any|every|all)\s+users?\.?$","",value,flags=re.I)
            if factual and factual!=value:
                answer["text"]=answer["text"].replace(value,factual)
        answer["text"]+=f" 依据原厂资料第 {self.page} 页。"
