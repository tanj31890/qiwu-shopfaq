"""Bind questions about supplied parts to the subject of a manufacturer's contents record."""
from functools import lru_cache
import re

from inquiry_parts import parts_service_request


COUNT = re.compile(r"数量|数目|多少|几(?:个|件|只|枚|颗|根|条|张|片|把|套|支|块|对|副|本|包|节|台|瓶|组|种|[?？]|$)")
SUPPLIED = re.compile(r"图示|随附|附带|随箱|随盒|标配|随包装|包装(?:内|清单|内容|中)|装箱(?:清单|单)|盒内|箱内|包装里|包含|内含|附送|随货")
PRESENCE = re.compile(r"有没有|有无|含不含|包不包|带不带|送不送|附不附|另(?:买|购|配)|单(?:买|独买)|"
                      r"(?:有|含|带|配|附|送).{0,20}(?:吗|么|没|[?？])|是否.{0,8}(?:有|含|带|配|附|送)")
OTHER_PROPERTY = re.compile(r"兼容|适配|通用|适用|能用在|能否.{0,5}(?:用|装在)|能不能.{0,5}(?:用|替)|"
                            r"承重|价格|价钱|尺寸|多长|多重|长度|直径|型号是|哪个编号|什么编号|"
                            r"左边|右边|单边|一侧|每侧|每个孔|几个孔|每颗|每根|最多|至少|最少|几种")
CODE = re.compile(r"(?<![a-z0-9.-])(?:[a-z]*\d[a-z0-9-]{2,}|[a-z]+-\d[a-z0-9-]*)(?![a-z0-9.-])", re.I)
REVISION = re.compile(r"(?<![a-z0-9-])([a-z0-9]+(?:-[a-z0-9]+){2,})\s*(?:这(?:一)?版|版|版本|修订)", re.I)
GROUP = re.compile(r"图示组|整组|这一组|这组|一整组")
INDIVIDUAL = re.compile(r"单独|分别|各自|其中一|这一种|仅看|只看")
SUBJECT_MARKERS = re.compile(r"图示组|装配图|示意图|图示|(?:标注|标示|标明|标的|所示|提供|附带|随附|随箱|随盒|标配|是否|数量|数目|件数|配件数量|"
                             r"包含|包装内|包装清单|盒内|箱内|包装内容|装箱清单)|[\s：:()（）]")


@lru_cache(maxsize=8192)
def _subjects(label, aliases):
    codes = tuple(CODE.findall(label.lower()))
    subjects = set()
    for phrase in (label, *aliases):
        name = CODE.sub("", phrase.lower())
        name = SUBJECT_MARKERS.sub("", name).strip("的/、-")
        if len(name) >= 2 and name not in ("配件", "物料", "附件", "标准", "随附物"):
            subjects.add(name)
            if name.endswith("脚轮"):
                subjects.add(name[:-2] + "轮")
    return codes, frozenset(subjects)


def content_record(row, record):
    return bool(record.issuer == "manufacturer" and record.source_sha256
                and SUPPLIED.search(row["label"] + " " + row.get("source_section", ""))
                and (COUNT.search(row["label"]) or SUPPLIED.search(row["label"])
                     or re.search(r"(?:pack|box|includ|supplied|bundle|contents)", row["field"], re.I)))


def contents_inquiry(text):
    document = SUPPLIED.search(text) or re.search(r"说明书|原厂|装配图|装配说明|手册|配件|附件", text)
    return bool(document and (COUNT.search(text) or PRESENCE.search(text) or re.search(r"哪个编号|什么编号", text)))


UNRESOLVED_PART = re.compile(r"(?:配件|物料|零件|部件)?编号.{0,8}(?:看不清|没看清|不确定|不记得|不知道)|"
                             r"(?:不知道|没看清|不确定).{0,7}(?:配件|物料|零件|部件)(?:编号|号)")


PACKING_SECTION = re.compile(r"包装(?:内附|内容|清单)|装箱(?:清单|单)|随附(?:附件|配件)|随机附件|"
                             r"what['’]?s in the box|in the box|pack(?:age|aging) contents|included accessories", re.I)
COMPATIBILITY = re.compile(r"兼容|适配|通用|支持.{0,16}(?:配|连|搭|用)|(?:能不能|能否).{0,8}(?:搭配|配合|连接)")
PACKING_SOURCE = re.compile(r"原厂|原装|出厂|厂商|厂家|标配|包装|官方|另配|随附|清单|手册|资料|指南|盒里")
LENGTH = re.compile(r"多长|全长|长度|多少(?:毫米|厘米|公分|米)|几(?:毫米|厘米|米)")
INCREMENT = re.compile(r"延(?:长|伸)|增(?:加|大)|扩大")
REACH = re.compile(r"范围|距离|触达")
CONNECTORS = re.compile(r"插口|接头|接口|两端|插头|端口")
MOUNT = re.compile(r"预装|出厂.{0,10}装|本来.{0,10}装|装在")
SIZE = re.compile(r"(?<![a-z0-9])([a-z\d]{1,3})\s*号", re.I)
TALLY = re.compile(r"\d+\s*(?:个|只|件|根|条|枚|套|把|张|支|颗|块|节|副|对|片)")
ACTUAL_CONTENTS = re.compile(r"(?:手头|手上|手里|现场)(?:还)?剩|没(?:有)?(?:点数|清点)|二手(?:货|的|件)|"
                             r"(?:改装|换装|重装|拆过).{0,10}(?:现有|现在|实物|手头)|"
                             r"(?:拿到|收到|寄来|拆出|拿出)(?:的|手的).{0,16}(?:实测|实际|量起来|称起来)")
