"""Keep a quote in the sale unit of the selected SKU."""

import re
from decimal import Decimal
from unicodedata import normalize

import net_measure_price
from boundary_intent import POLITE_CLAUSE
from shopper_quote import PRICE_CHECK
from bundle_consult import NUMBER, UNCERTAIN, number
from purchase_catalogue import ITEMS


MEASURE = r"个茶包|小袋|小包|茶包|件|份|盒|箱|袋|包|组|套|匣|联|罐|筒|瓶|支|枝|根|管|块|片|卷|张|枚|颗|个|双|本|台|只"
REQUEST = re.compile(rf"(?P<count>{NUMBER}|单|每|整)\s*(?P<unit>{MEASURE})(?!装|套|组)")
PRICE = re.compile(r"多少钱|什么价|价格|售价|单价|总价|小计|多少[元块钱]|合计多少|总共多少|一共多少|几元|几块")
GENERIC = {"件", "份"}
PACK_FIELDS = ("包装规格", "包装数量", "尺寸")
COMPONENTS = {"boxes": "盒", "pouches": "袋", "bottles": "瓶", "cans": "罐",
              "tea bags": "个茶包", "tea bag": "个茶包"}
DOCUMENTED = {(name, condition): (units, definitions)
              for name, _, condition, units, definitions in ITEMS}
AVERAGE = re.compile(r"折合|折算|平均|均摊|摊下来|摊到|均价")
PRICE_LANGUAGE = re.compile(r"钱|几元|几块|几毛|几分|多少元|价格|均价|单价|多少(?:呢|呀|啊)?$")
NON_MONEY = re.compile(r"重量|克重|容量|尺寸|浓度|长度|多重|多长|平均寿命|平均时间|使用次数")
PER_UNIT = re.compile(r"(?:每(?:一)?|单|一)\s*(个茶包|小茶包|小袋|小包|茶包|支|枝|根|管|盒|箱|袋|包|瓶|罐|块|个|件|套|份|双)")
EXTRA_COST = re.compile(r"优惠|券|折扣|打折|活动价|折后|满减|返现|积分|运费|邮费|配送费|含税|税费|到手价|实付")
OTHER_OFFER = re.compile(r"另[一外]|其他|其它|别(?:款|家|的)|不同款|不同规格|混搭|跨店|换成|换款")
AVG_FIELDS = {"支": "每份笔支数", "根": "每份铅芯数", "管": "每份管数", "块": "每份橡皮数"}
# eeBoo lists die-cut boxes, tins and cylindrical canisters separately. The
# issued manufacturer part numbers identify the checked packs without assuming
# every coloured pencil set from the brand shares one container.
EEBOO_PENCIL_PACKS = {
    "盒": {"PDD320": 12, "PDD313": 12, "PJM441": 6, "PJM465": 6,
          "PDD337": 12, "PDD310": 12, "PDD890": 12, "PDS906": 12,
          "PJS242": 6, "PJS811": 6, "PWM707": 24, "PWM913": 24, "PWM890": 24},
    "筒": {"PTB273": 25, "PTB327": 25},
}


def _value(offer, key):
    values = offer.get("details", {}).get(key, [])
    if len(values) == 1:
        fact = values[0]
        return str(fact["value"]) + str(fact.get("display_unit", ""))
    return str(offer.get("attributes", {}).get(key, ""))


