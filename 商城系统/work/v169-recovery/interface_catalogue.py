"""Typed interface examples for the simulated compatibility counter."""


ROWS=(
    ("溪斛替换万向脚座","家具","金属插杆 R2","part","stem",
     {"interface":("接口","SL8","code"),"diameter":("插杆直径",8,"mm"),"pitch":("螺距","1.25","mm")},
     [("溪斛工作推车","新座架 R2")]),
    ("溪斛工作推车","家具","新座架 R2","target","stem",
     {"interface":("接口","SL8","code"),"diameter":("套座内径","0.8","cm"),"pitch":("内牙螺距","1.25","mm")},None),
    ("溪斛工作推车","家具","旧座架 R1","target","stem",
     {"interface":("接口","SL8","code"),"diameter":("套座内径",8,"mm"),"pitch":("内牙螺距",1,"mm")},None),
    ("桐寮剪贴收纳底车","办公","盘座 P1","target","stem",
     {"interface":("接口","SL8","code"),"diameter":("套座内径",8,"mm"),"pitch":("内牙螺距","1.25","mm")},None),
    ("雨杭展架双扣转接块","展示五金","双舌短码","part","rail",
     {"interface":("接口","UP20","code"),"retainer":("锁止","双舌","code"),"width":("插片净宽",20,"mm")},
     [("芒祺标签陈列轨","双舌轨")]),
    ("芒祺标签陈列轨","展示五金","双舌轨","target","rail",
     {"interface":("接口","UP20","code"),"retainer":("限位扣","双舌","code"),"width":("插口净宽","2.1","cm")},None),
)


def documents():
    docs=[]
    for index,(product,category,condition,role,family,definitions,declared) in enumerate(ROWS,79):
        source=product+condition+"接口原件"
        fields={field:dict(value=value,unit=unit) for field,value,unit in definitions.values()}
        role_cards={field:(product,field,field) for field in fields}
        profile=dict(role=role,family=family,authority="maker",axes={axis:value[0] for axis,value in definitions.items()})
        if family=="rail":
            profile["relations"]={"width":"at_most"}
        if declared is not None:
            profile["declared_targets"]=[dict(product=name,condition=variant) for name,variant in declared]
        docs.append(dict(id=f"SIM-PLUS-{index:03}",product=product,category=category,condition=condition,
                         source=source,title=source,status="active",fields=fields,roles=role_cards,
                         interface_profile=profile))
    return tuple(docs)
