"""Materialize contrastive spatial rehearsal and a sealed family-held-out panel."""

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import zipfile

from build_everyday_fit import add_card, encoded
from build_memory_panel import PRODUCTS
from build_unseen import build, wire

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
ATTR = (
    ("安装纵深", "装妥后沿前后方向，从承靠的背面量到整件最凸的前方"),
    ("锁固眼中心距", "同一安装面上两处锁固眼正中心之间的距离"),
    ("装妥件竖高", "安装后从整件最低处到最高处的竖向距离"),
)
DEVICES = (
    ("岫藏壁挂路由器托", "弱电配件", "背板贴墙", "路由器底托"),
    ("未萩狭廊鞋刷座", "鞋靴护理", "后挡板靠墙", "鞋刷架"),
    ("苇檐多层花盆挂篮", "园艺", "挂耳已锁定", "花盆架"),
    ("栖栈厨台钢杯槽", "厨具", "后板锁紧", "钢杯槽"),
    ("沄苕浴帘置物托", "卫浴", "吸盘压紧", "浴帘托"),
    ("陌响书房扬声器支架", "影音设备", "底座就位", "音箱托"),
    ("添朴安全帽悬架", "劳保", "挂座已装", "帽架"),
    ("青岚宠物碗搁架", "宠物用品", "挡板已固定", "饭碗架"),
    ("芝町展厅挂饰小托", "展示用品", "装于竖板", "饰品托"),
    ("纪隅骑行头盔壁托", "运动装备", "空载挂墙", "头盔架"),
    ("辛埠教室绘具托架", "文具", "托盘到位", "绘具托"),
    ("栌屿台盆肥皂架", "家清", "底扣嵌紧", "皂架"),
)
QUERIES = (
    ("{part}装在这儿，从背后贴住的平面量到最前面，大概要占进去多少地方？",
     "侧面看{part}会向屋里探出去多少？我想对走道宽度。",
     "我看的是整件摆妥以后往我这边的占位，{part}留多长才够？",
     "留给{part}的空间最前头到后挡面有多远，不是上下？",
     "{part}后面那条贴着板，往前面最靠人的位置跨几公分？",
     "从安装平面平着量到{part}突出来最远的边，需要留多少？"),
    ("我要先打孔，{part}两处紧固点的圆心相隔多少？",
     "买来打样，{part}固定眼中间到另一个中间是什么距离？",
     "{part}和板接触那面上，两颗螺栓的轴线要隔开多长？",
     "在纸样上给{part}画一对十字定位，两个交点离多远？",
     "给{part}准备底板，两个安装位要分开多远才对得上？",
     "{part}背面两个螺钉的位置量中线，中点到中点多少？"),
    ("{part}装好后从最低沿到最高沿，上下共要留多少？",
     "给{part}头上留空，上下竖着量占多高？",
     "装成的{part}整体高度多少，我有个上缘限制。",
     "我的空位主要是顶到底，{part}安上去竖向占多少？",
     "{part}从地面方向的下端一直到上端，直着量多少？",
     "洞宽够了，{part}装完从顶部到底部垂直高度多少？"),
)
HOLDOUT = (
    ("喑桥折叠投影板托", "转轴张开", "安装占深:105mm,背板开孔间距:86mm,板托顶端高度:73mm",
     "后板抵着隔断，最前方我伸手摸到的那一截到了哪儿？我预留隔断前边空间。", 0),
    ("纪槐冷柜侧置杯槽", "磁片吸紧", "槽边离柜距:97mm,槽孔直径:44mm,背扣上下距离:61mm",
     "柜壁到槽最前端能塞进几指的距离，我要把旁边通道空出来。", 0),
    ("峤青可吸附便签亭", "贴板直放", "伸出墙面长度:27mm,槽底净深:11mm,两卡扣中点距:62mm",
     "我买替换背条，量两个卡件各自中间的位置隔开几毫米？", 2),
    ("南洄折臂老花镜盒", "半打开", "盒内最低处到盖净高:41mm,外摆进深:84mm,盒口左右跨度:57mm",
     "镜腿末端怕碰到盖子，里面从底边竖量到上盖实际可用多少？", 0),
    ("小祈扭环配件筒", "纸盒未拆", "每筒环扣数:13个,每箱筒数:5筒,单筒最大横宽:99mm",
     "手里这一筒全部翻出来有多少环扣？整箱几筒不用给。", 0),
    ("安鸢束髻织带", "定位扣闭合", "标示束法:过环后反折压紧,可围最大长度:32cm,标示辅料:涤纶",
     "绕好以后怎么固定才是说明书里面写的步骤？", 0),
)


