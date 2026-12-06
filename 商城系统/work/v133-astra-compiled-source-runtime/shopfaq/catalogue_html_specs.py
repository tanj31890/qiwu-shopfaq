"""Validate structured manufacturer page rows before using their values in replies."""

import re

from catalogue_defined_field import DefinedFields
from catalogue_quantity_claims import number, ranges
from catalogue_reading import CatalogueConstraints
from catalogue_source_claims import norm


MEASUREMENTS = {
    "torque": ("maximum torque (in.lbs.)", "in.lbs.", r"扭矩|力矩"),
    "speed_range": ("no load speed (var. 2 spd)", "rpm", r"转速|\brpm\b|转每分钟|转/分"),
    "impact_rate_range": ("blows per minute (2 speed)", "bpm", r"冲击频率|冲击次数|每分钟冲击|锤击频率|锤击次数|\bbpm\b"),
    "chuck_size": ("chuck size", "in.", r"夹头(?:尺寸|口径|规格)?|夹持口径"),
    "overall_length": ("overall length", "in.", r"整机长|全长|总长|机身长|本体长|多长"),
    "weight": ("net weight (with battery)", "lbs.", r"有多重|多重|多沉|重量|净重|重多少|几磅"),
    "shipping_weight": ("shipping weight", "lbs.", r"有多重|多重|多沉|重量|重多少|几磅"),
    "upc": ("upc code", "", r"\bupc\b|商品条码"),
}
PACKAGE_AXES = ("packaged depth (in)", "packaged height (in)", "packaged width (in)")
RELATIONS = {"material_capacity": "material_capacity", "torque": "torque", "speed_range": "speed_range",
             "impact_rate_range": "impact_rate_range", "chuck_size": "chuck_size", "overall_length": "length",
             "weight": "weight", "shipping_weight": "weight", "packaging_dimensions": "dimensions",
             "upc": "product_number", "incompatibility": "explicit_exclusion", "supplied_item_count": "count",
             "supplied_item_model": "included_model", "supplied_item": "inclusion"}
MATERIALS = {"wood": r"木材|木料|木头|木板|木孔|wood",
             "steel": r"钢材|钢板|钢料|钢孔|steel",
             "masonry": r"砖墙|砖石|砌体|砖块|砖孔|masonry"}
OTHER_MATERIAL = re.compile(r"铝|铜|铁皮|不锈钢|钢筋|合金|混凝土|石材|玻璃|塑料|陶瓷|瓷砖|"
                            r"\b(?:aluminium|aluminum|copper|stainless|concrete|plastic|glass|ceramic)\b")
MATERIAL_REVISION = re.compile(r"不(?:是|钻|打|问)|别(?:钻|打|问)|改(?:成|问|钻|打|用)|换(?:成|问|钻|打|用)")
COMPONENTS = {"battery": r"电池|电瓶|battery", "charger": r"充电器|充电座|charger",
              "side handle": r"侧(?:面|边)?(?:辅助)?(?:把手|手柄|柄)|辅(?:助|柄)|side handle",
              "tool bag": r"工具包|收纳包|收纳物|tool bag", "drill": r"电钻|钻机|主机|本体|drill"}
ITEM_OPERATORS = {"count": r"几(?:个|块|件|台|只|支|把)|数量|多少(?:个|块|件|台|只|支|把)",
                  "identifier": r"型号|编号|料号|货号|哪款|代码",
                  "inclusion": r"包含|包括|附带|随附|随箱|配有|有没有|带不带|含不含|带吗|有吗|送不送|给不给|列了什么"}
IDENTIFIER_FOLLOWUP = re.compile(r"(?:(?:它|该配件|这个|这种)(?:的)?)?(?:原厂)?"
                                 r"(?:型号|料号|编号|货号)(?:是(?:什么|哪款)|呢|多少)")
SHIPPING = re.compile(r"运(?:输|送)|出货|发货|装箱|连箱|配送|托运|shipping")
PACKAGE = re.compile(r"包装|外箱|纸箱|整箱|装箱|快递箱|箱子|package")
ATTACHED = re.compile(r"(?:装|带|含|加|连|配)(?:着|上|入|有|了)?(?:一块|一颗|一节)?电池|电池一起|with battery")
NO_BATTERY = re.compile(r"裸机|单机净重|(?:没|不带|不含|去掉|拔下|拆下|不装|取下)电池|without battery")
UNSUPPORTED = re.compile(r"实测|现场|改装|换算|折合|合计|加起来|差多少|第[三四]档|第三方|经销商|店铺|批次|分开来卖|"
                         r"已(?:经)?发|订单|发来的|收到|寄了|实寄|买到的|盒里少|自己的|二手|替代")
