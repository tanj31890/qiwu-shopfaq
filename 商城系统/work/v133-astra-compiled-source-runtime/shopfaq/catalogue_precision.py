"""Check explicitly required numerical precision against an already cited manufacturer's original."""

import json
import re
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from catalogue_document_integrity import CHUNKS, GLOBAL
from inquiry_parts import active_customer_text
from product_guidance import norm


REGISTRY_SHA = "fe1f59f58eb90db4ca871cb64b3e453df021048464157d1374378a6dfb9050e3"
APPROX = r"(?:近似(?:值|数)?|约(?:值|数)|大约|估(?:算|计)(?:值|数)?|四舍五入|取整|approx(?:imate(?:ly)?)?\.?|rounded|estimated?)"
EXACT = r"(?:精确|确切|准确|exact)(?:的)?(?:数[字值量目]?|值|计数|个数|number|value|count)"
DENY = r"(?:不(?:能|可|愿|想|再|用|要)?(?:接受|采用|使用|用|取|算|给|报|提供)?|拒绝|禁止|排除|别(?:用|报|给)|no(?:t)?|reject)"
ALLOW = r"(?:可以|可(?:以)?接受|接受|也行|即可|没关系|允许|行|按(?:原表|原文)|accept|allow)"
FORM = re.compile(rf"(?P<exact>{EXACT})|(?P<approx>{APPROX})|(?P<range>区间|范围|interval|range)",re.I)
NEG_BEFORE = re.compile(rf"{DENY}\s*(?:任何|用|给|报|写|原表的|这种)?\s*$", re.I)
NEG_AFTER = re.compile(rf"^\s*(?:我|就|也|都)?\s*(?:{DENY}(?:行|够|可以|接受)|不行|不够|不要|免谈|不可|不能用)", re.I)
ALLOW_BEFORE = re.compile(rf"{ALLOW}\s*(?:使用|用|给|报|抄|原表的)?\s*$",re.I)
ALLOW_AFTER = re.compile(rf"^\s*(?:也|都|就)?\s*{ALLOW}",re.I)
RELEASE_EXACT = re.compile(r"(?:不(?:需要|要求|必|再要求)|无须|撤回|取消|放弃)\s*(?:之前|原先|对|只能|必须|使用|的)?\s*$")
ORD_PREFIX = re.compile(r"第\s*([一二三四五六七八1-8])\s*(?:个)?(?:问题|问|项|条)")
REPORTED = re.compile(r"(?:同事|别人|对方|网友|朋友|客服|卖家|示例|举例|假设|如果).{0,8}(?:说|要求|提出|写|强调|要)[^。；;！？?!]*$")
UNDECIDED = re.compile(r"是否|能否|可不可以|能不能|行不行|要不要|能接受吗|可以[吗么]|行[吗么]|"
                       r"尚未|未定|没(?:确定|决定|想好)|不确定|拿不准|not sure|undecided",re.I)
SIMPLE_RELAX = re.compile(rf"^(?:(?:我|现在|这次|改为|改成|就|只|也|厂商|厂家|给的|的|原表|标的|按|可以|接受|允许|用))*"
                          rf"(?:{APPROX})(?:数|数字)?(?:我|也|都|就|可|可以|接受|行|即可|没关系)*$",re.I)
APPROX_ORIGINAL = re.compile(r"(?:\bapprox(?:imate(?:ly)?)?\.?\s*(?:\d|$)|\babout\s*\d|(?:原件(?:为|是)?|标注为)?约(?:值|数|\s*\d)|近似值)",re.I)
RANGE_TARGET = re.compile(r"范围|区间|上限|下限|最大|最小|上下界|端点|bound|limit|range|interval",re.I)
COLLAPSE = re.compile(r"(?:单一|一个|单个|唯一)(?:的)?(?:精确|确切)?(?:的)?(?:数|值|温度|重量|长度)|single\s+(?:number|value)",re.I)
NUMERIC = re.compile(r"\d")


@lru_cache(maxsize=1)
def reviewed_rows():
    try:
        data=(Path(__file__).with_name("printed-precision.json")).read_bytes()
    except OSError:
        return {}
    if sha256(data).hexdigest()!=REGISTRY_SHA:
        return {}
    return json.loads(data)["rows"]