def _pack(offer):
    product = offer.get("product", "")
    declared = DOCUMENTED.get((product, offer.get("condition")))
    if declared:
        units, definitions = declared
        return f"每{units[0]}含 {definitions[0][1]} {units[1]}", {units[0]}, set(units[1:])
    if _value(offer, "品牌") == "eeBoo":
        part = _value(offer, "品牌货号")
        for outer, releases in EEBOO_PENCIL_PACKS.items():
            if part in releases:
                return f"每{outer} {releases[part]} 支", {outer, "套"}, {"支", "枝"}
    # Manufacturer lists this retail carton as 10 sachets per box.
    # https://www.rishi-tea.com/products/organic-cranberry-yuzu-herbal-teabag-sachets
    if _value(offer,"品牌货号")=="OCRYRTTB-RB" and _value(offer,"包装规格")=="10 Count":
        return "每盒含 10 个茶包", {"盒"}, {"个茶包", "茶包", "小袋", "小包", "袋", "包"}
    for key in ("每份罐数", "每套支数", "每份笔支数", "每份铅芯数", "每份画棒数量"):
        match = re.match(r"(\d+)\s*([罐支根])", _value(offer, key))
        if match:
            count, unit = match.groups()
            outer = {"套"} if key.startswith("每套") else set()
            if re.search(r"box of \d+", product, re.I):
                outer.add("盒")
            return f"每份 {count} {unit}", outer | ({unit} if count == "1" else set()), {unit}
    tube_pack = re.search(r"(\d+)\s*(?:pcs\.?|pieces)\s*/\s*tube\b.{0,35}?\b(\d+)\s*[- ]?pk\b", product, re.I)
    if tube_pack:
        per_tube, tubes = map(int, tube_pack.groups())
        return f"每包 {tubes} 管，每管 {per_tube} 根", {"包"}, {"管", "根"}
    for spec in (*(_value(offer, key) for key in PACK_FIELDS), offer.get("condition", "")):
        spec = str(spec).strip().lower()
        match = re.fullmatch(r"(\d+)\s*(?:ct\.?\s*)?(tea bags?|boxes|pouches|bottles|cans|盒|袋|罐|瓶|双|件)(?:装)?", spec)
        if match:
            count, unit = match.groups()
            unit = COMPONENTS.get(unit, unit)
            inners = {unit} | ({"袋", "包", "茶包", "小袋", "小包"} if unit == "个茶包" else set())
            return f"每份 {count} {unit}", (inners if count == "1" else set()), inners
        match = re.fullmatch(r"(\d+)[ -]*(?:pack|pk|count)", spec)
        if match:
            count = match[1]
            if (_value(offer, "品牌") == "Rishi Tea & Botanicals"
                    and _value(offer, "产品形态") == "气泡饮"):
                # This brand's Sparkling Botanicals are packed in sealed cans.
                return f"每份 {count} 罐", ({"罐"} if count == "1" else set()), {"罐"}
            return f"每份 {count} 件装", set(), set()
    boxed = re.search(r"\b(box|case|set) of (\d+)\b", product, re.I)
    if boxed:
        outer = {"box": "盒", "case": "箱", "set": "套"}[boxed[1].lower()]
        return f"每{outer} {boxed[2]} 件", {outer}, set()
    packed = re.search(r"\b(\d+)\s*[- ]?\s*(?:pk|pack)\b", product, re.I)
    if packed and int(packed[1]) > 1:
        return f"每份 {packed[1]} 件装", set(), set()
    if _value(offer, "包装形式") == "零售瓶":
        return "每份 1 瓶", {"瓶"}, set()
    return None


def _price_text(text):
    clauses = [part for part in re.split(r"[，,；;。？！?]", text) if part]
    priced = [i for i, part in enumerate(clauses) if PRICE.search(part)]
    if len(priced) == 1:
        index = priced[0]
        clause = clauses[index]
        if index and not REQUEST.search(clause) and re.search(r"买|要|订|拿", clauses[index-1]) and not re.search(r"库存|货|快递|运费|邮费", clauses[index-1]):
            return clauses[index-1] + clause
        return clause
    return text


COUNT_IN_DRINK_PACK = re.compile(r"(?:几|多少|若干)\s*个?\s*(?:小?(?:罐|瓶|听)|件装|独立(?:小)?包装)|"
                                 r"(?:一|整|半)打|(?:单|一)[罐瓶听].{0,12}还是|"
                                 r"是.{0,10}还是(?:整[组箱提]|[一二两三四五六七八九十\d]+[瓶罐听])|(?:[瓶罐听]数|几件装)")
