"""Bind a published product claim to one visible HTML row or one PDF feature column."""

from io import BytesIO
import re

from catalogue_defined_field import DefinedFields
from catalogue_manual_cells import ManualArchive
from catalogue_reading import CatalogueConstraints
from catalogue_source_claims import norm


PARAMETERS={
    "pressure":("pump pressure (bar)","bar",r"泵压|泵(?:的|标称|额定)?压力|水泵.{0,5}压力"),
    "weight":("product weight (lb)","lb",r"整机(?:净)?重|机身(?:净)?重|自重|重量|多重"),
    "water_container_capacity":("water container capacity (oz)","oz",r"水箱|储水(?:箱|罐|容器)|水槽|水容器"),
    "bean_hopper_capacity":("bean hopper capacity (oz)","oz",r"豆仓|豆盒|豆槽|豆斗|咖啡豆.{0,4}(?:装|容量)"),
    "ground_container_capacity":("ground container capacity (oz)","oz",r"渣盒|渣桶|渣仓|渣容器|粉渣"),
    "maximum_cup_height":("maximum cup height (inches)","in",r"杯(?:子|具)?最大高度|最大杯高|最高.{0,5}(?:杯|马克杯)|杯(?:子|具)?.{0,5}(?:多高|高多少|高度上限)|放.{0,5}多高.{0,5}杯"),
}
PDF_FEATURES={
    "sleeve_capacity":(r"multifunctional (?:padded )?interior sleeve for hydration reservoir, 14\" laptop or tablet",
                       r"笔记本(?:仓|夹层|隔层|套)|电脑(?:仓|夹层|套)|(?:能|可|放|装).{0,12}(?:笔记本|电脑|平板)|"
                       r"平板.{0,5}(?:仓|套)|水袋(?:仓|隔层|夹层|套|位)|(?:装|放).{0,4}水袋"),
    "compression_straps":(r"dual side compression straps",r"压缩带|收紧带|侧面束带|侧压带"),
    "water_bottle_pockets":(r"dual water bottle side mesh pockets",r"水壶(?:网袋|袋|仓)|水瓶(?:网袋|袋|仓)|侧(?:面)?网袋"),
    "compatible_target":(r"attaches to a variety of compatible osprey packs",r"能.{0,6}(?:挂|接|固定)|挂载|外接|搭挂|挂接"),
    "luggage_pass_through":(r"harness grab handle doubles as a luggage pass-thru",
                            r"行李箱.{0,8}(?:套|挂|拉杆)|(?:套|挂).{0,10}(?:拉杆|行李箱)"),
    "front_slash_pocket":(r"front panel zippered slash pocket",
                          r"(?:前面|正面|前侧|前片).{0,8}拉链.{0,5}(?:袋|兜)|前(?:置)?拉链袋|slash\s+pocket"),
    "front_organization_pocket":(r"front pocket with organization and key clip",
                                 r"钥匙(?:扣|挂扣|钩|夹)|前(?:袋|兜|置口袋).{0,7}(?:隔层|分隔|整理|组织|收纳)"),
}
MODEL=re.compile(r"[a-z]{2,9}\d{3,9}[a-z]{1,5}")
CAPACITY=re.compile(r"^(?P<model>.+?) \((?P<value>\d+(?:\.\d+)?)\s*l\)$")
EXTERNAL=re.compile(r"实际|实测|实物|订单|卖家|店铺|我收到|另配|更换|改装|二手|新批次|合计|加起来|换算|相差|实寄")
UNLISTED_BAG_MEASURE=re.compile(r"软硬程度|厚度|承重|内径|直径|重量|宽度|长度|材质|用料|容积|尺寸|品牌通配|"
                               r"其它品牌|其他品牌|全系列|所有型号")
BREW_PRESSURE=re.compile(r"萃取|粉饼|出液|出杯压力|咖啡饼|冲煮压力|实际工作")
VETO_CAPACITY=re.compile(r"出杯|每杯|一杯|杯量|把.{0,7}(?:加|兑)进去|用掉|保温|废水盘|滴水盘|接水盘")
H1_MILK=re.compile(r"\b(?:with )?(manual milk frothing|lattecrema system)$")
SKU_PRESENTATION=re.compile(r"\bone touch,\s*(\d+) drinks\s*[-–]\s*[\w ]+\s*[-–]\s*([a-z0-9]+)\b")
SIZE_NUMBER=r"(?:\d+(?:\.\d+)?|[零〇一二两三四五六七八九十百点]+)"
SIZE_UNIT=r"(?:英[寸吋]|寸|inches|in\b|\")"
UNLISTED_COMPONENT_UNIT=re.compile(SIZE_NUMBER+r"\s*(?:毫米|公分|厘米|毫升|升|公斤|千克|克|"
                                   r"微米|磅|毫米|厘米|lb|mm|cm|ml|kg|l)(?![a-z])",re.I)
