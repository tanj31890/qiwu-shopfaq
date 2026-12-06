"""Read-only product answers for the selected example-order line."""
import re
from unicodedata import normalize
from consultation_topics import MASS_UNIT_REQUEST, requested_property

# Usage descriptions authored for the fictional products in the example orders.
# Measurements and label statements come separately from the purchased edition.
PURPOSES = {
    "SKU001": "给支持相应供电规格的设备充电",
    "SKU002": "连接充电器和设备，用来充电",
    "SKU003": "连接音频设备听声音",
    "SKU008": "在桌面上播放声音",
    "SKU011": "读取存储卡中的文件",
    "SKU012": "读取存储卡中的文件",
    "SKU201": "作为点心食用",
    "SKU202": "作为豆饮饮用",
    "SKU203": "展开两侧翼架晾晒衣物",
    "SKU204": "穿在衣服外面遮雨",
    "SKU205": "穿在衣服外面遮雨",
    "SKU206": "在沙滩上筛沙。把沙子放进筛具，轻轻晃动，细沙会从筛孔落下",
    "SKU207": "拼装成模型船，体验声光效果",
    "SKU208": "作为链饰佩戴",
    "SKU209": "装订和整理打孔的活页纸",
    "SKU210": "更换相匹配的左侧轮座",
    "SKU211": "放在猫砂盆出口，收集猫爪带出的猫砂",
    "SKU212": "在车内收纳小物品",
    "SKU213": "加热后作为餐食食用",
    "SKU214": "攀爬时穿着",
}
PURPOSE = re.compile(
    r"(?:(?:干|做)(?:什么|啥|嘛|吗)(?:用)?(?:的)?|(?:什么|啥)(?:用途|用处|用|作用|功能)(?:的)?|"
    r"(?:怎么|怎样|如何)(?:正确)?(?:使用|用|玩)(?:它|这个|这款|这件)?|(?:用途|功能|用法|作用)(?:是什么)?)[啊呀呢吗]*$"
)
ORDER_TOPIC = re.compile(r"退|换货|签收|妥投|物流|快递|包裹|工单|售后|少发|缺件|损坏|坏了|发错|申请|赔|到货|收到")
PAGE_TOPIC = re.compile(r"页面|界面|这个入口|咨询框|售后咨询")
QUANTITY = re.compile(r"(?:买|拍|订|下单|购)(?:过|了|的)?(?:几|多少)|购买数量|已购数量")
PRICE = re.compile(r"实付单价|多少钱买的|买的时候多少钱|一(?:盒|件|瓶|套|双)多少钱")
PER_PACKAGE = re.compile(r"(?:每|一|1)(?:盒|套|箱|袋|包)(?:里面|里|内)?(?:有|装|含|共|一共)?(?:几|多少)(?:件|个|袋|包|颗|枚)(?:啊|呀|呢)?$")
PRODUCT_TOPIC = re.compile(r"商品|产品|这个|这款|这件|规格|材料|材质|大小|多[大长宽高深重厚]|成分|颜色|尺寸|年龄|几岁|电池|零件|一盒|标签|防水|功能|用途")
LABEL_TOPICS = (
    ("标签适用年龄", re.compile(r"几岁|年龄|岁.{0,8}(?:玩|合适|适合)|多大.{0,6}(?:孩子|小孩|宝宝)")),
    ("电池规格", re.compile(r"(?:几[号节颗]|哪种|什么).{0,4}电池|电池.{0,4}(?:几[号节颗]|型号|规格)")),
)
# Each role identifies the object, the measurement boundary or label, and the quantity.
# Descriptions contain no transaction values.
ROLES = {
    "商品用途": ("当前选中商品", "商品是干什么的，可以用来做什么", "通常的使用目的、用处和基本用法"),
    "标签适用年龄": ("玩具", "适合几岁多大的孩子玩，包装标示的年龄", "推荐年龄、最小年龄或适用的年纪"),
    "小零件警示": ("玩具所含部件", "是否有细小部件，标签有哪些警示", "包装标示的小零件提醒"),
    "每盒筛具数": ("沙滩筛具", "一个外盒随附的工具", "每盒筛具数量，按件计数"),
    "电池规格": ("模型的电源", "需要装几节几号电池", "电池型号、尺寸与所需节数"),
    "玩具连接类型": ("模型组装时相接的部件", "部件之间靠什么固定，是胶粘还是用卡扣卡住", "零件要怎么接合、扣紧或粘合的拼装方式"),
    "船体外宽": ("模型船船身", "船体左右两侧最外缘", "两舷最宽处的整体横向尺寸"),
    "标签配料": ("该食品配方中的原料", "包装成分表和配料表写了用哪些东西做成", "食品放了哪些材料、用什么原料制作的配料名称"),
    "标签过敏原": ("该食品的过敏原", "包装提醒对什么成分过敏的人注意", "标签列明的过敏原类别"),
    "每盒独立袋数": ("点心内袋", "外盒中有几小包独立包装", "一整盒内的独立袋数量"),
    "标签保存条件": ("食品或饮品食用前的存放环境", "包装注明该放在室温、冰箱冷藏层还是冷冻室", "冷藏、冷冻或常温保存等储藏条件"),
    "单瓶净含量": ("瓶内饮料", "单瓶所装饮料的净体积", "一瓶有多少毫升或多少液体"),
    "折叠外厚": ("晾晒架收拢两翼后的整体", "折叠后靠墙摆，从墙面量到架子向外凸出的最外端", "前后占用的厚度，决定收起后塞进窄缝需要留多少空间"),
    "折叠总高": ("折起收好的整架", "折叠后竖放，从地面或底部到顶部", "收起状态的垂直总高度"),
    "单翼杆有效长": ("一侧翼架上的晾晒杆", "只计单边挂杆实际能晾衣的部分", "一侧晾杆能用于挂衣服的长度"),
    "衣身后中长": ("雨衣衣身", "沿背部正中从后领到下摆", "后领往下到衣服下缘的纵向长度"),
    "成衣胸围": ("做好的雨衣", "衣服胸口绕一整圈", "成衣平量的胸部周长"),
    "穿戴方式": ("雨衣的开合处", "怎么穿上、是从头套入还是前面打开", "衣襟及扣合结构"),
    "标示主体材质": ("商品本身的主要构件", "产品本体是用哪种材料、金属或塑料制作的", "主体用料或基底材料，区别于表层加工"),
    "标示表面处理": ("产品外露的表面", "外表怎么处理、是否磨砂或做亮面", "品牌的饰面加工方式"),
    "链体可调上限": ("整条可调节的佩戴链", "把调节段完全放开或扣到最松一档", "闭合佩戴时能够调到的最大周长，调节范围的长度上限"),
    "适配纸张规格": ("适配的活页内页", "纸张开本和侧边打孔规格", "纸张尺寸代码及孔数"),
    "夹柱中心距": ("活页夹相邻两根夹柱", "一根夹柱中心到另一根夹柱中心", "夹柱中心的间距，对应两个纸孔的中心间隔"),
    "夹脊总厚": ("活页夹的夹脊", "夹子合起时书脊从一侧到另一侧", "夹脊外部的总厚度"),
    "底板孔中心距": ("轮座安装底板的螺丝孔", "一个安装孔的孔心到另一个孔心", "固定底板的孔位中心间隔"),
    "轮子总直径": ("轮座的整只轮子", "从一侧轮缘经过轮轴到对侧轮缘", "圆轮跨过轴心的外缘直径，单位是长度"),
    "每套螺栓数": ("一套随附的螺栓", "一个安装配件套装里的螺栓", "一套带有几颗安装用螺丝或螺栓"),
    "上网有效宽": ("猫砂踏板上层可踩网面", "不含边框的网面左右边缘", "网面有效横向宽度"),
    "整板外宽": ("包含边框在内的整块猫砂踏板", "整体左右两侧外缘", "整板横向尺寸"),
    "下盘容量": ("猫砂踏板下方的接砂盘", "下层托盘能容纳的空间", "下层盘能接多少升漏下来的猫砂"),
    "盘内可用深": ("容器里盛放物品的空间", "从内底到盘沿，盘里面竖直方向可以用的净高度", "深度或内部垂直容物尺寸，只量盘里"),
    "挂扣到盘底总长": ("车载收纳盘及悬挂扣", "挂扣顶端到盘底最下缘", "含挂扣和盘体的纵向总长"),
    "标示食用方式": ("速冻饺子的食用说明", "包装上写的吃之前要怎样处理", "所列能否直接吃或需要先加热"),
    "单盒净重": ("单盒或单个所选包装里的食品", "去掉外盒或外袋，单量里面的食物有多少克", "不含包装的食物总净重"),
    "鞋垫可用长": ("鞋里垫着供脚踩的那一层", "鞋垫能放脚的区域，从后跟到脚趾尖", "鞋垫内部有效的前后纵向长度"),
    "外底总长": ("鞋子外面最底下接触地面的那层", "从外底前端的最外沿到后端的最外沿", "整块外底从前到后的总长度"),
    "前掌最宽": ("鞋前掌", "脚趾下方前掌最宽处的左右两端", "前掌部位的最大横向宽度"),
}

