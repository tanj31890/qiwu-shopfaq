"""Append curated physical products from six official storefronts to the checked-in snapshots.

Usage: python collect-retail-extra.py [--cache DIR] [--output-dir DIR]
Cache files are shopfaq-plus-HOST.json, from https://HOST/products.json?limit=250.
Copy the three existing retail JSON files to the output directory before building.
Existing product records and their translations are always preserved.
"""
import argparse
import json
import re
import runpy
import subprocess
from html import unescape
from pathlib import Path

BASE = Path(__file__).resolve().parent
image_url = runpy.run_path(str(BASE / "collect-retail.py"))["image_url"]


def dictionary(rows):
    return dict(line.split("|", 1) for line in rows.strip().splitlines())


SCENTS = dictionary("""
Olympic|奥林匹克国家公园
Acadia|阿卡迪亚国家公园
Glacier|冰川国家公园
Yosemite|优胜美地国家公园
Heirloom Tomato|传家宝番茄
Misted Lime|雾中青柠
Incense & Smoke|焚香与烟木
Orange Blossom|橙花
Black Cedar & Fig|黑雪松与无花果
Dandelion & Clover|蒲公英与三叶草
Wild Neroli|野橙花
Gingerbread House|姜饼小屋
Pink Peppermint|粉红薄荷糖
Balsam Fir|香脂冷杉
Christmas Pudding|圣诞布丁
Cinnamon & Clove|肉桂与丁香
Spiced Apple|香料苹果
Gingerbread|姜饼
Balsam & Fir|香脂与冷杉
Cypress & Fir|柏木与冷杉
Winter Berry|冬日浆果
Tabac & Pine|烟草与松木
Red Apple & Pomander|红苹果与香橙球
Smoldering Embers|炭火余烬
Mistletoe & Mint|槲寄生与薄荷
Pomegranate Spruce|石榴与云杉
Wassail|热香料果酒
Pumpkin + Spice|南瓜与香料
Pomegranate & Spruce|石榴与云杉
Gardenia & Tuberose|栀子与晚香玉
Ocean Tide & Sea Salt|海潮与海盐
Salted Grapefruit|盐渍西柚
Lava Stone|熔岩石
Tobacco Patchouli|烟草与广藿香
Linen & Orris|亚麻与鸢尾根
Ocean Tide|海潮
Ginger & Teak|生姜与柚木
Warm Cider|暖苹果酒
Waikiki Waters|威基基海岸
Isla Fresca|清新海岛
Fresh Air & Sea Salt|海风与海盐
""")


def candle(p, body):
    vessel = {"Glass Candles": "玻璃杯", "Ceramic Candles": "陶瓷罐", "Tin Candles": "金属罐"}.get(p["product_type"])
    theme, _, suffix = p["title"].partition(" - ")
    amount = re.search(r"(\d+(?:\.\d+)?) oz", suffix)
    if not vessel or theme not in SCENTS or not amount:
        return
    series = re.split(r"\d", suffix)[0].strip()
    size = amount[1] + " 盎司"
    name = f"{series} {SCENTS[theme]}{vessel}香薰蜡烛（{size}）".strip()
    notes = [
        ("cherry wood dust cover", "附樱桃木防尘盖，包装上的色彩取自美国国家公园主题。"),
        ("four wicks", "大罐内配有四根烛芯。"),
        ("gingerbread house", "揭开姜饼屋造型的屋顶，里面是双芯蜡烛。"),
        ("four-leaf clover lid", "杯盖做成手绘四叶草的形状。"),
        ("maneki-neko lid", "玻璃杯搭配手绘招财猫造型陶瓷盖。"),
        ("tree-shaped vessel", "烛罐做成圣诞树形状，可作桌面节庆摆饰。"),
        ("dice vessel", "陶瓷罐做成骰子形状，并配有同款盖子。"),
        ("hang tag", "包装附装饰吊牌，可以直接写下送礼人与收礼人。"),
        ("electroplated glass", "电镀玻璃杯配玻璃盖，可收纳小物。"),
        ("ribbed glass", "杯壁带有纵向纹理，外盒绘有节庆插画。"),
        ("illustrated holiday scenes", "金属罐印着节庆场景，用完可清洁后收纳小物。"),
        ("storage jar", "容器借用了储物罐的造型，蜡用尽后可作小罐使用。"),
        ("two-wick", "罐内采用双芯设计。"),
    ]
    detail = next((s for pattern, s in notes if pattern in body.lower()), "")
    copy = f"{SCENTS[theme]}主题的{vessel}蜡烛，每罐标示 {size}。" + detail
    return "香薰蜡烛", name, copy, {"容器": vessel, "标示重量": size}


