"""Append curated organizers using the brands' public collection feeds."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy
from urllib.request import urlopen


BASE = Path(__file__).resolve().parent
PRODUCT_RECORD = runpy.run_path(str(BASE / "collect-retail-extra.py"))["product_record"]
FILES = ("retail-products.json", "retail-zh.json", "retail-copy-zh.json")
SOURCES = (
    ("umbra", "www.umbra.com", "storage-organization", "Umbra", "UMBRA", """
bellwood-stackable-bin|家居收纳|Bellwood 可叠放收纳筐|带一体式提手，可把多只筐叠起来用。中号适合收小件，大号能留出更多平面空间。|中号尺寸=27.4 × 16.5 × 12.4 厘米；大号尺寸=34.6 × 26.4 × 13.2 厘米；材质=再生塑料、木材
bellwood-caddy|家居收纳|Bellwood 木提手收纳篮|一体式木提手方便在台面和柜子之间搬动，底部胶脚可以减少滑动和刮擦。|材质=再生塑料、木材
estique-entryway-organizer|家居收纳|Estique 玄关篮架与五钩|穿孔金属篮可以放信件和钱包，下面五个木球头挂钩用于挂钥匙或牵引绳。|外部尺寸=32 × 9 × 9 厘米；材质=金属篮、木质钩头；单钩承重=2.27 千克
flip-5-wall-mounted-hook|家居收纳|Flip 五钩翻折式壁挂衣钩|五个挂钩可以单独翻下使用，空闲时收回。不同配色对应官网独立货号。|外部尺寸=51 × 6 × 3 厘米；单钩承重=5 磅；总承重=25 磅
buddy-over-the-door-2-hook|家居收纳|Buddy 门后双钩|跨门顶安装，两个挂钩可以分别挂围巾、帽子或毛巾。购买前可先量门板厚度。|外部尺寸=22 × 11 × 30 厘米；适配门厚=最高 1½ 英寸（官网约 4 厘米）；单钩承重=5 磅；材质=含再生塑料
estique-over-the-door-organizer|家居收纳|Estique 14 钩门后挂架|木球头让细肩带和围巾不容易被钩尖勾住。挂架可以挂在门后，也可按品牌说明安装在墙面。|外部尺寸=36 × 11 × 60 厘米；适配门厚=最高 3.8 厘米；单钩承重=2.3 千克
bellwood-coat-rack|家居收纳|Bellwood 落地衣帽架|独立式衣帽架给外套、包和日用配件留出挂放位置，可布置在玄关或卧室。|外部尺寸=37.3 × 54.2 × 167.3 厘米
hub-umbrella-stand|家居收纳|Bellwood 四槽双钩雨伞架|圆形树脂底座接住雨水。四个槽位用于长柄伞，内侧另有两个折叠伞挂钩。|外部尺寸=22 × 24 × 68 厘米；材质=树脂底座、钢制上环、木皮饰面提手
sticks-wall-hook|家居收纳|Sticks 翻折式墙面挂钩|五钩款和八钩款宽度不同，每个挂钩可以单独翻下，使用后可收回。|五钩款尺寸=49 × 18 × 3 厘米；八钩款尺寸=72 × 18 × 3 厘米；单钩承重=5 磅
bellwood-garment-rack|家居收纳|Bellwood 四层挂衣架|钢制挂衣杆配合四层置物板，可分别摆放衣物、鞋和配件。底层允许的载重高于小层板。|总承重=55 千克；挂杆承重=10 千克；每块小层板承重=10 千克；底层承重=15 千克
stowit-storage-box|首饰收纳盒|Stowit 隐藏抽屉首饰盒|大小不同的抽屉与隐藏隔层可分放首饰，常用饰品也可以直接放在顶部。|外部尺寸=26 × 22 × 12 厘米；材质=木材、金属
moona-storage-box|首饰收纳盒|Moona 三层转抽首饰盒|三个抽屉可以各自旋转 360°，顶面可以另作随手托盘。|材质=再生塑料、木材；抽屉=3 个，360° 旋转
cove-storage-box|首饰收纳盒|Cove 三层叠放首饰盒|三个收纳层可以叠放也可以分开放置，亚麻内衬有助于减少饰品摩擦。|外部尺寸=23.3 × 23.3 × 12.9 厘米；内衬=亚麻
malibu-storage-box|首饰收纳盒|Malibu 三层玻璃饰面首饰盒|三层可将戒指、项链和耳饰分开，底部防滑胶脚能减少在台面上的移位。|外部尺寸=24 × 23 × 15 厘米；材质=白蜡木饰面、亚麻内衬、条纹玻璃
cubiko-shower-bins-set-of-2|浴室收纳|Cubiko 双件淋浴置物篮|两只金属篮用于分开放置洗发水和其他洗浴用品，官网分别给出单篮承重。|数量=2 件；单篮承重=4.5 千克；材质=防锈金属
cubiko-corner-bins|浴室收纳|Cubiko 双件墙角置物篮|三角置物篮利用淋浴墙角，两只装可以把常用瓶罐和其他用品放在不同高度。|外部尺寸=23 × 23 × 8 厘米；数量=2 件；单篮承重=4.5 千克；材质=防锈金属
flex-adhesive-bin|浴室收纳|Flex 免打孔淋浴收纳篮|随附防水背胶条，用于在光滑墙面安装篮体，集中摆放洗浴瓶罐和小配件。|外部尺寸=32.7 × 11.7 × 8.6 厘米；安装方式=防水背胶
bellwood-over-the-toilet-shelf|浴室收纳|Bellwood 马桶上方三层置物架|落地架借用马桶上方空间，三层配有可挂毛巾的横杆，附带胶脚和固定带。|外部尺寸=26 × 61 × 168 厘米；层数=3 层
pirouette-cosmetic-organizer|家居收纳|Pirouette 旋转化妆品收纳架|各层的分格可以旋转，平时可把最常用的瓶罐与护理用品转到面前。|外部尺寸=23 × 23 × 35 厘米；转动范围=360°；材质=塑料
bellwood-organizer|家居收纳|Bellwood 三层梳妆台收纳架|三层开放托盘便于看清瓶罐位置，顶部木提手方便搬动，另有可拆的收纳杯。|外部尺寸=40 × 22 × 9.6 厘米；材质=含再生塑料、木材；层数=3 层
glam-organizer|家居收纳|Glam 分格化妆品整理盒|不同大小的隔间可分别放刷具、瓶罐和小件，内部分隔托盘可取下。|外部尺寸=27 × 17 × 13 厘米；材质=塑料
bellwood-lazy-susan|厨房旋转收纳盘|Bellwood 360° 旋转收纳盘|转动托盘即可拿到靠后的小瓶罐，也可用于台面护理用品和清洁剂。|外部尺寸=30 × 30 × 9 厘米；材质=再生塑料、木材；转动范围=360°
bellwood-three-tier-spice-shelf|调味料收纳架|Bellwood 三层伸缩调料架|三层错落摆放可以看到后排调味料，伸缩结构可按柜内宽度调整。|官网标示尺寸=52.7 × 15.8 × 12.7 厘米；材质=含再生塑料、木材；层数=3 层
"""),
    ("yamazaki", "theyamazakihome.com", "organization", "Yamazaki Home", "Yamazaki Home", """
