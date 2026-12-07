"""Fictional storefront assortment with independent item and variant records."""

from decimal import Decimal, InvalidOperation
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re

from store_field_roles import RETAIL_CATEGORY_FIELD_ROLES, RETAIL_FIELD_ROLES, RETAIL_SIZE_ROLE

# Category, field name, families, and the ten published variant labels.
ASSORTMENT = (
    ("服饰", "尺码", "圆领棉T恤/宽松衬衫/针织开衫/轻薄风衣/直筒牛仔裤/运动短裤/百褶裙/抓绒卫衣",
     "XS/S/M/L/XL/2XL/3XL/4XL/5XL/6XL"),
    ("鞋包", "颜色", "通勤托特包/帆布双肩包/旅行收纳包/迷你斜挎包/软底室内鞋/运动鞋袋/零钱包/电脑内胆包",
     "燕麦白/可可棕/松石绿/烟雨蓝/桃豆粉/石墨灰/柠檬黄/米杏色/砖红色/奶油紫"),
    ("食品", "净含量", "烘烤燕麦片/海盐苏打饼/山楂果糕/冻干草莓/原味玉米片/黑芝麻糊/红枣米饼/糙米米线",
     "50克/80克/100克/120克/150克/180克/200克/250克/300克/500克"),
    ("饮品", "标示容量", "无糖乌龙茶/柚子气泡水/苹果汁/低糖豆乳/燕麦饮/绿茶饮/红茶饮/椰子水",
     "180毫升/200毫升/220毫升/250毫升/300毫升/330毫升/400毫升/450毫升/500毫升/750毫升"),
    ("药品标签", "包装数量", "口服片剂演练/颗粒剂演练/胶囊剂演练/软膏剂演练/外用溶液演练/含片演练/膏贴演练/滴剂演练",
     "1盒/2盒/3盒/4盒/5盒/6盒/7盒/8盒/9盒/10盒"),
    ("家居收纳", "标示外宽", "织物收纳篮/桌面理线盒/抽屉整理盘/帆布衣物袋/浴室置物托盘/车载折叠箱/床下收纳盒/柜门挂袋",
     "15cm/18cm/20cm/22cm/25cm/28cm/30cm/34cm/38cm/42cm"),
    ("厨具", "容量", "便携餐盒/玻璃调料罐/咖啡分享壶/保温杯/不锈钢量杯/密封冷泡壶/带盖汤盅/烘焙搅拌碗",
     "150毫升/220毫升/300毫升/360毫升/430毫升/500毫升/580毫升/650毫升/750毫升/1000毫升"),
    ("文具", "外观款式", "点阵手账/线圈速记本/纸胶带/可擦白板笔/书签尺/档案袋/笔袋/桌面便签",
     "原野/暖橘/茶白/山茶/砂岩/森林/湖蓝/云灰/夜紫/浅粉"),
    ("玩具", "包装款式", "木质积木/棋类桌游/布艺手偶/纸质拼图/轨道小车/动物拼插件/彩沙画套装/卡牌记忆游戏",
     "森林/海洋/果园/车站/星空/厨房/动物园/露营/花房/雪山"),
    ("数码配件", "标示长度", "软硅胶数据线/桌面延长线/便携音频线/高速网线/显示连接线/尼龙转接线/磁吸理线带/桌面光纤线",
     "20cm/30cm/50cm/70cm/90cm/100cm/120cm/150cm/180cm/200cm"),
    ("户外运动", "颜色", "运动头带/速干毛巾/露营餐具袋/骑行袖套/跑步臂带/露营地垫/户外防水袋/健身拉伸带",
     "珊瑚橙/曜石黑/湖水绿/雾蓝/浅卡其/牛仔蓝/莓果红/霞粉/藤黄/松针绿"),
    ("饰品", "外观款式", "串珠手链/蝴蝶发夹/几何胸针/系带挂饰/织物耳饰/珐琅吊坠/胸花/钥匙挂饰",
     "海盐/蜜桃/橘子/云朵/风铃/山雀/蘑菇/花瓣/溪水/奶茶"),
)

