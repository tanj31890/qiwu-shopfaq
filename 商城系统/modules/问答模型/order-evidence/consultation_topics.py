"""Narrow the requested evidence to a purchase, payment, or documentation source."""

import re
from consultation_semantics import infer_topic


COLOUR = re.compile(r"颜色|配色|色号|花色|(?:什么|啥|哪个|哪种|哪一款|哪个款|哪款|哪一?个?|选的)[色顔颜](?:儿|系|调)?")
SIZE = re.compile(r"尺码|(?:哪|什么|啥)(?:一|个|种)*码|(?:是不是|选的是|确认(?:是)?|核对(?:是不是)?|是否(?:选了|是)?)"
                  r".{0,5}[smlx]{1,4}\s*码(?:[吗呀啊呢]|$)", re.I)
SIZE_LABEL = re.compile(r"(?:[smlx]{1,4}|\d{1,2}(?:\.5)?)\s*码", re.I)
PHYSICAL = re.compile(r"实收|实物|收到|收货|到手|手上|手头|拿到|看着|看起来|照片")
ORDERED = re.compile(r"订单|成交|下单|原订|买的时候|原来选|当时选")
SPEC_CONTRAST = re.compile(r"退|换|变色|褪色|掉色|染色|色牢度|色差|有几个|有几种|还有哪些|其他颜色|别的颜色|可选颜色|"
                           r"面料|外层|里层|内衬|袖口|纽扣|扣子|拉链|边框|包装|饰面|尺码表|量|尺寸|偏[大小]|适合|穿得|够穿")
SPEC_QUESTION = re.compile(r"查|告诉|核对|确认|选|哪|什么|啥|多少|几号|是不是|对不对|[?？]|[吗呢呀啊]$")
BACKGROUND_BRAND = re.compile(r"(?:品牌|牌子).{0,16}(?:创立|成立|创办|创建|创始|起家|发家|起源|历史|背景|故事|来历|由来)|"
                              r"(?:谁|何时|哪年|哪一年|怎么).{0,6}(?:创立|创办|创建|成立).{0,8}(?:品牌|牌子)")
BACKGROUND_DESIGN = re.compile(r"设计(?:.{0,9})(?:背景|故事|起源|初衷|灵感|来历)|(?:设计师|主创)(?:是谁|叫什么)|"
                               r"谁设计的|(?:这个|这款|这件|商品|产品).{0,7}(?:怎么|如何)(?:设计|开发)出来")
BACKGROUND_GENERAL = re.compile(r"(?:商品|产品|这款|这件|这个|款式|系列).{0,8}(?:背景资料|背景信息|背景介绍|来历)|"
                                r"(?:查|问|了解|看)(?:一下)?(?:它|这款|这件|这个)?(?:的)?背景(?:资料|信息|介绍)?$")
BILL = re.compile(r"[账帐]单|[账帐]目|账款明细|付款明细|支付明细|付款记录|支付记录|实付(?:金额|总额|明细)|"
                  r"(?:一共|总共|总计|合计|当时|实际|原来).{0,7}(?:付了|付过|花了|支付了).{0,3}(?:多[少钱]|几[元块])")
PAYMENT_REFERENCE = re.compile(r"(?:支付|付款|银行|交易|扣款|转[账帐]|信用卡|储蓄卡|银行卡|支付宝|微信).{0,9}"
                               r"(?:流水|交易号|交易编号|参考号|凭证号|回单号|扣款凭证|支付凭证)")