LAPTOP_FIT_MODIFIER=re.compile(r"套壳|外壳|带包|厚壳|防撞壳|带套|保护壳|保护套|套着|加厚")
PUBLISHED_LAPTOP_SIZE=re.compile(r"(?:0*14(?:\.0+)?|一?十四(?:点[零〇]+)?)")
SIZE_RANGE=re.compile(SIZE_NUMBER+r"\s*(?:-|到|至|~|～)\s*"+SIZE_NUMBER+r"\s*"+SIZE_UNIT)
PACK_ATTACHMENT_WORDS=re.compile(
    r"我想知道|请问|确认|可以|能不能|可不可以|是不是|是否|能够|支持|兼容|挂载|外接|搭挂|"
    r"官方|官网|原厂资料|原厂|出版|资料|说明|描述|怎么说|怎么写|写的|写|什么|对|"
    r"连接|固定|挂接|接到|挂|连|固定在|这款|这个|这只|这款背包|此包|背包|它|"
    r"一部分|部分|一些|某些|其它|其他|别的|原厂|同品牌|自家|配套|相容|小鹰|"
    r"osprey|大包|背包|包|在|到|上|下|侧|面|作|为|是|的|能|可|吗|吗呀|么|呢|[?\s]",
    re.I,
)


def squeeze(text):
    return norm(text).strip(" \t\r\n.,;:")


class ColumnArchive(ManualArchive):
    def column(self,page_number,title):
        key=(page_number,title)
        if key in self.pages:
            return self.pages[key]
        import pdfplumber
        with pdfplumber.open(BytesIO(self.data)) as doc:
            if not 1<=page_number<=len(doc.pages):
                raise ValueError("Product feature page is outside the archive")
            page=doc.pages[page_number-1]
            lines={}
            for word in page.extract_words(x_tolerance=2,y_tolerance=2):
                row=next((y for y in lines if abs(y-word["top"])<2),word["top"])
                lines.setdefault(row,[]).append(word)
            found=[]
            for words in lines.values():
                segments=[]
                for word in sorted(words,key=lambda w:w["x0"]):
                    if not segments or word["x0"]-segments[-1][-1]["x1"]>23:
                        segments.append([])
                    segments[-1].append(word)
                for index,segment in enumerate(segments):
                    if squeeze(" ".join(w["text"] for w in segment))==title:
                        found.append((segments,index))
            if len(found)!=1:
                raise ValueError("Printed product column has no unique heading")
            segments,index=found[0]
            selected=segments[index]
            left=selected[0]["x0"]-2
            right=segments[index+1][0]["x0"]-3 if index+1<len(segments) else page.width
            past=max(word["bottom"] for word in selected)
            bottom=min((line["top"] for line in page.lines if line["top"]>past and
                        abs(line["bottom"]-line["top"])<1 and line["x1"]-line["x0"]>.55*page.width),default=page.height)
            if len(segments)<2 or right<=selected[-1]["x1"] or bottom<=past:
                raise ValueError("Printed product column cannot be isolated")
            raw=page.crop((max(0,left),past,right,bottom)).extract_text(x_tolerance=2,y_tolerance=2)
            # Only complete line-leading bullet items count. A later footer
            # or another column cannot complete an item's source text.
            text="\n".join(line.strip() for line in raw.splitlines())
            bullets=[squeeze(item) for item in re.split(r"(?m)^[+•]\s+",text)[1:]
                     if not re.search(r"[†‡*]|\bsee note\b",item,re.I)]
            if not bullets:
                raise ValueError("Printed product column has no complete visible list items")
            self.pages[key]=bullets
            return bullets


def product_model(row):
    words={norm(value) for value in row["aliases"] if MODEL.fullmatch(norm(value))}
    if len(words)!=1:
        raise ValueError("Product page needs one registered exact model code")
    return next(iter(words))