EXTRA_FAMILIES = (
    '罗纹背心/连帽外套/长袖打底衫/羊毛围巾/工装长裤/棉质睡衣/瑜伽上衣/半拉链套头衫',
    '束口运动包/硬壳眼镜袋/便携鞋盒/单肩邮差包/折叠购物袋/格纹手拎袋/旅行双肩包/卡片套',
    '紫薯脆片/桂花藕粉/无糖玉米饼/南瓜籽仁/即食杂粮粥/菌菇汤料包/芒果干/全麦面包干',
    '青梅汁/大麦茶/苏打水/葡萄汁/带果肉橙饮/乌梅饮/奇亚籽饮/柠檬茶',
    '口腔喷雾标签演练/鼻用喷剂标签演练/外用散剂标签演练/乳膏标签演练/凝胶标签演练/糖浆标签演练/洗剂标签演练/泡腾片标签演练',
    '书桌抽屉盒/文件收纳架/手工工具箱/衣帽挂架/钥匙托盘/被褥收纳卷袋/折叠杂物筐/隔层收纳架',
    '硅胶辅食盒/刻度调奶杯/双耳炖锅/微波蒸盒/茶叶罐/蛋糕量勺/滤网壶/冰格储存盒',
    '活页错题本/颜色索引贴/编目卡/孔夹文件册/钢笔收纳筒/便携素描本/笔芯套盒/姓名贴',
    '桌面滚球/几何串珠/配对纸牌/拼图绘本/涂色拼板/模型积木车/磁力字母板/迷你钓鱼盘',
    '显示器绑带/音频转接线/设备供电延长线/键盘连接线/桌面音箱连接线/便携打印连接线/工程网线/鼠标充电线',
    '露营收纳绳/球拍手胶/户外遮阳帽/轻便运动腕带/训练握力圈/球鞋保护袋/徒步防尘套/运动水杯挂扣',
    '缎带发圈/立体发梳/布艺项链/小花戒指/围巾扣/手机腕绳/相册挂坠/软陶发卡',
)

DETAILS = {
    "服饰": ("面料标示", "棉混纺", "洗护信息", "以商品洗标为准"),
    "鞋包": ("包装数量", "1件", "外观说明", "见所选颜色的模拟样品"),
    "食品": ("包装形式", "独立零售袋", "配料与过敏原", "模拟样品，购买前核对实际包装标签"),
    "饮品": ("包装形式", "零售瓶", "配料与过敏原", "模拟样品，购买前核对实际包装标签"),
    "药品标签": ("资料范围", "虚构包装标签样例", "适用边界", "模拟练习；不用于诊断、选药、用药或剂量判断"),
    "家居收纳": ("包装数量", "1件", "核对范围", "所选规格的静态外宽"),
    "厨具": ("包装数量", "1件", "容量说明", "标示容量，非建议装填量"),
    "文具": ("包装数量", "1件", "版本说明", "核对当前封面或外观款式"),
    "玩具": ("包装数量", "1套", "安全标示", "适用年龄与小零件警告以实际标签为准"),
    "数码配件": ("包装数量", "1件", "兼容说明", "仅有长度资料，接口和协议待核对"),
    "户外运动": ("包装数量", "1件", "外观说明", "见当前颜色的模拟样品"),
    "饰品": ("包装数量", "1件", "材质说明", "模拟品未提供可核验的金属成分资料"),
}


