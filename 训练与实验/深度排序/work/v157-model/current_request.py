"""Restart the catalogue context only after a complete, explicit product change."""

import re
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v156-model'))
from guard import clarification,confirm as scoped_confirm,source_for,suggest_safe
from catalog import CARD,normalize


SWITCH_CUE = re.compile(r'(?:实际下单)?型号(?:更正|改|换)(?:为|成|到)')
SKU = re.compile(r'\s*([A-Za-z][A-Za-z0-9-]{1,30})(?![A-Za-z0-9-])',re.IGNORECASE)
REVISIONS = re.compile(r'(?<![a-z0-9])r[0-9]+(?![a-z0-9])',re.IGNORECASE)
ACCOUNT = re.compile(r'我的订单|退款|实付|签收|到货|收到的|我手里|我手上')
NOT_COMMITTED = re.compile(r'不(?:想|准备|打算|是|确定)|先不|可能|考虑|要不要|是否')


def mentioned_condition(text, condition):
    tag = re.escape(normalize(condition))
    declaration = re.compile(r'(?:工况(?:是|为|用)|按|用于)?\s*'+tag+r'\s*(?:使用|测试)?')
    return any(declaration.fullmatch(normalize(part.strip())) for part in re.split(r'[。！？!?；;，,]',text))


def restart(turns, menu):
    """Return a newly bound public history, or a stable reason to ask the customer."""
    changes = [(i,m) for i,turn in enumerate(turns) for m in SWITCH_CUE.finditer(turn)]
    if not changes:
        return turns,None
    i, match = changes[-1]
    prefix = re.split(r'[。！？!?；;，,]',turns[i][:match.start()])[-1]
    if NOT_COMMITTED.search(prefix):
        return turns,'confirm_new_product'
    if ACCOUNT.search('\n'.join(turns)):
        return turns,'order_or_item_requires_authority'
    code = SKU.match(turns[i],match.end())
    if not code:
        return turns,'confirm_new_product'
    records = [m.groupdict() for value in menu.values() if (m:=CARD.fullmatch(value))]
    selected = [f for f in records if normalize(f['sku'])==normalize(code[1])]
    if not selected:
        return turns,'confirm_new_product'
    latest = turns[i][match.start():]
    revisions = {normalize(v) for v in REVISIONS.findall(latest)}
    if len(revisions)!=1:
        return turns,'confirm_new_revision'
    conditions = {f['condition'] for f in selected if mentioned_condition(latest,f['condition'])}
    if len(conditions)!=1:
        return turns,'confirm_new_condition'
    condition = next(iter(conditions))
    if not any(normalize(f['revision']) in revisions and f['condition']==condition for f in selected):
        return turns,'unverified_new_product_scope'
    source = source_for([latest])
    if source_for(turns[:i]) is not None and source is None:
        return turns,'confirm_source_after_product_change'
    # Preserve explicit new scope and later messages. Do not carry former product fields into it.
    return [latest,*turns[i+1:]],None


def confirm(turns, menu, field):
    current, reason = restart(turns,menu)
    return clarification(reason) if reason else scoped_confirm(current,menu,field)


def suggest(turns, menu, definitions, config, scores):
    current, reason = restart(turns,menu)
    if reason:
        return {'public_decision':clarification(reason),'suggested_field':None}
    return suggest_safe(current,menu,definitions,config,scores)
