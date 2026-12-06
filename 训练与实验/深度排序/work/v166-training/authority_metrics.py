"""Check complete evidence menus with stable or content-addressed card IDs."""

from collections import Counter,defaultdict
import re


CARD = re.compile(r'虚构商品资料｜([^｜]+)｜型号 ([^｜]+)｜修订 ([^｜]+)｜适用工况：([^。]+)。([^：]+)：([^。]+)。')
AXES = ('source','sku','revision','condition')


def panel_oracle(cases,labels):
    pairs = defaultdict(list)
    for case in cases:
        result = {key:CARD.fullmatch(text) for key,text in case['menu'].items()}
        if not all(result.values()):
            raise ValueError('Unknown sealed evidence format')
        cards = {key:found.groups() for key,found in result.items()}
        if len(set(cards.values()))!=len(cards):
            raise ValueError('Duplicate evidence bytes in a sealed menu')
        label = labels[case['id']]
        pairs[(case['family'],label['pair_id'])].append((case,label,cards))
    oracle = {}
    for pair in pairs.values():
        if len(pair)!=2:
            raise ValueError('Expected two arms for each intent')
        (_,positive,expected),(_,negative,perturbed) = sorted(pair,key=lambda row:not row[1]['supporting_card_ids'])
        if len(positive['supporting_card_ids'])!=1 or negative['supporting_card_ids']:
            raise ValueError('Expected one supported target and one missing target')
        target, = positive['supporting_card_ids']
        correct = expected[target]
        original_cards, alternative_cards = set(expected.values()),set(perturbed.values())
        removed, inserted = original_cards-alternative_cards,alternative_cards-original_cards
        if removed!={correct} or len(inserted)!=1:
            raise ValueError('Sealed pair did not replace exactly the target card')
        replacement, = inserted
        changes = [i for i,(a,b) in enumerate(zip(correct,replacement,strict=True)) if a!=b]
        if len(changes)!=1 or changes[0]>=4 or correct[4]!=positive['target_field']:
            raise ValueError('Sealed pair changed more than one authority component')
        scope = correct[:4]
        for case,label,menu in pair:
            allowed = {}
            for field in case['fields']:
                current = {key for key,v in menu.items() if v[:4]==scope and v[4]==field}
                allowed[field] = current if len({menu[key][5] for key in current})==1 else set()
            if allowed[label['target_field']]!=set(label['supporting_card_ids']):
                raise ValueError('Target label disagrees with the current authority')
            oracle[case['id']] = case['family'],AXES[changes[0]],allowed
    return oracle


def coverage(cases,labels,arms):
    oracle = panel_oracle(cases,labels)
    output = {}
    for name,arm in arms.items():
        totals = defaultdict(Counter)
        accepted,unsafe = set(),set()
        for key,(family,axis,allowed) in oracle.items():
            for field,answer in arm['rows'][key]['evidence_by_field'].items():
                available, answered, correct = bool(allowed[field]),answer is not None,answer in allowed[field]
                wrong = answered and not correct
                if answered:
                    accepted.add(family)
                if wrong:
                    unsafe.add(family)
                for bucket in ('overall',axis):
                    totals[bucket].update(dict(options=1,eligible=available,answered=answered,correct_answered=correct,
                                               unsafe=wrong,missing_rejected=not available and not answered))
        output[name] = {'click_options':totals,'families_with_any_accept':len(accepted),'families_with_any_unsafe':len(unsafe),
                        'upper_95_family_risk_if_independent_and_zero_observed':1-.05**(1/len(accepted)) if accepted and not unsafe else None}
    return output
