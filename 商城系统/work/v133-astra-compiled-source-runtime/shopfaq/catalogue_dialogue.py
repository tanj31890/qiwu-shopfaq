"""Locate catalogue speech acts before selecting facts from a source."""

import re

from catalogue_record import hide_source_locations, source_locations
from inquiry_parts import private_order_topic, turn_spans


REPORT = re.compile(
    r"^(?:(?:我|我们)(?:先前|之前|以前|曾经|以前曾|早先)|之前|原来|先前|过去|早先|方才|刚才)"
    r".{0,36}(?:资料|册|表|贴纸|标签|包装|外箱|网页|报告|记录|铭牌)"
    r".{0,22}(?:看过|找到|找过|查过|核对过|看到|说|提到|有|写着|列着|标着|显示|读到|写过)|"
    r"^(?:我|我们)(?:已经|早就|已经都)?(?:知道|记下|记住|看过|核对过|听说过|了解过).{1,40}|"
    r"^(?:店员|客服|朋友|同事|卖家)(?:之前|刚才)?(?:提过|说过|转述|提到|讲过).{1,40}|"
    r"^(?:订单|这单|这笔单)(?:我)?(?:已经|早已|已)(?:付完|付款|结账|结清|支付)(?:了)?[，,。；;]?$"
)
REPORT_RESULT = re.compile(r"^(?:没(?:能)?找到|没看到|没有查到|读不出来?|没看清|没查着)[，,。；;\s]*$")
IDENTITY_LABEL = re.compile(r"型号|款号|序列号|货号|编号|条码")
TOPIC_TRANSITION = re.compile(
    r"([。；;！？!?])\s*(?:另一件事|另外一件事|换个问题|换个话题|下面一个问题)\s*[,，:：]\s*"
)
SPLIT = re.compile(r"(?:[?？。；;!！\r\n]+[\s,，]*)|(?:[，,、]\s*(?:以及|还有|再(?:问|查|看|确认)|另(?:问|查|看)|接着)?\s*)|(?:以及|并且|还有|再问|另外问|和)")
SENTENCE_END = re.compile(r"[?？。；;!！\r\n]")
NEXT_ASK = re.compile(r"以及|还有|再(?:问|查|看|确认)|另(?:问|查|看)|接着|并且|和")
COMPARISON = re.compile(r"比较|对比|相较|同样条件下谁|哪个.{0,7}(?:更|较)|哪(?:款|台|个).{0,4}(?:更|较)|差多少|差几")
NONASSERTED = re.compile(r"假如|假设|例如|举例|比方说|只是举例|没核对|不确定|可能是|应该是|看着像|参考图|同事的|朋友的|不是|不要查|别查")
OPENING_COMMAND = re.compile(r"^(?:麻烦|请|我|想|要|这次|这回|先|再|分别|一下|帮我|给我|想要|我想){0,8}(?:问|查|核对|看|确认|记录|了解)")


def drop_topic_transition(text):
    return TOPIC_TRANSITION.sub(r"\1", text)


def without_background(text, mentions):
    """Hide reported document facts when a later active request supplies the scope."""
    spans = list(turn_spans(text))
    if not any(span.kind == "request" for span in spans):
        return text
    last_request = max(span.start for span in spans if span.kind == "request")
    pieces = []
    stop = 0
    previous_report = False
    for span in spans:
        part = text[span.start:span.end].strip()
        reported = (span.start < last_request and span.kind == "premise" and not IDENTITY_LABEL.search(part)
                    and (REPORT.search(part) or previous_report and REPORT_RESULT.fullmatch(part)) and not mentions(part))
        if reported:
            pieces.append(text[stop:span.start])
            stop = span.end
        previous_report = bool(reported)
    pieces.append(text[stop:])
    return "".join(pieces)


def named_requests(text, mentions, asks, has_extension):
    """Split independent requests whose different SKU owners are explicit."""
    if COMPARISON.search(text) or NONASSERTED.search(text) or private_order_topic(text):
        return ()
    owners = mentions(text)
    if not 2 <= len(owners) <= 5 or any(len(keys) != 1 or has_extension(text, start, end)
                                       for start, end, keys in owners):
        return ()
    if len({next(iter(keys)) for _, _, keys in owners}) != len(owners):
        return ()
    requests = []
    start = 0
    explicit_list = OPENING_COMMAND.search(text)
    structure = hide_source_locations(text, source_locations(text))
    for left, right in zip(owners, owners[1:]):
        # A new source in front of the next SKU belongs after its preceding
        # question mark or coordination marker, even if followed by a comma.
        choices = sorted(SPLIT.finditer(structure, left[1], right[0]),
                         key=lambda item: (bool(SENTENCE_END.search(item[0])), bool(NEXT_ASK.search(item[0])), item.start()),
                         reverse=True)
        for boundary in choices:
            fragment = text[start:boundary.start()].strip(" ，,、")
            key, = left[2]
            if asks(fragment, key, bool(explicit_list)):
                requests.append(fragment)
                start = boundary.end()
                break
        else:
            return ()
    final = text[start:].strip(" ，,、")
    key, = owners[-1][2]
    if not asks(final, key, bool(explicit_list)):
        return ()
    return (*requests, final)
