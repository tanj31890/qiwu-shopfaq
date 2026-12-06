"""Read a shopper's budget and evaluate whole units of the selected SKU at catalogue price."""

import re
from decimal import Decimal
from unicodedata import normalize

from bundle_consult import DIGITS, NUMBER, number
from quote_pack_scope import MEASURE, price_scope


MARKER = re.compile(r"预算|最多(?:只)?(?:能|想|愿意)?花|(?:手头|手里)(?:只有|就|有)|只带(?:了)?|不超过|准备了|正好有|我只有")
AMOUNT = re.compile(rf"(?:人民币\s*|[￥¥]\s*)?(?P<amount>\d+(?:\.\d+)?|[零一二两三四五六七八九十百千]+)"
                    r"\s*(?P<currency>元钱?|块钱?|人民币)")
LEADING = re.compile(r"(?:元钱?|块钱?)(?:的预算|以内|够不够|够买|能买|可以买|买得起)")
PREFIX_AMOUNT = re.compile(r"(?:人民币|RMB|CNY|[￥¥])\s*(\d+(?:\.\d+)?)", re.I)
MAXIMUM = re.compile(r"(?:买|拿|选|订|下单)(?:得起|到|得下|上|够)?(?:最多)?(?:几|多少)|最多(?:买|能|可)?(?:几|多少)")
UNSURE = re.compile(r"大约|大概|左右|上下|差不多|约莫|两三|三四|四五|五六|六七|七八|八九|"
                    rf"[负\-~～至到或/]\s*{NUMBER}\s*(?:元|块|件|份|盒|包|套|袋)|半\s*(?:件|份|盒|袋|包)")
OUTSIDE = re.compile(r"美[元金]|港[元币]|欧元|日元|英镑|[＄$€£]|运费|邮费|包邮|配送费|到手|实付|"
                     r"折扣|折后|优惠|券后|用券|满减|打折|[一二三四五六七八九\d]折|凑单|含税|税后|购物车|两款|两种商品|"
                     r"(?:其他|另一|别的|不同)(?:款|商品|规格|店)|另外.{0,4}(?:买|加)|搭配买")
EXCLUDED = re.compile(r"(?:不含|不算|不计|不考虑|撇开|忽略|排除|先别管|不用管)(?:优惠券|优惠|运费|邮费|配送费)")
BY_WEIGHT = re.compile(r"(?:买|拿|购|下单).{0,5}(?:几|多少|[\d零一二两三四五六七八九十]+)"
                       r"\s*(?:克|千克|公斤|斤|毫升|升|g\b|ml\b)(?!装|一(?:份|袋|瓶|盒))",re.I)
WANTED = re.compile(rf"(?<![\d.负第每])({NUMBER})\s*({MEASURE})(?!装|套|组)")
SELECTED = re.compile(r"(?:我|当前|现在|页面|已|按).{0,7}(?:选|勾选)(?:中|好的?|的)?(?:这些|这几[份件]|数量|份数|件数|商品)")
SAFE_INTEGER = 2**53 - 1
CHANGE_PREFIX = (r"(?:那么|那|如果|假如|要是)?(?:我)?(?:把)?(?:预算|金额|数量)?"
                 r"(?:改成|改到|改为|改买|换成|换到|换为|加到|增加到|提高到|降到|调整到|设为|只有|买|拿|选|要)?\s*")
CHANGE_END = r"(?:的钱)?(?:的话)?(?:呢|够不够|够吗|行吗|可以吗|会差多少|还差多少)?[?？。!！]*"
MONEY_CHANGE = re.compile(CHANGE_PREFIX + r"(?P<money>(?:(?:人民币|RMB|CNY|[￥¥])\s*)?"
                          rf"(?:\d+(?:\.\d+)?|{NUMBER})\s*(?:元钱?|块钱?|人民币)"
                          r"|(?:人民币|RMB|CNY|[￥¥])\s*\d+(?:\.\d+)?)" + CHANGE_END, re.I)
