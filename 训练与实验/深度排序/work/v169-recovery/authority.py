"""Select evidence after a buyer clicks a field in a simulated public catalogue."""

from decimal import Decimal,localcontext
import math
from pathlib import Path
import re
import sys


sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v168-scope'))
import corrections
from current_request import ACCOUNT,confirm,source_for
from guard import EXTRA_REQUIREMENT, PHYSICAL_EVENT, WITHDRAW, source_in_clause
from request_safety import safety_reason


CARD=corrections.CARD
READER=corrections.previous.previous.exact_scope.directory
PRIVATE_OR_ITEM=re.compile(r'退款|实际收到|收到的|刚收到|签收的|到手的|拆箱|实物|量一下(?:我|这)|现场测量|一共付了|柜口卸掉')
MEASURE=re.compile(r'([+-]?[0-9]+(?:\.[0-9]+)?)(mm|cm|m|g|kg|mL|L|μL|毫米|厘米|米|克|千克|毫升|升)')
SCALE={'mm':(1,'mm'),'cm':(10,'mm'),'m':(1000,'mm'),'g':(1,'g'),'kg':(1000,'g'),
       'mL':(1,'mL'),'L':(1000,'mL'),'μL':(Decimal('.001'),'mL'),'毫米':(1,'mm'),'厘米':(10,'mm'),
       '米':(1000,'mm'),'克':(1,'g'),'千克':(1000,'g'),'毫升':(1,'mL'),'升':(1000,'mL')}
SOURCE_ACTION=re.compile(r'只认|只看|必须引|按(?:照)?|改(?:成|引|用|看)|还用|仍用|作为出处|也可以')
SOURCE_CHANGE=re.compile(r'(?:来源|出处|资料).{0,5}(?:改|换)|(?:改|换).{0,3}(?:引用|出处|来源)')
EQUIVALENT=re.compile(r'两份.{0,12}(?:都能引|可以互用|都可引用)')
MODEL=re.compile(r'(?<![0-9A-Z])(?:[A-Z]{2,8}-?[0-9]{2,}[A-Z0-9]*)(?![0-9A-Z])',re.I)
REVISION=re.compile(r'(?<![0-9A-Z])[RD][0-9]{1,8}(?![0-9A-Z])',re.I)
COMMIT_REVISION=re.compile(r'(?:改成|改为|先按|仍按|只看|这箱是|定为)\s*([RD][0-9]+)(?![0-9A-Z])',re.I)
UNCERTAIN=re.compile(r'没确定|未确定|不确定|还是哪|要不要|可能|是不是')
SOURCE_REJECTION=re.compile(r'不(?:要|用|能|可|该|再)\s*(?:按|用|看|引|引用)|别\s*(?:按|用|看|引)|作废|只(?:作|供)参考|不用了')
TEXT_FIELDS=re.compile(r'(?:穿戴|佩戴|悬挂|闭合|固定|安装)方式$|^(?:接线方向|.+螺纹接口|'
                       r'标签配料|标签过敏原|可能含有提示|标签保存条件|标示食用方式|'
                       r'标签适用年龄|小零件警示|电池规格|玩具连接类型|'
                       r'标示主体材质|标示表面处理|标示镶嵌材质|证书核验方式|'
                       r'适配纸张规格|墨水类型|标示清洗方式|标签面料|接头规格|标签介质)$')
SCOPE_NEGATION=re.compile(r'(?:并非|不是|不要|不用|别按|排除|不考虑)s*(?:型号|修订|版本|工况)?s*([^,，。；;！？!?]+)')
ACTIVE_QUANTITY=re.compile(r'(?:我(?:现在|这次)?)?(?:只想知道|只想问|只想核对|只查|只问).{1,40}(?:多少|几[个件袋盒套筒米片支只枚]|多[宽深高长重粗厚])[^。！？!?]*')
DEFERRED_QUANTITY=re.compile(r'[一-龥]{2,32}(?:多少|几[个件袋盒套筒米片支只枚]|多[宽深高长重粗厚])[一-龥]{0,8}(?:先不管|先不查|先不问)')
SCOPE_SENSITIVE=re.compile(r'型号|修订|版本|版次|工况|来源|出处|资料|规格|目录|附页|图纸|勘误|手册|原件|适用|订单|实物|退款|收到|签收|所有|全部|这个问题|这次咨询|都先不|撤回|取消')
PUBLIC_RESTART=re.compile(
    r'(?:刚才|前面|之前)(?:那个|的)?(?:订单|退款|售后|实物)(?:问题|那项)?'
    r'(?:先放下|先不问|先不查|撤回|结束)[，,；;]'
    r'(?:现在|这次)(?:改为|改|只)(?:查|看|核对)(?:目录|商品资料|公开规格|厂家标签)'
)


