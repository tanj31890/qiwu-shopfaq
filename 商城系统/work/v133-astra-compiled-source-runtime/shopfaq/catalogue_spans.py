"""Plan product questions from the buyer's own text, before looking for evidence."""
from dataclasses import dataclass, replace
import re

from catalogue_counts import COUNT_ASK, count_operands_connected, count_premise
from catalogue_instance import ORIGINAL, change_event, other_instance
from catalogue_reading import CatalogueConstraints
from catalogue_record import ALL_ASKS, hide_source_locations, source_locations
from inquiry_parts import (MODEL_DOCUMENT, MODEL_GUESS, UNKNOWN_MODEL_IDENTITY, STRONG_QUESTION,
                           private_order_topic)
from spec_intent import requests_changed_instance


# Boundaries are structural. A catalogue label helps disambiguate a conjunction
# inside a field, but a slot in a checklist is allowed to have no matching card.
STOP = re.compile(r'["“”「」『』《》‘’]|或者|还是选|二选一|也许|要么|撤回|划掉|作废|不(?:想|用|要|必)(?:再)?[问查答]|'
                  r'别(?:再)?[问查答]|先不[问查]|不确定|假设|假如|如果|要是|比较|对比|示例|举例|参考图|朋友的|同事的')
OPENING = re.compile(r'(?:还有|另(?:外|问)|再问|顺便|顺带|顺手|以及|然后|也帮我|也请|第一[项处个]|第二[项处个]|'
                     r'第三[项处个]|先看|再看|请分别|分别|另一(?:项|件(?:事)?|个问题)(?:我)?(?:想|要)?(?:问|查|核对))'
                     r'(?:一下|下|是|查|看看)?\s*')
LIST_END = re.compile(r'(?:[这两三几]+项)?(?:请)?(?:分别|分开|分项)(?:记|说|列|答|写)(?:一下|就行|就好)?$')
JOIN = re.compile(r'以及|还有|和|、')
SEP = re.compile(r'[,，;；。!?！？\r\n]+')
COMMA = re.compile(r'\s*[,，]\s*')
QUESTION_MARK = re.compile(r'[?？]')
REPLACEMENT = re.compile(r'(?:^|[。；;！？!?])\s*(?:我)?(?:改口|改问|更正)'
                         r'[，,:：\s]*(?:我)?(?:只|仅)(?:想|要)?(?:问|查|看|知道|要)[：:\s]*')
SOURCE_STATEMENT = re.compile(r'(?:已(?:经)?(?:知道|确认|看过|记录)|(?:写|印|列|标|记)(?:着|在)|'
                               r'(?:外箱|标签|说明书|网页|资料)(?:上|里)?(?:有|给了|说|显示|写|印|列|标)|'
                               r'\d+(?:\.\d+)?\s*(?:千克|公斤|千瓦|瓦|厘米|毫米|英寸|升|w|cm|mm)(?:左右)?$)')
DIRECT = re.compile(r'呢$|吗$|么$|有多[高宽重长深大厚]|[几多][巴克升寸]|多[高宽重长深大厚]')
CONTEXT_HEAD = re.compile(r'(?:[^，,。;；?!！？:：]{0,24}'
                          r'(?:查|问|核对|确认|补|记录|记|了解|看看|请教|咨询|清单|问题|资料|参数|规格|几项|两项|三项)[^，,。;；?!！？:：]{0,8})[:：]\s*')
DECLARATIVE_CHANGE = re.compile(r'(?:我(?:刚|已经|把)|(?:把|被).{1,22})(?:.{0,25})(?:拆|换|卸|锯|剪|装|改|移|取|拿|切|截|加)|'
                                r'(?:拆|换|卸|锯|剪|装|改|移|取|拿|切|截|加)(?:掉|下|走|过|好|了|短).{0,16}(?:了|过)$')
