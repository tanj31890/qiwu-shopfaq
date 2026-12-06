"""Append selected apparel, footwear and bags from official Shopify feeds."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


BASE = Path(__file__).resolve().parent
PRODUCT_RECORD = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]
FILES = ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")
SOURCES = (
    ("duckworth", "www.duckworthco.com", "/products.json", "Duckworth", """
mens-vapor-essential-long-sleeve-crew|男装上衣|Vapor Essential 男士圆领长袖衫|轻薄的圆领长袖，接缝收在内侧，衣身较原版略宽松，可以单穿或叠在外套内。|成分=38% 美利奴羊毛、50% 聚酯纤维、12% 莫代尔；面料克重=150 克/平方米；版型=略宽松
mens-sawtooth-shirt|男装衬衫|Sawtooth 男士格纹羊毛法兰绒衬衫|美利奴羊毛经刷绒处理形成法兰绒质感，采用可叠穿的经典休闲衬衫版型。|成分=100% 美利奴羊毛；面料克重=370 克/平方米；版型=经典休闲
mens-comet-quarter-zip|男装打底|Comet 男士半高领四分之一拉链打底衫|双层织物外侧含羊毛，内侧为聚酯纤维。领口拉链可以按需要调整开合。|成分=62% 美利奴羊毛、38% 再生聚酯纤维；面料克重=315 克/平方米
mens-powder-quarter-zip|男装卫衣|Powder 男士四分之一拉链绒衫|羊毛混纺面料经过刷绒处理，胸前拉链便于调节领口，腹部袋带拉链。|成分=50% 美利奴羊毛、20% 聚酯纤维、30% 腈纶；面料克重=300 克/平方米
mens-comet-legging|男装打底|Comet 男士修身保暖打底长裤|双层织物有含羊毛的外层和聚酯纤维内层，贴身剪裁便于在外裤下叠穿。|面料克重=315 克/平方米；版型=修身
mens-vapor-essential-tee|男装上衣|Vapor Essential 男士羊毛混纺短袖 T 恤|轻薄针织短袖采用隐藏接缝，衣身较原版略宽松。|成分=38% 美利奴羊毛、50% 聚酯纤维、12% 莫代尔；面料克重=150 克/平方米；版型=略宽松
womens-vapor-essential-tee|女装上衣|Vapor Essential 女士宽松短袖 T 恤|短袖采用轻薄针织面料和隐藏接缝，衣身自然垂落，适合作为单穿的基础层。|成分=38% 美利奴羊毛、50% 聚酯纤维、12% 莫代尔；面料克重=150 克/平方米；版型=宽松
womens-powder-hoody|女装卫衣|Powder 女士宽松连帽绒衫|刷绒面料带来柔软手感，宽松兜帽和腹部袋方便日常叠穿。|成分=50% 美利奴羊毛、20% 聚酯纤维、30% 腈纶；面料克重=300 克/平方米；版型=宽松
womens-comet-long-jane|女装打底|Comet 女士修身保暖打底长裤|适合穿在外裤下的修身长裤，双层织物有含羊毛的外层与聚酯纤维内层。|面料克重=315 克/平方米；版型=修身
womens-polaris-hooded-henley|女装上衣|Polaris 女士华夫格连帽亨利衫|细华夫格纹理搭配四扣前襟与兜帽，较宽松的衣身可以单穿或当内搭。|成分=72% 美利奴羊毛、20% REPREVE 再生聚酯纤维、8% 尼龙；面料克重=175 克/平方米；洗护=冷水手洗
mens-comet-hoody|男装打底|Comet 男士修身连帽打底衫|含羊毛的外层搭配聚酯纤维内层，衣身偏修身，适合在寒冷天气作内层。|成分=62% 美利奴羊毛、38% 再生聚酯纤维；面料克重=315 克/平方米；版型=修身
womens-comet-tunnel-hood|女装打底|Comet 女士高领连帽打底衫|含羊毛的双层针织面料配合高领和兜帽，修身剪裁便于再加一层外衣。|面料克重=315 克/平方米；版型=修身
womens-woolcloud-vest|女装外套|WoolCloud 女士羊毛填充马甲|薄型防泼水尼龙外层配羊毛混合填充，金属按扣开合，两侧插袋带保温层。|填充=50% 美国羊毛、30% Rambouillet 美利奴羊毛、20% PET；外层与内里=100% 尼龙；版型=宽松
womens-vapor-racerback-tank|女装上衣|Vapor 女士工字背心|工字背露出更多肩胛区域，贴合运动剪裁，使用 150 克每平方米的轻薄针织。|成分=38% 美利奴羊毛、50% 聚酯纤维、12% 莫代尔；面料克重=150 克/平方米；版型=运动剪裁
womens-woolcloud-full-zip-jacket|女装外套|WoolCloud 女士连帽羊毛填充夹克|全拉链和分片兜帽便于叠穿，两侧有保温插袋，里面另有两个网眼袋。|填充=50% 美国羊毛、30% Rambouillet 美利奴羊毛、20% PET；外层与内里=100% 尼龙；版型=运动剪裁
mens-woolcloud-full-zip-jacket|男装外套|WoolCloud 男士连帽羊毛填充夹克|防泼水尼龙外层包覆羊毛混合填充，配全开拉链、分片兜帽、侧袋和内侧网袋。|填充=50% 美国羊毛、30% Rambouillet 美利奴羊毛、20% PET；外层与内里=100% 尼龙；版型=运动剪裁
mens-woolcloud-vest|男装外套|WoolCloud 男士按扣羊毛填充马甲|无袖马甲前襟用金属按扣闭合，设两个保温插袋和一个内侧胸袋。|填充=50% 美国羊毛、30% Rambouillet 美利奴羊毛、20% PET；外层与内里=100% 尼龙；版型=宽松
womens-powder-high-neck|女装卫衣|Powder 女士高领羊毛混纺绒衫|刷绒衣身宽松，带高领和腹部袋，可套在打底衣外。|成分=50% 美利奴羊毛、20% 聚酯纤维、30% 腈纶；面料克重=300 克/平方米；版型=宽松
knit-waffle-hat|服饰帽子|华夫格美利奴羊毛针织帽|华夫格针织帽可翻折帽边佩戴，配皮标，官网列为均码。|成分=100% 美利奴羊毛；羊毛纤维细度=20 微米；尺码说明=均码（OS）
"""),
    ("nisolo", "nisolo.com", "/products.json", "Nisolo", """
