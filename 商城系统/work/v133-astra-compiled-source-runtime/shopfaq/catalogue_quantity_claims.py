"""Apply exact typed quantities from an archived product table or statement."""

from fractions import Fraction
import re

from catalogue_defined_field import DefinedFields
from catalogue_reading import CatalogueConstraints
from catalogue_source_claims import norm


RELATIONS = {"dimensions": "dimensions", "mass": "weight", "length": "length",
             "rotation_range": "speed_range", "maximum_voltage": "voltage"}
UNITS = {"dimensions": {"mm", "cm", "in"}, "mass": {"g", "kg", "lb"},
         "length": {"mm", "cm", "m", "in"}, "rotation_range": {"rpm"}, "maximum_voltage": {"v"}}
MEASURE = r"(?:\d+[- ]\d+/\d+|\d+/\d+|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
APPROX = re.compile(r"^\s*(?:approx\.?|approximately|about|约)\s*",re.I)
ACTUAL = re.compile(r"实测|实际|我这台.*量|称出来|手里.*称|改装|更换后|定制|卖家另配|零售包装|外箱|运输包装")
BODY = re.compile(r"仅机身|只(?:算|计|称|量|看)?(?:相机)?机身|仅(?:相机)?本体|光机身|裸机|body only", re.I)
BATTERY = re.compile(r"(?:电池)(?!盖)|battery(?!\s+cap)", re.I)
MEMORY = re.compile(r"(?:存储|储存|内存|记忆|sd)卡|memory card", re.I)
CAP_EXCLUDED = re.compile(r"(?:不含|不带|不装|拆下|拆除|去掉|去除|拿掉|without)\s*(?:机身盖|机体盖|机身保护盖|body cap)", re.I)
CAP_ADDED = re.compile(r"(?:包含|包括|含|带|装着|装上|套上|with)\s*(?:着\s*)?(?:机身盖|机体盖|机身保护盖|body cap)", re.I)
BATTERY_CARD_EXCLUDED = re.compile(r"(?:不含|不带|不装|无|去掉|取下|without)\s*(?:电池|存储卡|内存卡|battery|memory card)", re.I)
BODY_ONLY_VALUE = "camera body only"
ASSEMBLED_VALUE = "with battery and memory card but without body cap"
DIMS = {"w":"宽", "h":"高", "d":"深"}
MATCH = {
    "dimensions": re.compile(r"机身尺寸|外形尺寸|机身大小|机身三围|长宽高|宽度|深度|高度|宽[、，,及与和]高[、，,及与和]深|多宽|多深|多高"),
    "mass": re.compile(r"重量|多重|多沉|多少(?:克|千克|公斤|g\b|kg\b)",re.I),
    "length": re.compile(r"从前到后|前后(?:方向|尺寸|长度)|机身长度|多长|长度|多少英寸"),
    "rotation_range": re.compile(r"转速|空载转速|低速档|高速档|两档|两挡|\brpm\b|转每分|转/分",re.I),
    "maximum_voltage": re.compile(r"(?:最高|最大)(?:初始|空载)(?:电池)?电压|空载(?:最高|最大)(?:初始)?电压|初始电压(?:最高|最大)"),
}


def number(text):
    raw = text.strip()
    if not re.fullmatch(MEASURE,raw):
        raise ValueError("Invalid source quantity")
    mixed = re.fullmatch(r"(\d+)[- ](\d+)/(\d+)",raw)
    try:
        if mixed:
            whole, top, bottom = map(int,mixed.groups())
            if not 0 <= top < bottom:
                raise ValueError("Invalid source mixed fraction")
            return Fraction(whole) + Fraction(top,bottom)
        return Fraction(raw.replace(",", ""))
    except ZeroDivisionError as exc:
        raise ValueError("Invalid source denominator") from exc


def scalar(text):
    return number(APPROX.sub("",text))


def dimensions(text):
    parts = re.split(r"\s*[x×]\s*",APPROX.sub("",text))
    if len(parts)!=3:
        raise ValueError("Expected three ordered source dimensions")
    return tuple(map(number,parts))


def ranges(text):
    pieces = text.split("/")
    if len(pieces)!=2:
        raise ValueError("Expected two source speed ranges")
    bounds=[]
    for piece in pieces:
        ends = piece.split("-")
        if len(ends)!=2:
            raise ValueError("Invalid source speed range")
        lo,hi=map(number,ends)
        if not 0 <= lo < hi:
            raise ValueError("Invalid source speed bounds")
        bounds.append((lo,hi))
    return tuple(bounds)


def axes(key):
    supported=re.search(r"\(([whd])\s*[×x]\s*([whd])\s*[×x]\s*([whd])\)",key)
    return supported.groups() if supported and len(set(supported.groups()))==3 else ()