AFTERMARKET = re.compile(r"另配|另购|加购|替换|外配|自配|非标|经销商另送")
LOAD = re.compile(r"带载|有负载|负载下|加负载|运行时测|实钻|实际")
ITEM_ROW = re.compile(r"\((?P<count>[1-9]\d*)\) (?P<name>.+?)(?: \((?P<id>[a-z0-9]+(?:-[a-z0-9]+)*)\))?")
EXCLUSION = re.compile(r"includes:\s*tool only \((?P<items>[a-z ]+) not included\)")


def css(node):
    return set(node.attrs.get("class", "").split())


def sections(page, name):
    return [node for node in page.nodes if name in css(node)]


def spec_values(page):
    fields = {}
    for node in sections(page, "detail-specs"):
        for item in node.children:
            if item.tag != "li" or len(item.children) != 2:
                continue
            key, value = item.children
            if "spec-name" in css(key) and "spec-value" in css(value):
                fields.setdefault(key.text.removesuffix(":").strip(), set()).add(value.text)
    return fields


def published_quantity(value, unit):
    accepted = {'in.': r'"|in\.', 'in.lbs.': r'in\.lbs\.', 'lbs.': r'lbs\.',
                'rpm': 'rpm', 'bpm': 'bpm'}
    if unit not in accepted:
        raise ValueError("Unsupported HTML unit")
    found = re.fullmatch(r"(.+?)\s*(?:" + accepted[unit] + ")", value)
    if not found:
        raise ValueError("HTML quantity lacks a published unit")
    if unit in {"rpm", "bpm"}:
        return ranges(found[1].replace(" ", ""))
    return number(found[1])


def exact_row(fields, key):
    matches = fields.get(key, set())
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous HTML specification row")
    return next(iter(matches))


def validate(contract, row, page):
    spec = contract["html_spec"]
    field, unit, value = row["field"], norm(row["unit"]), norm(row["value"])
    if not isinstance(spec, dict) or set(spec) != {"key", "quote"} or any(
        not isinstance(v, str) or not v.strip() or len(v) > 240 for v in spec.values()
    ):
        raise ValueError("Malformed HTML specification proof")
    key, quote = (norm(spec[k]) for k in ("key", "quote"))
    if len(page.product_names) != 1 or row["product_name"] not in page.product_names:
        raise ValueError("HTML proof needs one resolved product identity per archive")
    product_code = norm(row["product_name"]).split()[-1]
    if not re.fullmatch(r"(?=.*\d)[a-z0-9-]+", product_code) or not any(
        re.search(r"(?<![a-z0-9])" + re.escape(product_code) + r"(?![a-z0-9])", node.text)
        for node in page.nodes if node.tag == "title"):
        raise ValueError("HTML publication does not identify the registered product code")
    if RELATIONS.get(field) != contract["relation"]:
        raise ValueError("HTML specification relation differs from the source field")
    if field in MEASUREMENTS or field in {"material_capacity", "packaging_dimensions"}:
        fields = spec_values(page)
        if field == "packaging_dimensions":
            entries = [exact_row(fields, axis) for axis in PACKAGE_AXES]
            actual = tuple(published_quantity(v, unit) for v in entries)
            expected = tuple(map(number, re.split(r"\s*[x×]\s*", value)))
            if (key != "packaged dimensions" or quote != " / ".join(entries)
                    or actual != expected or unit != "in." or contract["conditions"]):
                raise ValueError("HTML package dimensions differ from their ordered source rows")
        elif field == "material_capacity":
            subject = re.fullmatch(r"capacity \((wood|steel|masonry)\)", key)
            if (not subject or contract["conditions"] != {"material": subject[1]} or unit != "in."
                    or exact_row(fields, key) != quote or published_quantity(quote, unit) != number(value)):
                raise ValueError("HTML drilling capacity is not bound to its material and value")
        else:
            wanted, expected_unit, _ = MEASUREMENTS[field]
            conditions = {"configuration": "with_battery"} if field == "weight" else {}
            if key != wanted or unit != expected_unit or exact_row(fields, key) != quote or contract["conditions"] != conditions:
                raise ValueError("HTML specification field or configuration mismatch")
            expected = (ranges(value.replace(" ", "")) if field in {"speed_range", "impact_rate_range"}
                        else value if field == "upc" else number(value))
            actual = quote if field == "upc" else published_quantity(quote, unit)
            if actual != expected:
                raise ValueError("HTML specification value mismatch")
        return
    role = contract["subject"]
    if role not in COMPONENTS:
        raise ValueError("HTML packing proof needs a named item role")
    conditions = {"kit": product_code} if field in {"supplied_item_count", "supplied_item_model"} else {}
    if {axis: norm(value) for axis, value in contract["conditions"].items()} != conditions:
        raise ValueError("HTML list entry is registered to a different package")
    if field == "incompatibility":
        matches = [node.text for node in page.nodes if node.tag == "li" and node.children
                   and "feature-header" in css(node.children[0]) and node.children[0].text == "includes"]
        sentence = EXCLUSION.fullmatch(quote)
        if (key != "includes" or quote not in matches or not sentence or role not in sentence["items"].split(" and ")
                or not re.fullmatch(re.escape(role) + r" not included(?:; " + re.escape(role) + r" sold separately)?", value)):
            raise ValueError("HTML packing exclusion does not identify the named operand")
        if ";" in value and not any(node.tag == "li" and node.text.endswith(f"({role} sold separately)")
                                    for node in page.nodes):
            raise ValueError("HTML package has no separate-sale statement for this item")
        return
    nodes = {item.text for owner in sections(page, "detail-includes") for item in owner.children if item.tag == "li"}
    item = ITEM_ROW.fullmatch(quote)
    if key != "includes" or quote not in nodes or not item or not re.search(r"\b" + re.escape(role) + r"\b", item["name"]):
        raise ValueError("HTML packing proof lacks one exact named list entry")
    actual = {"supplied_item_count": item["count"], "supplied_item_model": item["id"],
              "supplied_item": quote[quote.index(") ") + 2:]}.get(field)
    if actual != value or (field == "supplied_item_count" and unit not in {"piece", "pieces"}):
        raise ValueError("HTML packing quantity or identity differs from its list entry")