go-to-lug-chelsea-boot-2-0-black|女士鞋靴|Go-To Lug 2.0 女士切尔西短靴 · 黑色|两侧弹力片与前后提环方便套穿，皮革鞋面搭配有缓冲的 EVA 外底。|鞋跟高度=35 毫米；靴筒高度=120 毫米；选码=官网建议按平时美码选
mens-go-to-chelsea-boot-2-0-british-tan|男士鞋靴|Go-To 2.0 男士切尔西短靴 · 棕褐色|带弹力侧片和双提环，可直接套穿。记忆泡棉脚床覆有皮革内衬。|鞋跟高度=35 毫米；靴筒高度=125 毫米；选码=官网建议按平时美码选
womens-huarache-cozy-bootie|女士鞋靴|Huarache Cozy 女士编织皮毛内里短靴|手工编织皮革鞋面配剪绒羊皮内里和弹性橡胶外底，可在室内及日常短途外出时穿着。|鞋面=手工编织皮革；中底=EVA；选码=先对照商品尺码表，介于两码时官网建议选较小码
lola-mary-jane-black-suede|女士鞋靴|Lola 女士平底玛丽珍鞋 · 黑色绒面|绒面鞋面配皮革内里，脚背带用黄铜扣调节松紧，鞋垫带软垫。|鞋面=绒面皮；闭合=可调搭扣；选码=官网建议按平时美码选
mens-huarache-slip-on-brown|男士鞋靴|Huarache 男士编织一脚蹬 · 棕色|手工编织的皮革鞋面搭配皮革内里、记忆泡棉鞋垫和可弯折的橡胶外底。|鞋面=手工编织皮革；中底=EVA；选码=对照商品尺码表，介于两码时官网建议选较小码
rey-everyday-derby-black|男士鞋靴|Rey 男士系带德比鞋 · 黑色|全粒面皮革鞋面配蜡棉鞋带，鞋底与鞋跟采用带沟槽的橡胶。|鞋面=全粒面皮革；鞋跟高度=30 毫米；选码=官网建议按平时美码选
womens-bria-go-to-court-sneaker-white|女士鞋靴|Bria 女士皮面板鞋 · 白色|防泼水皮面和皮革内里搭配柔韧橡胶外底，缓冲鞋垫带足弓支撑。|鞋面=皮革；鞋底=橡胶；选码=官网建议按平时美码选
mens-diego-everyday-sneaker-black|男士鞋靴|Diego 男士日常皮面休闲鞋 · 黑色|防泼水的皮革鞋面配蜡棉鞋带和皮革内里，采用带足弓支撑的 EVA 缓冲鞋垫。|鞋面=皮革；选码=官网建议按平时美码选，介于两码时可按尺码表选较小码
viola-moto-boot-black|女士鞋靴|Viola 女士机车短靴 · 黑色|宽松靴筒内有皮革衬里，提环方便套穿，皮革外底的后跟加了橡胶跟片。|鞋跟高度=45 毫米；靴筒高度=170 毫米；选码=官网建议按平时美码选
womens-catalina-leather-slide-sandal-black|女士鞋靴|Catalina 女士交叉带凉拖 · 黑色|两条皮革带在脚背交叉，配记忆泡棉鞋垫和带沟槽的橡胶跟片。|鞋面=皮革；鞋垫=记忆泡棉；选码=官网建议按平时美码选，介于两码或喜欢宽松时选较大码
"""),
    ("alpaka", "alpakagear.com", "/collections/all-bags/products.json", "ALPAKA", """
