"""Selected Klean Kanteen product-page specifications and existing catalogue proofs."""

import json
import re
from pathlib import Path
from fractions import Fraction
from unicodedata import normalize

from receipt_observation import MEASURE, read_measure, UNIT_SCALE

# Each entry uses the selected product's exact brand URL. Values come from its
# Description, Features and Specs. "iced" is a rating for drinks with ice.
SPECS = json.loads(Path(__file__).with_name("bottle-specs.json").read_text("utf8"))
CARE = json.loads(Path(__file__).with_name("bottle-care.json").read_text("utf8"))
WASH = re.compile(r"洗碗机|机洗|手洗|水洗|清洗|刷洗|怎么洗|怎样洗|如何洗|一[块起同]洗|一并洗|分开洗|洗洁精|泡水|浸泡")
BODY = re.compile(r"[杯瓶壶][身体]|[杯瓶壶]子?本身|[杯瓶壶]子?(?:和|跟|与|、)(?:原配)?盖|内胆|印花|图案|花纹|外壁|内壁")
CAP = re.compile(r"盖")
CARE_LIMIT = re.compile(r"消毒|高压|蒸汽|煮沸|煮开|开水烫|微波|漂白|强酸|强碱|碱洗|次氯酸|洗衣机")
CAPACITY = re.compile(r"容量|毫升|盎司|多少升|半升|\bml\b|\boz\b|(?:装|盛|灌)(?:得下|下|得了)?多少(?:水|咖啡|茶)?", re.I)
THERMAL = re.compile(r"保温|保热|保冷|保冰|保凉|隔热|单层|双层|真空|(?:热水|咖啡|冰水).{0,5}(?:多久|几小时|凉得快)")
DURATION = re.compile(r"多久|多长时间|小时|一整天|一晚上|过夜")
LEAK = re.compile(r"防漏|漏水|会漏|漏不漏|防溅|倒放|横放|倒着放|横着放|倒过来")
LID = re.compile(r"(?:杯盖|瓶盖|壶盖|盖子)(?:是|用的)?(?:什么|哪)(?:种|款|类型|样)|什么(?:样的)?盖|哪种盖|哪款盖|盖型|盖子吗|带盖吗|带不带盖|(?:配|有|送|附|带).{0,4}(?:盖子|杯盖|壶盖|瓶盖)|吸管盖吗|(?:有|用|带|配|送)吸管")
OTHER_PART = re.compile(r"(?:杯盖|瓶盖|壶盖|背包|书包|杯套)的?容量|盖子.{0,4}(?:装多少|多少毫升)|另一款|别的款|换.{0,5}(?:盖|吸管)|单买|另购")