STATEMENT = re.compile(r'^(?:我(?:的|家|曾|在|没有|已经|刚)|他|她|原来|曾经|装过|装了|没有|没换|没装|已经|听说|记得|据说|放进|用来|买来|被|用过)')
OPENING_PREMISE = re.compile(r'^(?:组[好装]|装好|买(?:了|来|回|[一这那])|(?:开了|打开|拆了)(?:包|盒|箱)|'
                             r'刚(?:收到|拆|买|装)|打算|准备|想用|要(?:给|把)|为了|到手|用来)|怕.{1,9}(?:倒|滑|翻|掉|损坏)$')
CONDITION = re.compile(r'^(?:在.+(?:时|下)|装上|卸下|拆下|取下|加上|拿掉|只算|不算|去掉|算上|放在|当|用于)')
UNSAFE_FRAME = re.compile(r'假定|前提|示意|参照|猜|好像|不像|可能|不是|并非|没核实|没确认|没看清|换成|'
                          r'拆装|拆过|改装|换过|更换|加装|交给|代问|邻居|朋友|同事|别人的|店员|样例|教程')
REFERENCE_OWNER = re.compile(rf"(?:{MODEL_DOCUMENT}|对照图|样机|示意图|展示图|朋友|同事|同学|室友|邻居|网友)")
OWN_TARGET = re.compile(r"我(?:手里|手边|手上|收到|买|自己|这台|这件|这块|的(?:机器|产品|实物|柜子|板子))")
USE_CONDITION = re.compile(r"(?:时|之后|以后|情况下|环境下|条件下|状态下|模式下)$|(?:环境|条件)(?:里|中)|"
                           r"(?:横放|倒置|侧放|倒放|竖放|低温|高温|浸水|潮湿)(?:使用|安装|环境|骑行)|"
                           r"^(?:不能|不可以|无法|没法|不得|只能|只好|必须).{2,}")
PREFIX_PUNCT = re.compile(r'\s*[,，;；。!?！？:：\r\n]+\s*')
MODEL_HEAD = re.compile(r'(?:型号|货号|编号|铭牌|标签|我(?:买|用|查|问|拿|选|带|订|收)|我(?:手里|手上|手边|家|这)|'
                        r'确认|确定|都是|只查|只核|只问|(?:我)?的是|关于|就问|说的是)')
MEASURE_ACTION = re.compile(r"^(?:再|请|帮我|我想)?(?:拿|用|看|以)[^，,。；;！？?!]{1,18}"
                            r"(?:读|测|量|称|核对)[^，,。；;！？?!]{0,15}(?:瓦数|读数|用量|功耗|电流|温度|"
                            r"重量|尺寸|用电量|耗电量|功率|输出|压降|压差)")
MEASUREMENT_SETUP = re.compile(r"^(?:现在|先|只|仅)?(?:单开|单独(?:打开|开启|运行|关掉)|"
                               r"先(?:开启|打开|接上|接入|启动|切到)|开着|断开|接上|接入|拔掉|换上)")
MEASUREMENT_POINT = re.compile(r"^(?:(?:我|我们)(?:要|想)?(?:量|测|读)(?:量|了)?的是|"
                               r"(?:测量点|测量位置|探头位置)(?:是|在))")


@dataclass(frozen=True)
class ProductAsk:
    start: int
    stop: int
    actual: bool
    condition: str
    source_context: str = ""


