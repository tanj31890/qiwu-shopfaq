"""Append curated pet supplies from public Shopify retail product feeds."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
import subprocess


BASE = Path(__file__).resolve().parent
PRODUCT_RECORD = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]
FILES = ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")
VENDORS = {
    "Ruffwear": {"Ruff Wear Inc", "Ruff Wear Inc.", "Ruff Wear"},
    "West Paw": {"West Paw"},
    "Wild One": {"Wild One"},
}
OPTION_LABELS = {
    "Color": "颜色", "Size": "尺寸", "Collar Size": "尺码",
    "Harness Size": "尺码", "Leash Size": "尺寸",
}


def source_record(product, prefix, brand, host, category):
    condition = next((o for o in product["options"] if o["name"] == "Condition"), None)
    options = [o for o in product["options"] if o is not condition]
    variants = product["variants"]
    # Ruffwear lists its secondhand offers alongside the consumer retail options.
    if condition:
        key = f"option{condition['position']}"
        variants = [v for v in variants if v[key].casefold() == "new"]
    record = PRODUCT_RECORD({**product, "options": options, "variants": variants},
                            prefix, brand, host, category, {})
    if not record or len(record["variants"]) != len(variants):
        raise ValueError(f"Incomplete listing for {host}/{product['handle']}")
    selectors = [(f"option{o['position']}", OPTION_LABELS[o["name"]])
                 for o in sorted(options, key=lambda o: o["position"])
                 if o["values"] != ["Default Title"]]
    for row, variant in zip(record["variants"], variants):
        if (row["id"], row["sku"], row["available"]) != (
                f"RETAIL-{prefix}-{variant['id']}", variant.get("sku"), variant["available"]):
            raise ValueError(f"Source variant mismatch for {variant['id']}")
        row["attributes"] = {label: variant[key] for key, label in selectors}
    if len({tuple(row["attributes"].items()) for row in record["variants"]}) != len(variants):
        raise ValueError(f"Duplicate options for {host}/{product['handle']}")
    return record


def collect(args):
    paths = [args.output_dir / name for name in FILES]
    products, names, summaries = [json.loads(path.read_bytes()) for path in paths]
    original = {product["id"]: product for product in products}
    group_ids = set(original)
    variant_ids = {v["id"] for p in products for v in p["variants"]}
    source_urls = {p["url"] for p in products}
    categories = Counter()
    for prefix, host, brand, cards in SOURCES:
        raw = (args.feed_dir / f"pet-{host}.json").read_bytes() if args.feed_dir else subprocess.check_output(
            ["curl.exe", "-fsSL", "--max-time", "45", f"https://{host}/products.json?limit=250"])
        feed = {product["handle"]: product for product in json.loads(raw)["products"]}
        count = sku_count = 0
        for line in cards.strip().splitlines():
            handle, category, title, summary = line.split("|")
            product = feed[handle]
            if product["vendor"] not in VENDORS[brand]:
                raise ValueError(f"Unexpected vendor for {host}/{handle}")
            record = source_record(product, prefix, brand, host, category)
            key = record["id"]
            if key in original:
                if (record, title, summary) != (original[key], names[key], summaries[key]):
                    raise ValueError(f"Snapshot differs for {key}")
            elif args.verify:
                raise ValueError(f"Missing curated product {key}")
            else:
                new_ids = [v["id"] for v in record["variants"]]
                if (key in group_ids or key in variant_ids or record["url"] in source_urls or
                        len(set(new_ids)) != len(new_ids) or variant_ids.intersection(new_ids) or
                        group_ids.intersection(new_ids) or key in new_ids):
                    raise ValueError(f"ID or URL conflict for {key}")
                group_ids.add(key)
                variant_ids.update(new_ids)
                source_urls.add(record["url"])
                products.append(record)
                names[key] = title
                summaries[key] = summary
            count += 1
            sku_count += len(record["variants"])
            categories[category] += 1
        print(brand, count, "products", sku_count, "variants", "feed SHA256", hashlib.sha256(raw).hexdigest())
    if not args.verify:
        for path, data in zip(paths, (products, names, summaries)):
            newline = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=newline) as output:
                output.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(categories, ensure_ascii=False))


SOURCES = (
    ("westpaw", "www.westpaw.com", "West Paw", """
