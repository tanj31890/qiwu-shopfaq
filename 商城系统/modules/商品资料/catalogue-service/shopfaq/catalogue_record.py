"""Bind an explicit request for a source to a particular catalogue record."""

from dataclasses import dataclass
from hashlib import sha256
import json
import re
from urllib.parse import parse_qs, urlsplit

from inquiry_parts import QUOTE


REGIONS = {
    "美国": "us", "美": "us", "英国": "uk", "英": "uk", "中国": "cn", "大陆": "cn", "国行": "cn",
    "欧洲": "eu", "欧盟": "eu", "芬兰": "fi", "约旦": "jo", "全球": "global", "日本": "jp", "北美": "na", "亚太": "apac",
    "韩国": "kr", "加拿大": "ca", "澳洲": "au", "澳大利亚": "au", "德国": "de", "法国": "fr",
}
REGION = re.compile(r"(" + "|".join(sorted(REGIONS, key=len, reverse=True)) + r")\s*(?:地区)?(?:的)?(?:官网|网站|站点|产品页|商品页|站(?!着))")
ALL_ASKS = re.compile(
    r"(?:这|以下|上述)?(?:[两二三四几]|\d+)(?:个|项|条)?(?:问题|询问|请求|处|项)?.{0,4}(?:都|均|全)|"
    r"(?:所有|上面这些|以上|以下)的?(?:问题|询问|请求|内容)?(?:都|均|全)|"
    r"(?:以上|以下|上述)(?:这)?(?:[两二三四几]|\d+)(?:个|款|项|条)?(?:问(?:题)?|型号|商品|规格|款|项)(?:都|均|全)?|"
    r"(?:这|以上|以下|上述)?(?:[两二三四几]|\d+)(?:个|款|项|条)?(?:型号|商品|规格|问(?:题)?|款|项)"
    r"(?:的(?P<shared_property>[^\s，,。；;！？?!：:]{1,16}?))?"
    r"(?:都|均|全)?(?=(?:一律|一概|统一)?(?:只|仅)(?:看|按|照|参考|依据|根据|用|核对))"
)
SOURCE_CLAUSE = re.compile(
    rf"(?:^|[\s,，:：。；;?？!！])(?P<shared>{ALL_ASKS.pattern})?(?:麻烦|请|我(?:要|想|查的?是)|给我|帮我|"
    rf"另(?:外)?[问查]|再[问查]|顺便[问查]|再|另外|顺便){{0,5}}\s*(?:一律|一概|统一)?(?:只|仅|单独)?(?:想)?"
    r"(?P<exclude>不(?:是|要|想|打算|必|需)?|没有|没|未|无需|别|并非)?\s*"
    r"(?P<command>按照|按|照着?|根据|依据|参照|依照|核对|要看|要查|查查|查看|看看|查|看|认|以|用|拿|参考|考虑)\s*(?P<source>[^,，。；;?？!！]{1,56})"
)
SOURCE_INDEX = re.compile(r"^(?:上面(?:那种|那条|那份|这个|这个问题)|刚才(?:那条|那项)|这(?:一)?项)\s*")
CERTIFICATION = re.compile(r"能源之星|energy\s*star|(?:产品|能效)?认证(?:公开库|登记库|库|资料库|数据库|登记表|数据表|表)")
MANUFACTURER = r"(?:品牌(?:方)?|厂家|厂商|制造商|原厂)"
MANUFACTURER_PAGE = re.compile(rf"{MANUFACTURER}(?:自己的?|的)?(?:官方网站|官网|官方网页|原始网页|网站|网页|产品页|商品页)")
MANUFACTURER_DOCUMENT = rf"{MANUFACTURER}(?:自己的?|的)?(?:公开资料|技术资料|资料|文档|数据|参数表|表|规格书|手册|说明书)"
PUBLICATION = (
    ("manual", re.compile(r"用户手册|使用手册|维修手册|说明书|安装册|安装手册|随箱(?:纸本|纸页|手册)|装箱说明|随车.{0,8}折页")),
    ("specification", re.compile(r"规格指南|规格书|规格表|技术数据表")),
    ("label", re.compile(r"铭牌|吊牌|能效标[签贴]|包装背[面部]|机身贴[纸签]|贴在.{0,7}(?:机器|机器上|机身)")),
    ("test_report", re.compile(r"质检报告|测评报告|计量报告|检测报告|测试报告|验收报告|检测单|实验记录|实测(?:报告|记录)")),
    ("store_document", re.compile(r"(?:门店|仓库|经销商|工厂|售后|客服|第三方).{0,8}(?:那份|单据|记录|参数表|台账|答复|检测|测评|报告|维修单)")),
    ("catalogue", re.compile(r"产品目录|专业目录|历史目录")),
)
RECORD_NOUN = re.compile(r"记录|档案|目录|列表|表单|资料|公告|版本|文件|报告|(?:数|档)据|说明书|手册|规格指南|规格书|规格表|技术数据表|网页|官网|标签|铭牌|台账")
SPECIFIC_RECORD = re.compile(r"(?:那|这|上|前|另)(?:一)?份|内部|随附|随货|存档|原始版|截图|修订|旧版|新版|最新(?:的|那份)?|去年|上季度|上一版")
# A period qualifies a publication only when the same date phrase modifies a
# document noun or is explicitly labelled as its issue date.
DATE_YEAR = r"(?P<year>[1-9][0-9]{3})(?:\s*年|(?=\s*(?:[qQ][1-4]|版)))"
DATE_QUARTER = r"(?:[qQ]\s*(?P<q>[1-4])|第?\s*(?P<quarter>[1-4一二三四])\s*季度)"
DATE_MONTH = r"(?P<month>1[0-2]|0?[1-9]|十二|十一|十|[一二三四五六七八九])\s*月"
PERIOD = re.compile(r"(?<![A-Za-z0-9])(?=[0-9qQ第一二三四五六七八九十])(?:" + DATE_YEAR + r")?\s*(?:" + DATE_QUARTER +
                    r")?\s*(?:" + DATE_MONTH + r")?(?=\S|$)")