THEMES = dictionary("""
Christmas Flight|圣诞飞行
Christmas in Brooklyn|布鲁克林的圣诞节
English Seaside Christmas|英格兰海滨圣诞
Holiday Market By the Sea|海边节日集市
Christmas Cats|圣诞猫咪
Christmas in Edinburgh|爱丁堡的圣诞节
Christmas Village|圣诞村庄
Love of Pollinators|探访传粉动物
Garden Party|花园聚会
Sorcerer's Workshop|魔法师工坊
English Cottage Library|英式乡舍图书室
Books & Tea by the Sea|海边书茶时光
French Medieval Songbirds|法国中世纪鸣禽
Paris in Autumn|巴黎之秋
Artists in Amsterdam|阿姆斯特丹的艺术家
Autumn Cottage|秋日乡间小屋
Country Fair|乡村集市
Forest Dream|森林之梦
Mediterranean Table|地中海餐桌
New England Wharf|新英格兰码头
Alchemist's Art Studio|炼金术士的画室
Little Farm|小小农场
Strawberry Kitchen|草莓厨房
Harvest Kitchen|丰收厨房
English Pastures|英格兰牧场
English Flower Shop|英式花店
Bountiful Mushrooms|缤纷蘑菇
French Flower Garden|法式花园
Birds by the Sea|海滨鸟群
Petite Pets|小小宠物
Love of Dragons|龙的世界
Explorers School of Magic|探险家魔法学校
Artists in Venice|威尼斯的艺术家
Sorcerer's Den|魔法师的密室
Alchemist's Forest|炼金术士的森林
Scottish Isle|苏格兰岛屿
Horoscopes|十二星座
Village by the Sea|海边村庄
Naturalist's Cat|博物学家的猫
USA Map|美国地图
English Cottage Christmas|英式乡舍圣诞
Paris Christmas|巴黎圣诞
Holiday Bakery|节日面包坊
Christmas Songbirds|圣诞鸣禽
Christmas in the Square|广场上的圣诞节
Swedish Holiday Kitchen|瑞典节日厨房
Dinosaur Alphabet|恐龙字母表
Fall in Brooklyn|布鲁克林之秋
Fall Apple Picking|秋日采苹果
Village Orchard|乡村果园
Alchemist's Greenhouse|炼金术士的温室
Stone Fruit Still Life|核果静物画
Moon Garden|月光花园
Paradise Garden|乐园花圃
Cottage at Dusk|黄昏小屋
Floral Cupboard|繁花橱柜
Seeds & Flowers|种子与花朵
Victorian Kitchen|维多利亚式厨房
Garden Animals|花园动物
Yumi's Village|由美的村庄
Seasons in Kyoto|京都四季
Seahorses, Shells & Coral|海马、贝壳与珊瑚
Love of Octopuses & Friends|章鱼和海洋伙伴
Wild Animals|野生动物
Farm|农场
Magical Creatures|奇幻生物
Construction Vehicles|工程车辆
Sea Life|海洋生物
Dinosaur|恐龙
Alchemist's Cabinet|炼金术士的收藏柜
Seaside Peeps|海滨伙伴
Construction|建筑工地
Tree of Life|生命之树
Axolotl|美西螈
Butterfly|蝴蝶
Woodland|林地
Victoria's Butterflies|维多利亚的蝴蝶
Vehicles|交通工具
Rainbow|彩虹
Capybara & Sun|水豚与太阳
Mushroom|蘑菇
Fawn & Sun|小鹿与太阳
Shark|鲨鱼
Our Planets|太阳系行星
Rainbow Colors|缤纷彩虹
Yumi's Mushroom House|由美的蘑菇屋
Flora's|弗洛拉
Victoria's|维多利亚
""")