def assortment(value_for):
    documents = []
    for group, (category, label, families, variants) in enumerate(ASSORTMENT, 1):
        key1, value1, key2, value2 = DETAILS[category]
        names = (families + "/" + EXTRA_FAMILIES[group - 1]).split("/")
        labels = variants.split("/")
        for family, name in enumerate(names, 1):
            published = labels[:5] if family % 2 else labels[5:]
            for option, variant in enumerate(published, 1):
                sku = f"SHOP-{group:02}-{family:02}-{option:02}"
                product = f"{name} · {variant}"
                title = f"{product}模拟商品标签"
                fields = {label: value_for(variant), key1: value_for(value1), key2: value_for(value2)}
                if category == "服饰":
                    index = labels.index(variant)
                    label_fields = {"洗涤方式": "模拟洗标：30°C轻柔机洗" if family % 3 else "模拟洗标：手洗",
                                    "上衣成衣胸围": f"{84 + index * 6 + (family % 4) * 2}cm"}
                    if name.endswith(("裤", "裙")):
                        label_fields.pop("上衣成衣胸围")
                        label_fields["成衣腰围"] = f"{62 + index * 5 + family % 4}cm"
                    fields.update({name: value_for(value) for name, value in label_fields.items()})
                if category == "食品":
                    recipes = ("燕麦、米粉、食用植物油", "小麦粉、植物油、海盐", "山楂、白砂糖",
                               "草莓", "玉米、海盐", "黑芝麻、米粉", "大米、红枣", "糙米、水",
                               "紫薯、植物油", "莲藕粉、桂花", "玉米粉、水", "南瓜籽仁",
                               "大米、燕麦", "香菇、胡萝卜", "芒果", "全麦小麦粉、牛奶")
                    ingredients = recipes[family-1]
                    listed = [name for name in ("小麦", "芝麻", "牛奶") if name in ingredients]
                    fields.pop("配料与过敏原", None)
                    fields["配料表"] = value_for("模拟标签：" + ingredients)
                    fields["过敏原提示"] = value_for(
                        "模拟标签列明：" + "、".join(listed) if listed else "这份模拟标签未列过敏原，不能据此确认不含")
                documents.append(dict(id=sku, product=product, category=category, condition=variant,
                                      title=title, source=title, status="active", fields=fields,
                                      store=dict(group=f"SET-{group:02}-{family:02}", name=name,
                                                 attributes={label: variant}, stock=2 + ((family+group+option*3) % 19)),
                                      roles={field: (product, sku, field) for field in fields}))
    return tuple(documents)


@lru_cache(maxsize=1)
def sourced_products():
    snapshot = Path(__file__).with_name("retail-products.json")
    return json.loads(snapshot.read_text(encoding="utf8"))


def brand_part_number(brand, variant):
    code = (variant.get("sku") or "").strip()
    if code == variant["id"]:
        return ""
    # Observed source placeholders span unrelated sizes or products. Brooklinen's
    # color1 values repeat the colour selector across different bed sizes.
    if brand == "Ten Little" and code.upper() == "HOLD":
        return ""
    if brand == "Brooklinen" and (code.upper() == "DNU" or code.lower().startswith("color1=")):
        return ""
    return code