def read_rows(path):
    with path.open(encoding="utf8") as stream:
        return [json.loads(line) for line in stream]


def add_spatial(cards):
    records = defaultdict(list)
    for i, (name, category, condition, part) in enumerate(DEVICES):
        split = "dev" if i in (3, 8, 11) else "train"
        family = f"TGT{4801+i}"
        scope = [f"型号 {family}，修订 R610，工况为{condition}。", f"请以《{name}说明》为准。"]
        ids = [add_card(cards, "role",
                f"商品规格字段：{field}。含义：{boundary}。测量部件：{name}。"
                f"参照边界：{boundary}。测量方向和量：{field}。测量状态：{condition}")
               for field, boundary in ATTR]
        for j, bank in enumerate(QUERIES):
            for k in range(len(bank)):
                query = bank[(k+i) % len(bank)].format(part=part)
                old = QUERIES[(j+1)%len(ATTR)][(k+i+2)%len(bank)].format(part=part)
                suffix = ("现在核对刚改问的那一项。","我该记哪个数来着？","最后那项能查吗？")[k % 3]
                for version, turns in (
                    ("current", [*scope, query]),
                    ("callback", [*scope, "刚才问的是："+query, "先别看颜色。","我比一下位置。","先不用运费。","好。",suffix]),
                    ("corrected", [*scope, old, "前一个问题先放一放。","改问："+query,
                                   "我找下卷尺。","样式晚点看。","好的。",suffix]),
                ):
                    records[split].append(dict(scope_family=family, scope_intent=f"{family}/{j}/{k}/{version}",
                        market_category=category, turns=turns, focus="选择顾客所指的规格字段。"+turns[-1],
                        ids=sorted(ids), gold=[ids[j]], scenario="v160_scope_role"))
    return records


def materialize(out):
    out.mkdir(exist_ok=False)
    parent = HERE/"memory-fit"
    rng = random.Random(5947)
    cards = {}
    records = add_spatial(cards)
    archived = json.loads((parent/"cards.json").read_bytes())
    for split, budgets in (("train", (600, 900, 240)), ("dev", (96, 126, 48))):
        pools = [[], [], []]
        for row in read_rows(parent/f"{split}.jsonl"):
            group = {"v160_scope_role":0, "v160_scope_proof":1}.get(row["scenario"], 2)
            pools[group].append(row)
        for pool, cap in zip(pools, budgets, strict=True):
            rng.shuffle(pool)
            for row in pool[:cap]:
                records[split].append(row)
                for key in row["ids"]:
                    resolved = key.removeprefix("PUBLIC/")
                    if resolved in archived:
                        cards[resolved] = archived[resolved]
        rng.shuffle(records[split])
    subsets = [{row.get("scope_family") for row in records[split]} - {None} for split in ("train","dev")]
    assert not subsets[0] & subsets[1]
    for split in ("train","dev"):
        (out/f"{split}.jsonl").write_bytes(b"".join(map(encoded, records[split])))
    (out/"cards.json").write_bytes(encoded(cards))
    (out/"descriptions.json").write_bytes((parent/"descriptions.json").read_bytes())
    print({split: dict(Counter(r["scenario"] for r in rows)) for split, rows in records.items()})


def panel(out):
    out.mkdir(exist_ok=False)
    seed = build(PRODUCTS+HOLDOUT, {}, sku_base=970)
    base, labels = json.loads(seed["public.json"]), json.loads(seed["labels.json"])
    rows = list(base)
    for i, case in enumerate(base):
        key = case["id"]+"-memory"
        prelude, query = case["turns"][:-1], case["turns"][-1]
        if i < 2 * len(PRODUCTS):
            turns = [*prelude,"刚才问的是："+query,"颜色晚点再看。","运费我之后再看。",
                     "好。","我记一下。","谢谢。","刚才那项能确认吗？"]
        else:
            turns = [*prelude,"有多重我回头看。","帮我记的是："+query,
                     "外观先放着。","我找下笔。","等等。","上面记的那个有结果了吗？"]
        rows.append(dict(case,id=key,turns=turns))
        labels[key] = labels[case["id"]]
    result = {"public.json": wire(rows), "labels.json": wire(labels)}
    for name, value in result.items():
        (out/name).write_bytes(value)
    (out/"seal.json").write_bytes(wire({name:sha256(value).hexdigest() for name,value in result.items()}))


if __name__ == "__main__":
    target = WORK/"v169-targeted-fit"
    holdout = WORK/"v169-targeted-panel"
    materialize(target)
    panel(holdout)