def eeboo(p, body):
    title = p["title"]
    theme = next((t for t in sorted(THEMES, key=len, reverse=True) if title.startswith(t + " ")), None)
    if not theme or re.search("Bundle|Assortment", title) or "bundle" in p["product_type"].lower():
        return
    subject = THEMES[theme]
    facts = {}
    if "Puzzle" in title:
        count = re.search(r"(\d+) (?:Piece|Round)", title)
        if not count:
            return
        category = "拼图"
        kind = "圆形拼图" if "Round" in title else "拼图"
        name = f"{subject} {count[1]} 片{kind}"
        facts["片数"] = count[1] + " 片"
        copy = f"用 {count[1]} 片拼出「{subject}」主题插画。"
        dimension = re.search(r'(?:completed|assembled) puzzle:\s*(\d+(?:\.\d+)?)[”"″]?\s*[×x]\s*(\d+(?:\.\d+)?)[”"″]',body,re.I)
        if dimension:
            facts["拼成尺寸"] = f"{dimension[1]} × {dimension[2]} 英寸"
            copy += f"拼成后约 {facts['拼成尺寸']}。"
        if "full-color insert" in body.lower():
            copy += "盒内附彩色参考图，可对照寻找细节。"
        elif "informational poster" in body.lower():
            copy += "盒内另附知识海报。"
    else:
        category = "绘画文具"
        if "Coloring Book" in title:
            kind = "折页涂色本" if "Fold-Out" in title else "方形涂色本"
            copy = f"以{subject}为主题的线稿涂色本。"
            if "16 bold-lined" in body:
                copy += "书中有 16 幅粗线条场景，便于沿轮廓填色。"
        elif "Sketchbook" in title:
            kind = "硬壳速写本" if "Hardcover" in title else "速写本"
            copy = f"封面采用{subject}主题插画，可作日常写生和绘画练习本。"
            if "spiral" in body.lower():
                copy += "采用螺旋装订，翻页时可以把封面折到背后。"
        elif "Pencils" in title:
            number = re.search(r"\b(\d+)\b", title)
            kind = ("迷你水溶彩铅" if "Mini Watercolor" in title else "水溶彩铅" if "Watercolor" in title else
                    "粗杆彩铅" if "Jumbo" in title else "双头彩铅" if re.search("double[ -]sided",title,re.I) else "彩色铅笔")
            copy = f"{subject}主题包装的{kind}。"
            if number:
                facts["每套支数"] = number[1] + " 支"
                kind += f"（{number[1]} 支）"
            if "watercolor" in title.lower():
                copy += "可先用铅笔上色，再以湿画笔晕染。"
            if "sharpener" in body.lower():
                copy += "套装附卷笔刀。"
            elif "pre-sharpened" in body.lower():
                copy += "出厂时已削好笔尖。"
            elif "double-sided" in body.lower():
                copy += "笔杆两端可用于不同颜色。"
        else:
            return
        name = subject + kind
    for artist in ("Uta Krogmann", "Victoria Ball", "Linda Bleck", "Abby Jacobs", "Monika Forsberg", "Jill Howarth", "Sarah Walsh", "Kaly Quarles"):
        if artist in body:
            facts["插画作者"] = artist
            break
    return category, name, copy, facts