def validate(contract, row, page):
    declaration=contract["quantity_claim"]
    if (not isinstance(declaration,dict) or set(declaration)!={"kind","locator"}
            or not isinstance(declaration["kind"],str) or RELATIONS.get(declaration["kind"])!=contract["relation"]):
        raise ValueError("Invalid source quantity kind")
    kind=declaration["kind"]
    locator=declaration["locator"]
    if (not isinstance(locator,dict) or set(locator)!={"form","key","quote","fragment"}
            or any(not isinstance(x,str) or not x.strip() or len(x)>2000 for x in locator.values())
            or locator["form"] not in {"table_row","list_item","sentence"}):
        raise ValueError("Invalid source quantity locator")
    form=locator["form"]
    key,quote,fragment=(norm(locator[i]) for i in ("key","quote","fragment"))
    nodes=page.locations(form,key,quote)
    if not nodes or not page.variant(nodes,form,key,quote,row):
        raise ValueError("Quantity proof must stay inside its registered source item")
    unit=norm(row["unit"])
    value=norm(str(row["value"]))
    if unit not in UNITS[kind] or fragment not in quote:
        raise ValueError("Quantity unit or selected source fragment is invalid")
    conditions=contract["conditions"]
    if kind=="dimensions":
        if conditions or form!="table_row" or not axes(key):
            raise ValueError("Dimensions require published axis order")
        measured=re.fullmatch(r"(?:approx\.?\s*)?(.+?)\s*"+re.escape(unit),fragment)
        if not measured or not quote.startswith(fragment) or dimensions(measured[1])!=dimensions(value):
            raise ValueError("Source dimensions do not match all three registered values")
    elif kind=="mass":
        scope=norm(conditions.get("configuration",""))
        if (set(conditions)!={"configuration"} or scope not in {BODY_ONLY_VALUE,ASSEMBLED_VALUE}
                or form!="table_row" or not re.fullmatch(r"weight|mass|重量|质量",key)
                or fragment not in [v.strip() for v in quote.split(";")] or scope not in fragment):
            raise ValueError("Source mass must bind its own configuration and row")
        measured=re.match(r"^(?:approx\.?\s*)?("+MEASURE+r")\s*"+unit+r"(?![a-z])",fragment)
        if not measured or number(measured[1])!=scalar(value):
            raise ValueError("Source mass differs from registered value")
    elif kind=="length":
        supported=re.fullmatch(r"("+MEASURE+r")\s*[-–]?\s*"+unit+r"(?:\.)?\s+(?:front to back|length|从前到后|长度)",fragment)
        if conditions or not supported or number(supported[1])!=scalar(value):
            raise ValueError("Source length lacks the matching quantity and direction")
    elif kind=="rotation_range":
        supported=re.fullmatch(r"([^a-z]+)\s*rpm",fragment)
        if (conditions or not supported or not re.search(r"speed settings?|rotation speed|转速|速度档",quote)
                or ranges(supported[1])!=ranges(value)):
            raise ValueError("Two source speed ranges do not match")
    else:
        supported=re.search(r"maximum initial battery voltage \(measured without a workload\) is ("+MEASURE+r") volts\b",quote)
        if (conditions!={"operating_condition":"no_workload"} or not supported or fragment!=supported[0]
                or number(supported[1])!=scalar(value)):
            raise ValueError("Source voltage lacks the verified no-load maximum")


class QuantityQuestion:
    def __init__(self,contract,row):
        self.row=row
        declaration=contract["quantity_claim"]
        self.kind=declaration["kind"]
        self.entity=norm(contract["subject"])
        self.order=axes(norm(declaration["locator"]["key"]))
        self.scope=norm(contract["conditions"].get("configuration",""))

    def matches(self,focus,predicate="",previous=None):
        query=focus+predicate
        return bool(MATCH[self.kind].search(query) and not ACTUAL.search(query)
                    and not re.search(r"合计|相加|减去|两台|两件一起|换算成|折合|比较一下|差多少",query))

    def allowed(self,focus,context,record):
        utterances=(*context,focus)
        if any(ACTUAL.search(t) or not DefinedFields.edition_supported(t,record)
               or not CatalogueConstraints.from_request(norm(t)).permits(self.row,None,record) for t in utterances):
            return False
        query="。".join(utterances)
        if self.kind=="mass":
            bare=bool(BODY.search(query))
            assembled=bool(BATTERY.search(query) and MEMORY.search(query))
            added=bool(CAP_ADDED.search(CAP_EXCLUDED.sub("",query)))
            if self.scope==BODY_ONLY_VALUE:
                return bare and not assembled and not added
            return assembled and not bare and not added and not BATTERY_CARD_EXCLUDED.search(query)
        if self.kind=="maximum_voltage":
            return not re.search(r"额定电压|标称电压|负载电压|带载|有负载",query)
        return True

    def decorate(self,answer):
        if self.kind=="dimensions":
            order="、".join(DIMS[c] for c in self.order)
            answer["text"]+=f" 原厂尺寸按{order}排列。"
            answer["facts"]["measurement_axes"]=list(self.order)
        elif self.kind=="mass":
            scope={BODY_ONLY_VALUE:"仅机身",ASSEMBLED_VALUE:"装电池和存储卡，不含机身盖"}[self.scope]
            answer["text"]+=f" 原厂称量口径为{scope}。"
            answer["facts"]["measurement_configuration"]=scope
        elif self.kind=="maximum_voltage":
            answer["text"]+=" 这是原厂注明的空载最高初始电压。"