metro-backpack-pro|双肩背包|Metro Backpack Pro V2 24 升通勤背包|独立电脑舱与主舱分开，前袋设钥匙挂点，两侧外袋可放水瓶。胸带可拆卸。|容量=24 升；电脑舱=16 英寸；高 × 宽 × 深=49 × 28 × 18 厘米
momentum-duffel|旅行包|Momentum 35 升轻量手提旅行袋|筒形旅行袋可集中装运动或过夜用品，包身使用防风雨复合面料。|容量=35 升；自重=820 克；外层面料=Axodyne
essential-backpack-pro-22l|双肩背包|Essential Backpack Pro 22 升通勤背包|电脑舱、顶部小件袋和双水瓶袋分开，背板还有可套在行李箱拉杆上的织带。|容量=22 升；电脑舱=16 英寸 MacBook；高 × 宽 × 深=45 × 27.5 × 18 厘米
traverse-backpack-38l|旅行背包|Traverse 38 升全开式旅行背包|主舱可像箱子一样展开装衣物，胸带与腰带用于稳定负重。|容量=38 升；开合方式=全展式
bravo-brief-14|公文包|Bravo Brief 14 英寸手提电脑包|加垫电脑隔层与前置小件袋分开，出行时可接上随附肩带，或用后部套带搭在拉杆上。|容量=13 升；电脑舱=14 英寸；高 × 宽 × 深=26 × 39 × 13 厘米
bravo-tote-v2-12l|托特包|Bravo Tote V2 12 升通勤托特包|设加垫电脑袋、内外水瓶袋和外侧小件袋，可用固定提带肩背，也可装上斜挎带。|容量=12 升；电脑舱=14 英寸 MacBook Pro；高 × 宽 × 深=31 × 35 × 12 厘米
eclipse-gaming-sling|斜挎包|Eclipse 3.5 升掌机斜挎包|主袋可用于装掌机，卡带有独立插位，内袋可分放电源、线材和护照。|容量=3.5 升；官网所列适配=Steam Deck、Switch 2、ROG Xbox Ally 或 iPad mini
flight-sling-pro-2-5l|斜挎包|Flight Sling Pro 2.5 升带收折水瓶套斜挎包|底部瓶套能拉开装水瓶或折伞，用不到时可拉上收平。主舱带绒面内衬的平板袋。|容量=2.5 升；平板舱=8.3 英寸；适配水瓶直径=不超过 8 厘米
flow-satchel-4l|斜挎包|Flow Satchel 4 升弧形斜挎包|弧形包身适合通勤携带日常小件，防泼水外层配合内部的分区收纳。|容量=4 升；外层特性=防泼水
metro-crossbody-right|斜挎包|Metro 7.5 升右肩斜挎包|此款按右肩佩戴设计，带加垫平板袋、隐藏侧袋和肩带上的拉链手机袋。|容量=7.5 升；平板或电脑舱=11 英寸；背法=右肩斜挎
"""),
)


def feed_bytes(prefix, host, endpoint, cache):
    if cache is not None:
        return (cache / f"shopfaqwear-{prefix}.json").read_bytes()
    request = Request(f"https://{host}{endpoint}?limit=250", headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=35) as response:
        return response.read()


def is_product_photo(url):
    path = urlsplit(url).path.casefold()
    return not any(token in path for token in ("reeview-app-widget", "color_swatch"))


def source_record(source, prefix, brand, host, category, facts):
    record = PRODUCT_RECORD(source, prefix, brand, host, category, facts)
    if not record or len(record["variants"]) != len(source["variants"]):
        raise ValueError(f"Incomplete source product for {source['handle']}")
    selectors = {"Size": "美码" if brand == "Nisolo" else "尺码", "Color": "颜色"}
    options = [(f"option{option['position']}", selectors[option["name"]])
               for option in source["options"] if option["values"] != ["Default Title"]]
    for variant, original in zip(record["variants"], source["variants"]):
        if (variant["id"], variant["sku"], variant["available"]) != (
                f"RETAIL-{prefix}-{original['id']}", original["sku"], original["available"]):
            raise ValueError(f"Source SKU mismatch for {original['id']}")
        attrs = {label: original[option] for option, label in options}
        if not all(attrs.values()):
            raise ValueError(f"Empty option for {original['id']}")
        if brand == "ALPAKA" and " | " in attrs["颜色"]:
            attrs["颜色"], attrs["面料"] = attrs["颜色"].split(" | ", 1)
        variant["attributes"] = attrs
        if not variant["image"]:
            linked = next((image["src"] for image in source["images"]
                           if original["id"] in image["variant_ids"] and is_product_photo(image["src"])), None)
            variant["image"] = linked or (record["image"] if brand == "Nisolo" else None)

    photos = [url for url in record["images"] if is_product_photo(url)]
    main = next(url for url in photos if not urlsplit(url).path.casefold().endswith(".gif"))
    record["image"] = main
    record["images"] = list(dict.fromkeys([main, *photos]))
    return record


def collect(directory, cache, verify):
    paths = [directory / name for name in FILES]
    original = [path.read_bytes() for path in paths]
    products, names, summaries = [json.loads(raw) for raw in original]
    groups = {product["id"]: product for product in products}
    variant_ids = {variant["id"] for product in products for variant in product["variants"]}
    urls = {product["url"] for product in products}
    count_by_category = Counter()
    for prefix, host, endpoint, brand, cards in SOURCES:
        raw = feed_bytes(prefix, host, endpoint, cache)
        feed = {product["handle"]: product for product in json.loads(raw)["products"]}
        count = sku_count = 0
        for card in cards.strip().splitlines():
            handle, category, title, summary, specs = card.split("|")
            source = feed[handle]
            if source["vendor"] != brand:
                raise ValueError(f"Unexpected vendor for {host}/{handle}")
            facts = dict(spec.split("=", 1) for spec in specs.split("；"))
            product = source_record(source, prefix, brand, host, category, facts)
            key = product["id"]
            ids = {variant["id"] for variant in product["variants"]}
            combinations = {tuple(variant["attributes"].items()) for variant in product["variants"]}
            if len(ids) != len(product["variants"]) or len(combinations) != len(ids):
                raise ValueError(f"Ambiguous or missing combination for {key}")
            if key in groups:
                if (product, title, summary) != (groups[key], names[key], summaries[key]):
                    raise ValueError(f"Stored snapshot differs for {key}")
            elif verify:
                raise ValueError(f"Missing product {key}")
            else:
                if (product["url"] in urls or key in variant_ids or key in ids
                        or ids & (variant_ids | groups.keys())):
                    raise ValueError(f"Duplicate product or SKU for {key}")
                products.append(product)
                groups[key] = product
                variant_ids.update(ids)
                urls.add(product["url"])
                names[key] = title
                summaries[key] = summary
            count += 1
            sku_count += len(ids)
            count_by_category[category] += 1
        print(f"{brand}: {count} products, {sku_count} variants, feed SHA256 {hashlib.sha256(raw).hexdigest()}")
    if not verify:
        for path, raw, data in zip(paths, original, (products, names, summaries)):
            newline = "\r\n" if b"\r\n" in raw else "\n"
            payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            path.write_bytes(payload.replace("\n", newline).encode("utf8"))
    print(json.dumps(count_by_category, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--cache", type=Path, help="Read saved official product feeds from this directory")
    parser.add_argument("--verify", action="store_true", help="Verify the existing snapshot")
    args = parser.parse_args()
    collect(args.output_dir, args.cache, args.verify)
