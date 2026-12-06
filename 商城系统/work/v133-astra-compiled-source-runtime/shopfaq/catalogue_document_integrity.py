"""Final check of explicitly requested archive issue and market for each citation."""
import re
from unicodedata import normalize
from catalogue_question_positions import positions
from catalogue_record import REGIONS, requested_record
from inquiry_parts import active_customer_text
from product_guidance import norm
from public_scope_shadow import admitted_public_turns

YEARS=re.compile(r"(?<![\dA-Za-z])([1-9]\d{3})\s*年?\s*(?:(修订|修正|修编|增订|修订印刷)\s*)?(?:版本|版|年刊)(?!号)")
REVISION=re.compile(r"(?:文档版本号|资料版本号|版本号|修订号|修订编号|资料版号|document\s+revision|revision\s+(?:no\.?|code))"
                    r"\s*[:：#]?\s*([a-z0-9]+(?:[._-][a-z0-9]+)*)",re.I)
NUMBERED=re.compile(r"第\s*([1-9]\d{0,2})\s*(?:次修订版|版)")
MARKET=re.compile(r"("+"|".join(re.escape(k) for k in sorted(REGIONS,key=len,reverse=True) if len(k)>1)
                  +r")\s*(?:市场|地区|版(?:本)?|官网|站点)")
SCOPES=re.compile(r"第\s*([一二三四五六七八1-8])\s*(?:个)?(?:问题|问|项|条)|([前后])一(?:个问题|问|项)")
GLOBAL=re.compile(r"两[项问]|各项|全部|所有|都按|均按|一律|统一")
RESET=re.compile(r"(?:不限|不限定|取消|撤回|作废|不再限定)(?:刚才|之前|原来|那条|这条|对|的)?(?:资料|文档|来源)?"
                 r"(?:的)?(?:版次|版本|年份|地区|市场)(?:限制|要求)?|(?:版本|版次|年份|地区|市场)(?:要求|限制)?(?:取消|作废|不限|撤回)")
RETIRED=re.compile(r"撤回|作废|取消(?:刚才|之前|原来)|不是要查|不再查|不再看")
EXCLUDE=re.compile(r"(?:不用|不要用|不采用|别用|排除|禁止使用|不按)[^，,。；;？?]{0,12}$")
CHUNKS=re.compile(r"[^，,。；;！？?!\n]+")

def code(v):return normalize("NFKC",str(v or "")).strip().casefold()

def selector(text):
    picks=[]
    for m in YEARS.finditer(text):
        picks.append(("revised_year" if m[2] else "year",m[1],bool(EXCLUDE.search(text[:m.start()]))))
    for rx,axis in ((REVISION,"revision"),(NUMBERED,"revision"),(MARKET,"region")):
        for m in rx.finditer(text):
            value=REGIONS[m[1]] if axis=="region" else code(m[1])
            picks.append((axis,value,bool(EXCLUDE.search(text[:m.start()]))))
    # Source-language selectors with an existing, explicit issuer/region/year
    # requirement have the same meaning when a legacy renderer made the answer.
    parsed=requested_record(text)
    picks.extend((k,v,False) for k,v in parsed.required if k in {"year","quarter","month","region","revision"})
    return list(dict.fromkeys(picks))

def marked(text):
    return bool(YEARS.search(text) or REVISION.search(text) or NUMBERED.search(text) or MARKET.search(text) or RESET.search(text)
                or any(key in {"year","quarter","month"} for key,_ in requested_record(text).required))

