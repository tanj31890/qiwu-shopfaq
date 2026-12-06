"""Append curated products and variant rows from four official storefronts.

Use --feed-dir for archived products.json responses named HOST.json.
Use --verify to compare the installed store snapshots with those responses.
"""
import argparse
from collections import Counter
import hashlib
from html import unescape
import json
from pathlib import Path
import re
import runpy
import subprocess

BASE = Path(__file__).resolve().parent
product_record = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]
FILES = ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")


def select_rows(prefix, host, vendor, brand, cards, feed):
    products = {product["handle"]: product for product in feed["products"]}
    rows = {}
    for line in cards.strip().splitlines():
        handle, category, title, summary = line.split("|")
        product = products[handle]
        if product["vendor"] != vendor:
            raise ValueError(f"Unexpected vendor for {host}/{handle}")
        record = product_record(product, prefix, brand, host, category, product_facts(prefix, product))
        if record is None or len(record["variants"]) != len(product["variants"]):
            raise ValueError(f"Incomplete listing for {host}/{handle}")
        options = [option for option in sorted(product["options"], key=lambda item: item["position"])
                   if option["values"] != ["Default Title"]]
        labels = [option_label(prefix, option["name"]) for option in options]
        if len(set(labels)) != len(labels):
            raise ValueError(f"Conflicting option names for {host}/{handle}")
        for row, original in zip(record["variants"], product["variants"]):
            attrs = {label: original[f"option{option['position']}"]
                     for label, option in zip(labels, options) if original.get(f"option{option['position']}")}
            if (row["id"] != f"RETAIL-{prefix}-{original['id']}" or
                    tuple(row["attributes"].values()) != tuple(attrs.values()) or
                    row["sku"] != original.get("sku") or row["available"] != original["available"]):
                raise ValueError(f"Source variant mismatch for {host}/{handle}: {original['id']}")
            row["attributes"] = attrs
        if record["id"] in rows:
            raise ValueError(f"Duplicate product for {host}/{handle}")
        rows[record["id"]] = (record, title, summary)
    return rows


def option_label(prefix, name):
    if prefix == "eaglecreek" and name.endswith((" (Color)", ") Color")):
        return "颜色"
    labels = {"Color": "颜色", "Size": "尺码" if prefix == "tenlittle" else "尺寸",
              "Style": "款式", "Title": "款式", "Amount": "数量"}
    return labels.get(name, name)


def product_facts(prefix, product):
    if prefix == "eaglecreek":
        capacity = re.search(r"(\d+)\s*L\b", product["title"])
        return {"品牌标示容量": f"{capacity[1]} L"} if capacity else {}
    if prefix != "yamazaki":
        return {}
    body = unescape(product["body_html"])
    facts = {}
    size = re.search(r"\bL ([\d.]+) x W ([\d.]+) x H ([\d.]+) inches", body)
    if size:
        facts["长 × 宽 × 高"] = " × ".join(size.groups()) + " 英寸"
    material = re.search(r"<li>\s*Material:\s*([^<]+)</li>", body)
    materials = {"Steel": "钢", "Steel + Wood": "钢和木材", "Steel + Bamboo": "钢和竹材"}
    if material and material[1].strip() in materials:
        facts["材质"] = materials[material[1].strip()]
    mounting = re.search(r"<li>\s*Mounting\s*-\s*Freestanding", body)
    if mounting:
        facts["摆放方式"] = "落地独立摆放"
    return facts


