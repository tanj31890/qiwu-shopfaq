"""Distinguish a changed physical item from the documented production specification."""
import re

from catalogue_reading import catalogue_reading, reading_remainder
from purchase_intent import ALTERED_SETUP, CATALOGUE_RATING, has_instance_change
from spec_intent import requests_changed_instance


ORIGINAL = re.compile(r'(?:原版|原厂|出厂|官方|厂家)(?:的)?(?:记录|资料|规格|标示|标注|标的|参数|标称|公布|登记)|'
                      r'(?:查|问|看|按|核对)(?:一下)?(?:原版|原厂|出厂|官方|厂家)')
COMPLETED = re.compile(
    r"(?:改装|改造|改动|加工|更换|替换|换|改|加装|拆除|修理|维修|拆|修)(?:过|了|成|掉|上)|"
    r"(?:已(?:经)?|刚刚?|自行|自己|重新|亲自)(?:给它|把它|把|将)?[^，,。；;？！?!]{0,12}"
    r"(?:改装|改造|改动|更换|替换|加装)|"
    r"(?:被|用)[^，,。；;？！?!]{0,14}(?:替换|更换|换掉)|(?:改装|改造|改动|替换|更换)后")
CLAUSES = re.compile(r"[,，。；;？！?!\n]|但是|不过|但(?!(?:愿|凡))")
NONPHYSICAL = re.compile(r"(?:换|改)(?:了|成|掉)?(?:个|一下|另外)?(?:问题|话题|问法|说法|型号查|型号问)|"
                         r"(?:拆|打开|拆开|更换|换)(?:了|过)?(?:外|快递|密封|真空)?(?:包装|纸盒|封膜)")
INACTIVE = re.compile(r"如果|假如|假设|打算|计划|听说|能否|是否|要不要|可不可以|(?:能|可以)不能|"
                      r"维修示例")
OTHER_PERSON = re.compile(r"别人|同事|朋友|网友")
BUYER_RECIPIENT = re.compile(r"(?:帮|替|为)我|给我(?:这|那|把|装|换|改|修|拆)|(?:把|将)我(?:的|这|手上|手里)")
OTHER_UNIT = re.compile(r"(?:另(?:外)?一|其他|第二)(?:台|件|辆|套|把|支)(?:同款|同型号)?")
AFTERMARKET = r"(?:第三方|副厂|非原(?:配|装|厂)|后配|非标)"
INSTALLED = re.compile(rf"(?:装(?:上|着|了|进|的(?:是)?|有)|安装(?:的(?:是)?|了)|用(?:着|的是|上)|"
                       rf"配(?:的(?:是)?|着|有)|换成|接上)(?:了)?[^，,。;；!?！？]{{0,6}}{AFTERMARKET}|"
                       rf"{AFTERMARKET}[^，,。;；!?！？]{{0,12}}(?:已装上|装在|已接入)|"
                       rf"(?:到手|收货|交付|发货|交货)[^，,。;；!?！？]{{0,8}}(?:就是|已是|是){AFTERMARKET}")
DENIAL = re.compile(r"(?:没有|并未|还没|未曾|没|未|无需|不曾|并非|不是)(?:再|做过|做|对它|给它|被|曾经)?"
                    r"(?:任何)?(?:改装|改造|改动|重配|加装|拆|维修|更换|替换|换|锯|剪|截|切|修|去掉|拿掉|取下|卸下)")
FACT_TARGET = re.compile(
    r"(?:实物|实测|实际|改后|换后|改装后|改造后|更换后|替换后)|"
    r"(?:现在|目前|如今|当前)(?!只|仅|想|要查|要问|请|查|问|看|核对|确认|读)|"
    r"(?:这|那)(?:根|个|台|块|件)(?:新|改装|改造|替换|更换)|"
    r"(?:换|更换|替换|换上|装上|改装|改造)(?:去|来|了|过)?的")
OWN_INSTANCE = re.compile(r"(?:我(?:的|手里|手上|手头|手边|收到|买到|拿到)?(?:的)?[这那][台根件把支套辆块]|"
                          r"(?:我|交付时|到货时)(?:在用|用|收到|拿到|买到)的|"
                          r"[这那](?:根|台|辆|支)|[这那](?:件|套)(?:改装|改造|新装|后配|第三方)|"
                          r"(?:这(?:套|种)|当前)(?:装置|配置|装法|安装方式))")
POSSESSOR = re.compile(r"我的|手(?:里|头|上)的|交付给我的")
ORIGINAL_ITEM = re.compile(r"(?<!非)(?<!不是)(?:原配|原装|出厂时|改装前|更换前|改动前)|"
                           r"(?:原厂|出厂)(?:的)?(?:标称|额定|标准|默认)")