EXTERNAL_LEDGER = re.compile(r"银行|信用卡|储蓄卡|银行卡|支付宝|微信|花呗|原支付平台|支付渠道")
REFUND = re.compile(r"退款|退费|退货款|已退|退(?:回来|回|还|给我)(?:的)?(?:钱|款|到)|返款|赔付|抵扣退款|净实付")
MULTI_ASK = re.compile(r"(?:另外|顺便|同时|并且|再帮我|还(?:想|要))(?=\s*(?:请|查|问|看|核对|知道|了解|确认))")
NEGATED_ASK = re.compile(r"不(?:想|用|要|必|问)|别(?:查|看|问|管)|先不")
LINE_BILL = re.compile(r"这一行|这行|本行|商品行|(?:这|那|该)(?:件|款|个|盒|瓶|套|条|只)(?:商品)?(?:的)?(?:实付|账单|付了|花了)|\bL\d+\b", re.I)
QUALIFIED_SUBJECT = re.compile(r"(?:买的|下单的|收到的|所选的?|当前(?:选中)?的?|这行|(?:这|那)(?:一)?(?:件|款|双|盒|条|个))"
                               r"(?:这|那)?(?:一)?(?:件|款|双|盒|条|个)?([^，,。?!？！的]{1,24}?)"
                               r"(?=原来|原先|当时|当初|看着|看起来|下单时|选的|是|有|什么|多少|能|的|颜色|尺码|[，,。?!？！]|$)")
NAMED_SPEC_QUESTION = re.compile(r"^(?:(?:可以|能不能|能否|麻烦|请|想|帮我|帮忙|我|给我|一下|核对|确认|问|看|查)\s*)*"
                                 r"(?P<subject>[^，,。?!？！的]{2,20}?)"
                                 r"(?=的(?:颜色|尺码|色号)|是(?:什么|啥|哪(?:种|款|一?个|一码))|选的是(?:啥|什么|哪))")
GENERIC_SUBJECT = re.compile(r"^(?:我|刚|之前|本来|已经|原来|曾经|当时|是|的|下单(?:时)?|拍|购买|收到|收|买|想|问|查|看|选)+$")

WEIGHT_UNIT = r"(?:公斤|千克|公克|斤|两|克|磅)"
MASS_UNIT_REQUEST = re.compile(rf"(?:几|多少){WEIGHT_UNIT}(?!拉)")
PROPERTY_REQUEST = re.compile(rf"什么|啥|多少|多[重长宽高厚深]|几{WEIGHT_UNIT}|哪|查|核对|看一下|[？?]|[吗呢呀啊]$")
PROPERTY_SERVICE = re.compile(r"退货|换货|退款|发票|付款|赔偿|补发|售后|能否.{0,6}签收|查.{0,4}物流")
PROPERTY_TYPES = (
    ("承重上限", rf"承重|载重|最大负荷|能承受多重|能撑.{{0,3}}几{WEIGHT_UNIT}|最多能压.{{0,3}}多重|"
     rf"(?:能|可|可以|最多)(?:承受?|支撑|撑|负担|载).{{0,5}}(?:多重|(?:多少|几){WEIGHT_UNIT})"),
    ("含包装重量", r"毛重|(?:算上|加上|连同|含|带着|带上).{0,4}(?:外?包装|外箱)|(?:包裹|寄出|快递|发货|打包|外包装|包装总)(?:的|有)?(?:重量|多重)"),
    ("净重", r"净重|去掉.{0,5}(?:包装|外箱)|不含(?:外?包装|外箱)"),
    ("商品自重", rf"自重|(?:本身|本体|空着|空(?:盒|瓶|杯|桶|箱)).{{0,6}}(?:重|几{WEIGHT_UNIT})"),
    ("重量", r"重量|多重|够重|上秤"),
    ("内部宽度", r"内宽|(?:里面|内部|内侧).{0,6}(?:多宽|宽度)"),
    ("宽度", r"多宽|宽度|[总外净]宽|横向(?:跨度|.{0,5}(?:几|多少)(?:毫米|厘米|公分))"),
    ("内部深度", r"内深|(?:里面|内部|内侧).{0,6}(?:多深|深度)"),
    ("深度", r"多深|深度|[总外净]深"),
    ("长度", r"多长|长度|[总内外净]长"),
    ("高度", r"多高|高度|[总内外净]高"),
    ("厚度", r"多厚|厚度|[总内外净]厚"),
    ("孔径", r"孔径|网眼大小|网孔.{0,4}多大"),
    ("直径", r"直径|(?:口|内|外)径"),
    ("尺寸", r"尺寸"),
    ("配料", r"配料表|配料|食品原料"),
    ("过敏原", r"过敏原|过敏物质|过敏提示"),
    ("材质", r"材质|用材|面料|用什么(?:做|制)的|用啥(?:做|制)的|什么材料"),
    ("容量", r"容量|容积|能装多少|多少(?:毫升|升)"),
    ("净含量", r"净含量"),
    ("产地", r"产地|哪(?:国|里|儿)(?:生产|制造|产)的"),
    ("生产日期", r"生产日期|哪(?:天|日)生产的"),
    ("保质期", r"保质期|能放多久|(?:哪天|何时|什么时候)过期"),
    ("防水等级", r"防水等级|防水级别|IP(?:X)?\s*\d{1,2}"),
    ("保修期限", r"保修(?:期|多久|多长时间|多少[年月])|质保(?:期|多久|多少[年月])"),
)


