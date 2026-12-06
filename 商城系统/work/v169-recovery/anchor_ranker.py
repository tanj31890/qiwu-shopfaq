"""Rank candidate customer turns for an explicit reference to a prior request."""

import json
import math
from functools import lru_cache
from pathlib import Path
import re

from boundary_intent import ASK, CORRECTED_REFERENCE, CORRECTION_SPAN, FOLLOWUP, FILLER, SCOPE_BREAK, conflicts, strip_turn
from source_intent import action as source_action

HERE=Path(__file__).resolve().parent
BUCKETS=48
FIRST=re.compile(r"从头|一开始|最开始|最先|最初|最早|起初|开头|开场|第一(?:个|项|条|句|问)|起先|原来(?:问|说|提|想)")
LATEST=re.compile(r"刚刚|刚才|刚说|刚问|最近|上一个|上一项|上个|上条|上面|前面|前一个|最后|上一轮")
CORRECT=re.compile(r"改(?:口|问|过|的|成|查)|换(?:问|过|了|的|成)|修正|后来(?:说|换|改|问)|"
                   r"后面问|重新问|说(?:错|得不对)|弄反|带偏")
ORDINAL=re.compile(r"(?:照|按|接着|回到|说|确认)\s*第([一二三四五六七八九1-9])(?:句|个问题|项|问)")
REFERENCE=re.compile(r"那(?:个|项|一项|条|一句|一条|一问|件|一件|个数|件事)|"
                     r"原问题|原先(?:问的|的问题)|(?:的|上一|第一|最后一|下一)(?:项|条|个问题|个规格|个尺寸)|"
                     r"问题呢|说的(?:数|规格|尺寸)|问的(?:数|问题|规格|尺寸)|前(?:一问|一项)|"
                     r"刚问的|前面提的|最初那条|尺寸呢|之前的那个|那句|那一点|那一个|"
                     r"第一句|最早.{0,8}(?:问|打听)|刚说.{0,8}(?:规格|尺寸)|最后一个问题|上个规格")
NONSPEC=re.compile(r"色|运费|运输|优惠|折扣|有货|缺货|到货|快递|送到|包邮|图片|照片|视频|货期|客服|型号怎么")
SCOPE_BARRIER=re.compile(r"另一款|另一个(?:商品|型号)|换成[A-Za-z0-9]|"
                         r"(?:换成|改成|切换|换到|换|改)(?:到)?(?:新款|另一|别的|下个)|"
                         r"(?:(?:已|我)?(?:换|选)了)(?:另|新|一个|一款|个型号)|"
                         r"(?:不考虑了|不看了|不买了).{0,16}(?:现在.{0,3}看|改看|去看|换成)|"
                         r"(?:已|改|换成).{0,12}(?:安装方式|摆放方式|那种装法)")
CANCELLED=re.compile(r"先(?:不|别)(?:查|量|算|问|看)|不用(?:查|算|量|问|看)|不(?:用|需要)(?:这个|那个)|"
                     r"算了[。！!]?$|撤(?:销|回)|别管")
HARD_NO=re.compile(r"都(?:要|想|发|回答|列)|两(?:个|项|条).*(?:都|一起|或者|随便)|分别|到底(?:第|哪)|"
                  r"随便(?:那|一)(?:个|项)|说的是哪|哪个(?:才|是|都)|(?:先|现在)说一个")
SIDE_QUESTION=re.compile(r"(?:运费|邮费|配送|快递|折扣|发票|优惠券|积分|照片|实拍|图片|库存|能否发货|当天送到|"
                         r"到货|有货|补货|几种颜色|断货|送到|包邮|换货|退货)")


def family_flags(text):
    return bool(FIRST.search(text)),bool(LATEST.search(text)),bool(CORRECT.search(text))


def mode(text):
    now=strip_turn(text)
    if not now or scope_break(now) or HARD_NO.search(now) or conflicts(now):
        return None
    first,latest,correction=family_flags(now)
    if ORDINAL.search(now):
        return "ordinal"
    if not (first or latest or correction):
        return None
    if not REFERENCE.search(now) and not FOLLOWUP.fullmatch(now):
        return None
    if ASK.search(now) and (re.search(r"(?:多[宽高深厚重长]|多少|几(?:毫米|厘米))",now)
                           and not re.search(r"是多少|大概多少|数多少|多少来着|那句|的那个|后来问的",now)):
        return None
    if CORRECTION_SPAN.search(now) and not CORRECTED_REFERENCE.search(now) and not first and not re.search(r"那句|后面问|后来问",now):
        return None
    return "correction" if correction else "first" if first else "latest"