SYSTEM_RESULT = re.compile(r"范围|行程|离地|承重|负载|载荷|同装|整体|整机")
DOCUMENT_VALUE = re.compile(r"原配|原装|出厂时|改装前|更换前|改动前|原厂(?:的)?原|标称|额定|(?:装配图|图上|原厂图|图示).{0,9}(?:几|多少)|"
                            r"(?:表|文档|资料|手册|记录|说明书)(?:中|里|上)(?:的|写|列|标|记|登|给)")
COMPLETED_PREFIX = re.compile(r"(?:已(?:经)?|刚刚?|当时|先前|曾经|亲手|亲自)(?:就|先|直接|自行|给它)?\s*$")
ATTACHMENT = re.compile(r"(?:加|装|接|贴|粘|焊|嵌|垫|绑|固定)(?:上|进|入)?(?:了|过)")
CUSTOM_PART = re.compile(rf"^[^，,。；;?!！？]{{0,8}}(?:{AFTERMARKET}|自制|另配|自己做的|自己做了个)")
FITTED_UNIT = re.compile(r"^[^，,。；;?!！？]{1,18}的(?:[这那][件台个支把根套辆块]|实物|机器|成品)")
NONPHYSICAL_ADDITION = re.compile(r"购物车|清单|列表|收藏|文档|备注|优惠券|积分|运费|价钱|价格")
NEGATED_ATTACHMENT = re.compile(r"(?:没(?:有)?|未曾|并未|不曾|不会|不要|不想)[^，,。；;?!！？]{0,9}$")


def other_instance(text):
    """A third-party actor can modify the buyer's item; a third-party owner cannot."""
    if OTHER_PERSON.search(text) and not BUYER_RECIPIENT.search(text):
        return True
    other = OTHER_UNIT.search(text)
    return bool(other and not re.search(r"(?:我(?:的)?|(?:换|改|只)(?:问|查))$", text[:other.start()]))


def fitted_addition(text):
    # An additive verb also describes quantities, lists and standard contents.
    # It establishes an altered item when its completed object is a nonstandard
    # fitting or the buyer uses the fitted configuration to identify the item.
    if NONPHYSICAL_ADDITION.search(text):
        return False
    for action in ATTACHMENT.finditer(text):
        obj = text[action.end():]
        if (CUSTOM_PART.match(obj) or FITTED_UNIT.match(obj)) and not NEGATED_ATTACHMENT.search(text[:action.start()]):
            return True
    return False


def change_event(text):
    """Return an asserted alteration, its explicit denial, or no observation."""
    if (NONPHYSICAL.search(text) or INACTIVE.search(text) or other_instance(text)
            or re.search(r"(?:过|了|过了)(?:吗|么|没有)$", text)):
        return 0
    if DENIAL.search(text):
        return -1
    if (COMPLETED.search(text) or fitted_addition(text)
            or INSTALLED.search(text) and not re.search(r"不(?:是|曾)|没(?:有)?|并未", text)):
        return 1
    if not has_instance_change(text):
        return 0
    # Preserve an asserted action. Otherwise remove only the source-defined
    # measurement basis, leaving any independent physical alteration in place.
    if any(COMPLETED_PREFIX.search(text[:hit.start()]) for hit in ALTERED_SETUP.finditer(text)):
        return 1
    remainder = reading_remainder(text, catalogue_reading(text))
    return int(has_instance_change(remainder))


def trailing_observation(text):
    """A final declarative correction can qualify the preceding, already complete ask."""
    prefix, mark, tail = text.rpartition("?")
    if not mark or not tail.strip(" 。；;！!"):
        return None
    clauses = CLAUSES.split(tail)
    if any(change_event(clause) > 0 or other_instance(clause) and (COMPLETED.search(clause) or INSTALLED.search(clause))
           for clause in clauses) and not any(
            re.search(r"请(?:问|查)|(?:再|另|还)(?:问|查)|多少|怎样|什么|怎么|能否", clause) for clause in clauses):
        return prefix + mark
    return None


def document_target(ask, source_selected, subjects=()):
    # An instruction choosing a source cannot change a question about a physical observation.
    if requests_changed_instance(ask) or FACT_TARGET.search(ask):
        return False
    if (OWN_INSTANCE.search(ask) or fitted_addition(ask)
            or any(ask.startswith(subjects, hit.end()) for hit in POSSESSOR.finditer(ask))):
        return bool(ORIGINAL_ITEM.search(ask))
    return bool(DOCUMENT_VALUE.search(ask) or ORIGINAL.search(ask) or CATALOGUE_RATING.search(ask) or source_selected)