def cycling(p, body):
    title = " ".join(p["title"].split())
    typ = p["product_type"]
    if typ == "MULTI-TOOLS":
        kind = "骑行多功能工具"
        if "magnetic" in body.lower() and "quick" in body.lower():
            copy = "侧板集成磁吸链条快扣收纳位，可随车携带，途中取用。"
        elif "stainless steel" in body.lower():
            copy = "工具采用不锈钢部件，折合后可收进随车工具包。"
        else:
            copy = "工具头收在侧板之间，折叠后便于携带，可用于途中调整自行车部件。"
    elif typ in ("FLOOR PUMPS", "HAND PUMP"):
        kind = "立式打气筒" if typ == "FLOOR PUMPS" else "便携打气筒"
        copy = ("使用 Clik Valve 接口为车胎充气。" if "clik valve" in body.lower() or "clík valve" in body.lower() else
                "用于自行车轮胎补气。")
        if "wood handle" in body.lower():
            copy += "配木质握把。"
        if "frame mount" in body.lower():
            copy += "随附车架固定座。"
    elif typ == "LED LIGHTING":
        kind = ("前后车灯套装" if "PAIR" in title else "头盔灯" if "HELMET" in title else
                "自行车尾灯" if "REAR" in title or "taillight" in body[:100].lower() else
                "自行车前灯" if "FRONT" in title or "road drive 500" in title.lower() else None)
        if kind is None:
            return
        copy = {"前后车灯套装":"这组车灯包含前灯和尾灯，可分别安装在车身前后。","自行车尾灯":"安装在车身后方向后方提供灯光提示。","自行车前灯":"安装在车身前方，用于骑行照明。","头盔灯":"配合头盔固定座使用，照明方向可随头部转动。"}[kind]
    else:
        return
    model = re.sub(r"\b(FRONT|REAR|PAIR)\b", "", title)
    facts = {"器材类型":kind}
    features = []
    if re.search("usb[ -]c",body,re.I) and "usb" in body.lower() and "charg" in body.lower():
        features.append("USB-C 充电")
    if "ipx7" in body.lower():
        features.append("IPX7 防水等级")
    if "user-replaceable battery" in body.lower():
        features.append("可自行更换电池")
    if features:
        facts["产品特性"] = "、".join(features)
        copy += "品牌列出的特性包括" + facts["产品特性"] + "。"
    return "骑行装备", " ".join(model.split()) + " " + kind, copy, facts


def peripherals(p, body):
    title = p["title"]
    if p["product_type"] not in {"Custom Keyboards","Slim Keyboards","Mice","Wired Keyboards","Keyboard"}:
        return
    m = re.match(r"(Keychron|Lemokey) ([A-Z0-9][\w-]*(?: (?:Pro|Max|SE|Ultra|Hybrid|HE|8K|60|QMK))*)\b",title)
    if not m:
        return
    model = re.sub(r" Ultra$", "", m[2]) if "Ultra-Slim" in title else m[2]
    if "Mouse" in title:
        kind = ("无线轨迹球鼠标" if "Trackball" in title else "人体工学无线鼠标" if "Ergonomic" in title else
                "轻量无线鼠标" if "UltraLight" in title else "无线鼠标" if "Wireless" in title else "鼠标")
    elif "Keypad" in title or "Number Pad" in title:
        kind = "数字小键盘" if "Number Pad" in title else "可编程小键盘"
    elif "Keyboard" in title:
        kind = ("超薄" if "Ultra-Slim" in title else "") + ("无线" if "Wireless" in title else "有线" if "Wired" in title else "")
        kind += ("折叠键盘" if "Foldable" in title else "双轴键盘" if "Hybrid" in title else
                 "磁轴键盘" if "Magnetic" in title else "机械键盘" if "Mechanical" in title else "键盘")
    else:
        return
    edition = next((zh for en, zh in [("Japan JIS","日规 JIS"),("ISO","ISO 布局"),("All-Wood","木质特别版"),("Resin Edition","树脂版"),("Concrete Edition","混凝土版")] if en in title), "")
    name = model + " " + kind + ("（" + edition + "）" if edition else "")
    facts = {}
    layout = re.search(r"\b(?:layout:\s*|with a[n]? )(\d{2,3}%)",body,re.I)
    if layout and "键盘" in kind:
        facts["键盘布局"] = layout[1]
    dpi = re.search(r"\bDPI:\s*(?:up to )?([\d,]+)",body,re.I)
    if dpi:
        facts["标示最高灵敏度"] = dpi[1] + " DPI"
    if re.search(r"(?:2\.4\s*GHz.{0,35}Bluetooth.{0,40}(?:wired|USB)|2\.4\s*GHz.{0,35}Bluetooth.{0,40}wired)",body,re.I):
        facts["连接方式"] = "2.4 GHz、蓝牙、有线"
    battery = re.search(r"Battery:\s*([\d,]+)\s*mAh",body,re.I)
    if battery:
        facts["电池容量"] = battery[1] + " mAh"
    if re.search(r'\bhot[- ]swappable\b', body,re.I) and "键盘" in kind:
        facts["轴体安装"] = "支持热插拔"
    if "four-key keypad" in body.lower():
        facts["按键数量"] = "4 个"
    if "34 mm thumb trackball" in body.lower():
        facts["轨迹球"] = "34 毫米拇指球"
    copy = f"{m[1]} 的 {model} {kind}。"
    for label, phrase in [("键盘布局","采用{}布局。"),("连接方式","支持{}三种连接方式。"),("轴体安装","轴体可热插拔更换。"),("电池容量","内置 {} 电池。"),("轨迹球","采用{}。"),("按键数量","可编程按键共{}。"),("标示最高灵敏度","品牌标示最高灵敏度为 {}。")]:
        if label in facts:
            copy += phrase.format(facts[label])
    if not facts:
        if "keychron launcher" in body.lower():
            copy += "支持通过 Keychron Launcher 调整设置。"
        elif "pixart 3955" in body.lower():
            copy += "搭载 PixArt 3955 传感器。"
        elif not edition:
            return
    return "电脑外设", name, copy, facts