DOCUMENT_AFTER_DATE = re.compile(
    r"^\s*(?:(?:出版|发行|印行|发布|修订|修编|增订)(?!后|以[后前]|之[后前])|的|版(?:本)?|那份|这份|"
    r"厂家|厂商|原厂|品牌|官方|专业|产品|英文|中文|技术|历史|公开|第[一二三四五六七八九十0-9]+版|\s)*"
    r"(?:目录|手册|说明书|指南|规格书|规格表|公告|文档|文件|资料|记录|年刊|报告|网页|产品页|商品页|版本)"
)
ISSUE_DATE_LABEL = re.compile(r"(?:出版|发行|印行|修订)(?:年份|年月|日期|时间|期次)?(?:是|为|在|于|[:：])?\s*$")
ISSUE_IN_TITLE = re.compile(r"(?:目录|手册|说明书|规格书|规格表|公告|文档|资料)\s*[（(]\s*$")
PERIOD_RELATIVE = re.compile(r"^\s*(?:[之以][前后]|前后|以前|以后|以来|之后|之前|后|前)")
MONTH_NAMES = ("一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二")


def _publication_periods(text):
    """Read only date components from the same explicitly selected publication."""
    axes = set()
    for match in PERIOD.finditer(text):
        year, q, quarter, month = match.group("year", "q", "quarter", "month")
        if not any((year, q, quarter, month)):
            continue
        before, after = text[:match.start()], text[match.end():]
        attached = (DOCUMENT_AFTER_DATE.match(after) or ISSUE_DATE_LABEL.search(before)
                    or ISSUE_IN_TITLE.search(before) and re.match(r"\s*[)）]", after)
                    or re.match(r"\s*(?:版(?:本)?|年刊)", after))
        if not attached or PERIOD_RELATIVE.match(after):
            continue
        if year:
            axes.add(("year", year))
        if q or quarter:
            axes.add(("quarter", (q or quarter).translate(str.maketrans("一二三四", "1234"))))
        if month:
            number = int(month) if month.isascii() else MONTH_NAMES.index(month) + 1
            axes.add(("month", str(number)))
    return axes


