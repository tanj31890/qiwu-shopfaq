"""Declared sales packaging for the simulated quantity calculator."""


ITEMS=(
    ("熙浦除尘静电纸","家清","原封零售盒",("盒","袋","张"),
     (("每盒内袋数",3,"外盒包含的原封内袋数"),("每袋纸张数",12,"内袋内可独立撕取的纸张数"))),
    ("鹿卷彩色木工垫片","五金","单袋销售",("袋","片"),
     (("每袋垫片数",8,"一只销售袋内的实物垫片数"),)),
    ("铃岑猫抓板替换芯","宠物","三片套装",("套","片"),
     (("每套芯片数",3,"一套包装内可独立替换的芯片数量"),)),
    ("桐矶茶点小袋盒","食品","原封盒装",("盒","袋"),
     (("每盒小袋数",15,"这一盒内独立封口的小袋数量"),)),
    ("南坡泥塑工具海绵","手工","整包销售",("包","件"),
     (("每包海绵件数",5,"每包可以单独使用的海绵数"),)),
    ("缇岫工具收纳标签","办公","整盒销售",("盒","卷","张"),
     (("每盒标签卷数",4,"外盒内包含的标签卷数"),("每卷标签张数",20,"一卷可撕取的标签数"))),
    ("团碌展架插接铜扣","展示五金","卡扣原封匣",("匣","枚"),
     (("每匣铜扣数",7,"一匣内可独立安装的铜扣"),)),
    ("亭青模型底座固定珠","手作模型","整联销售",("联","包","颗"),
     (("每联小包数",3,"一联零售封签包含的小包数"),("每包固定珠数",2,"每一小包中可独立使用的固定珠数"))),
)


def documents():
    rows=[]
    for index,(product,category,condition,units,definitions) in enumerate(ITEMS,71):
        source=product+"零售包装原件"
        fields={name:dict(value=count,unit="count",display_unit=units[i+1])
                for i,(name,count,_) in enumerate(definitions)}
        roles={name:(product,meaning,name) for name,_,meaning in definitions}
        names=[name for name,_,_ in definitions]
        paths=[dict(fields=names[:i],units=list(units[:i+1]),sale_unit=units[0],required_unit=units[i])
               for i in range(1,len(units))]
        rows.append(dict(id=f"SIM-PLUS-{index:03}",product=product,category=category,condition=condition,
            source=source,title=source,status="active",fields=fields,roles=roles,purchase_paths=paths))
    return tuple(rows)
