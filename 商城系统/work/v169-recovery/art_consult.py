"""Source-bound quantities and package contents for art supplies."""

import json
import re
from pathlib import Path

from bundle_consult import NUMBER, UNCERTAIN, number


ROLES = {
    "图案数量": ("书中可填色的图画", "一本有几幅画可以涂、多少个不同的线稿场景", "按幅计数"),
    "纸张数量": ("实物画纸", "一本纸拆开有多少张，够分给几个人一人一张", "按纸张计数"),
    "页数": ("本册页数", "从头翻到尾一共有几页", "品牌列明的页数"),
    "每份笔支数": ("实物笔杆", "每盒有几支笔可以拿在手上或分给同学", "按完整笔杆计数"),
    "颜色数量": ("颜色种类", "一套能画出多少种颜色，色数有几种", "品牌明确列出的颜色数量"),
    "随附物品": ("商品的包装清单", "除了本子或笔还送来什么、有没有配墨胆、笔刷或削笔器", "列明盒内附带的工具"),
    "每份画棒数量": ("画棒实物", "一套有几根油画棒或蜡笔", "按棒计数"),
    "使用方式": ("画材的用法", "使用画材作画、书写或组合部件时的操作", "只说明品牌列出的使用方法"),
    "纸面设计": ("画纸正反面", "图案印在哪面，背面有无图案、是空白还是网点", "仅限资料明确的纸面设计"),
    "装订方式": ("画册或笔记本靠书脊一侧的纸页", "用什么结构把内页固定成册", "线圈、胶装、订钉或线装等装订结构"),
    "纸张定量": ("画纸规格", "纸的克重、每平方米多少克或磅重", "按品牌单位列出的纸张定量"),
}
TOPICS = {
    "图案数量": r"几幅|多少幅|图案数|(?:多少|几[个种张]).{0,5}(?:场景|图案|线稿|图画|插画)|(?:图案|线稿|图画).{0,7}(?:多少|几幅|几个)",
    "纸张数量": r"纸张数|(?:几|多少)张(?:画纸|纸|白纸)?(?![^，。？?]{0,3}(?:图|画面))|(?:画纸|白纸)(?:总共有|一共有|总共|共有|有)多少",
    "页数": r"页数|几页|多少页|页码",
    "每份笔支数": r"笔支数|(?:几|多少)[支枝杆]|(?:笔杆|铅笔|彩铅|软头笔).{0,5}(?:几根|多少根)|(?:几|多少)根.{0,3}(?:铅笔|笔杆|彩笔)",
    "颜色数量": r"色数|颜色数|几色|多少色|(?:几|多少|[0-9]+)[种个].{0,3}(?:颜|色)|(?:颜色|色彩).{0,6}(?:几种|多少种)",
    "随附物品": r"随附|附带|附赠|附送|包含什么|还(?:有|给|带)什么|(?:附|配|带|送|含|寄来|一起寄|自带).{0,8}(?:彩铅|笔刷|铅笔|墨胆|墨囊|墨水|画笔|削笔|卷笔|刷子)|(?:彩铅|铅笔|笔刷|墨胆|墨囊|削笔器).{0,8}(?:另买|一起|一块|自备|随盒|得买)|(?:盒|包)里.{0,7}(?:有什么|都有啥)",
    "每份画棒数量": r"(?:几|多少)(?:根|只|支|块).{0,3}(?:画棒|蜡笔|粉彩棒)|(?:画棒|蜡笔|粉彩棒).{0,6}(?:几根|多少根|几支|多少支)",
    "使用方式": r"水溶|蘸水|加水|湿画(?!笔|刷)|用水晕|晕开|水彩效果",
    "纸面设计": r"背面|反面|双面印|单面印|两面.{0,4}(?:有图|印|空白)|空白页|点阵|点格",
    "装订方式": r"装订|线圈|圈装|胶装|平摊|平铺|骑马钉",
    "纸张定量": r"克重|磅重|多少磅|几磅|纸张定量|每平(?:方米)?.{0,6}克|g\s*/\s*m[²2]|gsm",
}
PACKS = re.compile(rf"({NUMBER})\s*(?:盒|套|份|本)")
TOTAL = re.compile(r"一共|合计|总共|加起来|总数|总计|按(?:我选|当前|页面|所选)")
OUTSIDE = re.compile(r"退货|退款|换货|发票|优惠|收货地址|保修|售后|运费|库存|多少钱|到货时间")
METHOD = "使用方式"
GENERAL_METHOD = re.compile(r"(?:怎么|怎样|如何)(?:使用|用|操作|上手)|使用方法|用法|使用说明")
SECTION = re.compile(r"每(?:一)?[段节截]|各[段节截]|一[段节截]|拆(?:开|下|散)|拔(?:出|下)|分开|单独|各自")
MARK = re.compile(r"画|涂|写|上色|出墨|能用|可以用")
STACK = re.compile(r"(?:堆[叠起]|叠(?:在一起|起来|成)|(?:拼|组|接|装)(?:回|成|到一起|在一起|起来))")
LOW_LIGHT = re.compile(r"暗处|光线.{0,4}(?:暗|差|不足)|天黑|黑暗|灯光暗|没开灯|看不清")
UNCOVERED_METHOD = re.compile(r"续航|电池|亮度|流明|可擦|擦掉|洗掉|洗得掉|防水|耐水|防晒|"
                              r"永久|持久|掉色|褪色|干(?:得|燥)|多久|多长时间|"
                              r"玻璃|皮肤|衣服上|布料上|布袋|织物|清洗|洗笔|断水|没墨|不出墨|补墨|灌墨|换芯|扭矩")