# Separate nearby facts that require their own evidence from the published label.
ADJACENT_UNPUBLISHED = (
    ("电池是否随附", r"(?:电池.{0,8}(?:自备|附送|附带|随附|附赠|包含|标配|配送)|(?:送|带|配|附|含)(?:有|不|没|了|的)?(?:送|带|配|附|含)?电池|(?:自备|另买|另外买).{0,5}电池)"),
    ("电池电压或电池种类", r"电池.{0,5}(?:电压|伏特|碱性|锂|能充电)|(?:充电|碱性|锂|纽扣)电池"),
    ("保质期或保存时长", r"保质期|有效期|到期|(?:打开|开封).{0,7}(?:几天|多久|能放|能存)|(?:能放|存放|能存)(?:几天|多久)"),
    ("成分比例", r"(?:纯度|百分比|占比|比例|百分之)|(?:是|真的是|是否)(?:纯|足)银"),
    ("防水指标", r"防水|耐水压|防雨等级"),
    ("承重", r"承重|载荷|负重|能(?:挂|承受|撑住)多重"),
    ("使用匹配", r"能不能穿|能穿吗|穿得下|(?:脚长|身高|体重).{0,12}(?:适合|合适|够|穿|能用)"),
    ("加热步骤", r"(?:加热|煮|蒸|烤).{0,6}(?:多久|几分钟|几度|多少度)"),
    ("护理方式", r"能不能洗|可机洗|可以水洗|可以机洗|能机洗|清洗方式|怎么洗|怎么清洁"),
)
PHYSICAL_QUESTION = re.compile(
    r"实测|实际量|手上这(?:件|款|盒)|到手.{0,5}(?:量|测|实物)|实物.{0,8}(?:宽|高|长|厚|深|重|有|是)|"
    r"我(?:已经|刚才|刚)?量(?:出来|到的是|的是|过)?(?:手上|收到的|实物|这件|它)"
)
DIMENSION = re.compile(r"尺寸|多[大长宽高深重厚远]|[长宽高深厚]度|最[宽长厚薄]|[间孔]距|直径|孔[位心径]|净重|净含量|毫升")
LABEL = re.compile(r"适龄|岁|年纪|年龄|电池|细小部件|小零件|过敏|敏感.{0,10}(?:留意|提示|注意)|配料|原料|食材|保存|保鲜|冷藏|冷冻|常温|室温|净含量|净重|(?:几|多少)[包袋]|小[袋包]|几颗|几枚|几节|几号")
SPECIFICATION = re.compile(r"材质|材料|什么做的|用料|表面|磨砂|加工|扣上|拼|接起来|组装|胶水|衣襟|怎么穿|套[头进]|从头套|几孔|纸[张孔]|螺栓|螺丝|容量|能装多少|加热|怎么吃")
MODEL_TOPIC = (DIMENSION, LABEL, SPECIFICATION, PURPOSE)
DIMENSION_AXES = {
    "长": re.compile(r"(?:多长|长度|[总内外净]长|长短|纵向(?:尺寸|距离))"),
    "宽": re.compile(r"(?:多宽|宽度|[总内外净最]宽|横向(?:尺寸|跨度|.{0,5}(?:几|多少)(?:毫米|厘米|公分)))"),
    "高": re.compile(r"(?:多高|高度|[总内外净]高|离地.{0,3}(?:多远|多少))"),
    "深厚": re.compile(r"(?:多深|多厚|深度|厚度|[总内外净][深厚]|厚薄)"),
    "直径": re.compile(r"直径|口径|内径|外径"),
    "孔径": re.compile(r"(?:孔径|网眼尺寸|孔(?:口|洞)?(?:的)?(?:最大|最小)?直径|(?:筛孔|网孔|网眼|螺孔).{0,6}(?:多大|直径))"),
    "重": re.compile(r"(?:多重|重量|净重|毛重|自重)"),
    "围": re.compile(r"(?:周长|围度|胸围|腰围|绕.{0,6}一整?圈)"),
}
FIELD_AXES = {
    "长": re.compile(r"(?:长|长度|内长|外长)$"),
    "宽": re.compile(r"(?:宽|宽度|直径)$"),
    "高": re.compile(r"(?:高|高度)$"),
    "深厚": re.compile(r"(?:深|厚|深度|厚度)$"),
    "直径": re.compile(r"(?:直径|口径|内径|外径)$"),
    "孔径": re.compile(r"(?:孔径|网眼尺寸|孔口尺寸|(?:孔|网眼)直径)$"),
    "重": re.compile(r"(?:重|重量|质量)$"),
    "围": re.compile(r"(?:围|围度|周长)$"),
}
VERTICAL = re.compile(r"竖着|竖直|竖放|垂直|从地面|离地")
INTERIOR = re.compile(r"只(?:看|量).{0,8}(?:内|里面)|内部|里面|内侧|内底|内沿|净高度")
VERTICAL_BOUNDS = re.compile(r"(?:地面|底部|底端|底边).{0,12}(?:顶|最上|最高)|(?:顶部|顶端).{0,12}(?:地面|底部|底端|底边)")
INNER_BOTTOM = r"(?:内底(?:部|面)?|内部底面|里侧底面)"
RIM = r"(?:开口(?:处)?(?:边|上)?[沿缘]|口(?:部|边|上)?[沿缘])"
ENDPOINT_LINK = r"\s*(?:量|测|直量|垂直量|向上量|往下量)?\s*(?:至|到|与|和)\s*"
INNER_DISTANCE = re.compile(INNER_BOTTOM + ENDPOINT_LINK + r"(?P<rim_part>[\u4e00-\u9fff]{0,7}?)" + RIM
                            + "|" + RIM + ENDPOINT_LINK + r"(?P<bottom_part>[\u4e00-\u9fff]{0,7}?)" + INNER_BOTTOM)