def pet(p,body):
    title = p["title"].replace("®","").replace("™","")
    if p["product_type"] not in ("Toy","Feeding","Bowl & Mat","Beds & Mats"):
        return
    patterns = [
        ("Toppl Stopper","Toppl 填装塞","填装或冷冻食物时用来封住 Toppl 开口并帮助立稳。喂食或玩耍前须取下配件。"),
        ("Feast Mat","双面慢食垫","深槽一面可放颗粒食物，翻面则可铺抹湿食供狗狗舔食。"),
        ("Qwizl","Qwizl 藏食棒","贯通孔可夹住条形零食，侧边开口让狗狗闻到藏在里面的食物。"),
        ("Toppl","Toppl 藏食杯","圆钝的内齿围成凹槽，可填入犬粮或零食，让狗狗慢慢取食。"),
        ("Hurley","Hurley 骨形玩具","骨头外形适合叼取，材质有弹性且可漂浮，可用于抛接游戏。"),
        ("Skamp","Skamp 三瓣拉扯玩具","三瓣外形配中空结构，可用于抛接和拔河，也可浮在水面。"),
        ("Tux","Tux 藏食玩具","三个凸起之间设有藏食凹槽，可放入饼干或抹酱。"),
        ("Boundr","Boundr 弹力球","中空球体便于叼取和抛接，也能浮在水面。"),
        ("Zisc","Zisc 软飞盘","盘身柔韧而轻，可用于户外抛接，也能漂浮。"),
        ("Sailz","Sailz 环形飞盘","飞盘中央留孔，落地后方便狗狗叼起。"),
        ("Bumi","Bumi 拉扯玩具","S 形结构在拉扯时可以伸长，也适合抛出后让狗狗衔回。"),
        ("Jive","Jive 弹跳球","球落地后会不规则弹跳，可用于追逐和衔回游戏。"),
        ("Rumpus","Rumpus 三瓣玩具","三个凸起让玩具可以摇摆和滚动，材质也能漂浮。"),
        ("Big Sky Blanket","Big Sky 宠物毯","可铺在沙发、床面或汽车座椅上，隔开毛发和泥土。"),
        ("The Dog's Best Friend Game","家庭人犬互动桌游","玩家按卡牌上的挑战与狗狗互动，遇到不合适的活动可以跳过。"),
    ]
    colours = {"Periwinkle":"长春花蓝","Waves":"波纹","Bubbles":"气泡","Mint":"薄荷绿","Clover":"三叶草绿","Geranium":"天竺葵红","Holiday":"节日款","River":"河水蓝","Halloween":"万圣节款","Winter Red":"冬日红","Holly Swirl":"冬青混色","Clover/Winter Red":"绿红配色","Eggplant":"茄紫","Aqua Swirl":"水蓝混色","Bubblegum Swirl":"泡泡糖混色","Aqua":"水蓝","Teal":"蓝绿","Ruby":"宝石红"}
    for marker, kind, copy in patterns:
        if marker not in title:
            continue
        details = [zh for en,zh in sorted(colours.items(),key=lambda kv:-len(kv[0])) if en in title]
        style = []
        if "Bubbles" in title or "Waves" in title:
            style.append("气泡" if "Bubbles" in title else "波纹")
        colour = next((label for label in details if label not in ("气泡","波纹")), "")
        if colour:
            style.append(colour)
        if "Limited Edition" in title:
            style.append("限定款")
        if "2-Pack" in title:
            style.append("两件装")
        return "宠物用品",kind + ("（" + " · ".join(style) + "）" if style else ""), copy, {"产品类型":kind}
    if "plush toys" in body.lower() and "reinforced fabric" in body.lower():
        return "宠物用品", f"{title} 加固布面犬用毛绒玩具", "Rowdies 系列采用加固面料，保留毛绒表面，供狗狗叼取和玩耍。", {"系列":"Rowdies","面料设计":"加固布面"}


