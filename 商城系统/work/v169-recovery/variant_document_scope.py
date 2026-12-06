"""Keep explicitly named variant references separate from selected-variant documents."""

import re
from unicodedata import normalize


SCOPE = re.compile(r"(?P<label>[^，,。；;？！?]{1,64}?)(?P<marker>(?:这|那)(?:一)?(?:款|件|双|套)|两款|两种规格)"
                   r"(?:的)?(?P<detail>[^，,。；;？！?]+)")
INTRO = re.compile(r"^(?:(?:请问|麻烦|帮我|我问的是|我说的是|我指的是|(?:我)?(?:想|要|只|就)(?:问|查|核对|看)|"
                   r"我想|而是|是|查一下|问一下|核对一下)\s*)+")
NEGATED = re.compile(r"^(?:我|先|就|暂时|这次)*(?:不是(?:问|查|看)?|不问|不查|不看|不要|不用|别(?:问|查|看|管))")
FACT = re.compile(r"材质|材料|面料|成分|内衬|外层|标签|吊牌|尺码|尺码表|尺寸|长宽|宽度|高度|厚度|长度|毫升|"
                  r"容量|包装|参数|配件|色号|颜色|清洁|保养|机洗|水洗|怎么洗|承重|重量|规格|用法")
OPAQUE = re.compile(r"[\w\u3400-\u9fff]{1,12}色|(?:浅|深|淡|烟|奶|藏|灰|暗|米|雾霾)[红橙黄绿青蓝紫粉黑白灰棕褐]|"
                    r"\d{1,3}(?:[.\-]\d{1,3})?码|大号|中号|小号|其[他它](?:颜色|尺码|规格)|另(?:一个|一种|一件)?(?:颜色|尺码|规格)")
SEPARATORS = re.compile(r"[\s、]+")
SCOPE_AXES = {"颜色", "尺码", "尺寸", "规格", "容量", "包装规格", "净含量", "型号", "版本"}


def folded(text):
    return re.sub(r"\s*/\s*", "/", normalize("NFKC", text).strip().casefold())


def aliases(options, labels):
    names = {}
    for row in options:
        for axis, value in row["attributes"].items():
            if axis not in SCOPE_AXES:
                continue
            translated = labels.get(axis, {}).get(value, value)
            local = {folded(value), folded(translated)}
            if axis == "尺码" and re.fullmatch(r"[0-9]{1,3}(?:[.\-][0-9]{1,3})?", value):
                local = {folded(value + "码"), folded(value + " 码"), folded("尺码" + value), folded("尺码 " + value)}
            elif axis == "颜色":
                local |= {label.removesuffix("色") for label in local if re.fullmatch(r"[红橙黄绿青蓝紫粉黑白灰棕褐]色", label)}
            for name in local - {""}:
                names.setdefault(name, set()).add((axis, value))
    return names


def constraints(label, names, ordered):
    matched={}
    rest=folded(INTRO.sub("",label)).removesuffix("的").rstrip()
    while rest:
        token=next((word for word in ordered if rest.startswith(word)), None)
        if not token or len(names[token])!=1:
            # Restrict an unmatched request to explicit option vocabulary.
            return {} if matched or OPAQUE.fullmatch(SEPARATORS.sub("",rest)) else None
        axis,value=next(iter(names[token]))
        if axis in matched and matched[axis]!=value:
            return {}
        matched[axis]=value
        rest=rest[len(token):].lstrip(" \t、")
    return matched or None


def resolve(current, options, filters):
    candidates=[row["id"] for row in options if all(row["attributes"].get(axis)==value for axis,value in filters.items())]
    if len(candidates)==1:
        return candidates[0]
    # Retain unmentioned dimensions only when that exact combination exists.
    target={**current["attributes"],**filters}
    exact=[row["id"] for row in options if row["attributes"]==target]
    return exact[0] if len(exact)==1 else None


def document_handoff(question, current, options, labels):
    mentions = [chunk for chunk in re.split(r"[，,。；;？！?]",question) if chunk.strip()]
    frames = [match for chunk in mentions if (match:=SCOPE.fullmatch(chunk.strip())) and FACT.search(match["detail"])
              and not NEGATED.match(match["label"].strip())]
    if not frames:
        return None
    names=aliases(options,labels)
    ordered=sorted(names,key=lambda name:(-len(name),name))
    targets=[]
    unresolved=False
    for frame in frames:
        label=INTRO.sub("",frame["label"])
        pair=frame["marker"] in ("两款","两种规格")
        specs=re.split(r"和|与|跟|及|、",label) if pair else [label]
        if pair and len(specs)!=2:
            unresolved=True
            continue
        for label in specs:
            filters=constraints(label,names,ordered)
            if filters is None and len(specs)==1:
                continue
            target=resolve(current,options,filters) if filters else None
            if target:
                if target not in targets:
                    targets.append(target)
            else:
                unresolved=True
    if unresolved or len(targets)>2:
        return {"message":"请先选择你要核对的具体规格，再查它的商品资料。"}
    if len(targets)==2:
        return {"message":"这条问题涉及两个规格，可以打开对比页核对各自的资料。", "offer_compare":targets}
    if targets and targets[0]!=current["id"]:
        return {"message":"你问的是另一规格。请确认切换后，再核对它的商品资料。",
                "offer_switch":{"sku":targets[0],"question":question}}
    return None