DISTANCE_REQUEST = re.compile(r"^(?:的|这段|之间的|相隔)?(?:距离|间距|间隔|净高|高度|深度|有多(?:深|高|远)|"
                              r"(?:有|是)?(?:几|多少)\s*(?:毫米|公分|厘米|英寸|mm|cm))", re.I)
INTERIOR_DEPTH_FIELD = re.compile(r"(?:内.*(?:深|高)(?:度)?|净深(?:度)?|腔深(?:度)?)$")
PART_SPEC = re.compile(r"(?:的|请问|只问|想查|核对)(?P<part>[\u4e00-\u9fffA-Za-z0-9-]{1,10}?)(?:的)?"
                       r"(?P<property>规格|型号|材质|孔径|厚度|宽度|深度|长度|直径|重量)(?=[有是为写标几多吗呢？?，,。]|$)")
DISMISSED_CONTEXT = re.compile(r"^(?:(?:我)?(?:先)?(?:别管|不关心|不考虑|不问|不用看)[^，,；。]+[，,；。]\s*)+")
FACETS = {
    "宽": (r"宽度$|宽$", "横向左右两端之间的宽度"),
    "高": (r"高度$|高$", "竖直方向下端到上端的高度"),
    "深": (r"深度$|深$", "从开口向内或由前到后的深度"),
    "厚": (r"厚度$|厚$", "相对两面之间的厚度"),
    "长": (r"长度$|长$", "沿部件纵向两个端点之间的长度"),
    "直径": (r"直径$|径$", "圆形开口或部件经过中心的两端距离"),
    "中心距": (r"中心间距$|中心距$|孔距$", "两个安装点或部件的中心之间的间距"),
    "材料": (r"材质$|材料$|用材$", "商品或指定部件的基底和构成材料"),
    "重量": (r"重量$|自重$|净重$|毛重$", "指定对象的质量或标示重量"),
    "容积": (r"容积$|容量$|净含量$", "容器能容纳的空间或包装所含液体体积"),
    "安装": (r"安装形式$|安装方式$|安装类型$", "指定部件的装配或固定方式"),
    "数量": (r"数量$|件数$|个数$|枚数$|片数$|袋数$", "指定对象、包装或套装中包含的数量"),
}



