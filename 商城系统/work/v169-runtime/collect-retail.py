
"""Build a minimal, attributable snapshot from public product feeds."""

import argparse
from html import unescape
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit


SOURCES = (
    ("primary", "Primary", "www.primary.com", "服饰", 30),
    ("allbirds", "Allbirds", "www.allbirds.com", "鞋包", 30),
    ("partake", "Partake Foods", "www.partakefoods.com", "食品", 22),
    ("stashtea", "Stash Tea", "www.stashtea.com", "饮品", 30),
    ("super7", "Super7", "www.super7.com", "玩具", 30),
    ("yamazaki", "Yamazaki Home", "theyamazakihome.com", "家居收纳", 30),
    ("ourplace", "Our Place", "fromourplace.com", "厨具", 30),
)
OPTION_NAMES = {"color": "颜色", "colour": "颜色", "size": "尺码", "flavor": "口味",
                "flavour": "口味", "style": "款式", "material": "材质",
                "pack": "包装规格", "format": "包装形式", "quantity": "套装数量", "title": "款式"}


def image_url(value):
    if not value or not isinstance(value, str):
        return None
    parsed = urlsplit(value)
    if parsed.scheme == "https" and parsed.netloc == "cdn.shopify.com" and parsed.path.startswith("/s/files/"):
        return value
    return None


def product_facts(product):
    text = unescape(re.sub(r"<[^>]+>", " ", product.get("body_html") or ""))
    materials = {"cotton": "棉", "polyester": "聚酯纤维", "elastane": "氨纶",
                 "spandex": "氨纶", "wool": "羊毛", "nylon": "尼龙", "linen": "亚麻"}
    composition = [
        number + "% " + materials[material.casefold()]
        for number, material in re.findall(r"\b(\d{1,3})\s*%\s*(?:organic\s+|recycled\s+)?(cotton|polyester|elastane|spandex|wool|nylon|linen)\b",
                                           text, re.IGNORECASE) if 0 < int(number) <= 100
    ]
    facts = {}
    if composition:
        first = list(dict.fromkeys(composition))
        if sum(int(piece.split("%")[0]) for piece in first) == 100:
            facts["品牌页标示成分"] = "，".join(first)
    wash = re.search(r"\bmachine wash (cold|warm)\b", text, re.IGNORECASE)
    if wash and not re.search(r"\bdo not machine wash\b", text, re.IGNORECASE):
        facts["品牌页洗护说明"] = {"cold":"冷水机洗","warm":"温水机洗"}[wash.group(1).casefold()]
    if re.search(r"\btumble dry low\b", text, re.IGNORECASE) and not re.search(r"\bdo not tumble dry\b", text, re.IGNORECASE):
        facts["品牌页干燥说明"] = "低温滚筒烘干"
    capacity = re.findall(r"\bcapacity\s*:\s*(\d{1,4}(?:\.\d+)?)\s*(liters?|litres?|quarts?|ml|fl\.?\s*oz\.?)\b", text, re.IGNORECASE)
    if len(set(capacity)) == 1:
        number, unit = capacity[0]
        unit = unit.casefold()
        label = "毫升" if unit == "ml" else "升" if unit.startswith("li") else "夸脱" if unit.startswith("quart") else "液量盎司"
        facts["品牌页标示容量"] = number + " " + label
    if re.search(r"\bwall[- ]mounted\b", product["title"], re.IGNORECASE):
        facts["品牌页标示安装方式"] = "壁挂式"
    return facts



def feed(host, limit, cache, page):
    if cache:
        tag = {1: "live", 2: "next", 3: "third", 4: "fourth"}[page]
        filename = cache / f"shopfaq-{tag}-{host}.json"
        return json.loads(filename.read_bytes())["products"] if filename.exists() else []
    raw = subprocess.check_output(["curl.exe", "-fsSL", "--max-time", "20",
                                   "-H", "User-Agent: ShopFAQCoursePreview/1.0",
                                   f"https://{host}/products.json?limit={limit}&page={page}"])
    return json.loads(raw)["products"]


def collect(cache, output):
    items = []
    names = set()
    schedule = [(source, range(1, 4)) for source in SOURCES[:5]]
    schedule += [(source, [4]) for source in SOURCES[:5] if source[0] in {"primary", "allbirds", "super7"}]
    schedule += [(source, [1]) for source in SOURCES[5:]]
    for (prefix, brand, host, category, limit), number_range in schedule:
        pages = [product for number in number_range for product in feed(host, limit, cache, number)]
        for product in pages:
            name = product["title"].strip()
            handle = product["handle"]
            image = next(filter(None, (image_url(row.get("src")) for row in product["images"])), None)
            if (not image or not (0 < len(name) <= 96) or name == "Shipping Protection"
                    or name in names or not re.fullmatch("[a-zA-Z0-9-]+", handle)):
                continue
            section = category
            if prefix == "yamazaki" and re.search(r"dishcloth|trivet|knife|towel holder|frying pan", name, re.IGNORECASE):
                section = "厨具"
            if prefix == "super7" and number_range == [4] and re.search(r"\b(t-shirts|headwear)\b", name, re.IGNORECASE):
                section = "服饰"
            options = []
            for option in sorted(product["options"], key=lambda value: value["position"]):
                key = option["name"].casefold()
                if key == "listed" or option["values"] == ["Default Title"]:
                    continue
                label = (f'第 {option["position"]} 件尺码' if len(product["options"]) > 1 else "尺码") if key.endswith("(size)") else OPTION_NAMES.get(key, option["name"])
                if label == "尺码" and category in ("食品", "饮品"):
                    label = "包装规格"
                options.append(("option" + str(option["position"]), label))
            variants = []
            seen = set()
            for variant in product["variants"]:
                attributes = {label: variant[key] for key, label in options if variant.get(key)}
                signature = tuple(attributes.items())
                if signature in seen or any(len(str(value)) > 95 for value in attributes.values()):
                    continue
                seen.add(signature)
                available = variant.get("available") is True
                variants.append({
                    "id": f"RETAIL-{prefix}-{variant['id']}", "attributes": attributes,
                    "sku": variant.get("sku"),
                    "image": image_url((variant.get("featured_image") or {}).get("src")),
                    "stock": 1 + int(variant["id"]) % 16 if available else 0, "available": available,
                })
            if not variants or not any(v["available"] for v in variants):
                continue
            names.add(name)
            items.append({"id": f"RETAIL-{prefix}-{product['id']}", "name": name,
                          "category": section, "brand": brand, "url": f"https://{host}/products/{handle}",
                          "image": image, "variants": variants, "facts": product_facts(product),
                          "images": list(dict.fromkeys(filter(None, (image_url(row.get("src")) for row in product["images"]
                                                                        if not row.get("variant_ids")))))[:6]})
    if not items:
        raise ValueError("No product records were captured")
    output.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(len(items), sum(len(item["variants"]) for item in items))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, help="Use previously retrieved public feed JSON.")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("retail-products.json"))
    args = parser.parse_args()
    collect(args.cache, args.output)
