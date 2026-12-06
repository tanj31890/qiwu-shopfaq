"""Check the cited fact against explicit output units and photographed instances."""
import re
from unicodedata import normalize

from catalogue_question_positions import positions
from inquiry_parts import active_customer_text
from public_scope_shadow import admitted_public_turns


# Temperature aliases follow the Chinese Recognizers-Text unit definitions.
# Only unambiguous aliases are used to preserve an explicitly requested unit.
TEMPERATURE = {
    "C": r"摄氏(?:温度|度)?|°\s*c",
    "F": r"华氏(?:温度|度)?|°\s*f",
    "K": r"开尔文(?:温度|度)?|开氏(?:温度|度)|凯氏度",
    "R": r"兰氏(?:温度|度)?|°\s*r",
}
REQUEST = re.compile(
    r"(?:用|以|按|换算成|换成|转换成|折算成|单位(?:是|为)?|多少|几)\s*"
    r"(?:" + "|".join(f"(?P<{key}>{alias})" for key, alias in TEMPERATURE.items()) + r")",
    re.I,
)
RETIRED = re.compile(r"撤回|作废|取消|不要|别(?:用|换)|不(?:用|按|换)")
UNIT = re.compile(
    "|".join(f"(?P<{key}>{alias})" for key, alias in TEMPERATURE.items()) + r"|(?P<kelvin>k)",
    re.I,
)
CROPPED = re.compile(r"(?:裁切|裁剪|裁掉|剪裁|剪掉)[^，。；？!?]{0,10}(?:后|以后|之后|以后是)")
PHOTO = re.compile(r"照片|成片|图片|图像|拍摄的(?:图|相片)|相片")
SENSOR_PIXELS = re.compile(r"(?:^|_)sensor_pixels$")


def discrepancy(segments, rows):
    text = active_customer_text(segments[-1])
    if PHOTO.search(text) and CROPPED.search(text) and any(
        SENSOR_PIXELS.search(row.get("field", "")) for row in rows
    ):
        return "instance_image", "原厂传感器规格无法确定这张裁剪后照片的像素数。可提供裁剪后图片的像素宽和高。"
    requested = set()
    for segment in segments:
        for clause in re.split(r"[，,。；;！？?!]", active_customer_text(segment)):
            clause = normalize("NFKC", clause)
            if RETIRED.search(clause):
                continue
            requested.update(match.lastgroup for match in REQUEST.finditer(clause))
    if len(requested) == 1:
        for row in rows:
            unit = UNIT.fullmatch(normalize("NFKC", row.get("unit") or "").strip())
            if unit and ("K" if unit.lastgroup == "kelvin" else unit.lastgroup) not in requested:
                return "source_unit", "当前可核对的数值使用另一种温度单位，无法直接按你要求的单位引用。"
    return None


def check(judge, commerce, route, payload, reply):
    catalogue = judge.catalogue
    admitted = admitted_public_turns(catalogue, route, payload)
    if not admitted:
        return reply
    turns, _ = admitted
    parts = reply.get("parts") or [reply]
    layout = positions(turns, combine_axes=judge.quantity_source, project_pairs=judge.frames is not None)
    if len(layout) != len(parts):
        return reply
    checked = []
    for index, part in enumerate(parts):
        citations = part.get("citations", ())
        rows = [catalogue.docs.get(c["id"][7:]) for c in citations if c["id"].startswith("PUBLIC/")]
        replacement = part
        if part.get("action") == "answer" and rows and len(rows) == len(citations) and all(rows):
            cell = layout[index]
            segments = [*turns[:-1], *(turns[-1][a:b] for a, b in cell.premises),
                        turns[-1][slice(*cell.host)]]
            mismatch = discrepancy(segments, rows)
            if mismatch:
                reason, message = mismatch
                replacement = catalogue._reply("uncovered", message, missing=[reason])
                if "span" in part:
                    replacement["span"] = part["span"]
        checked.append(replacement)
    if all(a is b for a, b in zip(parts, checked)):
        return reply
    result = commerce._public_catalogue_response(dict(facts={}, parts=checked))
    if route == "/api/commerce/knowledge":
        result.update(decision="multi_scope" if len(checked) > 1 else "uncovered", strategy="rules")
    return result