QUANTITY_TYPES = (
    (re.compile(r"数量|件数|袋数|盒数|片数|个数|支数|每.+数$"), "包装或使用单位内的数量"),
    (re.compile(r"容量|容积|净含量|体积"), "净容量或体积"),
    (re.compile(r"净重|总重|重量|自重"), "重量"),
    (re.compile(r"材质|用材|面料|材料|成分|配料"), "材料或配方"),
    (re.compile(r"功率|电压|电流|电量"), "电气指标"),
    (re.compile(r"方式|类型|形式|工艺|处理"), "类别或方式"),
    (re.compile(r"尺寸|口径|间距|长度|宽度|深度|高度|厚度|直径"), "测量尺寸"),
    (re.compile(r"型号|货号|编号|规格|尺码"), "名称或规格代号"),
)
UNIT_INFO = {
    "mm": ("毫米", "尺寸"), "cm": ("厘米", "尺寸"), "m": ("米", "尺寸"),
    "g": ("克", "重量"), "kg": ("千克", "重量"),
    "ml": ("毫升", "容量"), "l": ("升", "容量"),
    "w": ("瓦", "功率"), "v": ("伏特", "电压"), "a": ("安培", "电流"),
    "count": ("", "数量"), "code": ("", ""),
}
STATE_MARKERS = (
    (re.compile(r"折叠|折起|收拢|合拢|收起|收好|收纳状态"),
     re.compile(r"展开|摊开|打开|撑开|张开|支开|支起|伸开|拉开|使用状态")),
    (re.compile(r"未安装|拆下|拆卸后"), re.compile(r"安装后|装好|已安装")),
)
BOUNDARY_MARKERS = (
    (re.compile(r"最短|最小|最低|下限"), re.compile(r"最长|最大|最高|上限")),
    (re.compile(r"单个|单只|单孔|孔径|口径|直径"),
     re.compile(r"间距|中心距|孔距|相邻.{0,4}距离")),
    (re.compile(r"内宽|内高|内深|内长|内径|内侧|内部|内底|不含边框"),
     re.compile(r"外宽|外高|外深|外长|外径|外缘|外廓|含边框")),
)
OBJECT_SUFFIX = re.compile(r"(?:整体|总|有效|可用|最大|最小|净|内|外)?(?:长度|宽度|厚度|高度|深度|直径|口径|间距|容量|长|宽|厚|高|深)$")


def measurement_axes(query, *, infer_weight_from_unit=True):
    """Identify dimension concepts shared by question and source metadata."""
    axes = {axis for axis, pattern in DIMENSION_AXES.items() if pattern.search(query)}
    if not axes and infer_weight_from_unit and MASS_UNIT_REQUEST.search(query):
        axes.add("重")
    if inner_distance_request(query):
        axes.add("深厚")
        axes.add("高")
    if "孔径" in axes:
        axes.discard("直径")
    vertical = VERTICAL.search(query) or VERTICAL_BOUNDS.search(query)
    if "高" in axes and INTERIOR.search(query):
        axes.add("深厚")
    if vertical and "长" in axes and VERTICAL_BOUNDS.search(query):
        axes.remove("长")
        axes.add("高")
    return axes


def role_definition(field, details, product, catalogue_roles, category=None):
    """Render an unknown field from its own label, metadata and unit, without its value."""
    declared = details.get("role") or details.get("roles")
    if isinstance(declared, (list, tuple)) and len(declared) == 3 and all(isinstance(v, str) and v for v in declared):
        return tuple(declared)
    from store_field_roles import RETAIL_CATEGORY_FIELD_ROLES, RETAIL_FIELD_ROLES

    standard = (ROLES.get(field) or RETAIL_CATEGORY_FIELD_ROLES.get(category, {}).get(field)
                or RETAIL_FIELD_ROLES.get(field) or catalogue_roles.get(field))
    if standard:
        return standard
    description = details.get("description")
    if not isinstance(description, str):
        description = ""
    unit_code = normalize("NFKC", str(details.get("unit") or "")).casefold()
    unit, unit_type = UNIT_INFO.get(unit_code, ("", ""))
    display_unit = details.get("display_unit") or unit
    quantity = next((name for pattern, name in QUANTITY_TYPES if pattern.search(field)), unit_type or "规格标示")
    qualifiers = [quantity]
    if display_unit:
        qualifiers.append(f"以{display_unit}记录")
    component = details.get("component")
    if not description:
        for pattern, wording in FACETS.values():
            match = re.search(pattern, field)
            if match:
                component = component or field[:match.start()].strip()
                description = f"{field}，{wording}"
                break
    return (str(component or product), description or field, "，".join(qualifiers))