def requested_property(question, *, infer_weight_from_unit=True):
    """Recognize a requested specification without inferring its value or availability."""
    text = question.strip().rstrip("。！!")
    if not text or PROPERTY_SERVICE.search(text) or MULTI_ASK.search(text) or NEGATED_ASK.search(text):
        return None
    matches = [name for name, pattern in PROPERTY_TYPES if re.search(pattern, text, re.I)]
    if "配料" in matches and MASS_UNIT_REQUEST.search(text):
        matches.remove("配料")
    if infer_weight_from_unit and not matches and MASS_UNIT_REQUEST.search(text):
        matches.append("重量")
    if not matches:
        return None
    if not PROPERTY_REQUEST.search(text) and len(text) > 12:
        return None
    narrower = {
        "重量": {"承重上限", "含包装重量", "商品自重", "净重"},
        "宽度": {"内部宽度"}, "深度": {"内部深度"}, "直径": {"孔径"},
        "尺寸": {"内部宽度", "宽度", "内部深度", "深度", "长度", "高度", "厚度", "孔径", "直径"},
    }
    matches = [name for name in matches if not narrower.get(name, set()).intersection(matches)]
    if len(matches) == 1:
        return matches[0]
    return None


def missing_property_message(question, name, source="成交资料"):
    prop = requested_property(question)
    if not prop:
        return None
    where = {
        "含包装重量": "可在对应包裹的寄件记录中核对，或称量完整包裹。",
        "净重": "可核对包装上的净重标示。",
        "重量": "可查看商品标签或说明书，也可以称量实物。",
        "商品自重": "可查看商品说明书，或在去除包装后称量实物。",
        "承重上限": "请核对说明书或向商家确认标示的承重上限。",
        "保质期": "可查看包装上的生产日期、保质期或到期日期。",
        "生产日期": "可核对实物包装上的生产日期和批号。",
        "产地": "可查看包装或标签上的产地标示。",
        "保修期限": "可在商品说明书或商家保修凭证中核对。",
    }.get(prop, "可对照该规格的说明书、商品标签，或请商家核对。")
    return f"「{name}」的{source}里未查到可确认的{prop}信息。{where}"


def requested_topics(question):
    """Return independently asked topics without treating supporting words as evidence."""
    text = question.strip(" 。?!？！")
    if not text or MULTI_ASK.search(text) or NEGATED_ASK.search(text):
        return ()
    if not REFUND.search(text):
        if PAYMENT_REFERENCE.search(text) or (BILL.search(text) and EXTERNAL_LEDGER.search(text)):
            return ("支付流水",)
        if BILL.search(text) and not re.search(r"发票|开票|保修|配色|颜色|尺码|包装|订阅|会员|电费|话费|分期|还款", text):
            return ("商品行账单" if LINE_BILL.search(text) else "订单账单",)
    if BACKGROUND_BRAND.search(text):
        return ("品牌创立资料",)
    if BACKGROUND_DESIGN.search(text):
        return ("产品设计背景",)
    if BACKGROUND_GENERAL.search(text):
        return ("商品背景",)
    if SPEC_CONTRAST.search(text):
        return ()
    if not SPEC_QUESTION.search(text):
        return infer_topic(text)
    colour = COLOUR.search(text)
    size = SIZE.search(text)
    if colour and PHYSICAL.search(text) and (not ORDERED.search(text) or re.search(r"实物颜色|实收颜色", text)):
        return ("实收颜色",)
    return tuple(field for field, hit in (("颜色", colour), ("尺码", size)) if hit) or infer_topic(text)


