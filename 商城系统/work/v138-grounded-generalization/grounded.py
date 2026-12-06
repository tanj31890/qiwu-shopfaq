"""Confirm an explicitly identified original publication row from the buyer's words."""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
import re

from archive_gate import DOCS, normalize
from catalogue_adjudication import PRIVATE_SOURCE, physical
from catalogue_candidate_plan import SECRET
from catalogue_condition_options import NONACTIVE, PENDING
from catalogue_document_integrity import permits, requests
from catalogue_native_grounding import indexed_hits
from catalogue_source_language import QUERY, YESNO
from public_scope_shadow import PRIVATE, ORDER_REFERENCE
from scope import AMBIENT, MONTH, YEAR, NEUTRAL, SOURCE_INTENT, TERMS, Witness, cn2an, marked_spans


# The meanings are source-schema vocabulary. These aliases identify what was
# asked, and cannot introduce a publisher, identity, source ref or factual value.
ALIASES = {
    ("subject", "operating_environment"): "环境条件|工作环境|储存环境|储运环境|使用环境|环境温度|环境湿度|工作温度|工作湿度|储存温度|存储温度|运输温度|工作海拔|储运海拔",
    ("subject", "imaging_sensor"): "感光元件|感光组件|影像感应器|感光芯片|图像感应器|传感器|感光器",
    ("subject", "product"): "整机|设备本体|设备本身|机器本体|机身本体|接入点本身|接入点本体|接入点自身",
    ("subject", "armrest_pair"): "两侧扶手|两只扶手|两个扶手|左右扶手",
    ("relative_to", "armrest_pair"): "两侧扶手|两只扶手|两个扶手|左右扶手",
    ("measure", "separation"): "净间距|净距|间距|间隔|内侧距离",
    ("measure", "pixels"): "像素|像素量|像素个数",
    ("measure", "mass"): "自重|净重|多重|多沉",
    ("measure", "dimensions"): "外形尺寸|三维尺寸|三项尺寸|三边尺寸",
    ("quantity_basis", "effective"): "有效成像|有效的像素|有效感光像素|有效部分",
    ("quantity_basis", "total"): "像素总数|传感器总像素|总的像素|所有像素|像素总量",
    ("power_state", "operating"): "工作中|运行中|正在工作|工作时|运行时|工作温度|工作湿度|工作海拔|正常通电",
    ("power_state", "storage_transport"): "停机储存|断电储运|存放运输|储存温度|存储温度|运输温度|储运温度|储运湿度|储运海拔",
    ("bound", "max"): "海拔最大值|海拔最高值|海拔极限|最高允许海拔|海拔的上限",
    ("relative_to", "floor"): "从地板|离地面|地板到扶手|地面到扶手|地面起算|地面量起|以地板为基准",
    ("relative_to", "seat"): "从椅面|从座垫面|座面到扶手|椅面到扶手|座面起算|座面量起|以座面为基准",
    ("location", "diagram"): "前视图|尺寸示意图",
    ("location", "table"): "表内|数据表格|表格行",
    ("arms", "adjustable"): "可调节扶手|可以调节的扶手|调节式扶手",
    ("mounting_bracket", "excluded"): "不含安装支架|不装安装支架|卸下安装支架",
    ("accessories", "excluded"): "不含支架和附件|不含安装支架及其他附件|不含支架及配件",
    ("noncondensing", True): "没有凝露|没有结露|不发生凝露|没有冷凝|未冷凝",
}
SPLIT = re.compile(r"[^，,。；;！？?!：:\n]+")
UNSET = re.compile(r"还是|未决定|还没定|尚未定|未确定|没确定|未选|没选好|不确定|拿不准|说不准|待定|待选|未定|不知道该|没有决定")
INCOMPATIBLE = re.compile(r"不是(?:要|查|问)|不要(?:查|看|用)|禁止|不适用|不按|别用|有毒|腐蚀|酸性|碱性|蒸汽|水汽|氯气|盐雾|粉尘|海水|雨淋|油雾|气体|有凝露|有结露|机内温度|内部温度|表面温度|华氏|开尔文|°\s*[FK]|℉",re.I)
FORBIDDEN = re.compile(r"实物|实测|实拍|拍摄|照片|摄影|成片|裁剪|裁切|测出来|测得|到手|收到|铭牌实测|现场|我手上|手头这|售后|二手|改装|换装|加装|定制|假设|假如|如果|要是|可能|也许|大概是|听说|转述|举例|比如|别人|对方|同事|另外一款|另一款|撤回|作废|更改|取消|撤销|更正|修订号|内部|用户实测|订单|私有|换算|折算|转换|修正|换成|精确|精度|误差|新旧|比较|差值|容差|保证|叠加|同时|分别|[“”「」]")
SOURCE_CHANGE = re.compile(r"(?<!并)非|别|勿|不|没|未|除|去掉|以外|排除|相反|有凝露|有结露|只要|另加|或者|或|[0-9A-Za-z%°℃℉±＋+\-]")
OPERATORS = re.compile(r"我(?:现在|这次)?(?:准备|需要|打算|正在|仅仅|只|就)?(?:查询|核实|记录|请教|问|看|查|想知道|确认|选择|选定)|"
                       r"出自|发布|出版|原厂标称|厂家的|生产厂家|厂家|厂商|制造商|原厂|原表|原文|技术资料|官方资料|官方|公开|标称|允许的|规定的|给出的|公布的|"
                       r"这次|这款|这一款|这一个|该型号|型号|产品型号|这台机器|这个产品|这个型号|表单|所在|作为|按原文|原样|麻烦|帮忙|实际填表|抄在|填写到|"
                       r"查一下|看一下|麻烦查一下|列的是|写的是|应该|应当|应该写|要写|写入|写为|写成|该写|该填|怎么填|怎么写|是什么|是怎样|是多少|有多少|有多|多高|"
                       r"按这个条件|按上述条件|沿用这个条件|到这里|照前面的|按刚才的|这一项|我需要|需要|希望|想要|请帮我|请提供|只认|看的是|关心的是|"
                       r"记的是|查询的是|用于登记|规格值|标称值|这个数|那项|哪个数|原始数值|落到|对上|来源|型号|规格|档案|说明里|内侧|之间|本身|原配|原装|全称|指的是|原先|"
                       r"核实|查询|核对|产品|接入点|相机|设备|机身|座椅|椅子|这把|到|至|的|有|按|写|印|列|问|抄|选|取|读|里|内|哪|值|该|只|就|厂|家|给|几|版|页|种|着|起|用|这个|本|是|以|为|照|[\s《》()（）]")
