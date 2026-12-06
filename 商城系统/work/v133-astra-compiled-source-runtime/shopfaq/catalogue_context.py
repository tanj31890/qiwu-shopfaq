"""Public evidence constraints carried by a named object or the current set of questions."""
from dataclasses import dataclass
import re

from catalogue_contents import REVISION
from catalogue_reading import CatalogueConstraints
from catalogue_record import PUBLICATION, REGIONS
from product_guidance import norm


DOC = re.compile(r"说明书|手册|目录|规格书|规格表|报告|原厂资料|官方资料|内部记录|台账|文档")
YEAR = re.compile(r"(?<!\d)(20\d{2})(?!\d)")
SEASON = {"春夏": ("ss", "春夏"), "秋冬": ("aw", "fw", "秋冬")}
REGION = {k:v for k,v in REGIONS.items() if len(k)>1}
REGION_NAME = "|".join(sorted(REGION,key=len,reverse=True))
DOC_HEAD = re.compile(r"^(?:(?:只|仅)?(?:按|查|看|依据|照|用)?(?:照|据)?(?:原厂|厂家|官方)?"
                      rf"(?:(?:{REGION_NAME})|\s|20\d{{2}}年?|秋冬|春夏|原厂|官方|旧|纸本|纸)*"
                      r"(?:产品目录|目录|使用手册|手册|说明书|规格表|技术数据表|原厂资料)"
                      r"(?:中|上|里|内|所列|所载|注明|标注|标示|要求|列出|给出|规定|记录|写|说|的)*"
                      r"|(?:原厂|厂家|官方)(?:标注的|的)?)")
OPERAND = re.compile(r"(?<![a-z0-9.-])(?=[a-z0-9-]*[a-z])(?=[a-z0-9-]*\d)[a-z0-9]+(?:-[a-z0-9]+)*(?![a-z0-9.-])",re.I)
SELECTION = re.compile(r"先填|先记|先看|按|只用|使用|装入|换用|换成|选用|那栏|这栏|工况|条件")
SWITCH = re.compile(r"改按|改用|改看|改为|改成|换用|换成|重新按|以.+为准")
NEG_SOURCE = re.compile(r"不按|别按|不要按|不看|排除|不要看|不是按|不用|不要用")
SOURCE_MODIFIER = re.compile(r"内部|私有|私下|我自己|我手上|门店|售后|经销商|第三方")
ASK_TAIL = re.compile(r"(?:又|究竟|到底)?(?:是|为|有)?(?:什么|哪种|多少|几个|几)([^，,。？?]{0,10})$")
GRAMMAR = re.compile(r"^(?:这(?:一)?(?:台|只|款|件|种|个|根|把|支|型号)|那(?:一)?(?:台|只|款|件|个|型号)|该型号|该款|这个型号|的|请问|再问|另外|我想知道|我想查)+")
ACTUAL = re.compile(r"现场|实测|实际(?:有|多|测|收到|装)|我(?:手头|手上|腕上)|借来|改装后|替换后的")
COMPONENT_CLAUSE = re.compile(r"^(?:含有|带有|装着|装上|装|含|带)(.+?)(?:且|并|、|，|,)?(?:不含|不带|不装)(.+)$")
MEASUREMENT = re.compile(r"(?:的(?:机身|整机|整套|产品)?重量|[,，](?:机身|整机|整套|产品)?(?:标称|标|有)?(?:多重|有多重|重量是多少))$")


def assembly_contract(text, codes):
    """A closed measurement frame retains all included and excluded components."""
    text = field_core(text)
    measurement = MEASUREMENT.search(text)
    if not measurement:
        return
    frame = COMPONENT_CLAUSE.fullmatch(text[:measurement.start()])
    if not frame:
        return
    def items(value):
        result = set()
        for item in re.split(r"和|与|以及|、",value):
            deictic = re.match(r"^(?:这|那)(?:块|根|张|颗|只|个)",item)
            if deictic:
                if len(codes)!=1:
                    return
                item=next(iter(codes))+item[deictic.end():]
            if not re.fullmatch(r"[a-z0-9\-\u4e00-\u9fff]{1,28}",item):
                return
            result.add(item)
        return frozenset(result)
    included,excluded = items(frame[1]),items(frame[2])
    if included and excluded and included.isdisjoint(excluded):
        return included,excluded


def normalized(value):
    return re.sub(r"\s+", "", norm(value)).strip(" ，,：:。？！?!；;")


def literal_codes(text):
    return {m[0].casefold() for m in OPERAND.finditer(norm(text))}