def page_header(page,row):
    code=product_model(row)
    headers=[n for n in page.nodes if n.tag=="h1"]
    if len(headers)!=1 or not headers[0].parent or not headers[0].parent.parent:
        raise ValueError("Product page has no single visible title")
    scope=headers[0].parent.parent
    if not re.search(r"(?<![a-z0-9])"+re.escape(code)+r"(?![a-z0-9-])",scope.text):
        raise ValueError("Named model is absent from visible product identity")
    return headers[0],code,scope


def published_value(page,row,kind):
    header,code,scope=page_header(page,row)
    if kind=="milk_frothing_system":
        literal=H1_MILK.search(header.text)
        if literal:
            return "product heading",header.text,literal[1],""
    if kind=="milk_frother" and "manual milk frothing" in header.text:
        exact=[n for n in page.nodes if n.tag=="h3" and n.text=="traditional milk frother"]
        if len(exact)==1:
            return "product details",exact[0].parent.text,exact[0].text,""
    if kind=="grind_settings":
        known={n.parent for n in page.nodes if n.tag=="h3" and n.text=="built-in conical burr grinder"}
        entries={n.text for n in page.nodes if n.tag=="p" and n.parent in known and
                 re.search(r"\bwith \d+ adjustable settings\b",n.text)}
        if len(entries)==1:
            quote=next(iter(entries))
            return "built-in conical burr grinder",quote,re.search(r"\bwith (\d+) adjustable settings\b",quote)[1],"settings"
    if kind in {"box_contents","cleaning_feature","drink_options"}:
        if kind=="box_contents":
            entries={n.text for n in page.nodes if n.tag=="p" and any(
                "what's included" in page.headings_for(n) or any(
                    c.tag=="button" and c.text=="what's included" for c in part.children)
                for part in list(n.up())[:5]) and n.text.startswith("de'longhi magnifica evo")}
            section="what's included"
        elif kind=="cleaning_feature":
            entries={n.text for n in page.nodes if n.tag=="p" and n.text.startswith("removable and dishwasher-safe parts")}
            section="easy to clean"
        else:
            pattern=re.compile(r"^\d+ one-touch or customized coffee drinks:\s*(?P<recipes>.+)$")
            entries={n.text for n in page.nodes if n.tag=="p" and pattern.fullmatch(n.text)}
            section="one-touch recipes"
        if len(entries)==1:
            quote=next(iter(entries))
            value=(quote.partition(", ")[2] if kind=="box_contents" else
                   pattern.fullmatch(quote)["recipes"] if kind=="drink_options" else quote)
            return section,quote,value,""
    if kind=="drink_count":
        found={m[1] for m in SKU_PRESENTATION.finditer(scope.text) if m[2]==code}
        if len(found)==1:
            return "product subtitle",scope.text,next(iter(found)),"drinks"
    if kind in PARAMETERS:
        key,unit,_=PARAMETERS[kind]
        areas={node.parent for node in page.nodes if node.tag=="h2" and node.text=="technical specifications"}
        if len(areas)!=1:
            raise ValueError("Product page has no unique technical section")
        area=next(iter(areas))
        values={node.parent.children[1].text for node in page.nodes if
                node.tag=="h4" and node.text==key and node.parent.tag=="div"
                and [child.tag for child in node.parent.children]==["h4","p"] and area in node.up()}
        if len(values)==1:
            value=next(iter(values))
            if unit and not re.fullmatch(r"\d+(?:\.\d+)?",value):
                raise ValueError("Technical quantity is not one exact published number")
            return key,value,value,unit
    raise ValueError("Required product field is not uniquely published")


def proof_pdf(row,mode,record,archive,locator):
    page_path=[squeeze(c) for c in row["source_section"].split("/")]
    page_no=re.search(r"\bp\.(\d+)\b",page_path[0])
    if not page_no or int(page_no[1])!=locator["page"] or len(page_path)<2:
        raise ValueError("PDF feature locator disagrees with the archived page")
    header=squeeze(locator["heading"])
    match=CAPACITY.fullmatch(header)
    owner=squeeze(row["product_name"]).removeprefix(norm(record.publisher_id)+" ")
    suffix=re.fullmatch(r"(.+?)\s+\(?(\d+(?:\.\d+)?)\s*l\)?",owner)
    if suffix:
        owner=suffix[1]
    if not match or match["model"]!=owner or suffix and suffix[2]!=match["value"]:
        raise ValueError("PDF feature column identifies a different product")
    if not any(label==owner or label==header+" heading" for label in page_path[1:]):
        raise ValueError("PDF feature source section names a different product")
    bullets=archive.column(locator["page"],header)
    if mode=="pack_volume":
        return header,match["value"],"L"
    if mode in PDF_FEATURES:
        choices=[q for q in bullets if re.fullmatch(PDF_FEATURES[mode][0],q)]
        if len(choices)==1:
            return choices[0],choices[0],""
    raise ValueError("PDF feature is not fully attested in the product's own column")


