"""ShopFAQ adaptation of ConvLab-3 CrossWOZ RuleDST.update (Apache-2.0).

The upstream domain/slot Inform update has been adapted to a single confirmed
public product; the new Retract action requires a witnessed immediately prior Inform.
"""
from dataclasses import dataclass
import re

from archive_gate import normalize
from scope import TERMS, WITHDRAW


@dataclass(frozen=True)
class Act:
    intent: str
    domain: str
    slot: str
    value: object
    turn: int
    start: int
    end: int


def apply_acts(actions):
    """Adapt the source domain/slot update to retain the raw event justifying each value."""
    belief_state={}
    for action in actions:
        intent,domain,slot,value=action.intent, action.domain, action.slot, action.value
        if intent=="Inform":
            belief_state.setdefault(domain,{})[slot]=action
        elif intent=="Retract":
            previous=belief_state.get(domain,{}).get(slot)
            if previous is None or previous.value!=value or previous.turn+1!=action.turn:
                return
            del belief_state[domain][slot]
        else:
            return
    return belief_state


def selector(native, sku, turn, text):
    terms={(e["term"],e["key"],e["value"]) for e in native.lexemes
           if e["role"]=="axis" and e["source_ref"] in native.by_product[sku]}
    for (key,value),names in TERMS.items():
        if key not in {"subject","measure","document"}:
            terms.update((name,key,value) for name in names.split("|"))
    match=re.fullmatch(r"\s*(.+?)\s*[。.!！]?\s*",text)
    if not match:
        return
    supported={key: {str(r["axes"].get(key)) for r,_ in native.archive.rows[sku] if key in r["axes"]}
               for _,key,_ in terms}
    pairs={(key,str(value),type(value).__name__):(key,value) for term,key,value in terms
           if match[1].casefold()==term.casefold() and str(value) in supported.get(key,())}
    if len(pairs)!=1:
        return
    key,value=next(iter(pairs.values()))
    try:
        normalize([(key,value)])
    except ValueError:
        return
    return Act("Inform",sku,key,value,turn,*match.span(1))


def correction(native, sku, turns):
    """Accept exactly one explicit condition-only retraction flanked by literal same-slot values."""
    commands=[(i,WITHDRAW.fullmatch(text)) for i,text in enumerate(turns) if WITHDRAW.fullmatch(text)]
    if len(commands)!=1:
        return
    i,command=commands[0]
    if i<1 or i+1>=len(turns):
        return
    old=selector(native,sku,i-1,turns[i-1])
    new=selector(native,sku,i+1,turns[i+1])
    if not old or not new or old.slot!=new.slot or old.value==new.value:
        return
    events=[old,Act("Retract",sku,old.slot,old.value,i,*command.span()),new]
    state=apply_acts(events)
    if state and state.get(sku,{}).get(old.slot)==new:
        return i,events
