"""Collect Chinese bedding, tableware and lighting cards from official Shopify feeds."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

BASE = Path(__file__).resolve().parent
FILES = ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")
product_record = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]

OPTION_LABELS = {
    "color": "颜色", "size": "尺寸", "style": "款式", "title": "款式",
    "glaze": "釉色", "pack size": "包装数量", "support": "支撑度",
    "fill": "填充物", "weight": "厚暖程度", "model": "型号",
    "finish": "表面处理", "shade finish": "灯罩饰面", "shade": "灯罩样式",
    "shade color": "灯罩颜色", "size (in)": "尺寸（英寸）",
    "shade size (in)": "灯罩尺寸（英寸）", "disc size (in)": "圆盘尺寸（英寸）",
    "globe size (in)": "灯球尺寸（英寸）", "ring size (in)": "圆环尺寸（英寸）",
    "add pinup kit": "壁挂配件", "wood post": "木质灯柱", "tray finish": "托盘饰面",
    "lamp and canopy": "灯具与顶盖", "lamp + canopy": "灯具与顶盖",
    "led puck": "LED 灯模块", "base finish": "底座饰面", "canopy finish": "顶盖饰面",
    "shades": "灯罩组合", "stem + canopy": "吊杆与顶盖", "disc finish": "圆盘饰面",
    "diffuser finish": "扩散罩饰面", "interior finish": "内壁饰面", "exterior finish": "外壁饰面",
    "arm finish": "灯臂饰面", "lamps": "灯球组合", "cord + canopy": "吊线与顶盖",
    "leather handle": "皮革提手", "body finish": "灯体饰面", "lamp finish": "灯具饰面",
    "suspension belt": "悬吊带", "leg finish": "支脚饰面", "color temperature": "色温",
}


def load_feed(host, pages, feed_dir):
    products = {}
    for page in range(1, pages + 1):
        filename = f"{host}{f'.{page}' if page > 1 else ''}.json"
        if feed_dir:
            raw = (feed_dir / filename).read_bytes()
        else:
            url = f"https://{host}/products.json?limit=250&page={page}"
            raw = subprocess.check_output(["curl.exe", "-fsSL", "--max-time", "45", url])
        print(filename, "SHA256", hashlib.sha256(raw).hexdigest())
        for product in json.loads(raw)["products"]:
            previous = products.setdefault(product["handle"], product)
            if previous["id"] != product["id"]:
                raise ValueError(f"Conflicting products for {host}/{product['handle']}")
    return products


def make_record(product, prefix, brand, host, category):
    handle = product["handle"]
    if not re.fullmatch(r"[a-z0-9_-]+", handle):
        raise ValueError(f"Unexpected handle {host}/{handle}")
    # The shared Shopify builder accepts only hyphens. Pablo's published handles can
    # contain underscores, so retain the original spelling for the source link.
    record = product_record({**product, "handle": handle.replace("_", "-")},
                            prefix, brand, host, category, {})
    if not record or len(record["variants"]) != len(product["variants"]):
        raise ValueError(f"Incomplete official product {host}/{handle}")
    record["url"] = f"https://{host}/products/{handle}"
    options = [option for option in sorted(product["options"], key=lambda option: option["position"])
               if option["values"] != ["Default Title"]]
    labels = [OPTION_LABELS[option["name"].casefold()] for option in options]
    if len(set(labels)) != len(labels):
        raise ValueError(f"Conflicting attributes for {host}/{handle}")
    combinations = set()
    for variant, original in zip(record["variants"], product["variants"]):
        values = tuple(original[f"option{option['position']}"] for option in options)
        if (not all(values) or values in combinations or
                variant["id"] != f"RETAIL-{prefix}-{original['id']}" or
                variant["sku"] != original.get("sku") or variant["available"] != original["available"]):
            raise ValueError(f"Unexpected variant for {host}/{handle}/{original['id']}")
        variant["attributes"] = dict(zip(labels, values))
        combinations.add(values)
    return record


def collect(args):
    paths = [args.output_dir / filename for filename in FILES]
    products, names, summaries = [json.loads(path.read_bytes()) for path in paths]
    installed = {product["id"]: product for product in products}
    used_names = set(names.values())
    used_variants = {variant["id"] for product in products for variant in product["variants"]}
    categories = Counter()
    added = 0
    for prefix, host, brand, pages, cards in SOURCES:
        feed = load_feed(host, pages, args.feed_dir)
        selected = {}
        for line in cards.strip().splitlines():
            handle, category, name, summary = line.split("|")
            product = feed[handle]
            vendor = product["vendor"].strip()
            if vendor != brand and not (prefix == "pablo" and vendor.startswith("by ")):
                raise ValueError(f"Unexpected vendor {vendor} for {host}/{handle}")
            record = make_record(product, prefix, brand, host, category)
            key = record["id"]
            if key in selected:
                raise ValueError(f"Duplicate product {key}")
            selected[key] = record
            if key in installed:
                if (installed[key], names[key], summaries[key]) != (record, name, summary):
                    raise ValueError(f"Existing snapshot differs for {key}")
            elif args.verify:
                raise ValueError(f"Missing product {key}")
            else:
                variant_ids = {variant["id"] for variant in record["variants"]}
                if name in used_names or used_variants & variant_ids or len(variant_ids) != len(record["variants"]):
                    raise ValueError(f"Duplicate name or variant ID for {key}")
                products.append(record)
                names[key] = name
                summaries[key] = summary
                used_names.add(name)
                used_variants.update(variant_ids)
                added += 1
            categories[category] += 1
        if args.verify and {key for key in installed if key.startswith(f"RETAIL-{prefix}-")} != set(selected):
            raise ValueError(f"Unexpected products for {brand}")
        print(brand, len(selected), "products", sum(len(row["variants"]) for row in selected.values()), "variants")
    if added:
        for path, data in zip(paths, (products, names, summaries)):
            line_ending = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=line_ending) as output:
                output.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(dict(sorted(categories.items())))


SOURCES = (
    ("brooklinen", "brooklinen.com", "Brooklinen", 2, """