def validate(contract,row,record,archive,owners):
    spec=contract["product_document"]
    if (not isinstance(spec,dict) or set(spec)!={"kind","location","quote"}
            or not isinstance(spec["kind"],str) or not isinstance(spec["quote"],str)
            or not spec["quote"].strip() or len(spec["quote"])>1500 or contract["conditions"]
            or record.issuer!="manufacturer"):
        raise ValueError("Malformed product document proof")
    mode,which=spec["kind"],spec["location"]
    if row["field"]!=mode:
        raise ValueError("Product document proof has a different measured field")
    if isinstance(archive,ColumnArchive):
        if (not isinstance(which,dict) or set(which)!={"page","heading"} or type(which["page"]) is not int
                or not isinstance(which["heading"],str) or len(which["heading"])>120):
            raise ValueError("Malformed printed product locator")
        quote,value,unit=proof_pdf(row,mode,record,archive,which)
    else:
        if not isinstance(which,str) or owners!={row["product_id"]} or record.publication!="product_page":
            raise ValueError("HTML proof requires a one-product manufacturer page")
        location,quote,value,unit=published_value(archive,row,mode)
        if which!=location:
            raise ValueError("HTML proof refers to a different source field")
        if mode in PARAMETERS and squeeze(row["source_section"].rsplit("/",1)[-1])!=location:
            raise ValueError("Technical row disagrees with the registered evidence location")
    if norm(spec["quote"])!=norm(quote) or squeeze(row["value"])!=squeeze(value) or norm(row["unit"])!=norm(unit):
        raise ValueError("Published value or unit differs from the registered product fact")