flossr|宠物玩具|Flossr 条形零食夹持玩具|中间开口可以夹住条形零食，也方便抹入膏状零食或清理内部。
snorkl-dog-toy|宠物玩具|Snorkl 回旋形拔河玩具|回旋镖式造型提供不同咬握位置，可用于人与狗或两只狗一起拔河。
seaflex-dog-bowl|宠物餐具|Seaflex 防滑狗碗|碗体用 Seaflex 制成，防滑设计可减少狗狗进食时碗在地面上的滑动。
drifty-dog-toy|宠物玩具|Drifty 骨形咬玩具|骨形玩具采用 Seaflex 材料，供中等啃咬力度的狗狗使用，可用洗碗机清洁。
seaflex-dog-feeding-mat|宠物餐具|Seaflex 防滑喂食垫|垫子有加高边缘，用于固定碗具并留住溅出的水和食物，可用洗碗机清洁。
rumbl-treat-toy|宠物玩具|Rumbl 摇摆漏食玩具|中空结构晃动时会释放干粮，漏斗式入口便于先把食物装进去。
qwizl-treat-toy|宠物玩具|Qwizl 条状零食玩具|柔韧凸棱可夹住多种粗细的条形零食，贯通孔和侧开口让狗狗能从不同位置闻到食物。
jive-dog-ball|宠物玩具|Jive 不规则弹跳球|凹槽球面落地时会改变弹跳方向，小号可放入标准抛球器。
bumi-tug-toy|宠物玩具|Bumi S 形弹力拔河玩具|S 形两端便于抓握，拔河时可拉长，也能抛出让狗狗捡回。
tux-treat-toy|宠物玩具|Tux 三瓣藏食玩具|三个实心凸瓣围绕较浅的藏食凹槽，可盛干零食，也可装湿食后冷冻。
"""),
    ("ruffwear", "ruffwear.com", "Ruffwear", """
palisades-sleep-poncho|宠物窝垫|Palisades 可穿式露营睡袋|可穿式结构能随狗狗移动，超轻防撕裂外层内填 Ecoloft Renew Flex 合成保温材料。
ridgeline-harness|宠物胸背带|Ridgeline 户外犬用胸背带|采用 X-Pac 层压外层和织入反光线的绑带，配有四个磁吸对位扣。
palisades-pack|宠物背包|Palisades 可拆鞍袋犬用背包|鞍袋可以从带提手和拉链袋的胸背上取下，适合行程中变换负载。
confluence-life-jacket|宠物救生衣|Confluence 犬用浮力救生衣|分区泡棉兼顾浮力与活动范围，背部和后端各有提手，可在狗狗返回船上时辅助提拉。
climate-changer-coverall|宠物服饰|Climate Changer 犬用抓绒连体衣|再生聚酯抓绒衣配弹力袖和反光饰边，背部预留牵引口，可套在多数胸背带外。
summit-trex|宠物鞋靴|Summit Trex 犬用日常户外鞋|防撕裂鞋面搭配不留痕外底，鞋口用粘扣调整，官网按爪宽列出英寸尺寸。
front-range-lightweight-dog-leash|宠物牵引绳|Front Range 轻量牵引绳|约 1.5 米长，配软垫手柄与可旋转、可锁定的 Crux Clip 挂扣。
load-up-dog-car-harness|宠物胸背带|Load Up 犬用车载胸背带|专为搭车设计，背部有供车辆安全带穿过的环，犬只佩戴时可坐下或站立。
trail-runner-bowl|宠物餐具|Trail Runner 1 L 可收纳旅行碗|单层布碗可以塞进自带收纳袋，品牌标示容量为 1 升，供途中饮水。
bivy-portable-dog-bowl|宠物餐具|Bivy 1.8 L 折叠旅行碗|焊接单层碗体展开可立起，用后可折平，品牌标示容量为 1.8 升。
pack-out-poop-bag|宠物外出用品|Pack Out 腰挂便袋收纳包|防水内衬与拉链用于装起已扎好的便袋，收纳包可系在腰上或用自带挂夹固定。
hi-and-light-dog-harness|宠物胸背带|Hi & Light 轻量犬用胸背带|四处可调，背部铝制 V 环与胸前织带环均可连接牵引绳，最小规格为 XXXSmall。
dog-harness-flagline|宠物胸背带|Flagline 带提手犬用胸背带|背部提手与分散负荷的胸腹垫配合，遇到台阶等障碍时可辅助狗狗跨越。
grip-trex-dog-boot-pairs|宠物鞋靴|Grip Trex 犬用徒步鞋双只装|透气网布鞋面搭配 Vibram 外底，鞋口用粘扣收紧，官网按爪宽列出英寸尺寸。
the-beacon-safety-dog-light|宠物外出用品|The Beacon 可充电犬用夹灯|防水灯体可夹在项圈、胸背带或衣物上，提供三个 LED 颜色与三种灯光模式。
highlands-dog-sleeping-bag|宠物窝垫|Highlands 犬用露营睡袋|可压缩的合成保温睡袋设半长拉链便于出入，颈部挡片向内收起可减少冷风灌入。
camp-flyer-flying-disc-dog-toy|宠物玩具|Camp Flyer 露营软飞盘|柔韧的焊接盘体收起后能恢复形状，除了抛接也可在露营时临时当水碗。
hydro-plane-floating-dog-toy|宠物玩具|Hydro Plane 漂浮抛接圈|软质大型环便于从水面或雪地拾起，中号直径 23 厘米，大号直径 30.5 厘米。
sun-shower-dog-raincoat|宠物雨衣|Sun Shower 犬用防水雨衣|外层防风防水，高领可以翻起防雨，背面牵引口可配合多数胸背带。
confluence-collar|宠物项圈|Confluence 防水犬项圈|有涂层的织带适合涉水，翻扣可滑动调节，另有独立的身份牌挂点。
"""),
    ("wildone", "wildone.com", "Wild One", """
