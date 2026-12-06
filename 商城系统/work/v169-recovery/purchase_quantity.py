"""Compute whole sales units from an explicitly published packaging chain."""


def claim(key,status,refs=(),value=None):
    return dict(key=key,status=status,value=value,citations=sorted(set(refs)))


def exact_json(number):
    return number if number<=9_007_199_254_740_991 else str(number)


def execute(catalogue,job,normalize,explain=False):
    required={"key","op","product","condition","fields","required_count","required_unit"}
    key=job["key"]
    if (set(job)!=required or not all(type(job[name]) is str and 1<=len(job[name].strip())<=120
                                    for name in ("product","condition","required_unit"))
            or type(job["fields"]) is not list or not 1<=len(job["fields"])<=2
            or not all(type(name) is str and 1<=len(name.strip())<=120 for name in job["fields"])
            or len(set(job["fields"]))!=len(job["fields"])
            or type(job["required_count"]) is not int or not 1<=job["required_count"]<=10**9):
        return claim(key,"invalid")
    fields=job["fields"]
    applicable=[row for row in catalogue if row["status"]=="active"
                and row["product"]==job["product"] and row["condition"]==job["condition"]]
    observations={name:[] for name in fields}
    declarations=[]
    for row in applicable:
        paths=[path for path in row.get("purchase_paths",[]) if path["fields"]==fields]
        if paths:
            declarations.append((row,paths))
    refs={row["id"] for row,_ in declarations}
    if not declarations:
        return claim(key,"missing")
    routes={(path["sale_unit"],path["required_unit"],tuple(path["units"]))
            for _,paths in declarations for path in paths}
    if len(routes)!=1:
        return claim(key,"conflict",refs)
    sale_unit,target_unit,units=next(iter(routes))
    if (target_unit!=job["required_unit"] or len(units)!=len(fields)+1 or units[0]!=sale_unit
            or units[-1]!=target_unit or len(set(units))!=len(units)):
        return claim(key,"invalid")
    exact_docs=[row for row,_ in declarations if all(name in row["fields"] for name in fields)]
    if not exact_docs:
        return claim(key,"missing",refs)
    refs={row["id"] for row in exact_docs}
    try:
        for row in exact_docs:
            for name in fields:
                observations[name].append((row,normalize(row["fields"][name])))
    except (ValueError,KeyError,TypeError):
        return claim(key,"invalid")
    if any(len({value for _,value in items})>1 for items in observations.values()):
        return claim(key,"conflict",refs)
    rows=[]
    per_sale=1
    for index,name in enumerate(fields):
        kind,count=observations[name][0][1]
        if kind!="count" or count<=0:
            return claim(key,"invalid")
        if any(row["fields"][name].get("display_unit")!=units[index+1] for row,_ in observations[name]):
            return claim(key,"conflict",refs)
        per_sale*=count
        originals=[dict(id=row["id"],title=row["title"],count=row["fields"][name]["value"])
                   for row,_ in observations[name]]
        rows.append(dict(field=name,outer=units[index],inner=units[index+1],count=count,originals=originals))
    need=job["required_count"]
    total=(need+per_sale-1)//per_sale
    result=claim(key,"answered",refs,total)
    if explain:
        result["purchase"]=dict(sale_unit=sale_unit,required_unit=target_unit,required=need,
                per_sale=exact_json(per_sale),minimum=total,supplied=exact_json(total*per_sale),
                extra=exact_json(total*per_sale-need),steps=rows)
    return result