class ProductDocumentQuestion:
    def __init__(self,contract,row):
        self.row=row
        self.kind=contract["product_document"]["kind"]
        self.loc=contract["product_document"]["location"]
        self.entity=self.kind

    def matches(self,focus,predicate="",previous=None):
        query=norm(focus+" "+predicate)
        kind=self.kind
        if EXTERNAL.search(query):
            return False
        if kind in PARAMETERS:
            label,_,subject=PARAMETERS[kind]
            label=re.sub(r"\s*\([^)]*\)$","",label)
            if not re.search(subject,query) and label not in query:
                return False
            if kind.endswith("_capacity"):
                return (not VETO_CAPACITY.search(query) and not re.search(r"毫升|多少升|几升|克|千克|公斤",query)
                        and bool(re.search(r"容量|多少|多大|能装|装多少|装几",query)))
            if kind=="pressure":
                return not BREW_PRESSURE.search(query)
            if kind=="weight":
                return not re.search(r"水箱|豆仓|咖啡渣|装满|含水|带水|包装|运输|运费",query)
            return True
        if kind=="milk_frothing_system":
            return bool(re.search(r"(?:奶泡|打奶|奶咖|搅奶|奶沫|奶类|奶)(?:的)?(?:系统|技术)|lattecrema",query)
                        and not re.search(r"手动|自动|随机奶壶|搅奶头|步骤|容量|附件",query))
        if kind=="milk_frother":
            return bool(re.search(r"奶泡|打奶|奶系统|奶咖.{0,4}(?:手动|自动)|lattecrema",query)
                        and not re.search(r"配件|需要多少|怎么拆|怎么做|怎么打|多久|多少毫升|泡沫厚度|壶容量",query))
        if kind=="grind_settings":
            return bool(re.search(r"研磨|磨豆|研细",query) and re.search(r"调节|[档挡]|等级",query)
                        and not re.search(r"微米|毫米|μm|\bmm|粒径|目数|颗粒|出粉量|怎么调|调到.+(?:能否|能不能)",query))
        if kind=="box_contents":
            return bool(re.search(r"(?:原厂|随机|随箱|随附|标配|包装|盒内|箱里|盒里|标准).{0,12}(?:什么|哪些|清单)|"
                                  r"装箱清单|开箱清单|随附的东西|哪些.{0,6}(?:随机|随箱|随附)(?:物品|东西|配件)?",query)
                        and not re.search(r"一定|保证|实寄|少了|缺件",query))
        if kind=="cleaning_feature":
            return bool(re.search(r"可拆(?:卸|洗|部件|零件).{0,8}(?:清洁|清洗|怎么写|如何描述)|"
                                  r"清洁方式|是否.{0,9}洗碗机|洗碗机.{0,5}清洁",query)
                        and not re.search(r"整机|全部|都能|所有|哪些|位置|什么部件|可洗部件清单|奶壶|水箱|咖啡渣盒|奶管",query))
        if kind=="drink_options":
            return bool(re.search(r"什么(?:饮料|饮品|咖啡)|哪些(?:饮料|饮品|咖啡|菜单)|饮品清单|饮料选项|咖啡菜单|"
                                  r"(?:饮品|饮料|预设配方).{0,5}(?:哪些|有啥|什么)",query)
                        and not re.search(r"几种|多少种",query))
        if kind=="drink_count":
            return bool(re.search(r"几(?:种|个|项)|多少(?:种|个|项)|种类数|(?:饮品|预设).{0,5}数量",query)
                        and re.search(r"饮品|饮料|咖啡|饮用菜单|预设配方|一键(?:配方|菜单)|one[- ]touch|recipes|drinks",query))
        if kind=="pack_volume":
            return bool(re.search(r"总(?:容量|容积)|背包容量|包有多大|几升|多少升|标称容积|包体容积|容积|容量",query)
                        and not re.search(r"水袋|水壶|网袋|侧袋|隔层|主仓|前袋|最多塞|极限",query))
        if kind not in PDF_FEATURES or not re.search(PDF_FEATURES[kind][1],query):
            return False
        shape=(re.sub(r"(?:多大|最大|何种|标称)?尺寸(?:的)?(?=笔记本|电脑|平板)","",query)
               if kind=="sleeve_capacity" else query)
        if UNLISTED_BAG_MEASURE.search(shape) or UNLISTED_COMPONENT_UNIT.search(query):
            return False
        if kind=="sleeve_capacity":
            inches=re.findall(r"("+SIZE_NUMBER+r")\s*"+SIZE_UNIT,query)
            if (any(not PUBLISHED_LAPTOP_SIZE.fullmatch(size) for size in inches) or SIZE_RANGE.search(query)
                    or LAPTOP_FIT_MODIFIER.search(query)):
                return False
            if re.search(r"随机|标配|随附|随包送|带不带水袋|含水袋|配水袋|几升",query):
                return False
            if re.search(r"衬垫|缓冲|加垫|软垫|带垫|有垫",query) and "padded" not in norm(self.row["value"]):
                return False
        if kind!="sleeve_capacity":
            if re.search(SIZE_NUMBER+r"\s*"+SIZE_UNIT,query):
                return False
            if kind=="luggage_pass_through" and re.search(r"独立|后背横带|后板|单独背板|可拆",query):
                return False
        if kind=="compatible_target":
            if re.search(r"某款|具体哪些|任意|所有|型号清单|非原厂",query) or PACK_ATTACHMENT_WORDS.sub("",query).strip():
                return False
            if re.search(r"(?:其它|其他|别的).{0,8}(?:背包|包).{0,8}(?:挂在|挂到).{0,8}(?:它|这款|这只)",query):
                return False
        return True

    def allowed(self,focus,context,record):
        if self.kind=="sleeve_capacity" and any(LAPTOP_FIT_MODIFIER.search(t) for t in context):
            return False
        return all(not EXTERNAL.search(t) and DefinedFields.edition_supported(t,record)
                   and CatalogueConstraints.from_request(norm(t)).permits(self.row,None,record)
                   for t in (*context,focus))

    def decorate(self,answer):
        if self.kind.endswith("_capacity") and not isinstance(self.loc,dict):
            answer["text"]+=" 单位按原厂页面标注。"
        if isinstance(self.loc,dict):
            answer["facts"]["pdf_specification"]={"page":self.loc["page"],"heading":self.loc["heading"],"key":self.kind}
            answer["text"]+=f" 依据原厂资料第 {self.loc['page']} 页。"