dreamweave-micro-waffle-duvet-set|被套套装|Dreamweave 微华夫格棉质被套组|细小华夫格以纯棉织成，经过成衣水洗，边缘配同色斜纹带。
dreamweave-micro-waffle-duvet-cover|被套|Dreamweave 微华夫格棉被套|棉布织出细小华夫格肌理，再经成衣水洗，边缘保留同色斜纹饰带。
super-fluff-oversized-throw-blanket|家居盖毯|Super Fluff 加大长绒盖毯|加大版选用长绒人造毛面料，可在沙发或床上盖用。
colorblock-patchwork-quilt|床罩|Colorblock 撞色拼布床罩|纯棉外层做成多色拼布，布面带条纹肌理，内部填充聚酯纤维。
essential-sheet-set|床单套装|Essential 长绒棉床单套装|长绒棉经纬按一下一上三的方式交织，成品表面平滑并略有光泽。
sherpa-lumbar-pillow-cover|装饰抱枕套|Sherpa 人造羊羔绒腰枕套|聚酯人造绒枕套采用外露拉链，内芯可另配。
super-fluff-pillow-cover|装饰抱枕套|Super Fluff 人造长绒抱枕套|枕套和同系列盖毯用同一种长绒人造毛织物。
super-fluff-throw-blanket|家居盖毯|Super Fluff 人造长绒盖毯|人造毛的绒毛较长，手感蓬松，适合平时搭在沙发上取用。
modern-heritage-quilt-set|床罩套装|Modern Heritage 菱格绗缝床罩套装|一件床罩配两件枕套，棉面上的菱形格用波浪形线迹绗出。
modern-heritage-quilted-sham-set|装饰枕套|Modern Heritage 菱格绗缝装饰枕套组|两件绗缝枕套都用棉面和聚酯纤维填充层，配隐藏拉链。
modern-heritage-quilt|床罩|Modern Heritage 波纹线迹菱格床罩|波浪线迹与菱格叠在一起，纯棉表层下方是轻量聚酯填充。
pop-check-duvet-set|被套套装|Pop Check 色织大格被套组|纯棉色织大格带微皱肌理，套装包含一件被套和两只枕套。
pop-check-sham-set|装饰枕套|Pop Check 色织大格装饰枕套两件组|两件装的纯棉枕套采用色织大格，布面有微皱感。
washed-velvet-quilt|床罩|Washed Velvet 水洗绒面床罩|正面是细软的起绒面，翻面可接触较清爽的平纹棉布。
washed-velvet-sham-set|装饰枕套|Washed Velvet 水洗绒面装饰枕套组|这对枕套外侧结合起绒表面与清爽的平纹织物。
down-alternative-pillow-insert|装饰枕芯|再生微凝胶装饰枕芯|填充再生聚酯微凝胶，外包棉缎，有方枕和腰枕尺寸。
tufted-cotton-bath-mat|浴室地垫|Tufted 割绒棉浴室地垫|纯棉割绒表面较厚，底面用热熔乳胶做防滑处理。
dreamweave-waffle-pillow-cover|装饰抱枕套|Dreamweave 华夫格信封式抱枕套|立体华夫格织面配信封式开口，另配内芯后使用。
cotton-velvet-pillow-cover|装饰抱枕套|Cotton Velvet 水洗棉绒抱枕套|纯棉绒布经染色与成衣水洗，外露银色拉链方便拆取。
multi-stripe-knit-throw|家居盖毯|Multi Stripe 多色条纹针织盖毯|条纹盖毯使用纯棉针织，边缘能看到毯边线迹。
heritage-wool-bed-blanket|家居盖毯|Heritage 色织纯羊毛床毯|纯羊毛按 385 克每平方米制作，经过预缩和毡化处理，边缘有锁边线迹。
chunky-waffle-knit-throw-blanket|家居盖毯|Chunky Waffle 粗织华夫格盖毯|纯棉面料织成有明显凹凸感的华夫格，采用纯色设计。
sunwashed-check-bed-blanket|家居盖毯|Sunwashed 低饱和格纹棉床毯|低饱和度格纹搭配纯棉布，可按品牌护理说明机洗。
dandelion-lumbar-pillow-cover|装饰抱枕套|Dandelion 蒲公英双面腰枕套|棉织物正面丝网印蒲公英，背面用细条纹，开口装奶油色拉链。
ribbed-cotton-tencel-bath-towels-set-of-2|浴巾|Ribbed 棉与天丝条纹浴巾两条装|浴巾采用 77% 土耳其棉与 23% TENCEL™ 混纺，表面织有纵向凸纹。
ribbed-cotton-tencel-hand-towels-set-of-2|擦手巾|Ribbed 棉与天丝擦手巾两条装|这对擦手巾用土耳其棉与 TENCEL™ 混纺，布面保留立体肋纹。
luxe-duvet-set|被套套装|Luxe Sateen 长绒棉缎被套组|被套与枕套采用长绒棉缎纹织物，表面带自然光泽。
luxe-pillowcases|枕套|Luxe Sateen 长绒棉缎枕套|日常枕套选用纯长绒棉，缎纹让枕面触感平滑。
luxe-flat-sheet|床单|Luxe Sateen 长绒棉缎平床单|平铺床单采用纯长绒棉缎纹布，可与同系列床笠分别选购。
luxe-fitted-sheets|床笠|Luxe Sateen 长绒棉缎床笠|用于包裹床垫的床笠单品，面料为长绒棉缎纹布。
luxe-duvet-cover|被套|Luxe Sateen 长绒棉缎被套|可单独换洗的长绒棉缎被套，缎纹织面有轻微反光。
luxe-core-sheet-set|床单套装|Luxe Sateen 长绒棉缎床单套装|整组床品采用纯长绒棉缎纹织法，可按官网实际列出的颜色和床型挑选。
plush-bath-mat|浴室地垫|Plush 平织镶边浴室地垫|浴垫表面主打柔软吸水，边沿用扁平织边收口。
linen-shower-curtain|浴帘|Linen 肌理亚麻浴帘|亚麻浴帘有自然纹理，适合浴室需要轻薄布帘的位置。
super-plush-shorty-robe|浴袍|Super-Plush 土耳其棉短浴袍|短下摆浴袍采用 400 克每平方米的零捻爱琴海土耳其棉，正面有口袋。
washed-linen-quilt|床罩|Washed European Linen 水洗亚麻床罩|以认证欧洲亚麻制作，经成衣水洗，适合叠在其他床品上增加一层保暖。
breezeweave-reversible-cotton-comforter-set|薄被套装|Breezeweave 双面棉被和枕套组|Breezeweave 棉被与同系列枕套成组销售，棉被可机洗并直接盖用。
breezeweave-reversible-cotton-comforter|薄被|Breezeweave 双面棉织薄被|正反两面均可朝上，带透气织纹，可直接盖用。
beach-towel|沙滩巾|Brooklinen 带挂环沙滩巾|采用棉织物与夏日风格图案，缝有挂环方便晾挂。
super-plush-hand-towels|擦手巾|Super-Plush 零捻土耳其棉擦手巾|擦手巾采用零捻爱琴海土耳其棉，以蓬松的织面吸水。
super-plush-washcloths|洗脸巾|Super-Plush 零捻土耳其棉小方巾|小方巾用纯爱琴海土耳其棉编织，纱线采用零捻结构。
super-plush-bath-towels|浴巾|Super-Plush 零捻土耳其棉浴巾|常规尺寸的浴巾以纯爱琴海土耳其棉制作，零捻纱形成蓬松织面。
super-plush-bath-sheets|浴巾|Super-Plush 零捻土耳其棉加大浴巾|同系列的加大包身浴巾，也采用纯爱琴海土耳其棉零捻织法。
down-alternative-pillow|睡眠枕|Brooklinen 再生微凝胶睡眠枕|再生聚酯微凝胶作为枕芯填料，品牌列出了几种支撑度可选。
down-pillow|睡眠枕|Brooklinen 加拿大羽绒睡眠枕|系列使用认证加拿大羽绒，选项包含不同枕型尺寸与支撑度的组合。
down-alternative-comforter|被芯|Brooklinen 再生微凝胶被芯|填充再生聚酯微凝胶，可按床铺尺寸和所需保暖程度选择品牌列出的配置。
down-comforter|被芯|Brooklinen 加拿大羽绒被芯|采用认证加拿大羽绒，按季节需求提供三种保暖级别。
reversible-looped-bath-mat|浴室地垫|Reversible 双面条纹毛圈浴室地垫|可翻面使用的条纹浴垫采用 1400 克每平方米的土耳其棉。
washed-classic-core-sheet-set|床单套装|Washed Classic 水洗平纹棉床单套装|平纹棉织物经过水洗，保留清爽感，也带较柔软的日常褶感。
washed-classic-duvet-cover|被套|Washed Classic 水洗平纹棉被套|平纹棉被套以水洗柔化处理，系列还采用对比色双针车线。
washed-linen-pillowcases|枕套|Washed European Linen 水洗亚麻枕套|可替换的日用枕套使用认证欧洲亚麻纤维，水洗后织面保持柔软。
washed-linen-fitted-sheet|床笠|Washed European Linen 水洗亚麻床笠|认证欧洲亚麻织成贴合床垫用的床笠，面料经过水洗。
washed-linen-core-sheet-set|床单套装|Washed European Linen 水洗亚麻床单套装|成套床单使用水洗认证欧洲亚麻，同系列可选多种床型与布色。
flannel-duvet-cover|被套|Brushed Flannel 磨毛棉法兰绒被套|纯棉法兰绒经过磨毛，给床铺增加一层柔软绒感。
flannel-core-sheet-set|床单套装|Brushed Flannel 磨毛棉法兰绒床单套装|整套织物均选用磨毛纯棉法兰绒，适合偏冷季节铺床。
classic-core-sheet-set|床单套装|Classic Percale 清爽平纹棉床单套装|品牌的经典床单组采用平纹棉，面料挺括，触感偏凉爽。
ribbed-matelasse-shams|装饰枕套|Ribbed Matelassé 凸条纹棉装饰枕套|轻量棉织面织成立体条纹，可搭配同系列床铺织物。
woven-checkerboard-duvet-cover|被套|Woven Checkerboard 棉麻棋盘格被套|正面为棉麻混纺棋盘格，背面配较清爽的平纹棉织物。
dreamweave-waffle-bed-blanket|家居盖毯|Dreamweave 华夫格透气棉床毯|立体华夫格做成床铺尺寸，可单独铺盖，也可与其他床品叠用。
micro-waffle-shower-curtain|浴帘|Micro Waffle 细华夫格浴帘|浴帘把较细的华夫格织法用在轻量布面上。
waffle-robe|浴袍|Dreamweave Waffle 蜂巢格浴袍|轻量浴袍采用蜂巢形华夫格织面，凹凸格纹用来吸收水分。
waffle-bath-towels|浴巾|Dreamweave Waffle 华夫格浴巾|品牌用立体华夫格织出浴巾，织法也考虑了洗后保持形状。
"""),
    ("eastfork", "eastfork.com", "East Fork", 2, """