def compatible_scope(question, field, roles, *, infer_weight_from_unit=True):
    """Reject observable dimension, operating-state and boundary conflicts."""

    # A shipping weight, net weight and load limit are different quantities.
    weight_lanes = {
        "含包装重量": r"毛重|包裹重量|打包重量|发货重量|包装总重|含.{0,6}包装.{0,4}重",
        "净重": r"净重|净质量",
        "商品自重": r"自重|净重|空重|(?:本身|本体)重量",
        "重量": r"重量|自重|净重|质量",
        "承重上限": r"承重|载重|最大负荷|荷载",
    }
    subject = requested_property(question, infer_weight_from_unit=infer_weight_from_unit)
    if subject in weight_lanes:
        if not re.search(weight_lanes[subject], field):
            return False
        if subject == "重量" and any(re.search(weight_lanes[key], field) for key in ("含包装重量", "承重上限")):
            return False
    evidence_labels = {
        "配料": r"配料|食品原料|标签原料",
        "过敏原": r"过敏原|过敏提示|过敏物质",
        "材质": r"材质|面料|用材|材料|成分|用料|纤维标示",
        "容量": r"容积|容量|净含量(?:体积)?|注水量",
        "净含量": r"净含量|净重",
        "产地": r"产地|原产国|生产地|制造地",
        "生产日期": r"生产日期|制造日期",
        "保质期": r"保质期|到期日期|有效期",
        "防水等级": r"防水等级|防水指标|防水级别|IP等级",
        "保修期限": r"保修期|质保期|保修期限|质保期限",
    }
    if subject in evidence_labels and not re.search(evidence_labels[subject], field):
        return False
    requested_axes = measurement_axes(question, infer_weight_from_unit=infer_weight_from_unit)
    if inner_distance_request(question) and not interior_depth_matches(question, field, roles[field][0]):
        return False
    field_axes = {axis for axis, pattern in FIELD_AXES.items() if pattern.search(field)}
    if subject in weight_lanes:
        field_axes.add("重")
    metadata = "。".join((field, *roles[field]))
    if (INTERIOR.search(question) and requested_axes
            and re.search(r"[长宽高深]\s*[×xX]\s*[长宽高深]|外部尺寸|整机尺寸", field)
            and not re.search(r"内(?:部|侧|腔|袋|格)|内部尺寸", field)):
        return False
    if not field_axes:
        field_axes = measurement_axes(metadata)
    if requested_axes and not requested_axes.intersection(field_axes):
        return False
    if requested_axes:
        objects = {key: OBJECT_SUFFIX.sub("", key) for key in roles if OBJECT_SUFFIX.search(key)}
        named = {name for name in objects.values() if len(name) >= 2 and name in question}
        if len(named) == 1 and field in objects and not any(name in metadata for name in named):
            return False
    for first, second in (*STATE_MARKERS, *BOUNDARY_MARKERS):
        # If either side does not specify a boundary or names both, it is not a contradiction.
        requested = (bool(first.search(question)), bool(second.search(question)))
        documented = (bool(first.search(field)), bool(second.search(field)))
        if requested in ((True, False), (False, True)) and documented == requested[::-1]:
            return False
    return True


def inner_distance_request(question):
    endpoints = INNER_DISTANCE.search(question)
    if endpoints and DISTANCE_REQUEST.match(question[endpoints.end():]):
        tail = question[endpoints.end():]
        if not re.search(r"[，,；;。？?].+|多少(?:升|毫升)|容[积量]|[能可]装", tail):
            return endpoints
    return None


def interior_depth_matches(question, field, component):
    endpoints = inner_distance_request(question)
    if not endpoints or not INTERIOR_DEPTH_FIELD.search(field):
        return False
    part = endpoints['rim_part'] or endpoints['bottom_part'] or ""
    part = re.sub(r"^(?:这个|那个|它的|容器的)", "", part).removesuffix("的")
    if part and part not in field + component:
        return False
    # '杯盖内底到口沿' explicitly selects the lid. If a component is
    # named at the starting endpoint it also has to occur on the receipt.
    start = re.split(r"[，,。？！?!]|从|测量|量一下|只量|想查", question[:endpoints.start()])[-1]
    start = re.sub(r"^(?:这个|那个|它的|这只|那只)", "", start).removesuffix("的")
    return not start or start in field + component


def stated_product_dimension(query, name, fields):
    """Resolve a named state, the selected product and one axis from the receipt."""
    if inner_distance_request(query) and not measurement_axes(query).difference({"高", "深厚"}):
        matches = [f for f in fields if interior_depth_matches(query, f, ROLES.get(f, ("",))[0])]
        return matches[0] if len(matches) == 1 else None
    requested = re.search(r"(?:这|整|本)(?:个|件|款|台)?([\u4e00-\u9fff]{1,10}?)(?:的)?"
                          r"(厚度|高度|深度|宽度|长度)(?:是)?(?:多少|多大)[啊呢呀]?$", query)
    if requested:
        subject, dimension = requested.groups()
        if subject.removesuffix("子") not in name:
            return None
    elif VERTICAL_BOUNDS.search(query) and not INTERIOR.search(query):
        # Ground-to-top distance refers to the overall height in the named state.
        dimension = "高度"
    else:
        return None
    states = [pattern for pair in STATE_MARKERS for pattern in pair if pattern.search(query)]
    if len(states) != 1:
        return None
    axis = dimension[0]
    matches = [field for field in fields if states[0].search(field)
               and (field.endswith(axis) or field.endswith(dimension))]
    if not requested:
        matches = [f for f in matches if re.search(r"总高|整体高|整机高|全高", f)]
    return matches[0] if len(matches) == 1 else None