def collect(args):
    paths = [args.output_dir / filename for filename in FILES]
    products, names, summaries = [json.loads(path.read_bytes()) for path in paths]
    installed = {product["id"]: product for product in products}
    rows = {}
    for prefix, host, vendor, brand, cards in SOURCES:
        raw = (args.feed_dir / f"{host}.json").read_bytes() if args.feed_dir else subprocess.check_output(
            ["curl.exe", "-fsSL", "--max-time", "45", f"https://{host}/products.json?limit=250"])
        selected = select_rows(prefix, host, vendor, brand, cards, json.loads(raw))
        print(prefix, len(selected), "products", sum(len(row["variants"]) for row, _, _ in selected.values()),
              "variants", "feed SHA256", hashlib.sha256(raw).hexdigest())
        rows.update(selected)
    for key, (record, title, summary) in rows.items():
        if key in installed:
            if (installed[key], names[key], summaries[key]) != (record, title, summary):
                raise ValueError(f"Existing snapshot differs for {key}")
        elif args.verify:
            raise ValueError(f"Missing curated product {key}")
        else:
            products.append(record)
            names[key] = title
            summaries[key] = summary
    if args.verify:
        prefixes = tuple(f"RETAIL-{prefix}-" for prefix, *_ in SOURCES if prefix != "yamazaki")
        if {key for key in installed if key.startswith(prefixes)} != {key for key in rows if key.startswith(prefixes)}:
            raise ValueError("Unexpected product IDs in installed snapshot")
    else:
        for path, data in zip(paths, (products, names, summaries)):
            line_ending = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=line_ending) as output:
                output.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(Counter(row["category"] for row, _, _ in rows.values()))