def review_mode(text):
    if selected:=mode(text):
        return "latest" if selected=="ordinal" else selected
    if CORRECT.search(text):
        return "correction"
    if FIRST.search(text):
        return "first"
    if LATEST.search(text):
        return "latest"
    return None


def scope_break(text):
    return bool(SCOPE_BREAK.search(text) or SCOPE_BARRIER.search(text) or source_action(text)[0]!="keep")


def question_span(text):
    match=CORRECTION_SPAN.search(strip_turn(text))
    return strip_turn(match[1] if match else text)


def is_question(text):
    if scope_break(text) or FILLER.fullmatch(strip_turn(text)) or CANCELLED.search(text):
        return False
    snippet=question_span(text)
    if not snippet or mode(snippet) or conflicts(snippet) or HARD_NO.search(snippet):
        return False
    if SIDE_QUESTION.search(snippet) and not re.search(r"尺寸|电池|重量|长度|厚度|高度|安装孔|配件|尺码|含量",snippet):
        return False
    return bool(ASK.search(snippet) or "？" in text or "?" in text
                or re.search(r"想(?:问|知道|核对)|能否|多占|空档|参数|留出|容得下|留缝|进去|相隔|余量",snippet))


def candidates(turns):
    start=0
    for i,text in enumerate(turns[:-1]):
        if scope_break(text):
            start=i+1
    if start and mode(turns[-1])=="first":
        return []
    eligible=[]
    for i in range(start,len(turns)-1):
        if is_question(turns[i]):
            eligible.append(i)
    return eligible


def hashed(text):
    text=re.sub(r"[^\u3400-\u9fffa-z0-9]","",text.casefold())
    bins=[0.]*BUCKETS
    for n in (1,2):
        for i in range(len(text)-n+1):
            key=ord(text[i]) if n==1 else ord(text[i])*131+ord(text[i+1])
            bins[key%BUCKETS]+=1.
    length=math.sqrt(math.fsum(x*x for x in bins)) or 1.
    return [x/length for x in bins]


def features(turns, eligible, index, current_mode):
    now=turns[-1]
    mode_flags=[float(current_mode==x) for x in ("first","latest","correction")]
    if index is None:
        return mode_flags+[1.,0.,0.,0.,0.,0.,0.,0.,0.,0.,float(not eligible),0.,0.,0.,0.,0.,0.,0.]+hashed(now)+[0.]*BUCKETS
    position=eligible.index(index)
    text=turns[index]
    span=question_span(text)
    correction=bool(CORRECTION_SPAN.search(strip_turn(text)) or re.search(r"改问|转问|改查|换问|我想换",text))
    ordered=[i for i in eligible if CORRECTION_SPAN.search(strip_turn(turns[i]))]
    return mode_flags+[0.,float(position==0),float(position==len(eligible)-1),float(correction),
                       float(bool(ordered) and index==ordered[-1]),float(ASK.search(span) is not None),
                       float(bool(NONSPEC.search(span))),float(bool(re.search(r"最[前后左右]|空(?:间|位)|能(?:否|不能|不能够)|净|相隔",span))),
                       (len(turns)-2-index)/12,position/max(1,len(eligible)-1),0.,
                       float(bool(re.search(r"还是|原先|一开始|第一|起初",text))),
                       float(bool(re.search(r"？|\?",text))),float(bool(re.search(r"顺便|另外|还有一件|再问个",text))),
                       float(bool(re.search(r"临时|岔开|插问|另问|先插",text))),float(len(span)>18.),
                       *overlap(now,span)]+hashed(now)+hashed(span)


def overlap(current, span):
    def fragments(text,n):
        text=re.sub(r"[^\u3400-\u9fff]","",text)
        return {text[i:i+n] for i in range(len(text)-n+1)}
    return [len(fragments(current,n)&fragments(span,n))/max(4,len(fragments(span,n))) for n in (2,3)]


@lru_cache(maxsize=1)
def parameters():
    path=HERE/"anchor-weights.json"
    if not path.is_file():
        return None
    model=json.loads(path.read_bytes())
    if model["format"]!=1:
        raise ValueError("Unsupported dialogue ranker format")
    return model


