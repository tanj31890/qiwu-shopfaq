"""Apply current-request constraints before the existing catalogue gate."""

from pathlib import Path
import re
import sys

from intent import BOUNDARY, explicit_field, prompt

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v155-model'))
from model import (confirm_selection as original_confirm, field_options, inspect_selection,
                   suggest as original_suggest, normalize)


SOURCE_BASIS = re.compile(r'^(?:这次|现在|请|我|就|仍|改|换|先)*以(.{1,24}?)为(?:依据|准|准绳)$')
SOURCE_ONLY = re.compile(r'^(?:这次|现在|请|我|就|仍|先)*(?:只|仅)(?:能|准|可|允许|授权)?(?:看|用|查|读|引用|参考)(.{1,24})$')
SOURCE_BY = re.compile(r'^(?:这次|现在|请|我|就|仍|先|改|换)*按(.{1,24}?(?:页|说明|手册|报告|勘误单|验收单))(?:答|作答)?$')
SOURCE_SWITCH = re.compile(r'^(?:这次|现在|请|我|就)*(?:换|改)(?:看|读|查|用)《([^》]+)》$')
PRIOR_SOURCE = re.compile(r'^(?:采购|客服|同事|我)(?:先|之前|刚才)(?:说|决定|要求)(?:只|仅)(?:看|读|查|用)《[^》]+》$')
COMPOUND = re.compile(r'分别|(?:都|各)(?:报|是多少|多少|想知道)|另(?:外|还要)|以及|还有(?!多少|多[宽深高长重])|同时')
REQUEST = re.compile(r'多少|多(?:宽|深|高|长|重)|尺寸|请|需要|我想|我问|同时查|分别')
WITHDRAW = re.compile(r'撤回|先停一下|(?:都|两个都)不选|不用查了|不再(?:问|查)|先不(?:管|查|问)')
RESUME = re.compile(r'(?:刚才|前面|原先).{0,14}(?:先放下|撤回|先不管).{0,18}(?:这次|现在|改)(?:就|只)?(?:查|看)(?:目录|商品资料|厂商规格)')
RECEIVED = re.compile(r'(?:实际|已经|刚刚)?(?:收到|拿到)的(?:这|那)?(?:一)?(?:件|台|个)|(?:我手里|我手上)(?:拿到|收到)')
PHYSICAL_EVENT = re.compile(r'(?:签收|收到|到货|拆箱).{0,14}(?:跌|摔|磕|损坏)|(?:这台|这件).{0,8}(?:跌|摔|磕)过')
EXTRA_REQUIREMENT = {
    'seek_lot_documentation': re.compile(r'返修批|本批次|批号|更换工装'),
    'seek_combination_documentation': re.compile(r'加装|装上.{0,10}(?:以后|后)|转接板.{0,12}(?:后|组合)'),
    'clarify_calculation': re.compile(r'单边(?:再|多)?(?:留|空)\s*\d|(?:扣掉|减去|加上)\s*\d|应(?:再|多)留\s*\d'),
}


def source_in_clause(clause):
    for pattern in (SOURCE_SWITCH,SOURCE_BASIS,SOURCE_ONLY,SOURCE_BY):
        if match := pattern.fullmatch(clause.strip()):
            return normalize(match[1].strip(' 《》"“”'))
    return None


def source_for(turns):
    for turn in reversed(turns):
        for clause in reversed([part.strip() for part in BOUNDARY.split(turn) if part.strip()]):
            if found := source_in_clause(clause):
                return found
    return None