SOURCES = (
    ("tenlittle", "www.tenlittle.com", "Ten Little", "Ten Little", """
varsity-mid-tops|儿童运动鞋|Varsity 撞色中帮童鞋|双拼配色搭配运动风中帮鞋身，宽鞋头为脚趾活动留出空间，鞋底采用零落差设计。
eco-corduroy-sneakers|儿童运动鞋|Eco 拼色灯芯绒童鞋|拼色鞋面使用再生棉灯芯绒，鞋底用料包含天然橡胶。
mini-mary-janes|儿童玛丽珍鞋|Mini 蝴蝶结玛丽珍学步鞋|为刚开始走路的儿童设计，鞋身轻而灵活，鞋面蝴蝶结可以取下。
cozy-suede-sneakers|儿童运动鞋|Cozy 绒面保暖童鞋|以人造绒毛作内里，供天气转凉时日常穿用，宽鞋头搭配零落差鞋底。
volt-high-tops|儿童运动鞋|Volt 撞色高帮童鞋|高帮运动鞋以对比色突出鞋身层次，沿用 TenForm 的宽鞋头与零落差结构。
everyday-original-neon-glow|儿童运动鞋|Everyday Originals 霓虹夜光童鞋|这版 Everyday Originals 以霓虹色和夜光细节区分，鞋底仍是零落差设计。
centre-court-sneakers|儿童运动鞋|Centre Court 网球风童鞋|以经典网球鞋为造型参考，鞋面线条简洁，采用宽鞋头和零落差鞋底。
motionx-sneakers|儿童运动鞋|MotionX 轻量透气童鞋|这款鞋面向跑跳等活动，鞋体主打轻量和透气，并考虑活跃穿用中的保护。
duoknit-sneakers|儿童运动鞋|DuoKnit 透气童鞋|轻量透气的日常童鞋，宽鞋头留出活动空间，鞋床前后为零落差。
eco-canvas-mary-janes|儿童玛丽珍鞋|Eco Canvas 再生棉帆布玛丽珍鞋|这款轻量玛丽珍鞋使用再生棉帆布和天然橡胶，保留经典鞋型。
furry-high-top|儿童运动鞋|Furry 全绒里高帮童鞋|高帮鞋内侧使用柔软人造绒毛，适合天气较冷时穿用。
everyday-high-top|儿童运动鞋|Everyday 日常高帮童鞋|街头风高帮轮廓用于日常活动，采用宽鞋头与零落差的 TenForm 结构。
chelsea-boots|儿童短靴|Chelsea 儿童切尔西短靴|日常和较正式场合皆可搭配的切尔西靴型，鞋头宽，鞋床采用零落差轮廓。
retro-suede-sneakers|儿童运动鞋|Retro 复古人造绒面运动鞋|复古运动鞋使用人造绒面，鞋身按儿童日常活动和便捷穿脱设计。
eco-canvas-sneakers|儿童运动鞋|Eco Canvas 再生棉帆布运动鞋|日常鞋款以再生棉帆布搭配天然橡胶，主打轻量与透气。
velvet-ballet-flats|儿童玛丽珍鞋|Velvet 丝绒芭蕾平底鞋|以芭蕾鞋作轮廓参考，采用柔软丝绒风格，可搭配日常服装和庆典服装。
splash-sandals|儿童凉鞋|Splash 包头可调节凉鞋|供暖天和涉水活动穿用，包头鞋型搭配承托后跟的鞋杯，松紧可调。
snow-boots|儿童雪地靴|Snow 防水保暖童靴|品牌将这款定位为防水、带保温层的冬季靴，鞋床采用零落差结构。
everyday-original-all-black|儿童运动鞋|Everyday Originals 全黑童鞋|全黑配色的 Everyday Originals，采用 TenForm 宽鞋头和零落差结构，便于搭配校服。
rain-boots|儿童雨靴|Rain 轻量儿童雨靴|供雨天日常外出穿用，靴型强调轻量，鞋头留有较宽的脚趾空间。
mary-janes|儿童玛丽珍鞋|Mary Janes 经典玛丽珍童鞋|适用于上学和庆典场合的经典玛丽珍鞋，鞋头按脚形加宽，采用零落差鞋底。
first-walkers|儿童学步鞋|First Walkers 轻量学步鞋|为刚开始走路的儿童设计，鞋体柔韧，并把便捷穿脱和脚部固定作为设计重点。
everyday-original|儿童运动鞋|Everyday Originals 儿童日常运动鞋|品牌的常规日常运动鞋，以宽脚趾轮廓和前后零落差为 TenForm 主要特点。
everyday-baby-booties|婴儿软底鞋|Everyday 有机棉婴儿软鞋|以 GOTS 认证有机棉制作，无缝结构柔软可弯折。
sherpa-baby-booties|婴儿软底鞋|Sherpa 绒面婴儿软鞋|手工缝制的婴儿软鞋，搭配再生绒面、再生摇粒绒内里和经 GOTS 认证的有机棉。
recycled-backpack-12|儿童书包|Recycled 儿童轻量背包|为儿童设计的轻量背包，品牌标明面料为再生纺织材料。
right-insole|儿童鞋垫|Ten Little 右脚单片鞋垫|这一商品为右脚单片鞋垫，可按官网列出的尺码选择。
left-insole|儿童鞋垫|Ten Little 左脚单片鞋垫|这一商品为左脚单片鞋垫，可按官网列出的尺码选择。
"""),
    ("eaglecreek", "www.eaglecreek.com", "Eagle Creek", "Eagle Creek", """
migrate-duffel-90l|旅行装备袋|Migrate 90 L 大开口装备袋|大开口方便装入体积较大的装备，外层面料抗泼水，品牌标示容量为 90 L。
pack-it-reveal-multi-shoe-cube|旅行鞋袋|Pack-It Reveal 多双鞋收纳包|定型再生面料可清洗，内部隔板可把分开装入的鞋子隔开。
no-matter-what-90l-duffel-bag|旅行装备袋|No Matter What 90 L 旅行装备袋|90 L 规格可用于收纳雪鞋、涉水裤或全家的沙滩装备等大件物品。
no-matter-what-60l-duffel-bag|旅行装备袋|No Matter What 60 L 旅行装备袋|60 L 规格面向周末露营或需要携带较多器材的一日行程。
no-matter-what-40l-duffel-bag|旅行装备袋|No Matter What 40 L 旅行装备袋|这款为系列 40 L 规格，适合提前装好应急物资或越野跑装备待用。
cargo-hauler-xt-32-wheeled-duffel|带轮装备袋|Cargo Hauler XT 32 英寸带轮装备袋|品牌型号标示为 32 英寸、120 L，面向携带成套装备的行程。
cargo-hauler-xt-29-wheeled-duffel|带轮装备袋|Cargo Hauler XT 29 英寸带轮装备袋|品牌型号标示为 29 英寸、90 L，采用带轮装备袋结构。
cargo-hauler-xt-wheeled-21-5-international-carry-on-duffel|带轮装备袋|Cargo Hauler XT 21.5 英寸带轮装备袋|品牌型号标示为 21.5 英寸、32 L，是该系列容量较小的带轮旅行装备袋。
cargo-hauler-box-65l|旅行收纳箱|Cargo Hauler 65 L 堆叠装备箱|65 L 装备箱的顶底使用压模成型结构，可较稳妥地堆叠收纳。
cargo-hauler-60l-duffel-bag|旅行装备袋|Cargo Hauler 60 L 旅行装备袋|这款 60 L 旅行袋在这一代更换为再生面料。
cargo-hauler-130l-rolling-duffel|带轮装备袋|Cargo Hauler 130 L 带轮旅行袋|这一款提供 130 L 容量，面向需要携带大量装备的长程旅行。
no-matter-what-120l-rolling-duffel|带轮装备袋|No Matter What 120 L 带轮旅行袋|120 L 是该系列容量最大的规格，用于集中运送成套旅行装备。
tour-lite-travel-pack-38l|旅行背包|Tour Lite 38 L 旅行背包|38 L 是 Tour Lite 的较大款，面向希望把行李集中在一个背包里的旅行。
tour-lite-travel-pack-28l|旅行背包|Tour Lite 28 L 旅行背包|28 L 规格适合以一个小背包收纳长周末所需衣物和随身用品。
pack-it-gear-small-pouch|旅行零件包|Pack-It Gear S 装备收纳包|小号 Gear 收纳包面向不易折叠的配件和硬质器材，方便归拢在行李里散放的小物。
pack-it-gear-medium-pouch|旅行零件包|Pack-It Gear M 装备收纳包|中号 Gear 收纳包可把硬质配件集中放置，与行李中的衣物分开。
pack-it-gear-dopp-kit|旅行洗漱包|Pack-It Gear 洗漱包|Gear 系列洗漱包可集中装入剃须用品和其他个人护理物件。
pack-it-gear-extra-small-packing-cube|旅行零件包|Pack-It Gear XS 硬质配件收纳包|特小号 Gear 整理包适用于急救小物以及其他小体积硬质配件。
ranger-backpack-26l|旅行背包|Ranger 26 L 日行背包|26 L 背包可为换穿衣物、饮水和电子设备留出空间，适合一日游。
ranger-backpack-16l|旅行背包|Ranger 16 L 日行背包|16 L 规格面向短途轻徒步和城市出行，用来携带基本用品。
ranger-water-bottle-sling|旅行水壶包|Ranger 斜挎水壶包|独立的斜挎水壶包，品牌标示可装最多 32 美制液体盎司的水壶。
tarmac-26-in-luggage|拉杆箱|Tarmac 四轮拉杆箱（26 英寸）|这种混合结构兼顾硬壳的结构强度和软式滚轮箱的取放形式，标示容量 65 L。
tarmac-29-in-luggage|拉杆箱|Tarmac 四轮拉杆箱（29 英寸）|系列 95 L 大尺寸，面向需要较多装载空间的托运行李。
tarmac-carry-on|拉杆箱|Tarmac 四轮拉杆箱（22 英寸）|这款 36 L 四轮拉杆箱把硬式与软式行李箱的设计做了结合。
origin-series-leather-luggage-tag|行李牌|Origin Series 真皮细节行李牌|Origin 系列行李牌带真皮细节，便于在转运行李时辨识自己的箱包。
origin-series-klettersack-travel-backpack|旅行背包|Origin Klettersack 旅行背包|复古轮廓配真皮饰边，主体采用 Cordura RE/COR 再生织物。
origin-series-rolltop-rucksack|旅行背包|Origin 卷口旅行背包|Origin 系列卷口款，主体使用 Cordura RE/COR 再生织物。
stash-rfid-passport-wallet|旅行证件包|Stash RFID 护照收纳夹|设有卡槽、护照位和内部拉链袋，品牌标示有 RFID 屏蔽结构。
undercover-rfid-neck-wallet|旅行证件包|Undercover RFID 颈挂证件包|适合藏在衣服下佩戴，可集中放护照、卡片和现金。
sandman-sleep-mask|旅行眼罩|Sandman 遮光眼罩|这款旅行用眼罩以遮挡环境光为目的，方便在交通工具或临时住宿中休息。
expanse-convertible-85l-29-in|拉杆箱|Expanse 两轮可背拉杆箱（29 英寸）|85 L 箱体除两轮拖行外，还配可藏起的背带和可调背负结构。
packable-tote-bag|折叠旅行包|Packable 折叠托特包|轻质肩背托特可以收折到掌心大小，方便临时取用。
explore-tote-bag|旅行托特包|Explore 分隔托特包|多个内部分隔和拉链袋可协助分类随身物品，外层使用打蜡防撕裂织物。
silicone-bottle-set|旅行分装瓶|硅胶旅行分装瓶三件组|一组三件旅行规格硅胶瓶，用来分装液体和凝胶类洗漱用品。
reflective-luggage-tag|行李牌|反光行李牌|鲜明配色搭配透明资料窗，可置入名片后系于旅行箱包上。
packable-laundry-sack|旅行衣物袋|Packable 折叠旅行洗衣袋|可清洗的轻量袋，用来隔离换洗衣物，闲置时能装进自身拉链袋。
packable-duffel-bag|折叠旅行包|Packable 折叠旅行装备袋|品牌标示重量不足 5 盎司，使用前可收成掌心大小的包，便于放入行李。
pack-it-reveal-slim-cube-set-mmm|旅行收纳包|Pack-It Reveal M 窄型整理包三件组|三个中号细长收纳包可利用带轮行李箱拉杆间的狭窄空间，外侧网面便于看见内装。
pack-it-trifold-toiletry-bag|旅行洗漱包|Pack-It 三折悬挂洗漱包|展开后可悬挂，多种弹性袋和拉链袋帮助固定小件洗漱用品。
pack-it-starter-set|旅行收纳包|Pack-It Starter 衣物整理套装|套装含可压缩衣物夹和折叠板，可整理有领衬衫和偏正式的服装。
pack-it-reveal-slim-cube-m|旅行收纳包|Pack-It Reveal M 窄型整理包|细长中号结构针对行李箱拉杆间的空间，斜开口用于整理内衣和袜子。
pack-it-reveal-shoe-sack|旅行鞋袋|Pack-It Reveal 单双鞋袋|可清洗的定型再生面料鞋袋，用于单独收纳一双鞋，减少鞋底接触其他行李。
pack-it-reveal-garment-folder-l|旅行衣物袋|Pack-It Reveal L 折衣夹|配轻量折叠板和粘扣闭合结构，用来把衬衫等衣服平整压入行李。
pack-it-reveal-expansion-cube-l|旅行收纳包|Pack-It Reveal L 扩容拉链整理包|大号款有扩容拉链和压缩结构，可按衣物体积调整收纳包大小。
pack-it-reveal-cube-xs|旅行收纳包|Pack-It Reveal XS 网面整理包|特小号网面收纳包适合袜子、内衣，斜开口帮助将折叠或卷起的小件留在包内。
pack-it-reveal-cube-set-xssm|旅行收纳包|Pack-It Reveal XS/S/M 网面整理包组|网面便于识别折叠衣物和配件，一组覆盖特小、小、中三个尺寸。
pack-it-reveal-compression-cube-set-sm|旅行收纳包|Pack-It Reveal S/M 网面压缩整理包组|小、中号压缩袋组合，网面便于查找卷起或折叠的衣服。
pack-it-reveal-cube-l|旅行收纳包|Pack-It Reveal L 网面整理包|大号带定型结构，可集中整理衬衫、裤子和毛衣等较大的衣物。
pack-it-reveal-cube-m|旅行收纳包|Pack-It Reveal M 网面整理包|中号带定型结构和网面，可归置衬衫、裤子或半裙，斜开口便于装填。
pack-it-reveal-cube-s|旅行收纳包|Pack-It Reveal S 网面整理包|小号网面款适合较轻薄的小件，便于装袋后快速辨认里面的衣物。
pack-it-reveal-compression-cube-s|旅行收纳包|Pack-It Reveal S 网面压缩整理包|小号压缩拉链包面向衬衫等轻薄衣物，网面方便核对内容。
pack-it-reveal-clean-dirty-cube-m|旅行衣物袋|Pack-It Reveal M 净衣脏衣分隔包|中号可洗收纳包内有隔层，供分装干净衣服与换下的衣服。
pack-it-isolate-quick-trip-xs|旅行洗漱包|Pack-It Isolate XS 洗漱包|特小号轻量包两侧有独立拉链袋，采用抗泼水的海洋来源再生织物。
pack-it-isolate-shoe-sack|旅行鞋袋|Pack-It Isolate 轻量鞋袋|半定型鞋袋采用可清洗、抗泼水的海洋来源再生面料，用于把鞋与衣物分开。
pack-it-isolate-cube-l|旅行收纳包|Pack-It Isolate L 轻量整理包|大号半定型款方便压入卷起或折叠的厚衣服，可用来收纳毛衣。
pack-it-isolate-clean-dirty-cube-m|旅行衣物袋|Pack-It Isolate M 净衣脏衣分隔包|轻量半定型款内有隔层，可分类收纳干净衣服和换下来的衣服。
pack-it-e-tools-organizer-pro|旅行电子配件包|Pack-It E-Tools Pro 数码配件包|内部弹力网袋和拉链袋适合充电线、耳机、转接头和笔等配件。
pack-it-e-tools-organizer-mini|旅行电子配件包|Pack-It E-Tools Mini 数码配件包|紧凑小包的弹力网袋和固定带可分开束好耳机、线材或小型充电宝。
pack-it-e-tools-laptop-sleeve-12-in|电脑内胆包|Pack-It E-Tools 12 英寸电脑内胆包|12 英寸电脑套的柔软绒内里背后有缓冲衬层，用于携带设备时隔开其他行李。
pack-it-e-tools-laptop-sleeve-14-in|电脑内胆包|Pack-It E-Tools 14 英寸电脑内胆包|14 英寸款延用绒面与缓冲内衬组合，适合装入其他旅行箱包一起携带。
pack-it-dry-cube-m|旅行防水袋|Pack-It Dry M 焊接缝收纳包|以焊接接缝搭配再生 TPU 聚酯面料，可应对持续降雨或袋中少量液体溢出。
pack-it-dry-pouch-s|旅行防水袋|Pack-It Dry S 证件防泼水袋|小袋可放护照或手机，接缝为焊接结构，品牌明确此款不用于浸水。
pack-it-travel-compression-sack-bags|旅行衣物袋|Pack-It 旅行衣物压缩袋中大号组|增强尼龙结构的中大号压缩袋，通过排出余留空气减少厚衣物占用行李空间。
exhale-neck-pillow|旅行颈枕|Exhale 充气旅行颈枕|充气后可在旅途中承托颈部，枕体使用亲肤表面，用毕可放回小收纳袋。
"""),
    ("gir", "gir.co", "GIR.co", "GIR", """
5-piece-spatula-set|烹饪刮刀套装|红色刮刀五件组|同组五把为品牌标志红色，方便在搅拌碗、锅具和烘焙项目间分配使用。
3-piece-spoonula-set|烹饪刮刀套装|Spoonula 勺形刮刀三件组|三种尺寸把舀取和刮拌合为一件工具，其中 Ultimate 尺寸可用于翻拌、盛舀主菜。
ultimate-tool-bundle|烹饪工具套装|Ultimate 厨房工具四件组|GIR 的 Ultimate 系列四件组合，一套搭配四把工具。
collapsible-colander-steamer|厨房滤篮|可折叠滤水蒸篮|展开兼作冲洗滤篮和蒸篮，折平后高度低于 1.5 英寸，便于收进厨柜。
spaghetti-spoon|面条勺|九齿意面漏勺|勺边有九根拨齿，勺面较深，中部小孔滤水时仍可托住小块通心粉。
quad-chopper|碎肉铲|Quad 四叶碎肉铲|用于在锅中分散牛、火鸡等绞肉，同时翻拌或刮锅底的硅胶工具。
gir-suction-lid-set|保鲜盖|硅胶吸附保鲜盖套装|吸附式盖子把常用碗变成简易收纳容器，页面列出了可选尺寸和配色。
baking-mat|烘焙垫|可重复使用硅胶烘焙垫|薄而柔韧的硅胶垫可铺烤盘重复利用，作为烘焙烤纸的替代品。
2-piece-flip-set|锅铲|Flip 翻面铲两件组|同组两个尺寸都采用有支撑力且柔韧的铲面，可分别翻动鸡蛋、饼干或小煎饼。
gir-basting-brush-1|烘焙刷|硅胶涂酱刷|刷毛有适中柔韧度，可给派皮刷蛋液，也可给整排肋排涂酱。
gir-ultimate-mini-flex-mat-set|厨房隔热垫|Flex Mat 隔热垫组|可用在冷热容器下方，有 Ultimate 与 Mini 搭配组及 Mini 四件组。
oven-mitts-set-of-2|烤箱手套|硅胶棉毛圈烤箱手套两件组|一组两只，采用硅胶及棉毛圈面料，用于取放烤箱内的热烤具。
ultimate-turner|锅铲|Ultimate 硅胶平口宽铲|直线形柔韧铲口供左右手推入食物底部，铲体面向较重的食物。
products-3piece-spatula-set|烹饪刮刀套装|三尺寸硅胶刮刀组|组合包含 Ultimate 与 Skinny 等尺寸，较大号可拌面糊，窄型号方便刮取角落。
ultimate-perforated-spoon-spoon|烹饪工具套装|Ultimate 烹饪勺与漏孔勺两件组|深色酱汁等可用烹饪勺搅拌，同组漏孔勺可用来沥水、捞面和装盘。
10piece-best-sellers-set|烹饪工具套装|硅胶厨房工具十件组|组合含十件烹饪工具，可用于搅拌、翻面等不同操作。
ultimate-essentials-set|烹饪工具套装|Ultimate 常用厨房工具三件组|三件组合适合日常厨房操作，其中刮刀可用来刮净容器内壁。
ultimate-bundle|烹饪工具套装|Ultimate 硅胶烹饪工具五件组|五件常用工具配置，用来处理备餐中的搅拌、刮拌等任务。
kids-straw|随行吸管|儿童尺寸硅胶吸管|以品牌标示的铂金硅胶制作，可用于牛奶、橙汁或奶昔等饮品。
tongs|食物夹|不锈钢尼龙头食物夹|以 316 不锈钢作夹身，配尼龙夹头，便于在不粘锅表面翻面和取放。
whisk|打蛋器|硅胶柄不锈钢打蛋器|十二根张紧的不锈钢丝用于搅打起泡，手柄外侧为硅胶。
spoonula|硅胶刮刀|Spoonula 硅胶勺形刮刀|凹勺面方便舀取和转移，刮刀式边缘可刮过器皿内侧。
ladle|汤勺|柔边硅胶汤勺|勺斗边缘能贴近锅壁与角落，另有适合向外倾倒的勺口设计。
spoon|烹饪勺|硅胶烹饪勺|硅胶勺可伸到锅底，用于搅拌和刮取酱汁。
flip|锅铲|Flip 硅胶薄边翻面铲|铲缘做薄，便于滑到荷包蛋、薄饼或鱼肉这类易碎食物下面。
spatula|硅胶刮刀|一体成型硅胶刮刀|一体成型的铂金固化硅胶刮刀，可用于搅拌和刮净碗壁。
"""),
    ("yamazaki", "theyamazakihome.com", "Yamazaki Home", "Yamazaki Home", """
tosca-bread-box-vertical|面包储物盒|Tosca 竖式钢制面包盒|以钢质箱体在台面收纳多条面包，可把烘焙食品集中起来。
tower-rolling-shoe-rack|鞋架|Tower 双层带轮鞋架|两层鞋架可以滑到边柜或衣柜底部，便于利用低矮的剩余空间。
tower-storage-rack-67-inch|组合置物架|Tower 67 英寸多用途置物架|钢架设有预钻孔，五层搁板可在九个位置之间安装。附十个挂钩、十八片孔位遮盖贴和内六角扳手。
tower-storage-rack-35-inch|组合置物架|Tower 35 英寸多用途置物架|钢架设有预钻孔，三层搁板可在五个位置之间安装。附五个挂钩、十二片孔位遮盖贴和内六角扳手。
tower-expandable-cutlery-storage-organizer|抽屉分隔盒|Tower 伸缩餐具分隔盒|为餐具抽屉设计，可调整占用空间，也可拿来归置书桌抽屉的小件。
tower-rolling-five-tier-shoe-rack|鞋架|Tower 五层移动鞋架|五层鞋位下装有轮子，便于清扫时挪开，另有可夹装的挂钩。
tower-under-sink-rack|橱柜置物架|Tower 水槽下滑篮收纳架|利用水槽或橱柜下方空间，以滑动收纳篮放调料等物件。
frame-3-tier-expandable-shoe-rack|鞋架|Frame 三层伸缩叠放鞋架|鞋架可横向伸缩，按品牌说明最多叠放两组，利用竖向空间增加鞋位。
rin-paper-towel-dispenser|厨房纸巾架|Rin 木盖抽取式厨房纸盒|钢制盒身配木盖，抽纸开口供在台面或餐桌取用。
tower-slim-rolling-wagon|窄缝收纳推车|Tower 四层窄型置物推车|四层细长推车可给调味品、清洁用品或零散物件腾出竖向空间。
tower-square-lazy-susan|厨房旋转收纳盘|Tower 方形旋转收纳盘|托盘可转一整圈，底部防滑并设置较高侧边，便于从后方取物。
tower-rolling-printer-rack|组合置物架|Tower 带轮打印机架|置物架设有把手和轮子，方便移动打印机或清扫底部空间。
tower-controller-stand-wood|游戏手柄收纳架|Tower 三层木纹手柄架|三层手柄位各自可调整，并可绕中杆旋转，适合集中放常用手柄。
rin-jewelry-and-accessory-trays|首饰收纳盘|Rin 首饰与配件托盘|多用托盘适合在卧室归置饰品，也可摆放洗漱用品等日常小物。
tower-video-game-storage-cabinet|游戏设备收纳柜|Tower 游戏主机与手柄收纳柜|可把游戏主机放在下部，同时集中归置随用的手柄。
tower-three-tier-cabinet-storage-rack|橱柜置物架|Tower 三层橱柜置物架|下方两层可在十一个位置之间调节，适配烤盘或锅具的高度。品牌标示每层约承重 22 磅，附三个挂钩和内六角扳手。
tower-two-tier-hideaway-storage-cart|窄缝收纳推车|Tower 双层遮挡式收纳推车|前方能遮住收纳内容，下方轮子便于将小车推进其他位置。
tower-expandable-refrigerator-riser-shelf|冰箱置物架|Tower 可伸缩可调高冰箱隔架|可改变宽度和架层高度，给冰箱里的保鲜盒、奶酪等增添储位。
tower-four-tier-slim-spice-rack|调味料收纳架|Tower 四层窄型调料架|窄型四层架供不同调味罐竖向归类，减少台面和柜内的零散摆放。
tower-utensil-thin-cutting-board-holder|厨具收纳架|Tower 厨具与薄砧板组合架|一个台面架留出摆放厨具和薄砧板的位置，适合把常用工具集中在一起。
tower-countertop-rack-with-drawer|台面收纳架|Tower 带抽屉台面电器架|上方可摆小型厨房电器，抽屉可收茶包、糖或咖啡滤纸。
tower-bread-box-wide|面包储物盒|Tower 宽型台面面包盒|加宽的内部空间适合集中放不同面包和糕点，减少台面零散包装。
tower-two-tier-sliding-drawer-seasoning-rack|调味料收纳架|Tower 双层滑动抽屉调味架|底层抽屉可放食用油和醋等瓶子，供灶旁调料分层收纳。
tower-under-sink-storage-rack|锅具收纳架|Tower 可调隔栏锅盖架|架内隔栏可调整，便于分开放置平底锅与锅盖。
tower-sponge-and-bottle-holder|水槽海绵架|Tower 海绵与洗涤剂瓶架|开放钢架可同时归拢海绵、洗刷工具和洗洁精瓶。
tower-round-cutting-board-stand|厨具收纳架|Tower 圆形砧板立架|给容易滚动的圆砧板或圆托盘提供专用站立位置，方便拿取。
tower-bread-box-with-cutting-board-lid|面包储物盒|Tower 带砧板盖面包盒|可拆竹盖兼作砧板，盒身用于集中收纳面包和烘焙食品。
tower-stacked-jewelry-box|首饰收纳盒|Tower 四层旋出式首饰盒|四个收纳层可旋出，用来分放首饰及其他小配件。
tower-faucet-hanging-sponge-caddy|水槽海绵架|Tower 水龙头悬挂海绵篮|悬挂结构用于收纳水槽旁刷洗用品，篮体结构方便用后沥水。
tower-magnetic-paper-towel-holder|厨房纸巾架|Tower 磁吸厨房卷纸架|利用磁吸安装在合适的冰箱外壁等位置，随手可取厨房卷纸。
"""),
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--verify", action="store_true")
    collect(parser.parse_args())