def care_advice(row,question):
    product = CARE["products"].get(row["store"]["source_url"])
    cleaning = WASH.search(question) or (
        (BODY.search(question) or CAP.search(question)) and
        re.search(r"怎么清理|如何清理|怎样清理|清洁后|怎么清洁|如何清洁|浸着|泡着",question))
    if not cleaning:
        return None
    if re.search(r"不(?:是想|是|想|用|要)问.{0,6}(?:洗|护理)|(?:另配|另换|替换|换成|另外买).{0,12}盖",question):
        return None
    if not product or row["id"] not in product["verified_skus"]:
        return {"mode":"clarify","message":"尚未核实所选规格的清洗说明，请以这件商品随附的护理指引为准。"}
    if CARE_LIMIT.search(question) or re.search(r"洗碗机.{0,9}(?:温度|多少度|几度|多久|分钟|小时|程序|模式)|密封圈|垫圈|吸管(?!盖)|过滤网|背带|杯套|刷子",question):
        return {"mode":"clarify","message":"当前资料未确认你问的部件或具体处理条件，不能据此判断能否这样清洗。","brand_reference":True}
    body, cap = BODY.search(question), CAP.search(question)
    both = (not body and not cap) or re.search(r"一起|一块|一同|一并|连同|连盖|整[只个瓶杯套件]|全套|都能|全都|分别",question)
    notes = []
    response = dict(mode="directory",brand_reference=True)
    if body or both:
        vessel = product["vessel"]
        uncoated = product.get("uncoated") or row["id"] in product.get("bare_steel_skus",[])
        if product["body"] == "graphic":
            if product.get("machine_evidence"):
                notes.append(f"品牌将这款{vessel}标为可机洗。")
            elif re.search(r"洗碗机|机洗",question):
                notes.append(f"这款{vessel}的图案护理说明只建议手洗，未确认其可机洗。")
            notes.append(f"为保护{product.get('print_name','图案')}，品牌建议{vessel}手洗，可用温水和洗洁精轻洗。经常高温机洗可能使图案褪色。")
            response["bottle_care_faq"] = True
        else:
            notes.append(f"所选{vessel}可放入洗碗机，也可用温水和洗洁精手洗。")
            if product.get("uncoated"):
                notes.append("品牌注明这款没有使用油漆、油墨或涂层。")
            if not uncoated:
                notes.append("为保持彩色涂层或印花的外观，品牌建议平时以手洗为主，高温机洗可能使颜色逐渐褪去。")
            if product.get("body_faq") or not uncoated:
                response["bottle_care_faq"] = True
    if cap or both:
        if product["cap_status"] == "verified":
            cap_kind = product["cap"]
            guide = CARE["caps"][cap_kind]
            notes.append(f"原配{guide['name']}{guide['method']}")
            response["bottle_care_cap"] = cap_kind
        elif product["cap_status"] == "compatible_only":
            notes.append("商品页只列出可搭配的杯盖，未列为随杯附送。若手上另配了盖子，请按该盖型号的说明清洗。")
        else:
            notes.append("这款随附杯盖，但尚未核实这只盖子的单独护理说明，不能确认它是否可机洗。")
    if re.search(r"保修|保换|包赔",question):
        notes.append("护理说明无法判定损坏原因和保修范围，具体处理需按对应订单核实。")
    response["qualification"] = "".join(notes)
    return response


def water_target(question):
    text = normalize("NFKC", question).lower()
    if not re.search(r"够(?:不够|喝|装|用|吗|么)|装得(?:下|了)|装下|能(?:否|不能)装|放得下", text):
        return None
    if not re.search(r"水|饮料|果汁|咖啡|牛奶|茶|够喝|(?:壶|杯|瓶)装得下", text):
        return None
    if re.search(r"手机|小瓶|小杯|易拉罐|罐装|瓶装|整瓶|口袋|背包|书包|放进|放入|够几人|几个人|每天|一天|每日|药|剂量|冰块|加冰|干冰|沸水|开水|粉|冲泡|稀释|几瓶|[至~～×*%负−-]|(?:两|三|四|五|多|几|\d+)杯", text):
        return None
    values = list(MEASURE.finditer(text))
    if len(values) != 1 or values[0][2] not in ("毫升","升","公升","ml","l"):
        return None
    value = read_measure(values[0])
    if value is not None and value > 0:
        return value * UNIT_SCALE[values[0][2]][1]
    return None


