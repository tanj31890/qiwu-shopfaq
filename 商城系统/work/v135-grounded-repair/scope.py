"""Read a single public specification request from a confirmed owner's original turns."""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent/"vendor"))
from cn2an import cn2an

from archive_gate import normalize
from catalogue_adjudication import physical, PRIVATE_SOURCE
from catalogue_candidate_plan import SECRET
from catalogue_condition_options import NONACTIVE, PENDING
from catalogue_document_integrity import permits, requests
from catalogue_native_grounding import indexed_hits
from catalogue_source_language import QUERY, YESNO
from public_scope_shadow import PRIVATE, ORDER_REFERENCE


# Compositional public-specification vocabulary; these identify semantics, never answers.
# Values and citations always come from the independently re-read manufacturer archive.
TERMS = {
    ("subject","operating_environment"): "环境|周围空气|环境空气|周围环境",
    ("subject","imaging_sensor"): "成像传感器|图像传感器|影像传感器|传感器",
    ("subject","armrest"): "扶手",
    ("measure","separation"): "间距|间隔|间隔距离",
    ("measure","height"): "高度",
    ("measure","temperature"): "温度|气温",
    ("measure","humidity"): "相对湿度|湿度",
    ("measure","altitude"): "海拔高度|海拔",
    ("measure","pixels"): "像素数|像素数量",
    ("power_state","operating"): "通电运行|开机运行|正常运行|正常工作|开机工作|工作状态|运行状态|开机",
    ("power_state","storage_transport"): "储运|储存和运输|存储和运输|储存运输|存储运输|停机运输",
    ("noncondensing", True): "非冷凝|无冷凝|无凝露|不结露|无结露",
    ("noncondensing", False): "存在冷凝|有凝露|已凝露|出现凝露|有结露",
    ("quantity_basis","effective"): "有效像素|有效成像像素",
    ("quantity_basis","total"): "总像素|全部像素",
    ("bound","max"): "最大海拔|最高海拔|海拔上限",
    ("relative_to","floor"): "从地面|以地面为起点|离地",
    ("relative_to","seat"): "从座面|以座面为起点",
    ("relative_to","armrest_pair"): "双扶手之间|两侧扶手之间|两只扶手之间|两扶手之间",
    ("location","diagram"): "示意图|尺寸图",
    ("location","table"): "尺寸表|表格",
    ("document","manual"): "用户手册|使用手册|帮助指南|说明书",
    ("document","product_page"): "产品页面|产品页",
    ("document","specification_sheet"): "规格指南|规格表|规格书|技术规格表",
}
SOURCE_INTENT = re.compile(r"规格|参数|原厂|厂方|厂商|厂家|官方|手册|帮助指南|产品页|数据表|技术表")
NEUTRAL = re.compile(
    r"登记|记录|填写|填表|填报|核对|查阅|抄写|抄录|对应|指定|允许|规定|标出|列出|列为|"
    r"这台|该台|该设备|这种|这个|这一|那一|当前|刚才|上述|前述|这里|那里|情况下|条件下|"
    r"口径|范围|区间|参数|规格|数据|信息|数值|数字|原件|出处|这份|这项|这条|这栏|这格|"
    r"一条|一栏|一项|一格|那格|一行|一份|这张|表里|栏里|表中|表上|标注|清单|设备|产品|机器|"
    r"办公|座椅|两侧|两只|两边|双侧|一款|标准|原始|生产商|出厂|版本|工作时|正常|状态|"
    r"我|在|正|正在|只|要|想|查|核|记|抄|填|按|里|中|下|的|了|到|从|起|量|测|看|对|为|时|和|与|是|"
    r"多少|请问|请|嘛|吗|呢|版|上|间|该|这|个|款|对|带|着|着的|可|以|把|那|分|栏|格|行|标|表|数|"
    r"[\s，,。；;：:！？?!、（）()]")
YEAR = re.compile(r"(?<!\w)([0-9]{4})\s*年|([〇零一二三四五六七八九]{4})\s*年", re.ASCII)
MONTH = re.compile(r"([0-9]{1,2}|[一二三四五六七八九十]{1,3})\s*月")
AMBIENT = re.compile(r"(?<![\w.])([−–-]?\d+(?:\.\d+)?|(?:零下|负)?[零〇一二两三四五六七八九十百]+(?:点[零〇一二三四五六七八九]+)?)\s*(?:°\s*C|℃|摄氏度)", re.I|re.ASCII)
WITHDRAW = re.compile(r"^\s*(?:请)?(?:撤回|取消)(?:刚才|上一条|上一个)(?:的)?(?:条件|口径)[。.!！]?\s*$")
UNSAFE = re.compile(r"未|非|不|没|无|否|撤|取消|作废|换算|折算|转换|至少|假设|假如|如果|要是|可能|传闻|或|还是|只要|除外|除了|不是|比较|改装|实测|精确|准确到|\d")


@dataclass(frozen=True)
class Witness:
    key: str
    value: object
    turn: int
    start: int
    end: int