# 「几件」 alone can ask how many sale units the customer may buy or return.
# An explicit pack and a contents predicate identify a count inside a sale unit.
PIECES_IN_PACK = re.compile(rf"(?:(?:每|{NUMBER})\s*(?:份|组|套)|(?:这(?:个|款)?|每个)?包装(?:里(?:面|头)?|内)?)"
                            r"(?:里(?:面|头)?|内|的)?(?:一共|总共|合计|总计|一起|到底)?"
                            r"(?:是|有|给(?:到)?|含(?:有)?|包含|装(?:了|着)?|能(?:拿|收)到|拿到|收到)?(?:我)?(?:几|多少)件")
PAUSED_COUNT_TOPIC = re.compile(r"(?:(?:那|我|这个|现在|暂时|先)*(?:不(?:是|用|要|想|再)?(?:看|问|查|管|聊|说|谈|考虑)|别(?:看|问|管|说))[^，,；;。？！?]{1,16}"
                                r"|[^，,；;。？！?]{1,16}(?:先|暂时)(?:不(?:看|问|管)|放一边)|"
                                r"(?:先|暂时)?把[^，,；;。？！?]{1,12}(?:放一边|搁一边|放到一边))$")
OTHER_PACK_QUESTION = re.compile(r"多少[钱元块]|[价折税]|运费|买得起|预算|库存|现货|有货|拆卖|单卖|散卖|能[否不].{0,3}单买|"
                                 r"毫升|容量|净重|克重|多少克|几克|咖啡因|糖|配料|口味|搭配|赠品|送的|"
                                 r"退货|退款|换货|漏发|缺[件失少]|少了|发错|没(?:有)?(?:收到|发)|登记|"
                                 r"起订|起售|限购|最多能买|至少要买|买.{0,4}送|拿货|(?:(?:另外|另|还)想问)|几(?:种|层|箱|盒|份)")
PACK_MULTIPLE = re.compile(rf"({NUMBER})\s*(?:份|组|套)(?!装)")
SELECTED_PACKS = re.compile(r"(?:我|当前|页面|现在|刚才|已经|已).{0,8}(?:选|勾)(?:中|好|了)?(?:的)?(?:这些|数量|份数|几份|件数)|"
                            r"按(?:当前|所选|这个)(?:数量|份数)")
MEASURE_INTRO = re.compile(r"(?:那|我|现在|这次|就|想|只)*(?:(?:改问|换个问题|再问|问一下|确认一下|想问|改查)"
                           r"(?:单罐|每罐|这款|饮料的?)?(?:容量|咖啡因(?:含量)?|剂量)?|先说(?:容量|咖啡因))")
DRINK_TYPE = re.compile(r"(?:我|先|想|请|问|一下|这|款|种|个|饮料|饮品|茶饮)*"
                        r"(?:是|属于|算)(?:(?:什么|哪种)(?:类型|种类|饮料|饮品|茶饮|的饮料)|哪(?:一)?类(?:饮料|饮品|茶饮)?)(?:呢|呀|吗)?")
LOOSE_OR_BAGGED = re.compile(r"(?:茶包|袋泡|小包|小袋).{0,12}还是.{0,12}(?:散[装茶]|按重|称重|克数)|"
                             r"(?:散[装茶]|按重|称重|克数).{0,12}还是.{0,12}(?:茶包|袋泡|小包|小袋)")