cat-slow-feeder|猫用餐具|猫用硅胶慢食盘|硅胶盘面有高低纹路，把食物散在沟槽里可放慢取食速度，底部带吸盘。
cat-placemat|猫用餐具|猫用硅胶防溢垫|防滑硅胶垫设凸起边缘，可同时容纳两个猫碗，并挡住溅出的食物和水。
cat-plush-toy|猫玩具|Playful Plush 猫用毛绒踢抱玩具|可供猫扑抓和踢抱，内有可拆猫薄荷袋，外层配纹理网面和撞色图案。
cat-tunnel|猫玩具|可折叠猫隧道|柔性通道带观察窗，猫可以躲藏或探头，玩完可折平收起。
cat-wild-wand|猫玩具|Wild Wand 毛绒逗猫棒|轻量棒杆连接毛绒挂件，可通过挥动改变挂件方向供猫追逐。
cat-bolster-bed|猫窝|高围边毛绒猫窝|毛绒窝设凸起围边和防滑底，外罩可机洗。
cat-harness-leash-kit|猫胸背带|猫用软垫胸背带及牵引绳|胸背带有快拆扣，颈部可打开穿戴；随附牵引绳配可旋转挂扣。
breakaway-cat-collar|猫项圈|带铃安全脱扣猫项圈|可调轻量项圈配铃铛，受拉时安全扣可脱开。品牌注明此款不供连接牵引绳。
quick-release-dog-collar|宠物项圈|犬用快拆扣项圈|扁平织带可调节松紧，轻量快拆扣方便日常穿脱。
playful-plush-dog-toy|宠物玩具|Playful Plush 犬用毛绒发声玩具|三种造型配发声器和沙沙响的衬层，并有可藏入小零食的口袋。
lightweight-nylon-dog-leash|宠物牵引绳|轻量尼龙犬牵引绳|约六英尺长，柔韧带身可绕在手上，旋转挂扣可随狗狗移动转向。
step-in-dog-harness|宠物胸背带|Step-In 踩入式犬用胸背带|前爪踩入即可穿戴，透气胸垫配可调织带，胸前和背部各有牵引挂点。
hands-free-rope-dog-leash|宠物牵引绳|四用免手持犬牵引绳|可斜挎或围腰佩戴，也可手持切换长短，适合不同散步方式。
cushioned-dog-harness|宠物胸背带|双层软垫犬用胸背带|双层氯丁橡胶作软垫，胸前和背部共设三个牵引挂点，颈围与胸围均可调节。
waterproof-dog-collar|宠物项圈|防水日用犬项圈|扁平带身表面柔软，可擦洗，适合雨天散步或容易沾泥的户外活动。
waterproof-dog-leash|宠物牵引绳|双端挂扣防水犬牵引绳|柔软带身沾泥后可擦洗，两端均有挂扣，便于切换牵引长度。
poop-bag-carrier|宠物外出用品|旋盖宠物清洁袋盒|弹力挂带可固定到牵引绳或手提包，旋开上盖即可换袋，附一卷清洁袋。
"""),
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed-dir", type=Path, help="Directory with archived pet-HOST.json feeds")
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--verify", action="store_true")
    collect(parser.parse_args())