def sourced_documents(value_for):
    documents = []
    translations = json.loads(Path(__file__).with_name("retail-zh.json").read_text(encoding="utf8"))
    overviews = json.loads(Path(__file__).with_name("retail-copy-zh.json").read_text(encoding="utf8"))
    for item in sourced_products():
        field_roles = RETAIL_FIELD_ROLES | RETAIL_CATEGORY_FIELD_ROLES.get(item["category"], {})
        gift_card = "gift card" in item["name"].casefold()
        title_facts = {}
        # This is an explicit grade in the published refill name. Variant facts
        # override it when the retailer offers different grades under one title.
        if item["category"] == "书写文具" and re.search(r"\bLead Refill\b", item["name"], re.I):
            grades = set(re.findall(r"\b(?:HB|[2-9]?[BH]|F)\b", item["name"]))
            if len(grades) == 1:
                title_facts["铅芯硬度"] = grades.pop()
        if item["category"] == "充电线":
            # A single USB-C mention cannot identify both plug ends.
            connectors = re.findall(r"\b(USB[- ]?[AC]|Lightning)\s+to\s+(USB[- ]?[AC]|Lightning)\b",
                                    item["name"], re.I)
            if len(connectors) == 1:
                labels = {"usba": "USB-A", "usbc": "USB-C", "lightning": "Lightning"}
                title_facts["线缆两端接口"] = " ↔ ".join(
                    labels[re.sub(r"[- ]", "", name).casefold()] for name in connectors[0])
        for variant in item["variants"]:
            raw_attributes = variant["attributes"]
            attributes = raw_attributes
            if gift_card:
                attributes = {("面额" if label == "尺码" else label): value for label, value in raw_attributes.items()}
            condition = " / ".join(raw_attributes.values()) or "标准款"
            if sum(v["attributes"] == raw_attributes for v in item["variants"]) > 1:
                condition += " / " + variant["id"]
            fields = {**title_facts, **attributes, **item.get("facts", {}), **variant.get("facts", {}), "品牌": item["brand"]}
            manufacturer_code = brand_part_number(item["brand"], variant)
            if manufacturer_code:
                fields["品牌货号"] = manufacturer_code
            roles = {name: field_roles[name] for name in fields if name in field_roles}
            pack=attributes.get("包装规格","")
            sachets=re.fullmatch(r"([1-9]\d*) ct tea bags?",pack,re.I)
            if not sachets and fields.get("产品形态") in ("袋泡", "冷泡茶包"):
                sachets=re.fullmatch(r"([1-9]\d*) Count(?: Unwrapped)?",pack,re.I)
            if "尺寸" in attributes and "尺寸" not in item.get("facts", {}) and "尺寸" not in variant.get("facts", {}):
                roles.setdefault("尺寸", RETAIL_SIZE_ROLE)
            title = item["brand"] + " 商品页"
            documents.append(dict(id=variant["id"], product=item["name"], condition=condition,
                                  category=item["category"], status="active", title=title, source=title,
                                  fields={key: value_for(value) for key, value in fields.items()},
                                  roles=roles, retail_field_ranking=bool(roles), tea_bag_count=int(sachets[1]) if sachets else None,
                                  store=dict(group=item["id"], name=translations.get(item["id"], item["name"]),
                                             original_name=item["name"], brand=item["brand"], gallery=item.get("images", []),
                                             source_url=item["url"], image=item["image"],
                                             overview=overviews.get(item["id"]),
                                             variant_image=variant["image"], attributes=attributes,
                                             available=variant["available"], stock=variant["stock"])))
    return tuple(documents)


# Simulated retail price ranges in yuan. Brand catalogue sources supply product facts only.
PRICE_RANGES = {
    "服饰": (39, 299), "鞋包": (49, 399), "食品": (5, 59), "饮品": (4, 49),
    "家居收纳": (12, 129), "厨具": (19, 249), "文具": (3, 49), "玩具": (19, 249),
    "数码配件": (9, 149), "户外运动": (15, 189), "饰品": (9, 99),
    "电脑外设": (49, 699), "拼图": (29, 159), "骑行装备": (39, 399),
    "宠物用品": (19, 199), "随行杯壶": (39, 199), "香薰蜡烛": (29, 169),
    "绘画文具": (9, 129),
}


def simulated_price_cents(category, product_id):
    if category == "药品标签":
        return None
    low, high = PRICE_RANGES.get(category, (19, 159))
    seed = int.from_bytes(sha256(product_id.encode("utf8")).digest()[:4], "big")
    return (low + seed % (high - low + 1)) * 100


BRAND_SELECTION_GUIDANCE = {
    "服饰": "选码时可把同类衣物的平铺尺寸与品牌尺码表对照。",
    "鞋包": "选鞋时可按脚长核对品牌尺码表，再确认所选尺码的库存。",
    "食品": "比较包装时可先核对每盒或每袋份量，配料与过敏原请查包装标签。",
    "玩具": "选购时可查看品牌页上的展示图和包装清单，确认单件、套装或系列版本。",
    "家居收纳": "可先量好摆放处的净宽与净深，再对照品牌页上的外部尺寸和安装方式。",
    "厨具": "选购时可核对品牌页上的尺寸和随附配件，再确认所用炉具或设备的适配说明。",
}


SAMPLE_SELECTION_GUIDANCE = {
    "服饰": "可将所选尺码的成衣尺寸与手边同类衣物平铺对照。",
    "鞋包": "可按搭配或使用场合选择颜色。",
    "食品": "可按所需份量比较净含量，并查看示例包装的配料信息。",
    "饮品": "可按随身携带或分享的需要比较标示容量。",
    "药品标签": "用于练习区分包装数量和标签信息。",
    "家居收纳": "可先量摆放处的净宽，再与所选款的外宽比较。",
    "厨具": "可按备餐或分装的需要比较标示容量。",
    "文具": "可按封面或外观款式区分同一系列的用品。",
    "玩具": "可按包装主题选择款式，并核对适用年龄与小零件标示。",
    "数码配件": "可先量接口间距和预留走线长度，再另行核对接口及协议。",
    "户外运动": "可按使用场合或装备配色选择颜色。",
    "饰品": "可按图案与搭配选择外观款式。",
}