def drink_pack_answer(lane, rows, prompt, selected_quantity):
    if len(rows)!=1:
        return None
    row=rows[0]
    field="包装规格"
    label=row["fields"].get(field,{}).get("value","")
    brand_source=bool(row.get("store",{}).get("source_url"))
    category=row.get("category")
    bottled=category=="饮品" and row["fields"].get("包装形式",{}).get("value")=="零售瓶"
    loose=re.fullmatch(r"(\d+(?:\.\d+)?)\s*g\s+loose",label,re.I) if brand_source else None
    if not bottled and not (brand_source and label and ("产品形态" in row["fields"] or loose)):
        return None
    parts=[part.strip() for part in re.split(r"[，,。；;！？?]",normalize("NFKC",prompt["question"])) if part.strip()]
    active=[part for part in parts if not (PAUSED_COUNT_TOPIC.fullmatch(part) or POLITE_CLAUSE.fullmatch(part))]
    if bottled and len(active)>1:
        volume = row["fields"].get("标示容量",{}).get("value","")
        if volume:
            display = str(volume).replace(" ","").lower()
            active = [part for part in active if not re.fullmatch(
                r"(?:我)?(?:只)?(?:看到|看见)(?:了|写着)?"+re.escape(display),part.replace(" ","").lower())]
    focus="，".join(active)
    def recommend(field,note):
        ranked=lane.suggest(rows,{**prompt,"question":focus},acceptance=(-2.0,3.0))
        learned=ranked["mode"]=="model" and ranked["fields"][0]==field
        return dict(mode="model" if learned else "directory",recommendation={"basis":"model" if learned else "matched","fields":[field]},
                    qualification=note,**({"brand_reference":True} if brand_source else {}))
    if "产品形态" in row["fields"] and DRINK_TYPE.fullmatch(focus):
        return recommend("产品形态",f"当前规格的产品形态是{row['fields']['产品形态']['value']}。")
    if (loose and (LOOSE_OR_BAGGED.search(focus) or re.search(r"(?:多少|几|一打|半打|单独|独立|分装).{0,6}(?:小)?茶包|茶包.{0,5}(?:个数|数量|多少|几个)",focus))
            and not re.search(r"钱|价格|送|库存|不(?:是|用|想)?问|别问|单价|[毫千]克|咖啡因",focus)):
        return recommend(field,f"这款标为 {label}，是 {loose[1]} 克散茶。品牌资料未列出独立茶包的个数。")
    # A sale pack specifies pieces. Millilitres and milligrams require separate
    # label evidence even when the beverage or the caffeine class is known.
    if (category in ("气泡饮","茶饮浓缩液") and all(MEASURE_INTRO.fullmatch(x) for x in active[:-1]) and not net_measure_price.MONEY.search(focus)
            and not re.search(r"拆卖|库存|价格|不(?:是|用|想|要)?(?:问|看|查)|别问|配送|折合|平均|每100|每百|糖|兑水",focus)
            and re.search(r"(?:单|每|一|这)(?:一|个|小)?(?:罐|瓶|听)",focus)):
        if "咖啡因" in focus and re.search(r"毫克|\bmg\b",focus,re.I):
            caffeine=str(row["fields"].get("咖啡因标示",{}).get("value",""))
            if "咖啡因含量" not in row["fields"] and not re.search(r"\d",caffeine):
                label_note=f"当前规格标示为“{caffeine}”，" if caffeine else "当前规格的品牌资料"
                return {"mode":"clarify","message":label_note+"未列明每罐或每瓶的具体咖啡因毫克数。"}
        elif re.search(r"(?:几|多少|多大)(?:个)?(?:毫升|容量)|容量|\bml\b",focus,re.I):
            if not any("容量" in key or "毫升" in key for key in row["fields"]) and not re.search(r"毫升|\bml\b|fl\.?\s*oz",label,re.I):
                return {"mode":"clarify","message":"当前规格只标明包装件数，未列明每罐或每瓶的容量。"}
    if not (COUNT_IN_DRINK_PACK.search(focus) or PIECES_IN_PACK.search(focus)) or OTHER_PACK_QUESTION.search(focus) or re.search(
            r"不(?:是|用|想|要)(?:在)?(?:问|查|算|看)|别(?:问|查|算|看)|先不(?:管|考虑)|保质期|品牌|原料|看不看",focus):
        return None
    # Keep questions about a chosen pack separate from nested cartons and assortment counts.
    if re.search(r"每箱|每盒|每层|一箱.{0,8}(?:几组|几提)|每种|各有|凑成|拼成|能装|够不够",focus):
        return None
    offer={"product":row["product"],"condition":row["condition"],"details":{k:[v] for k,v in row["fields"].items()}}
    count_label=re.fullmatch(r"\s*\d+\s*(?:[- ]?(?:pack|pk|count)|(?:ct\.?\s*)?(?:bottles?|cans?|瓶|罐)(?:装)?)\s*",label,re.I)
    pack=_pack(offer) if count_label or bottled else None
    documented=re.fullmatch(r"每份 (\d+) (罐|瓶|件装)",pack[0]) if pack else None
    if not documented:
        if category in ("气泡饮","茶饮浓缩液") or re.search(r"罐|瓶|听|一打",focus):
            return {"mode":"clarify","message":f"当前包装标为 {label}，品牌资料未列明所问的罐数或瓶数。"}
        return None
    count=int(documented[1])
    unit=documented[2]
    quantities=PACK_MULTIPLE.findall(focus)
    if len(quantities)>1 or UNCERTAIN.search(focus):
        return {"mode":"clarify","message":"请确认要按几份完整包装计算。"}
    if SELECTED_PACKS.search(focus) and quantities:
        return None
    selected=bool(SELECTED_PACKS.search(focus))
    quantity=number(quantities[0]) if quantities else selected_quantity if selected else 1
    if type(quantity) is not int or quantity<0 or quantity==0 and not selected:
        return None
    unit_name="件" if unit=="件装" else unit
    if bottled:
        field="包装形式"
        volume=row["fields"].get("标示容量",{}).get("value")
        note=f"这款按瓶销售，一份是 {count} {unit_name}。"+(f"单瓶标示容量为 {volume}。" if volume else "")
    else:
        note=f"当前规格标为 {label}，一份是 {count} {unit_name}。"
    if selected and quantity==0:
        note+="页面当前选购数量为零。"
    elif quantity>1:
        note+=f"按 {quantity} 份算，共 {count*quantity} {unit_name}。"
    if unit=="件装":
        note+="品牌资料未注明每件采用罐装还是瓶装。"
    return recommend(field,note)


