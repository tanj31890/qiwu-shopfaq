"""Prove exact published battery/charger claims from original PDF table cells."""

from hashlib import sha256
from io import BytesIO
import re

from catalogue_defined_field import DefinedFields
from catalogue_reading import CatalogueConstraints
from catalogue_source_claims import norm, squash


KINDS = {"charge_time": "compatibility_and_time", "incompatible": "compatibility"}
LOCATOR = set("page title header_row row column cell legend".split())
MODEL = re.compile(r"[a-z0-9][a-z0-9._-]{1,45}$", re.I)
MODIFIED = re.compile(r"实际|实测|手头.*测|这次充|实物|改装|代用|第三方|二手|换芯|欧版|英版|不是原厂|不按原厂|假设|假如|卖家|批次|货不对板")


def compact_cell(text):
    return re.sub(r"\s+", "", norm(text or ""))


def inside(box, char):
    return box[0] <= char["x0"] < box[2] and box[1] <= char["top"] < box[3]


def heading_text(page, row, bbox):
    text = compact_cell(row)
    if not text or bbox is None:
        return text
    glyphs = [char for char in page.chars if inside(bbox, char) and char["text"].strip()]
    axes = {char.get("upright", True) for char in glyphs}
    if axes == {False}:
        # pdfplumber's vertical header traversal orders bottom-to-top cells
        # in reverse. Read their visual order independently of cell text.
        if len({round(char["x0"], 1) for char in glyphs}) != 1:
            return ""
        return compact_cell("".join(c["text"] for c in sorted(glyphs, key=lambda c: -c["top"])))
    return text if len(axes) <= 1 else ""


class ManualArchive:
    def __init__(self, path, digest):
        self.data = path.read_bytes()
        if not self.data.startswith(b"%PDF-") or sha256(self.data).hexdigest() != digest:
            raise ValueError("Invalid manual archive bytes")
        self.pages = {}

    def tables(self, number):
        if number not in self.pages:
            try:
                import pdfplumber
            except ImportError as exc:
                raise ValueError("Manual cells require the optional pdfplumber dependency") from exc
            with pdfplumber.open(BytesIO(self.data)) as pdf:
                if number > len(pdf.pages):
                    raise ValueError("Manual cell page is outside the PDF")
                page = pdf.pages[number - 1]
                tables = sorted(page.find_tables(), key=lambda table: (table.bbox[1], table.bbox[0]))
                documents = []
                for index, table in enumerate(tables):
                    left, start, right, end = table.bbox
                    overlaps = lambda other: other.bbox[0] < right and left < other.bbox[2]
                    top = max((prior.bbox[3] for prior in tables[:index] if prior.bbox[3] < start and overlaps(prior)), default=0)
                    bottom = min((later.bbox[1] for later in tables[index + 1:] if later.bbox[1] > end and overlaps(later)),
                                 default=page.height)
                    heading = norm(page.crop((left, top, right, start)).extract_text() or "")
                    notes = norm(page.crop((left, end, right, bottom)).extract_text() or "")
                    rows = table.extract()
                    headers = [[heading_text(page, cell, box) for cell, box in zip(row, shape.cells, strict=True)]
                               for row, shape in zip(rows[:4], table.rows[:4], strict=True)]
                    documents.append((heading, rows, headers, notes))
                self.pages[number] = documents
        return self.pages[number]

    def resolve(self, locator):
        title = norm(locator["title"])
        row_key = compact_cell(locator["row"])
        column_key = compact_cell(locator["column"])
        header_at = locator["header_row"] - 1
        matches = []
        for heading, rows, headers, notes in self.tables(locator["page"]):
            if heading.count(title) != 1 or len(headers) <= header_at:
                continue
            found_rows = [r for r in rows[header_at + 1:] if r and compact_cell(r[0]) == row_key]
            found_columns = [i for i, name in enumerate(headers[header_at]) if name == column_key]
            if len(found_rows) != 1 or len(found_columns) != 1:
                continue
            col, = found_columns
            group = next((item for item in reversed(rows[0][:col + 1]) if item), "")
            matches.append((compact_cell(found_rows[0][col]), norm(group), notes))
        if len(matches) != 1:
            raise ValueError("Manual cell has an ambiguous table, row or column")
        return matches[0]


