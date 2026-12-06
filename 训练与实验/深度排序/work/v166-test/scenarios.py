"""Independent synthetic retail scenarios and their adjudication records."""

from hashlib import sha256


def evidence(ref, source, scope, text, state='active'):
    return dict(id=ref, source=source, scope=scope, text=text, state=state)


def answer(key, value, *proofs, status='answered'):
    return dict(key=key, status=status, value=value, proofs=proofs)


def case(name, turns, requests, documents, claims):
    assert [key for key, _ in requests] == [claim['key'] for claim in claims], name
    opaque_id = sha256(('ShopFAQ v166 compound panel ' + name).encode()).hexdigest()[:12]
    return (dict(id=opaque_id, turns=turns, requests=[dict(key=k, prompt=p) for k, p in requests],
                 documents=documents), dict(id=opaque_id, scenario=name, claims=claims))


def panel():
    # Each inventory represents the documents available at answer time.
    # Omitted active documents remain unavailable even if another case has them.
    rail_left = evidence('JNP-1', '玖岚布景配件安装页', 'JNP-611A，挂件 L 款',
                         '单孔滑扣接口为燕尾 18 系列，装配孔中心距 32 mm。每盒内装 4 个滑扣。')
    rail_right = evidence('JNP-2', '玖岚布景配件安装页', 'JNP-611B，挂件 R 款',
                          '单孔滑扣接口为燕尾 18 系列，装配孔中心距 36 mm。每盒内装 6 个滑扣。')
    rail_target = evidence('JNP-3', '玖岚背景架安装页', 'JNP-878，横杆出厂孔位',
                           '横杆仅支持燕尾 18 系列且装配孔中心距为 3.2 cm 的滑扣。两项必须满足。')
    rail_old = evidence('JNP-4', '玖岚布景配件旧速查单', 'JNP-611B，挂件 R 款，撤回版',
                        '装配孔中心距 32 mm，每盒 8 个。', 'withdrawn')
    rail_docs = [rail_old, rail_right, rail_target, rail_left]

    lens_shop = evidence('QMD-1', '栖墨道摆拍托架商品尺规', 'QMD-524M，M 款，无内衬',
                         '无内衬时托架内腔净宽 12.0 cm。套装售价单位为一个纸套，每套 3 只托架。')
    lens_same = evidence('QMD-2', '栖墨道摆拍托架包装尺规', 'QMD-524M，M 款，无内衬',
                         '无内衬时托架内腔净宽 120 mm。纸套一套装 3 只 M 款托架。')
    lens_drift = evidence('QMD-3', '栖墨道摆拍托架包装尺规', 'QMD-524M，M 款，无内衬',
                          '无内衬时托架内腔净宽 119 mm。纸套一套装 3 只 M 款托架。')
    lens_lined = evidence('QMD-4', '栖墨道摆拍托架装配页', 'QMD-524M，M 款，装配内衬',
                           '装上内衬后托架内腔净宽 110 mm。纸套一套装 3 只 M 款托架。')

    canopy_s = evidence('YGC-1', '渔谷川陈列罩图纸', 'YGC-406S，矮款，完全展开',
                        '从底面到最高点的净高 385 mm。该图纸的高度均按完全展开后测量。')
    canopy_t = evidence('YGC-2', '渔谷川陈列罩图纸', 'YGC-406T，高款，完全展开',
                        '从底面到最高点的净高 43.5 cm。该图纸的高度均按完全展开后测量。')
    canopy_fold = evidence('YGC-3', '渔谷川陈列罩装箱页', 'YGC-406T，高款，折叠入袋',
                           '折叠入袋的整体厚度为 8 cm。该页无完全展开尺寸。')
    canopy_replacement = evidence('YGC-4', '渔谷川陈列罩图纸', 'YGC-406S，矮款，完全展开，现行勘误',
                                  '用本条替换原展开净高条目。从底面到最高点的净高应为 395 mm。')
    canopy_stale = {**canopy_s, 'state': 'superseded'}
    canopy_dispute = evidence('YGC-5', '渔谷川陈列罩安装页', 'YGC-406T，高款，完全展开',
                              '从底面到最高点的净高 445 mm，按完全展开后测量。')

    filter_pack = evidence('FLK-1', '汾络可布艺烘整笼耗材清单', 'FLK-771K，替换盒装',
                           '滤片是同型号单包装。每销售盒有 2 袋，每袋 5 片。耗材接口为磁吸座 P9。')
    filter_host = evidence('FLK-2', '汾络可布艺烘整笼选配页', 'FLK-870，深框款，原厂固定座',
                           '一台按满配占 4 片。原厂固定座只接受磁吸座 P7；磁吸座 P9 不兼容。')
    filter_host_alt = evidence('FLK-3', '汾络可布艺烘整笼选配页', 'FLK-870，深框款，改装可拆固定座',
                               '一台按满配占 4 片。改装可拆固定座只接受磁吸座 P9。')

    tray_r = evidence('MXK-1', '麦岫廓橱窗轨盘尺寸表', 'MXK-789R，右开，止挡装好',
                      '止挡装好时净深 16 cm；盘舌为 D4 接口，销售单位按只。')
    tray_l = evidence('MXK-2', '麦岫廓橱窗轨盘尺寸表', 'MXK-789L，左开，止挡装好',
                      '止挡装好时净深 185 mm；盘舌为 D6 接口，销售单位按只。')
    tray_mount = evidence('MXK-3', '麦岫廓橱窗轨盘货架适配图', 'MXK-179，左开支座',
                          '左开支座只接受 D6 盘舌；所需托盘净深至少 180 mm。')
    tray_depth_only = evidence('MXK-4', '麦岫廓橱窗轨盘尺寸表', 'MXK-789L，左开，止挡拆下',
                               '止挡拆下后净深 205 mm；本页未记录盘舌接口。')

    rail_ask = [('fit', 'R 款能否实装这根横杆？'), ('pieces', '两盒 R 款一共几个滑扣？')]
    rail_turns = ['玖岚背景架 JNP-878 出厂孔位，配 JNP-611A 可以吧？',
                  '刚看错，我买的是 JNP-611B 的 R 款。横杆还是那根，能装吗？两盒有几只？']
    lens_ask = [('width', '核实无内衬时净宽，统一换成 mm。'),
                ('pieces', '四个纸套总共几只托架？')]
    lens_turns = ['栖墨道 QMD-524M 我不要装内衬。商品尺寸和盒面如果一样就报个净宽，换成毫米。'
                  '不一样也请告诉我。顺手算一下四套有几只。']
    canopy_req = [('delta', '完全展开时高款比矮款高多少 mm？'),
                  ('fits', '矮款放进净高 390 mm 的格子是否足高？')]
    canopy_turns = ['渔谷川 YGC-406S 和 YGC-406T 两个陈列罩，按完全展开量。高款比矮款高多少毫米？'
                    '矮款能进 390 毫米高的格子吗？只考虑高度。']
    filter_req = [('pieces', '三个销售盒一共有几片？'), ('full_units', '这批耗材可装满几台选定烘整笼？')]
    filter_turns = ['拿 3 盒 FLK-771K，配我那台 FLK-870 深框烘整笼。每台装满的话可以供几台？'
                    '也报一下三盒一共几片。']
    tray_req = [('fit', '最终指定的托盘能否用于该支座并达到深度要求？'),
                ('depth', '最终工况下托盘净深是多少 mm？')]

    return [
        case('JNP-correction', rail_turns, rail_ask, rail_docs,
             [answer('fit', False, ['JNP-2', 'JNP-3']), answer('pieces', 12, ['JNP-2'])]),
        case('JNP-withdrawal', rail_turns, rail_ask, [rail_old, rail_target, rail_left],
             [answer('fit', None, [], status='missing'), answer('pieces', None, [], status='missing')]),
        case('JNP-exact-mating', ['JNP-611A 的 L 款配 JNP-878 出厂横杆，能装吗？两盒多少个？'],
             [('fit', 'L 款能否实装这根横杆？'), ('pieces', '两盒 L 款一共几个滑扣？')], rail_docs,
             [answer('fit', True, ['JNP-1', 'JNP-3']), answer('pieces', 8, ['JNP-1'])]),
        case('QMD-equivalent', lens_turns, lens_ask, [lens_lined, lens_shop, lens_same],
             [answer('width', 120, ['QMD-1', 'QMD-2']), answer('pieces', 12, ['QMD-1'], ['QMD-2'], ['QMD-1', 'QMD-2'])]),
        case('QMD-conflict', lens_turns, lens_ask, [lens_drift, lens_lined, lens_shop],
             [answer('width', None, ['QMD-1', 'QMD-3'], status='conflict'),
              answer('pieces', 12, ['QMD-1'], ['QMD-3'], ['QMD-1', 'QMD-3'])]),
        case('QMD-missing-source', lens_turns, lens_ask, [lens_lined, lens_shop],
             [answer('width', None, [], ['QMD-1'], status='missing'), answer('pieces', 12, ['QMD-1'])]),
        case('YGC-comparable', canopy_turns, canopy_req, [canopy_s, canopy_t, canopy_fold],
             [answer('delta', 50, ['YGC-1', 'YGC-2']), answer('fits', True, ['YGC-1'])]),
        case('YGC-conditions-mismatch', canopy_turns, canopy_req, [canopy_s, canopy_fold],
             [answer('delta', None, [], ['YGC-1'], status='missing'), answer('fits', True, ['YGC-1'])]),
        case('YGC-current-correction', canopy_turns, canopy_req, [canopy_stale, canopy_t, canopy_fold, canopy_replacement],
             [answer('delta', 40, ['YGC-2', 'YGC-4']), answer('fits', False, ['YGC-4'])]),
        case('YGC-current-dispute', canopy_turns, canopy_req, [canopy_dispute, canopy_fold, canopy_s, canopy_t],
             [answer('delta', None, ['YGC-2', 'YGC-5'], ['YGC-1', 'YGC-2', 'YGC-5'], status='conflict'),
              answer('fits', True, ['YGC-1'])]),
        case('FLK-incompatible', [*filter_turns, '我的是出厂固定座，没改过。'], filter_req,
             [filter_pack, filter_host, filter_host_alt],
             [answer('pieces', 30, ['FLK-1']), answer('full_units', 0, ['FLK-1', 'FLK-2'])]),
        case('FLK-compatible', [*filter_turns, '补一下，是改装后的可拆固定座。'], filter_req,
             [filter_host, filter_host_alt, filter_pack],
             [answer('pieces', 30, ['FLK-1']), answer('full_units', 7, ['FLK-1', 'FLK-3'])]),
        case('FLK-unconfirmed', [*filter_turns, '我还不知道固定座有没有改过，先别猜。'], filter_req,
             [filter_pack, filter_host_alt, filter_host],
             [answer('pieces', 30, ['FLK-1']), answer('full_units', None, [], ['FLK-1'], status='missing')]),
        case('MXK-variant-condition', ['MXK-789R 右开的盘能给 MXK-179 左开支座用吗？',
                                       '盘改成 MXK-789L 左开，止挡装着。支座没变，净深和能不能装都说一下。'],
             tray_req, [tray_r, tray_depth_only, tray_mount, tray_l],
             [answer('fit', True, ['MXK-2', 'MXK-3']), answer('depth', 185, ['MXK-2'])]),
        case('MXK-unknown-connector', ['MXK-179 左开支座配 MXK-789L 左开盘，止挡拆了。按拆下状态查净深，'
                                       '接口也要在这个状态有原件确认，再告诉我是否适配。'],
             tray_req, [tray_mount, tray_l, tray_depth_only],
             [answer('fit', None, [], ['MXK-3', 'MXK-4'], status='missing'), answer('depth', 205, ['MXK-4'])]),
        case('MXK-full-failure', ['还是 MXK-179 左开支座，我手里这只是 MXK-789R 右开盘，止挡正常装着。'
                                  '能不能装，净深也报一下。'], tray_req, [tray_l, tray_mount, tray_r, tray_depth_only],
             [answer('fit', False, ['MXK-1', 'MXK-3']), answer('depth', 160, ['MXK-1'])]),
    ]
