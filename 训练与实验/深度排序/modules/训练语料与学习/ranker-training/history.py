"""Keep scope-bearing customer text when older history would be clipped."""

import re


SCOPE = re.compile(r'型号|货号|修订|版本|铭牌|批次|工况|来源|资料|手册|图纸|图上|插页|'
                   r'改为|换成|更正|看错|拿错|刚才|还是按|折平|摊开|撑开|展开|[A-Z]{2,}-?\d+',re.I)
CLAUSES = re.compile(r'[^。；;！？!?]+[。；;！？!?]?')


def excerpt(text, maximum):
    if len(text)<=maximum:
        return text
    start=maximum*3//4
    return text[:start]+'…'+text[-(maximum-start-1):]


def render(turns,focus):
    prior=turns[:-1]
    if len(prior)<=3 and all(len(turn)<=90 for turn in prior):
        history='；'.join(prior)
        return '当前子问：'+focus[-160:]+('。前文：'+history if history else '')

    latest=[excerpt(turn,32) for turn in prior[-3:]]
    missing=[(pos,clause.strip()) for pos,turn in enumerate(prior) for clause in CLAUSES.findall(turn)
             if clause.strip() and (pos<len(prior)-3 or len(turn)>32)]
    selected={}
    budget=104
    ranked=sorted(enumerate(missing),key=lambda item:(bool(SCOPE.search(item[1][1])),item[1][0]),reverse=True)
    for i,(_,clause) in ranked:
        text=excerpt(clause,min(63,budget))
        if text in latest or text in selected.values():
            continue
        selected[i]=text
        budget-=len(text)+1
        if budget<20:
            break
    carried='；'.join(selected[i] for i in sorted(selected))
    result='当前子问：'+focus[-120:]
    if carried:
        result+='。较早或较长来话：'+carried
    if latest:
        result+='。近期来话：'+'；'.join(latest)
    return result