RELATIVE_REVISION = re.compile(r"去年|上季度|上一版|旧版|新版|最新|修订(?:版|后)|第[一二三四五六七八九十\d]+(?:版|(?:次|轮)(?:修订|修正|更新))")
LOCATOR = re.compile(
    r"(?:(?<![a-z0-9_])pd_id(?![a-z0-9_])|(?:公开库|公开认证|能效认证|认证(?:公开库|数据库|数据集|登记表|表)?|登记库|登记表)"
    r"\s*(?:里面|之?中|里的?|上的?|的)?\s*(?:公开)?(?:记录|条目|登记)?\s*(?:id|编号|号)|"
    r"(?:公开记录|登记记录|登记条目|认证条目|认证登记)\s*(?:id|编号|号))"
    r"\s*(?:=|为|是|[:：]|为\s*)?\s*[#＃]?\s*(?P<entry>\d{4,14})(?!\d)|"
    r"(?:数据集\s*(?:id|编号|号))\s*(?:=|为|是|[:：])?\s*(?P<dataset>[a-z0-9]{4}-[a-z0-9]{4})(?![a-z0-9-])|"
    r"(?:文档|资料|手册|规格指南)(?:\s*(?:编号|代号|id))\s*(?:=|为|是|[:：])?\s*(?P<document_id>[a-z0-9][a-z0-9_.-]{2,79})|"
    r"(?:发布方(?:标识|编号))\s*(?:=|为|是|[:：])?\s*(?P<publisher_id>[a-z0-9][a-z0-9_.-]{2,79})",
    re.I,
)
PAGE = re.compile(r"第\s*(?P<cn>\d{1,4})\s*页|\b(?:p\.|page)\s*(?P<en>\d{1,4})(?!\d)", re.I)
PAGE_IN_CARD = re.compile(r"^\s*(?:page|p\.)\s*(\d{1,4})", re.I)
SECTION_END = re.compile(r"^\s*(?:的|这|那|这一|那一)?(?:小节|章节|栏目|一栏|栏|一列|列|部分|字段|项目|条目)")
SOURCE_TAIL = re.compile(r"^\s*(?:那项|这一项|那栏|里的?|下的|中所|下面|上所|所列|写的|给的|记载的)")
SOURCE_PREFIX = re.compile(
    r"(?:按(?:照)?|依据|根据|照着|只看|仅看|查|核对|以|从)\s*[^，,。；;！？?!]{0,42}$|"
    r"(?:公示|认证|文档|表格|手册|指南|规格表|报告|资料|页面|网页|说明书)[^，,。；;！？?!]{0,7}$"
)
CURRENT_SOURCE = re.compile(r"(?:这次|现在|今天|本次|本问)(?:请|只|仅|先|想|要){0,5}(?:按|看|查|核对|依据|用)")
REPORTED_SOURCE = re.compile(r"(?:曾经|刚才|前面|先前|之前|以前|上次|老早|早先)[^，,。；;！？?!]{0,40}(?:看过|读过|翻过|查过|"
                             r"说过|标成|核对|查到|写过|提到)|(?:我|我们)(?:也|先)?(?:看过|读过|翻过|查过|"
                             r"核对过|先翻到)|(?:拿来|用来|只是|仅供|只作|作为)(?:对照|参考)")
EXCLUDED_LOCATION = re.compile(r"(?:不按|排除|不要(?:按|看|用|查)|别(?:按|看|用|查)|不用|不需要|跳过)[^，,。；;！？?!]{0,20}$")
SOURCE_STEM = re.compile(r"(?:那份|这份|该份|另一份|另一版|这一版|那一版|上一份|上份|上次那份|截图版|纸质版|订货时那份)"
                         r"[^，,。；;！？?!]{0,18}(?:资料|说明|文件|清单|报告|数据|纪录|记录|说法|表)")
NAMED_BASIS = re.compile(r"(?:以|按照?|照着|依据|根据)\s*(?P<document>[^，,。；;！？?!]{2,54}?)"
                         r"\s*(?:为准|作准|做准|为依据|作为基准|为凭)")