def product_asks(text, mentions, selected, products, known_field, protected_alias):
    structure = hide_source_locations(text, source_locations(text))
    if (STOP.search(structure) or MODEL_GUESS.search(text) or UNKNOWN_MODEL_IDENTITY.search(text)
            or private_order_topic(text) or not (SEP.search(structure) or JOIN.search(structure))):
        return None
    if mentions:
        ids = set().union(*(ids for _, _, ids in mentions))
        if len(ids) != 1 or len(mentions) != 1:
            return None
        start, end, _ = mentions[0]
        if protected_alias(text, start, end):
            return None
        key, = ids
        head = text[:start].strip()
        if (head and not MODEL_HEAD.search(head)) or UNSAFE_FRAME.search(head):
            return None
        pos = end
        if selected is not None and selected != key:
            return None
    elif selected in products:
        key, pos = selected, 0
    else:
        return None
    separator = PREFIX_PUNCT.match(text, pos)
    if separator:
        pos = separator.end()
    elif text[pos:].startswith("的"):
        pos += 1
    # Drop a command introduction only when it ends at a literal colon.
    introduction = CONTEXT_HEAD.match(text, pos)
    if introduction and not UNSAFE_FRAME.search(introduction[0]):
        pos = introduction.end()
    replacement = list(REPLACEMENT.finditer(text, pos))
    if replacement:
        pos = replacement[-1].end()
    finish = len(text.rstrip("。?!！？ \t\r\n"))
    tail = LIST_END.search(text, pos, finish)
    if tail:
        finish = tail.start()

    def clean(left, right):
        while left < right and text[left].isspace():
            left += 1
        while left < right and (marker := OPENING.match(text, left, right)):
            left = marker.end()
        while right > left and text[right - 1].isspace():
            right -= 1
        return left, right

    def recognizable(fragment):
        surface = hide_source_locations(fragment, source_locations(fragment)).rstrip()
        return known_field(key, fragment) or bool(STRONG_QUESTION.search(surface) or DIRECT.search(surface))

    def explicit_question(fragment, stop):
        separator = SEP.match(structure, stop)
        surface = hide_source_locations(fragment, source_locations(fragment)).rstrip()
        return bool(STRONG_QUESTION.search(surface) or DIRECT.search(surface) or MEASURE_ACTION.match(surface)
                    or requests_changed_instance(fragment) or separator and QUESTION_MARK.search(separator[0]))

    def splits(left, right):
        left, right = clean(left, right)
        if left == right:
            return []
        fragment = text[left:right]
        if known_field(key, fragment, exact=True):
            return [(left, right)]
        for joint in JOIN.finditer(structure, left, right):
            before, after = text[left:joint.start()].strip(), text[joint.end():right].strip()
            if before and after and not count_operands_connected(before, after) and recognizable(before) and recognizable(after):
                return [(left, joint.start()), *splits(joint.end(), right)]
        return [(left, right)]

    spans = []
    for boundary in SEP.finditer(structure, pos, finish):
        spans.extend(splits(pos, boundary.start()))
        pos = boundary.end()
    spans.extend(splits(pos, finish))
    if not (1 if replacement else 2) <= len(spans) <= 9:
        return None
    plan = []
    shared_condition = ""
    shared_actual = False
    anchored = False
    omitted_statement = False
    premise_start = None
    pending_source = ""
    shared_source = ""
    for index, (left, right) in enumerate(spans):
        left, right = clean(left, right)
        fragment = text[left:right]
        if plan and MEASUREMENT_POINT.match(fragment) and COMMA.fullmatch(text[plan[-1].stop:left]):
            plan[-1] = replace(plan[-1], stop=right)
            omitted_statement = True
            continue
        recognized = recognizable(fragment)
        event = change_event(fragment)
        changed = event > 0
        asks_directly = explicit_question(fragment, right)
        constraints = CatalogueConstraints.from_request(fragment)
        if count_premise(fragment):
            if not asks_directly and index + 1 < len(spans):
                next_left, next_right = clean(*spans[index + 1])
                following = text[next_left:next_right]
                if COMMA.fullmatch(text[right:next_left]) and (COUNT_ASK.search(following) or count_premise(following)):
                    premise_start = left if premise_start is None else premise_start
                    omitted_statement = True
                    continue
            if (plan and COMMA.fullmatch(text[plan[-1].stop:left])
                    and COUNT_ASK.search(text[plan[-1].start:plan[-1].stop])):
                plan[-1] = replace(plan[-1], stop=right)
                omitted_statement = True
                continue
        if not asks_directly and index + 1 < len(spans) and MEASUREMENT_SETUP.match(fragment):
            next_left, next_right = clean(*spans[index + 1])
            if COMMA.fullmatch(text[right:next_left]) and MEASURE_ACTION.match(text[next_left:next_right]):
                premise_start = left if premise_start is None else premise_start
                continue
        if constraints.provenance():
            if ALL_ASKS.search(fragment):
                shared_source = fragment
            if not asks_directly and not recognized:
                omitted_statement = True
                if index + 1 < len(spans):
                    pending_source = f"{pending_source}，{fragment}" if pending_source else fragment
                elif plan and shared_source == fragment:
                    plan = [replace(ask, source_context=ask.source_context + "，" + fragment) for ask in plan]
                elif plan:
                    plan[-1] = replace(plan[-1], source_context=plan[-1].source_context + "，" + fragment)
                continue
        if not asks_directly and index + 1 < len(spans) and constraints.present():
            next_left, next_right = clean(*spans[index + 1])
            if COMMA.fullmatch(text[right:next_left]) and explicit_question(text[next_left:next_right], next_right):
                if premise_start is None:
                    premise_start = left
                continue
        if recognized and not asks_directly and index + 1 < len(spans):
            next_left, next_right = clean(*spans[index + 1])
            if (COMMA.fullmatch(text[right:next_left])
                    and CatalogueConstraints.from_request(text[next_left:next_right]).measurement.rollup):
                # A bare specification before an arithmetic question is an
                # input to that question. It is not a separate request.
                premise_start = left if premise_start is None else premise_start
                continue
        if not asks_directly and not changed and (USE_CONDITION.search(fragment) or CONDITION.match(fragment)):
            shared_condition = fragment
            continue
        if event < 0 and not asks_directly:
            omitted_statement = True
            continue
        if (changed or DECLARATIVE_CHANGE.search(fragment) and not other_instance(fragment)) and not asks_directly:
            # Don't discard the alteration when the next line asks about load,
            # dimensions or another nominal quantity.
            shared_actual = True
            omitted_statement = True
            if changed and plan and index == len(spans) - 1 and "?" in text[plan[-1].stop:left]:
                plan[-1] = replace(plan[-1], stop=right)
            continue
        if not asks_directly and (STATEMENT.match(fragment) or CONDITION.match(fragment)) and not changed:
            return None
        if changed and not recognized and not requests_changed_instance(fragment):
            shared_actual = True
            continue
        if not asks_directly and not known_field(key, fragment, exact=True) and SOURCE_STATEMENT.search(fragment):
            # A value or its location can be stated as context. The complete
            # utterance still reaches applicability checks outside field selection.
            omitted_statement = True
            continue
        if not plan and not recognized and not asks_directly and OPENING_PREMISE.search(fragment):
            # Preserve introductory use or purchase context in the whole request.
            return None
        if not tail and not recognized and not asks_directly and index + 1 < len(spans):
            next_left, next_right = clean(*spans[index + 1])
            if COMMA.fullmatch(text[right:next_left]) and explicit_question(text[next_left:next_right], next_right):
                # An unmatched comma phrase can set up a question. Keep it in
                # the same source span. Separate checklist items retain their slots.
                if premise_start is None:
                    premise_start = left
                continue
        if not recognized and (fragment.startswith(("我", "平时", "通常", "平常", "经常", "听说", "据说"))
                               or fragment.endswith(("以后", "之前", "的时候", "环境下", "情况下", "了"))):
            return None
        if not recognized and not re.fullmatch(r'[\w /-]{2,25}', fragment):
            return None
        # A change inside an individual noun phrase applies only to that
        # request. A standalone premise qualifies each following request.
        joined_actual = bool(plan and plan[-1].actual and not tail and
                             JOIN.fullmatch(text[plan[-1].stop:left].strip()))
        actual = bool(changed or shared_actual or joined_actual) and not ORIGINAL.search(fragment)
        anchored |= recognized or asks_directly
        plan.append(ProductAsk(left if premise_start is None else premise_start, right, actual,
                               "" if ORIGINAL.search(fragment) else shared_condition,
                               "，".join(part for part in (shared_source, pending_source) if part)))
        premise_start = None
        pending_source = ""
    minimum = 1 if replacement or omitted_statement else 2
    return (key, plan) if anchored and minimum <= len(plan) <= 8 else None