# Administrative context is discarded only when the WHOLE clause fits. The
# object could otherwise introduce a source revision, configuration, or instance.
PURPOSE = re.compile(r"(?:我(?:现在|这次|正在|准备|打算|需要)?|我们(?:正在|准备)?)?(?:给|替|为)?(?:在|正)?"
                     r"(?:整理|制作|建立|编写|做|填|更新|填写|登记|核对|准备)(?:一份|一张|一个|一下)?"
                     r"(?:设备|产品|采购|器材|技术|资产|选型|资料|参数|规格|产品参数|产品规格|设备参数)?"
                     r"(?:登记表|记录表|对照表|资料表|选型表|规格表|参数表|清单|档案|笔记|表单|台账)(?:上的一栏|的一栏|上的一项)?")
FIELD = {"pixels":"像素数","height":"高度","separation":"间距","temperature":"温度","humidity":"相对湿度","altitude":"海拔","mass":"重量","dimensions":"尺寸"}
SUBJECT = {"imaging_sensor":"图像传感器","operating_environment":"设备环境","armrest":"扶手","armrest_pair":"两侧扶手","product":"整机"}
DOC = {"manual":"厂商手册","product_page":"厂商产品页","specification":"厂商技术规格","catalogue":"厂商目录","brochure":"厂商宣传册"}
AXIS = {
    "quantity_basis":{"effective":"有效像素","total":"总像素"},
    "power_state":{"operating":"通电运行","storage_transport":"停机储运"},
    "relative_to":{"floor":"从地面量到扶手","seat":"从座面量到扶手"},
    "location":{"table":"尺寸表格","diagram":"尺寸示意图"},
    "arms":{"adjustable":"可调扶手"},"region":{"apac":"亚太地区"},
    "config":{"including_pivot":"包含扶手旋转","standard_row":"常规扶手间距"},
    "bound":{"max":"最大值"},"noncondensing":{True:"无凝露"},
    "mounting_bracket":{"excluded":"不带安装支架"},"accessories":{"excluded":"不含支架及其他附件"},
    "dimension_axes":{"ordered_wlh":"宽、长、高顺序"},"approximate":{True:"原件约值"},
}


def axis_text(k, v):
    if k in ("year", "month", "ambient_c"):
        return str(v) + {"year":"年","month":"月","ambient_c":"摄氏度"}[k]
    return AXIS[k][v]