def bottle(p,body):
    title = p["title"]
    match = re.match(r"(\d+)oz (.+)",title)
    if p["product_type"] not in ("Bottle","Mugs","Cups & Tumblers") or not match:
        return
    cap = next((zh for en,zh in [("Twist Cap","旋转吸管盖"),("Café Cap","咖啡盖"),("Arch Loop Cap","拱形提环盖"),("Loop Cap","提环盖"),("Flip Seal Sport Cap","翻盖运动瓶盖"),("Bamboo Cap","竹面瓶盖"),("Chug Cap","畅饮盖"),("Straw Lid","吸管盖")] if en in title), "")
    size = match[1] + " 液量盎司"
    kind = ("矮身随行杯" if "Lowball" in title else "儿童学饮壶" if "Sippy" in title else "儿童水杯" if "Kid's" in title else "露营马克杯" if "Camp Mug" in title else "马克杯" if "Mug" in title else "随行杯" if "Tumbler" in title else "品脱杯" if "Pint Cup" in title else "水壶" if p["product_type"] == "Bottle" else "")
    if not kind:
        return
    series = next((s+" " for s in ["TKWide","Rise Reflect","Rise Classic","Rise","Classic","Wide"] if s in title), "")
    suffix = title.partition(" - ")[2]
    design = {"Heart Lake":"心湖","Gold Floral":"金色花卉","Mossy Oak":"Mossy Oak","Winter Fox":"冬日狐狸","Snowflakes":"雪花","Polar Bears":"北极熊","Santa Cruz":"Santa Cruz","Santa Cruz - Screaming Grizzly":"Santa Cruz 咆哮灰熊","Poppies":"罂粟花","Fall Flowers":"秋花","Lily of the Valley":"铃兰","Santa Cruz - Screaming Hand":"Santa Cruz 呐喊之手"}
    if suffix and suffix not in design:
        return
    if "non-insulated" in body.lower() and "single-wall" in body.lower():
        construction = "单层壶身"
    elif re.search(r"double[- ]wall vacuum insulation",body,re.I):
        construction = "双层真空隔热"
    else:
        construction = ""
    name = f"{series}{kind}（{size}" + (" · " + cap if cap else "") + (" · "+design[suffix] if suffix else "") + "）"
    facts = {"容量":size}
    copy = f"{series}{kind}，标示容量为 {size}。"
    if cap:
        facts["盖型"] = cap
        copy += f"配{cap}。"
    if construction:
        facts["杯壶结构"] = construction
        copy += f"采用{construction}设计。"
    if re.search(r"90% post-consumer recycled (?:18/8 )?stainless steel",body,re.I):
        facts["不锈钢再生料比例"] = "90% 消费后再生料"
        copy += "不锈钢用料中有 90% 来自消费后回收材料。"
    return "随行杯壶",name,copy,facts


SOURCES = (
    ("paddywax","Paddywax","paddywax.com",candle,52),
    ("eeboo","eeBoo","eeboo.com",eeboo,100),
    ("lezyne","Lezyne","ride.lezyne.com",cycling,58),
    ("keychron","Keychron","www.keychron.com",peripherals,64),
    ("westpaw","West Paw","www.westpaw.com",pet,56),
    ("kleankanteen","Klean Kanteen","www.kleankanteen.com",bottle,56),
)