@dataclass(frozen=True)
class Requirement:
    raw: str
    kind: str
    codes: frozenset = frozenset()

    def permits(self, catalogue, row):
        record = catalogue.catalogue_records[row["id"]]
        typed = CatalogueConstraints.from_request(self.raw)
        if typed.edition or not typed.permits(row,catalogue.scope_proofs.get(row["id"]),record):
            return False
        if any(r.casefold()!=record.revision for r in REVISION.findall(self.raw)):
            return False
        if self.codes and not self.codes <= literal_codes(row["label"]+" "+row.get("qualifier","")+" "+row.get("source_section","")):
            return False
        if self.kind != "document":
            return True
        if SOURCE_MODIFIER.search(self.raw):
            return False
        if NEG_SOURCE.search(self.raw):
            # A recognized negative selector is already checked by the typed
            # record contract; an unparsed exclusion cannot certify a row.
            return bool(typed.sources.excluded)
        years = YEAR.findall(self.raw)
        if years and any(y!=record.year for y in years):
            return False
        if any(k in self.raw and record.region!=v for k,v in REGION.items()):
            return False
        types = {k for k,pattern in PUBLICATION if pattern.search(self.raw)}
        if "目录" in self.raw:
            types.add("catalogue")
        if "手册" in self.raw:
            types.add("manual")
        if types and record.publication not in types:
            # A specifications table can be a section of a manufacturer page
            # or manual. A specifically requested document remains typed above.
            table = (types=={"specification"} and "规格表" in self.raw
                     and record.issuer=="manufacturer" and record.publication in {"product_page","manual","catalogue"}
                     and re.search(r"specifications?|technical data|规格|規格|仕様",row.get("source_section",""),re.I))
            if not table:
                return False
        revision = re.split(r"[^a-z0-9]+",record.revision or "")
        evidence = row["label"]+" "+row.get("source_section","")
        return all(word not in self.raw or word in evidence or any(t in revision for t in aliases)
                   for word,aliases in SEASON.items())


def requirements(text, catalogue):
    raw = norm(text).strip(" ，,。？！?!；;")
    typed = CatalogueConstraints.from_request(raw)
    result = []
    if DOC.search(raw) or typed.sources or typed.edition or REVISION.search(raw):
        result.append(Requirement(raw,"document"))
    cleaned = raw
    for a,b,_ in reversed(catalogue._dialogue_mentions(raw)):
        cleaned = cleaned[:a]+" "+cleaned[b:]
    codes = literal_codes(cleaned)
    if codes and SELECTION.search(cleaned) and not REVISION.search(raw):
        result.append(Requirement(raw,"setup",frozenset(codes)))
    elif typed.conditions or typed.changed_counterpart or typed.serving_bases or typed.excluded_serving_bases:
        result.append(Requirement(raw,"setup"))
    return result


class Scopes:
    def __init__(self):
        self.values = {}
        self.uncertain = set()

    def clear(self, subject):
        self.values.pop(subject, None)
        if subject[0]=="object":
            self.uncertain.discard(subject[1])

    def add(self, subject, value):
        entries = self.values.setdefault(subject, [])
        if SWITCH.search(value.raw):
            entries[:] = [r for r in entries if r.kind!=value.kind]
        if value not in entries:
            entries.append(value)

    def for_question(self, subject, sku, local, *, allow_sku):
        entries = list(self.values.get(None,()))
        keys = [("object",subject)]
        if allow_sku:
            keys.insert(0,("sku",sku))
        for key in keys:
            for rule in self.values.get(key,()):
                if SWITCH.search(rule.raw):
                    entries = [r for r in entries if r.kind!=rule.kind]
                entries.append(rule)
        for rule in local:
            if SWITCH.search(rule.raw):
                entries = [r for r in entries if r.kind!=rule.kind]
            entries.append(rule)
        return tuple(dict.fromkeys(entries))


def field_core(text):
    text = GRAMMAR.sub("", normalized(text))
    source = DOC_HEAD.match(text)
    if source:
        text = GRAMMAR.sub("",text[source.end():])
    return text


def literal_answer(catalogue, sku, raw, constraints, changed):
    """Only a full source-owned property and compatible constraints authorize rendering."""
    if sku in changed or ACTUAL.search(raw) or NEG_SOURCE.search(raw):
        return
    query = field_core(raw)
    tail = ASK_TAIL.search(query)
    codes = set().union(*(c.codes for c in constraints))
    assembly = assembly_contract(raw,codes)
    if not tail and not assembly:
        return
    stem = query[:tail.start()].removesuffix("的").replace("的","") if tail else ""
    suffix = tail[1].removesuffix("呢") if tail else ""
    if len(stem)<2 and not assembly:
        return
    allowed=[]
    for row in catalogue.products[sku]["facts"]:
        record = catalogue.catalogue_records[row["id"]]
        if (not record.source_sha256 or row["id"] in catalogue.applicability or row["id"] in catalogue.scope_proofs
                or re.search(r"原厂|厂家|厂商",norm(raw)) and record.issuer!="manufacturer"
                or not all(c.permits(catalogue,row) for c in constraints)):
            continue
        prop = field_core(row["label"]).replace("的","")
        if ((prop==stem and (not suffix or normalized(row["unit"])==suffix)) or (suffix and stem+suffix==prop)
                or (assembly and assembly_contract(row["label"],set())==assembly)):
            allowed.append(row)
    if len(allowed)!=1:
        return
    row, = allowed
    return catalogue._render_fields(sku, {row["field"]:[row]})