def average_price_clause(question):
    for clause in re.split(r"[，,；;。？！?]", normalize("NFKC", question)):
        if net_measure_price.RATE.search(clause):
            if net_measure_price.requested_units(clause):
                return clause
            continue
        if (AVERAGE.search(clause) and PRICE_LANGUAGE.search(clause)
                and not (NON_MONEY.search(clause) and not re.search("钱|元|价", clause))
                and not re.search(r"不(?:用|是|要)(?:问|算)?(?:平均|折合|均摊)", clause)):
            return clause
    return ""


def _divisor(offer, unit, evidence):
    """Return the number of the explicitly requested physical items per sale."""
    if not _value(offer, "品牌"):
        return None
    field = AVG_FIELDS.get(unit)
    if unit == "支" and "每份画棒数量" in evidence:
        field = "每份画棒数量"
    if field and field in evidence:
        if re.search(r"(?:纸张数量|页数)", " ".join(evidence)) or re.search(r"\b(?:kit|spirograph)\b", offer["product"], re.I):
            return None
        match = re.match(r"(\d+)\s*[支根管块]", str(evidence[field]["value"]))
        if match:
            return int(match[1])
    if unit in {"根", "管"} and re.search(r"\blead\b", offer["product"], re.I):
        tube = re.search(r"(\d+)\s*(?:pcs\.?|pieces)\s*/\s*tube\b.{0,35}?\b(\d+)\s*[- ]?pk\b", offer["product"], re.I)
        if tube:
            return int(tube[2]) * (int(tube[1]) if unit == "根" else 1)
    spec = _value(offer, "包装规格").strip().lower()
    for label in (spec, _value(offer, "包装数量").strip().lower()):
        component = re.fullmatch(r"(\d+)\s*(?:ct\.?\s*)?(tea bags?|boxes|pouches|bottles?|cans)", label)
        if component and COMPONENTS.get(component[2], "瓶") == unit:
            return int(component[1])
    if unit == "罐":
        count = re.fullmatch(r"(\d+)\s*罐", _value(offer, "每份罐数"))
        if count:
            return int(count[1])
        if _value(offer, "品牌") == "Rishi Tea & Botanicals" and _value(offer, "产品形态") == "气泡饮":
            size = re.fullmatch(r"(\d+)[ -]pack", spec)
            if size:
                return int(size[1])
    return None


