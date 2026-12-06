"""Fresh public fixture cases for guided combinations in the simulated shop."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib
import json
from pathlib import Path
import sys


def doc(identifier, product, condition, source, fields, status="active"):
    return {
        "id": identifier, "product": product, "condition": condition,
        "source": source, "title": f"{product} {source} {identifier}",
        "status": status,
        "fields": {field: {"value": value, "unit": unit}
                   for field, (value, unit) in fields.items()},
    }


def selector(product, condition, field, source=None):
    result = {"product": product, "condition": condition, "field": field}
    if source is not None:
        result["source"] = source
    return result


def group(product, condition, field, *sources):
    return [selector(product, condition, field, source) for source in sources or (None,)]


def job(key, op, *inputs, **options):
    return {"key": key, "op": op, "inputs": list(inputs), **options}


def expected(key, status, value, *citations):
    return {"key": key, "status": status, "value": value, "citations": sorted(citations)}


def case(name, catalogue, pairs):
    return {"name": name, "catalogue": catalogue,
            "jobs": [request for request, _ in pairs],
            "expected": [result for _, result in pairs]}


def fixture_cases():
    rail = "瓴釉 R57"
    couch = "浦幕 G13"
    gap = group(rail, "落地", "间隙", "测量表", "修订页")
    clearance = group(couch, "落地", "净空")
    rail_docs = [
        doc("rail-a", rail, "落地", "测量表", {"间隙": (37, "cm"), "槽号": ("L11", "code")}),
        doc("rail-b", rail, "落地", "修订页", {"间隙": (370, "mm")}),
        doc("rail-old", rail, "落地", "修订页", {"间隙": (38, "cm")}, "superseded"),
        doc("rail-hung", rail, "挂装", "测量表", {"间隙": (410, "mm")}),
        doc("couch-a", couch, "落地", "装配图", {"净空": (40, "cm"), "槽号": ("L11", "code")}),
    ]
    rail_other = doc("rail-c", rail, "落地", "修订页", {"间隙": (36, "cm")})
    pairs = [
        (job("间隙", "consensus", gap), expected("间隙", "answered", 370, "rail-a", "rail-b")),
        (job("余量", "difference", clearance, gap),
         expected("余量", "answered", 30, "rail-a", "rail-b", "couch-a")),
        (job("装配", "match", clearance, gap, group(rail, "落地", "槽号"),
             group(couch, "落地", "槽号"), minimum=[0]),
         expected("装配", "answered", True, "rail-a", "rail-b", "couch-a")),
        (job("上限", "at_most", gap, limit=369),
         expected("上限", "answered", False, "rail-a", "rail-b")),
        (job("边界", "at_most", gap, limit=370),
         expected("边界", "answered", True, "rail-a", "rail-b")),
        (job("挂装", "read", group(rail, "挂装", "间隙")),
         expected("挂装", "answered", 410, "rail-hung")),
        (job("折叠", "read", group(rail, "折叠", "间隙")),
         expected("折叠", "missing", None)),
    ]
    yield case("跨来源单位一致与同轮独立工况", rail_docs, pairs)
    yield case("新增现行修订造成冲突且独立项保留", [*rail_docs, rail_other], [
        (request, expected(request["key"], "conflict", None, "rail-a", "rail-b", "rail-c")
         if request["key"] in {"间隙", "余量", "装配", "上限", "边界"} else result)
        for request, result in pairs
    ])

    tile = "田箧 Z48"
    tray = "觅堇 P24"
    pack_docs = [
        doc("tile-p", tile, "原包装", "包装签", {"片每袋": (6, "count"), "袋每盒": (4, "count"),
                                                     "定位码": ("P.60", "code")}),
        doc("tile-old", tile, "原包装", "旧包装签", {"片每袋": (9, "count")}, "withdrawn"),
        doc("tile-r", tile, "补充袋", "包装签", {"片每袋": (7, "count")}),
        doc("tray-p", tray, "标准", "配装说明", {"片每盘": (5, "count"), "所需码": ("P.60", "code")}),
        doc("tray-alt", tray, "宽版", "配装说明", {"片每盘": (5, "count"), "所需码": ("P.61", "code")}),
    ]
    per_bag = group(tile, "原包装", "片每袋")
    per_box = group(tile, "原包装", "袋每盒")
    part_code = group(tile, "原包装", "定位码")
    pieces = job("总片数", "multiply", per_bag, per_box, quantity=3)
    mounts = job("整盘", "capacity", per_bag, group(tray, "标准", "片每盘"),
                 part_code, group(tray, "标准", "所需码"), quantity=4)
    wrong = job("宽版整盘", "capacity", per_bag, group(tray, "宽版", "片每盘"),
                part_code, group(tray, "宽版", "所需码"), quantity=4)
    exact = job("宽版配装", "match", part_code, group(tray, "宽版", "所需码"))
    yield case("多层包装与接口限制", pack_docs, [
        (pieces, expected("总片数", "answered", 72, "tile-p")),
        (mounts, expected("整盘", "answered", 4, "tile-p", "tray-p")),
        (wrong, expected("宽版整盘", "answered", 0, "tile-p", "tray-alt")),
        (exact, expected("宽版配装", "answered", False, "tile-p", "tray-alt")),
        (job("补充袋片数", "read", group(tile, "补充袋", "片每袋")),
         expected("补充袋片数", "answered", 7, "tile-r")),
    ])
    yield case("退役包装记录不能替代现行来源", pack_docs, [
        (job("旧签片数", "read", group(tile, "原包装", "片每袋", "旧包装签")),
         expected("旧签片数", "missing", None)),
        (job("待补第二份来源", "consensus", group(tile, "原包装", "片每袋", "包装签", "旧包装签")),
         expected("待补第二份来源", "missing", None, "tile-p")),
        (job("补充袋每盒", "multiply", group(tile, "补充袋", "片每袋"),
             group(tile, "补充袋", "袋每盒"), quantity=3),
         expected("补充袋每盒", "missing", None, "tile-r")),
        (pieces, expected("总片数", "answered", 72, "tile-p")),
    ])

    panel = "澹枳 S16"
    insert = "筘珀 Q39"
    old_panel = doc("panel-old", panel, "展平", "蓝图", {"外宽": (1, "m")}, "superseded")
    panel_a = doc("panel-a", panel, "展平", "蓝图",
                  {"外宽": (90, "cm"), "槽深": (20, "mm"), "接口": ("F04", "code")})
    panel_b = doc("panel-b", panel, "展平", "计量单", {"外宽": (900, "mm")})
    insert_a = doc("insert-a", insert, "展平", "规格",
                   {"内宽": (1, "m"), "插深": (2, "cm"), "接口": ("F04", "code")})
    width = group(panel, "展平", "外宽")
    inner = group(insert, "展平", "内宽")
    interface_pair = (group(panel, "展平", "接口"), group(insert, "展平", "接口"))
    depth_pair = (group(panel, "展平", "槽深"), group(insert, "展平", "插深"))
    strict = job("三轴等值", "match", inner, width, *interface_pair, *depth_pair)
    mixed = job("三轴配装", "match", inner, width, *interface_pair, *depth_pair, minimum=[0, 2])
    reverse = job("负余量", "difference", width, inner)
    yield case("三轴独立约束与有符号差值", [old_panel, panel_a, panel_b, insert_a], [
        (strict, expected("三轴等值", "answered", False, "panel-a", "panel-b", "insert-a")),
        (mixed, expected("三轴配装", "answered", True, "panel-a", "panel-b", "insert-a")),
        (reverse, expected("负余量", "answered", -100, "panel-a", "panel-b", "insert-a")),
        (job("指定计量单", "read", group(panel, "展平", "外宽", "计量单")),
         expected("指定计量单", "answered", 900, "panel-b")),
    ])
    panel_c = doc("panel-c", panel, "展平", "校核表", {"外宽": (91, "cm")})
    yield case("冲突优先于另一项缺证", [old_panel, panel_a, panel_b, panel_c, insert_a], [
        (job("冲突兼缺证", "difference", width, group(insert, "收拢", "内宽")),
         expected("冲突兼缺证", "conflict", None, "panel-a", "panel-b", "panel-c")),
        (job("指定蓝图", "read", group(panel, "展平", "外宽", "蓝图")),
         expected("指定蓝图", "answered", 900, "panel-a")),
        (job("资料内无此项", "read", group(panel, "展平", "槽深", "计量单")),
         expected("资料内无此项", "missing", None)),
        (job("接口", "match", *interface_pair),
         expected("接口", "answered", True, "panel-a", "insert-a")),
    ])


CASES = list(fixture_cases())


def run(execute):
    summary = Counter()
    failures = []
    for item in CASES:
        actual = execute(item["catalogue"], item["jobs"])
        wanted = item["expected"]
        summary["scenarios"] += 1
        summary["claims"] += len(wanted)
        if isinstance(actual, list) and len(actual) == len(wanted):
            differences = [{"expected": exp, "actual": got}
                           for exp, got in zip(wanted, actual)
                           if (exp != got or type(exp["value"]) is not type(got["value"]))]
            summary["passed_claims"] += len(wanted) - len(differences)
        else:
            differences = [{"expected": wanted, "actual": actual}]
        if differences:
            failures.append({"name": item["name"], "differences": differences})
        else:
            summary["passed_scenarios"] += 1
    return {**summary, "failures": failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-dir", type=Path)
    parser.add_argument("--module", default="guided_compare")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    if args.export:
        args.export.write_text(json.dumps(CASES, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.engine_dir:
        sys.path.insert(0, str(args.engine_dir.resolve()))
        report = run(importlib.import_module(args.module).execute)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return bool(report["failures"])
    return False


if __name__ == "__main__":
    raise SystemExit(main())