EXTERNAL_DOCUMENT = re.compile(r"(?:完工|施工|安装|交付|签收|移交|验收|修理|检修|调试|出库|拆装|维修)(?:单|回执|记录|单据|清单|档案|笔记|报告)")
SOURCE_WORDS = re.compile(r"(?:文档|手册|说明书|规格表|规格书|指南|资料|报告|清单|登记表|认证记录|公示表|官方数据|网页|页面|公告|档案|版本)$")
BARE_PUBLICATIONS = frozenset({"厂家说明书", "原厂说明书", "用户手册", "使用手册", "安装手册", "规格指南", "规格表", "规格书",
                               "技术数据表", "认证表", "认证登记表", "公开认证表", "能源之星", "产品目录"})
SECTION_LABELS = {
    "standardincludes": {"标准配置", "标准包含", "标配"},
    "options": {"选配", "可选配置", "选项"},
    "includes": {"随箱清单", "装箱清单", "包含件"},
    "lift": {"升降", "升降范围"},
    "dimensions": {"尺寸", "外形尺寸"},
    "technicaldata": {"技术数据", "技术参数"},
    "controls": {"操作控件", "控制部件"},
}
NEGATED = re.compile(r"(?:不|没|未|别|不按|不看|不用|不要|不需要|并非|排除|不考虑)\s*$")
DOCUMENT_LOCATION = re.compile(
    rf"(?P<title>[^,，。；;！？?!]{{0,55}}?(?:{MANUFACTURER_DOCUMENT}|记录|档案|目录|公报|登记表|台账|手册|安装册|说明书|折页|报告|规格指南|规格书|规格表|技术数据表|铭牌|标签|网页|商品页|官网))"
    r"(?:的)?(?:里(?:面)?|中|内|上)(?!台|一|来|次|机食|桌|档|挡|升|架|卡)|"
    r"(?P<printed>[^,，。；;！？?!]{0,48}?(?:铭牌|标签|折页|手册|安装册|包装盒|说明书|报告|台账))"
    r"(?:上|内|里)?(?:所)?(?:写|标|列|给|记)(?:着|的|出来|载|明|到)"
)
SPEECH_CUE = re.compile(r"多少|多[大长宽高重厚深]|几(?:瓦|度|毫米|厘米|华氏度|分钟|个|套)|什么|哪(?:些|种)|怎么|呢|吗|[?？]|"
                        r"(?:(?:想|帮我|请|再)(?:要)?)?(?:核对|查一下|确认一下|看看)")
REPORTED_READING = re.compile(r"^\s*(?:已|曾|早就|之前|刚才|刚)?(?:查|看|读|找到|找|核对|抄|记)(?:过|到|了)(?!的是)")
ATTRIBUTED_FIELD = re.compile(r"^\s*的[\w -]{1,24}[。；;\s]*$")
MANUFACTURER_HOSTS = {
    "ikea-cn": "www.ikea.cn", "patagonia-us": "www.patagonia.com", "decathlon-uk": "www.decathlon.co.uk",
    "birkenstock-eu": "www.birkenstock.com", "bosch-jo": "www.bosch-professional.com",
    "topeak-global": "www.topeak.com", "darntough-us": "darntough.com", "deciem-fi": "theordinary.com",
}
HASH = re.compile(r"[0-9a-f]{64}")
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_.-]{2,79}")
RECORD_KEYS = {"publisher_id", "publisher_host", "source_url", "source_sha256", "issuer", "publication"}
OPTIONAL_KEYS = {"region", "year", "quarter", "month", "revision"}