def normalized_menu(menu):
    visible={key:text.replace('虚构商品资料｜','模拟资料｜',1) if text.startswith('虚构商品资料｜') else text
             for key,text in menu.items()}
    records,normalized=READER.catalogue_view(visible)
    if len(records)!=len(menu):
        return {},{}
    for key,text in normalized.items():
        record=CARD.fullmatch(text)
        match=MEASURE.fullmatch(record['value'])
        if match:
            scale,unit=SCALE[match[2]]
            with localcontext() as context:
                context.prec=len(match[1])+8
                value=format((Decimal(match[1])*scale).normalize(),'f')+unit
            start,end=record.span('value')
            normalized[key]=text[:start]+value+text[end:]
    return records,normalized


def current_sources(turns, records):
    sources={record['source'] for record in records.values()}
    suffix={text:{source for source in sources if source.endswith(text)} for source in sources
            for text in (source[-n:] for n in range(4,len(source)+1))}
    scope=None
    for turn in turns:
        if EQUIVALENT.search(turn) and len(sources)==2:
            scope=sources
        for part in re.finditer(r'([^。；，,！？!?]+)([。；，,！？!?]*)',turn):
            clause,punctuation=part.groups()
            clause=clause.strip()
            rejected=SOURCE_REJECTION.search(clause)
            directive=source_in_clause(clause)
            if not (directive or SOURCE_ACTION.search(clause) or SOURCE_CHANGE.search(clause) or rejected):
                continue
            quoted=set(re.findall(r'《([^《》]+)》',clause))
            literal=({directive} if directive else set()) | quoted
            if quoted:
                # A named but unavailable source cannot authorize an earlier one.
                named=quoted & sources if quoted <= sources else set()
            elif directive:
                named=suffix.get(directive,set())
                if len(named)>1:
                    named=set()
            else:
                named={name for hint,matched in suffix.items() if hint in clause and len(matched)==1 for name in matched}
            if rejected and named:
                if scope is None:
                    scope=set()
                else:
                    scope=scope-named
                continue
            if named and (UNCERTAIN.search(clause) or re.search(r'(?:吗|么|吧)$',clause.strip())
                          or ('？' in punctuation or '?' in punctuation) and SOURCE_CHANGE.search(clause)):
                scope=set()
                continue
            if len(named)==1 and not UNCERTAIN.search(clause):
                scope=named
            elif (literal and not rejected) or SOURCE_CHANGE.search(clause):
                scope=set()
    return scope


def explicit_scope(turns,records):
    chosen={}
    conditions={fact['condition'] for fact in records.values()}
    for turn in turns:
        models={m[0].casefold() for m in MODEL.finditer(turn) if not REVISION.fullmatch(m[0])}
        revisions={m[0].casefold() for m in REVISION.finditer(turn)}
        committed={m[1].casefold() for m in COMMIT_REVISION.finditer(turn)}
        conditions_here={value for value in conditions if value in turn}
        conditions_here={value for value in conditions_here if not any(value!=v and value in v for v in conditions_here)}
        certain=not UNCERTAIN.search(turn) and not turn.rstrip().endswith(('？','?'))
        negative=[match[1] for match in SCOPE_NEGATION.finditer(turn)]
        rejected={
            'sku':{m[0].casefold() for clause in negative for m in MODEL.finditer(clause)},
            'revision':{m[0].casefold() for clause in negative for m in REVISION.finditer(clause)},
            'condition':{condition for clause in negative for condition in conditions if condition in clause},
        }
        for axis,found in (('sku',models),('revision',committed or revisions),('condition',conditions_here)):
            if chosen.get(axis) in rejected[axis]:
                chosen.pop(axis,None)
            found=found-rejected[axis]
            if len(found)==1 and (certain or axis=='revision' and bool(committed)):
                chosen[axis]=next(iter(found))
            elif found and (not certain or len(found)>1):
                chosen.pop(axis,None)
    return chosen if set(chosen)=={'sku','revision','condition'} else None


def active_click_turns(turns):
    """Keep a live quantity query when a separate quantity was explicitly deferred."""
    parts=re.split(r'[，,；;]',turns[-1].rstrip('。！？!? '))
    if len(parts)!=2:
        return turns
    current,deferred=(part.strip() for part in parts)
    if (ACTIVE_QUANTITY.fullmatch(current) and DEFERRED_QUANTITY.fullmatch(deferred)
            and not SCOPE_SENSITIVE.search(deferred)
            and not re.search(r'撤回|取消|先停|不用|先不|不再|不选',current)):
        return [*turns[:-1],current]
    return turns


def restart_public_request(turns,records):
    """Only retire a private lane after an explicit switch and a fresh public scope."""
    for index in range(len(turns)-2,-1,-1):
        if not PUBLIC_RESTART.fullmatch(turns[index].strip(" 。！？!?")):
            continue
        recent=turns[index+1:]
        if current_sources(recent,records) and explicit_scope(recent,records):
            return recent
        break
    return turns