def instructions(text):
    """Report a buyer's explicit choices about the acceptable form of an answer."""
    updates=[]
    for m in FORM.finditer(text):
        prefix, suffix = text[:m.start()],text[m.end():]
        if REPORTED.search(prefix):
            continue
        if UNDECIDED.search(text):
            if m.lastgroup=="approx":
                updates.append(("approx",False))
            continue
        if m.lastgroup=="exact":
            if RELEASE_EXACT.search(prefix):
                updates.append(("exact",False))
            elif not NEG_BEFORE.search(prefix):
                updates.append(("exact",True))
        elif NEG_BEFORE.search(prefix) or NEG_AFTER.search(suffix):
            updates.append((m.lastgroup,False))
        elif (ALLOW_BEFORE.search(prefix) or ALLOW_AFTER.search(suffix)) and m.lastgroup=="approx":
            updates.extend([("approx",True),("exact",False)])
    return updates


def marked(text):
    return bool(FORM.search(text))


def occurrences(text):
    for m in CHUNKS.finditer(active_customer_text(text)):
        yield m[0]


def field_names(catalogue,sku,part):
    """Only a source-reviewed field name independently tied to this SKU limits inheritance."""
    if sku not in catalogue.products:
        return set()
    part=norm(part)
    matches=set()
    for row in catalogue.products[sku]["facts"]:
        labels=catalogue.field_labels.get(row["id"],())
        if any(len(s)>=2 and s in part for s in labels):
            matches.add(row["id"])
    return matches


def requested(catalogue,row,turns,layout,index):
    sku=row["product_id"]
    segments=[(past,False) for past in turns[:-1]]
    raw=turns[-1]
    if layout:
        q=layout[index]
        common=list(dict.fromkeys(q.premises))
        shared=sum(peer.host==q.host for peer in layout)>1
        focus=q.target if shared else q.host
        # Each original subquestion owns its target. Afterthoughts following a
        # question mark belong to the preceding ask unless an ordinal is explicit.
        current=[*common,focus]
        end=max(peer.host[1] for peer in layout)
        tail=raw[end:].strip(" ?？。.;；")
        for a,b in sorted(set(current)):
            segments.append((raw[a:b],(a,b)==focus))
        if tail and (index==len(layout)-1 or ORD_PREFIX.search(tail) or GLOBAL.search(tail)):
            segments.append((tail,True))
        target_text=raw[slice(*focus)]
    else:
        segments.append((raw,False))
        target_text=raw
    state={}
    ordinal=index+1
    for segment,local in segments:
        ordinals,owners,fields=set(),set(),set()
        for part in occurrences(segment):
            if GLOBAL.search(part):
                ordinals,owners,fields=set(),set(),set()
            ordinals={int(m[1]) if m[1].isdigit() else "一二三四五六七八".index(m[1])+1
                      for m in ORD_PREFIX.finditer(part)} or ordinals
            owners={key for _,_,keys in catalogue._dialogue_mentions(norm(part)) for key in keys} or owners
            fields=field_names(catalogue,sku,part) or fields
            if (not marked(part) or ordinals and ordinal not in ordinals or owners and sku not in owners
                    or fields and row["id"] not in fields):
                continue
            for axis,value in instructions(part):
                loosens=(axis=="approx" and value or axis=="exact" and not value)
                if (loosens and state and not (local or ordinals or fields or GLOBAL.search(part)
                                                or SIMPLE_RELAX.fullmatch(part.strip()))):
                    continue
                state[axis]=value
            if COLLAPSE.search(part):
                state["one_point"]=True
    return state,target_text


def compatible(catalogue,row,state,target):
    if not state or not any((state.get("exact"),state.get("approx") is False,state.get("range") is False)):
        return True
    value=str(row["value"])
    item=reviewed_rows().get("PUBLIC/"+row["id"])
    record=catalogue.catalogue_records.get(row["id"])
    if item and (not record or item["source_sha256"]!=record.source_sha256 or
                 item["locator"]!=row["source_section"] or item["owner"]!=row["product_id"]):
        item=None
    form=item["quantity_form"] if item else None
    if form=="protocol_list" or (not form and not NUMERIC.search(value)):
        return True
    approximate=(form=="approximate_count" or bool(APPROX_ORIGINAL.search(value+" "+str(row.get("qualifier","")))))
    if approximate and (state.get("exact") or state.get("approx") is False):
        return False
    if form in {"interval","upper_limit"}:
        return (state.get("range") is not False and not state.get("one_point") and
                (not state.get("exact") or bool(RANGE_TARGET.search(target))))
    if state.get("exact"):
        # A printed decimal or nominal specification alone gives no physical
        # tolerance. Every permitted discrete count retains its original scope.
        return bool(item and item["allows_exact_count"])
    return True