def background_message(topic, name, scope):
    if topic == "品牌创立资料":
        return f"{scope}未列明{name}所属品牌的创立时间、创办人或创立经过。可以先从商品标签或详情页确认品牌名称，再查品牌官方介绍。"
    if topic == "产品设计背景":
        return f"{scope}未列明{name}的设计初衷、灵感或设计者。可以在随附说明书或品牌官方商品页查看设计和版权署名。"
    return f"想查{name}的品牌来历、设计背景，还是商品用途？"


def specification_subjects(question, hints, topics):
    if not set(topics).intersection({"颜色", "实收颜色", "尺码"}):
        return hints, set()
    # “这件雨衣整体是什么色” still refers to the raincoat. Preserve compound
    # product names such as “整体衣柜” by requiring a following attribute predicate.
    locator = re.sub(r"(?:整体上?|总体上?|本身)(?=的?(?:色调|配色|颜色|色泽|尺码|偏[深浅]|是|什么|啥))", "", question)
    matches = QUALIFIED_SUBJECT.findall(locator)
    if not matches and (named := NAMED_SPEC_QUESTION.search(locator)):
        matches = [named["subject"]]
    subjects = {item for item in matches if not GENERIC_SUBJECT.fullmatch(item) and not re.match(
        r"品牌|产品|商品|东西|选的|时候|是啥|什么|哪个|哪一|^(?:现在|当前|我)?(?:这|那)(?:一)?(?:行|件|款|个|双|盒|条)?$|"
        r"^(?:啥|色|码|啥色|啥码|滴|呀|啊|呢)$", item)}
    hints = {hint for hint in hints if not GENERIC_SUBJECT.fullmatch(hint)}
    if subjects:
        hints = {hint for hint in hints if not any(subject in hint for subject in subjects)} | subjects
    elif topics == ("尺码",) and re.search(r"(?:买的时候|下单时|当时|原来).{0,5}(?:选|挑)", question):
        # A proposed size after the buying predicate is the fact to check.
        hints = {hint for hint in hints if not re.match(r"(?:[我选择的]|是不是|时候|当时|下单|[smlx0-9])+\s*码(?:吗)?$", hint, re.I)
                 and not re.match(r"(?:的)?时候(?:是|选)", hint)}
    return hints, subjects


def known_field(fields, topic, question):
    labels = {"颜色": ("颜色", "配色", "色号", "花色", "标示颜色", "商品颜色"),
              "尺码": ("尺码", "成衣尺码", "标示尺码", "服装尺码", "鞋码"),
              "品牌创立资料": ("品牌创立资料", "品牌历史", "品牌故事"),
              "产品设计背景": ("产品设计背景", "设计背景", "设计故事")}
    if topic == "品牌创立资料":
        if re.search(r"哪(?:一)?年|几几年|哪天|什么时候|何时|什么时间|创立时间|成立日期", question):
            labels[topic] = ("品牌创立时间", "品牌创立年份", "品牌成立日期")
        elif re.search(r"谁|创始人|创办人|创立者", question):
            labels[topic] = ("品牌创办人", "品牌创始人", "品牌创立者")
    if topic == "产品设计背景":
        if re.search(r"谁|设计师|主创", question):
            labels[topic] = ("设计师", "主创")
        elif re.search(r"灵感|初衷", question):
            labels[topic] = ("设计灵感", "设计初衷")
    return next((key for key in labels.get(topic, (topic,)) if key in fields), None)