QUANTITY_CHANGE = re.compile(CHANGE_PREFIX + rf"(?P<wanted>{NUMBER}\s*(?:{MEASURE}))" + CHANGE_END)
RESET_MAX = re.compile(rf"(?:那|那么)?(?:按这个预算)?最多(?:能|可以)?(?:买|拿|选)?(?:几|多少)(?:{MEASURE})(?:呢)?[?？。!！]*")
RESERVE = r"(?:预留|留出|留下|留着|留|保留|存下)"
RESERVE_PREFIX = re.compile(RESERVE + r"(?:的钱|的金额|金额)?(?:改成|改为|改到|调到|为|是|了)?\s*$")
RESERVE_AFTER = re.compile(r"^\s*(?:先|想要|想)?(?:预留|留着|留下|留给|留作|留用|留起来)")
NET_PREFIX = re.compile(r"(?:剩下|剩余|还剩|余下|结余|可用|能用|能花)(?:的|预算|金额|有|下|是|为|还有|这笔)*\s*$")
TOTAL_PREFIX = re.compile(r"(?:预算|一共|总共|总额|总数|手里|手头|我有|只有|带了|有|准备了|最多花)(?:的|一共|总共|是|为|有|只有|就|了)*\s*$")
RESERVED_PURPOSE = re.compile(rf"({RESERVE}\s*(?:人民币|[￥¥])?\s*(?:\d+(?:\.\d+)?|{NUMBER})\s*(?:元钱?|块钱?|人民币))"
                              r"(?:专门|用来|用于|去)?(?:买|给)(?:别的|其他|其它)(?:商品|东西|用处|用途)?(?=[，,。；;？！?\s]|$)")
ALLOCATION_UNCERTAIN = re.compile(r"(?:不(?:是|用|必|想|要|再|打算)?|别|无需|取消)(?:再|先|想)?(?:预留|留|存下)|"
                                  r"(?:预留|留出|先留|留|存下)(?:金额|的金额|了)?\s*(?:负|-|至少|大约|约|最多)|"
                                  r"(?:再|另|额外|另外)(?:预留|留出|留|存下)|[负-]\s*\d")
CHANGE_RESERVE = re.compile(r"(?:那么?|如果|要是|我|现在|这次|还是|只|先|想|改成|改为|改|把|钱)*"
                            + RESERVE + r"(?:的钱|的金额|金额)?(?:改成|改为|改到|调整到|调到|为|是)?\s*"
                            + r"(?P<money>(?:人民币|[￥¥])?\s*(?:\d+(?:\.\d+)?|" + NUMBER + r")\s*(?:元钱?|块钱?|人民币))"
                            + CHANGE_END)
CANCEL_RESERVE = re.compile(r"(?:那|那么|如果|这次|我|就)*(?:不再|不用|不|取消)(?:预留|留钱|留)(?:了|钱)?(?:呢|的话呢)?[?？。!！]*")


def purchase_scope_text(question):
    """Set-aside money can have its own purpose without changing the selected SKU."""
    return RESERVED_PURPOSE.sub(r"\1", question)


def amount_cents(value):
    if value[0].isdecimal():
        if len(value.split(".")[0]) > 14 or ("." in value and len(value.split(".")[1]) > 2):
            return None
        cents = int(Decimal(value) * 100)
    else:
        value = chinese_amount(value)
        cents = None if value is None else value * 100
    return cents if cents is not None and 0 <= cents <= SAFE_INTEGER else None


def allocation(text):
    """Resolve each named amount before applying the existing single-SKU purchase logic."""
    if not re.search(RESERVE+r"(?:的钱|的金额|金额)?(?:改成|改为|改到|调到|为|是|了)?\s*(?:[￥¥]|人民币|[\d零一二两三四五六七八九十百千负-])"
                     r"|(?:元钱?|块钱?)\s*(?:先|想要|想)?(?:预留|留着|留下|留给|留作|留用|留起来)", text):
        return None
    unclear = {"message": "请确认总预算和要预留的金额，或直接告诉我预留后还有多少元可买这款商品。"}
    if ALLOCATION_UNCERTAIN.search(text) or UNSURE.search(text):
        return unclear
    amounts = list(AMOUNT.finditer(text))
    amounts.extend(m for m in PREFIX_AMOUNT.finditer(text)
                   if not any(m.start() < a.end() and a.start() < m.end() for a in amounts))
    amounts.sort(key=lambda m: m.start())
    named = {}
    rest = []
    end = 0
    for i, amount in enumerate(amounts):
        before = text[end:amount.start()]
        after = text[amount.end():amounts[i+1].start() if i+1 < len(amounts) else len(text)]
        if RESERVE_PREFIX.search(before) or RESERVE_AFTER.match(after):
            role = "reserved"
        elif NET_PREFIX.search(before) or re.match(r"^(?:可用|能用|可花)", after):
            role = "net"
        elif (TOTAL_PREFIX.search(before) or re.match(r"^(?:的预算|预算|里|中)", after)
              or (i == 0 and not before.strip() and re.match(r"^[,，。;；]", after))):
            role = "total"
        else:
            return unclear
        value = amount_cents(amount[1])
        if role in named or value is None or (re.match(r"[零一二两三四五六七八九十\d半角毛分]", after.lstrip())
                                               and not WANTED.match(after.lstrip())):
            return unclear
        named[role] = value
        rest.append(before)
        end = amount.end()
    if "reserved" not in named or not ({"total", "net"} & named.keys()):
        return unclear
    reserved = named["reserved"]
    total = named.get("total", named.get("net", 0) + reserved)
    net = total - reserved
    if net < 0 or total > SAFE_INTEGER or named.get("net", net) != net:
        return {"message": "请核对金额。可用商品预算应等于总预算减去预留金额，且不能小于零。"}
    return dict(total_budget_cents=total, reserved_cents=reserved, budget_cents=net, rest="".join(rest)+text[end:])


