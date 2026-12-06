"""Turn verified catalogue measurement metadata into neutral clarification choices."""

import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'v157-model'))
from current_request import confirm,restart,suggest
from guard import RESUME,context
from catalog import normalize


AXES = ('object','reference','measurement','state')
NEUTRAL_REQUEST = re.compile(r'别(?:替|帮)?我?推荐|不需要推荐|不要(?:替我)?推荐|只列(?:出)?选项|让我自己(?:挑|选)|先列(?:出)?选项')
VIEW_REQUEST = re.compile(r'正面视角|正视图|从(?:正前方|正面)看|站在(?:它的?)?(?:正前方|正面|前面)看')
CONTACT_REFERENCE = re.compile(r'贴(?:合|墙)|接触(?:带|区|面|印迹)|安装背面')
PROJECTION_REFERENCE = re.compile(r'正面投影|正视投影|正面外(?:轮廓|缘)')


def neutral_turns(turns):
    if not turns or not NEUTRAL_REQUEST.search(turns[-1]):
        return turns
    # Preserve every user clause. The neutral request changes only the current field query.
    return [*turns,'请列出当前范围可核对的字段。']


def blocking_reason(turns, menu):
    if not turns:
        return 'select_measurement_scope'
    _, reason = context(turns)
    if reason:
        return reason
    current, reason = restart(turns,menu)
    if reason or (reason:=context(current)[1]):
        return reason
    if NEUTRAL_REQUEST.search(current[-1]):
        # Asking for options does not retire a prior batch, installed-combination or item request.
        for end in range(len(current)-1,0,-1):
            if RESUME.search(current[end-1]):
                break
            _, reason = context(current[:end])
            if reason:
                return reason
    return None


def incompatible_reference(turns, field, roles):
    """A requested frontal view cannot be satisfied with a mounting/contact width."""
    reference = roles.get(field,{}).get('reference','')
    return (bool(turns and VIEW_REQUEST.search(turns[-1])) and bool(CONTACT_REFERENCE.search(reference))
            and not PROJECTION_REFERENCE.search(reference))


def options(turns, menu, roles):
    """Return catalogue descriptors without values, evidence IDs or hidden labels."""
    if blocking_reason(turns,menu):
        return []
    turns = neutral_turns(turns)
    answer = []
    for field, attributes in sorted(roles.items()):
        if not all(isinstance(attributes.get(key),str) and attributes[key].strip() for key in AXES):
            raise ValueError('Incomplete trusted measurement description')
        availability = confirm(turns,menu,field)
        if availability.get('action')=='cite' or availability.get('reason')=='no_applicable_fact':
            answer.append({'field':field,'dimensions':{key:attributes[key] for key in AXES}})
    return answer


def choose(turns, menu, roles, picked):
    """Verify a real buyer choice from the current catalogue, without auto-selecting evidence."""
    if not picked or any(axis not in AXES or not isinstance(v,str) or not v.strip() for axis,v in picked.items()):
        return {'action':'clarify','reason':'select_measurement_scope'}
    if reason := blocking_reason(turns,menu):
        return {'action':'clarify','reason':reason}
    candidates = [entry['field'] for entry in options(turns,menu,roles)
                  if all(normalize(entry['dimensions'][axis])==normalize(v) for axis,v in picked.items())]
    if len(candidates)!=1:
        return {'action':'clarify','reason':'measurement_scope_not_unique'}
    return confirm(neutral_turns(turns),menu,candidates[0])


def respond(turns, menu, roles, config=None, scores=None, definitions=None):
    if turns and NEUTRAL_REQUEST.search(turns[-1]):
        return {'public_decision':{'action':'clarify','reason':blocking_reason(turns,menu) or 'buyer_requested_neutral_options'},
                'suggested_field':None,'field_choices':options(turns,menu,roles)}
    if config is None:
        return {'public_decision':{'action':'clarify','reason':'select_measurement_scope'},
                'suggested_field':None,'field_choices':options(turns,menu,roles)}
    if not definitions:
        raise ValueError('Semantic suggestions need trusted catalogue definitions')
    result = suggest(turns,menu,definitions,config,scores)
    direct_field = result['public_decision'].get('scope',{}).get('field')
    field = result['suggested_field'] or direct_field
    if field and incompatible_reference(turns,field,roles):
        return {'public_decision':{'action':'clarify','reason':'confirm_measurement_reference'},
                'suggested_field':None,'field_choices':options(turns,menu,roles)}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request',type=Path)
    args = parser.parse_args()
    request = json.loads(args.request.read_bytes())
    if 'picked' in request:
        response = choose(request['turns'],request['menu'],request['roles'],request['picked'])
    else:
        response = respond(request['turns'],request['menu'],request['roles'])
    print(json.dumps(response,ensure_ascii=False,allow_nan=False))
