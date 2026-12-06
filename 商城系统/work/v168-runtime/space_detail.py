"""Evaluate upright envelope measurements and return an auditable explanation."""


AXES=("width","height","depth")


def millimetres(value):
    return int(value) if value==int(value) else format(value.normalize(),"f")


def evaluate(evidence, allowances, clear, rotate):
    orientations=[("upright",AXES)]
    if rotate:
        orientations.append(("upright_rotated",("depth","height","width")))
    results=[]
    rejected=[]
    for code,mapping in orientations:
        blockers=set()
        measurements=[]
        for item_axis,space_axis in zip(mapping,AXES,strict=True):
            state,value,refs=evidence[item_axis]
            limit=allowances[space_axis]
            actual=None if state!="answered" else value[1]
            remaining=None if actual is None else limit-actual-clear
            if remaining is not None and remaining<0:
                blockers.update(refs)
            measurements.append(dict(space_axis=space_axis,product_axis=item_axis,
                 state=state,product_mm=millimetres(actual) if actual is not None else None,
                 opening_mm=millimetres(limit),
                 remaining_mm=millimetres(remaining) if remaining is not None else None,citations=sorted(refs)))
        state="blocked" if blockers else "unverified" if any(row["state"]!="answered" for row in measurements) else "fits"
        rejected.append(blockers)
        results.append(dict(orientation=code,state=state,measurements=measurements))
    detail=dict(clearance_each_side_mm=millimetres(clear/2),orientations=results)
    if all(rejected):
        return "answered",False,set().union(*rejected),detail
    conflicts=[refs for state,_,refs in evidence.values() if state=="conflict"]
    if conflicts:
        return "conflict",None,set().union(*conflicts),detail
    refs=set().union(*(refs for _,_,refs in evidence.values()))
    if any(state=="missing" for state,_,_ in evidence.values()):
        return "missing",None,refs,detail
    return "answered",True,refs,detail