@dataclass
class Choice:
    sku: str
    subject: str
    measure: str
    document: str
    axes: dict
    components: tuple

    @property
    def question(self):
        return "请单独核对这条厂家标称规格：" + "｜".join(s for _, s in self.components) + "，原件给出的数值是多少？"


def choices(native, sku):
    items = {}
    for row, record in native.archive.rows.get(sku, ()):
        subject, measure = row["subject"], row["measure"]
        doc = record["publication"]
        parts = [("sku",native.by_product[sku][row["ref"]]["product_name"]),("subject",SUBJECT[subject]),
                 ("measure",FIELD[measure]),("document",DOC[doc])]
        parts.extend((k,axis_text(k,v)) for k,v in row["axes"].items())
        choice=Choice(sku,subject,measure,doc,row["axes"],tuple(parts))
        if choice.question in items:
            raise ValueError("More than one archived row uses this complete question")
        items[choice.question]=choice
    return items


def spans(native, sku, turns):
    hits = list(marked_spans(native,sku,turns))
    language = defaultdict(set)
    for entry in native.lexemes:
        if entry["source_ref"] in native.by_product[sku]:
            language[entry["term"]].add((entry["key"],entry["value"]))
    for source in (TERMS, ALIASES):
        for key, words in source.items():
            for word in words.split("|"):
                language[word].add(key)
    for t,text in enumerate(turns):
        for word,facts in language.items():
            for a,b in indexed_hits(text,word):
                hits.extend(Witness(k,v,t,a,b) for k,v in facts)
        for key,rx in (("year",YEAR),("month",MONTH),("ambient_c",AMBIENT)):
            for m in rx.finditer(text):
                n=next(v for v in m.groups() if v is not None).replace("零下","负").replace("−","-").replace("–","-")
                try:
                    if not n.isascii():
                        n=cn2an(n.replace("〇","零"),"normal" if key=="year" else "strict")
                    val=format(Decimal(str(n)),"f")
                except (ValueError,ArithmeticError):
                    continue
                hits.append(Witness(key,val,t,*m.span()))
    # Within a key the longer reviewed selector includes its polarity: the
    # occurrence of "有凝露" nested inside "没有凝露" is not a second assertion.
    return [w for w in hits if not any(v.turn==w.turn and v.key==w.key and v.value!=w.value
            and v.start<=w.start and w.end<=v.end and (v.start,v.end)!=(w.start,w.end) for v in hits)]


def public(turns):
    return (len(turns)<=12 and all(0 < len(t)<=1100 for t in turns)
            and all(not (PRIVATE.search(t) or PRIVATE_SOURCE.search(t) or ORDER_REFERENCE.search(t)
                         or SECRET.search(t) or physical(t) or NONACTIVE.search(t) or FORBIDDEN.search(t)) for t in turns))


def classified(turns,hits):
    """Parse open prose conservatively, allowing whole administrative clauses."""
    for t,text in enumerate(turns):
        cover=bytearray(len(text))
        for w in hits:
            if w.turn==t:
                cover[w.start:w.end]=b"1"*(w.end-w.start)
        for m in SPLIT.finditer(text):
            if PURPOSE.fullmatch(m[0].strip()):
                continue
            blank="".join(" " if cover[i] else text[i] for i in range(*m.span()))
            if SOURCE_CHANGE.search(blank):
                return False
            # Dynamic programming finds a genuine segmentation. Never let a
            # filler bridge across an unknown character or eat a negative prefix.
            reachable={m.start()}
            for i in range(*m.span()):
                if i not in reachable:
                    continue
                if cover[i]:
                    reachable.add(i+1)
                for grammar in (OPERATORS, NEUTRAL, QUERY):
                    match=grammar.match(text,i,m.end())
                    if match:
                        reachable.add(match.end())
            if m.end() not in reachable:
                return False
    return True


def focus(native,sku,turns,hits):
    quantities={w.value for w in hits if w.key=="measure"}
    # A temperature literal can qualify an altitude query. Treat the term as
    # an input only when immediately bound to an explicit quantity and unit.
    if quantities=={"temperature","altitude"}:
        temp=[w for w in hits if w.key=="measure" and w.value=="temperature"]
        literals=[w for w in hits if w.key=="ambient_c"]
        if all(any(v.turn==w.turn and v.start>=w.end and re.fullmatch(r"[为是在\s:：]*",turns[w.turn][w.end:v.start])
                   for v in literals) for w in temp):
            quantities={"altitude"}
    if len(quantities)!=1:
        return None
    measure,=quantities
    options=[c for c in choices(native,sku).values() if c.measure==measure]
    subjects={w.value for w in hits if w.key=="subject"}
    if measure=="separation" and "armrest_pair" in subjects:
        subjects.discard("armrest")
    if len(subjects)>1:
        return None
    if subjects:
        options=[c for c in options if c.subject in subjects]
    return (options, subjects)


