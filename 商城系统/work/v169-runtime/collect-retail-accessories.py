"""Extend sparse jewellery and bicycle accessory categories from brand feeds."""

import argparse
from collections import Counter
import json
from pathlib import Path
import runpy
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
record = runpy.run_path(str(HERE / "collect-retail-extra.py"))["product_record"]
SOURCES = (
    ("gorjana", "gorjana", "www.gorjana.com", "collections/jewelry/products.json", """
bella-enamel-ring|戒指|Bella 珐琅戒指|珐琅表面搭配镀金边缘，按颜色和戒号挑选。
bella-ring|戒指|Bella 弧面戒指|光滑弧面戒圈，目录分别列出镀金和镀银的戒号。
melrose-mixed-ring-set|戒指|Melrose 金银双色叠戴戒指套装|三只不同宽度的戒指可一起叠戴，也可分开戴。
melrose-statement-ring-enamel|戒指|Melrose 珐琅宽面戒指|宽戒面有酒红与藏蓝两种颜色，可按戒号筛选。
melrose-statement-ring|戒指|Melrose 金银双色宽面戒指|宽戒面以镀金和镀银搭配，注意与珐琅配色版区分。
lou-stacking-ring|戒指|Lou 弧形叠戴戒指|立体弧面设计，可在同系列镀金和镀银款中选择。
scallop-mini-signet-ring|戒指|Scallop 贝壳纹小印戒|小型印戒带贝壳形纹样，官网列有不同戒号。
capri-anklet|脚链|Capri 镀金珐琅脚链|细链带珐琅色彩，按柠檬黄、粉色或海沫绿选款。
finley-pearl-anklet|脚链|Finley 仿珍珠脚链|18K 镀金与仿珍珠搭配，可单戴或与细链叠戴。
enzo-anklet|脚链|Enzo 镀金脚链|18K 镀金款，可以与珍珠脚链搭配。
amour-hand-chain|手链|Amour 镀金手背链|链条从手腕延伸至手指，可搭配其他细链佩戴。
parker-delicate-hand-chain|手链|Parker 细款镀金手背链|细链横过手背，把手腕和手指的链圈连在一起。
finley-pearl-hand-chain|手链|Finley 镀金手背链|手背链以 18K 镀金为表面处理，可和细手链搭配。
"""),
    ("lezyne", "Lezyne", "ride.lezyne.com", "products.json", """
multi-chuck|骑行附件|Multi 双制式打气头|适用于法式与美式气嘴。购买前核对打气筒与配件的适配性。
abs-pro-clik-chuck|骑行附件|ABS Pro Clik 落地打气筒接头|适配 Clik 气嘴，供可更换接头的 Lezyne 落地泵使用。
clik-tlr-valve-pro|骑行附件|Clik TLR Pro 真空气嘴|CNC 铝合金气嘴，使用施瓦尔贝 Clik 气门芯，可选 44 或 60 毫米。
abs-flex-hose-with-clik-chuck|骑行附件|ABS Flex 带 Clik 接头的手泵软管|供兼容的 Lezyne 手泵更换使用，管端适配 Clik 气嘴。
clik-valve-cores-by-schwalbe|骑行附件|施瓦尔贝 Clik 气门芯|用作可换芯法式气嘴的配件，请配套 Clik 接头。
cnc-phone-mount-bicycle-accessories|骑行附件|CNC 铝合金车把手机架|通过夹具固定手机，购买前请核对车把及设备尺寸。
cnc-tlr-tubeless-ready-tire-valve-pro|骑行附件|CNC TLR Pro 真空胎法式气嘴|铝合金气嘴带四槽气路，有多种长度与配色。
presta-pro-head|骑行附件|Presta Pro 法式落地泵接头|带拨杆的法式气嘴接头，有排气调节设计。
tubeless-pro-plugs|骑行附件|Tubeless Pro 真空胎蘑菇补胎塞|有 3 毫米和混合尺寸选项，用于真空胎胎面补修。
pro-tubeless-kit|骑行附件|Pro 真空胎补修工具套装|含补胎塞与安装工具，可对照官网区分普通套件和 Loaded 套件。
stainless-pedal-hook|运动收纳|不锈钢自行车脚踏挂架|三件式挂架包括墙面脚踏钩和护墙用胎托板。
cnc-alloy-wheel-hook|运动收纳|CNC 铝合金自行车轮钩|三件式墙面安装套件，含带防滑覆盖层的轮钩及两个轮胎托板。
"""),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed-dir", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = [HERE / name for name in ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")]
    products, names, copies = [json.loads(path.read_bytes()) for path in paths]
    existing = {item["id"]: item for item in products}
    known_skus = {sku["id"] for item in products for sku in item["variants"]}
    categories = Counter()
    variants = 0
    for prefix, brand, host, endpoint, cards in SOURCES:
        if args.feed_dir:
            raw = (args.feed_dir / f"category-supplement-{prefix}.json").read_bytes()
        else:
            request = Request(f"https://{host}/{endpoint}?limit=250", headers={"User-Agent": "Mozilla/5.0"})
            with urlopen(request, timeout=30) as response:
                raw = response.read()
        entries = {item["handle"]: item for item in json.loads(raw)["products"]}
        for line in cards.strip().splitlines():
            handle, category, name, copy = line.split("|")
            item = record(entries[handle], prefix, brand, host, category, {})
            if item is None:
                raise ValueError(f"No available source product for {handle}")
            key = item["id"]
            ids = {sku["id"] for sku in item["variants"]}
            if prefix == "gorjana":
                labels = {"Metal": "镀层与材质", "尺寸": "戒号"}
                for sku in item["variants"]:
                    sku["attributes"] = {labels.get(axis, axis): value for axis, value in sku["attributes"].items()}
            if key in existing:
                if (existing[key], names[key], copies[key]) != (item, name, copy):
                    raise ValueError(f"Existing product differs from source {key}")
            elif args.verify or ids & known_skus:
                raise ValueError(f"Missing or conflicting product {key}")
            else:
                products.append(item)
                existing[key] = item
                known_skus.update(ids)
                names[key], copies[key] = name, copy
            categories[category] += 1
            variants += len(item["variants"])
    if not args.verify:
        for path, data in zip(paths, (products, names, copies)):
            newline = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=newline) as output:
                output.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"{sum(categories.values())} products and {variants} variants: {dict(categories)}")


if __name__ == "__main__":
    main()