@dataclass(frozen=True)
class CatalogueRecord:
    issuer: str | None
    publication: str | None
    region: str | None = None
    dataset: str | None = None
    entry: str | None = None
    year: str | None = None
    quarter: str | None = None
    month: str | None = None
    revision: str | None = None
    document_id: str | None = None
    publisher_id: str | None = None
    source_sha256: str | None = None

    @classmethod
    def approved(cls, identifier, entry):
        if (not isinstance(entry, dict) or not RECORD_KEYS <= entry.keys() <= RECORD_KEYS | OPTIONAL_KEYS
                or not all(isinstance(value, str) and value for value in entry.values())
                or not IDENTIFIER.fullmatch(identifier) or not IDENTIFIER.fullmatch(entry["publisher_id"])
                or not HASH.fullmatch(entry["source_sha256"])
                or entry["issuer"] not in {"manufacturer", "certification"}
                or entry["publication"] not in {"manual", "specification", "product_page", "catalogue", "registry", "label", "test_report"}):
            raise ValueError(f"Invalid public source declaration {identifier!r}")
        source = urlsplit(entry["source_url"])
        if (source.scheme != "https" or source.hostname != entry["publisher_host"] or source.username is not None
                or source.password is not None or source.fragment or not source.path):
            raise ValueError(f"Public source URL differs from its declared host: {identifier!r}")
        if (("region" in entry and entry["region"] not in REGIONS.values())
                or ("year" in entry and not re.fullmatch(r"[1-9][0-9]{3}", entry["year"]))
                or ("quarter" in entry and ("year" not in entry or entry["quarter"] not in {"1", "2", "3", "4"}))
                or ("month" in entry and ("year" not in entry or not re.fullmatch(r"[1-9]|1[0-2]", entry["month"])))
                or ("revision" in entry and (entry["revision"] == "unverified_record" or not IDENTIFIER.fullmatch(entry["revision"])))):
            raise ValueError(f"Invalid public source issue: {identifier!r}")
        if "month" in entry and "quarter" in entry and (int(entry["month"]) - 1) // 3 + 1 != int(entry["quarter"]):
            raise ValueError(f"Inconsistent public source month and quarter: {identifier!r}")
        return cls(entry["issuer"], entry["publication"], entry.get("region"), year=entry.get("year"),
                   quarter=entry.get("quarter"), month=entry.get("month"), revision=entry.get("revision"), document_id=identifier,
                   publisher_id=entry["publisher_id"], source_sha256=entry["source_sha256"])

    @classmethod
    def from_row(cls, row):
        url = urlsplit(row["source_url"])
        host = url.hostname
        if host == "energystar.gov" or host and host.endswith(".energystar.gov"):
            dataset = row.get("source_dataset")
            entry = str(row["snapshot_row_id"]) if "snapshot_row_id" in row else None
            if not dataset or url.path != f"/resource/{dataset}.json" or parse_qs(url.query).get("pd_id") != [entry]:
                dataset, entry = None, None
            return cls("certification", "registry", dataset=dataset, entry=entry)
        group = row.get("source_group")
        if not isinstance(group, str) or MANUFACTURER_HOSTS.get(group) != host:
            return cls(None, None)
        region = group.rsplit("-", 1)[-1]
        if region not in REGIONS.values():
            region = None
        # This archived publication identifies its issue in its official filename.
        if group == "birkenstock-eu" and host == "www.birkenstock.com":
            issue = re.fullmatch(r"BKS_Professional_Katalog_Q([1-4])_(20\d{2})_EN\.pdf", url.path.rsplit("/", 1)[-1])
            if issue:
                return cls("manufacturer", "catalogue", region, year=issue[2], quarter=issue[1])
        return cls("manufacturer", "product_page", region)


@dataclass(frozen=True)
class RecordRequest:
    required: frozenset[tuple[str, str]]
    excluded: tuple[frozenset[tuple[str, str]], ...]
    locations: tuple = ()
    property_limits: tuple = ()

    def __bool__(self):
        return bool(self.required or self.excluded or self.property_limits or any(item.active for item in self.locations))

    def permits(self, record, row=None):
        if any((row is None or _property_matches(label, row)) and not request.permits(record, row)
               for label, request in self.property_limits):
            return False
        if not record.year and any(axis in {"quarter", "month"} for axis, _ in self.required):
            return False
        if any(getattr(record, axis) != value for axis, value in self.required):
            return False
        # A missing dimension cannot establish that a record lies outside a restriction.
        if not all(any(getattr(record, axis) not in (None, value) for axis, value in group)
                   for group in self.excluded):
            return False
        active = tuple(item for item in self.locations if item.active)
        if not active:
            return True
        if row is None:
            return False
        present = _row_locations(row, record)
        for requirement in active:
            documented = present.get(requirement.kind, set())
            if not documented or (requirement.value in documented) == requirement.excluded:
                return False
        return True