def context(turns):
    last = turns[-1]
    if RESUME.search(last):
        # Only a fresh catalogue request can retire earlier, explicitly physical questions.
        turns = [t for t in turns[:-1] if not RECEIVED.search(t)] + [last]
    elif WITHDRAW.search(last) and not prompt(turns)[1]:
        return turns, 'request_withdrawn'
    if (COMPOUND.search(last) and REQUEST.search(last)) or re.search(r'(?:两个|两项)都(?:(?:请|要|得)?(?:给|报|查)|按.{0,8}(?:给|报|查))',last):
        return turns, 'separate_subquestions'
    if PHYSICAL_EVENT.search(last):
        return turns, 'seek_item_measurement'
    for reason, regex in EXTRA_REQUIREMENT.items():
        if regex.search(last):
            return turns, reason
    clauses = [[part.strip() for part in BOUNDARY.split(t) if part.strip()] for t in turns]
    switches = [(i,j) for i,group in enumerate(clauses) for j,text in enumerate(group) if SOURCE_SWITCH.fullmatch(text)]
    if switches:
        latest = switches[-1]
        # Preserve SKU and condition clauses. Only retire an earlier stand-alone source directive.
        active = ['。'.join(text for j,text in enumerate(group)
                           if (i,j)>=latest or (source_in_clause(text) is None and not PRIOR_SOURCE.fullmatch(text)))
                  for i,group in enumerate(clauses)]
        turns = [line for line in active if line]
    return turns, None


def clarification(reason):
    return {'action':'clarify','reason':reason}


def source_matches(turns, decision):
    required = source_for(turns)
    return required is None or (decision.get('action') == 'cite' and normalize(decision['source']) == required)


def confirm(turns, menu, field):
    active, reason = context(turns)
    if reason:
        return clarification(reason)
    decision = original_confirm(active,menu,field)
    if decision['action'] == 'cite' and not source_matches(active,decision):
        return clarification('unverified_current_source')
    return decision


def suggest(turns, menu, fields, config, scores):
    active, reason = context(turns)
    if reason:
        return {'public_decision':clarification(reason),'suggested_field':None}
    outcome = original_suggest(active,menu,fields,config,scores)
    public = outcome['public_decision']
    field = outcome['suggested_field']
    if public['action']=='cite' and not source_matches(active,public):
        return {'public_decision':clarification('unverified_current_source'),'suggested_field':None}
    if field is not None and confirm(turns,menu,field)['action']!='cite':
        return {'public_decision':clarification('unverified_current_source'),'suggested_field':None}
    return outcome


def suggest_with_explicit_field(turns, menu, fields, config, scores):
    requested = explicit_field(turns,fields)
    if requested is None:
        return suggest(turns,menu,fields,config,scores)
    active, reason = context(turns)
    if reason:
        return {'public_decision':clarification(reason),'suggested_field':None}
    decision, proved = inspect_selection(active,menu,requested)
    if decision['action']=='cite' and not source_matches(active,decision):
        return {'public_decision':clarification('unverified_current_source'),'suggested_field':None}
    field = requested if proved and source_matches(active,proved) else None
    return {'public_decision':decision,'suggested_field':field}


def suggest_safe(turns, menu, fields, config, scores):
    """Offer neutral choices while automated recommendations are under validation."""
    if explicit_field(turns,fields) is not None:
        return suggest_with_explicit_field(turns,menu,fields,config,scores)

    active, reason = context(turns)
    if reason:
        return {'public_decision':clarification(reason),'suggested_field':None}
    if not fields:
        return {'public_decision':clarification('missing_catalogue_fields'),'suggested_field':None}
    public, _ = inspect_selection(active,menu,next(iter(fields)))
    if public['action']=='cite':
        if source_matches(active,public):
            return {'public_decision':public,'suggested_field':None}
        return {'public_decision':clarification('unverified_current_source'),'suggested_field':None}
    # Preserve neutral field labels, including a requested field that has no applicable card.
    options = [field for field in field_options(active,menu) if field in fields]
    verified = any(confirm(turns,menu,field)['action']=='cite' for field in options)
    reason = 'choose_requested_field' if verified else 'unverified_current_scope'
    return {'public_decision':clarification(reason),'suggested_field':None,
            'field_choices':options if verified else []}