def requests(catalogue,segments,sku,ordinal):
    constraints={}
    for text in segments:
        active=active_customer_text(text)
        # Keep explicitly chosen quoted document titles; the existing
        # conversation parser has already separated inactive requests.
        target=set()
        target_products=set()
        for m in CHUNKS.finditer(active):
            part=m[0]
            ordinals={int(s[1]) if s[1] and s[1].isdigit() else "一二三四五六七八".index(s[1])+1 if s[1]
                      else (1 if s[2]=="前" else 2) for s in SCOPES.finditer(part)}
            if ordinals:target=ordinals
            if GLOBAL.search(part):target=set()
            normalized=norm(part)
            mentions=catalogue._dialogue_mentions(normalized)
            names={i for _,_,ids in mentions for i in ids}
            if names:target_products=names
            if target and ordinal and ordinal not in target or target_products and sku not in target_products:continue
            # A year or a market inside the *registered product name* belongs
            # to the catalogue owner, not automatically to its publication.
            for left,right,_ in reversed(mentions):
                normalized=normalized[:left]+" "*(right-left)+normalized[right:]
            part=normalized
            if RESET.search(part):
                for axis in tuple(constraints):
                    if axis in {"year","quarter","month","revised_year","revision"} and re.search(r"版本|版次|年份",part):constraints.pop(axis)
                    elif axis=="region" and re.search(r"地区|市场",part):constraints.pop(axis)
            picks=selector(part)
            if not picks:continue
            if RETIRED.search(part):
                for axis,val,_ in picks:
                    if any(v==val for v,_ in constraints.get(axis,())):constraints.pop(axis)
                continue
            by_axis={}
            for axis,val,excluded in picks:by_axis.setdefault(axis,[]).append((val,excluded))
            constraints.update(by_axis)
    return constraints

def permits(record,constraints):
    for axis,values in constraints.items():
        actual=code(record.year if axis in {"year","revised_year"} else getattr(record,axis))
        if not actual or axis=="revised_year" and not record.revision:return False
        for value,excluded in values:
            if (actual==value)==excluded:return False
    return True

def final_document_check(judge,commerce,route,payload,reply):
    from catalogue_precision import compatible, marked as precision_marked, requested as requested_precision
    catalogue=judge.catalogue
    admitted=admitted_public_turns(catalogue,route,payload)
    if not admitted:return reply
    turns,_=admitted
    document_requested=any(marked(t) for t in turns)
    precision_requested=any(precision_marked(t) for t in turns)
    if not (document_requested or precision_requested):return reply
    old=reply.get("parts") or [reply]
    layout=positions(turns,combine_axes=judge.quantity_source,project_pairs=judge.frames is not None)
    aligned=len(layout)==len(old)
    changed=False
    checked=[]
    for index,part in enumerate(old):
        rows=[catalogue.docs.get(c["id"][7:]) for c in part.get("citations",[]) if c["id"].startswith("PUBLIC/")]
        if not rows:
            checked.append(part);continue
        if aligned:
            cell=layout[index]
            segments=[*turns[:-1],*(turns[-1][a:b] for a,b in cell.premises),turns[-1][slice(*cell.host)]]
        else:segments=turns
        allowed=True
        missing="source_record"
        for row in rows:
            if row is None:allowed=False;break
            if document_requested:
                scope=requests(catalogue,segments,row["product_id"],index+1 if aligned else None)
                if not permits(catalogue.catalogue_records[row["id"]],scope):allowed=False;break
            if precision_requested:
                precision,target=requested_precision(catalogue,row,turns,layout if aligned else (),index)
                if not compatible(catalogue,row,precision,target):
                    missing="source_precision"
                    allowed=False
                    break
        if allowed:checked.append(part);continue
        changed=True
        message=("原厂资料未给出符合所要求精度的数值。" if missing=="source_precision" else
                 "缺少能核对所指定地区或出版版次的原厂资料。")
        denied=catalogue._reply("uncovered",message,missing=[missing])
        if "span" in part:denied["span"]=part["span"]
        checked.append(denied)
    if not changed:return reply
    out=commerce._public_catalogue_response(dict(facts={},parts=checked))
    if route=="/api/commerce/knowledge":out.update(decision="multi_scope" if len(checked)>1 else "uncovered",strategy="rules")
    return out
