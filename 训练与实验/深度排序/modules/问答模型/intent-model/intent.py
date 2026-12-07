"""Separate a customer's explicit field correction from superseded intent text."""

import re


RETIRE = re.compile(r'(?:刚才|之前|上(?:一)?句|原先|前面)(?:那(?:一)?项|的问题|问的)?[^。！？!?；;，,]{0,18}(?:不问了|不用了|作废|撤回|不查了)|(?:我)?不是(?:想)?问|撤回|不再问')
REPLACE = re.compile(r'(?:(?:这次|现在|最终|改成)(?:我)?(?:只|想|要)?|只)(?:问|查|看|确认|了解|知道)(?:一下|的是|的是说)?')
BOUNDARY = re.compile(r'[。！？!?；;，,]')
FIELD_ACTION = r'(?:改问|这次(?:只)?(?:报|问|查)|现在(?:只)?(?:问|查|报)|还是问|我说|请把|只问|帮我查)'
AMBIGUOUS = re.compile(r'分别|以及|还有|两(?:者|项)都|还是哪个|哪一个|哪一项|或者')


def prompt(turns):
    """Return a ranking prompt. The evidence gate must still see the complete conversation."""
    latest = turns[-1]
    pieces = [clause.strip() for clause in BOUNDARY.split(latest) if clause.strip()]
    for index, text in enumerate(pieces):
        if not RETIRE.search(text):
            continue
        selected = [p for p in pieces[index+1:] if REPLACE.match(p)]
        if len(selected) == 1:
            return '客户当前请求：'+selected[0][-220:], True
    history = '；'.join(turn[-110:] for turn in turns[-4:-1])
    return '客户当前请求：'+latest[-220:]+('。前文：'+history if history else ''), False


def explicit_field(turns, fields):
    """Accept a single field explicitly attached to a positive current-request verb."""
    last = turns[-1]
    if AMBIGUOUS.search(last):
        return None
    found = set()
    all_names = '|'.join(re.escape(f) for f in sorted(fields,key=len,reverse=True))
    for clause in BOUNDARY.split(last):
        if re.search(r'不(?:是|要|用)|(?:不再|别)(?:查|问|报)',clause):
            continue
        pattern = FIELD_ACTION+r'\s*“?('+all_names+r')”?(?!\s*(?:和|与|及|或))'
        for m in re.finditer(pattern,clause):
            if not any(other != m[1] and other in clause[m.end():] for other in fields):
                found.add(m[1])
    return next(iter(found)) if len(found)==1 else None
