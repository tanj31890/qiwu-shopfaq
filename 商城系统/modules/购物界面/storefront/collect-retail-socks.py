"""Append Darn Tough's documented socks to the three existing storefront snapshots.

Run with --feed FILE to reproduce a particular official products.json capture.
Use --verify to compare the installed Darn Tough rows with that capture.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import subprocess

BASE = Path(__file__).resolve().parent
HOST = "darntough.com"
BRAND = "Darn Tough Vermont"
PREFIX = "darntough"
FEED = f"https://{HOST}/products.json?limit=250"
product_record = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]
CATEGORIES = {"Hiking": "徒步袜", "Running": "跑步袜", "Ski & Snowboard": "滑雪袜",
              "Lifestyle": "日常袜", "Work": "工作袜"}
HEIGHTS = {"Over-the-Calf": "膝下高筒", "No Show Tab": "带后提耳隐形", "No Show": "隐形",
           "Quarter": "及踝", "Micro Crew": "短中筒", "Crew": "中筒", "Boot": "靴筒",
           "Shorty": "短筒", "Mid-Calf": "小腿中筒"}
AUDIENCES = {"Men's": "男款", "Women's": "女款", "Kids": "儿童款", "Unisex": "中性款"}
WEIGHTS = {"heavyweight": "厚款", "midweight": "中等厚度", "lightweight": "轻薄款", "ultra-lightweight": "超轻薄款"}
PADDING = {"Cushion": "缓冲款", "Full Cushion": "全缓冲款", "No Cushion": "无缓冲款"}
FEATURES = {"features:padded shin": "胫骨前侧有缓冲衬垫", "features:full cushion toe": "袜头周围有缓冲织层",
            "features:cushioned leg": "袜筒有缓冲织层"}


def describe(item):
    title = " ".join(item["title"].split())
    if item["product_type"] not in {"Sock", "Socks"} or item["vendor"] != BRAND:
        return
    category = next((zh for en, zh in CATEGORIES.items() if title.endswith((en + " Sock", en + " Socks"))), None)
    height = next((en for en in HEIGHTS if re.search(r"\b" + en + r"\b", title, re.I)), None)
    if not category or not height:
        return
    start, _ = re.split(r"\b" + height + r"\b", title, maxsplit=1, flags=re.I)
    audience, _, remainder = start.strip().partition(" ")
    model = remainder if audience in AUDIENCES else start.strip()
    model = model.replace("Limited Edition", "限定款").strip()
    options = {o["name"]: o["values"] for o in item["options"]}
    if set(options) != {"Cushioning", "Color", "Size"} or len(options["Cushioning"]) != 1:
        return
    cushion = PADDING.get(options["Cushioning"][0])
    tags = {t.lower() for t in item["tags"]}
    weight = next((label for key, label in WEIGHTS.items() if "weight:" + key in tags), None)
    if not cushion or not weight:
        return
    style = next((t for t in item["tags"] if re.fullmatch(r"[0-9]{4}", t)), None)
    if not style:
        return
    display = " ".join(s for s in [AUDIENCES.get(audience), model, HEIGHTS[height] + category] if s)
    name = f"{display}（{weight} · {cushion}）"
    facts = {"品牌款号": style, "袜筒高度": HEIGHTS[height], "织物厚度": weight}
    fabric = next((label for tag, label in [("thermolite", "THERMOLITE"), ("coolmax", "COOLMAX"),
                  ("merino wool", "美利奴羊毛")] if "material:" + tag in tags), None)
    summary = f"这款{category}采用{HEIGHTS[height]}设计，按品牌标注属于{weight}。"
    if fabric:
        facts["纤维标示"] = fabric
        summary += f"编织用料含{fabric}。"
    features = [description for tag, description in FEATURES.items() if tag in tags]
    if features:
        summary += "，".join(features) + "。"
    elif cushion == "无缓冲款":
        summary += "这款没有额外的缓冲织层。"
    elif cushion == "全缓冲款":
        summary += "整袜采用全缓冲编织。"
    return category, name, facts, summary


def collect(feed):
    seen, rows = set(), {}
    for item in feed["products"]:
        entry = describe(item)
        if not entry:
            continue
        category, name, facts, summary = entry
        record = product_record(item, PREFIX, BRAND, HOST, category, facts)
        if not record:
            continue
        if name in seen:
            raise ValueError(f"Duplicate Chinese name: {name}")
        seen.add(name)
        # Preserve the source values and offered combinations, including sold-out rows.
        if len(record["variants"]) != len(item["variants"]):
            raise ValueError("Incomplete source variant list")
        for variant, original in zip(record["variants"], item["variants"]):
            attrs = variant["attributes"]
            variant["attributes"] = {"颜色": attrs["颜色"], "尺码": attrs["尺寸"], "缓冲结构": attrs["Cushioning"]}
            if set(variant["attributes"].values()) != {original["option1"], original["option2"], original["option3"]}:
                raise ValueError(f"Variant values changed for {original['id']}")
        rows[record["id"]] = (record, name, summary)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path)
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    raw = args.feed.read_bytes() if args.feed else subprocess.check_output(
        ["curl.exe", "-fsSL", "--max-time", "45", FEED])
    records = collect(json.loads(raw))
    paths = [args.output_dir / f for f in ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")]
    products, names, summaries = [json.loads(p.read_bytes()) for p in paths]
    installed = {p["id"]: p for p in products if p["brand"] == BRAND}
    if args.verify:
        if records.keys() != installed.keys():
            raise ValueError("Installed Darn Tough product IDs differ from the feed selection")
        for key, expected in records.items():
            if (installed[key], names[key], summaries[key]) != expected:
                raise ValueError(f"Snapshot mismatch for {key}")
    else:
        for key, (record, name, summary) in records.items():
            if key not in installed:
                products.append(record)
                names[key], summaries[key] = name, summary
        for path, data in zip(paths, (products, names, summaries)):
            line_ending = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=line_ending) as output:
                output.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print("Selection:", len(records), "products,", sum(len(r["variants"]) for r, _, _ in records.values()), "variants")
    print(Counter(r["category"] for r, _, _ in records.values()))


if __name__ == "__main__":
    main()

