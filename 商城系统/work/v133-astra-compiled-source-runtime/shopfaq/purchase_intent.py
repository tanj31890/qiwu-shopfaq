"""Recognize catalogue questions about a purchase, a part, or an ordinary use."""

import re

from spec_intent import CATALOGUE_READ, INSTANCE_ALTERATION


# A complete question and an overlapping relation to a catalogue field are
# both necessary. The catalogue still supplies and checks all applicable facts.
QUESTION = re.compile(r"[?？]|(?:吗|么|呢)$|哪(?:[一几][个种边侧款口]|里|边|侧)|何处|"
                      r"多少|几(?:个|件|副|根|粒|块|组|升|公升|英寸|寸)|怎么|什么|有没有|是否|能不能")
OUTSIDE_FACT = re.compile(
    r"旧件|二手|改过|改款|改装|拆掉|换掉|缺件|少了|已经坏|我收到的.{0,6}(?:实际|少|缺)|"
    r"我手[中上里]的.{0,12}(?:实测|实际|坏|少|缺)|我自己改|我.{0,12}(?:没找到|没收到)|"
    r"领到后|收到后.{0,8}(?:少|缺|没找到)|仿制|样机|仿品|代用品|"
    r"(?:客服|店家|商家).{0,5}(?:送|承诺|说过)|好不好|推荐哪个|选哪个"
)
ALTERED_SETUP = re.compile(
    r"(?<!不)(?<!没)(?<!未)(?<!没有)(?<!未曾)(?:改装|重配|重新(?:缝|裁|钻|打孔)|锯短|截短|剪短|裁短|"
    r"维修(?:完|后).{0,10}(?:更换|重(?:新)?(?:加|接|装|灌|充|设))|"
    r"(?:更换|替换|(?<!更)(?<!替)换|拆|修|改|加装|切割|打孔)过"
    r"(?![了时]?(?:外包装|密封包装|真空包装|包装|封膜|纸盒|快递盒))|"
    r"(?:拆掉|拆除|拿掉|卸掉|摘掉|取掉|剪掉|割掉|移走|挪走|去掉|卸下|拆下|换掉)"
    r"(?![了过]?(?:外包装|包装|封膜|纸盒|快递盒))|"
    r"(?:把|将)[^，,。；;?？]{1,16}(?:拆|卸|剪|裁|锯|磨|换|隔开)(?:掉|下|短|窄|宽|坏|了))"
)
CATALOGUE_RATING = re.compile(
    r"(?:原厂|出厂|官方|厂商|厂家|商品资料|说明书|说明页)[^，,。！？?!；;]{0,12}(?:标|写|登记|列|规定)|"
    r"(?:原装|原始)[^，,。！？?!；;]{0,12}(?:标称|额定|公布|登记)"
)
APPLICATION_LIMITS = frozenset(("laptop_slot", "tablet_slot", "pot_max_diameter", "lid_fit", "bookcase_fit",
                                "pump_pressure", "stroke_volume"))

IN_BOX = r"随(?:盒|货|箱|包|板|机|附)|一(?:起|并)(?:来|送|给|到)|含不含|自带|附送|"
IN_BOX += r"(?:还|得|要|需要).{0,4}(?:单买|另买|另购|另配|重新下单|另下单)|"
IN_BOX += r"(?:拆|开|打开)(?:盒|箱|包装).{0,12}(?:能|有没有|找到)|(?:原配|原装|厂家|出厂).{0,9}(?:给|配|带|送|找到|附有)"
LOCATION = r"哪(?:个|一.?|边|侧|处|里)|(?:左边|左侧|左肩).{0,9}(?:右边|右侧|右肩)|位置|所在"
SUPPORT = r"支撑|架起来|托住|托钉|销钉|支座|固定件|紧固件|固定架|支架|固定扣|扣件|螺丝|小配件|撑住"
MATERIAL = r"材质|什么(?:材[料质]|成分|用料|面料|纤维)|构成|成分|用料|什么.{0,8}(?:织|做|塑|制)"
MATERIAL_PART = re.compile(
    r"内衬|里衬|内里|外层|表面|纽扣|扣子|拉链|裤腰|松紧带|弹力带|鞋底|鞋面|提手|把手|涂层|螺[丝钉]|边框|盖[板子]|支架"
)
STYLE_RANGE = r"标(?:示|出|列|着)|范围|从.{0,6}到|最[大小]|有(?:哪|几)|买得到"