OPTION_WORDING = (
    (r"(\d+) boxes", r"\1盒"),
    (r"(\d+) pouches", r"\1袋"),
    (r"(\d+) ct tea bags?", r"\1个茶包"),
    (r"(\d+) g loose", r"\1克散茶"),
    (r"(\d+(?:\.\d+)?) oz pouch", r"\1盎司袋装"),
    (r"set of (\d+)", r"\1件装"),
)


def describe_option(value):
    for pattern, wording in OPTION_WORDING:
        if match := re.fullmatch(pattern, value, re.IGNORECASE):
            return match.expand(wording)
    return value


def measurement_key(measurement):
    """Compare numeric lengths in millimetres without rounding or changing display units."""
    scale = {"mm": 1, "cm": 10, "m": 1000}.get(measurement.get("unit"))
    if scale is not None:
        try:
            return ("length", Decimal(str(measurement["value"])) * scale)
        except (InvalidOperation, KeyError):
            pass
    return tuple(sorted(measurement.items()))


def display_measurement(measurement):
    value = str(measurement.get("value", "")).strip().replace("模拟", "示例")
    unit = measurement.get("unit")
    if unit == "count":
        return value + measurement.get("display_unit", "")
    return value + unit if unit in ("mm", "cm", "m") else value


def common_measurements(variants, fields):
    """Include a fact only when every variant supplies the same unambiguous value."""
    for field in fields:
        entries = [variant["details"].get(field, []) for variant in variants]
        if not all(entries):
            continue
        keys = {measurement_key(value) for sources in entries for value in sources}
        if len(keys) == 1:
            value = display_measurement(entries[0][0])
            if value:
                yield field, value


def option_values(variants):
    options = {}
    for variant in variants:
        for field, value in variant["attributes"].items():
            if value:
                options.setdefault(field, {})[value] = None
    return {field: list(values) for field, values in options.items()}


def brand_selection_guidance(group, options):
    category, name = group["category"], group["name"]
    if "礼品卡" in name:
        return "购买前可在品牌页核对使用范围和兑换条款。"
    if "第 1 件尺码" in options:
        return "套装可分别选择各件尺码，以当前目录中的组合为准。"
    if "袜" in name and "尺码" in options:
        return "选袜时可按平时穿的鞋码对照品牌尺码表。"
    if "针织帽" in name or "连指手套" in name:
        return "可按头围或手部尺寸对照品牌尺码表，套装可再核对包装中的搭配。"
    if "T 恤" in name and "尺码" in options:
        return BRAND_SELECTION_GUIDANCE["服饰"]
    if category == "玩具" and ("盲盒" in name or "随机" in name):
        return "可在品牌页确认随机发放规则、每盒件数和整盒的包装内容。"
    if category == "饮品":
        if "组合" in name or "日历" in name:
            return "可在品牌页核对礼盒里的茶款、各款份量和冲泡说明。"
        return "可按所选包装核对配料、份量和冲泡说明。"
    if category == "厨具":
        if "刀架" in name or "刀座" in name:
            return "可量一下常用刀具的刀身宽度和长度，再核对品牌页提供的插槽尺寸。"
        if "搅拌机" in name or "烤箱" in name:
            return "可先核对台面空间和电源要求，再查看品牌页上的随附配件及适用机型。"
    return BRAND_SELECTION_GUIDANCE.get(category, "可在品牌页核对所选版本的完整规格。")