def unit_price_values(pack_price_cents, count, scale=1):
    if type(pack_price_cents) is not int or pack_price_cents < 0 or count <= 0 or scale <= 0:
        return None
    return {"pack_price_cents": pack_price_cents, "count": count, "scale": scale,
            "average_cents": net_measure_price.rounded_rate(pack_price_cents, count, scale)}


def _comparable_basis(offer, evidence):
    title = offer["product"].lower()
    if (re.search(r"\b(?:sampler|bundle|kit|variety|spirograph|combo)\b", title)
            or (_value(offer, "品牌") == "Partake Foods" and re.search(r"\s[+&]\s", title))
            or "随附物品" in evidence):
        return None
    if basis := net_measure_price.compare_basis(offer):
        return basis
    if not _value(offer, "品牌"):
        return None
    for unit in ("个茶包", "罐", "根", "支", "块", "盒", "袋", "瓶"):
        count = _divisor(offer, unit, evidence)
        if not count:
            continue
        if unit == "个茶包":
            family = "tea-bag"
        elif unit == "罐":
            family = "sauce-jar" if _value(offer, "每份罐数") else (_value(offer, "产品形态") or title)
        elif unit == "根":
            family = "pencil-lead"
        elif unit == "支":
            if "每份画棒数量" in evidence:
                family = "wax-crayon" if "crayon" in title else "oil-pastel"
            else:
                pen = re.search(r"ballpoint|mechanical pencil|(?:color(?:ed)?|watercolor) pencils?|marker|gel pen|brush", title)
                family = pen[0] if pen else title
                if "pencil" in family and family != "mechanical pencil":
                    family = "coloured-pencil"
        else:
            # A box, pouch or bottle alone does not identify the merchandise
            # inside. Only pack variants of the same named article are comparable.
            family = (_value(offer, "品牌"), title)
        return family, unit, count, 1
    return None


def comparable_prices(ids, offers, evidence_by_id, prices_available):
    groups = {}
    for sku in ids:
        offer = offers[sku]
        basis = _comparable_basis(offer, evidence_by_id.get(sku, {})) if prices_available else None
        if basis:
            family, unit, count, scale = basis
            values = unit_price_values(offer["price_cents"], count, scale)
            if values:
                groups.setdefault((family, unit), {})[sku] = values
    for (_, unit), items in groups.items():
        if len(items) >= min(2, len(ids)):
            return {"unit": unit, "items": items}
    return {"unit": None, "items": {}}


SIZE = r"(\d+(?:\.\d+)?)\s*(毫升|千克|公斤|克|升|kilograms?|grams?|millilit(?:er|re)s?|lit(?:er|re)s?|kg|ml|g|l)"
SWITCH_SIZE = re.compile(r"(?:换(?:成|到|为|买)?|改(?:成|为|买)|切换(?:成|到)?|改选|选(?:中|择)?|买)\s*(?:那[袋款瓶]|这个规格|那个规格)?\s*" + SIZE, re.I)


def requested_size_offers(question, options):
    """Find a pack size explicitly requested as a purchase, independently of its rate basis."""
    text = net_measure_price.without_rate_label(normalize("NFKC", question))
    intents = [m for m in SWITCH_SIZE.finditer(text) if not re.search(r"(?:不(?:用|要|想|打算)?|别)\s*$", text[:m.start()])]
    if not intents:
        return None
    def size_key(quantity, unit):
        u = unit.lower()
        volume = u in {"毫升", "升", "ml", "l"} or u.startswith(("lit", "millilit"))
        large = u in {"千克", "公斤", "kg", "升", "l"} or u.startswith(("kilogram", "lit"))
        return ("volume" if volume else "mass", Decimal(quantity) * (1000 if large else 1))
    wanted = {size_key(*m.groups()) for m in intents}
    if len(wanted) != 1:
        return []
    targets = []
    for option in options:
        for axis in ("净含量","标示容量","包装规格","容量","重量"):
            value = str(option["attributes"].get(axis,""))
            match = re.fullmatch(SIZE + r"(?:\s*(?:装|loose))?", value, re.I)
            if match and size_key(*match.groups()) in wanted:
                targets.append(option["id"])
                break
    return targets