def named_field_evidence(question, field):
    # A location phrase such as "包装上" also occurs in questions about a
    # warning, a measurement or a preparation instruction. Keep a matched
    # receipt fact when its information type is explicit in the question.
    roles = (
        (r"警示|风险", r"提醒|警告|风险|误吞|危险|警示"),
        (r"食用|烹饪", r"直接吃|食用|加热|热过|怎么吃"),
        (r"规格|适配", r"型号|供电|适配规格"),
        (r"适配|兼容", r"适配|匹配|对得上|对齐|配得上"),
        (r"胸围|腰围|围度|周长", r"周长|胸围|腰围|一圈"),
        (r"净含量|容积|容量", r"液体|毫升|[mM][lL]|多少升|体积|容积"),
    )
    return any(re.search(label, field) and re.search(cue, question) for label, cue in roles)


def product_reply(catalog, line, question):
    result = field_reply(catalog, line, question)
    query = question.strip(" 。?？!！")
    purchase = line.get("purchase") or {}
    fields = purchase.get("fields") or {}
    existing = result.get("product_answer", {})
    if not query or query in fields or measurement_axes(query) or PRICE.search(query):
        return result
    if existing.get("field") in {"实付单价", "实物核对", "咨询范围"} or result.get("product_model_preparing"):
        return result
    from field_suggestions import status
    from package_understanding import parse_package_question

    state = status()
    if not state.get("enabled") or state.get("adapter_ablated"):
        return result
    frame = parse_package_question(query)
    if not frame:
        return result
    kind = frame["kind"]
    precise = frame.get("via") in {"syntax", "hybrid"}
    if kind not in {"count", "included", "purchase", "capacity", "required", "volume", "compatibility"}:
        return result
    if kind == "purchase" and existing.get("field") == "已购数量":
        return result
    ranked = existing.get("field") if existing.get("method") in {"model", "direct"} else None
    field, text, method = resolve_quantity(catalog, line, frame, question=query, ranked_field=ranked)
    if (existing.get("field") == "相关成交规格" or existing.get("requested_property")) and method == "clarify":
        return result
    if existing.get("method") in {"direct", "model"}:
        if ranked == field or (not precise and method == "clarify"):
            return result
        if (kind == "required" and method == "clarify" and re.search(r"规格|适配|兼容", ranked)
                and named_field_evidence(query, ranked)):
            # A model number or compatibility specification can state both
            # the required type and quantity (e.g. two batteries of a size).
            return result
        if method == "clarify" and kind in {"count", "included", "capacity"}:
            item = frame.get("object", "")
            if not item or named_field_evidence(query, ranked):
                return result
            if kind == "count" and ranked in fields:
                import field_suggestions
                from package_evidence import primary_count_matches

                product = catalog.get_product(line['product_id'])
                role = role_definition(ranked, fields[ranked], product['name'], field_suggestions.ROLES,
                                       purchase.get('category') or product.get('category'))
                if primary_count_matches(query, frame, ranked, fields[ranked], role, product['name']):
                    return result
            # A learned pointer sometimes spans a description of the label or
            # part of a verb phrase. Such a fragment cannot veto a ranked fact.
            if re.search(r"包[装盒]上|标(?:明|出|注|的)|写[着的明]|能.{0,4}(?:出来|带走|一下)|[每这那]个[内外]$", item):
                return result
        # A known packaging count can also answer an idiomatic reference
        # to its contents. Keep it when the ranker found the same package
        # and the buyer did not identify another item.
        if kind == "count" and not frame.get("object") and existing["field"] == purchase.get("package_field"):
            return result
        if kind in {"count", "included"} and existing["field"] == purchase.get("package_field") and method == "clarify":
            # A package total may be known even when the requested component
            # has no separate entry. Show exactly which total is documented.
            from package_evidence import entries, package_count_topic
            item = frame["object"]
            names = next((names for key, unit, names, _ in entries(purchase) if key == ranked
                          and (not frame.get("unit") or frame["unit"] == unit)), set())
            if kind == "count" and package_count_topic(query, item, names):
                return result
            if any(term in item for term in names) and not re.search(r"备用|额外|单独另|替换|仅|只算", item):
                return result
            documented = existing["field"]
            return dict(result, product_answer={
                "field": documented, "method":"clarify", "text": existing["text"] + text,
                "evidence":existing.get("evidence","当前成交规格"),
                "interpretation_source":frame.get("via","bge"),
                "understanding":{"model":"package_parser", "kind":kind, "object":item, "unit":frame.get("unit")}})
    if method == "model" and not precise and not (frame.get("object") and field in fields):
        return dict(result, product_fields=list(fields))
    interpretation = {"model":"package_parser", "kind":kind, "object":frame["object"], "unit":frame.get("unit")}
    answer = dict(field=field, text=text, method=method, understanding=interpretation,
                  interpretation_source=frame.get("via", "bge"))
    if field in fields and method == "model":
        source = (purchase.get("catalogue_reference") or {}).get("source") or "成交规格"
        answer["evidence"] = " · ".join(filter(None, (source, purchase.get("edition"))))
    if kind == "purchase":
        answer["evidence"] = "当前订单商品行"
    return dict(result, product_answer=answer)