def brand_overview(group):
    variants = group["variants"]
    options = option_values(variants)
    field_names = dict.fromkeys(field for variant in variants for field in variant["fields"]
                               if field.startswith("品牌页标示"))
    facts = [f"{field.removeprefix('品牌页标示')}为{value}"
             for field, value in common_measurements(variants, field_names)]
    sentences = ["品牌页标示" + "，".join(facts) + "。"] if facts else []
    for field, values in options.items():
        if field == "颜色" and (len(values) > 3 or group["brand"] == "Primary"):
            sentences.append(f"目录列出 {len(values)} 种颜色，可在规格栏查看。")
        elif not (field.startswith("第 ") and field.endswith(" 件尺码")):
            label = "面额" if "礼品卡" in group["name"] and field == "尺码" else field
            examples = "、".join(describe_option(value) for value in values[:3])
            suffix = "等" if len(values) > 3 else ""
            sentences.append(f"目录列有 {examples}{suffix}{label}选项。")
    sentences.append(brand_selection_guidance(group, options))
    return "".join(sentences)


def sample_overview(group):
    category, name, variants = group["category"], group["name"], group["variants"]
    if group["id"].startswith("SET-"):
        options = option_values(variants)
        field, values = next(iter(options.items()))
        intro = f"{name}课程样例提供 {len(values)} 个{field}选项，包括{'、'.join(values)}。"
        shared_fields = ("面料标示", "包装形式", "配料表")
        for shared_field, value in common_measurements(variants, shared_fields):
            intro += f"样例{shared_field}为{value.removeprefix('示例标签：')}。"
        return intro + SAMPLE_SELECTION_GUIDANCE[category]

    fields = variants[0]["fields"]
    facts = [f"{field.removeprefix('标签').removeprefix('标示')}为{value}"
             for field, value in common_measurements(variants, fields)]
    intro = f"{name}课程样例"
    if len(variants) == 1:
        intro += f"收录「{variants[0]['condition']}」规格。"
    else:
        intro += f"收录 {len(variants)} 种规格或工况。"
    if facts:
        intro += "样例资料标示" + "，".join(facts[:3]) + "。"
    if len(variants) > 1 or any(len(sources) > 1 for variant in variants
                               for sources in variant["details"].values()):
        intro += "可选定规格后逐项核对资料中的标示值。"
    return intro


def storefront(documents):
    products = {}
    for doc in documents:
        if doc["status"] != "active":
            continue
        store = doc.get("store", {})
        group = store.get("group", doc["product"])
        group_entry = products.setdefault(group, dict(
            id=store.get("group", doc["id"]), name=store.get("name", doc["product"]),
            category=doc.get("category") or "更多商品", brand=store.get("brand"),
            image=store.get("image"), source_url=store.get("source_url"), variants={},
            original_name=store.get("original_name"), gallery=store.get("gallery", []),
            overview=store.get("overview")))
        variants = group_entry["variants"]
        variant = variants.setdefault(doc["condition"], dict(
            id=doc["id"], product=doc["product"], condition=doc["condition"],
            attributes=store.get("attributes", {"规格": doc["condition"]}),
            stock=store.get("stock", 12), image=store.get("variant_image"), fields=[], details={}))
        variant["fields"].extend(field for field in doc["fields"] if field not in variant["fields"])
        for field, measurement in doc["fields"].items():
            current = variant["details"].setdefault(field, [])
            if measurement not in current:
                current.append(measurement)
    for group in products.values():
        price = simulated_price_cents(group["category"], group["id"])
        group["variants"] = [{**variant, "price_cents": price} for variant in group["variants"].values()]
        if not group["source_url"]:
            group["overview_kind"] = "simulated"
            if not group["overview"]:
                group["overview"] = sample_overview(group)
        elif group["overview"]:
            group["overview_kind"] = "brand"
        else:
            group["overview_kind"] = "catalogue"
            group["overview"] = brand_overview(group)
    return list(products.values())


def selection_scope(variants, variant_id, quantity):
    if type(variant_id) is not str or variant_id not in variants:
        raise ValueError("所选规格无效，请从商品详情重新选择。")
    variant = variants[variant_id]
    if type(quantity) is not int or not (0 <= quantity <= variant["stock"]):
        raise ValueError("所填件数超出当前规格的可选库存。")
    return {key: variant[key] for key in ("product", "condition")}
