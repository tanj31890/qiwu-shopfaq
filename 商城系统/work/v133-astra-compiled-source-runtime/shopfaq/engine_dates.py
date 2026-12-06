"""Interpret a date by the event it refers to in a customer question."""
import re
from datetime import date, timedelta


DIGITS = "零一二三四五六七八九"
NUMBER = r"[\d一二两三四五六七八九十零〇]+"
ABSOLUTE = rf"(?:(?P<year>\d{{4}}|[〇零一二三四五六七八九]{{4}})\s*[-/年]\s*)?(?P<month>{NUMBER})\s*(?:[-/]|月\s*)(?P<day>{NUMBER})\s*[日号]?"
WHEN = re.compile(rf"(?<!\d)(?:{ABSOLUTE}|(?P<ago>{NUMBER})\s*天前|(?P<relative>今天|昨天|前天))")


def number(value):
    value = value.replace("〇", "零").replace("两", "二")
    if value.isdecimal():
        return int(value)
    if "十" in value:
        tens, units = value.split("十", 1)
        return (number(tens) if tens else 1) * 10 + (number(units) if units else 0)
    return int("".join(str(DIGITS.index(char)) for char in value))


def read_date(value):
    try:
        year, month, day = value.split("-")
        return date(int(year), int(month), int(day)).isoformat()
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def date_role(before, after, topics, previous):
    if re.match(r"(?:当日|当天|才|已)?(?:签收|收货|收到)", after) or re.search(r"(?:签收|收货)(?:日|于|日期|时间)?(?:是|为|在)?\s*$", before):
        return "signed_on"
    if re.search(r"(?:截至|截止(?:到)?|到了|按|想问|查询|参考日[为是]?|那|在)\s*$", before) or re.match(r"这一天|当时|当天|为准|计算|算", after):
        return "as_of"
    if not before and not after.strip("。？！?! "):
        return previous or ("signed_on" if set(topics) & {"return", "exchange"} else "as_of")
    if not before and ("order" in topics or re.match(r"[，,。 ]", after)):
        return "as_of"


def apply_dates(message, state, topics):
    """Return invalid slots for this turn. Use the requested reference day for relative receipt dates."""
    found = []
    active_topics = topics or state.get("pending", [])
    for match in WHEN.finditer(message):
        role = date_role(message[:match.start()].rstrip(), message[match.end():].lstrip(),
                         active_topics, state.get("pending_date"))
        if role:
            found.append((role, match))
    invalid = {}
    initial_ref = state["as_of"]
    for role, match in sorted(found, key=lambda item: item[0] != "as_of"):
        try:
            reference = date.fromisoformat(initial_ref if role == "as_of" else state["as_of"])
            if match["month"]:
                value = date(number(match["year"]) if match["year"] else reference.year,
                             number(match["month"]), number(match["day"]))
            else:
                days = number(match["ago"]) if match["ago"] else {"今天": 0, "昨天": 1, "前天": 2}[match["relative"]]
                value = reference - timedelta(days=days)
            state[role] = value.isoformat()
            invalid.pop(role, None)
        except (ValueError, OverflowError):
            if role == "signed_on":
                state.pop(role, None)
            invalid[role] = match[0].strip()
    return invalid, bool(found)
