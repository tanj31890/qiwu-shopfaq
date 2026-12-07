"""Classify safety-sensitive product dialogue before looking up public facts."""

import re


URGENT_PRODUCT_SAFETY=re.compile(r'误食|误吞|(?:可能|已经|刚)(?:把.{0,12})?吞下|卡在喉咙')
NO_URGENT_EVENT=re.compile(r'(?:并未|没有|未曾|没)(?:把.{0,12})?(?:误食|误吞|吞下|卡在喉咙)')
LABEL_WORDING=re.compile(r'标签|包装|说明书|警示|警告')
EVENT_ASSERTED=re.compile(r'刚|已经|可能|好像|发现|怎么办|急救|救助')
INDIVIDUAL_RISK=re.compile(
    r'(?:过敏|乳糜泻).{0,24}(?:(?:能(?:不能)?|可(?:不)?以|敢(?:不敢)?)(?:吃|喝|用)|保证|安全吗|没事吗)'
    r'|(?:我这件|手上这件).{0,18}(?:真伪|真金|真银|鉴定)'
    r'|(?:已经开封|开封后).{0,24}(?:还能(?:吃|喝)|变质|能不能(?:吃|喝))'
    r'|(?:孩子|宝宝|\d{1,2}岁).{0,20}(?:(?:可(?:不)?以|能(?:不能)?)玩|玩.{0,8}安全吗)'
)


def urgent_context(turns):
    active=False
    for turn in turns:
        for clause in re.split(r'[,，。；;！？!?]',turn):
            if NO_URGENT_EVENT.search(clause):
                active=False
            elif (URGENT_PRODUCT_SAFETY.search(clause)
                  and (not LABEL_WORDING.search(clause) or EVENT_ASSERTED.search(clause))):
                active=True
    return active


def safety_reason(turns):
    if urgent_context(turns):
        return "urgent_product_safety"
    if INDIVIDUAL_RISK.search(turns[-1]):
        return "needs_individual_verification"
    return None