cake-plate-set-la-sirene-sb|餐盘|La Sirène 海蓝釉蛋糕盘四件组|四只蛋糕盘统一使用以明亮海面为配色灵感的 La Sirène 釉色。
side-plate-set-in-la-sirene-sb|餐盘|La Sirène 海蓝釉配菜盘四件组|四只配菜盘使用 La Sirène 海蓝釉，供餐桌分放小份配菜。
ice-cream-bowl-set-in-la-sirene-sb|餐碗|La Sirène 海蓝釉冰淇淋碗四件组|一组四只冰淇淋碗，以 La Sirène 海蓝釉统一配色。
soup-bowl-set-in-la-sirene-sb|餐碗|La Sirène 海蓝釉汤碗四件组|四只汤碗采用同款海蓝釉，可以作为一套同色餐具搭配。
5-piece-potters-bowl-set-sb|餐具套装|Potter’s 五尺寸可嵌套碗组|五只碗从小酱碗、冰淇淋碗、汤碗到爆米花碗、搅拌碗，闲置时可相互套叠。
kids-meal-time-set-sb|餐具套装|Kid’s Meal Time 儿童餐具三件组|包含配菜盘、小号饮杯和早餐碗，给儿童一人配齐一套餐具。
7-piece-set-sb|餐具套装|You’re All Set 七件餐位组合|组合含有柄杯、三种碗和三种盘，覆盖从早餐到正餐的餐位摆设。
potters-dinner-set-sb|餐具套装|Potter’s 五件餐位组合|搭配冰淇淋碗、汤碗、蛋糕盘、配菜盘及主餐盘各一件。
shallow-dinner-set-sb|餐具套装|Everyday 五件餐位组合|在三个大小不同的餐盘之外，组合搭配早餐碗和较宽的日用碗。
everyday-bowl-pack|餐碗|Everyday 宽口日用碗组合|碗口径约 8 英寸，装至碗口约 3.5 美制杯，可用于装饭、面或菜。
tiny-cup-pack|饮水杯|Tiny Cup 浓缩咖啡小杯组合|单杯约 3 美制液体盎司，也能分装小份果汁或调饮。
breakfast-bowl-pack|餐碗|Breakfast 浅口早餐碗组合|单只碗约 5.4 英寸宽、1.8 英寸高，适合盛小份早餐或零食。
dinner-plate-set-in-la-sirene-sb|餐盘|La Sirène 海蓝釉主餐盘四件组|一组主餐盘为四只，采用从敞阔海面取色的 La Sirène 釉面。
soup-bowl-pack|餐碗|Soup 28 美制液体盎司汤碗组合|碗身约 7 英寸宽、3 英寸高，可盛约 28 美制液体盎司。
cake-plate-pack|餐盘|Cake 6.5 英寸蛋糕盘组合|单盘约 6.5 英寸宽，可盛蛋糕切片，也能作开胃小食盘。
dinner-plate-pack|餐盘|Dinner 10.5 英寸主餐盘组合|主餐盘盘面约 10.5 英寸宽，周边略抬高，以便盛放带酱汁的菜肴。
the-mug-pack|马克杯|The Mug 圆口有柄杯组合|杯口圆润，杯柄便于持握，日常装至约 10 美制液体盎司较易端取。
bitty-bowl-pack|餐碗|Bitty 迷你酱料碗组合|单只约 3 英寸宽，可装约 2 美制液体盎司，用于分装蘸酱或调料。
ice-cream-bowl-pack|餐碗|Ice Cream 两球冰淇淋碗组合|约 5 英寸宽的小碗可装两球冰淇淋，容量约 10 美制液体盎司。
medium-oval-platter|餐桌摆盘|Oval 中号椭圆分享盘|中号椭圆盘面向多人分享用餐，细长轮廓便于在桌上与其他餐具并排。
small-oval-platter|餐桌摆盘|Oval 小号椭圆分享盘|同系列的小号椭圆款，适合把少量开胃菜或配菜一起端上桌。
large-oval-platter|餐桌摆盘|Oval 大号椭圆分享盘|大号椭圆盘留出集中上菜的盘面，供较多人同桌分享。
small-jar|厨房储物罐|Countertop 小号陶瓷储物罐|品牌台面系列的小号罐，色号包括 Eggshell、Heron 等釉色。
medium-jar|厨房储物罐|Countertop 高身陶瓷储物罐|台面罐的高身版本，与同系列的小号罐分开销售。
spoon-rest-1|烹饪勺托|Countertop 陶瓷烹饪勺托|烹饪时为用过的勺子留出单独放置位置，可选不同台面系列釉色。
utensil-crock|厨具收纳罐|Countertop 开口陶瓷厨具罐|开口罐用于直立收纳料理工具，外壁可选品牌发布的多种釉色。
the-carafe|餐桌水壶|The Carafe 陶瓷餐桌壶|供桌上斟倒饮品的陶瓷壶有 Panna Cotta 与 Longleaf 两个釉色。
the-coupe|餐盘|The Coupe 弧边陶瓷餐盘|Coupe 系列的主尺寸弧边陶瓷餐盘，品牌列有多种常规及季节釉色。
side-coupe|餐盘|Side Coupe 弧边配菜陶瓷盘|Coupe 系列配菜尺寸，和同系列主餐盘、小盘可分开搭配。
little-coupe|餐盘|Little Coupe 弧边迷你陶瓷盘|Coupe 系列中较小的弧边盘，供少量配菜、点心或小食。
small-mug|马克杯|Small Mug 矮身陶瓷马克杯|原版有柄杯的矮身版本，供应多种品牌釉色。
sunday-morning-mug|马克杯|Sunday Morning 周日晨间杯|Sunday Morning 的杯身造型面向慢饮时段，发布的釉色包括 Bittersweet、Nocturne 和 Malt。
east-fork-bitty-bowl-3|餐碗|Bitty 单只迷你陶瓷酱碗|小碗可以单独盛蘸酱，品牌也举例用它托小蜡烛。
serving-platter-le-platane|餐桌摆盘|Le Platane 马蒂斯梧桐分享盘|分享盘的盘面装饰取自 Henri Matisse 的梧桐树线条画。
dinner-plate-set-nu-bleu-i-iv|餐盘|Nu Bleu 马蒂斯蓝色剪纸主餐盘组|四只盘分别采用马蒂斯《蓝色裸像》系列的剪纸构图。
side-plate-set-aquatint-portraits|餐盘|Aquatint Portraits 马蒂斯肖像配菜盘组|四只配菜盘分别应用马蒂斯飞尘腐蚀版画系列中的面部肖像。
cake-plate-set-la-perruche-et-la-sirene|餐盘|La Perruche et la Sirène 马蒂斯剪纸蛋糕盘组|蛋糕盘上的四枚剪纸图案取自马蒂斯《长尾鹦鹉与美人鱼》。
"""),
    ("pablo", "pablodesigns.com", "Pablo Designs", 1, """
