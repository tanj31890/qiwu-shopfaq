"""Ordered, bounded public questions with offsets in the unmodified buyer turns."""
from dataclasses import dataclass
import re

from inquiry_parts import STRONG_QUESTION, turn_spans
from public_scope_shadow import HARD, PIECES, ask_pointers, compact, fingerprint

VERSION="public-question-positions-1"
INTERROGATIVE=re.compile(r"什么|哪(?:一)?[个款种项类]|(?:多[高宽深重沉长厚大])|[吗么]$|几[\u4e00-\u9fff]")
INTRO=re.compile(r"^(?:(?:还有|另外|再问|然后)(?:请问)?|请问)\s*")
DISTRIBUTE=re.compile(r"(?:分别|各自|各)(?:都|又)?(?:是|为|有|要|多|几|什么|多少|怎么(?:标|写|列)|如何(?:标|写|列))")
LIST=re.compile(r"、|以及|和|与")
CONDITION=re.compile(r"不含|包括|包含|一起|合计|总共|装上|不装|加上|去掉")
MEASUREMENT_AXES=re.compile(r"[^，,、]{0,65}?(?P<axes>[宽高深](?:度)?(?:[、，,及与和][宽高深](?:度)?){2})(?:的)?"
                            r"(?:分别|各自|各)?(?:为|是|有)?(?:多少|多大|几毫米|几厘米|几英寸)")
PACKING_PAIR=re.compile(r"(?P<op>(?:(?:原厂|标准|随机|盒内|套装(?:中|内|里)?|原包装(?:中|内|里)?)(?:的)?){0,2}"
                        r"(?:是否)?(?:附带|随附|包含|包括|配有))\s*"
                        r"(?P<a>[\w -]{1,24}?)(?:和|与|以及|及|、)(?P<b>[\w -]{1,24}?)(?:吗|么|呢)?")
ITEM_COUNT_ID=re.compile(r"(?P<a>[^、，,。？?]{2,48}?(?:几|多少)(?:个|块|件|台|只|支|把|套|片|双|枚))"
                         r"[、，,](?P<b>(?:(?:它|该配件|这个|这种)(?:的)?)?(?:原厂)?(?:型号|料号|编号|货号)(?:是(?:什么|哪款)|呢|多少))")
COUNT_PHRASE=re.compile(r"(?:有)?(?:几|多少)(?:个|块|件|台|只|支|把|套|片|双|枚|根|条|口)\s*[^、，,。？?]{1,48}")
PAIR_AMBIGUITY=re.compile(r"不含|不带|不算|排除|除外|除了|另算|加起来|一起|合计|总共|二者|两者|"
                          r"如果|除非|前提|只有|或者|还是|是否需要|需要|不确定|取消|改问|改成")
PAIR_NON_ITEM=re.compile(r"和|与|及|、|重量|净重|尺寸|体积|转速|兼容|适配|价格|数量")

def trimmed(text,a,b):
    while a<b and text[a].isspace():a+=1
    while a<b and text[b-1].isspace():b-=1
    return a,b

@dataclass(frozen=True)
class Question:
    target: tuple
    predicate: tuple
    host: tuple
    premises: tuple

    def public(self):
        return dict(target=self.target,predicate=self.predicate,host=self.host,premises=self.premises)


def projected_pair(raw,a,b,prior,retired):
    host=(a,b)
    if PAIR_AMBIGUITY.search(raw,a,b) or retired(a,b):
        return ()
    packing=PACKING_PAIR.fullmatch(raw,a,b)
    if packing and not any(PAIR_NON_ITEM.search(packing[key]) or STRONG_QUESTION.search(packing[key])
                           for key in ("a","b")):
        first=(a,packing.end("a"))
        second=(packing.start("b"),b)
        op=packing.span("op")
        if not retired(*first) and not retired(*second):
            return Question(first,first,host,prior),Question(second,op,host,prior)
    item=ITEM_COUNT_ID.fullmatch(raw,a,b)
    if item:
        first,second=item.span("a"),item.span("b")
        if not retired(*first) and not retired(*second):
            return Question(first,first,host,prior),Question(second,second,host,prior)
    targets=[trimmed(raw,a+term.start(),a+term.end()) for term in re.finditer(r"[^、]+",raw[a:b])]
    if (2<=len(targets)<=4 and len(targets)==raw.count("、",a,b)+1
            and all(COUNT_PHRASE.fullmatch(raw,left,right) and not retired(left,right) for left,right in targets)):
        return tuple(Question(target,target,host,prior) for target in targets)
    return ()