@dataclass(frozen=True)
class Location:
    start: int
    end: int
    kind: str
    value: str
    active: bool
    excluded: bool


def _clean(value):
    return "".join(char for char in value.casefold() if char.isalnum())


def _row_locations(row, record):
    """Only genuine headings, original registry columns and registered IDs qualify."""
    result = {"page": set(), "section": set(), "document": set()}
    if record.document_id:
        result["document"].add(_clean(record.document_id))
    for chunk in re.split(r"\s*[•›>]\s*|\s+/\s+", row.get("source_section") or ""):
        if match := PAGE_IN_CARD.match(chunk):
            result["page"].add(str(int(match[1])))
            continue
        if name := _clean(chunk):
            result["section"].add(name)
            result["section"].update(_clean(alias) for alias in SECTION_LABELS.get(name, ()))
    if record.issuer == "certification" and record.dataset and record.entry:
        # The public column title, its key and the verified translated field
        # label name one item in this registry row.
        for key in ("source_column_title", "source_field", "label"):
            if name := _clean(row.get(key) or ""):
                result["section"].add(name)
    return result


def _location_prefix(text, offset):
    return re.split(r"[，,。；;！？?!\r\n]", text[:offset])[-1]


def _background_source(before, after=""):
    past = REPORTED_SOURCE.search(before)
    adopted = CURRENT_SOURCE.search(before)
    return bool((past and (not adopted or adopted.start() < past.start()))
                or re.match(r"^\s*(?:只是|仅供|只作|作(?:为)?)(?:对照|参考)", after))


def source_locations(text):
    results = []
    quotes = tuple(QUOTE.finditer(text))
    for match in PAGE.finditer(text):
        if any(quote.start() <= match.start() < quote.end() for quote in quotes):
            continue
        start, end = match.span()
        prefix = _location_prefix(text, start)
        results.append(Location(start, end, "page", str(int(match["cn"] or match["en"])),
                                not _background_source(prefix, text[end:]), bool(EXCLUDED_LOCATION.search(prefix))))
    for quote in quotes:
        start, end = quote.span()
        before, after = _location_prefix(text, start), text[end:]
        section = SECTION_END.match(after)
        if not (section or SOURCE_PREFIX.search(before) and (SOURCE_TAIL.match(after) or quote[0][0] == "《"
                           or re.search(r"手册|指南|规格|表(?:中|里|上|的)|认证|报告|资料|页", before))):
            continue
        name = quote[0][1:-1].strip()
        if not _clean(name):
            continue
        document = not section and (quote[0][0] == "《" or SOURCE_WORDS.search(name))
        if document and name in BARE_PUBLICATIONS:
            continue
        results.append(Location(start, end + (section.end() if section else 0), "document" if document else "section",
                                _clean(name), not _background_source(before, after), bool(EXCLUDED_LOCATION.search(before))))
    return tuple(sorted(results, key=lambda item: item.start))


def hide_source_locations(text, locations):
    """Do not allow a heading to supply a missing measurement predicate."""
    masked = list(text)
    for item in locations:
        masked[item.start:item.end] = " " * (item.end - item.start)
    return "".join(masked)


def shared_source_context(text):
    """Retain a current source directive explicitly applying to all subquestions."""
    directives = []
    quotes = tuple(QUOTE.finditer(text))
    for match in SOURCE_CLAUSE.finditer(text):
        if not match["shared"] or any(q.start() <= match.start("shared") < q.end() for q in quotes):
            continue
        if _background_source(_location_prefix(text, match.start("command")), text[match.end():]):
            continue
        start, end = match.span("source")
        locators = tuple(LOCATOR.finditer(text, start, end))
        separators = [index for index in range(start, end) if text[index] in "：:"
                      and not any(locator.start() <= index < locator.end() for locator in locators)
                      and not any(quote.start() <= index < quote.end() for quote in quotes)]
        if separators:
            end = separators[0]
        directive = text[match.start("shared"):end].strip()
        if requested_record(directive):
            directives.append(directive)
    return "，".join(dict.fromkeys(directives))