def yuan(cents):
    return f"{cents//100}.{cents%100:02d}元"


def revised_request(question, previous, history, sku):
    """Reconstruct only the two shopper inputs, never an old price or stock value."""
    if (not isinstance(previous, dict) or previous.get("topic") != "budget" or previous.get("sku") != sku
            or not history or previous.get("question") != history[-1]):
        return None
    budget = previous.get("budget_cents")
    wanted = previous.get("requested_quantity")
    if (type(budget) is not int or not 0 <= budget <= SAFE_INTEGER or
            (wanted is not None and (type(wanted) is not int or not 0 < wanted <= SAFE_INTEGER))):
        return None
    text = normalize("NFKC", question).strip()
    total = previous.get("total_budget_cents")
    reserved = previous.get("reserved_cents")
    if total is not None or reserved is not None:
        if (type(total) is not int or type(reserved) is not int or not 0 <= reserved <= total <= SAFE_INTEGER
                or total - reserved != budget):
            return None
    target = f"买{wanted}份够吗" if wanted is not None else "最多能买几份"
    change = CHANGE_RESERVE.fullmatch(text)
    if change or (reserved is not None and CANCEL_RESERVE.fullmatch(text)):
        replacement = change["money"] if change else "0元"
        return {"question": f"总预算{yuan(total if total is not None else budget)}，预留{replacement}，{target}？"}
    budget_phrase = f"总预算{yuan(total)}，预留{yuan(reserved)}" if total is not None else f"预算{yuan(budget)}"
    if total is not None and text.startswith("总预算"):
        revised_total = MONEY_CHANGE.fullmatch(text[1:])
        if revised_total:
            return {"question": f"总预算{revised_total['money']}，预留{yuan(reserved)}，{target}？"}
    money = MONEY_CHANGE.fullmatch(text)
    quantity = QUANTITY_CHANGE.fullmatch(text)
    if money and quantity and not re.search(r"预算|金额|钱|人民币", text):
        # 块 is both an item classifier and a money unit; ask which one the buyer means.
        return {"message": "这里的「块」是预算金额还是商品数量？请写成「预算多少元」或「买几份」。"}
    if money:
        if total is not None:
            return {"message": "您想改总预算，还是改预留的金额？可以说「总预算改为150元」或「改留30元」。"}
        return {"question": f"预算{money['money']}，{target}？"}
    if quantity:
        return {"question": f"{budget_phrase}，买{quantity['wanted']}够吗？"}
    if RESET_MAX.fullmatch(text):
        return {"question": f"{budget_phrase}，{text}"}
    return None


def budget_amount_clause(question):
    has_money = AMOUNT.search(question) or PREFIX_AMOUNT.search(question)
    return bool("预算" in question or LEADING.search(question) or (has_money and
                (MARKER.search(question) or TOTAL_PREFIX.search(question[:has_money.start()]) or
                 re.search(RESERVE + r"|剩下|剩余|可用", question) or quantity_clause(question))))


def intent(question):
    if re.search(r"(?:(?:不用|不想|不要|不|别|无需)(?:管|看|问|算|考虑|核对)|忽略|撇开)预算", question):
        return False
    return budget_amount_clause(question) and quantity_clause(question)