def _average(offer, question, clause, evidence, price_cents):
    if EXTRA_COST.search(question) or OTHER_OFFER.search(question):
        return {"message": "参考均价只能按当前所选规格的商品标价和装数计算。涉及其他规格、优惠或额外费用时，需要先确认各自的结算金额。"}
    after = clause[AVERAGE.search(clause).end():]
    matches = PER_UNIT.findall(after)
    if not matches and not re.search("每|单|一|毫升|升|克|公斤|斤|厘米", after):
        matches = PER_UNIT.findall(clause)
    aliases = {"枝": "支", "小茶包": "个茶包", "茶包": "个茶包"}
    units = {aliases.get(unit, unit) for unit in matches}
    unit = next(iter(units)) if len(units) == 1 else ""
    accessory = re.search(r"(?:每一?|单|一)[支枝](?:替(?:换)?芯|铅芯|笔芯|墨芯|墨囊|替换装|卷笔刀)", clause)
    count = None if accessory else _divisor(offer, unit, evidence)
    if not count:
        return {"message": "当前规格没有足够的装数或计量依据来核算所问单位的均价，可按整份商品询价。"}
    values = unit_price_values(price_cents, count)
    if values is None:
        return {"message": "当前规格没有可核对的商品标价，暂时无法计算参考均价。"}
    average_cents = values["average_cents"]
    outer = "盒" if re.search(r"\bbox of \d+\b", offer["product"], re.I) else "份"
    return {"qualification": f"每{outer} {count} {unit}，整{outer}标价 {price_cents // 100}.{price_cents % 100:02d} 元。"
                       f"折合每{unit}约 {average_cents // 100}.{average_cents % 100:02d} 元，按整{outer}结算。"}


def price_scope(offer, question, *, evidence=None, price_cents=None):
    """Return a guarded message or a verified whole-offer count, else defer."""
    normalized = normalize("NFKC", question).strip()
    if rate := net_measure_price.price_reply(offer, normalized, price_cents):
        return rate
    clause = average_price_clause(normalized)
    if clause:
        return _average(offer, normalized, clause, evidence or {}, price_cents)
    confirmation = PRICE_CHECK.fullmatch(normalized)
    # In a quoted amount, 块 is currency. Only the purchase phrase can name a sale unit.
    text = (confirmation["units"] or "") if confirmation else _price_text(normalized)
    requests = list(REQUEST.finditer(text))
    explicit_split = bool(re.search(r"拆(?:零|卖|售|开卖)|散(?:买|卖|装价)|单买|只买一", text))
    if not requests and not explicit_split:
        return None
    pack = _pack(offer)
    if not pack:
        if explicit_split or any(m["unit"] in {"箱", "罐", "管", "支", "枝", "根"} for m in requests):
            return {"message": "当前价格按所选规格的一份计算，未列出所问单位的独立售价。可按购买份数询价。"}
        return None
    description, outer, inner = pack
    invalid = [m for m in requests if m["unit"] not in outer and
               (m["unit"] not in GENERIC or (m["unit"] in inner and explicit_split))]
    if invalid or (explicit_split and not requests):
        return {"message": f"当前规格{description}，按整份销售。所问单位没有单列价格，可按购买份数询价。"}
    if len(requests) == 1 and requests[0]["unit"] in outer:
        match = requests[0]
        if re.search(r"负|半|[~～至到或./-]\s*$", text[:match.start()]) or re.search(r"(?:两三|三四|四五|五六|六七|七八|八九)", match["count"]):
            return {"message": "请给出一个确定的整份购买数量，以便核对小计。"}
        count = 1 if match["count"] in {"单", "每", "整"} else number(match["count"])
        if count and count > 0:
            return {"quantity": count}
    return None
