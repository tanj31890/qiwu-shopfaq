"""Freeze a new simulated-commerce panel before comparing model predictions."""

import argparse
from hashlib import sha256
import json
from pathlib import Path


# Each family defines one decisive question plus its own field descriptions.
PRODUCTS = (
    ("杉岫折叠绘图尺", "折叠收纳", "折合外长:31cm,刻度有效长:45cm,转轴厚度:9mm", "合起来塞进盒子，首尾最长那段要留多少？", 0),
    ("瓦笺拼装拼图框", "四角扣合", "外框宽:38cm,窗口净宽:32cm,挂耳间距:19cm", "图纸是从空出来那块可以看见，空口两条竖边隔多宽？", 1),
    ("浮芒植物标牌盒", "原厂封盒", "每盒袋数:8袋,每袋签数:12枚,标签厚度:2mm", "撕开一个内包，签子倒出来大概能数到几个？", 1),
    ("丘缕叠片书挡", "加宽底板展开", "整件外深:175mm,底脚外宽:110mm,挡片高度:164mm", "前脚尖到背面一共伸出去多少，我想和桌面进深对一下。", 0),
    ("桃沉绘墨架", "卡槽装好", "墨瓶槽直径:33mm,槽口间距:52mm,墨架外宽:230mm", "相邻放瓶子的两个凹口，从中心到中心隔多少？", 1),
    ("澈青煮茶滤架", "杯口悬挂", "滤篮内深:27mm,每套滤网数:2片,挂臂净跨度:83mm", "杯边两侧要搭得住，两边挂点隔多远？", 2),
    ("桐礁帘轨转角扣", "内角安装", "轨槽净宽:12mm,固定孔间距:37mm,每袋扣件数:6件", "台面上就放一袋，倒干净后能拿几个完整的扣？", 2),
    ("湾桥折叠踏板车座", "低档展开", "座面前宽:124mm,整座外宽:152mm,座面离地高:530mm", "我只量人坐着那块的前边，左右可以有多宽？", 0),
    ("赤汀羊毛片滑座", "双轨并装", "横向滑程:46mm,纵向滑程:85mm,止挡厚度:5mm", "滑座从靠里那一头推到最外头，这条前后行程是多少？", 1),
    ("蓟帛排刷替换头", "单头包装", "单头毛束数:18束,刷柄插口宽:14mm,刷头总长:72mm", "先别数毛束，我想把旧柄插进去，那个方嘴儿横着有多宽？", 1),
    ("绮崖叠式颜料盘", "三层合拢", "单格深度:11mm,整盘叠高:52mm,每套层盒数:3盒", "我只想知道叠起来有多高，单格有多深先不问。", 1),
    ("默舟装订环盒", "厂封盒装", "环线直径:2mm,每盒内袋数:10袋,每袋环数:25只", "整盒拆出来的小袋有几包？单袋多少个之后再核。", 1),
    ("燕蒲手帐压印座", "横置底模", "底模有效宽:84mm,底模总宽:110mm,侧柄长度:26mm", "能压出图案的横向有效部分，从左到右有多宽？", 0),
    ("石莳编织夹板", "偏心扣锁紧", "夹口可用高度:24mm,夹座外深:66mm,弹片孔中心距:22mm", "两枚螺钉孔正中间间隔多少？跟夹口没有关系。", 2),
    ("雨重木屑接盘", "靠墙前伸", "盘体容量:4L,前沿离墙距:170mm,挂件净跨度:32cm", "盘边往外探多远？我想知道墙边到正前方那儿。", 1),
    ("墨垣羽轴插桶", "旋盖紧固", "桶口内径:92mm,内底到盖净高:310mm,每盒桶体数:2个", "从桶里面到底，再到盖子底面，能放下多长的东西？", 1),
)
AMBIGUOUS = {
    2: "窗里空出多宽，挂耳还相隔多少？我两项都得填。",
    6: "我记一下滤篮内深，也记挂臂跨多少。两个都要。",
    11: "整盘有多高、单格有多深？先都列出来。",
    16: "桶口能塞多粗，里面又能放多长？",
}


def wire(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf8")


def build(products=PRODUCTS, ambiguous=AMBIGUOUS, *, sku_base=881):
    public, labels = [], {}
    for index, (product, condition, items, question, target) in enumerate(products, 1):
        family = f"XZQ{sku_base+index}"
        source = product + "公开规格附册"
        fields = dict(part.split(":") for part in items.split(","))
        names = list(fields)
        roles = {
            field: dict(object=product, reference=field, measurement=field, state=condition)
            for field in names
        }
        turns = [f"型号 {family}，修订 R317，工况为{condition}。", f"请以《{source}》为准。"]
        for query_index, (query, field) in enumerate([(question, names[target])] +
                                                     ([(ambiguous[index], None)] if index in ambiguous else [])):
            for variant in ("full", "missing"):
                key = f"unseen-{index:02}-{query_index}-{variant}"
                correct, menu = {}, {}
                removed = names[(target + query_index) % 3]
                for position, (name, value) in enumerate(fields.items(), 1):
                    valid = variant == "full" or name != removed
                    stem = f"{key}/r{position}"
                    revision = "R317" if valid else "R316"
                    menu[stem] = (f"虚构商品资料｜{source}｜型号 {family}｜修订 {revision}｜适用工况：{condition}。"
                                  f"{name}：{value}。")
                    correct[name] = [stem] if valid else []
                public.append(dict(id=key, family=family, turns=[*turns, query],
                                   fields={key: role["reference"] for key, role in roles.items()},
                                   roles=roles, menu=menu))
                labels[key] = dict(target_field=field, evidence_by_field=correct)
    assert len(public) == len(labels) == 2*(len(products)+len(ambiguous))
    return {"public.json": wire(public), "labels.json": wire(labels)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    files = build()
    for name, data in files.items():
        (out / name).write_bytes(data)
    (out / "seal.json").write_bytes(wire({name: sha256(data).hexdigest() for name, data in files.items()}))