def _source_axes(text):
    axes = set()
    if CERTIFICATION.search(text):
        axes.add(("issuer", "certification"))
    if MANUFACTURER_PAGE.search(text) or re.search(MANUFACTURER_DOCUMENT, text):
        axes.add(("issuer", "manufacturer"))
    if re.search(r"商品页|产品页", text):
        axes.add(("publication", "product_page"))
    for region in REGION.finditer(text):
        axes.update((("issuer", "manufacturer"), ("region", REGIONS[region[1]])))
    for kind, cue in PUBLICATION:
        if cue.search(text):
            axes.add(("publication", kind))
    if RECORD_NOUN.search(text):
        axes.update(_publication_periods(text))
        if RELATIVE_REVISION.search(text) or not axes and SPECIFIC_RECORD.search(text):
            axes.add(("revision", "unverified_record"))
    return axes


DIMENSION_WORDS = re.compile(r"尺寸|长度|宽度|高度|深度|厚度|直径|内长|孔距|行程")
PROPERTY_WORDS = tuple(re.compile(pattern) for pattern in (
    r"承重|负重|负荷|承载(?:量|上限)?|载重|载荷|载重量",
    r"功率|功耗|瓦数|用电功率|耗电功率",
    r"容积|容量|体积",
    r"净重|自重|重量|净质量",
    r"材质|材料|成分|织物|纤维|用料|原料|面料",
)) + (DIMENSION_WORDS,)
PROPERTY_MODIFIER = re.compile(r"^(?:(?:额定|标称|标准|最大|最低|最高|总|允许|各自)(?:的)?)+")


def _property_matches(label, row):
    label = PROPERTY_MODIFIER.sub("", label.removesuffix("上限")).strip()
    description = " ".join(word for word in (row["label"], *row.get("field_aliases", ()), row.get("source_column_title"))
                           if isinstance(word, str))
    for family in PROPERTY_WORDS:
        if family.fullmatch(label):
            described = {word for word in PROPERTY_WORDS if word.search(description)}
            if not described:
                return True
            # A specific dimension does not stand for all other dimensions.
            if family is DIMENSION_WORDS and label != "尺寸":
                return label in description
            return family in described
    # An unknown property name cannot establish that a record is unrelated.
    return True


def _locator_axes(match):
    axis = (match.lastgroup, match[match.lastgroup].lower())
    return (axis, ("issuer", "certification")) if match.lastgroup in {"entry", "dataset"} else (axis,)


def load_record_manifests(paths):
    approved = {}
    seen = {}
    for path in paths:
        blob = path.read_bytes()
        manifest = json.loads(blob)
        if (not isinstance(manifest, dict) or manifest.keys() != {"schema_version", "catalog_sha256", "documents"}
                or type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
                or not isinstance(manifest["catalog_sha256"], str) or not HASH.fullmatch(manifest["catalog_sha256"])
                or not isinstance(manifest["documents"], dict) or not manifest["documents"]):
            raise ValueError(f"Invalid public source manifest: {path}")
        digest = manifest["catalog_sha256"]
        if digest in approved:
            raise ValueError(f"Duplicate source manifest for catalogue {digest}")
        documents = {}
        for identifier, entry in manifest["documents"].items():
            reviewed = CatalogueRecord.approved(identifier, entry)
            declaration = (entry["source_url"], reviewed)
            if seen.setdefault(identifier, declaration) != declaration:
                raise ValueError(f"Conflicting public source declaration {identifier!r}")
            documents[identifier] = declaration
        approved[digest] = (sha256(blob).digest(), documents)
    return approved