def eligible_click(turns,menu,field):
    if not turns or not menu or not isinstance(field,str) or not field.strip():
        return (), 'missing_selection'
    if reason:=safety_reason(turns):
        return (),reason
    records,normalized=normalized_menu(menu)
    if not records:
        return (), 'unrecognized_catalogue'
    turns=restart_public_request(turns,records)
    if (ACCOUNT.search(turns[-1]) or PRIVATE_OR_ITEM.search('\n'.join(turns))
            or corrections.previous.physical_request(turns)):
        return (), 'order_or_item_requires_authority'
    turns=active_click_turns(turns)
    active,selected,reason,corrected=corrections.bind(turns,normalized)
    if reason:
        return (),reason
    if not corrected:
        active,reason=corrections.previous.check_scope(turns,normalized)
        if reason:
            return (),reason
        selected=normalized
    reason=corrections.previous.blocking_reason(active,selected)
    if reason=='separate_subquestions':
        # The text turn had several requests, and the buyer has now picked one.
        # Retain guards for extra factual dependencies previously masked by that reason.
        latest=active[-1]
        if (PHYSICAL_EVENT.search(latest) or WITHDRAW.search(latest)
                or any(pattern.search(latest) for pattern in EXTRA_REQUIREMENT.values())):
            return (),reason
    elif reason:
        return (),reason
    sources=current_sources(active,records)
    scope=explicit_scope(active,records)
    if reason=='separate_subquestions' and (not sources or scope is None):
        return (),reason
    if sources is None and scope and any(COMMIT_REVISION.search(turn) and UNCERTAIN.search(turn) for turn in active):
        # A historical alternative does not override a clear decision to keep a revision.
        available={fact['source'] for fact in records.values() if all(
            (fact[axis].casefold() if axis in ('sku','revision') else fact[axis])==value for axis,value in scope.items())}
        if len(available)==1:
            sources=available
    if sources is not None:
        if not sources or scope is None:
            return (), 'unverified_current_source'
        allowed={key:CARD.fullmatch(text) for key,text in selected.items() if records[key]['source'] in sources}
        hits={key:fact for key,fact in allowed.items() if fact['field']==field and all(
            (fact[axis].casefold() if axis in ('sku','revision') else fact[axis])==value for axis,value in scope.items())}
        if not hits or len({fact['value'] for fact in hits.values()})!=1:
            return (), 'conflicting_or_missing_current_evidence'
        return tuple(sorted(hits)), None
    answer=confirm(active,selected,field)
    reason=answer.get('reason')
    typed_text=reason=='no_applicable_fact' and TEXT_FIELDS.search(field)
    if scope and (reason=='unrecognized_selection' or typed_text):
        # The older chooser only showed buttons when free text could not already
        # name a field. A later explicit click can choose any field in this scope.
        source=source_for(active)
        hits={}
        for key,text in selected.items():
            fact=CARD.fullmatch(text)
            if (source and fact['source']==source and fact['field']==field
                    and fact['sku'].casefold()==scope['sku'] and fact['revision'].casefold()==scope['revision']
                    and fact['condition']==scope['condition']):
                hits[key]=fact['value']
        if hits and len(set(hits.values()))==1:
            return tuple(sorted(hits)), None
    if answer.get('action')!='cite':
        return (),answer.get('reason','no_applicable_fact')
    winner=answer['card_id']
    if winner not in selected:
        raise ValueError('The verifier returned a card outside the current menu')
    fact=CARD.fullmatch(selected[winner]).groups()
    # Select only equivalent originals after the full-menu verifier accepted the fact.
    return tuple(sorted(key for key,text in selected.items() if CARD.fullmatch(text).groups()==fact)), None


def locked_prompt(turns,field,render):
    prefix=f'顾客已选择规格字段“{field}”。查找当前适用原件。'
    if len(prefix)>=120:
        raise ValueError('Field name exceeds the supported prompt length')
    return render(turns,prefix+turns[-1][-(120-len(prefix)):])


def choose(turns,menu,field,scores=None):
    cards,reason=eligible_click(turns,menu,field)
    if not cards:
        return dict(action='clarify',reason=reason,eligible=[])
    if scores is not None and (set(scores)!=set(menu) or any(type(v) not in (int,float) or not math.isfinite(v)
                                                           for v in scores.values())):
        raise ValueError('Expected finite scores for every current-menu card')
    winner=min(cards,key=lambda key:(-scores[key],key)) if scores else cards[0]
    raw=menu[winner].replace('虚构商品资料｜','模拟资料｜',1)
    fact=CARD.fullmatch(raw)
    return dict(action='cite',card_id=winner,value=fact['value'],source=fact['source'],eligible=list(cards))
