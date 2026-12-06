"""Check an explicitly chosen component pair against published interface profiles."""


AXIS_NAMES={"interface":"接口代号","diameter":"标称直径","pitch":"螺距","retainer":"锁止形式","width":"接口净宽"}
AXIS_TYPES={"interface":"code","diameter":"length","pitch":"length","retainer":"code","width":"length"}


def claim(key,status,value=None,refs=(),detail=None,explain=False):
    answer=dict(key=key,status=status,value=value,citations=sorted(set(refs)))
    if explain and detail is not None:
        answer["interface_check"]=detail
    return answer


def execute(catalogue,job,normalized,explain=False):
    key=job["key"]
    if set(job)!={"key","op","part","target"}:
        return claim(key,"invalid")
    selections=(job["part"],job["target"])
    if any(type(choice) is not dict or set(choice)!={"product","condition"} or
           any(type(x) is not str or not 1<=len(x.strip())<=120 for x in choice.values())
           for choice in selections):
        return claim(key,"invalid")
    if selections[0]==selections[1]:
        return claim(key,"invalid")

    def records(choice,role):
        return [row for row in catalogue if row["status"]=="active" and row["product"]==choice["product"]
                and row["condition"]==choice["condition"] and row.get("interface_profile",{}).get("role")==role]

    sides=[records(choice,role) for choice,role in zip(selections,("part","target"),strict=True)]
    detail=dict(part=selections[0],target=selections[1],verdict="",checks=[],declaration_refs=[],rejection_refs=[])
    refs={row["id"] for group in sides for row in group}

    def finish(status,value,why):
        detail["verdict"]=why
        return claim(key,status,value,refs,detail,explain)

    if not all(sides):
        return finish("missing",None,"missing_profile")
    target_code=selections[1]
    maker=[row for row in sides[0] if row["interface_profile"].get("authority")=="maker"]
    allowed=[row["id"] for row in maker if target_code in row["interface_profile"].get("declared_targets",())]
    denied=[row["id"] for row in maker if target_code in row["interface_profile"].get("rejected_targets",())]
    detail["declaration_refs"]=allowed
    detail["rejection_refs"]=denied
    if allowed and denied:
        return finish("conflict",None,"declaration_conflict")
    families=[{row["interface_profile"]["family"] for row in group} for group in sides]
    if any(len(values)!=1 for values in families):
        return finish("conflict",None,"profile_conflict")
    if families[0]!=families[1]:
        if allowed:
            return finish("conflict",None,"declaration_conflict")
        return finish("answered",False,"different_interface_family")
    declared_sets=[{frozenset(row["interface_profile"]["axes"]) for row in group} for group in sides]
    if any(len(group)!=1 for group in declared_sets):
        return finish("conflict",None,"profile_conflict")
    if not declared_sets[0] or declared_sets[0]!=declared_sets[1] or not next(iter(declared_sets[0])):
        return finish("missing",None,"missing_profile")
    axes=next(iter(declared_sets[0]))
    for axis in sorted(axes):
        if axis not in AXIS_NAMES:
            return finish("invalid",None,"invalid_profile")
        values=[set(),set()]
        sources=[[],[]]
        relations={row["interface_profile"].get("relations",{}).get(axis,"equal") for group in sides for row in group}
        if len(relations)!=1:
            return finish("conflict",None,"profile_conflict")
        relation=next(iter(relations))
        if relation not in ("equal","at_most") or relation=="at_most" and AXIS_TYPES[axis]!="length":
            return finish("invalid",None,"invalid_profile")
        missing=False
        try:
            for i,group in enumerate(sides):
                for row in group:
                    field=row["interface_profile"]["axes"][axis]
                    if field not in row["fields"]:
                        missing=True
                        continue
                    data=row["fields"][field]
                    scaled=normalized(data)
                    if scaled[0]!=AXIS_TYPES[axis] or (scaled[0]=="length" and scaled[1]<=0):
                        return finish("invalid",None,"invalid_profile")
                    values[i].add(scaled)
                    sources[i].append(dict(id=row["id"],title=row["title"],field=field,value=data["value"],unit=data["unit"]))
        except (ValueError,KeyError,TypeError):
            return finish("invalid",None,"invalid_profile")
        if any(len(entries)>1 for entries in values):
            state="conflict"
        elif missing or any(not entries for entries in values):
            state="missing"
        elif relation=="at_most":
            state="within" if next(iter(values[0]))[1]<=next(iter(values[1]))[1] else "different"
        elif values[0]==values[1]:
            state="equal"
        else:
            state="different"
        detail["checks"].append(dict(axis=AXIS_NAMES[axis],state=state,relation=relation,part=sources[0],target=sources[1]))
    states={row["state"] for row in detail["checks"]}
    if "conflict" in states:
        return finish("conflict",None,"profile_conflict")
    if denied:
        return finish("answered",False,"published_exclusion")
    if "different" in states:
        if allowed:
            return finish("conflict",None,"declaration_conflict")
        return finish("answered",False,"different_axis")
    if "missing" in states:
        return finish("missing",None,"missing_profile")
    if not allowed:
        return finish("missing",None,"missing_declaration")
    return finish("answered",True,"published_pair")