def requested_record(question):
    """Keep affirmative and excluded documents, including compound identifiers."""
    required, excluded = set(), []
    locations = source_locations(question)
    property_limits = []
    property_locations = set()
    trimmed = SOURCE_INDEX.match(question.strip(" ，,"))
    if trimmed:
        question = question.strip(" ，,")[trimmed.end():]
    clauses = list(SOURCE_CLAUSE.finditer(question))
    locators = [item for item in LOCATOR.finditer(question)
                if not _background_source(_location_prefix(question, item.start()), question[item.end():])]
    for match in clauses:
        if _background_source(_location_prefix(question, match.start("command"))):
            continue
        axes = _source_axes(match["source"])
        start, end = match.span("source")
        for locator in locators:
            if start <= locator.start() < end:
                axes.update(_locator_axes(locator))
        if not axes and SOURCE_STEM.search(match["source"]):
            axes.add(("revision", "unverified_record"))
        negative = bool(match["exclude"] or NEGATED.search(question[:match.start("command")]))
        if topic := match["shared_property"]:
            local = tuple(item for item in locations if start <= item.start < end)
            scoped = RecordRequest(frozenset() if negative else frozenset(axes),
                                   (frozenset(axes),) if negative and axes else (), local)
            if scoped:
                property_limits.append((topic, scoped))
                property_locations.update(local)
        elif axes:
            if negative:
                excluded.append(frozenset(axes))
            else:
                required.update(axes)
    for locator in locators:
        if not any(match.start("source") <= locator.start() < match.end("source") for match in clauses):
            required.update(_locator_axes(locator))
    for match in NAMED_BASIS.finditer(question):
        if any(clause["shared_property"] and clause.start("source") <= match.start() < clause.end("source")
               for clause in clauses):
            continue
        before = _location_prefix(question, match.start())
        if _background_source(before, question[match.end():]):
            continue
        document = match["document"]
        if EXTERNAL_DOCUMENT.search(document):
            axes = frozenset({("publication", "store_document")})
            if NEGATED.search(question[:match.start()]):
                excluded.append(axes)
            else:
                required.update(axes)
    for location in DOCUMENT_LOCATION.finditer(question):
        if any(match.start("source") <= location.start() < match.end("source") or
               location.start() <= match.start("command") < location.end() for match in clauses):
            continue
        continuation = re.split(r"[。；;！!\r\n]", question[location.end():], maxsplit=1)[0]
        if REPORTED_READING.match(continuation) or not (SPEECH_CUE.search(continuation) or ATTRIBUTED_FIELD.fullmatch(continuation)):
            continue
        document = location["title"] or location["printed"]
        axes = _source_axes(document)
        if not axes and re.search(r"折页|包装盒|铭牌|手册|说明书|我(?:手里|看到的)|那份", document):
            axes.add(("revision", "unverified_record"))
        required.update(axes)
    return RecordRequest(frozenset(required), tuple(dict.fromkeys(excluded)),
                         tuple(item for item in locations if item not in property_locations),
                         tuple(dict.fromkeys(property_limits)))


REGIONAL_SOURCE_HEAD = re.compile(
    r"^(?:[\s,，]+|请|麻烦)*(?:请)?(?:仅|只)?(?:查|看|按|照|依据|根据|用)\s*" + REGION.pattern + r"(?:上的|的)?\s*"
)
MANUFACTURER_SOURCE_HEAD = re.compile(
    rf"^(?:[\s,，:：]+|请问|麻烦|请|帮我|这次)*(?:仅|只)?(?:按(?:照)?|依照|根据|依据|以|查|核对|看)?\s*"
    rf"(?:(?:{MANUFACTURER_PAGE.pattern}|(?:官方网站|官网)|{MANUFACTURER}(?:的)?(?:公开资料|资料|页面))"
    rf"(?:上面|里面|里头|所载|上|中|内|里)?(?:给出|公布|载明|注明|记载|标注|标示|写|列|给|标)?"
    rf"(?:为准[\s,，:：]+|的\s*|[\s,，:：]+)|{MANUFACTURER}(?:公布|标注|标示|写|标|给|公开)的)"
)