OPTION_NAMES = {"color":"颜色","size":"尺寸","title":"款式","type":"类型","version":"版本","layout":"键位布局","switch":"轴体","switches":"轴体","switch option":"轴体选项","switch type":"轴体类型","layout version":"键位版本","layout versions":"键位版本","material":"材质","combo":"组合","keyboard frame":"键盘边框","hardware interface":"硬件接口","sensor":"传感器","option":"选项","chuck":"气嘴接头","valve head":"气嘴","valve type":"气嘴类型","connector type":"接口类型","product type":"款式","loaded kit":"套件配置","tool kit":"工具组合","remote switch":"遥控开关","mount options":"安装选项","type and color":"款式与配色","backlight":"背光","model":"型号","colorways":"配色","keyboard frame or mouse body":"外壳","keyboard version":"键盘版本"}


def load_feed(host, cache):
    if cache is not None:
        raw = (cache / f"shopfaq-plus-{host}.json").read_bytes()
    else:
        raw = subprocess.check_output(["curl.exe","-fsSL","--max-time","45",f"https://{host}/products.json?limit=250"])
    return json.loads(raw)["products"]


def product_record(p, prefix, brand, host, category, facts):
    images = [im for im in p["images"] if image_url(im.get("src"))]
    if not images or not re.fullmatch(r"[a-zA-Z0-9-]+",p["handle"]):
        return
    main = images[0]["src"]
    options = [(f"option{o['position']}", "磁轴配置" if o["name"] == "Keychron Ultra-Fast Lime Magnetic Switch" else OPTION_NAMES.get(o["name"].casefold(),o["name"]))
               for o in sorted(p["options"], key=lambda o:o["position"]) if o["values"] != ["Default Title"]]
    variants = []
    for v in p["variants"]:
        attrs = {label:v[key] for key,label in options if v.get(key)}
        available = v["available"] is True
        variants.append({"id":f"RETAIL-{prefix}-{v['id']}","attributes":attrs,"sku":v.get("sku"),
                         "image":image_url((v.get("featured_image") or {}).get("src")),
                         "stock":1+int(v["id"])%16 if available else 0,"available":available})
    if not any(v["available"] for v in variants):
        return
    return {"id":f"RETAIL-{prefix}-{p['id']}","name":" ".join(p["title"].split()),"category":category,
            "brand":brand,"url":f"https://{host}/products/{p['handle']}","image":main,"variants":variants,
            "facts":facts,"images":list(dict.fromkeys([main]+[im["src"] for im in images if not im.get("variant_ids")]))[:6]}


def build(output, cache=None):
    paths = [output / n for n in ("retail-products.json","retail-zh.json","retail-copy-zh.json")]
    items, names, copy = [json.loads(path.read_bytes()) for path in paths]
    ids = {p["id"] for p in items}
    titles = {p["name"].casefold() for p in items}
    localized = {(p["brand"],names.get(p["id"])) for p in items}
    for prefix,brand,host,describe,limit in SOURCES:
        kept = sum(p["id"].startswith(f"RETAIL-{prefix}-") for p in items)
        for p in load_feed(host,cache):
            if kept >= limit:
                break
            title = " ".join(p["title"].split())
            if (f"RETAIL-{prefix}-{p['id']}" in ids or title.casefold() in titles or len(title)>96
                or re.search(r"\b(bundle|wholesale|sale|clearance|download|digital|gift card|mystery)\b",title,re.I)):
                continue
            body = " ".join(unescape(re.sub(r"<[^>]+>"," ",p.get("body_html") or "")).split())
            entry = describe(p,body)
            if not entry:
                continue
            category,name,summary,facts = entry
            if (brand,name) in localized:
                continue
            record = product_record(p,prefix,brand,host,category,facts)
            if not record:
                continue
            items.append(record)
            names[record["id"]] = name
            copy[record["id"]] = summary
            localized.add((brand,name))
            ids.add(record["id"])
            titles.add(title.casefold())
            kept += 1
        print(brand,kept)
    for path,data in zip(paths,(items,names,copy)):
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print("Total",len(items),sum(len(p["variants"]) for p in items))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache",type=Path)
    cli.add_argument("--output-dir",type=Path,default=BASE)
    args = cli.parse_args()
    build(args.output_dir,args.cache)
