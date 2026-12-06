"""Bind storefront questions to a single documented label on the selected retail variant."""

import re


BRAND = re.compile(r"(?:哪(?:个|家|一?个)?|什么|啥)(?:牌子|品牌)|(?:牌子|品牌)(?:叫|是)(?:什么|啥)")
WEIGHT = re.compile(r"几盎司|多少盎司|几克|多少克|多重|重量|重多少|称重|称一下|称一称")
VESSEL = re.compile(r"什么.{0,4}(?:罐子|容器|杯子)|(?:装在|装它的|盛蜡|装蜡|盛放).{0,8}(?:罐|容器|杯|瓶)|"
                    r"(?:玻璃|金属|铁|陶瓷)(?:杯|罐|瓶)?.{0,3}还是.{0,4}(?:玻璃|金属|铁|陶瓷)|(?:是|剩下|装在).{0,5}(?:玻璃|金属|铁|陶瓷)(?:盒|罐|杯|瓶)")
PART = re.compile(r"空(?:罐|壳|盒|杯|瓶)|(?:容器|罐子|盖子|外壳)(?:本身|单独|自己)|连(?:罐|杯|盒)|毛重|运费|运输|"
                  r"涂层|漆面|喷涂|喷粉|烤漆|镀层|表面处理|焊点|螺丝|把手|手柄|内衬|垫脚|底脚|脚垫")
DURATION = re.compile(r"(?:几|多少)(?:个)?(?:钟头|小时)|(?:烧|亮|用|维持)(?:得了|上|到|上了)?多久|多久.{0,4}(?:充|没电)|燃烧时间|续航")
SHIPPING_WEIGHT = re.compile(r"邮寄|快递|包裹|纸箱|打包(?:后|好)|(?:加上?|算上?|连同?|包括|带着?).{0,4}(?:外包装|包装盒|包装袋)|"
                             r"(?:外包装|包装盒|包装袋).{0,6}(?:一起|算进|算上|加上|也算)")
DIMENSION = re.compile(r"口径|内径|外径|直径|高度|尺寸|容积|容量|多(?:高|宽|深|长)|"
                       r"(?:几|多少|\d+)\s*(?:厘[米升]|毫[米升]|公分|英寸|cm\b|mm\b|ml\b)",re.I)
TYPE = re.compile(r"(?:车头|车前|前面|前灯).{0,18}(?:车尾|尾灯|后灯|后面)|(?:车尾|尾灯|后灯).{0,18}(?:车头|车前|前灯)|"
                  r"后车.{0,10}(?:看见|看到).{0,12}(?:前|照路)|往前照.{0,12}后车|什么(?:类型|种类|器材)|什么(?:样的)?(?:车灯|打气筒)")
FEATURES = (
    (re.compile(r"换.{0,4}电池|电池.{0,12}(?:换|替换)"), re.compile(r"更换电池|换电池")),
    (re.compile(r"充电(?:口|接口)|USB\s*[-－]?\s*C|Type\s*[-－]?\s*C", re.I), re.compile(r"USB|Type.C", re.I)),
    (re.compile(r"防水(?:等级|级别)|IPX?\d", re.I), re.compile(r"IPX?\d", re.I)),
)


def advise(lane, rows, prompt, material=False):
    if len(rows) != 1 or not rows[0].get("store", {}).get("source_url"):
        return None
    row=rows[0]
    fields=row["fields"]
    q=prompt["question"]
    category=row["category"]
    if category not in ("香薰蜡烛","骑行装备") and "标示用材" not in fields:
        return None
    if category=="香薰蜡烛":
        if DIMENSION.search(q) and not any(DIMENSION.search(name) for name in fields):
            return dict(mode="clarify",message="当前规格的品牌资料未列出所问尺寸或容积。")
        if WEIGHT.search(q) and SHIPPING_WEIGHT.search(q) and not any("毛重" in name or "运输重量" in name for name in fields):
            return dict(mode="clarify",message="当前规格只列出商品标示重量，未列出打包寄送时的总重量。")
        if WEIGHT.search(q) and re.search(r"(?:单(?:独)?称|单独(?:量|秤)|光(?:称|秤)|只(?:称|秤)).{0,5}(?:罐|杯|盒|外壳)|(?:蜡.{0,4}(?:用完|用掉|烧完|倒掉)|(?:烧完|用完)蜡).{0,12}(?:罐|杯|盒|壳)",q):
            return dict(mode="clarify",message="品牌未列出空容器的重量。商品标示重量不能用来推算空罐重量。")
        if WEIGHT.search(q) and (PART.search(q) or re.search(r"香精|香料|蜡芯|烛芯|净蜡|去掉.{0,4}(?:杯|罐)",q)):
            return dict(mode="clarify",message="品牌只列出商品的标示重量，未单列所问部件或材料的重量。")
    if PART.search(q):
        return None
    field=None
    if BRAND.search(q):
        field="品牌"
    elif category=="香薰蜡烛":
        if DURATION.search(q):
            return dict(mode="clarify",message="当前商品资料未列出这款蜡烛的燃烧时长。")
        if WEIGHT.search(q):
            field="标示重量"
        elif VESSEL.search(q):
            field="容器"
    elif category=="骑行装备":
        if DURATION.search(q):
            return dict(mode="clarify",message="当前商品资料未列出所问工作模式的持续时长。")
        if TYPE.search(q):
            field="器材类型"
        else:
            details=fields.get("产品特性",{}).get("value","")
            for subject, documented in FEATURES:
                if subject.search(q):
                    if not documented.search(details):
                        return dict(mode="clarify",message="当前规格的品牌资料未列明所问特性。")
                    field="产品特性"
                    break
    elif material:
        field="标示用材"
    if not field or field not in fields:
        return None
    if field=="标示重量" and "净重" in q and "净重" not in fields:
        return dict(mode="clarify",message=f"品牌标示重量为 {fields[field]['value']}，未说明这是否为去掉容器后的净重。")
    ranked=lane.suggest(rows,prompt,acceptance=(-2.0,3.0))
    learned=ranked["mode"]=="model" and ranked["fields"][0]==field
    return dict(mode="model" if learned else "directory",
                recommendation={"basis":"model" if learned else "matched","fields":[field]},
                qualification=f"{field}：{fields[field]['value']}。",brand_reference=True)
