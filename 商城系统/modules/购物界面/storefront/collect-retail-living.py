"""Collect curated Chinese listings from the public Rishi and Kikkerland catalogues.

Use --feed-dir to read saved rishi.json and kikkerland.json feed captures.
Use --verify to check each installed listing against its official source.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

BASE = Path(__file__).resolve().parent
product_record = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]
FILES = ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")
FEED_HOSTS = {"rishi": "rishi-tea.com", "kikkerland": "kikkerland.com"}
BRANDS = {"rishi": "Rishi Tea & Botanicals", "kikkerland": "Kikkerland Design"}
VENDORS = {"rishi": {BRANDS["rishi"]}, "kikkerland": {BRANDS["kikkerland"], "Kikkerland Design Inc"}}
TEA_FORMS = {"LOOSE LEAF": "散茶", "SACHETS": "袋泡", "POWDERS": "粉末", "ICED TEA": "冷泡茶包",
             "CONCENTRATES": "浓缩液", "SPARKLING BOTANICALS": "气泡饮"}
CAFFEINE = {"caffeine:none": "不含咖啡因", "caffeine:low": "低", "caffeine:medium": "中", "caffeine:high": "高"}


def read_cards(blob):
    return dict((handle, (category, title, copy))
                for handle, category, title, copy in (line.split("|", 3) for line in blob.strip().splitlines()))


def collect(prefix, feed, cards):
    rows = {}
    titles = set()
    products = {item["handle"]: item for item in feed["products"]}
    missing = cards.keys() - products.keys()
    if missing:
        raise ValueError(f"Curated products missing from {prefix} feed: {sorted(missing)}")
    for handle, (category, title, copy) in cards.items():
        item = products[handle]
        if item["vendor"] not in VENDORS[prefix]:
            raise ValueError(f"Unexpected vendor on {prefix}/{handle}")
        facts = {}
        is_tea = prefix == "rishi" and category != "茶具"
        if is_tea:
            form = TEA_FORMS[item["product_type"]]
            facts["产品形态"] = form
            caffeine = next((CAFFEINE[tag] for tag in item["tags"] if tag in CAFFEINE), None)
            if caffeine:
                facts["咖啡因标示"] = caffeine
            if category in {"红茶", "绿茶", "乌龙茶", "白茶", "普洱茶", "花草茶", "香料茶"}:
                if "cake" in handle.split("-"):
                    facts["产品形态"] = "压制茶饼"
                elif item["product_type"] == "SACHETS":
                    title += "（50 包）" if handle.endswith("-50-count") else "（袋泡）"
                elif item["product_type"] == "LOOSE LEAF":
                    title += "（散茶）"
        record = product_record(item, prefix, BRANDS[prefix],
                                "www.rishi-tea.com" if prefix == "rishi" else FEED_HOSTS[prefix], category, facts)
        if record is None:
            raise ValueError(f"No purchasable physical listing at {prefix}/{handle}")
        if is_tea:
            for variant in record["variants"]:
                old = variant["attributes"]
                variant["attributes"] = {
                    ("包装规格" if label in {"尺寸", "Shopify Size"} else label): value
                    for label, value in old.items()
                }
        if len(record["variants"]) != len(item["variants"]):
            raise ValueError(f"Wrong variant count on {prefix}/{handle}")
        options = [f"option{o['position']}" for o in sorted(item["options"], key=lambda o: o["position"])
                   if o["values"] != ["Default Title"]]
        for variant, source in zip(record["variants"], item["variants"]):
            if (variant["id"] != f"RETAIL-{prefix}-{source['id']}"
                or variant["sku"] != source.get("sku")
                or tuple(variant["attributes"].values()) != tuple(source[k] for k in options if source[k])
                or variant["available"] != source["available"]):
                raise ValueError(f"Feed fields do not match on {prefix}/{handle}")
        if title in titles:
            raise ValueError(f"Duplicate localized name {title}")
        titles.add(title)
        rows[record["id"]] = (record, title, copy)
    return rows


def get_capture(prefix, feed_dir):
    if feed_dir:
        return (feed_dir / f"{prefix}.json").read_bytes()
    return subprocess.check_output(
        ["curl.exe", "-fsSL", "--max-time", "45", f"https://{FEED_HOSTS[prefix]}/products.json?limit=250"]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    paths = [args.output_dir / file for file in FILES]
    products, names, summaries = [json.loads(path.read_bytes()) for path in paths]
    installed = {p["id"]: p for p in products}
    rows = {}
    for prefix, cards in CARDS.items():
        capture = get_capture(prefix, args.feed_dir)
        selected = collect(prefix, json.loads(capture), read_cards(cards))
        print(prefix, len(selected), "products", sum(len(r["variants"]) for r, _, _ in selected.values()),
              "variants", "feed SHA256", hashlib.sha256(capture).hexdigest())
        rows.update(selected)
    for key, (record, title, copy) in rows.items():
        if key in installed:
            if (installed[key], names[key], summaries[key]) != (record, title, copy):
                raise ValueError(f"Existing snapshot differs for {key}")
        elif args.verify:
            raise ValueError(f"Missing curated product {key}")
        else:
            products.append(record)
            names[key] = title
            summaries[key] = copy
    if args.verify:
        actual = {key for key in installed if any(key.startswith(f"RETAIL-{prefix}-") for prefix in CARDS)}
        if actual != rows.keys():
            raise ValueError("Unexpected product IDs in installed snapshot")
    else:
        for path, data in zip(paths, (products, names, summaries)):
            line_ending = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=line_ending) as out:
                out.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(Counter(record["category"] for record, _, _ in rows.values()))


CARDS = {
    "rishi": """