WATER_PENCIL_ROLE = ("水溶性彩铅在纸面上的画法",
                     "彩铅画好以后，用湿润的画笔在着色处轻刷，把笔迹中的颜色化开，形成水彩晕染。",
                     "画在纸上的颜色是否可以用水调开，先画再润湿。")
BRAND_QUESTION = re.compile(r"(?:是(?:什么|哪个|哪一个)(?:牌子|品牌)(?:(?:推出|生产|出品)的)?|"
                            r"(?:品牌|牌子)(?:是|叫)(?:什么|啥)|"
                            r"(?:是|由)(?:哪家|谁家|哪家公司|哪个品牌)(?:出品|出|生产|推出)(?:的)?)"
                            r"(?:呢|啊|呀|吗)?[？?。！!\s]*$")


def wet_pencil_technique(question):
    """Recognize water acting on colour already laid down, independently of the SKU."""
    return (re.search(r"湿|润|清水|蘸.{0,2}水|沾.{0,2}水",question)
            and re.search(r"色|彩线|笔迹|铅笔线|画好|画完|涂完|涂好",question)
            and re.search(r"推|抹|扫|带[一过]|化开|散开|柔和|柔化|混色|晕",question))


def method_topic(q, fields):
    """Verify that the requested technique is described for this particular product."""
    actual = fields.get(METHOD,{}).get("value","")
    if UNCOVERED_METHOD.search(q):
        return "missing" if actual else None
    anchors = []
    if re.search(TOPICS[METHOD],q):
        anchors.append("加水")
    if (SECTION.search(q) and MARK.search(q)) or STACK.search(q):
        anchors.append("堆叠")
    if LOW_LIGHT.search(q) and MARK.search(q):
        anchors.append("照明")
    if anchors:
        return "known" if all(a in actual for a in anchors) else "missing"
    if GENERAL_METHOD.search(q):
        return "known" if actual else "missing"
    return None


def with_art_evidence(records):
    specs = json.loads(Path(__file__).with_name("art-supply-specs.json").read_bytes())
    enriched = []
    for row in records:
        spec = specs.get(row.get("store", {}).get("source_url"))
        if not spec:
            enriched.append(row)
            continue
        fields, roles = dict(row["fields"]), dict(row.get("roles", {}))
        art_fields = []
        for field, value in spec.items():
            if field not in ROLES or not isinstance(value, str) or not value:
                continue
            fields.setdefault(field, {"value":value, "unit":"code"})
            subject, meaning, scope = ROLES[field]
            if field == METHOD:
                instruction = fields[field]["value"]
                # Preserve the verified v169 role for water-soluble pencils.
                # The same role misdescribes markers and illuminated graphite.
                meaning = ("颜料能否蘸水晕开、双头如何使用" if "水溶性彩铅" in instruction
                           else instruction.rstrip("。"))
            roles[field] = (subject, meaning, f"{scope}。本款资料：{fields[field]['value']}")
            art_fields.append(field)
        enriched.append({**row,"fields":fields,"roles":roles,"art_evidence":tuple(art_fields),
                         "retail_field_ranking":bool(roles)})
    return tuple(enriched)