def score(vector, model):
    hidden=[math.tanh(base+math.fsum(w*x for w,x in zip(row,vector,strict=True)))
            for base,row in zip(model["bias"],model["hidden"],strict=True)]
    return model["out_bias"]+math.fsum(w*x for w,x in zip(model["output"],hidden,strict=True))


def scored_reference(turns, model):
    """Return the candidate before numeric calibration and its confidence and margin."""
    current=mode(turns[-1])
    if not current:
        return None,"direct",0.,0.
    eligible=candidates(turns)
    if not eligible:
        return None,"uncertain",0.,0.
    if current=="ordinal":
        key=ORDINAL.search(strip_turn(turns[-1]))[1]
        index=(int(key) if key.isascii() else "一二三四五六七八九".index(key)+1)-1
        if index in eligible:
            return index,"resolved",1.,math.inf
        return None,"uncertain",0.,0.
    if not model:
        return None,"uncertain",0.,0.
    options=[None,*eligible]
    # Stop at the newest scope change and require a real correction for that reference.
    if current=="correction":
        scope_start=max((i+1 for i,turn in enumerate(turns[:-1]) if scope_break(turn)),default=0)
        marks=[i for i in range(scope_start,len(turns)-1) if CORRECTION_SPAN.search(strip_turn(turns[i]))]
        if marks:
            if marks[-1] not in eligible:
                return None,"uncertain",0.,0.
            options=[None,marks[-1]]
        else:
            options=[None,*[i for i in eligible if overlap(turns[-1],question_span(turns[i]))[0]>.08]]
    if current=="latest" and max((len(turns)-2-i for i in eligible),default=0)>0:
        # A new spec after an explicitly cancelled interval cannot refer backwards past it.
        for i in range(eligible[-1]+1,len(turns)-1):
            if CANCELLED.search(turns[i]):
                return None,"uncertain",0.,0.
    scored=sorted(((score(features(turns,eligible,i,current),model),i) for i in options),key=lambda pair:-pair[0])
    best,position=scored[0]
    if position is None or len(scored)<2:
        return None,"uncertain",0.,0.
    if current in ("first","latest"):
        edge=eligible[0] if current=="first" else eligible[-1]
        if position!=edge:
            return None,"uncertain",0.,0.
        outside=turns[:edge] if current=="first" else turns[edge+1:-1]
        if any(ASK.search(turn) and conflicts(turn) and not SIDE_QUESTION.search(turn) for turn in outside):
            return None,"uncertain",0.,0.
    confidence=1/math.fsum(math.exp(value-best) for value,_ in scored)
    return position,"resolved",confidence,best-scored[1][0]


def resolve(turns, model=None):
    """Return the selected historical index and a status. No catalogue value is generated."""
    model=model if model is not None else parameters()
    position,reason,p,margin=scored_reference(turns,model)
    if position is None:
        return None,reason
    if reason=="resolved" and p==1 and math.isinf(margin):
        return position,reason
    if p<model["confidence"] or margin<model["margin"]:
        return None,"uncertain"
    return position,"resolved"


def choices(turns, model=None, limit=6):
    """Offer literal historical questions. Selection still belongs to the customer."""
    current=mode(turns[-1])
    if not current:
        return []
    eligible=candidates(turns)
    if current in ("first","ordinal"):
        return eligible[:limit]
    model=model if model is not None else parameters()
    if model:
        rank=sorted(eligible,key=lambda i:(-score(features(turns,eligible,i,current),model),-i))
    else:
        rank=list(reversed(eligible))
    return rank[:limit]


def review_choices(history, reference=""):
    """List selectable customer turns from the latest applicable conversational segment."""
    start=max((i+1 for i,turn in enumerate(history) if scope_break(turn)),default=0)
    result=[]
    seen=set()
    for i in reversed(range(start,len(history))):
        turn=history[i]
        span=question_span(turn)
        if not span or span in seen or mode(span) or FILLER.fullmatch(span):
            continue
        if SIDE_QUESTION.search(span) and not re.search(r"尺寸|电池|重量|长度|厚度|高度|安装孔|配件|尺码|含量",span):
            continue
        if not (ASK.search(span) or "？" in turn or "?" in turn or CORRECTION_SPAN.search(strip_turn(turn))
                or re.search(r"想(?:问|知道|核对)|能否|多占|空档|参数|留出|容得下|留缝|进去|相隔|余量|重量",span)):
            continue
        seen.add(span)
        result.append((i,span))
    return list(reversed(result)) if review_mode(reference)=="first" else result