def consult(rows, question):
    if len(rows) != 1 or rows[0].get("store", {}).get("brand") != "Klean Kanteen":
        return None
    if re.search(r"(?:杯盖|瓶盖|壶盖|盖子)(?:本身|单独|自己)?也?(?:是|能|会|有|算|的)?(?:双层|单层|隔热|保温|保冷|真空)", question):
        return {"mode": "clarify", "message": "所列保温参数对应整只杯壶。当前资料未单列杯盖自身的保温时长。"}
    if OTHER_PART.search(question):
        return None
    row = rows[0]
    if advice := care_advice(row,question):
        return advice
    fields = row["fields"]
    spec = SPECS.get(row["store"]["source_url"], {})
    notes, proofs = [], []

    def field(name):
        if name in fields:
            proofs.append(name)
            return fields[name]["value"]
        return None

    empty_weight = re.search(r"(?:空(?:杯|壶|瓶)|(?:杯|壶|瓶)(?:子|身)?(?:本身|自身|自重)).{0,12}(?:重|称)|(?:空重|自重)",question)
    if empty_weight:
        weight = next((field(key) for key in ("空壶重量","空瓶重量","空杯重量","商品自重") if key in fields), None)
        notes.append(f"所选款的自重为{weight}。" if weight else "容量表示能装多少水。当前规格没有列出空壶自重，不能据容量推算。")
    target_ml = water_target(question)
    if (CAPACITY.search(question) or target_ml is not None) and (empty_weight or not re.search(r"重量|自重|多重|重多少|净重|毛重", question)):
        capacity = field("容量")
        ounces = re.fullmatch(r"(\d+) 液量盎司", capacity or "")
        if ounces:
            if "ml" in spec:
                metric = f"品牌规格表标为 {spec['ml']} 毫升"
            else:
                metric = f"按美制液量盎司换算约 {round(int(ounces[1]) * 29.5735295625)} 毫升"
            notes.append(f"所选杯壶的标示容量为 {capacity}，{metric}。")
            if target_ml is not None:
                nominal = Fraction(str(spec["ml"])) if "ml" in spec else int(ounces[1]) * Fraction("29.5735295625")
                if abs(nominal - target_ml) < 1:
                    notes.append("需求量与标示容量几乎相同，装到这个量时余量很小。")
                elif nominal > target_ml:
                    notes.append("按标示容量，一杯能装下你说的水量。")
                else:
                    notes.append("按标示容量，一杯装不下你说的全部水量，需要分装。")
    if THERMAL.search(question.replace("保温杯", "杯").replace("保温壶", "壶")) or re.search(r"(?:是|算)(?:个|是个|一款)?保温[杯壶][吗么]", question):
        structure = field("杯壶结构") or spec.get("insulation")
        if structure == "单层壶身":
            notes.append("这款是单层壶身，没有真空保温层。")
        elif structure:
            notes.append(f"这款采用{structure}设计。")
        else:
            notes.append("当前规格资料未确认这款杯壶是否保温。")
        if DURATION.search(question) and structure != "单层壶身":
            limits = [f"{label}最长 {spec[key]} 小时" for key, label in
                      (("hot_hours", "保热"), ("iced_hours", "加冰保冷")) if key in spec]
            if limits:
                notes.append("品牌标示" + "、".join(limits) + "。")
            else:
                notes.append("现有资料未核实这款的具体保温或保冷时长。")
            if limits and "hot_hours" not in spec:
                notes.append("现有资料未核实保热时长。")
        if spec.get("hot_straw_warning") and re.search(r"保温|保热|热水|咖啡", question):
            notes.append("品牌提醒，这款钢吸管盖不宜饮用很烫的液体。")
    if LEAK.search(question):
        leakproof = spec.get("leakproof")
        if leakproof is True:
            notes.append("品牌将这款杯壶的原配盖标为防漏，携带前请确认盖子已正确装好并关紧。")
        elif leakproof is False:
            notes.append("品牌规格表明确标为不防漏。装有饮料时请直立携带。")
        else:
            notes.append("现有资料未核实这款杯壶配原盖的防漏性能，无法确认装水后可倒放。")
    if LID.search(question) and not re.search(r"材质|材料|直径|口径|尺寸|多重|多长|几个|几根|能洗|洗碗机", question):
        lid = field("盖型") or spec.get("lid")
        if lid:
            notes.append(f"所选款配的是{lid}。")
            if "吸管" in question and spec.get("straw"):
                notes.append(spec["straw"] + "。")
        elif spec.get("compatible_lids"):
            notes.append(f"品牌列出可搭配 {spec['compatible_lids']}，没有把这两款盖子列为随杯附送。")
        else:
            notes.append("现有规格尚未核实这款随附的杯盖。")
    if not notes:
        return None
    message = "".join(notes)
    reference = {"brand_reference": True} if spec else {}
    if proofs:
        return dict(mode="directory", recommendation={"basis": "matched", "fields": proofs},
                    qualification=message, **reference)
    return dict(mode="clarify", message=message, **reference)