class HtmlSpecQuestion:
    def __init__(self, contract, row):
        self.row = row
        self.field = row["field"]
        self.role = contract["subject"]
        self.material = contract["conditions"].get("material")
        self.entity = self.role if self.role in COMPONENTS else self.field

    def matches(self, focus, predicate="", previous=None):
        text = norm(focus + predicate)
        field = self.field
        if UNSUPPORTED.search(text):
            return False
        if field in MEASUREMENTS:
            return bool(re.search(MEASUREMENTS[field][2], text) and (
                field != "shipping_weight" or SHIPPING.search(text) or PACKAGE.search(text)))
        if field == "material_capacity":
            return (bool(re.search(r"钻(?:头|孔|多大|多粗|得动|透)|孔径|打孔|容量|直径", text))
                    and not (OTHER_MATERIAL.search(text) or MATERIAL_REVISION.search(text))
                    and {m for m, rx in MATERIALS.items() if re.search(rx, text)} == {self.material})
        if field == "packaging_dimensions":
            return bool(PACKAGE.search(text) and re.search(r"尺寸|长宽高|三围|多大|宽、高、深|深、高、宽", text))
        roles = {r for r, rx in COMPONENTS.items() if re.search(rx, text)}
        if roles != {self.role}:
            return False
        if (field == "supplied_item" and re.search(ITEM_OPERATORS["identifier"], text)
                and not re.search(ITEM_OPERATORS["count"], text)
                and re.search(r"\([a-z0-9]+(?:-[a-z0-9]+)*\)$", norm(self.row["value"]))):
            return True
        operation = {"supplied_item_count": "count", "supplied_item_model": "identifier"}.get(field, "inclusion")
        if operation == "inclusion" and any(re.search(ITEM_OPERATORS[o], text) for o in ("count", "identifier")):
            return False
        return bool(re.search(ITEM_OPERATORS[operation], text))

    def continues(self, focus, predicate, previous):
        if not isinstance(previous, HtmlSpecQuestion) or predicate:
            return False
        query = norm(focus)
        if self.field == previous.field == "material_capacity":
            return bool(re.fullmatch(r"(?:" + MATERIALS[self.material] + r")(?:的话)?(?:呢|又是多少)", query)
                        and not OTHER_MATERIAL.search(query))
        return (self.field == "supplied_item_model" and previous.field == "supplied_item_count"
                and self.role == previous.role and bool(IDENTIFIER_FOLLOWUP.fullmatch(query)))

    def allowed(self, focus, context, record):
        query = norm(focus)
        if (any(UNSUPPORTED.search(t) or not DefinedFields.edition_supported(t, record)
                or not CatalogueConstraints.from_request(norm(t)).permits(self.row, None, record)
                for t in (*context, focus))):
            return False
        if self.role in COMPONENTS and AFTERMARKET.search(query):
            return False
        if self.field == "weight":
            return bool(ATTACHED.search(query) and not (NO_BATTERY.search(query) or SHIPPING.search(query)
                        or PACKAGE.search(query) or re.search(r"电池(?:本身|单独|自己的)", query)))
        if self.field == "shipping_weight":
            return not ATTACHED.search(query)
        if self.field in {"speed_range", "impact_rate_range", "torque"}:
            return not LOAD.search(query) and (self.field != "torque" or not re.search(r"最小|额定|起步|基准|实用", query))
        return True

    def decorate(self, answer):
        if self.field == "packaging_dimensions":
            answer["text"] += " 原厂包装尺寸按深、高、宽排列。"
            answer["facts"]["measurement_axes"] = ["d", "h", "w"]
        elif self.field == "weight":
            answer["text"] += " 这是原厂标注的含电池净重。"
        elif self.field == "shipping_weight":
            answer["text"] += " 这是原厂标注的运输重量。"
        elif self.field == "speed_range":
            answer["text"] += " 这是原厂标注的两档空载转速。"
