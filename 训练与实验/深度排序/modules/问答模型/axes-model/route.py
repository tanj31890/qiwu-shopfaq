"""Use explicit measurement cues only to guide choices from a trusted catalogue."""

from pathlib import Path
import re
import sys

from query_axes import compatibility

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'v158-model'))
from role_choice import NEUTRAL_REQUEST,blocking_reason,choose as previous_choice,respond as previous_response
from current_request import confirm
from catalog import CARD
from guard import explicit_field

MENU_ONLY = re.compile(r'要?菜单|列选项|发.{0,4}给我.{0,3}(?:点|选)|我来点|让我自己选|先自己选')
META_QUESTION = re.compile(r'是指|指的是.+(?:么|吗)|什么意思|这两种有区别|能当.+的尺寸吗|(?:作为|当).+依据吗|只是负例|举个反例')
ITEM_STATE = re.compile(r'(?:这台|这件|实物|样机|到我这儿).{0,22}(?:摔过|跌过|已经歪|磕伤)|自己装了|我装了|加装|带.+那套')
CATALOGUE_RESTART = re.compile(r'(?:实物|那件|那个|样机).{0,12}(?:先放下|先不查|撤回).{0,12}(?:查|看)目录')
PACKAGE = re.compile(r'封箱以后|带纸箱|装箱后|纸箱的整件|箱子的横向|整件包装')


def normalize_condition(turns,menu):
    known = {fact['condition'] for card in menu.values() if (fact:=CARD.fullmatch(card))}
    changed = []
    for turn in turns:
        if '工况' in turn:
            for state in known:
                turn = turn.replace(f'以{state}为准',f'工况是{state}')
        changed.append(turn)
    return changed


def physical_request(turns):
    for turn in reversed(turns):
        if CATALOGUE_RESTART.search(turn):
            return False
        if ITEM_STATE.search(turn):
            return True
    return False


def withheld(reason):
    return {'public_decision':{'action':'clarify','reason':reason},'suggested_field':None,'field_choices':[]}


def with_neutral_request(turns):
    return [*turns,'请列出当前范围可以核对的字段。']


def prioritized(turns, roles):
    choices, conflict = compatibility(turns,roles)
    possible = [field for field,(n,conflicts) in choices.items() if not conflicts and n>0]
    if conflict or len(possible)!=1:
        return None
    selected = possible[0]
    # Unknown alternatives remain ambiguous. A cue must distinguish this field from all others.
    if any(field!=selected and not mismatch for field,(_,mismatch) in choices.items()):
        return None
    return selected


def suggest(turns, menu, roles):
    turns = normalize_condition(turns,menu)
    if physical_request(turns):
        return withheld('measure_current_item_or_configuration')
    if reason := blocking_reason(turns,menu):
        return withheld(reason)
    neutral = previous_response(with_neutral_request(turns),menu,roles)
    if NEUTRAL_REQUEST.search(turns[-1]) or MENU_ONLY.search(turns[-1]):
        return neutral
    if META_QUESTION.search(turns[-1]) or PACKAGE.search(turns[-1]):
        return neutral
    target = explicit_field(turns,roles) or prioritized(turns,roles)
    if target is None:
        return neutral
    profile, conflict = compatibility(turns,roles)
    if conflict or profile[target][1]:
        return neutral
    candidate = confirm(with_neutral_request(turns),menu,target)
    if candidate.get('action')!='cite':
        return neutral
    return {**neutral,'suggested_field':target}


def confirm_choice(turns, menu, roles, picked):
    turns = normalize_condition(turns,menu)
    if physical_request(turns):
        return {'action':'clarify','reason':'measure_current_item_or_configuration'}
    if reason := blocking_reason(turns,menu):
        return {'action':'clarify','reason':reason}
    return previous_choice(with_neutral_request(turns),menu,roles,picked)


def respond(turns, menu, roles, config=None, scores=None, definitions=None):
    return suggest(turns,menu,roles)


def choose(turns,menu,roles,picked):
    return confirm_choice(turns,menu,roles,picked)