RETIRED_FOCUS = re.compile(r"^(?:我)?(?:并)?(?:不是(?:说|问|查)|不(?:再)?(?:查|问)|别查|不用(?:查|看|问))")


def active_contents_focus(text):
    clauses = re.split(r"[,，]", text)
    if len(clauses) > 1:
        clauses = [clause for clause in clauses if not RETIRED_FOCUS.match(clause.strip())]
    return "，".join(clauses).strip()


def asks_actual_contents(text):
    clauses = re.split(r"[,，。]", text)
    positions = [i for i, clause in enumerate(clauses) if ACTUAL_CONTENTS.search(clause)]
    if not positions:
        return False
    later = "".join(clauses[positions[-1]+1:])
    # A past observation can motivate a document request. A document cannot
    # establish the current observed condition when that is the actual target.
    document_value = PACKING_SOURCE.search(later) and re.search(r"写|标|列|随附|标配|本来|出厂|应(?:有|附|配)|配几", later)
    return not document_value or bool(re.search(r"实[际收物]|现在|目前|我.{0,5}(?:这|那)", later))

def packaging_record(row, record):
    return bool(record.issuer == "manufacturer" and record.source_sha256 and
                (PACKING_SECTION.search(row.get("source_section", "")) or COMPATIBILITY.search(row["label"])))


def package_attribute(row, text):
    """Require evidence of the requested attribute as well as the named accessory."""
    query = re.sub(r"\s+", "", active_contents_focus(text).lower())
    value = str(row["value"]).lower()
    label = row["label"].lower()
    names = [re.sub(r"\s+", "", n.lower()) for n in (label, *row.get("field_aliases", ()))]
    subject = any(n in query for n in names)
    # A size label may identify a component described in a list of sizes.
    sizes = SIZE.findall(text)
    # The size belongs to the record's component. An explicit different noun
    # following the size cannot borrow that component's count or placement.
    size_match = bool(sizes and all(re.search(r"(?<![a-z\d])" + re.escape(size.lower()) + r"(?![a-z\d])", value)
                                    for size in sizes))
    for match in SIZE.finditer(text):
        tail = text[match.end():].lstrip()
        if re.match(r"[\u4e00-\u9fff]", tail) and not re.match(r"是|的|会|有|要|应|其|在|放|装|共|各|原厂|按", tail):
            if len(tail) < 2 or tail[:2] not in (label + value):
                return False
    if sizes and not size_match:
        return False
    if COMPATIBILITY.search(query):
        return bool(COMPATIBILITY.search(label) and COMPATIBILITY.search(value) and
                    (subject or any(n.removesuffix("兼容性") in query for n in names if n.endswith("兼容性"))))
    if COMPATIBILITY.search(label):
        return False
    if REACH.search(query) and INCREMENT.search(query):
        return bool(REACH.search(label) and INCREMENT.search(label) and TYPED_LENGTH.search(value + row["unit"]))
    if LENGTH.search(query):
        return bool(subject and not REACH.search(label) and TYPED_LENGTH.search(value + row["unit"]))
    if CONNECTORS.search(query):
        return bool(subject and re.search(r"[a-z][a-z\d-]*\s*(?:至|到|转|to)\s*[a-z][a-z\d-]*", value))
    if MOUNT.search(query):
        return bool((subject or size_match) and MOUNT.search(value))
    if OTHER_PROPERTY.search(query) or re.search(r"材质|颜色|色号|编号|保修|价格|重量|多少(?:克|斤)", query):
        return False
    if COUNT.search(query):
        return bool((subject or size_match) and TALLY.search(value))
    return bool(subject and PRESENCE.search(query) and (TALLY.search(value) or
                re.search(r"随附|附带|含|未列|随箱|附送|标配", value)))


TYPED_LENGTH = re.compile(r"\d(?:\.\d+)?\s*(?:厘米|毫米|公分|米|cm|mm)(?:$|[^a-z])")

def content_ask(row, record, text):
    if not content_record(row, record) or parts_service_request(text) or OTHER_PROPERTY.search(text):
        return False
    if not (COUNT.search(text) or PRESENCE.search(text)):
        return False
    count = re.fullmatch(r"\d+", str(row["value"]))
    if COUNT.search(text) and not count:
        return False
    revisions = REVISION.findall(text)
    if revisions and any(rev.lower() != record.revision for rev in revisions):
        return False
    codes, names = _subjects(row["label"], tuple(row.get("field_aliases", ())))
    question = REVISION.sub("", text.lower())
    requested_codes = set(CODE.findall(question))
    if requested_codes:
        return bool(codes and requested_codes == set(codes)
                    and (len(codes) == 1 or not INDIVIDUAL.search(question)))
    if len(codes) > 1 and (INDIVIDUAL.search(question) or not GROUP.search(question)):
        return False
    return any(re.search(r"(?<!不)(?<!非)" + re.escape(name), question) for name in names)