def purchase_topic_reply(catalog, order, line, topics, question):
    product = catalog.get_product(line["product_id"])
    name = product["name"]
    purchase = line.get("purchase") or {}
    fields = purchase.get("fields") or {}
    subject = f"这笔订单里的{name}"
    def answer(field, text, *, source=None, method="direct", next_questions=()):
        result = dict(field=field, method=method, text=text)
        if source:
            result["evidence"] = source
        if next_questions:
            result["next_questions"] = list(next_questions)
        return result

    topic = topics[0]
    if topic == "支付流水":
        return answer(topic, f"订单 {order['id']} 没有外部支付流水号或银行扣款回执。请在原支付平台或银行账单中，按付款日期和金额核对。商城可帮你查这笔订单的模拟实付。",
                      method="clarify", next_questions=("查这笔订单的账单明细",))
    if topic in ("订单账单", "商品行账单"):
        scope = "整笔订单" if topic == "订单账单" else f"商品行 {line['line_id']}"
        intro = f"订单 {order['id']} 的{scope}"
        if not order["paid"]:
            text = f"{intro}暂无模拟付款记录。"
        elif topic == "商品行账单":
            unit = purchase.get("unit", "件")
            text = (f"{intro}为{name}，{line['quantity']}{unit}，每{unit}实付 ¥{line['paid_unit_cents'] / 100:.2f}，"
                    f"本行合计 ¥{line['quantity'] * line['paid_unit_cents'] / 100:.2f}（模拟记录）。")
        else:
            text = f"订单 {order['id']} 的整单记录实付 ¥{order['paid_cents'] / 100:.2f}（模拟）。"
            if re.search(r"明细|分项|每[件条行]", question):
                amounts = [f"{row['line_id']} {catalog.get_product(row['product_id'])['name']} × {row['quantity']}，"
                           f"¥{row['quantity'] * row['paid_unit_cents'] / 100:.2f}" for row in order["lines"]]
                text += " 各商品行共付金额分别是 " + "、".join(amounts) + "。"
        return answer(topic, text, source="示例订单实付记录",
                      next_questions=("查这件商品的退款金额", "查原支付的流水编号"))
    if topic == "实收颜色":
        return answer(topic, f"我查到的是{subject}的成交规格，无法从订单记录确认你收到的实物颜色。请对照实物吊牌、包装色号或自然光下的照片。发现与订单选项不符时，可以在本商品行登记规格不符。",
                      method="clarify", next_questions=("查我下单时选的颜色",))
    if len(topics) > 1:
        replies = [purchase_topic_reply(catalog, order, line, (field,), question) for field in topics]
        sources = dict.fromkeys(reply["evidence"] for reply in replies if reply.get("evidence"))
        return answer("颜色与尺码", " ".join(reply["text"] for reply in replies),
                      source=" · ".join(sources),
                      method="direct" if all(reply["method"] == "direct" for reply in replies) else "clarify")
    match = known_field(fields, topic, question)
    if match and fields[match].get("value") not in (None, ""):
        source = (purchase.get("catalogue_reference") or {}).get("source") or "成交规格"
        return answer(topic, f"{subject}的{match}是 {fields[match]['value']}。", source=source)
    if topic == "尺码":
        label = SIZE_LABEL.fullmatch(purchase.get("edition") or "")
        if label:
            return answer(topic, f"{subject}下单时选的是 {label[0]}。", source="当前订单成交版本")
        return answer(topic, f"{subject}的成交资料未列明尺码。可以查订单的规格选项，或对照实物吊牌上的尺码标记。",
                      method="clarify")
    if topic == "颜色":
        has_size = SIZE_LABEL.fullmatch(purchase.get("edition") or "") or known_field(fields, "尺码", question)
        return answer(topic, f"{subject}的成交资料未列明颜色。想核对下单时选的色号，可以查原订单确认页或下单截图；核对实物可以看商品吊牌或包装标签。",
                      method="clarify", next_questions=("查我下单时选的尺码",) if has_size else ("这个可以干什么",))
    return answer(topic, background_message(topic, name, "成交资料"), method="clarify",
                  next_questions=("想了解这个品牌是怎么创立的", "这款的设计背景是什么", "这个可以干什么")
                  if topic == "商品背景" else ("这个可以干什么",))