def quantity_clause(text):
    return bool(MAXIMUM.search(text) or re.search(
        r"够不够|够买|够拿|够付|够吗|够么|买得起|付得起|还差多少|能买下|能买得起|"
        r"(?:还剩下?|剩下|还剩|还有)(?:多少钱|多少元|几块钱)|余额(?:还有|有|剩)?多少", text))


def chinese_amount(text):
    parsed = number(text)
    if parsed is not None:
        return parsed
    # Require unambiguous place values, e.g. 两百零五 or 一百二十.
    if not re.fullmatch(r"(?:[一二两三四五六七八九]千)?(?:零?[一二两三四五六七八九]百)?"
                        r"(?:零?[一二两三四五六七八九]十)?(?:零[一二两三四五六七八九]|(?<=十)[一二三四五六七八九])?", text):
        return None
    return sum(DIGITS[digit] * {"千": 1000, "百": 100, "十": 10, "": 1}[place]
               for digit, place in re.findall(r"([一二两三四五六七八九])([千百十]?)", text))


def calculate(offer, question, price_cents, stock, evidence=None, selected_quantity=None):
    text = purchase_scope_text(normalize("NFKC", question).strip())
    if OUTSIDE.search(EXCLUDED.sub("", text)):
        return {"message": "只能按当前规格的商品标价核算整份预算。请给出人民币商品预算，运费、优惠和其他商品需分别核对。"}
    allocated = allocation(text)
    if allocated:
        if "message" in allocated:
            return allocated
        text = f"预算{yuan(allocated['budget_cents'])}，{allocated['rest']}"
    matches = list(AMOUNT.finditer(text))
    if not matches:
        matches = list(PREFIX_AMOUNT.finditer(text))
    if len(matches) != 1 or UNSURE.search(text):
        return {"message": "请给出一个确定的人民币预算，例如「预算100元，最多能买几份？」"}
    amount = matches[0]
    value = amount[1]
    following = text[amount.end():].lstrip()
    if re.match(r"[零一二两三四五六七八九十\d半]", following) and not WANTED.match(following):
        return {"message": "请用一个精确到分的预算金额，例如 100.50 元。"}
    if value[0].isdecimal():
        if "." in value and len(value.split(".")[1]) > 2:
            return {"message": "请将人民币预算精确到分。"}
        budget = int(Decimal(value) * 100)
    else:
        value = chinese_amount(value)
        if value is None:
            return {"message": "请用清楚的元数填写预算。"}
        budget = value * 100
    if budget > SAFE_INTEGER:
        return {"message": "这个金额超出页面可精确展示的范围。"}
    if type(price_cents) is not int or price_cents <= 0:
        return {"message": "当前规格缺少可用于核算预算的正数商品标价。"}

    # A money amount ending in 块 is never a physical quantity (e.g. erasers).
    rest = text[:amount.start()] + text[amount.end():]
    if BY_WEIGHT.search(rest):
        return {"message": "这款按所选规格整份销售。请按购买份数核算，目录没有按所问重量或容量散售的价格。"}
    counts = list(WANTED.finditer(rest))
    if len(counts) > 1:
        return {"message": "请确定想买几份当前规格，或直接询问这笔预算最多能买几份。"}
    match = counts[0] if counts else None
    selected = selected_quantity if SELECTED.search(rest) else None
    if not match and not selected and not MAXIMUM.search(rest):
        return {"message": "想按这笔预算买几份，还是想知道最多能买几份？"}
    unit_query = re.sub(rf"(?:几|多少)\s*({MEASURE})", r"一\1", rest)
    scope = price_scope(offer, unit_query, evidence=evidence or {}, price_cents=price_cents)
    if scope and "message" in scope:
        return {"message": scope["message"]}
    affordable = budget // price_cents
    purchasable = min(affordable, stock)
    answer = dict(budget_cents=budget, affordable_quantity=affordable, purchasable_quantity=purchasable,
                  remaining_cents=budget - purchasable * price_cents)
    if allocated:
        answer.update(total_budget_cents=allocated["total_budget_cents"], reserved_cents=allocated["reserved_cents"])
    if match or selected:
        quantity = number(match[1]) if match else selected
        if quantity is None or quantity <= 0 or quantity * price_cents > SAFE_INTEGER:
            return {"message": "请给出一个能精确核算的正整数购买份数。"}
        subtotal = price_cents * quantity
        answer.update(requested_quantity=quantity, requested_subtotal_cents=subtotal, balance_cents=budget-subtotal)
    return {"budget": answer}