def positions(turns, *, combine_axes=False, project_pairs=False):
    """Return one unit per attested request, or an empty plan when coverage is unsafe."""
    if not turns:return []
    raw=turns[-1];prior=[];items=[]
    inactive=[(s.start,s.end) for s in turn_spans(raw) if s.kind=="inactive"]
    def retired(a,b):return any(l<=a and b<=r for l,r in inactive)
    groups=list(HARD.finditer(raw))
    for index,hard in enumerate(groups):
        ha,hb=trimmed(raw,*hard.span())
        if ha==hb:continue
        # Read the punctuation from the original string; HARD omits it.
        question_mark=raw[hb:].lstrip().startswith(("?","？"))
        spans=[trimmed(raw,m.start(),m.end()) for m in PIECES.finditer(raw,ha,hb)]
        if not question_mark and index+1<len(groups) and not INTRO.match(raw[ha:hb]):
            prior.extend((a,b) for a,b in spans if a<b)
            continue
        measured=MEASUREMENT_AXES.fullmatch(raw[ha:hb]) if combine_axes and question_mark else None
        if measured and set(re.findall(r"[宽高深]",measured["axes"]))==set("宽高深") and not retired(ha,hb):
            items.append(Question((ha,hb),(ha,hb),(ha,hb),tuple(prior)))
            continue
        projected=projected_pair(raw,ha,hb,tuple(prior),retired) if project_pairs and question_mark else ()
        if projected:
            items.extend(projected)
            continue
        shared=None
        for a,b in spans:
            match=DISTRIBUTE.search(raw,a,b)
            if match and question_mark:
                left,right=ha,match.start()
                if not CONDITION.search(raw[left:right]) and LIST.search(raw,left,right):
                    targets=[];start=left
                    for sep in LIST.finditer(raw,left,right):
                        targets.append(trimmed(raw,start,sep.start()));start=sep.end()
                    while right>start and raw[right-1] in " ,，":right-=1
                    targets.append(trimmed(raw,start,right))
                    if 2<=len(targets)<=4 and all(l<r and not retired(l,r) and not re.search("[，,]",raw[l:r]) for l,r in targets):
                        shared=targets,(match.start(),b)
                break
        if shared:
            targets,predicate=shared
            for target in targets:items.append(Question(target,predicate,(ha,hb),tuple(prior)))
            continue
        for i,(a,b) in enumerate(spans):
            if a>=b:continue
            body=raw[a:b]
            if retired(a,b) and not (question_mark and i==len(spans)-1):
                prior.append((a,b));continue
            requested=STRONG_QUESTION.search(body) or INTERROGATIVE.search(body)
            if not requested and i==len(spans)-1 and any(q.host==(ha,hb) for q in items):
                # A trailing qualifier belongs to the whole comma group unless
                # its own object/field is independently resolved downstream.
                items=[Question(q.target,q.predicate,q.host,(*q.premises,(a,b))) if q.host==(ha,hb) else q for q in items]
                prior.append((a,b));continue
            if requested or (question_mark and i==len(spans)-1):
                intro=INTRO.match(body)
                left=a+intro.end() if intro else a
                if left>=b:return []
                items.append(Question((left,b),(left,b),(ha,hb),tuple(prior)))
            else:prior.append((a,b))
    if not 1<=len(items)<=8:return []
    required={span for q in items for span in (q.target,q.predicate,q.host,*q.premises)}
    return items if len(required)<=64 else []

def packet(turns, *, combine_axes=False, project_pairs=False):
    parts=positions(turns, combine_axes=combine_axes, project_pairs=project_pairs)
    required={span for q in parts for span in (q.target,q.predicate,q.host,*q.premises)}
    optional={(p["start"],p["end"]) for p in ask_pointers(turns)}-required
    pointers=required.union(sorted(optional)[:max(0,64-len(required))])
    return dict(schema=VERSION,turns_sha256=fingerprint(compact(turns)),turn=len(turns)-1,
                pointers=sorted(pointers),parts=[q.public() for q in parts])

def navigation(text,q,intervals):
    """Accept an indexed target or its connective wrapper, never a narrower question."""
    if q.target in intervals:return q.target
    matches=[]
    for start,end in intervals:
        if not (q.host[0]<=start<=q.target[0] and q.target[1]<=end<=q.host[1]+1):continue
        before=text[start:q.target[0]];after=text[q.target[1]:end]
        if (not before or INTRO.fullmatch(before)) and not after.strip(" ，,。；;！？?!\n"):
            matches.append((start,end))
    return matches[0] if len(matches)==1 else q.target