# Each alternative consists of the relation and its object or required context.
# Reusable relations may select multiple field names across source inventories.
CONTRACTS = (
    ({"wall_requirement"}, (r"墙(?:面|壁|上)|壁面", r"必须|强制|一定要|规定|要求|(?:得|要).{0,8}(?:固|锁|拴)|防倾倒|怕.{0,4}倒")),
    ({"shelf_hardware", "mount_bracket", "mounting_accessory", "included_hardware"}, (IN_BOX, SUPPORT)),
    ({"box_lid_purchase", "lid_bundle"}, (IN_BOX, r"盖[子板片]?|盒盖")),
    ({"battery_bundle", "included_batteries"}, (IN_BOX, r"电池|电瓶|电源块")),
    ({"case_bundle", "included_case"}, (IN_BOX, r"收纳(?:包|盒|箱)|工具箱|箱子|携带包")),
    ({"charger_model", "included_charger"}, (IN_BOX, r"充电(?:器|座|头)|电源适配器")),
    ({"lid_fit"}, (r"配|搭|合|扣|装|兼容", r"箱[身体子]|盒[身体子]|收纳箱", r"升|容量|容积")),
    ({"bookcase_fit"}, (r"什么规格|哪(?:些|一)?[种款]|多[宽深高大]|多少厘米|哪年|哪一代",
                         r"书[柜架]|柜体", r"配|装|兼容|适用")),
    ({"pot_max_diameter"}, (r"里[面盆]|内[盆层]|套在里面|放进去的盆", r"最大|直径|多宽|多少厘米")),
    ({"watering_inlet", "water_fill_location"}, (LOCATION, r"加水|补水|灌水|注水|倒.{0,8}水|水.{0,9}倒")),
    ({"phone_pocket"}, (LOCATION, r"手机", r"袋|兜|仓|夹层|格")),
    ({"laptop_slot"}, (r"笔记本|电脑", r"层|夹[袋层]|隔[袋层]|袋|仓|包", r"英寸|吋|寸|大小|尺寸")),
    ({"tablet_slot"}, (r"平板|ipad", r"层|夹[袋层]|隔[袋层]|袋|仓|包", r"英寸|吋|寸|大小|尺寸")),
    ({"waist_adjustment", "waist_closure"}, (r"裤腰|腰部|腰绳|腰带", r"系紧|收紧|往里|拢紧|调紧|放松|调节|束紧")),
    ({"last_width"}, (r"脚掌|前脚掌|足掌|鞋楦|前掌", r"宽|窄", r"款|档|楦|版|标")),
    ({"eu_size_range"}, (r"欧码|欧洲码|欧标", STYLE_RANGE)),
    ({"shelf_count"}, (r"几[块片层]|多少[块片层]", r"随[柜箱附]|里面|总共|出厂|固定板|可调|活动板", r"层板|隔板|搁板|固定板|活动板")),
    ({"main_compartments"}, (r"几[个处格]|多少[个处格]", r"独立|主要|主[仓袋隔]", r"隔[舱层间]|仓|袋")),
    ({"pump_pressure"}, (r"上限|最多|打到|最高|标称", r"气压|胎压|压力|psi|多少巴|几巴")),
    ({"stroke_volume"}, (r"来回|一来一回|一进一出|一推一拉|往返|一个循环", r"送.{0,6}气|打.{0,6}气|充.{0,6}气|气量|排气")),
    ({"sock_wash"}, (r"洗护|洗涤|清洗|机洗|洗衣机|烘干", r"怎么|规定|能(?:不能|否)|可(?:不可以|以|否)|水温|有什么")),
    ({"shell_fiber", "shell_material"}, (MATERIAL, r"外面|表面|外层|壳体")),
    ({"liner_fiber", "liner_material"}, (MATERIAL, r"内衬|里衬|内里")),
    ({"lid_material"}, (MATERIAL, r"盖[板子]|盒盖")),
)
CONTRACTS = tuple((frozenset(fields), tuple(re.compile(pattern) for pattern in patterns))
                  for fields, patterns in CONTRACTS)
UNQUALIFIED_MATERIAL = frozenset(("sock_fiber", "material", "shell_fiber"))
MATERIAL_QUERY = re.compile(MATERIAL)


def has_instance_change(text):
    return bool(INSTANCE_ALTERATION.search(text) or ALTERED_SETUP.search(text))


def purchase_field(question, eligible, *, scope_source=""):
    """Return one field supported by both the stated relation and its context."""
    if not QUESTION.search(question) or OUTSIDE_FACT.search(question):
        return None
    if has_instance_change(scope_source) and not CATALOGUE_READ.search(question):
        return None
    matches = set()
    if MATERIAL_QUERY.search(question) and not MATERIAL_PART.search(question):
        matches.update(UNQUALIFIED_MATERIAL.intersection(eligible))
    for fields, cues in CONTRACTS:
        candidates = fields.intersection(eligible)
        if candidates and all(cue.search(question) for cue in cues):
            matches.update(candidates)
    if len(matches) == 1:
        field, = matches
        # An implicit use question can refer to actual fit. Inferred catalogue
        # limits require an explicit request for the manufacturer's rating.
        if field not in APPLICATION_LIMITS or CATALOGUE_READ.search(question) or CATALOGUE_RATING.search(question):
            return field
    return None