def frame(subject,measure,document,axes):
    return dict(subject=subject,measure=measure,document=document,reading="nominal",axes=axes,open_conditions=[],
                review_state=dict(buyer_uncertain=False,legacy_unsupported=False,unclassified=False))


def verified(native,sku,turns,request,witnesses,focus_span,kind):
    result=native.archive.resolve(sku,request,verified_open_conditions=[])
    if result["status"]!="unique":
        return
    ref,=result["allowed_source_refs"]
    e=result["evidence"]
    cat=native.judge.catalogue
    doc=cat.evidence(ref,cat.version)
    if (not doc or doc["source_record"]["source_sha256"]!=e["source_sha256"] or doc["source_section"]!=e["locator"]
            or e["normalized_value"] not in doc["body"]
            or not permits(cat.catalogue_records[ref[7:]],requests(cat,turns,sku,1))):
        return
    text=("约 " if e["published_axes"].get("approximate") else "")+e["normalized_value"]+" "+e["unit"]+"。"+e["condition"]+"。原件写作 "+e["printed_value"]
    answer=cat._reply("answer",text,sku,[doc])
    answer["facts"]["native_archive"]=dict(mode="verified_runtime_spans",scope_method=kind,source_ref=ref,
               source_sha256=e["source_sha256"],focus=list(focus_span),witnesses=[dict(key=w.key,turn=w.turn,start=w.start,end=w.end) for w in witnesses])
    return answer


def direct(native,sku,turns,hits,focus_span):
    if (not public(turns) or not any(SOURCE_INTENT.search(t) for t in turns)
            or any(PENDING.search(t) or UNSET.search(t) or YESNO.search(t) for t in turns)
            or not any(w.key=="sku" for w in hits) or not classified(turns,hits)):
        return
    groups=focus(native,sku,turns,hits)
    if not groups or not groups[0] or len(groups[1])!=1:
        return
    candidate=groups[0][0]
    doc={w.value for w in hits if w.key=="document"}
    if len(doc)>1:
        return
    try:
        axes=normalize([(w.key,w.value) for w in hits if w.key not in ("sku","subject","measure","document")])
    except ValueError:
        return
    return verified(native,sku,turns,frame(candidate.subject,candidate.measure,next(iter(doc),"any"),axes),hits,focus_span,"parsed_original")


def offer(native,sku,turns,hits):
    # An unresolved free-text query can expose the known product's verified
    # catalogue as a separate navigation affordance. It does not resolve the
    # original question. An actual new question must spell out every selector.
    if (not public(turns) or not any(w.key=="sku" for w in hits)
            or any(INCOMPATIBLE.search(t) for t in turns)
            or any("?" in t or "？" in t for t in turns[:-1])):
        return
    group=focus(native,sku,turns,hits)
    candidates=group[0] if group and group[0] else list(choices(native,sku).values())
    cat=native.judge.catalogue
    constraints=requests(cat,turns,sku,1)
    if constraints:
        allowed=set()
        for row,_ in native.archive.rows[sku]:
            if permits(cat.catalogue_records[row["ref"][7:]],constraints):
                allowed.add((row["subject"],row["measure"],frozenset(row["axes"].items())))
        candidates=[c for c in candidates if (c.subject,c.measure,frozenset(c.axes.items())) in allowed]
    if not 1<=len(candidates)<=8:
        return
    return {c.question:c for c in candidates}


def confirmed(native,sku,turns,choice):
    # Rebuild every selector from the user's newly requested, fully spelled
    # out question; never treat an ordinal, ref or earlier assistant as proof.
    text=turns[-1]
    pos=0
    hits=[]
    for k,value in choice.components:
        a=text.index(value,pos)
        pos=a+len(value)
        hits.append(Witness(k,value,len(turns)-1,a,pos))
    return verified(native,sku,turns,frame(choice.subject,choice.measure,choice.document,choice.axes),hits,(0,len(text)),"confirmed_complete_question")
