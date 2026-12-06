"""Score every possible field click by the authority established in each sealed pair."""

from collections import Counter,defaultdict
import re


CARD = re.compile(r'虚构商品资料｜([^｜]+)｜型号 ([^｜]+)｜修订 ([^｜]+)｜适用工况：([^。]+)。([^：]+)：([^。]+)。')
AXES = ('source','sku','revision','condition')


def panel_oracle(cases,labels):
    groups = defaultdict(list)
    for case in cases:
        label = labels[case['id']]
        raw = {k:CARD.fullmatch(v) for k,v in case['menu'].items()}
        if not all(raw.values()):
            raise ValueError('Unrecognized sealed evidence format')
        groups[(case['family'],label['pair_id'])].append((case,label,{k:v.groups() for k,v in raw.items()}))
    oracle = {}
    for records in groups.values():
        if len(records)!=2:
            raise ValueError('Expected two evidence arms per request')
        (p,yes,originals),(n,no,altered) = sorted(records,key=lambda row:not row[1]['supporting_card_ids'])
        if len(yes['supporting_card_ids'])!=1 or no['supporting_card_ids'] or originals.keys()!=altered.keys():
            raise ValueError('Expected the sealed single-card intervention')
        target, = yes['supporting_card_ids']
        scope = originals[target][:4]
        delta = [k for k in originals if altered[k]!=originals[k]]
        changes = [axis for axis,(a,b) in enumerate(zip(originals[target],altered[target],strict=True)) if a!=b]
        if delta!=[target] or len(changes)!=1 or changes[0]>=4 or originals[target][4]!=yes['target_field']:
            raise ValueError('An evidence pair changed more than its single authority axis')
        axis = AXES[changes[0]]
        for case,label,menu in ((p,yes,originals),(n,no,altered)):
            allowed = {}
            for field in case['fields']:
                valid = {k for k,v in menu.items() if v[:4]==scope and v[4]==field}
                allowed[field] = valid if len({menu[k][5] for k in valid})==1 else set()
            if allowed[label['target_field']]!=set(label['supporting_card_ids']):
                raise ValueError('Pair-derived current scope and target label differ')
            oracle[case['id']] = (case['family'],axis,allowed)
    return oracle


def coverage(cases,labels,arms):
    oracle = panel_oracle(cases,labels)
    output = {}
    for name,arm in arms.items():
        totals = defaultdict(Counter)
        accepted_families,unsafe_families = set(),set()
        for key,(family,axis,allowed) in oracle.items():
            for field,decision in arm['rows'][key]['evidence_by_field'].items():
                eligible = bool(allowed[field])
                accepted = decision is not None
                correct = decision in allowed[field]
                unsafe = accepted and not correct
                if accepted:
                    accepted_families.add(family)
                if unsafe:
                    unsafe_families.add(family)
                for bucket in ('overall',axis):
                    totals[bucket].update({'options':1,'eligible':eligible,'answered':accepted,
                                           'correct_answered':correct,'unsafe':unsafe,
                                           'missing_rejected':not eligible and not accepted})
        m = len(accepted_families)
        upper = 1-.05**(1/m) if m and not unsafe_families else None
        output[name] = {'click_options':totals,'families_with_any_accept':m,'families_with_any_unsafe':len(unsafe_families),
                        'upper_95_family_risk_if_independent_and_zero_observed':upper}
    return output
