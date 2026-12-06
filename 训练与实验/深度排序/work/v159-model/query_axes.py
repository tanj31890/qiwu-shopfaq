"""Extract only explicit contrastive measurement cues from the current request."""

from collections import defaultdict
import re


QUERY = {
    'front': r'正视图|正面视角|正面投影|从(?:正前方|正面)看|站在(?:它的?)?(?:正前方|正面|前面)看|正前方看',
    'contact': r'贴合(?:带|区|范围|宽度|面)|贴墙(?:接触|范围|区域)|接触(?:带|区|面|印迹)|安装背面|跟?(?:桌子|台板)真正挨着|搁到.{0,8}(?:脚|支脚)',
    'inside': r'内壁(?:之间|到内壁)|净(?:空|宽|高|孔)|孔(?:内|里|壁)|内侧(?:之间|开口)|穿过(?:这个|那个|中间的)?(?:圆孔|开口)',
    'outside': r'最外(?:缘|轮廓|侧|沿)|外包络|外轮廓|两侧外缘|整个外边',
    'folded': r'折叠(?:后|时|状态|收纳)|合拢(?:后|时|状态)|收起来(?:后|时)|收拢(?:后|时|状态)|完全缩回|全部推进去以后',
    'deployed': r'展开(?:后|时|状态)|打开(?:后|时|状态)|完全伸出|完全展开|杆节.{0,6}拉到(?:底|尽头)',
    'loaded': r'(?<!未)(?<!无)加载(?:后|时|状态)|承载(?:时|状态)|装满(?:后|时)|满载',
    'unloaded': r'空载|无载荷|未加载|空盒(?:时|状态)|没有(?:任何)?负载',
    'width': r'多宽|宽度|横向跨度',
    'thickness': r'多厚|厚度',
    'height': r'多高|高度',
    'depth': r'多深|深度',
    'diameter': r'直径|内径|外径|孔径',
    'length': r'多长|总长|全长|轴向长度',
    'opening': r'上口|槽口|口沿|上方那一圈',
    'bottom': r'底段|底腔|槽底成型',
}
CATALOGUE = {
    **QUERY,
    'front': QUERY['front']+r'|正面外(?:轮廓|缘)|投影总宽',
    'contact': QUERY['contact']+r'|与.{0,6}贴合|与.{0,6}接触|支脚.{0,4}边缘',
    'inside': QUERY['inside']+r'|内径|内边界',
    'outside': QUERY['outside']+r'|外径|外边界',
    'folded': QUERY['folded']+r'|折叠|收拢|合拢',
    'deployed': QUERY['deployed']+r'|展开|打开',
    'loaded': QUERY['loaded'],
    'width': QUERY['width']+r'|总宽|净宽|内宽|外宽|横径|横向(?:最大|接触)?(?:投影|范围)|侧向跨距',
}
AXIS = {'front':'reference','contact':'reference','inside':'boundary','outside':'boundary',
        'folded':'position','deployed':'position','loaded':'load','unloaded':'load',
        'width':'quantity','height':'quantity','depth':'quantity','thickness':'quantity','diameter':'quantity',
        'length':'quantity','opening':'section','bottom':'section'}
CLAUSE = re.compile(r'[。！？!?；;，,]|而是|但现在|改问|改查|这次(?:我)?(?:只|要)?问')
NEGATIVE = re.compile(r'不是|不问|不要|不看|不算|不必|没问|别(?:算|问|查|把|按)|排除|无需')
PASSIVE = re.compile(r'例如|举例|仅作|只是说法|只作对照|旧单|有人问|无所谓')
UNCOMMITTED = re.compile(r'还没(?:定|决定)|不确定采用|都可以|二选一|或(?:者)?是|哪个(?:都|合适)')


def matched(text, rules):
    return {kind for kind, rule in rules.items() if re.search(rule,text)}


def profile(turns, fields):
    # The older context remains available to the evidence gate. This step uses only the latest intent.
    text = turns[-1]
    field_names = '|'.join(re.escape(name) for name in sorted(fields,key=len,reverse=True))
    if field_names:
        text = re.sub(field_names,'〔字段〕',text)
    positive,negative = defaultdict(set),defaultdict(set)
    unsettled = False
    for clause in CLAUSE.split(text):
        if PASSIVE.search(clause):
            continue
        if UNCOMMITTED.search(clause):
            unsettled |= bool(matched(clause,QUERY))
            continue
        target = negative if NEGATIVE.search(clause) and '无载荷' not in clause else positive
        for cue in matched(clause,QUERY):
            target[AXIS[cue]].add(cue)
    conflict = unsettled or any(len(v)>1 or v & negative[k] for k,v in positive.items())
    selected = {k:next(iter(v)) for k,v in positive.items() if len(v)==1 and not v & negative[k]}
    return selected,conflict


def field_profile(info):
    values = '。'.join(str(x) for x in info.values())
    axes = defaultdict(set)
    for term in matched(values,CATALOGUE):
        axes[AXIS[term]].add(term)
    return axes


def compatibility(turns, roles):
    explicit,conflict = profile(turns,roles)
    status = {}
    for key, description in roles.items():
        known = field_profile(description)
        mismatch = any(known[axis] and value not in known[axis] for axis,value in explicit.items())
        agreement = sum(known[axis]=={value} for axis,value in explicit.items())
        status[key] = (agreement,mismatch)
    return status,conflict