okabe-gyokuro|绿茶|冈部陈年玉露|来自静冈冈部的玉露拼配，熟成后入口柔和，余味绵长。
nishi-sans-matcha-saemidori|抹茶|西氏 Saemidori 抹茶|采用 Saemidori 茶树品种，鲜味明显，有奶油般的醇厚感，可热饮或冰饮。
matcha-houju|抹茶|碧翠园 Houju 抹茶|使用宇治当地手采茶叶拼配，打出的茶汤偏蓝绿，带花香和香草奶油般的余味。
organic-poached-pear-herbal-tea|花草茶|香料炖梨花果茶|梨香中加入柠檬、柠檬马鞭草和苹果，并以鼠尾草和椴花补足草本香。
matcha-hekisui|抹茶|碧翠园 Hekisui 抹茶|这款宇治抹茶色泽偏蓝绿，带鲜味和玉露般的花香。
nishi-sans-matcha-tsuyuhikari|抹茶|西氏 Tsuyuhikari 抹茶|采用鲜味较强的 Tsuyuhikari 品种，带有近似野紫罗兰的花香。
matcha-ukitsu|抹茶|碧翠园 Ukitsu 抹茶|将熟成茶叶与不同品种拼配，风味体现京都产区的特点。
yame-matcha-seimei|抹茶|八女 Seimei 抹茶|日本八女产的 Seimei 品种经过熟成，口感甜润，带轻微焙火香。
hekisuien-matcha-matsu-no-midori|抹茶|碧翠园 Matsu no Midori 抹茶|宇治传统拼配，茶汤饱满，海苔般的香气中带淡淡甜味。
nonaka-sans-yame-gyokuro-light-roast|绿茶|野中氏八女浅焙玉露|浅焙八女玉露以鲜味为主，带淡淡的青海苔香。
nonaka-sans-yame-gyokuro-deep-roast|绿茶|野中氏八女深焙玉露|深焙八女玉露，带烤栗子、烤海苔与年糕般的风味。
ginger-tangerine-peel-pu-er|普洱茶|生姜陈皮熟普洱|用陈放三年的熟普洱搭配生姜和陈皮，茶汤带生姜辛香和柑橘香。
kobayashi-sans-matcha-tsuyuhikari|抹茶|小林氏 Tsuyuhikari 抹茶|采用石磨研磨的小批次碾茶，风味近似栗子奶油与烘焙可可碎。
in-conversion-teahouse-matcha|抹茶|转换期茶屋拼配抹茶|以鹿儿岛及静冈初采碾茶拼配，成品色泽鲜绿，适合传统点茶。
in-conversion-barista-matcha|抹茶|转换期咖啡馆调饮抹茶|用初采及二采的茶叶拼配，口感醇厚，可调制抹茶拿铁。
organic-cranberry-yuzu-herbal-tea|花草茶|蔓越莓柚子花果茶|洛神花、蔓越莓、日本柚子与五味子拼配，酸香明显。
olive-leaf-black-tea|红茶|橄榄叶拼配红茶|红茶与地中海草本拼配，入口柔和，带蜂蜜和野苹果般的风味。
organic-vanilla-mint-black-tea-blend-teabag-sachets|红茶|香草薄荷拼配红茶|两种红茶中加入胡椒薄荷、香草、甘草和其他配料，带有烘焙香。
lotus-black-tea|红茶|莲花窨制雪山红茶|以鲜莲花为雪山红茶窨香，花香柔和，带香草般的余味。
lotus-green-tea|绿茶|莲花窨制雪山绿茶|以鲜莲花为雪山绿茶窨香，带甜橙和杏仁糖般的风味。
organic-cranberry-yuzu-herbal-teabag-sachets|花草茶|蔓越莓柚子花果茶|洛神花、蔓越莓、日本柚子与五味子拼配，茶汤偏酸甜。
organic-poached-pear-herbal-teabag-sachets|花草茶|香料炖梨花果茶|用梨的甜香搭配柠檬、苹果、鼠尾草和椴花。
doi-wawee-shu-puer-tea-cake|普洱茶|泰国 Doi Wawee 熟普洱茶饼|压成茶饼的熟普洱，茶汤浓稠，带可可豆碎、深色蜂蜜和莓果般的风味。
wuyi-oolong-da-hong-pao|乌龙茶|武夷大红袍|深焙武夷岩茶，带兰花香、矿物感和烘焙甜香。
wuyi-oolong-jin-mu-dan|乌龙茶|武夷金牡丹|中焙武夷乌龙，带兰花、核果与蜜香。
wuyi-oolong-huang-guan-yin|乌龙茶|武夷黄观音|武夷乌龙，香气近似兰花与栀子，茶汤带矿物感。
organic-ritual-green-teabag-sachets-50-count|绿茶|泰缅山地拼配绿茶|使用泰国北部与缅甸山地的绿茶，带花香和轻微烘焙甜香。
darjeeling-second-flush-pussimbing-dj58|红茶|大吉岭二采 Pussimbing DJ58 红茶|Pussimbing 茶园的二采批次，带冬青、麝香葡萄和鸢尾花般的香气。
phoenix-dancong-ao-fu-hou|乌龙茶|凤凰单丛鸭屎香 2026 批次|2026 批次凤凰单丛，焙火后香气让人联想到蓝莓、鸢尾和核果。
phoenix-dancong-song-zhong|乌龙茶|凤凰单丛宋种|茶汤带栀子花和熟油桃般的香气，焙火后的口感圆润。
darjeeling-second-flush-chamong-dj71|红茶|大吉岭二采 Chamong DJ71 红茶|来自大吉岭 Chamong 茶园的二采批次，采用品牌标示的 DJ71 批号。
yabukita-sencha|绿茶|薮北覆下煎茶|宇治风格的小批次覆下煎茶，采用 Yabukita（薮北）品种。
matcha-asahi|抹茶|碧翠园朝日抹茶|这款宇治小批次抹茶采用 Asahi（朝日）品种，鲜味深而集中。
matcha-samidori|抹茶|碧翠园 Samidori 抹茶|初采茶叶经手采和石磨加工，口感鲜甜，带轻微柑橘香。
nishi-sans-matcha-okumidori|抹茶|西氏 Okumidori 抹茶|用熟成碾茶石磨研制，呈深翠绿色，风味近似甜蛋奶。
onitsuka-shincha-haruto|绿茶|鬼塚春采 Haruto 新茶|春季初采绿茶，味道均衡，花香较持久。
nishi-sans-shincha-meiryoku|绿茶|西氏 Meiryoku 新茶|春采绿茶，兼有花香、轻微苦甜与鲜味。
shan-lin-xi-gao-shan-cha|乌龙茶|杉林溪高山乌龙|轻发酵的高山乌龙，茶汤柔滑，带芒果和白百合般的香气。
maruka-shincha-shizukaori|绿茶|Maruka 静香新茶|来自日本静冈山区的春采绿茶，带樱花般的香气。
yuzu-citrus-iced-tea-teabag-sachets-10-count|冷泡茶|日本柚子花果冷泡茶|柚子香中加入蔓越莓、覆盆子和生姜，冲泡后偏酸爽。
organic-blueberry-shiso-iced-tea-teabag-sachets-10-count|冷泡茶|蓝莓紫苏冷泡茶|蓝莓与红紫苏为主，另有覆盆子、柠檬和留兰香。
organic-citron-black-iced-tea-teabag-sachets-10-count|冷泡茶|香橼滇红冷泡茶|以云南滇红为底，配香橼和西西里甜柠檬精油。
organic-matcha-super-green-iced-tea-teabag-sachets-15-count|冷泡茶|抹茶煎茶冷泡茶|春采煎茶与抹茶拼配，两种茶均来自日本鹿儿岛。
gongnong-shaiqing-premium-2026-vintage|绿茶|工农晒青 2026 批次|小批次日晒绿茶，保留散茶形态，便于品尝茶叶香气。
organic-matcha-sticks|抹茶|日本便携条装抹茶|单份抹茶粉以条包分装，可直接加入水瓶摇匀。
elderberry-maqui-sparkling-botanicals|气泡饮|接骨木莓马基莓植物气泡饮|以黑接骨木莓和马基莓为主，加入葡萄皮、草本和洛神花。
organic-ritual-green-green-tea|绿茶|泰缅山地拼配绿茶|茶叶来自泰国北部与缅甸山地，花香中带轻微烘焙香。
phoenix-dancong-zhi-lan-xiang|乌龙茶|凤凰单丛芝兰香|采自广东凤凰山的单一品种乌龙，兰香突出，带蜜甜和果香。
phoenix-dancong-ao-fu-hou-50|乌龙茶|凤凰单丛鸭屎香 50 克批次|小批次高山乌龙，经末道复焙，有栀子香和矿物感。
cera-mesh-kyusu-teapot-190cc|茶具|Cera-Mesh 侧把茶壶 190 毫升|侧把式茶壶，标示容量 190 毫升。
organic-ritual-green-teabag-sachets|绿茶|泰缅山地拼配绿茶|这款绿茶来自泰国北部与缅甸山地，香气兼有花香和淡淡焙火味。
organic-tangerine-hibiscus-herbal-tea|花草茶|蜜橘洛神花茶|将洛神花与蜜橘、青柠和生姜拼配，酸甜中带一点辛香。
ruby-oolong-loose-leaf-tea|乌龙茶|红宝石乌龙|泰国北部采收，揉成球形后慢焙，带焦糖水果和可可般的风味。
organic-turmeric-ginger-chai-caffeine-free-concentrate|茶饮浓缩液|姜黄生姜香料茶浓缩液|以姜黄和姜为主题的香料茶浓缩液，品牌标示不含咖啡因。
organic-london-fog-earl-grey-tea-concentrate|茶饮浓缩液|伦敦雾伯爵红茶浓缩液|东南亚红茶搭配卡拉布里亚佛手柑汁，可用作伯爵红茶拿铁的茶底。
green-needles-qun-ti-zhong|绿茶|金龙坪群体种针形绿茶|金龙坪村产的针形绿茶，风味带桂花和玉米须般的香气。
organic-rose-black-tea|红茶|云南玫瑰滇红|云南滇红用当地玫瑰花蕾增香，带玫瑰、焦糖与柑橘般的风味。
organic-kukicha-green-tea|绿茶|日本茎茶|冲泡后茶汤呈淡金绿色，口感甜润柔滑。
organic-rose-scented-dian-hong|红茶|鲜花窨香滇红|用鲜花为滇红茶叶窨香，茶汤带玫瑰香。
organic-english-breakfast-black-tea|红茶|英式早餐红茶|拼配泰国、云南和缅甸茶叶，麦芽香明显，可搭配牛奶。
organic-lavender-mint-herbal-tea|花草茶|薰衣草薄荷花草茶|由薰衣草、胡椒薄荷和鼠尾草拼配，花香与凉爽的薄荷香并存。
organic-chamomile-medley-teabag-sachets|花草茶|洋甘菊拼配茶|花香与草本香平衡，泡出的茶汤带近似花蜜的甜香。
organic-jasmine-green-teabag-sachets|绿茶|茉莉窨香绿茶|高山绿茶以夜间开放的茉莉增香，茶味清爽，花香鲜明。
organic-masala-chai-black-tea|香料茶|玛萨拉香料红茶|以东南亚大叶种红茶为底，配豆蔻、肉桂、生姜、黑胡椒和丁香。
organic-jasmine-green-tea|绿茶|湖北茉莉窨香绿茶|以湖北高山绿茶为茶底，加入茉莉香。
tropical-coconut-oolong-tea|乌龙茶|椰子菠萝包种乌龙|带细致花香的包种乌龙与菠萝、椰子搭配，兼有果甜和椰香。
grapefruit-quince-sparkling-botanicals|气泡饮|西柚榅桲植物气泡饮|洛神花、柚子和榅桲形成偏酸甜的气泡饮。
organic-ceremonial-matcha-tin|抹茶|仪式用抹茶|以鹿儿岛首采碾茶拼配，茶汤色泽鲜绿，适合点茶。
artemisia-qi-tonic|绿茶|艾草紫苏柠檬绿茶|以绿茶配紫苏和柠檬，茶底清爽，滋味略带苦甜。
passionfruit-hibiscus-beetroot-powder|冲调粉|百香果洛神花冲调粉|百香果搭配洛神花与红菜头，冲调后果香鲜明。
organic-earl-green-teabag-sachets|绿茶|佛手柑煎茶|用日本煎茶作底，再以佛手柑增添柑橘香。
organic-peach-hibiscus-green-teabag-sachets|绿茶|蜜桃洛神花烘焙绿茶|以烘焙日本绿茶搭配水蜜桃与洛神花。
sweet-thai-iced-tea-powder|冲调粉|泰式甜红茶粉|以红茶制成的甜味泰式茶饮冲调粉。
organic-peach-blossom-white-tea|白茶|蜜桃白牡丹茶|福建白牡丹加入意大利蜜桃和少量柑橘，入口果香偏甜。
laos-sheng-puer-tea-cake-vintage-2022|普洱茶|老挝 2022 年生普洱茶饼|品牌标示为 2022 年批次的老挝生普洱，以茶饼形式出售。
dandelion-ginger-sparkling-botanicals|气泡饮|蒲公英生姜植物气泡饮|以生姜的辛香为主，搭配柑橘与草本香，品牌标示无添加糖。
organic-bergamot-rose-teabag-sachets|花草茶|佛手柑玫瑰花草茶|卡拉布里亚佛手柑油搭配玫瑰花瓣、薰衣草与莓果。
jasmine-purple-buds|绿茶|茉莉紫娟茶|以紫娟品种茶为底窨制茉莉花香，品牌建议可用于冷泡。
sweet-matcha-powder|抹茶|甘蔗糖甜抹茶粉|石磨日本抹茶与甘蔗糖混合，方便调制甜味抹茶饮品。
butterfly-pea-flower-herbal-tea|花草茶|蝶豆花茶|采用蝶豆花，浸泡后花中的天然色素使茶汤呈鲜蓝色。
organic-pink-lemon-ginger-teabag-sachets|花草茶|紫苏柠檬姜茶|柠檬与生姜搭配紫苏，保留柠檬香与生姜的温和辛味。
black-lemon-sparkling-botanicals|气泡饮|黑柠檬红茶气泡饮|东南亚高山红茶与加州柠檬、黑柠檬搭配，余味带麦芽香。
schisandra-berry-sparkling-botanicals|气泡饮|五味子植物气泡饮|以五味子为主要风味，饮品呈浅玫瑰色，口味偏酸爽。
kyusu-cera-mesh-teapot|茶具|Cera-Mesh 侧把茶壶 290 毫升|侧把式茶壶，标示容量 290 毫升。
white-gongfu-tea-cup|茶具|白色工夫茶杯|白色工夫茶杯，用于分杯品饮。
sweet-houjicha-cocoa-powder|冲调粉|甜可可焙茶粉|焙茶粉、可可粉和甘蔗糖拼配，可冲制带茶香的可可饮品。
organic-yerba-mate-tea|花草茶|散叶马黛茶|采用南美传统饮用的马黛叶，茶汤风味较足。
organic-white-tea-rose-melange-tea|白茶|玫瑰白牡丹拼配茶|以白牡丹为底，花香清新，余味带薄荷气息。
organic-white-peony-tea|白茶|福建白牡丹|福建白茶，茶汤清柔，有轻淡的蜜香。
organic-ginseng-detox-herbal-tea|花草茶|人参莓果花草茶|用人参与酸味莓果、甘味根茎和芳香草本拼配。
organic-vanilla-mint-chai-puer-tea|香料茶|香草薄荷普洱香料茶|在普洱茶中加入香草荚、肉桂与胡椒薄荷，可搭配奶和糖。
organic-vanilla-bean-black-tea|红茶|香草荚云南滇红|以真正的香草荚搭配云南滇红，尾韵带香草甜香。
organic-turmeric-ginger-teabag-sachets|花草茶|姜黄生姜花草茶|带辛香、柑橘香和甘甜感的姜黄生姜拼配。
organic-turmeric-ginger-herbal-tea|花草茶|姜黄生姜花草茶|姜黄、生姜与柑橘风味相互平衡，口感微甜。
organic-turmeric-ginger-teabag-sachets-50-count|花草茶|姜黄生姜花草茶|姜黄生姜风味的袋泡拼配，带柑橘香。
organic-turmeric-chai-herbal-tea|香料茶|姜黄椰子香料茶|红姜黄与豆蔻、椰子和玫瑰拼配，品牌标示不含咖啡因。
organic-turmeric-mango-tea|花草茶|芒果姜黄花草茶|姜黄配斯里兰卡芒果、菠萝、柚子皮、茉莉与卡菲尔酸橙。
organic-tangerine-ginger-herbal-tea|花草茶|蜜橘生姜花草茶|蜜橘果香与生姜辛香并存，适合热饮或冰饮。
organic-teahouse-ceremonial-matcha|抹茶|茶屋初采抹茶|以日本鹿儿岛初采碾茶拼配，呈鲜绿色，可按传统方式点茶。
organic-wild-thai-black-tea|红茶|泰北山地红茶|来自泰国北部山地，茶味醇厚，带麦芽、核果和肉桂般的风味。
organic-silver-needles-white-tea|白茶|云南白毫银针|采用云南山区首采芽头，泡出淡金色茶汤，风味近似花蜜。
organic-spicy-masala-chai-tea|香料茶|辛辣玛萨拉香料茶|在玛萨拉香料茶中加强姜味，并加入少量卡宴辣椒。
organic-matcha-super-green-teabag-sachets|绿茶|鹿儿岛抹茶煎茶拼配|将春采煎茶与抹茶混合，两种茶均产自日本鹿儿岛。
organic-matcha-super-green-teabag-sachets-50-count|绿茶|鹿儿岛抹茶煎茶拼配|鹿儿岛春采煎茶与抹茶的组合，有独立包装的茶袋规格。
organic-sencha-superior-green-tea|绿茶|静冈浅蒸煎茶|静冈单一品种的浅蒸煎茶，鲜味与微苦回甘较均衡。
organic-sencha-organic-teabag-sachets|绿茶|九州双采煎茶|采用日本九州头采与二采茶叶拼配，茶汤鲜甜。
organic-sencha-green-tea|绿茶|九州双采煎茶|九州茶园头采与二采煎茶拼配，口感鲜润。
organic-valerian-dream-herbal-tea|花草茶|缬草豆蔻花草茶|将缬草与豆蔻、甘草根及橙皮精油拼配。
organic-scarlet-herbal-tea|花草茶|绯红洛神莓果茶|洛神花带来酸味，茶汤兼有醋栗和蓝莓的甜香。
organic-rooibos-tea|花草茶|南非路易波士茶|来自南非塞德贝格山脉，茶汤较浓，带天然蜜甜味。
organic-raspberry-green-tea|绿茶|覆盆子绿茶|绿茶带覆盆子果酱般的甜香，适合热泡或冰饮。
organic-peppermint-rooibos-herbal-tea|花草茶|胡椒薄荷路易波士茶|深红色的路易波士茶汤带清凉薄荷香，味道甘润。
organic-puer-ginger-tea|普洱茶|柑橘生姜普洱茶|普洱茶搭配生姜、橙皮和少量香茅，清香中有普洱的醇厚感。
organic-peppermint-teabag-sachets-50-count|花草茶|西北产区胡椒薄荷茶|来自太平洋西北产区的纯胡椒薄荷茶，带清甜薄荷香。
organic-peppermint-herbal-tea|花草茶|西北产区胡椒薄荷茶|以太平洋西北产区的胡椒薄荷泡制，香气清爽。
organic-puer-classic-tea|普洱茶|云南经典熟普洱|来自云南山地森林的熟普洱，茶汤厚，收尾柔和。
organic-orange-blossom-green-tea|绿茶|柑橘茉莉高山绿茶|用湖北高山绿茶作底，加入茉莉香和柑橘类精油。
organic-nishi-first-flush-sencha-green-tea|绿茶|西氏雾岛头采煎茶|来自日本雾岛的头采煎茶，茶汤明亮，余味柔滑。
organic-mystic-mint-herbal-tea|花草茶|薄荷甘草豆蔻花草茶|由胡椒薄荷、甘草根和豆蔻拼配，辅以丁香叶及罗勒香。
organic-moroccan-mint-green-tea|绿茶|摩洛哥薄荷绿茶|绿茶与清甜胡椒薄荷拼配，可按喜好加糖。
organic-moonlight-jasmine-green-tea|绿茶|月光茉莉云南绿茶|云南绿茶用夜间开放的茉莉增香，热泡与冰饮皆可。
organic-masala-chai-teabag-sachets|香料茶|玛萨拉香料红茶|由东南亚红茶和豆蔻、肉桂、生姜、黑胡椒、丁香拼配。
organic-barista-matcha|抹茶|咖啡馆调饮抹茶|由头采及二采茶叶拼配，适合与牛奶搭配制作拿铁。
organic-matcha-gyokuro-green-tea|绿茶|抹茶玉露拼配绿茶|绿茶拼配，鲜味集中，余味细滑。
organic-lavender-mint-teabag-sachets|花草茶|薰衣草薄荷花草茶|以薰衣草、胡椒薄荷和鼠尾草构成清香的袋泡茶。
organic-lavender-mint-teabag-sachets-50-count|花草茶|薰衣草薄荷花草茶|花香与薄荷香兼有，提供独立茶袋的大包装。
organic-jasmine-green-teabag-sachets-50-count|绿茶|茉莉窨香绿茶|带茉莉花香的绿茶，供应独立包装的茶袋。
organic-jade-cloud-green-tea|绿茶|宣恩 Jade Cloud 绿茶|采用中国湖北宣恩山地手采绿茶，茶汤清爽。
organic-jade-cloud-teabag-sachets-50-count|绿茶|宣恩 Jade Cloud 绿茶|采用湖北宣恩山地手采茶叶，供应独立茶袋的大包装。
organic-houjicha-powder|冲调粉|焙茶粉|用均匀焙火的焙茶磨成粉，可调制茶饮。
organic-houjicha-tea|绿茶|日式焙茶|用秋冬采收的番茶制作，具有传统日式焙茶的烘焙香。
organic-hibiscus-herbal-tea|花草茶|洛神花茶|茶汤呈宝石红，滋味近似蔓越莓，可加冰饮用。
organic-green-tea-mint-herbal-tea|绿茶|烘焙绿茶薄荷拼配|以烘焙绿茶为底加入胡椒薄荷，清凉香气较持久。
organic-greek-mountain-teabag-sachets|花草茶|希腊山茶拼配|以希腊产山茶为主，搭配洋甘菊等草本和香料。
organic-greek-mountain-tea-blend|花草茶|希腊山茶拼配|希腊山地草本搭配地中海牛至和克罗地亚洋甘菊。
organic-matcha-genmaicha-green-tea|绿茶|抹茶玄米茶|玄米茶加入日本抹茶粉，兼有米香，茶汤翠绿。
organic-ginger-lime-rooibos-herbal-tea|花草茶|生姜青柠路易波士茶|路易波士配青柠与生姜，带柑橘香及轻微辛味。
organic-ginger-herbal-tea|花草茶|生姜茶|使用南亚与东南亚产的生姜，辛香中带类似柠檬的气息。
organic-elderberry-healer-herbal-teabag-sachets|花草茶|接骨木莓花果茶|受东欧接骨木莓饮品启发，泡出的茶汤带浓郁莓果味。
organic-elderberry-healer-herbal-tea|花草茶|接骨木莓花果茶|接骨木莓拼配为主，风味近似莓果果浆。
organic-earl-grey-supreme-black-tea|红茶|精选佛手柑滇红|云南滇红加入卡拉布里亚初榨佛手柑精油，茶汤醇润。
organic-earl-grey-teabag-sachets|红茶|佛手柑伯爵红茶|以泰国红茶和云南滇红作茶底，再用佛手柑精油增香。
organic-earl-grey-organic-teabag-sachets-50-count|红茶|佛手柑伯爵红茶|带佛手柑花果香的伯爵红茶，供应独立包装的茶袋。
organic-earl-grey-black-tea|红茶|佛手柑伯爵红茶|拼配泰国红茶和云南滇红，带佛手柑的柑橘花香。
organic-earl-grey-lavender-black-tea|红茶|薰衣草伯爵红茶|浓郁红茶加入卡拉布里亚佛手柑油和薰衣草。
organic-everday-matcha-tin|抹茶|日常罐装抹茶|由头采与二采茶叶拼配，罐装备茶，可加牛奶调饮。
organic-english-breakfast-teabag-sachets|红茶|英式早餐红茶|由泰国、云南和缅甸茶叶拼配，麦芽香足，加奶后仍有茶香。
organic-english-breakfast-teabag-sachets-50-count|红茶|英式早餐红茶|带麦芽香和少许可可风味，供应独立包装的茶袋。
organic-dragon-well-green-tea|绿茶|湖北锅炒龙井式绿茶|湖北山区茶叶经锅炒加工，带坚果及淡淡花香。
organic-cinnamon-tulsi-spice-herbal-tea|花草茶|肉桂圣罗勒花草茶|以越南肉桂与圣罗勒为主，加入生姜和豆蔻。
organic-cinnamon-tulsi-spice-herbal-teabag-sachets|花草茶|肉桂圣罗勒花草茶|袋泡草本拼配，带肉桂、生姜及豆蔻的辛香。
organic-cinnamon-plum-herbal-tea|花草茶|肉桂李子花果茶|以成熟李子的甜香搭配红醋栗、洛神花与西贡肉桂。
organic-chamomile-medley-herbal-tea|花草茶|洋甘菊拼配茶|以洋甘菊为主题，花香中带温和的草本香。
organic-chamomile-medley-teabag-sachets-50-count|花草茶|洋甘菊拼配茶|有蜜香般茶汤的洋甘菊拼配，供应独立包装的茶袋。
""",
    "kikkerland": """