tower-rolling-storage-cart-enclosed|窄缝收纳推车|Tower 封面窄缝三层推车|用封面挡住零散用品，拉出推车时可从开放侧取物。顶部木板和各层允许的载重不同。|外部尺寸（长宽高）=18.70 × 5.12 × 26.97 英寸；主体材质=钢；自重=14.99 磅；层板承重=木面 2.2 磅，上层 4.4 磅，中层 2.2 磅，下层 4.4 磅
tower-slim-rolling-storage-cart-open|窄缝收纳推车|Tower 开放式三层窄缝推车|开放式窄身推车便于把调味瓶、洗浴用品或清洁用品收进靠墙空隙。承重较大的物品可以放在下层。|外部尺寸（长宽高）=18.70 × 5.12 × 31.69 英寸；主体材质=钢；自重=8.82 磅；层板承重=木面 2.2 磅，上层 4.4 磅，中层 6.6 磅，下层 13.2 磅
tower-rolling-cart|窄缝收纳推车|Tower 带活动挂钩窄缝推车|窄身三层结构能给瓶罐留出独立位置，活动挂钩可用来挂取常用厨具。|外部尺寸（长宽高）=4.72 × 14.96 × 25.98 英寸；材质=钢；单层承重=6.6 磅
tower-rolling-utility-cart|家居收纳|Tower 三层钢制万向轮推车|三层托盘用于归置想要随时移动的物品。随附四个小挂钩，可另挂轻便小件。|外部尺寸（长宽高）=19.29 × 14.96 × 32.09 英寸；材质=钢；单层承重=8.8 磅；小钩承重=每个 1.1 磅
tower-towel-storage-organizer|浴室收纳|Tower 双件毛巾分隔架|两只 U 形钢架可拼成宽窄两种布局，用于分开放置折叠或卷好的毛巾。|外部尺寸（长宽高）=5.71 × 5.71 × 11.81 英寸；材质=钢；数量=2 件
smart-handbag-organizer|家居收纳|Smart 可调隔板手袋整理架|两块方形底座可以拼合也可以分开放置，可按手袋厚度调整分隔位置。|外部尺寸（长宽高）=9.45 × 12.52 × 8.27 英寸；材质=ABS 塑料；底座=2 块
smart-over-the-door-hanger-wide|家居收纳|Smart 横式门背挂架|横排挂钩适合分开放外套或毛巾，安装前可先测量可用的门板厚度和门缝。|外部尺寸（长宽高）=2.76 × 11.81 × 2.36 英寸；材质=钢；单钩承重=2.2 磅
smart-over-the-door-hanger-5-hook|家居收纳|Smart 竖式五钩门背挂架|五个挂位上下排列，可以把手袋、帽子或衣物挂在同一条窄空间里。|外部尺寸（长宽高）=3.54 × 0.59 × 21.26 英寸；材质=钢；适配门厚=最高 3.5 厘米；所需门缝=约 1.6 毫米；单钩承重=2.2 磅
rin-magnetic-key-cabinet|家居收纳|RIN 木面磁吸钥匙柜|配有木面盖，可把钥匙和门禁卡集中收在玄关，支持磁吸和螺钉安装。|外部尺寸（长宽高）=2.24 × 6.22 × 6.22 英寸；材质=钢、木材；承重=2.2 磅
smart-magnetic-key-holder|家居收纳|Smart 磁吸钥匙挂架|钥匙和挂绳可放到下方挂钩，上沿可以搁一张便签。随附磁贴与木螺钉。|外部尺寸（长宽高）=1.77 × 9.65 × 2.36 英寸；材质=钢；承重=4.4 磅
rin-stacking-accessory-case|首饰收纳盒|RIN 可叠放小饰品收纳盒|叠放结构用于分层收好首饰和手表，木盖的围边让常用饰品可以暂放顶部。|外部尺寸（长宽高）=3.1 × 9.4 × 4.5 英寸；材质=塑料、木材；自重=1.05 磅
tower-over-the-door-backpack-hanger|家居收纳|Tower 门背双层书包挂架|两个上下挂位可腾出地面空间，适合把通勤包和书包集中挂在柜门附近。|外部尺寸（长宽高）=4.53 × 10.43 × 36.42 英寸；材质=钢；承重=22 磅
web-cable-management-box|家居收纳|WEB 插排理线盒|可把插排和多余线材收进盒内。选购时可以把手头插排的整体长度与盒子尺寸对照。|外部尺寸（长宽高）=6.10 × 15.75 × 5.71 英寸；材质=ABS 塑料；自重=2.09 磅
tower-rolling-cable-management-rack|家居收纳|Tower 带轮理线收纳柜|带轮盒体可把插排和多余线材集中收在桌下或墙边，内层架可另放小型设备。|外部尺寸（长宽高）=15.75 × 5.91 × 13.58 英寸；材质=钢；主体承重=12 磅；内架承重=4.4 磅
tower-hat-hanging-organizer|家居收纳|Tower 伸缩帽子挂架|杆体可按空间拉宽，十个单独的挂钩可用来分挂帽子。|外部尺寸（长宽高）=5.91 × 27.56 × 14.57 英寸；可调宽度=16–27.5 英寸；材质=钢；单钩承重=0.55 磅
"""),
)
SIZE_FIELDS = {
    "bellwood-stackable-bin": {"Medium": "中号尺寸", "Large": "大号尺寸"},
    "sticks-wall-hook": {"5-Hook": "五钩款尺寸", "8-Hook": "八钩款尺寸"},
}


def assign_size_details(handle, product):
    if handle in SIZE_FIELDS:
        dimensions = {option: product["facts"].pop(field) for option, field in SIZE_FIELDS[handle].items()}
        for variant in product["variants"]:
            variant["facts"] = {"外部尺寸": dimensions[variant["attributes"]["尺寸"]]}


def fetch_feed(host, collection, feed_dir):
    if feed_dir is not None:
        return (feed_dir / host).read_bytes()
    url = f"https://{host}/collections/{collection}/products.json?limit=250"
    with urlopen(url, timeout=30) as response:
        return response.read()


def collect(output_dir, feed_dir, verify):
    paths = [output_dir / file for file in FILES]
    products, names, summaries = [json.loads(path.read_bytes()) for path in paths]
    groups = {product["id"]: product for product in products}
    variant_ids = {variant["id"] for product in products for variant in product["variants"]}
    urls = {product["url"] for product in products}
    counts = Counter()
    for prefix, host, collection, brand, vendor, cards in SOURCES:
        raw = fetch_feed(host, collection, feed_dir)
        feed = {product["handle"]: product for product in json.loads(raw)["products"]}
        count = variant_count = 0
        for line in cards.strip().splitlines():
            handle, category, title, summary, specs = line.split("|")
            facts = dict(spec.split("=", 1) for spec in specs.split("；"))
            source = feed[handle]
            if source["vendor"] != vendor:
                raise ValueError(f"Unexpected vendor for {host}/{handle}")
            product = PRODUCT_RECORD(source, prefix, brand, host, category, facts)
            if not product:
                raise ValueError(f"No purchasable variants for {host}/{handle}")
            assign_size_details(handle, product)
            key = product["id"]
            variants = [variant["id"] for variant in product["variants"]]
            options = {tuple(variant["attributes"].items()) for variant in product["variants"]}
            if len(options) != len(variants) or len(variants) != len(source["variants"]):
                raise ValueError(f"Ambiguous or missing SKU for {host}/{handle}")
            if key in groups:
                if (product, title, summary) != (groups[key], names[key], summaries[key]):
                    raise ValueError(f"Snapshot differs for {key}")
            elif verify:
                raise ValueError(f"Missing product {key}")
            else:
                if product["url"] in urls or key in variant_ids or key in variants:
                    raise ValueError(f"Conflicting product {key}")
                if (len(set(variants)) != len(variants) or variant_ids.intersection(variants)
                        or groups.keys() & set(variants)):
                    raise ValueError(f"Conflicting variants for {key}")
                groups[key] = product
                variant_ids.update(variants)
                urls.add(product["url"])
                products.append(product)
                names[key] = title
                summaries[key] = summary
            count += 1
            variant_count += len(variants)
            counts[category] += 1
        print(f"{brand}: {count} products, {variant_count} variants, SHA256 {hashlib.sha256(raw).hexdigest()}")
    if not verify:
        for path, data in zip(paths, (products, names, summaries)):
            newline = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
            with path.open("w", encoding="utf8", newline=newline) as output:
                output.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=BASE)
    parser.add_argument("--feed-dir", type=Path, help="Use local feed files named by hostname")
    parser.add_argument("--verify", action="store_true", help="Compare the feed with the existing snapshot")
    args = parser.parse_args()
    collect(args.output_dir, args.feed_dir, args.verify)
