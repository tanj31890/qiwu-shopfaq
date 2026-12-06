"""Versioned fixture sheets for the local simulated comparison counter."""


def sheet(id, product, condition, source, state, **fields):
    return dict(id=id, product=product, condition=condition, source=source, title=source,
                status=state, fields={k: dict(value=v, unit=u) for k, (v, u) in fields.items()})


def active(id, product, condition, source, **fields):
    return sheet(id, product, condition, source, 'active', **fields)


CATALOGUE = (
    active('SIM-TOTE-1', '晴屿折叠箱 45L', '展开', '店铺尺寸表', 外宽=(410, 'mm'), 外高=('34.5', 'cm')),
    active('SIM-TOTE-2', '晴屿折叠箱 45L', '展开', '包装标贴', 外宽=(41, 'cm'), 外高=(345, 'mm')),
    active('SIM-TOTE-3', '晴屿折叠箱 45L', '折叠', '店铺尺寸表', 外宽=(410, 'mm'), 外高=(85, 'mm')),
    active('SIM-TOTE-4', '晴屿折叠箱 38L', '展开', '店铺尺寸表', 外宽=(380, 'mm'), 外高=(310, 'mm')),
    active('SIM-ROLL-1', '霁木脚轮 R2', '现款', '配件清单', 接口=('M8', 'code'), 每袋件数=(2, 'count'), 每盒袋数=(3, 'count')),
    active('SIM-RACK-1', '霁木层架 T4', '现款', '装配说明', 接口=('M8', 'code'), 每台用量=(4, 'count')),
    active('SIM-RACK-2', '霁木层架 T4', '旧款', '装配说明', 接口=('M6', 'code'), 每台用量=(4, 'count')),
    active('SIM-LAMP-1', '浅屿桌夹灯 S1', '夹具张开', '商品参数表', 最大厚度=(55, 'mm'), 接口=('DC5.5', 'code')),
    active('SIM-LAMP-2', '浅屿桌夹灯 S1', '夹具张开', '安装图', 最大厚度=(52, 'mm')),
    sheet('SIM-LAMP-3', '浅屿桌夹灯 S1', '夹具张开', '已撤速查单', 'withdrawn', 最大厚度=(60, 'mm')),
    active('SIM-BAG-1', '素原骑行包 K9', '扩容', '尺寸页', 包高=(48, 'cm'), 包宽=(280, 'mm')),
    active('SIM-BAG-2', '素原骑行包 K9', '收拢', '尺寸页', 包高=(41, 'cm'), 包宽=(280, 'mm')),
    active('SIM-CHAIR-1', '曲岛办公椅 C8', 'R2 装好', '装配手册', 座面前宽=(495, 'mm'), 每套垫圈=(8, 'count')),
    active('SIM-CHAIR-2', '曲岛办公椅 C8', 'R1 装好', '装配手册', 座面前宽=(485, 'mm'), 每套垫圈=(6, 'count')),
    active('SIM-SHOE-1', '澄港步行鞋 N3', '42 码', '尺码表', 鞋垫内长=(265, 'mm')),
    active('SIM-SHOE-2', '澄港步行鞋 N3', '43 码', '尺码表', 鞋垫内长=(272, 'mm')),
    active('SIM-FILTER-1', '松岸滤芯 K6', '替换盒装', '零件清单', 每袋件数=(4, 'count'), 每盒袋数=(2, 'count'), 接口=('K6', 'code')),
    active('SIM-FILTER-2', '松岸净水壶 W8', '现款', '使用说明', 接口=('K6', 'code'), 每台用量=(2, 'count')),
)