def marked_spans(native, sku, turns):
    records = native.by_product[sku]
    names = {term for r in records.values() for term in [r["product_name"], *r.get("aliases", ())] if term}
    verified_family = getattr(native.judge, "family_bindings", None)
    if verified_family and verified_family.resolve(turns[:-1], turns[-1]) == sku:
        for family, _, members, _ in verified_family.groups:
            if sku in members:
                names.add(family)
                names.update(v for v,_ in members[sku])
    result = []
    for t, text in enumerate(turns):
        for name in names:
            result.extend(Witness("sku", sku, t, a, b) for a,b in indexed_hits(text,name))
    return result


def read(native, sku, turns):
    if not SOURCE_INTENT.search(" ".join(turns)) or any(physical(t) or PRIVATE_SOURCE.search(t) or
            any(p.search(t) for p in (SECRET,PRIVATE,ORDER_REFERENCE,NONACTIVE,PENDING,YESNO)) for t in turns):
        return
    names = marked_spans(native, sku, turns)
    if not names:
        return
    records = native.by_product[sku]
    language = defaultdict(set)
    for item in native.lexemes:
        if item["source_ref"] in records:
            language[item["term"]].add((item["key"],item["value"]))
    for pair, aliases in TERMS.items():
        for term in aliases.split("|"):
            language[term].add(pair)
    all_turns = []
    for t, text in enumerate(turns):
        if WITHDRAW.fullmatch(text):
            # Only a preceding declaration consisting entirely of a single selector
            # can be withdrawn this way. Product identity and source requests stay bound.
            if not all_turns or not all_turns[-1][1]:
                return
            all_turns.pop()
            all_turns.append(([],False))
            continue
        witnesses = [n for n in names if n.turn==t]
        for term, facts in language.items():
            for a,b in indexed_hits(text,term):
                witnesses.extend(Witness(k,v,t,a,b) for k,v in facts)
        for pattern,key in [(YEAR,"year"),(MONTH,"month"),(AMBIENT,"ambient_c")]:
            for m in pattern.finditer(text):
                raw = next(v for v in m.groups() if v is not None)
                raw=raw.replace("−","-").replace("–","-").replace("零下","负")
                try:
                    if not raw.isascii():
                        mode = "normal" if key=="year" else "strict"
                        raw = str(cn2an(raw.replace("〇","零"),mode))
                    value = format(Decimal(raw), "f")
                except (ValueError, ArithmeticError):
                    return
                witnesses.append(Witness(key,value,t,*m.span()))
        clean = list(text)
        for w in witnesses:
            clean[w.start:w.end] = [" "]*(w.end-w.start)
        rest = "".join(clean)
        # Filter forbidden operators before consuming any ordinary connective text.
        if UNSAFE.search(rest):
            return
        # Match original offsets. Deleting recognized words before matching another
        # term could synthesize a new word across two separated fragments.
        covered = bytearray(len(text))
        for w in witnesses:
            covered[w.start:w.end] = bytes([1])*(w.end-w.start)
        for i in range(len(text)):
            if covered[i]:continue
            matches = [m for p in (NEUTRAL, QUERY) if (m:=p.match(text,i))]
            if not matches:return
            end=max(m.end() for m in matches)
            covered[i:end]=bytes([1])*(end-i)
        keys = {w.key for w in witnesses}
        single = len(keys)==1 and keys.isdisjoint({"sku","subject","measure","document"})
        all_turns.append((witnesses,single))
    spans = [w for matches,_ in all_turns for w in matches]
    by_key = defaultdict(set)
    for w in spans:
        by_key[w.key].add(w.value)
    by_key.pop("sku", None)
    subjects = by_key.pop("subject",set())
    measures = by_key.pop("measure",set())
    docs = by_key.pop("document",set())
    if len(measures)!=1 or len(docs)>1:
        return
    measure, = measures
    if measure=="separation" and by_key.get("relative_to")=={"armrest_pair"}:
        subjects.discard("armrest")
        subjects.add("armrest_pair")
    if len(subjects)!=1 or any(len(v)!=1 for v in by_key.values()):
        return
    subject, = subjects
    try:
        axes=normalize([(k,next(iter(v))) for k,v in by_key.items()])
    except ValueError:
        return
    return (dict(subject=subject,measure=measure,document=next(iter(docs),"any"),reading="nominal",axes=axes,
                 open_conditions=[],review_state=dict(buyer_uncertain=False,legacy_unsupported=False,unclassified=False)),
            spans)


def grounded_answer(native, sku, turns, layout, index):
    if len(layout)!=1 or index!=0 or not turns[-1].strip().endswith(("?","？")):
        return
    parsed = read(native,sku,turns)
    if not parsed:
        return
    frame, spans = parsed
    source=native.archive.resolve(sku,frame,verified_open_conditions=[])
    if source["status"]!="unique":
        return
    ref,=source["allowed_source_refs"]
    e=source["evidence"]
    cat=native.judge.catalogue
    doc=cat.evidence(ref,cat.version)
    if (not doc or doc["source_record"]["source_sha256"]!=e["source_sha256"] or doc["source_section"]!=e["locator"]
            or not permits(cat.catalogue_records[ref[7:]],requests(cat,turns,sku,index+1))):
        return
    result=cat._reply("answer",e["printed_value"]+"。"+e["condition"],sku,[doc])
    result["facts"]["native_archive"]=dict(mode="verified_runtime_spans",source_sha256=e["source_sha256"],source_ref=ref,
        focus=list(layout[index].target),witnesses=[dict(key=w.key,turn=w.turn,start=w.start,end=w.end) for w in spans])
    return result