def resolve_quantity(catalog, line, frame, question="", ranked_field=None):
    from package_evidence import grounded_package, usage_answer
    purchase = line.get("purchase") or {}
    fields = purchase.get("fields") or {}
    kind = frame["kind"]
    product = catalog.get_product(line["product_id"])
    name = product["name"]
    facts = {k: str(x["value"]) + (x.get("display_unit") or "") for k,x in fields.items()}
    if kind == "purchase":
        field, method = "已购数量", "direct"
        text = f"这笔订单中，{name}买了{line['quantity']}{purchase.get('unit', '件')}。"
    elif kind in {"required", "capacity", "volume", "compatibility"}:
        import field_suggestions

        category = purchase.get("category") or product.get("category")
        roles = {f: role_definition(f, meta, name, field_suggestions.ROLES, category) for f, meta in fields.items()}
        field, text, method = usage_answer(frame, purchase, name, facts, question, roles, ranked_field)
    else:
        field, text, method = grounded_package(frame, purchase, name, facts, question)
    return field, text, method


def confirmed_product_reply(catalog, line, kind, item):
    field, text, method = resolve_quantity(catalog, line, {"kind":kind, "object":item, "unit":None})
    answer = {"field":field, "text":text, "method":"clarify" if method == "clarify" else "direct", "confirmed_scope":True}
    if method != "clarify":
        purchase = line.get("purchase") or {}
        answer["evidence"] = ("当前订单商品行" if kind == "purchase" else
                              (purchase.get("catalogue_reference") or {}).get("source") or "当前商品行的成交规格")
    return {"product_answer":answer}