def validate(contract, row, record, archive):
    manual = contract["manual_cell"]
    if (not isinstance(manual, dict) or set(manual) != {"kind", "locator"}
            or not isinstance(manual["kind"], str) or KINDS.get(manual["kind"]) != contract["relation"]
            or record.issuer != "manufacturer" or record.publication != "manual"):
        raise ValueError("Invalid manufacturer manual claim")
    loc = manual["locator"]
    if (not isinstance(loc, dict) or set(loc) != LOCATOR
            or type(loc["page"]) is not int or loc["page"] < 1
            or type(loc["header_row"]) is not int or not 2 <= loc["header_row"] <= 4
            or any(not isinstance(loc[key], str) or not loc[key].strip() or len(loc[key]) > 400
                   for key in LOCATOR - {"page", "header_row"})
            or not all(MODEL.fullmatch(loc[key]) for key in ("row", "column"))):
        raise ValueError("Invalid manual cell locator")
    axes = contract["conditions"]
    if (set(axes) != {"battery_model", "charger_model", "mains_group"}
            or norm(axes["battery_model"]) != norm(loc["row"])
            or norm(axes["charger_model"]) != norm(loc["column"])
            or norm(loc["row"]) not in norm(row["product_name"]).split()
            or norm(loc["row"]) not in norm(row["source_section"]).split()
            or norm(loc["column"]) not in norm(row["source_section"]).split()):
        raise ValueError("Manual cell disagrees with registered product, charger or conditions")
    cell, group, notes = archive.resolve(loc)
    legend = norm(loc["legend"])
    if (not cell or cell != compact_cell(loc["cell"]) or not re.fullmatch(r"[1-9]\d{0,3} volts", group)
            or group != norm(axes["mains_group"]) or legend not in notes):
        raise ValueError("Manual cell value, group or legend disagrees with the original table")
    if manual["kind"] == "incompatible":
        if (cell != "x" or not re.search(r"\bnot compatible\b|\bincompatible\b|不兼容", legend)
                or norm(row["value"]) != "not compatible with " + norm(loc["column"]) or row["unit"]):
            raise ValueError("Manual cell does not prove explicit incompatibility")
    elif (not re.fullmatch(r"[0-9]+", cell)
            or not re.search(r"charge times? (?:are |is )?approximate", legend)
            or norm(row["value"]) != "compatible; approximately " + cell or norm(row["unit"]) != "minutes"):
        raise ValueError("Manual cell does not prove approximate charge time in minutes")


_BATTERY = r"(?:@b|这块电池|这颗电池|这只电池|这电池|该电池|电池|电池包|它)"
_CHARGER = r"@c(?:充电器|充电座)?"
_MODEL_PREFIX = r"(?:(?:原厂|官方|厂家|手册|说明书|资料|原档|表格|查表|充电表|按|显示|参考|中|的|看|确认|请问|请|那么|另外|再问|分别|我问|我想问|是否|也|现在))*"
_CAN = r"(?:能不能|可不可以|能否|可否|是否|可以|可|能)"
_TIME = r"(?:要|需|需要|约|大约|大概|预计|标示|标称|花|用|耗时|需要约)*?(?:多久|多长时间|多少分钟|几分钟|多长|哪种时长|多久时间)"
_TAIL = r"(?:吗|呢|么|呀|对吗)?"
_MAINS = re.compile(r"输入|市电|插座|供电|交流|电网|\bmains\b", re.I)
_VOLTS = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:v(?![a-z])|伏|volts?)", re.I)
_RELATIONS = re.compile(_MODEL_PREFIX + "(?:" + "|".join((
    _CHARGER + _CAN + r"(?:给|为|对)?" + _BATTERY + r"充电",
    _CHARGER + r"(?:给|为)" + _BATTERY + r"充电(?:可以|行|行不行|可不可以|能不能)?",
    _CHARGER + r"(?:和|与|对)?" + _BATTERY + r"(?:是否)?(?:兼容|适配)",
    _CHARGER + r"(?:是否)?(?:兼容|适配|能用|可用|可以用)" + rf"(?:{_BATTERY})?",
    _BATTERY + _CAN + r"(?:用|配|搭配|接)" + _CHARGER + r"(?:给自己)?(?:充电)?",
    _BATTERY + r"(?:和|与|对|用)?" + _CHARGER + r"(?:是否)?(?:兼容|适配|可以用|能用|能充电)",
    r"(?:用|使用|配|搭配)?" + _CHARGER + rf"(?:(?:给|为){_BATTERY})?(?:充电)?" + _TIME,
    _BATTERY + r"(?:用|使用|配|搭配)" + _CHARGER + r"(?:充电)?" + _TIME,
)) + ")" + _TAIL)


class ManualQuestion:
    def __init__(self, contract, row):
        locator = contract["manual_cell"]["locator"]
        self.kind = contract["manual_cell"]["kind"]
        self.entity = norm(locator["column"])
        self.row = row
        self.battery = squash(locator["row"])
        self.column = squash(locator["column"])
        self.locator = locator
        self.group = contract["conditions"]["mains_group"]

    def matches(self, focus, predicate="", previous=None):
        if MODIFIED.search(focus+predicate) or "@" in focus+predicate:
            return False
        text = squash(squash(focus) + re.sub(r"^(?:分别|各自|各)", "", squash(predicate)))
        for marker, code in (("@b", self.battery), ("@c", self.column)):
            text = re.sub(r"(?<![a-z0-9._-])"+re.escape(code)+r"(?![a-z0-9._-])", marker, text)
        return text.count("@c") == 1 and bool(_RELATIONS.fullmatch(text))

    def allowed(self, focus, context, record):
        group = float(self.group.split()[0])
        for text in (*context, focus):
            if (MODIFIED.search(text) or not DefinedFields.edition_supported(text, record)
                    or not CatalogueConstraints.from_request(norm(text)).permits(self.row, None, record)):
                return False
            for marker in _MAINS.finditer(text):
                nearby = text[max(0, marker.start()-10):marker.end()+10]
                if any(float(v) != group for v in _VOLTS.findall(nearby)):
                    return False
        return True

    def decorate(self, answer):
        label = {"charge_time": "原厂表内时间为约值，实际充电耗时可变化。",
                 "incompatible": "原厂表明确标注该型号组合不兼容。"}[self.kind]
        answer["text"] += f" 依据手册第 {self.locator['page']} 页的 {self.group} 充电器组。{label}"
        answer["facts"]["manual_source_scope"] = {"page": self.locator["page"], "row": self.locator["row"],
                                                   "column": self.locator["column"], "mains_group": self.group}