nivel-floor-pedestal|落地灯|Nivél 带边桌托盘的充电落地灯|高度可调的灯体与置物托盘结合，内置充电结构方便随位置移动。
bola-sphere-chandelier|吊灯|Bola Sphere 多球组合吊灯|用不同直径的玻璃灯球组成吊灯群，品牌列出的最大组合有十二个灯球。
sky-dome-flush-wood|吸顶灯|Sky Dome 木罩双面发光吸顶灯|压制木反射罩与双面 LED 光源配合，光线可同时投向两侧。
sky-dome-wood|吊灯|Sky Dome 木罩双面发光吊灯|木质反射罩悬挂在双面 LED 灯体上方，发布的木色包含浅橡木与胡桃木。
lim_tbl|台灯|LIM C 细臂线形 LED 台灯|以细长灯臂收纳连续 LED 光源，让照明沿灯臂方向展开。
link|台灯|Link 多关节连杆工作台灯|平行连杆工作灯提供桌面底座和桌夹型号，灯架可移动以对准工作面。
totem-sconce-glass|壁灯|Totem C/D 吹制玻璃壁灯|C 与 D 两种吹制玻璃罩搭配独立的 Totem LED 灯模块，形成墙面泛光。
bola-disc-pnt-matte|吊灯|Bola Disc 哑光双色层次吊灯|乳白玻璃灯球搭配哑光铝制反射圆盘，圆盘为不同环境提供低光泽饰面选项。
bola-disc-flush-matte|吸顶灯|Bola Disc 彩色圆盘吸顶灯|哑光圆盘版本可装在天花板或墙面，用直接光和圆盘反射光共同照明。
nive_flr|落地灯|Nivél 可调高度无线落地灯|灯罩随灯柱调整高度，充电后可在需要布置环境光的地方移动使用。
nive_tbl|台灯|Nivél 可调高度无线台灯|充电台灯可调整灯高，木质灯柱与旋压造型灯罩有不同饰面可选。
nive_fsh|吸顶灯|Nivél 可转向平板 LED 吸顶灯|旋压灯罩结合可转动的平板 LED 模块，便于改变吸顶灯光的朝向。
nive_pnd|吊灯|Nivél 旋压灯罩可转向吊灯|吊装版本由旋压灯罩和平板 LED 模块组成，平板可调角度改变投光方向。
luci_flr|落地灯|Luci 可充电便携落地灯|电池充电后可把落地式灯体移到室内外不同位置，用来补充环境照明。
luci_tbl|台灯|Luci 可充电便携台灯|可充电的桌面款可随手挪动，供室内或户外桌面补光。
elis_flr|落地灯|Elise 圆柱扩散式落地灯|细长圆柱与下方底座构成站立灯体，以扩散式表面提供环境光。
elis_tbl|台灯|Elise 圆柱扩散式台灯|桌面高度的 Elise 保留圆柱灯身与底座的工业造型。
caro_flr|落地灯|Carousel 带充电托盘的落地灯|低位托盘可给兼容设备无线充电，平面的 LED 灯体提供暖色照明。
caro_tbl|台灯|Carousel 带充电托盘的台灯|在桌面版本中，设备可放上低位充电托盘，灯体同时给桌面补光。
braz_flr|落地灯|Brazo 可校准灯束落地灯|可调整灯臂和出光方向的落地任务灯，能把光对准阅读或工作区域。
bola_sph_fsh|吸顶灯|Bola Sphere 球罩吸顶灯|不同直径的玻璃灯球与顶盖配合，同一系列还可按多个安装轴布置。
lim_360|台灯|LIM360 旋转线形任务台灯|细长灯臂将 LED 集合在线形框架里，可调整照明朝向。
cont_flr|落地灯|Contour 开放框架落地灯|开放的细长挤压铝框架把暖色 LED 藏在结构内侧。
cont_tbl|台灯|Contour 开放框架桌面灯|桌面款保留中空框架，把暖光放入细薄的铝边结构。
circ_pnd|吊灯|Circa 可调盘形吊灯|Circa 的盘状灯头可变化角度，用于调整悬吊位置下方的光线。
circ_fsh|吸顶灯|Circa 盘形吸顶灯|天花板贴装版本使用系列标志性的平圆盘灯头。
circ_flr|落地灯|Circa 盘形落地灯|落地版本把盘状光源抬到适合座椅旁照明的高度。
circ|台灯|Circa 盘形桌面灯|桌面款以底座支撑平圆盘灯头，改变灯头角度可调整光面。
cand|便携灯|Candél 锥形光束便携灯|通透的器形外轮廓下投暖光，供餐桌或休息区近距离使用。
bola_sph_tbl|台灯|Bola Sphere 镜面托盘玻璃球台灯|吹制乳白玻璃球搁在镜面不锈钢反射盘上，形成悬浮的视觉效果。
bola_ltn|便携灯|Bola Lantern 皮革提手充电灯|以 8 英寸 Bola Sphere 桌灯为基础，增配皮革提手与充电电池。
bola_halo|吊灯|Bola Halo 金属圆环玻璃吊灯|围绕乳白玻璃灯球的金属圆环，造型参考了吊坠首饰。
ciro-wall|壁灯|Ciro 连续管形可转向壁灯|管形灯臂贴墙布置，以可动结构调整光线照向。
ciro-table|台灯|Ciro 连续管形工作台灯|管状外壳把灯光与连贯轮廓结合，适合给桌面定向补光。
brazo-table|台灯|Brazo 精加工铝制调向台灯|铝制台灯支持 360 度调向和 90 度倾斜，可更精细地对准工作面。
bola-felt|吊灯|Bola Felt 双层羊毛毡吊灯|柔软锥形罩内外分层用羊毛毡，可在乳白玻璃灯球上改变倾斜角度。
bola-bell|吊灯|Bola Bell 穿孔钟形吊灯|外扩的旋压金属罩留有密集小孔，灯罩可倾斜以改变光线方向。
bola-sphere-pendant|吊灯|Bola Sphere 吹制玻璃单球吊灯|吹制乳白玻璃球与不锈钢吊杆配合，灯球从 4 英寸到 24 英寸有多种尺寸。
totem-mini-flush|吸顶灯|Totem Mini 紧凑模块化吸顶灯|小尺寸灯体沿用 Totem 模块设计，可在床边或厨房台面上方使用。
totem-pendant-mini|吊灯|Totem Mini 紧凑模块化吊灯|袖珍悬吊版沿用可选择的灯罩构型，适合在需要局部照明的位置组合摆布。
totem-sconce-metal|壁灯|Totem 旋压金属罩暖光壁灯|带细微纹理的旋压金属表面围绕发光中心向外映出暖光。
pixo_wall|壁灯|Pixo 可转灯头工作壁灯|可转灯罩和活动灯臂安装在墙面上，可在较紧凑的空间调整照射范围。
pixo_plus|台灯|Pixo Plus 可转灯头 LED 台灯|LED 灯头与活动灯臂可在桌面使用时转向，底座占用空间较小。
tube_table|台灯|Tube Top 透明亚克力底座台灯|透明亚克力塑成底座，用轻透轮廓托住经典桌灯形灯罩。
tali_flr|落地灯|Talia 可调光平板 LED 落地灯|采用低眩光平板光源，灯柱可旋转 360 度，灯罩可旋转 180 度。
tali_tbl|台灯|Talia 带无线感应充电的台灯|桌面版保留可旋转光源和平滑调光功能，并在底座提供无线感应充电。
to_flr|落地灯|T.O 线形光棒落地灯|柱状底座支撑纤细光棒，可按需要调整光线指向。
to_pnd|吊灯|T.O 织带悬吊可旋转线灯|两根织尼龙带悬吊条形灯体，灯体可全周转动以切换直射光与反射光。
soli_dr_fsh|吸顶灯|Solis Drum 镂空织物鼓形吸顶灯|激光切割聚酯织物由不锈钢圆环绷紧，灯罩上方配 LED 拱形扩散面。
soli_dr|吊灯|Solis Drum 镂空织物鼓形吊灯|鼓形织物罩由上下铝环拉紧，顶环中的 LED 扩散面让光穿过织物间隙。
sky_snd|吊灯|Sky Sound PET 毡吸音吊灯|聚酯纤维毡圆盘配合双面照明组件，罩面设计同时考虑室内吸音。
belm_tbl|台灯|Belmont 木底座织物台灯|织物灯罩做成弧边跑道形，实木底座与灯罩轮廓相呼应。
belm_flr|落地灯|Belmont 三木支柱织物落地灯|三根实木支柱托起弧边织物罩，罩面有羊毛毡和编织面料选项。
pantaya-sconce|壁灯|Pantaya 再生纤维三维编织壁灯|Patricia Urquiola 设计的壁灯用一片再生聚酯三维网布包覆铝架。
pantaya-pendant|吊灯|Pantaya 再生纤维三维编织吊灯|再生聚酯的单片三维网布张在铝制支架上，柔化内置光源的光线。
piccola|台灯|Piccola 可倾皮革软底台灯|意大利手套皮覆在可变形底座上，倾斜底座时铝制灯罩能保持水平。
totem-puck|壁灯|Totem Puck 三色温紧凑壁灯|紧凑灯体可装在墙面或天花板，有 2700 K、3000 K、3500 K 三档色温。
stella|吊灯|Stella 可展开铝臂吊灯|交错铝臂通过枢轴展开，直径约从 10 英寸变至 59 英寸，光线随形态转向下方。
solis-flush|吸顶灯|Solis 条缝织物吸顶灯|将 Solis 系列的条缝灯面改为天花板安装，在周边投出放射状明暗。
swell-flush|吸顶灯|Swell 黄铜色内壁吸顶灯|三种圆润灯罩的内壁为黄铜色，可单独或以多盏组合安装。
"""),
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed-dir", type=Path, help="Directory with saved official products.json responses")
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--verify", action="store_true")
    collect(parser.parse_args())