def field_reply(catalog, line, question):
    product = catalog.get_product(line["product_id"])
    purchase = line.get("purchase") or {}
    name = product["name"]
    edition = purchase.get("edition") or name
    facts = {}
    purpose = PURPOSES.get(line["product_id"])
    if purpose:
        facts["商品用途"] = purpose
    purchased_fields = purchase.get("fields", {})
    if purchase:
        for key, item in purchased_fields.items():
            unit = item.get("display_unit") or item.get("unit", "")
            suffix = {"code": "", "mm": "毫米", "cm": "厘米"}.get(unit, unit)
            facts[key] = str(item["value"]) + suffix
    else:
        facts.update(product.get("attributes") or {})
        if product.get("features"):
            facts["商品特点"] = "、".join(product["features"])
    query = question.strip(" 。?？!！")
    relevant = PRODUCT_TOPIC.search(query) or any(pattern.search(query) for pattern in MODEL_TOPIC)
    choices = {"product_fields": list(facts)} if relevant else {}

    def reply(field, text, method="direct"):
        answer = {"field": field, "method": method, "text": text}
        if field in purchased_fields:
            source = (purchase.get("catalogue_reference") or {}).get("source")
            answer["evidence"] = " · ".join(item for item in (source or "成交规格", edition) if item)
        elif field in facts and field != "商品用途":
            answer["evidence"] = "当前商品资料"
        elif field == "商品用途":
            answer["evidence"] = "示例商品说明"
        elif field in ("实付单价", "已购数量"):
            answer["evidence"] = "当前订单商品行"
        return {"product_answer": answer, **choices}

    def unpublished(field):
        return reply(field, f"这笔订单所选的{name}资料未列明{field}。可以查看商品标签或说明书确认。", "clarify")

    if PAGE_TOPIC.search(query) and PURPOSE.search(query):
        return reply("咨询范围", "这里可以查所选商品的用途和规格、包裹记录、退换条件、申请进度和退款。想查哪一项？")
    if ORDER_TOPIC.search(query):
        return {}
    unit = purchase.get("unit", "件")
    package_field = purchase.get("package_field")
    if QUANTITY.search(query) and not PER_PACKAGE.search(query):
        text = f"这笔订单买了{line['quantity']}{unit}{name}。"
        if package_field in facts:
            text += f"{package_field}为{facts[package_field]}。"
        return reply("已购数量", text)
    if PRICE.search(query) and "paid_unit_cents" in line:
        return reply("实付单价", f"这笔订单的{name}每{unit}实付 ¥{line['paid_unit_cents']/100:.2f}。")
    if purchase and not purchased_fields and (spec := PART_SPEC.search(query)):
        return unpublished(spec['part'].rsplit('的', 1)[-1] + '的' + spec['property'])
    if purchase and not purchased_fields and (axes := measurement_axes(query)):
        if "围" in axes:
            position = re.search(r"腋下|胸部|胸口|腰部|腰间|颈部|腕部|袖口|领口", query)
            return unpublished((position.group() if position else "所问部位") + "的周长")
        return unpublished("所问部位的" + "或".join(sorted(axes)) + "尺寸")
    if not facts:
        return {}
    selected = query if query in facts else stated_product_dimension(query, name, facts)
    method = "direct"
    topic = next((key for key, pattern in LABEL_TOPICS if pattern.search(query)), None)
    if topic and topic not in facts:
        return unpublished(topic)
    if PHYSICAL_QUESTION.search(query):
        return reply("实物核对", "订单只能核对下单时所选规格，实物的尺寸或状态需要查看标签或实际测量。想核对哪项成交规格？", "clarify")
    for field, pattern in ADJACENT_UNPUBLISHED:
        if field not in facts and re.search(pattern, query):
            return unpublished(field)
    if PER_PACKAGE.fullmatch(query) and package_field in facts:
        selected = package_field
    if not selected and purpose and PURPOSE.search(query) and not (LABEL.search(query) or SPECIFICATION.search(query)):
        selected = "商品用途"
    exact_fields = [key for key in facts if key in query]
    if len(exact_fields) == 1 and not selected:
        field = exact_fields[0]
        prefix, _, suffix = query.rpartition(field)
        wants_record = re.fullmatch(r"(?:我)?(?:只|就)?(?:想|要)?(?:查(?:一下)?|核对(?:一下)?|确认(?:一下)?|看看)"
                                    r"(?:(?:这款|这件|商品|产品|外盒|瓶身|包装|标签|说明书|成交资料|页面)"
                                    r"(?:上|里)?(?:写的|标的|标注的|列出的|记录的|的)?)?", prefix)
        if wants_record and re.fullmatch(r"(?:是多少|是什么)?[呢吗呀啊]?", suffix):
            selected = field
    if not selected and len(exact_fields) == 1 and re.fullmatch(r"(?:请问|查一下|看一下|这款的|这件的|这个的)?" + re.escape(exact_fields[0])
                                                              + r"(?:是多少|是什么|多少|多大|是什么样的|呢|吗)?", query):
        selected = exact_fields[0]
    if not selected and len(exact_fields) > 1:
        return reply("核对字段", f"这句提到了{'、'.join(exact_fields)}。想先核对哪一项？", "clarify")
    if not selected and re.fullmatch(r"(?:这个|这款|这件|它)?(?:有)?多宽(?:啊|呢|呀)?", query):
        widths = [field for field in facts if "宽" in field]
        if len(widths) > 1:
            return reply("测量位置", f"想看{'还是'.join(widths)}？", "clarify")
    offered = [field for field in facts if field != "商品用途"]
    grounded_options = []
    rejected = None
    if not selected and 1 <= len(query) <= 140 and facts:
        import field_suggestions
        from field_ranking_cache import shared_model
        from semantic_scope import read_scope

        category = purchase.get("category") or product.get("category")
        roles = {field: role_definition(field, purchased_fields.get(field, {}), name, field_suggestions.ROLES, category)
                 for field in facts}
        field_query = DISMISSED_CONTEXT.sub("", query).strip() or query
        compatible = {key: value for key, value in facts.items() if compatible_scope(field_query, key, roles)}
        offered = [field for field in offered if field in compatible]
        # Rank the applicable fields together. With a single applicable field,
        # retain the original alternatives so the model still has a comparison.
        candidates = compatible if len(compatible) >= 2 else facts
        doc = dict(id=line["product_id"], source="purchase", product=name, condition=edition,
                   status="active", fields=candidates, roles=roles)
        result = shared_model.suggest([doc], dict(product=name, condition=edition, question=field_query),
                                      acceptance=(-2.5, 2.5), verify_relevance=True)
        if result.get("model_preparing"):
            return {"product_model_preparing": True, **choices}
        if result["mode"] == "model" and (not topic or topic == result["fields"][0]):
            candidate = result["fields"][0]
            if candidate in compatible:
                selected, method = candidate, "model"
            else:
                rejected = candidate
        weight_from_unit = (requested_property(field_query) == "重量"
                            and requested_property(field_query, infer_weight_from_unit=False) is None)
        if not topic and (not selected or weight_from_unit):
            state = field_suggestions.status()
            if state.get("enabled") and not state.get("adapter_ablated") and purchased_fields:
                scoped = read_scope(field_query, {field: roles[field] for field in purchased_fields})
                if scoped:
                    candidate, requested = scoped
                    if (candidate in purchased_fields
                            and compatible_scope(field_query, candidate, roles, infer_weight_from_unit=False)
                            and compatible_scope(requested, candidate, roles, infer_weight_from_unit=False)):
                        selected, method = candidate, "model"
                    elif candidate is None:
                        missing = unpublished(requested)
                        missing["product_answer"]["requested_property"] = requested
                        missing.pop("product_fields", None)
                        return missing
        if not selected and not topic:
            related = result.get("related_field")
            if related in offered and related in purchased_fields:
                grounded_options = [related]
            elif measurement_axes(field_query) and len(offered) > 1:
                grounded_options = [field for field in offered if field in purchased_fields][:3]
    if not selected and topic:
        selected = topic
    if not selected and rejected and not grounded_options:
        return reply("核对字段", f"这笔订单列出了“{rejected}”，但无法确认它对应你问的规格。可以从成交规格里选一项核对。", "clarify")
    if not selected and grounded_options:
        details = "；".join(f"{field}是{facts[field]}" for field in grounded_options)
        check = "你问的是这个项目吗？" if len(grounded_options) == 1 else "你想核对其中哪个测量位置？"
        return {"product_answer": {"field": "相关成交规格", "method": "clarify",
                                   "text": f"「{name}」的成交资料记载：{details}。{check}",
                                   "evidence": "当前订单所选规格"}, "product_fields": grounded_options}
    if not selected:
        if relevant and (any(pattern.search(query) for pattern in MODEL_TOPIC)
                         or re.search(r"(?:吗|多少|什么|怎么|怎样|[哪几].{0,2})", query)):
            fields = "、".join(offered)
            followup = f"目前可核对{fields}。想查其中哪项？" if fields else "可以对照实物标签或说明书。"
            clarification = reply("核对字段", "当前成交资料无法确认你问的是哪项规格。" + followup, "clarify")
            if choices:
                clarification["product_fields"] = offered
            return clarification
        return choices
    if selected == "商品用途":
        text = f"{name}可以{purpose}。"
    else:
        text = f"{name}的{selected}是{facts[selected]}。"
    if selected == "标签适用年龄" and "小零件警示" in facts:
        text = f"{name}包装标注适合{facts[selected]}，{facts['小零件警示']}。"
    if selected == "商品用途" and "小零件警示" in facts and "标签适用年龄" in facts:
        text += f"包装标注适合{facts['标签适用年龄']}，{facts['小零件警示']}。"
    return reply(selected, text, method)