def advise(lane, rows, prompt, quantity):
    if len(rows) != 1 or not rows[0].get("art_evidence"):
        return None
    q = prompt["question"]
    if OUTSIDE.search(q):
        return None
    if BRAND_QUESTION.search(q) and (brand:=rows[0]["fields"].get("品牌",{}).get("value")):
        return dict(mode="directory",recommendation={"basis":"matched","fields":["品牌"]},
                    qualification=f"这款画材的品牌是 {brand}。",brand_reference=True)
    if re.search(r"透[页印]|渗墨|[透渗](?:到|过)(?:纸背|背面|反面|另一面)|洇墨|"
                 r"纸.{0,3}(?:厚度|多厚)|(?:整本|一本).{0,5}(?:多重|几克|多少克)",q):
        note = "现有资料无法确认所问的整本重量、纸厚或防渗效果。"
        if "纸张定量" in rows[0]["art_evidence"]:
            value = rows[0]["fields"]["纸张定量"]["value"]
            return dict(mode="directory",recommendation={"basis":"matched","fields":["纸张定量"]},
                        qualification=f"品牌标注的纸张定量为{value.rstrip('。')}。{note}",brand_reference=True)
        return dict(mode="clarify",message=note)
    targets = [field for field, pattern in TOPICS.items() if re.search(pattern, q)]
    method = method_topic(q,rows[0]["fields"])
    if method == "missing":
        return dict(mode="clarify",message="当前商品的品牌资料未说明你问的具体用法。")
    if method and METHOD not in targets:
        targets.append(METHOD)
    refills = re.search(r"(?:几|多少)[支枝根个管枚]?(?:替换)?(?:墨胆|墨囊|笔芯)|(?:墨胆|墨囊|笔芯).{0,5}(?:几|多少)[支枝根个管枚]?",q)
    if refills:
        if "每份笔支数" in targets and not re.search(TOPICS["每份笔支数"], q[:refills.start()] + q[refills.end():]):
            targets.remove("每份笔支数")
        if "随附物品" not in targets:
            targets.append("随附物品")
    if "每份画棒数量" in targets and "每份笔支数" in targets:
        targets.remove("每份笔支数")
    if not targets and wet_pencil_technique(q):
        row=rows[0]
        if "水溶性彩铅" not in row["fields"].get(METHOD,{}).get("value",""):
            return dict(mode="clarify",message="当前商品的品牌资料未说明它能以水晕染。")
        study={**row,"roles":{**row["roles"],METHOD:WATER_PENCIL_ROLE}}
        ranked=lane.suggest([study],prompt,history=(),acceptance=(-2.0,3.0))
        learned=ranked.get("mode")=="model" and ranked["fields"][:1]==[METHOD]
        return qualify(rows,dict(mode="model" if learned else "directory",
                                 recommendation={"basis":"model" if learned else "matched","fields":[METHOD]}))
    # Let the trained ranker resolve ordinary action descriptions when no
    # specific relation was requested and a brand instruction actually exists.
    if (not targets and METHOD in rows[0]["art_evidence"]
            and re.search(r"落笔|下笔|动笔|作画|素描|涂色|怎么摆弄|怎么弄|如何开始",q)
            and not re.search(r"品牌|货号|适合|适用|年龄|儿童|哪种纸|哪种材质|效果|味道|多久|几|多少|\d|损坏|坏了",q)):
        ranked = lane.suggest(rows,prompt,history=(),acceptance=(-2.0,3.0))
        if ranked.get("mode") == "model" and ranked["fields"][:1] == [METHOD]:
            return qualify(rows,dict(mode="model",recommendation={"basis":"model","fields":[METHOD]}))
    if not targets:
        return None
    row = rows[0]
    known = [field for field in targets if field in row["art_evidence"]]
    missing = [field for field in targets if field not in known]
    sections = [f"{field}：{row['fields'][field]['value'].rstrip('。')}。" for field in known]
    counts = PACKS.findall(q)
    if (TOTAL.search(q) or (counts and re.search(r"分到|分给|分下去|到手|收到",q))) and ("每盒" not in q and "每份" not in q):
        if len(counts) > 1 or UNCERTAIN.search(q.replace("本", "份")):
            return dict(mode="clarify",message="请确认要合计的份数。")
        amount = number(counts[0]) if counts else quantity
        if amount is None or amount < 1:
            return dict(mode="clarify",message="请用正整数填写要合计的份数。")
        if amount > 1:
            for field in known:
                if field == "随附物品" and refills:
                    refill_count = re.search(r"(\d+)\s*([支枚个管])(?:替换)?(墨囊|墨胆|笔芯)",row["fields"][field]["value"])
                    if refill_count:
                        each, unit, name = refill_count.groups()
                        sections.append(f"按 {amount} 份计算，共 {amount * int(each)} {unit}{name}。")
                if field == "颜色数量":
                    sections.append("同款同配色的多份套装重复这些颜色，色种数不能按份数相乘。")
                if field not in ("每份笔支数", "每份画棒数量", "纸张数量", "页数"):
                    continue
                measurement = re.match(r"(\d+)\s*([支枝张页根])", row["fields"][field]["value"])
                if measurement:
                    each, unit = measurement.groups()
                    sections.append(f"按 {amount} 份计算，共 {amount * int(each)} {unit}。")
    if missing:
        sections.append("当前商品资料未注明" + "、".join(missing) + "。")
    if not known:
        return dict(mode="clarify",message="".join(sections))
    basis = "matched"
    if len(known) == 1 and not missing:
        ranked = lane.suggest(rows, prompt, history=(), acceptance=(-5.0,1.5))
        if ranked.get("mode") == "model" and ranked["fields"][:1] == known:
            basis = "model"
    quantities = {"每份笔支数":"art_pencils","每份画棒数量":"art_crayons","纸张数量":"art_sheets","页数":"art_pages"}
    quantity_topics = [quantities[field] for field in known if field in quantities]
    return dict(mode="directory",recommendation={"basis":basis,"fields":known},
                qualification="".join(sections),brand_reference=True,
                **({"quantity_topic":quantity_topics[0]} if len(quantity_topics)==1 else {}))


def qualify(rows, result):
    fields = result.get("recommendation", {}).get("fields", [])
    if len(rows) == 1 and len(fields) == 1 and fields[0] in rows[0].get("art_evidence", ()):
        field = fields[0]
        result.update(qualification=f"{field}：{rows[0]['fields'][field]['value'].rstrip('。')}。",
                      brand_reference=True)
    return result