pasta-bud-vases|花瓶|意面造型迷你瓷花瓶|一组四只意面造型瓷花瓶，分别可插单枝花或细枝。
frog-cable-ties|理线夹|青蛙绕线扣三件套|青蛙形线扣可扎住松散的线材，内含两只大号和一只小号。
froggy-sticky-notes|便签|青蛙造型便签|青蛙形便签共 100 张，用于写提醒、留言或待办。
mini-banana-microphone|迷你麦克风|香蕉迷你麦克风|香蕉造型迷你麦克风，附一条 36 英寸连接线，带 USB-C 和 AUX 接头。
sardines-crayons|绘画文具|沙丁鱼罐六色蜡笔|六支沙丁鱼形蜡笔装在罐头造型的铁盒内。
mushroom-sticky-notes|便签|蘑菇造型便签|用蘑菇形纸张记录提醒和待办，共 100 张。
zip-flip-dachshund-pillow|旅行枕|Zip & Flip 腊肠狗两用颈枕|腊肠狗形软枕可翻转成旅行颈枕，方便途中携带。
dino-rainbow-marker|绘画文具|恐龙迷你彩色马克笔|一组六支迷你马克笔，可随手用于涂画和标记。
mushroom-face-magnetic-bookmarks|书签|蘑菇脸磁吸书签|四枚蘑菇造型磁吸书签，折合后夹住书页。
bee-magnetic-bookmarks|书签|蜜蜂磁吸书签|一组四枚蜜蜂形书签，磁吸夹合可固定页码。
frog-magnetic-bookmarks|书签|青蛙磁吸书签|四枚青蛙造型书签，用两侧磁片夹住书页。
salt-and-pupper-shakers|厨具|小狗磁吸盐胡椒调味罐|小狗造型的磁吸盐罐和胡椒罐，每个最多装 25 克，品牌建议手洗。
backyard-animal-squeeze-pals|玩具|后院小动物毛绒捏捏挂件|可捏握的毛绒小动物，配夹扣，可挂在包上。
vegetable-magnets|家居收纳|蔬菜造型冰箱磁贴|一组三枚蔬菜磁贴，可吸在冰箱上夹住食谱或购物清单。
plant-lady-magnets|家居收纳|绿植主题磁贴|一组五枚植物主题磁贴，用于把小便签吸附在磁性表面。
kidoki-cute-animal-puffy-stickers|贴纸|Kidoki 小动物立体贴纸|三张贴纸页内有超过 30 枚动物贴纸，可装饰笔记本或手工作品。
kidoki-foodie-fun-puffy-stickers|贴纸|Kidoki 美食立体贴纸|三张贴纸页内有超过 40 枚美食图案，既有甜点也有咸食。
kidoki-silly-monster-puffy-stickers|贴纸|Kidoki 搞怪小怪兽立体贴纸|三张贴纸页，带超过 40 枚怪兽图案，可组合出不同场景。
kidoki-play-erase-activity-cards|玩具|Kidoki 可擦写游戏卡|包含 15 张可重复使用的双面活动卡，共 30 个小游戏，附干擦笔。
kidoki-animal-friend-wooden-clapper|玩具|Kidoki 动物木制拍响器|动物形木制拍响玩具，拍合时发声，可跟随音乐打节奏。
kidoki-fruit-fun-yoyos|玩具|Kidoki 水果悠悠球|水果造型的便携悠悠球。
kidoki-wooden-flexi-animals|玩具|Kidoki 活动关节木制动物|木制动物玩具带可活动关节，可弯折摆出不同姿势。
inkerie-sticky-notes|便签|Inkerie 挂式便签三件套|三本便签每本 40 张，可挂在螺旋装订本上。
inkerie-retractable-tape-measure|书写文具|Inkerie 便携伸缩卷尺|卷尺标示总长 150 厘米，带腕带和钥匙圈挂环。
inkerie-erasable-pens|可擦笔|Inkerie 几何纹可擦笔|彩色几何图案笔身，使用可擦墨水，适配 43ERRE 替芯。
kidoki-on-the-go-spot-slide-bingo|玩具|Kidoki 旅行滑片宾果|汽车造型游戏板上有 25 种沿路可能看到的事物，可用滑片盖住已找到的图案。
inkerie-grid-mouse-pad|电脑外设|Inkerie 方格鼠标垫|使用方格图案和防滑底层，便于在书桌上使用。
huckleberry-rechargeable-flashlight|户外照明|Huckleberry 太阳能手摇手电筒|可用太阳能或手摇方式充电，便于带去露营。
inkerie-magnetic-cable-clips|理线夹|Inkerie 磁吸硅胶理线夹|三只带磁吸扣的弹性硅胶理线夹，可固定松散线材。
inkerie-striped-mouse-pad|电脑外设|Inkerie 条纹鼠标垫|条纹鼠标垫带防滑橡胶底部，可铺在桌面使用。
inkerie-magnetic-bookmarks|书签|Inkerie 磁吸书签五件套|一组五枚彩色磁吸书签，折合后可固定在书页上。
huckleberry-bug-inspector|户外观察玩具|Huckleberry 昆虫观察盒|透明观察仓配 2 倍放大镜和通气孔，可近距离观察小昆虫。
huckleberry-outdoor-knots|户外观察玩具|Huckleberry 户外绳结练习册|螺旋装订手册分步介绍 20 种绳结，适合初学者练习。
woodpecker-3d-puzzle|立体拼图|啄木鸟立体拼图|拼合零件后可组成立体啄木鸟模型。
bumble-bee-felting-kit|针毡套件|大黄蜂针毡钥匙挂件套件|附彩色羊毛、毡针、垫板、眼睛配件、珠链和说明，可制作大黄蜂钥匙挂件。
frog-felting-kit|针毡套件|青蛙针毡钥匙挂件套件|附羊毛、毡针、垫板、眼睛配件、珠链和说明，可制作青蛙钥匙挂件。
sparrow-3d-puzzle|立体拼图|麻雀立体拼图|组装后形成麻雀立体模型，可与其他鸟类拼图一起陈列。
retro-game-console|玩具|迷你复古游戏机钥匙扣|可挂在钥匙圈上的迷你游戏机，内置 26 个复古街机小游戏。
cherry-blossom-minicross-embroidery|十字绣套件|樱花迷你十字绣套件|以樱花为图案的小幅十字绣材料套件，适合初学者。
highland-cow-mini-cross-embroidery|十字绣套件|高地牛迷你十字绣套件|以高地牛为图案的小幅十字绣材料套件，适合初学者。
pigeon-punch-needle|戳绣套件|鸽子戳绣套件|用戳针制作鸽子主题小挂毯，套件附可调绣绷等制作配件。
lucky-clover-golf-tee|高尔夫配件|四叶草高尔夫球座|一组六个四叶草造型球座，用于开球时支撑球。
hedgehog-punch-needle|戳绣套件|刺猬戳绣套件|用戳针将纱线固定在底布上，制作刺猬主题小挂毯。
space-trivia-tin|纸牌桌游|太空知识问答卡铁盒|铁盒中有 50 张知识卡，题目涵盖恒星与登月等主题。
golf-towel|高尔夫配件|高尔夫球盒装超细纤维擦巾|超细纤维巾用于擦拭球具，可机洗，收在带扣的高尔夫球形盒中。
fiets-rechargeable-bike-lights|骑行装备|Fiets 充电式自行车前后灯|一套含前灯和尾灯，可充电，提供三种照明模式。
kobe-pear-fruit-squeaker|狗狗玩具|Kobe 梨形发声狗玩具|梨形天然橡胶玩具，带水果气味和发声部件。
kobe-lemon-fruit-squeaker|狗狗玩具|Kobe 柠檬形发声狗玩具|柠檬形天然橡胶玩具，带水果气味，可用于互动玩耍。
kobe-peach-fruit-squeaker|狗狗玩具|Kobe 桃子形发声狗玩具|桃子形天然橡胶玩具，带水果气味和发声部件。
kobe-apple-fruit-squeaker|狗狗玩具|Kobe 苹果形发声狗玩具|苹果形天然橡胶玩具，带水果气味和发声部件。
kobe-hair-remover-mitt|宠物用品|Kobe 狗毛清洁手套|利用静电收集松散狗毛，可用于宠物、衣物和家居表面。
axolotl-scrub-sponge|厨具|六角恐龙清洁海绵|两只六角恐龙造型海绵，可用于擦洗。
dachshund-scrub-sponges|厨具|腊肠狗清洁海绵|两只腊肠狗造型海绵，可用于擦洗。
sneaker-cleaning-wipes|清洁用品|运动鞋清洁湿巾|一包十张带纹理的湿巾，可用于皮革、帆布、尼龙等鞋面。
dachshund-drink-chillers|厨具|腊肠狗造型饮品冰块|一组四只可反复使用的饮品降温件，冷冻后放入饮料，使用后冲洗。
kiko-tv-scratcher|猫爬架与抓板|Kiko 复古电视猫抓板|电视机造型的猫抓板，随附 14 克猫薄荷。
kiko-record-scratcher|猫爬架与抓板|Kiko 黑胶唱盘猫抓板|借用黑胶唱片造型的猫抓板，随附 14 克猫薄荷。
kiko-hair-remover-mitt|宠物用品|Kiko 猫毛清洁手套|通过静电收集猫身、衣物和家居表面的松散浮毛。
lip-balm-holder|包内收纳|带扣润唇膏挂套|为常见棒状润唇膏提供随身收纳，附登山扣样式挂扣。
asparagus-bag-clips|厨房收纳|芦笋封口夹|四只芦笋造型封口夹，可合拢打开的零食袋。
croissant-erasable-gel-pens|可擦笔|牛角包造型可擦中性笔|笔尾为牛角包造型，可擦写，适配 43ERRE 替芯。
magnetic-leek-pen|书写文具|大葱造型磁吸笔|笔身带磁吸设计，可吸在冰箱门上，随时记下采购清单。
happy-pup-bag-clips|厨房收纳|开心小狗封口夹|一组四只小狗形夹子，可夹住零食或谷物包装袋。
rainbow-erasable-gel-pens|可擦笔|彩虹造型可擦中性笔|彩虹装饰笔尾，可擦写，适配 43ERRE 替芯。
heart-erasable-pen|可擦笔|爱心造型可擦笔|可擦掉写下的内容后重写，支持更换可擦墨水替芯。
frog-erasable-gel-pens|可擦笔|青蛙造型可擦中性笔|青蛙造型笔尾，可擦写，适配 43ERRE 替芯。
paradise-flycatcher-3d-puzzle|立体拼图|寿带鸟立体拼图|组装零件后形成寿带鸟模型。
parakeet-3d-puzzle-1|立体拼图|长尾鹦鹉立体拼图|拼合后形成小型长尾鹦鹉的立体模型。
robin-3d-puzzle|立体拼图|美洲知更鸟立体拼图|拼合零件后组成立体美洲知更鸟。
flower-bouquet-punch-needle|戳绣套件|花束戳绣套件|使用戳针完成花束图案的小挂毯，套件附可调绣绷等制作配件。
axolotl-punch-needle|戳绣套件|六角恐龙戳绣套件|以六角恐龙为图案，可用随附工具制作小挂毯。
golf-wine-aerator|厨具|高尔夫球造型玻璃醒酒器|醒酒器采用高尔夫球造型，配可取下的硅胶瓶塞。
juicy-jingles-bike-bell|骑行装备|Juicy Jingles 金属自行车铃|适配直径 22 至 33 毫米的自行车车把。
fruitie-cuties|可擦笔|Fruity Cuties 水果香可擦笔|水果香主题可擦笔，可更换可擦墨水替芯，款式以品牌发售规格为准。
rockin-bag-clips|厨房收纳|摇滚吉他封口夹|一组四只吉他形封口夹，适用于已开启的零食袋。
erasable-ink-refills|书写文具|三支装黑色可擦墨水替芯|一组含三支黑色可擦替芯，供品牌可擦墨水笔更换使用。
woodpecker-garden-shears|园艺工具|啄木鸟园艺修枝剪|剪头以啄木鸟鸟喙为造型，用于修剪植物叶片和茎。
light-up-pencil|绘画文具|发光石墨书写笔|石墨笔尖附近带照明，可在夜间作简单记录或速写。
capybara-erasable-gel-pens|可擦笔|水豚造型可擦中性笔|水豚造型笔尾，可擦除笔迹，兼容可擦墨水替芯。
soccer-bag-clips|厨房收纳|足球封口夹|足球图案封口夹一组共有六只。
kiko-rechargeable-pounce-play-laser|猫咪玩具|Kiko 充电式逗猫光点玩具|三种光源模式包括激光、紫外和手电照明，附充电线。
rockin-corkscrew|厨具|摇滚吉他开瓶器|吉他形螺旋开瓶器，用于打开带软木塞的酒瓶。
sombrero-citrus-squeezer|厨具|宽檐帽造型瓷制柑橘榨汁器|瓷制手动榨汁器采用宽檐帽造型，可压榨柑橘果汁。
kiko-crinkle-balls|猫咪玩具|Kiko 沙沙响逗猫球|一组十个会发出沙沙声的亮面小球。
bee-float-island|园艺工具|蜜蜂饮水软木浮岛|两块软木浮片可放在花园浅水处，为蜜蜂等昆虫提供停落点。
kobe-watermelon-lick-mat|宠物餐具|Kobe 西瓜吸附舔食垫|将适宜宠物食用的软食摊在垫上，垫可附在墙面或地面。
croissant-bath-rug|浴室地垫|牛角包棉质浴室地垫|牛角包造型浴室垫采用全棉，品牌标示可机洗。
bee-scrub-sponge|厨具|蜜蜂清洁海绵|一组两只蜜蜂造型清洁海绵，用于清洗餐具。
kobe-sheep-dog-ball|狗狗玩具|Kobe 小羊发声球|为狗狗设计的小羊主题发声球，带羊肉香味。
pickle-bath-rug|浴室地垫|酸黄瓜棉质浴室地垫|全棉酸黄瓜造型浴室垫，品牌标示可机洗。
starfish-scrub-sponge|厨具|海星清洁海绵|一组两只海星造型海绵，可用于清洗餐具。
clip-on-light|户外照明|充电式夹扣小灯|可夹在帽子、眼镜或装备上，提供三档白光和一档红光。
fish-coir-doormat|门垫|鱼形椰棕门垫|鱼形椰棕地垫配防滑底部，可铺在进门处。
pickle-mini-cross-stitch-embroidery|十字绣套件|酸黄瓜罐迷你十字绣|含竹绣绷、绣布、彩线、绣针与图示，可绣出一只酸黄瓜罐。
inkerie-glitter-gel-pens|书写文具|Inkerie 闪粉中性笔六支装|六支墨水带闪粉的彩色中性笔，可用来记笔记或做手账。
inkerie-rechargeable-led-book-light|阅读灯|Inkerie 充电夹式 LED 阅读灯|有多档照明，可夹在书本等物体上，附充电线。
inkerie-jewelry-case|首饰收纳|Inkerie 旅行首饰盒|内有镜子和四个分隔格，可收纳耳饰、戒指和手链。
inkerie-led-pocket-mirror|个护梳具|Inkerie LED 便携化妆镜|便携镜内置多档 LED 照明，附 USB-C 充电线。
inkerie-glitter-gel-ink-refills|书写文具|Inkerie 闪粉中性笔替芯|用于 Inkerie INK55 闪粉中性笔的替芯，替换后保留彩色闪粉效果。
huckleberry-telescope|户外观察玩具|Huckleberry 8 倍单筒望远镜|通过目镜观察并调整焦距，品牌标示放大倍率为 8 倍。
baby-turtle-magnets|家居收纳|小海龟磁贴六件套|六枚小海龟形磁贴，可将纸条固定在磁性表面。
crab-kitchen-timer|厨具|螃蟹造型厨房计时器|螃蟹外形的厨房计时器，无需电池。
fish-magnets|家居收纳|鱼形磁贴五件套|一组五枚鱼形磁贴，可固定纸片。
gator-phone-stand|手机支架|鳄鱼折叠钥匙扣手机支架|支架可折叠收起，支持手机竖放和横放。
watermelon-trinket-tray|首饰收纳|西瓜小物托盘|用西瓜形托盘集中放置当天佩戴的首饰或其它小件物品。
orange-trinket-tray|首饰收纳|橙子小物托盘|橙子造型托盘，用于集中收纳戒指等小件。
coffee-break-sand-timer|桌面摆件|咖啡小憩 15 分钟沙漏|以手冲咖啡为造型主题，用沙粒记录约 15 分钟。
bee-solar-string-lights|户外照明|太阳能蜜蜂装饰串灯|全长 5 米，白天用太阳能充电，夜间亮灯，可在室内或室外使用。
hot-sauce-salt-pepper-shakers|厨具|辣酱瓶造型盐胡椒调味罐|将盐罐与胡椒罐做成辣酱瓶造型，采用陶瓷制成。
dachshund-trinket-tray|首饰收纳|腊肠狗陶土小物托盘|加长的腊肠狗形陶土托盘可放首饰和零碎物件。
flexi-book-clip|阅读支架|Flexi 弹簧书页夹|用夹子让书保持翻开，弹簧可按页摞厚度调整。
cappy-the-capybara-planter-large|花盆|Cappy 水豚花盆大号|水豚造型的大号花盆，适合摆放日常盆栽。
cloud-luggage-tag|行李配件|云朵行李牌|将云朵形标签挂在箱包上，便于辨认自己的行李。
jurassic-rulers|书写文具|侏罗纪量角尺套装|恐龙主题量尺套装包含量角器和三角尺，用于测量与画线。
cappy-the-capybara-planter-small|花盆|Cappy 水豚花盆小号|小号水豚花盆，用来摆放较小的盆栽。
compression-pouch|旅行收纳|卷压式衣物压缩袋|装入衣物后卷起袋身，从气道排出空气，再锁上气道。
sleepy-cat-wireless-charger|充电器|睡猫造型无线充电座|兼容支持 MagSafe 的设备，附 USB-C 至 USB-C 连接线。
blossom-morph-teapot|茶具|Blossom 遇热显花叠放茶壶杯|壶与茶杯可叠放，注入热饮后会显现花朵。壶标示 8 盎司，杯标示 4 盎司。
decorate-your-own-cup-kit|手工套件|Crafters 马克杯装饰套件|配陶瓷杯、刷子、贴花和陶瓷装饰材料，可自制图案。
seed-garden-kit|园艺工具|种子分装标记工具盒|铁盒中含 20 个种子袋、20 个标记插牌和一支记号笔。
aluminum-bag-clips-s-10|厨房收纳|铝制封口夹十件套|十只轻便铝夹，每只带挂孔，方便夹袋或悬挂。
grid-mini-notebook-pen|笔记本|Inkerie A6 方格笔记本及迷你笔|A6 便携本有 192 页米白色方格纸，纸张定量为 80 克/平方米，附可更换 D1 笔芯的迷你笔。
dotted-mini-notebook-pen|笔记本|Inkerie A6 点阵笔记本及迷你笔|A6 规格，含 192 页米白点阵纸，随附可更换 D1 笔芯的迷你笔。
lined-mini-notebook-pen|笔记本|Inkerie A6 横线笔记本及迷你笔|192 页米白色横线纸，采用 A6 尺寸，内附可换芯迷你笔。
inkerie-bullet-journal|笔记本|Inkerie 子弹笔记本|提供 192 页定量为 80 克/平方米的纸，附绘制模板、六张贴纸和后袋。
inkerie-wellness-journal|笔记本|Inkerie 日常回顾手账|用问题提示记录日常计划和感想，共 192 页，纸张定量为 80 克/平方米。
screw-it|手动工具|Screw It! 钥匙扣迷你螺丝刀|钥匙扣式迷你螺丝刀附三个批头，可用于眼镜或小件家具等。
pup-phone-stand|手机支架|小狗木制钥匙扣手机支架|木制小狗既可挂在钥匙圈上，也可用来支起手机。
plug-play-microphone|迷你麦克风|即插即用迷你麦克风|提供 USB-C 与标准音频插头，用于借助设备内的录音应用收声。
usb-c-charging-cable|充电线|双 USB-C 棉编织充电线 2 米|两端均为 USB-C，线身采用棉编织外层，品牌标示长度 2 米。
breaking-news-mini-microphone|迷你麦克风|突发新闻造型迷你麦克风|迷你话筒兼容 USB-C，用于视频录声或唱歌。
3-in-1-charging-keyring|充电线|三合一充电钥匙扣|带 USB、USB-C 和 Lightning 端子，可从 USB 接口向相应设备连接供电。
dog-phone-stand|手机支架|榉木狗狗手机支架|榉木狗形底座可将常见智能手机竖放或横放。
cloud-earplugs|旅行收纳|云纹记忆泡棉旅行耳塞|随行盒内有四枚云纹记忆泡棉耳塞。
cloud-neck-pillow|旅行枕|云朵充气旅行颈枕|充气颈枕放气后可卷起收纳，外套可拆洗。
cloud-packing-cubes|旅行收纳|云朵行李整理袋三件套|三只不同尺寸的整理袋，可分类打包行李。
spiral-doodle-kit|绘画文具|便携螺旋绘图套件|内含 11 个绘图轮、三支笔和一本 40 页画册，可画出螺旋图案。
telescopic-mini-pen|书写文具|伸缩不锈钢迷你挂笔|不锈钢迷你笔附钥匙扣，伸长后可按普通长度握持。
capybara-magnetic-bookmarks|书签|水豚磁吸书签|水豚造型磁吸书签折合后可夹住书页。
rainbow-dachshund-markers|绘画文具|彩虹腊肠狗拼接马克笔|六支可堆叠的马克笔分别组成腊肠狗的头、身体和尾部。
ex-libris-book-stamp|书写文具|Ex-libris 藏书印章套件|印章和印泥套件，盖印后可在留白处写下藏书人姓名。
annotation-garden|便签|花园花卉索引便签|四种花卉图案各 25 张，可按颜色或花形标记书页。
piggy-bank|桌面摆件|小猪木制储蓄罐|小猪形木制存钱罐可收纳零钱，拆下背板螺丝即可开启。
book-voyager|阅读支架|Book Voyager 折叠书套支架|合起来可作书本封套，展开后可用作随身阅读支架。
cookbook-ends|厨房收纳|陶瓷食谱书立兼餐具筒|陶瓷书立也可收纳厨房用具，附竹制盖。
kidoki-wigglyworm-colorchang-straws|婴幼儿餐具|Kidoki 小虫变色吸管六支装|六支可重复使用的变色吸管，附清洁刷，品牌建议手洗。
kidoki-on-the-go-snack-boxes|婴幼儿餐具|Kidoki 可套叠随行零食盒|三只带透明视窗的盒子可以套叠收纳，品牌标示可用洗碗机清洗。
kidoki-munch-mates|婴幼儿餐具|Kidoki 彩色儿童叉勺组合|由叉和勺组成，品牌标示适用于食品接触和洗碗机清洗。
inkerie-chargecarry-phonelanyard-bl|行李配件|Inkerie 蓝色充电手机挂绳|可调节挂绳兼作 USB-C 至 USB-C 充电线，能挂在肩上或颈部。
inkerie-chargecarry-phonelanyard-pk|行李配件|Inkerie 粉色充电手机挂绳|可调节挂绳兼作 USB-C 至 USB-C 充电线，能挂在肩上或颈部。
inkerie-wireless-charger-colorblock|充电器|Inkerie 撞色 15 瓦无线充电座|品牌标示最高 15 瓦，充电面采用防滑设计，附棉编织 USB-C 线。
inkerie-wireless-charger-grid|充电器|Inkerie 方格 15 瓦无线充电座|方格图案充电座带防滑表面，标示最高 15 瓦，附编织 USB-C 线。
inkerie-perfume-atomizer|旅行收纳|Inkerie 随身香水分装喷瓶|喷瓶便于携带，附小漏斗用来分装香水。
inkerie-onthego-len-screen-cleankit|清洁用品|Inkerie 随身镜头屏幕清洁套装|带夹扣的随身清洁套装，内含 2 毫升可补充清洁液及超细纤维布。
inkerie-on-the-go-keychain-pen|书写文具|Inkerie 随行钥匙扣圆珠笔|便携圆珠笔带挂扣，笔芯采用 D1 规格。
rechargeable-headlight|户外照明|Huckleberry 感应充电头灯|可调节、可充电的头灯带感应功能，可挥手开关。
mega-rainbow-twirler|玩具|Mega 彩虹旋转玩具|通过倾斜与旋转，让彩带呈现不同立体形状。
cassette-playing-cards|纸牌桌游|磁带盒装透明扑克牌|透明防水扑克牌采用复古磁带主题，附防水盒。
dog-mini-cross-embroidery-kit|十字绣套件|金毛犬迷你十字绣套件|附绣绷、绣布、彩线与针，可绣出金毛犬图案。
burger-mini-cross-embroidery-kit|十字绣套件|汉堡迷你十字绣套件|附绣绷、绣布、彩线与针，可制作汉堡图案的小幅十字绣。
""",
}


if __name__ == "__main__":
    main()
