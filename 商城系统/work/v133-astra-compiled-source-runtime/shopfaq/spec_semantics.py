"""Check which object and which measurement a legacy specification can support."""

import re

from spec_intent import NUMBER, about_external_dimensions
from spec_quantities import UNITS, quantities_for_limit


UNIT_LENGTH = "|".join(map(re.escape, sorted(UNITS["fit_limit"], key=len, reverse=True)))
NON_WIDTH = re.compile(rf"(?:{UNIT_LENGTH})\s*(?:厚|高|长|深|的直径)(?!度是)|"
                       rf"(?:长度|高度|厚度|深度|长|高|厚|深|直径)(?:是|为|约)?\s*{NUMBER}\s*(?:{UNIT_LENGTH})(?![a-z])|"
                       r"(?:长宽高|三维|垂直高度|厚度|占地|外尺寸|外廓|外形)")
LIMIT_RELATION = {
    "fit_limit": re.compile(r"放|夹|塞|容纳|适配|卡|宽度|横向|横着|能不能进"),
    "fill_limit": re.compile(r"液体|淋到|倒|装|盛|容量|容积|灌|杯|合计"),
    "load_limit": re.compile(r"承|撑|压|放|扛|顶|搁|载|坐|重量|标称|规格上|负荷|加起来重"),
    "time_limit": re.compile(r"设|倒数|定时|计时|规格上|运行一轮|一轮.{0,5}(?:走完|需要|时长)"),
}
INVERTED_FIT = re.compile(r"(?:这个|这件|整(?:个|件|体)|本体|商品|产品).{0,12}(?:能否|能不能|能|可不可以)"
                         r"(?:放得下|放下|装进去|放进去|塞进|放到)|(?:自己的|我的|我家)(?:的)?(?:柜|托盘|盒|架)"
                         r".{0,20}(?:能容|装得下|放得下).{0,8}(?:它|这件|这个|整件)|"
                         r"(?:摆|放|搁).{0,12}(?:留|占).{0,8}(?:宽|地方|高|空间)")
HOST_SPACE = r"(?:柜格|柜门|柜内|柜子|矮柜|地柜|吊柜|格子|抽屉|隔间|储物格|收纳盒|储物箱|橱柜|壁柜|壁橱|壁龛|书柜|衣柜|置物架|行李舱|后备箱|通道|墙槽|墙缝|门缝|墙壁凹槽|柜旁的缝|信槽|信插缝|木盒)"
INSERT = r"[放摆塞装搁插收入推滑嵌送](?:得)?(?:进(?:入)?|到|入)"
PRODUCT_TOKEN = "\ue000"
KNOWN_ENTRY = r"(?:夹口|套口|夹槽|内槽|卡槽|夹层|槽口|袋口)"
INTO_PRODUCT = re.compile(rf"{INSERT}\s*(?:{PRODUCT_TOKEN}|它(?:的)?(?:里|内|里面)|这(?:只|款|个)(?:的)?(?:里|内)|{KNOWN_ENTRY})")
WHOLE_ITEM = r"(?:它|本体|整[个件机]|这(?:个|只|件|款)|该(?:商品|物品))"
MEASURE_HOST = re.compile(
    rf"{HOST_SPACE}.{{0,12}}(?:净宽|内宽|剩|只有|留了)|"
    rf"(?:放|收纳|装|摆|塞)(?:这(?:个|件)|它|.{{0,8}}?子)的{HOST_SPACE}(?:的|内|多|宽|高|深|$)"
)
HOST_CONTAINS = re.compile(
    rf"{HOST_SPACE}[^。！？!?；;，,]{{0,25}}(?:[放装塞容](?:得)?下|容纳)\s*(?:{WHOLE_ITEM}|(?=\s*$))"
)
HOST_QUALIFIER = rf"(?:(?:只有|仅有|净|净空|内)?(?:宽|高|深|长)?\s*{NUMBER}\s*(?:{UNIT_LENGTH})(?:宽|高|深|长)?的)?"
INTO_HOST = re.compile(rf"{INSERT}\s*(?:我家|我这|我的|自己的|那个|这个|家里|现有|指定|新买的?)?\s*{HOST_QUALIFIER}{HOST_SPACE}")
HOST_WITH_IMPLIED_DESTINATION = re.compile(rf"{HOST_SPACE}[^。！？!?；;]{{0,38}}[放摆塞装搁插](?:得)?(?:进去|下)")
SPACE_MEASUREMENT = re.compile(r"净(?:宽|高|空)|内(?:宽|高|深)|开口.{0,10}(?:宽|高|深)|领口净宽")
OTHER_DESTINATION = re.compile(r"(?:空位|空档|空挡|卡位|格位|格口|预留位|孔位|缝隙|净空|柜|抽屉|支架槽|收纳|凹位|导轨|那个位置)")
FOREIGN_OPENING = re.compile(
    rf"(?P<container>{HOST_SPACE}|柜子?格口|柜体|窄柜|导轨|格口|卡位|收纳隔板)[^，,。；;!?！？]{{0,12}}?"
    rf"(?P<dimension>开口(?:净宽|宽度|宽)?|内净宽|净宽|内宽|净空宽度|只剩|留了)"
    rf"(?:为|是|约)?\s*{NUMBER}\s*(?:{UNIT_LENGTH})(?![a-z])"
)
INNER_CLAIM = re.compile(r"(?:适配|夹得住|夹得下|可夹|能夹|(?:往|塞到|放进)\s*(?:它|夹|这(?:款|只)|架).{0,4}(?:里|内|吗)|"
                         rf"(?:放|塞|插|装)(?:进|入)\s*(?:{KNOWN_ENTRY}|槽口))")
FIT_QUESTION = re.compile(r"够(?:不够|吗)|足够吗|够用吗|合适吗|行吗|能不能|可不可以|会不会")
FIT_LIMIT_REQUEST = re.compile(r"(?:宽(?:度)?上限|最大宽度|限宽|可容宽度|适配宽度).{0,8}(?:够(?:不够|吗)|足够吗|够用吗|合适吗)")
FIT_EDGE = r"短边|长边|宽边|横边|纵边|宽度|长度|宽|长"
FIT_EDGE_VALUE = re.compile(
    rf"(?P<before>{FIT_EDGE})(?:尺寸)?(?:是|为|有|[:：])?\s*(?P<forward>{NUMBER}\s*(?:{UNIT_LENGTH}))(?![a-z])|"
    rf"(?P<backward>{NUMBER}\s*(?:{UNIT_LENGTH}))(?P<after>{FIT_EDGE})(?=\s*[的，,。；;、]|$)"
)
FIT_ALIGN = re.compile(
    r"(?:沿|让|用|把|按|拿|以)?(?:其|它的|纸的|那个)?(?P<edge>短边|长边|宽边|横边|纵边)"
    rf"(?:这(?:一)?边)?(?:(?:横向|横着)?(?:去)?(?:对齐|对着|沿着|贴着){KNOWN_ENTRY}"
    r"(?:横向|的横宽|横着)?|(?:横过来|横过去|横着)(?:再|直接)?(?:塞|插|放|装)(?:进去|进夹口|进夹槽))"
)
FIT_DIMENSION_CONTEXT = re.compile(r"大约|约莫|大概|估计|左右|上下|至多|不到|至少|范围|可能")
FIT_PAIR_JOIN = re.compile(r"(?:[、，,\s]|还有|以及|、另有|和|而且|并且)*")
FIT_UPDATE_AFTER = re.compile(r"(?:改|换)(?:成|为|用)|(?:最(?:终|后)|现在|后来|这次|再)(?:把|让|拿|用|按|改|换)|"
                              r"又改|不用了|另一次")
FIT_NEGATION = re.compile(r"(?:不|别|不要|不是|不用|没|没有)\s*$")
NEW_FIT_SCOPE = re.compile(r"[，,。；;！？!?]\s*(?:现在|这(?:次|回)|接下来|后来|最终|最后|随后|然后)"
                           r"(?:我)?(?:只|先|要|想|改问|改看|改为|改成|把)")
OUTER_WIDTH_REQUEST = re.compile(r"(?:按|求|看|量|查|实际的?|套(?:子|本体)的?)(?:本体(?:的)?)?(?:外宽|外部尺寸|外廓|外侧宽)")
UNSUPPORTED_LOAD_PURPOSE = re.compile(r"(?:当(?:成|作)?(?:踏板|梯子|脚踏)|踩上去)")
POINT_LOAD = re.compile(
    r"(?:仅|只|全(?:部)?|都|完全|单独|集中)(?:压|靠|放|堆|搁).{0,22}(?:一边|一端|一侧|角落|那个角|一只脚|靠背|边沿|边缘|凳沿)|"
    r"(?:挪|移|推|搬|搁|改放)(?:到|去|向|至).{0,14}(?:凳沿|端头|靠背|边沿|边缘|一角|一个角)"
)
NONUNIFORM_LOAD = re.compile(rf"{POINT_LOAD.pattern}|{UNSUPPORTED_LOAD_PURPOSE.pattern}")
SUSPENSION_ACTION = r"悬挂|吊挂|悬吊|吊装|吊在|吊着|倒吊|吊起来|悬在|悬着|悬起来|挂在|挂到|挂起来|挂着|系在|绑在|拴在"
SUSPENSION = re.compile(rf"(?:{SUSPENSION_ACTION})|(?:沿|挂|固定|系|吊).{{0,8}}(?:架背|背框|背板|横杆|横梁|背面)|"
                        r"(?:背框|架背|背板|横杆|横梁|固定环).{0,18}(?:用绳|绳子|带子|绑带|吊带).{0,10}(?:吊|悬|提住|托住|挂住)|"
                        r"(?:绳|绑带|吊带).{0,14}(?:从|由|在)(?:背后|侧面|架背|横梁).{0,8}(?:拉住|提住|托住)|"
                        r"(?:不落在|不接触|不靠|不支在)(?:任何|哪怕一|架子的一)(?:一)?(?:层|格|板)")
ANCHOR_POINT = (r"(?:侧(?:边|面)?(?:围栏|栏杆|护栏)|(?:侧方|侧边|边上|背后|把手|扶手)(?:的)?(?:挂钩|挂点|固定扣)?|"
    r"固定扣|挂钩|挂点|锚点|横梁|横杆|扣点|扣子|扣具|搭扣|夹扣|卡扣|卡夹|夹子|夹具|小夹(?:子)?|"
    r"(?:定位|限位|止挡)(?:销轴|销)|铁耳|边(?:沿|缘)|架边|围边|[前后]沿)")
ANCHOR_POINT_RE = re.compile(ANCHOR_POINT)
ANCHOR_FORCE = (r"(?:勒在|压在|捆在|捆附|扎在|绑到|拴着|夹住|卡[在住]|扣住|固定在|提住|撑住|"
                r"拎住|托[住着起]|兜[住着]|吊住|吃力|受力|承力|承托|支撑|承[担受])")
LOCAL_ANCHOR = re.compile(rf"{ANCHOR_FORCE}[^，,。；;!?！？]{{0,12}}{ANCHOR_POINT}|"
                          rf"{ANCHOR_POINT}[^，,。；;!?！？]{{0,12}}{ANCHOR_FORCE}")
DECK = r"(?:底板|台板|底托|底盘|托盘|托板|台面|承重面|网(?:层)?板|搁板|层板)"
NO_DECK_CONTACT = (r"(?:不(?:接触|触|贴|挨|沾|搭|碰|落在|压在)|没(?:碰|挨|接触|压到)|"
                   r"(?:碰|接触|触|挨|压)不到|离开了?|悬离|悬在.{0,4}上方)")
DECK_UNLOADED = re.compile(
    rf"{NO_DECK_CONTACT}[^，,。；;!?！？]{{0,8}}{DECK}|{DECK}[^，,。；;!?！？]{{0,8}}"
    rf"(?:{NO_DECK_CONTACT}|不(?:承担|受力|放东西)|没(?:放|压)|完全空着)|"
    r"(?:底面|底部|下缘|箱底)(?:整个|全程|完全)?(?:悬空|悬着|离地)|(?:没|没有|不)贴(?:底|板)"
)
DECK_SUPPORT = re.compile(
    rf"(?:平放|水平放(?:满)?|均匀(?:放|摆|落|贴|压)|均布|平铺)(?:在|到|于)?.{{0,10}}{DECK}|"
    rf"(?:在|到|于)(?:整面|整块|整个|完整(?:的)?|全幅){DECK}(?:上|表面)?"
    r"(?:均匀|水平地?)?(?:平铺|平放|摆放|铺开|均布)"
)
COMPLETE_DECK_SUPPORT = re.compile(
    rf"(?:底面|箱底|底部)(?:整个|全部|全都|全程|完整地?)?"
    rf"(?:均匀|匀着?|平整地?|水平地?)?(?:平放|平铺|放|摆|落|贴|接触|压)"
    rf"(?:在|到|上|于)?(?:整块|整个|完整(?:的)?|全幅)?{DECK}(?:上|表面)?"
)
FULL_SUPPORT_AREA = re.compile(r"整个|整块|整面|全部|全都|完整|全幅")
REPORTED_LOAD_ACCOUNT = re.compile(r"说明书|视频|图片|样片|别人|示范|教学|培训")
OTHER_ACCOUNT_OF_LOAD = re.compile(rf"原先|先前|上次|上一轮|早前|{REPORTED_LOAD_ACCOUNT.pattern}")
PLACEMENT_NEGATED = re.compile(r"(?:不|没|没有|并非|别|不要|不用)(?:再|想|打算|会)?(?:把|让|按|照)?$")
EXCLUSIVE_CONTACT = re.compile(
    r"(?:全(?:部)?(?:的)?(?:重量|载荷|分量)(?:只|仅)?(?:由|靠|压在)|(?:只|仅|完全|全)靠)"
    r"[^，,。；;!?！？]{1,20}(?:承受|承担|承托|受力|托住|撑住|吃力)|"
    r"(?:独自|独立|独)(?:负责)?(?:承[受担托]|受|支撑)(?:了)?(?:全部|所有)?(?:重量|载荷|分量|重力)"
)
PAYLOAD_SUPPORT = re.compile(r"^(?:箱底|货物底面|箱子底面|(?:箱体|物体)底部)\s*(?:承担|承受|撑着)(?:了|着)?(?:全部|所有|整个)重量$")
RESTRAINT_ONLY = re.compile(r"(?:只|仅)(?:为|是|用来|用于|负责)?"
                            r"(?:防(?:止)?(?:滑动|移位|倾倒|晃动)|限制晃动|防滑|定位|限位|卡住?位置)"
                            r"|不承担重量|不承重")
ANCHOR_PLACEMENT = re.compile(
    rf"{ANCHOR_POINT}(?:上(?:面)?|处)[^，,。；;!?！？]{{0,5}}(?:压|放|搁|挂|改成|换成)"
    rf"\s*{NUMBER}\s*(?:千克|公斤|kg|斤)"
)
UNLOADED_ANCHOR = re.compile(
    rf"(?:不|没|并非)(?:会|由|靠|让)?[^，,。；;!?！？]{{0,8}}?{ANCHOR_POINT}[^，,。；;!?！？]{{0,7}}?{ANCHOR_FORCE}|"
    rf"{ANCHOR_POINT}[^，,。；;!?！？]{{0,6}}?(?:不|没)(?:会|用于|用来)?{ANCHOR_FORCE}"
)
SUSPENSION_NEGATED = re.compile(r"(?:不|没|没有|无需|不是|别|不要|不用)(?:再|想|需要|准备|会|打算)?"
                                rf"(?:{SUSPENSION_ACTION})")
LIGHT_TAG = re.compile(r"(?:只|仅|只会|只是)(?:把|能)?(?:挂|吊|系)(?:上|着|个|一张|一个)?(?:价签|小标签|标牌|吊牌)|"
                       r"(?:把)?(?:一[个张块])?(?:价签|小标签|标牌|吊牌)(?:只|仅)?(?:挂|吊|系)(?:在|到)")
REDISTRIBUTED_LOAD = re.compile(
    r"(?:改(?:成|为|用|放)|换(?:成|为)|现在|现把|最后|后来|最终).{0,22}"
    r"(?:全部|全都|整批|都)(?:已|改为|改成|改|重新)?(?:平铺|平放|均匀|均布|平均|均摊|摆平)"
)
WHOLE_LOAD_PLACEMENT = re.compile(
    r"(?:平铺|平放|均匀铺|均匀摆|均摊|均布|平均摆|平均放)(?:在|到|于|分到)?(?:完整的?)?"
    r"(?:各|所有|每一?|全部)(?:个|一)?层(?:的)?(?:完整的?)?(?:托盘|层板|搁板|网板|料盘|托板|盘)"
)
RACK_SECTION = (
    r"(?:最(?:顶|上|底|下)(?:面|边)?(?:的)?(?:那(?:一)?|这(?:一)?)?(?:层|格|块(?:网|搁|层)?板|网板|网面|台面)|"
    r"顶(?:层|上(?:那(?:一)?层|一层|的(?:网|搁|层)?板))|(?:上|下|底|中间)(?:那(?:一)?|这(?:一)?)?(?:层|格)|"
    r"第[一二三四五六七八九十\d]+(?:层|格|块)|(?:单|每|某|这|那|该)(?:一)?(?:层|格|块(?:网|搁|层)?板))"
)
SECTION_TARGET = re.compile(
    rf"(?:放|压|搁|堆|摆|挪|移|推|(?:分|铺|码|摞)(?=在|到))(?:只|都|全)?"
    rf"(?:(?:在|到|进|上)\s*(?:[^，,。!?！？；;]{{1,14}}的)?|\s*){RACK_SECTION}|"
    rf"{RACK_SECTION}(?:上面|上|自身|本身|单独|的|单放|各|只|也|能|最多|承|可以|可|顶|扛|放|压|这|那){{0,5}}"
    rf"[^，,。!?！？；;]{{0,17}}(?:承重|载重|负重|极限|撑住|顶住|撑得|顶得|扛得|扛住|摆|放|搁|压)"
)
PART_WITHOUT_LOAD = re.compile(r"(?:空着|腾空|没(?:有)?放|不放|不载重|先空着|空出来|不承重)")
CHECK_WHOLE = re.compile(r"^(?:按|按着)(?:整架|全架|整件|整体)(?:合计|总计|总量|总重)?(?:核算|算|计算|计|看)"
                         r"(?:时|的话)?(?:会不会|是否|能否|能不能|有没有|会)")
ADDED_EFFECT = {
    "fill_limit": re.compile(r"够.{0,12}(?:天|周|月|次|人|顿)|浇.{0,10}(?:一整|一|两|三|几|多少)(?:周|天|次)|"
                             r"喝.{0,10}(?:几天|一周|一整天)|(?:漏|溢|热|保鲜).{0,10}(?:几个小时|一整夜)"),
    "load_limit": re.compile(r"(?:支点|着力点|受力点|承力部位).{0,24}(?:挪|移|调|移到|一端|一个点)|"
                             r"(?:全|只|完全)(?:压|放|靠).{0,14}(?:一只|一点|一边|一端|单点|同一只)|"
                             r"(?:一个|同一|单)(?:个|处)?(?:支点|接触点|角落|支脚)|"
                             r"(?:只|完全|单独)(?:压|靠|放).{0,26}(?:那个角|一侧|边缘|端头)"),
    "time_limit": re.compile(r"误差.{0,12}(?:控制|超过|多少|范围|以内)|精准到"),
}
POWER_SOURCE = r"(?:电池|电芯|电源(?:线)?|供电线|电线|插头|适配器)"
POWER_REMOVAL = (r"(?:更换|取(?:出|下|掉|走)|换(?:掉|新|下|了|上|[一两][节块])|调换|抽(?:出|走|掉)|重装|拆(?:掉|出|下|了)|"
                 r"卸(?:下|掉)|拔(?:下来|开|掉|下|出|离)|拿(?:掉|出|下)|[抠掰扣](?:出(?:来)?|下(?:来)?|掉)|"
                 r"拔开|断开|脱[落开离]|滑(?:脱|出来)|松(?:开|脱|掉|了)|掉(?:出(?:来)?|下(?:来)?|了)|被换)")
POWER_CHANGE = re.compile(rf"{POWER_REMOVAL}[^，,。；;!?！？]{{0,8}}?{POWER_SOURCE}|"
                          rf"{POWER_SOURCE}[^，,。；;!?！？]{{0,8}}?{POWER_REMOVAL}|"
                          r"(?:换(?:下|掉|了)?|更换|拔下|重接)(?:一根|原先的|原来的)?(?:旧线|新线|线材)"
                          r"(?=(?:后|然后|于是|接着|再|重新){0,3}(?:接电|通电|供电|上电))|"
                          r"断电|停电|离电|没电|掉电|失去供电|供电中断")
POWER_IMMEDIATE_NEGATION = re.compile(r"(?:不曾|不用|不要|没有|一直不|从未|不|别|没)(?:把|将)?\s*$")
POWER_BEFORE_START = re.compile(r"(?:事先|启动前|开始前|计时前|开机前|运行前|设(?:置)?定?时前)\s*$")
POWER_CONDITIONAL = re.compile(r"(?:如果|假如|要是|倘若|哪怕)[^，,。；;!?！？]{0,12}$")
POWER_CONTINUOUS = re.compile(
    r"(?:现在|这(?:次|回|台|款|一轮)|本次|实际)(?:我|的)?[^，,。；;!?！？]{0,8}"
    r"(?:全程|一直|始终)(?:都有电|有电|持续供电|保持通电|没有?断电|未断电|连着电源|不拔电池)"
)
CLOCK_CONTINUATION = re.compile(
    r"接着|继续|恢复|延续|剩下|剩余|重新上电后|续(?:计|跑|倒)|(?:保留|记住|记得).{0,10}(?:计时|时间|倒数|进度)|"
    r"(?:接上|续上|找回).{0,12}(?:原来|之前|断开前|停下前).{0,10}(?:倒计时|进度|倒数|计时|时间)|"
    r"(?:原处|中途|原点|中断处|原来的进度|停(?:住|下|止)?(?:的地方|的位置|处))"
    r".{0,10}(?:往下|接上|再走|走完|接续)|"
    r"(?:重头|从头|重新)(?:计时|计数|开算|开始)|清(?:掉|空|零).{0,6}(?:进度|设置|时间|倒数)"
)
POWER_RESTORED = re.compile(r"(?:重新)?(?:接(?:回|牢|稳|好|上)|插(?:牢|紧|回|好|上)|通电|供电恢复|恢复供电|复电)")
STARTED_NEW_CYCLE = re.compile(
    r"(?:从头|重头|重新|另外|另)(?:又|再)?(?:开|设|启动)(?:了|好|成)?"
    r"[^，,。；;!?！？]{0,22}(?:新(?:的)?(?:倒计时|倒数|定时|计时)|(?:倒计时|倒数|定时|计时)(?:新的一轮|一轮))"
)
PHYSICAL_ALTERATION = re.compile(
    r"(?:拆(?:掉|下|开|除|了)|卸(?:掉|下|了)|锯(?:掉|断)|拔(?:掉|下)|锉(?:掉|掉了)|改装|不装)"
    r".{0,16}(?:支脚|凳脚|一只脚|腿|横梁|底座|支架|承重板)|"
    r"(?:支脚|凳脚|一只脚|腿|横梁|底座|支架|承重板).{0,12}"
    r"(?:拆(?:掉|下|了)|卸(?:掉|下|了)|锯(?:掉|断)|断了|缺了|丢了)"
)
BODY_NAME = re.compile(
    r"^(?:(?:这|那|该)(?:个|件|款|把|只|台|套)?|每|单(?:件|只|把)|空着|空瓶|空壶|整体|整(?:个|件|机|架|凳|车|只|把|台|套)|全体|主体|本体|本身|"
    r"瓶身|壶身|机身|夹体|架体|钟体|架子|盒子|凳子|空盒|主要结构|主体结构|主体部分|正中|支撑主体|主要|骨架|标称|登记|自身|自己|"
    r"产品|商品|物品|型号|这款|一版|这版|头一个|后一个|前者|后者|第[一二三]件|实际|最高|额定|总|净|允许|"
    r"适配的|标示的|原样|底下|的|是|用|这个|一些|原厂|标准|净重|额定计时上限|计时上限|和|以及)+$"
)
POSSESSIVE_PROPERTY = re.compile(
    r"^(?P<subject>[\u3400-\u9fff\s]{1,26}?)(?:的\s*)?(?:标称|登记|实际|净|最大|主体|本体|标示|额定)?"
    r"(?:净重|重量|承重|材质|材料|用料)(?:是|多少|什么|怎么样|呢|$)"
)
PREDICATE_SUBJECT = re.compile(
    r"^(?P<subject>[\u3400-\u9fff\s]{1,27}?)(?:本身|单独|本体|自己)?"
    r"(?:是什么(?:做的|材质|材料|料)|用什么(?:材料|做的)|是啥(?:做的|材质|材料|料)|什么(?:材质|材料|料))"
)
RECORD_LEAD = r"(?:规格(?:卡|表)|商品资料|型号资料|铭牌)(?:上|里|中)(?:标注|注明|写|标称|登记|记录|显示)(?:的|为)?"
QUESTION_PREFIX = re.compile(
    r"^(?:(?:请告诉我|告诉我|请问|请查|想知道|麻烦说一下|麻烦|另请|请|问下|帮我|帮忙|给我|先(?=报|查|说|问)|"
    r"我(?:现在|这次|还|也)?(?:想|要)(?:知道|问|了解)|我问的是|另(?:说|查|问)|现在|这里|那里|查看|说一下|说下|说|核对一下|"
    r"这个|这款|那款|这件|这只|这台|它|重新|只要|对|核对|还(?:是)?问|还有|还想知道|"
    r"我(?:还|刚才)?(?:没抄|没记下|没记住|想记下|想抄一下|要抄录)|请再报|报一下|再报一下|"
    r"(?:我)?只(?:想|要)(?:确认|知道|问)|(?:我)?(?:还想|想|要)?再(?:听|问|确认)|刚才|刚刚|"
    r"报(?:一下)?(?=本体|主体|净重|自重|整[件只把])|顺(?:便)?一下|"
    r"另外(?![一两二三四五六七八九十个件张只批份])|"
    rf"(?:我自己|我)?(?:现在|这次)?只?(?:关心|想问|想知道)的是|{RECORD_LEAD})(?:的)?\s*)+"
)
MEASUREMENT_PREFACE = re.compile(r"^(?:要算|要核对|要对比).{0,20}(?:的)?(?:重量|尺寸|容量|承重)$")
PURPOSE_PREFACE = re.compile(r"^(?:.{0,12})?(?:想统一|想保持一致|为了统一|打算统一)(?:材质|颜色|规格|款式)$")
EMPTY_OR_UNPACKED = re.compile(r"^(?:(?:不(?:含|算|带)|不要)(?:外)?(?:包装|盒子|箱子)|不放(?:东西|纸|纸张|液体|水)(?:的时候|时))")
COORDINATED_PROPERTIES = re.compile(
    r"^(?:(?:的|登记的|整件|整机|主体|本体|标称)?(?:材质|材料|用料|净重|重量|承重|容量|定时上限|计时上限)"
    r"(?:以及|和|、))+")
REMOVAL = re.compile(r"(?:不含|不带|不算|未装|没装|去掉|排除|取下|拆去|拿掉)(?P<object>[\u3400-\u9fff]{1,14})")
PACKAGING = re.compile(r"^(?:外)?(?:包装|包材|箱子|外箱|纸箱|盒子|纸盒|外盒|运输盒|防撞包装)(?:的|后|时候|净重|重量|多重)*$")
VOLUME_OR_MASS_COVERED = re.compile(r"(?:包装材料|包材|裹着|缠在外面|包在外|防蹭布|包裹层).{0,16}(?:材质|材料|净重|重量)")


def _subject_is_known(body, name):
    body = QUESTION_PREFIX.sub("", body).strip()
    if not body or BODY_NAME.fullmatch(body) or name.endswith(body):
        return True
    body_noun = re.fullmatch(r"(?:整(?:个|件|机)(?:的)?)?(?P<article>[\u3400-\u9fff]{1,12}?)(?:身|体)"
                             r"(?:的)?(?:主体|本体|本身)?", body)
    return bool(body_noun and name.endswith(body_noun["article"]))


LOAD_CHECK = re.compile(
    r"^(?:(?:按|照)?(?:这样|这么|(?:(?:这|那)(?:种|个)?|该|此)?(?:摆法|放法|用法|工况))\s*)?"
    r"(?:会(?:不会)?|是否|能否|能不能|能)(?:超(?:出|过)?|达到)(?:上限|标称|额定|承重|载重)"
)


def _unsupported_subject(query, product_name):
    fragments = re.split(r"[,，。；;]", query)
    for index, fragment in enumerate(fragments):
        fragment = QUESTION_PREFIX.sub("", fragment.strip())
        if (CHECK_WHOLE.match(fragment) or PAYLOAD_SUPPORT.fullmatch(fragment) or LOAD_CHECK.match(fragment)
                or ANCHOR_POINT_RE.search(fragment) and RESTRAINT_ONLY.search(fragment)
                and not re.search(r"吗|么|多少|能否|是不是|是什么", fragment)
                or re.fullmatch(r"不(?:承担(?:重量|载荷)|承重|吃力)", fragment)):
            continue
        if index + 1 < len(fragments) and (MEASUREMENT_PREFACE.fullmatch(fragment) or PURPOSE_PREFACE.fullmatch(fragment)):
            continue
        if PACKAGING.fullmatch(fragment) or EMPTY_OR_UNPACKED.match(fragment):
            continue
        fragment = COORDINATED_PROPERTIES.sub("", fragment)
        candidate = PREDICATE_SUBJECT.match(fragment) or POSSESSIVE_PROPERTY.match(fragment)
        if candidate and not _subject_is_known(candidate["subject"], product_name):
            return True
    return bool(VOLUME_OR_MASS_COVERED.search(query))


def fit_direction(query, product_name, variant=""):
    """Determine which side of the insertion the resolved product occupies."""
    query = NEW_FIT_SCOPE.split(query)[-1]
    text = query.replace(product_name + variant, PRODUCT_TOKEN).replace(product_name, PRODUCT_TOKEN) if product_name else query
    if OUTER_WIDTH_REQUEST.search(text):
        return "exterior"
    aliases = sorted({re.escape(product_name[-size:]) for size in range(1, min(len(product_name), 4) + 1)},
                     key=len, reverse=True)
    product_alias = "(?:" + "|".join(aliases) + r")(?:子|体)?" if aliases else r"(?!)"
    rated_item = rf"(?:{PRODUCT_TOKEN}|本体|商品|产品|整件|它|{product_alias})"
    whole_insert = re.compile(
        rf"(?:把|将|拿)\s*(?:(?:这|那|整)(?:个|款|只|件|台|套)|空的?)?\s*{rated_item}"
        rf"\s*(?:整个|整体|整件|本身|本体)?\s*(?:去)?{INSERT}(?!\s*(?:{KNOWN_ENTRY}|{PRODUCT_TOKEN}|它的?[里内]))"
        r"(?P<destination>[^，,。；;？！!?]{2,32})"
    )
    for match in whole_insert.finditer(text):
        before = text[max(0, match.start() - 65):match.start()]
        if FIT_NEGATION.search(before):
            continue
        destination = match["destination"]
        after = text[match.end():match.end() + 38]
        if OTHER_DESTINATION.search(destination) or SPACE_MEASUREMENT.search(before + destination + after):
            return "exterior"
    into_rated_product = re.search(
        rf"{INSERT}\s*(?:(?:这|那|该)(?:个|款|只|件|台|套)?)?{rated_item}"
        rf"(?:里(?:面)?|内|中|{KNOWN_ENTRY}|(?=\s*[,，。；;!?！？]|\s*$))",
        text,
    )
    if INTO_PRODUCT.search(text) or into_rated_product:
        return "interior"
    if re.search(rf"(?:往|向|朝)\s*(?:这(?:款|只|个)|那(?:款|只|个))?{rated_item}"
                 rf"(?:里(?:面|头)?|内|中|(?:的)?(?:{KNOWN_ENTRY}|插口|开口)(?:里|内|中)?)"
                 r"\s*(?:放|插|塞|装|推|送)", text):
        return "interior"
    if INTO_HOST.search(text) or HOST_CONTAINS.search(text.replace(PRODUCT_TOKEN, "整件")):
        return "exterior"
    if INVERTED_FIT.search(text.replace(PRODUCT_TOKEN, "整件")):
        return "exterior"
    if HOST_WITH_IMPLIED_DESTINATION.search(text) and not INNER_CLAIM.search(text):
        return "exterior"
    if MEASURE_HOST.search(text) and not INNER_CLAIM.search(text):
        return "exterior"
    return None


def fit_uses_outer_dimensions(query, product_name, variant=""):
    return fit_direction(query, product_name, variant) == "exterior"


def without_foreign_opening(query):
    """Exclude dimensions explicitly attributed to a different receptacle."""
    return FOREIGN_OPENING.sub(lambda match: " " * len(match[0]), query)


def clock_restart(query):
    current = list(POWER_CONTINUOUS.finditer(query))
    start = current[-1].end() if current else 0
    for event in POWER_CHANGE.finditer(query, start):
        prior = query[max(0, event.start() - 10):event.start()]
        # Check negation on either side of a named source.
        if (POWER_IMMEDIATE_NEGATION.search(prior) or POWER_BEFORE_START.search(prior)
                or re.match(rf"{POWER_SOURCE}\s*(?:不用|不要|没有|没|不)", event[0])):
            continue
        later = query[event.end():]
        if re.match(r"[^，,。；;!?！？]{0,8}(?:才|再|然后)(?:开始|首次|头一次|开机|设\s*\d)", later):
            continue
        new_cycle = STARTED_NEW_CYCLE.search(later)
        if new_cycle and POWER_RESTORED.search(later, 0, new_cycle.start()) and not (
                CLOCK_CONTINUATION.search(later, new_cycle.end()) or "？" in later[:new_cycle.start()]
                or "?" in later[:new_cycle.start()]):
            continue
        if CLOCK_CONTINUATION.search(later) or (POWER_CONDITIONAL.search(prior)
                                                and CLOCK_CONTINUATION.search(query, start, event.start())):
            return True
    return False


def project_fit_edge(query, units):
    """Select which measured edge lies across the opening in the final insertion."""
    orientations = list(FIT_ALIGN.finditer(query))
    if not orientations or FIT_DIMENSION_CONTEXT.search(query):
        return query
    values = []
    for match in FIT_EDGE_VALUE.finditer(query):
        label = match["before"] or match["after"]
        amount = quantities_for_limit(match["forward"] or match["backward"], units)
        values.append((match, label, amount))
    if len(values) != 2 or any(amount is None or amount.kind != "point" for _, _, amount in values):
        return query
    a, b = values
    orientation = orientations[-1]
    if (not FIT_PAIR_JOIN.fullmatch(query[a[0].end():b[0].start()])
            or FIT_NEGATION.search(query[:orientation.start()])
            or FIT_UPDATE_AFTER.search(query[orientation.end():])):
        return query
    short, long = sorted((a, b), key=lambda entry: entry[2].lower)
    sides = {"短边": short, "长边": long}
    for entry in values:
        if entry[1] in sides and sides[entry[1]][2].lower != entry[2].lower:
            return query
        if entry[1] in {"宽", "宽度", "宽边", "横边"}:
            sides["宽边"] = sides["横边"] = entry
        if entry[1] in {"长", "长度", "长边", "纵边"}:
            sides["纵边"] = entry
    if len({label for _, label, _ in values}) < 2 or any(
            quantity in sides and sum(label in options for _, label, _ in values) > 1
            for quantity, options in (("宽边", {"宽", "宽度", "宽边", "横边"}),
                                      ("纵边", {"长", "长度", "长边", "纵边"}))):
        return query
    chosen = sides.get(orientation["edge"])
    if chosen is None:
        return query
    # Keep surrounding conditions and other quantities so the normal verifier can reject ambiguity.
    for match, _, amount in reversed(values):
        replacement = f"横向宽度{amount.label}" if match is chosen[0] else ""
        query = query[:match.start()] + replacement + query[match.end():]
    return query


def localized_load(query):
    """The published whole-item limit has no independent rating for a loaded tier."""
    for clause in re.split(r"[，,。!?！？；;]", query):
        if not SECTION_TARGET.search(clause):
            continue
        if PART_WITHOUT_LOAD.search(clause) and not re.search(r"公斤|千克|斤|支撑|压在|放在", clause):
            continue
        return True
    return False


def _load_placement_start(query):
    """Find the start of the most recent confirmed full-footprint placement."""
    offset = cutoff = 0
    for clause in re.split(r"([，,。!?！？；;]+)", query):
        if not OTHER_ACCOUNT_OF_LOAD.search(clause) and not UNREALIZED_OPERATION.search(clause):
            placed = (REDISTRIBUTED_LOAD.search(clause) or COMPLETE_DECK_SUPPORT.search(clause)
                      or DECK_SUPPORT.search(clause))
            if (placed and not PLACEMENT_NEGATED.search(clause[:placed.start()])
                    and (placed.re is REDISTRIBUTED_LOAD or FULL_SUPPORT_AREA.search(placed[0]))):
                cutoff = offset
        offset += len(clause)
    return cutoff


def _current_load_placement(query):
    return query[_load_placement_start(query):]


OBSOLETE_CONTACT_TERMS = re.compile(r"悬挂时|悬空|集中受力|偏心")
WET_SURFACE = r"潮湿|湿了|还湿|有积水|有水渍|打滑"
OFF_LEVEL_SURFACE = r"不平|倾斜"
LOAD_SURFACE = re.compile(
    rf"(?P<surface>{DECK}|板面|承托面|承载面|地面)(?:的)?(?:上|表面)?"
    r"(?:现在|仍|还(?=潮湿|湿)|有点|很|已经|已|是|都|彻底|完全)*"
    rf"(?:(?P<wet>{WET_SURFACE})|(?P<dry>擦干了?|干燥|干了)|"
    rf"(?P<off_level>{OFF_LEVEL_SURFACE})|(?P<level>调平了?|整平了?|水平了?|平整))"
)
LOAD_SITE = re.compile(r"(?:在|改到|放到|放在|摆在|搬到|搬进|移到|移入|挪到|挪进)"
                       r"(?P<site>室内|室外|户外|露天)(?:雨里|淋雨|下雨|雨天)?")
# Only a stated operating condition can supersede earlier contact or environment.
UNREALIZED_OPERATION = re.compile(
    r"若|如果|假如|假设|要是|准备|打算|计划|明天|下周|将来|之后再|等到|待到|"
    r"(?:^|先)(?:等|待).+(?:再|以后|之后)|建议|应该|说要|会(?:把|去)|演示"
)
TEMPORARY_OPERATION = re.compile(r"临时|暂时|试(?:装|放|摆|一下|了一下)|试着")
OTHER_ASSEMBLY = re.compile(r"(?:备用|样品|展示|隔壁|展览)(?:的)?(?:车|架|凳|样机)|"
                            r"(?:另一|另有一|别的)(?:辆|台|套|把|张)(?:车|架|凳|样机)")
PART_SIDE = re.compile(r"([左右前后]{1,2})(?:侧|边|方|面)?(?:的)?$")
PART_SUBSET = re.compile(r"(?:其他|其余|剩下|剩余|部分)(?:的)?$")
PLACEMENT_PART = r"(?:支脚|凳脚|椅腿|车腿|一只脚|腿|横梁|底座|支架|承重板|紧固螺丝|连接螺丝|螺栓|定位销)"
ASSEMBLY_COMPONENT = re.compile(PLACEMENT_PART)
FOOT = re.compile(r"支脚|凳脚|椅腿|车腿|一只脚|腿")
QUANTITY = r"[一二两三四五六七八九十几\d]+(?:只|颗|根|个|块|枚|条)"
INCOMPLETE_SUPPORT = re.compile(
    rf"(?:漏装|没装好|少了?|缺了?)(?:{QUANTITY})?{PLACEMENT_PART}|"
    rf"{PLACEMENT_PART}(?:还|现在|仍)?(?:没装|未装|拆着|不在位|损坏|断了|缺了|少了)"
)
LOOSE_FIXING = re.compile(
    rf"{PLACEMENT_PART}(?:还|仍|却|有|只|都|仅|才|其中|是|了|{QUANTITY})*"
    r"(?:(?:没(?:有)?|未)(?:完全)?(?:锁|扣|拧|插|固定)(?:紧|牢|好|到底|到位)|"
    r"(?:插|拧|扣|装)(?:进|上|入|了)?(?:一半|半截)|松动|松了)"
)
REPAIR_UNCONFIRMED = re.compile(
    r"期待|想|尚未|还未|还没|没有|没|未曾|不打算|未能|能不能|可不可以|要不要|能否|"
    r"能.{0,8}吗|要求|提醒|还差|不确定|以为|好像|听说|是否|可能|也许"
)
SEATED = r"装回(?:到位|原位|去)?了?|安装(?:齐全|到位)|装齐了?|装好了?"
SECURED = r"(?:锁紧|拧紧|固定到位|插到底|扣紧|扣到位)(?:到位)?了?"
COMPLETED_ASSEMBLY = re.compile(rf"{SEATED}|{SECURED}")
ALL_PARTS = r"(?:全部(?:的)?|所有(?:的)?|全套|整套|原来(?:的)?一只)"
BEFORE_REPAIR = re.compile(r"(?:也|都|已(?:经)?|全部|全|均|重新|再次|逐一|临时|暂时)*$")
IRREVERSIBLE_ALTERATION = re.compile(r"锯|锉|改装|断了|断裂|损坏")


def _component_key(part):
    return "foot" if FOOT.fullmatch(part[0]) else part[0]


def _repair_targets(text, verb, *, provisional=False):
    """Bind completion to its quantified object, on either side of the verb."""
    for part in ASSEMBLY_COMPONENT.finditer(text):
        prefix = text[:part.start()]
        side = PART_SIDE.search(prefix)
        if side:
            prefix = prefix[:side.start()]
        if PART_SUBSET.search(prefix):
            continue
        if part.end() <= verb.start():
            link = text[part.end():verb.start()]
            if not BEFORE_REPAIR.fullmatch(link):
                continue
            quantified = provisional or re.search(ALL_PARTS + "$", prefix) or re.search(r"全|都|均|逐一", link)
        elif part.start() >= verb.end():
            quantifier = prefix[verb.end():]
            quantified = re.fullmatch(ALL_PARTS, quantifier) or provisional and re.fullmatch(rf"(?:{QUANTITY})?", quantifier)
        else:
            continue
        if quantified:
            yield _component_key(part), side[1] if side else None


def assembly_events(operation, *, stated_only=False):
    """Project component identity and independent presence/fastening requirements."""
    for clause in re.finditer(r"[^，,。!?！？；;]+", operation):
        text = clause[0]
        if REPORTED_LOAD_ACCOUNT.search(text) or OTHER_ASSEMBLY.search(text):
            continue
        unrealized = bool(UNREALIZED_OPERATION.search(text))
        if stated_only and unrealized:
            continue
        defects = []
        for pattern in (PHYSICAL_ALTERATION, INCOMPLETE_SUPPORT, LOOSE_FIXING):
            for issue in pattern.finditer(text):
                part = ASSEMBLY_COMPONENT.search(issue[0])
                component = _component_key(part) if part else "unknown"
                side = PART_SIDE.search(text[:issue.start() + part.start()]) if part else None
                condition = "fastening" if pattern is LOOSE_FIXING else "presence"
                if IRREVERSIBLE_ALTERATION.search(issue[0]):
                    condition = "altered"
                span = (clause.start() + issue.start(), clause.start() + issue.end())
                defects.append((issue.start(), (component, condition, side[1] if side else None), span))
        for _, key, span in sorted(defects, key=lambda event: event[0]):
            yield key, True, span
        if defects or unrealized or REPAIR_UNCONFIRMED.search(text):
            continue
        provisional = TEMPORARY_OPERATION.search(text)
        for verb in COMPLETED_ASSEMBLY.finditer(text):
            for component, side in _repair_targets(text, verb, provisional=bool(provisional)):
                if provisional:
                    yield (component, "presence", side), True, (clause.start() + verb.start(), clause.start() + verb.end())
                    continue
                yield (component, "presence", side), False, None
                if re.fullmatch(SECURED, verb[0]) or re.match(rf"(?:并|且|并已)(?:{SECURED})", text[verb.end():]):
                    yield (component, "fastening", side), False, None


def assembly_state(operation):
    pending = {}
    cleared = []
    for component, incompatible, span in assembly_events(operation):
        if incompatible:
            pending.setdefault(component, []).append(span)
        else:
            for key in list(pending):
                if key[:2] == component[:2] and component[2] in (None, key[2]):
                    cleared.extend(pending.pop(key))
    return pending, cleared


def _mask_conditions(operation, spans):
    pieces = list(operation)
    for start, end in spans:
        pieces[start:end] = " " * (end - start)
    return "".join(pieces)


def assembly_condition_context(operation):
    return _mask_conditions(operation, assembly_state(operation)[1])


def _load_environment(operation):
    """Resolve explicit conditions by location and surface, retaining other dimensions."""
    latest = {}
    superseded = []
    offset = 0
    for clause in re.split(r"([，,。!?！？；;]+)", operation):
        if not REPORTED_LOAD_ACCOUNT.search(clause) and not UNREALIZED_OPERATION.search(clause):
            events = [(("site", ""), match, match["site"] != "室内") for match in LOAD_SITE.finditer(clause)]
            for match in LOAD_SURFACE.finditer(clause):
                surface = "floor" if match["surface"] == "地面" else "support"
                if match["wet"] or match["dry"]:
                    events.append((("moisture", surface), match, bool(match["wet"])))
                else:
                    events.append((("level", surface), match, bool(match["off_level"])))
            for key, match, incompatible in events:
                if PLACEMENT_NEGATED.search(clause[:match.start()]):
                    continue
                if key in latest:
                    superseded.append(latest[key][0])
                latest[key] = ((offset + match.start(), offset + match.end()), incompatible)
        offset += len(clause)
    return superseded, any(incompatible for _, incompatible in latest.values())


def load_condition_context(operation):
    """Replace contact conditions without clearing unrelated premises."""
    cutoff = _load_placement_start(operation)
    earlier = OBSOLETE_CONTACT_TERMS.sub(lambda match: " " * len(match[0]), operation[:cutoff])
    superseded, _ = _load_environment(operation)
    return _mask_conditions(earlier + operation[cutoff:], superseded)


def load_asks_about_another_support(query, name, variant):
    # Track which side of a placement or bearing verb contains the rated product.
    aliases = {name, name + variant, *(name[-size:] for size in range(2, min(4, len(name)) + 1))}
    rated_name = "|".join(re.escape(alias) for alias in sorted(aliases, key=len, reverse=True))
    reference = r"这(?:辆|台|款|件|个)(?:车|架|台|凳|底座|支架|推车|本体)?|整(?:辆车|个架|件商品)"
    rated = rf"(?:{rated_name}|{reference})"
    carrier = (r"(?:(?:另一|另外一|别的|那)(?:个|只|张|块|台)?(?:工具箱|箱盖|桌|柜|架|支架|托盘|筐|箱)|"
               r"(?:工具|周转|收纳|木|纸|塑料|金属|货|快递|包装)箱|(?:木|塑料|周转|收纳)筐|"
               r"箱盖|箱子|柜门|桌面|单块层板)")
    whole = r"(?:整(?:辆|台|件|个|只|把|张))?"
    placed = (rf"{rated}(?:本身|整个|全部|的重量)?(?:都|只|要|实际)?"
              rf"(?:反过来|倒过来|翻转后|转过来)?(?:压|放|搁|摆|悬挂|挂)(?:在|到|上){carrier}")
    bearing = r"(?:托住|撑住|承托|支撑|托着|撑着)"
    # An explicit "use X to support the product" identifies a carrier even when X
    # has no known catalogue name. A simple juxtaposition needs a named surface.
    bears = rf"(?:{carrier}|(?:用|由|靠)[\u3400-\u9fff]{{1,12}}?)(?:来|在|从下面|直接)?{bearing}{whole}{rated}"
    for clause in re.split(r"[，,。!?！？；;]|而是|但是", query):
        if REPORTED_LOAD_ACCOUNT.search(clause):
            continue
        relation = re.search(rf"{placed}|{bears}", clause)
        if relation and not re.search(r"(?:并非|没有|没|不|别)(?:把|将|让|用|靠|再|整辆)*$", clause[:relation.start()]):
            return True
    return False


def _unsupported_load_environment(operation):
    return _load_environment(operation)[1]


def suspended_load(query):
    current = _current_load_placement(query)
    current = UNLOADED_ANCHOR.sub("", current)
    if ANCHOR_PLACEMENT.search(current):
        return True
    if DECK_UNLOADED.search(current) and (LOCAL_ANCHOR.search(current) or EXCLUSIVE_CONTACT.search(current)):
        return True
    deck_bears_weight = bool((DECK_SUPPORT.search(current) or COMPLETE_DECK_SUPPORT.search(current)) and (
        RESTRAINT_ONLY.search(current)
        or any(PAYLOAD_SUPPORT.fullmatch(clause.strip()) for clause in re.split(r"[，,。!?！？；;]", current))))
    for clause in re.split(r"[，,。!?！？；;]", current):
        match = SUSPENSION.search(clause)
        if not match and (deck_bears_weight or not LOCAL_ANCHOR.search(clause)):
            continue
        if LIGHT_TAG.search(clause) and not re.search(r"公斤|千克|斤", clause):
            continue
        if deck_bears_weight and not re.search(r"悬|吊|提住|托住|承力|受力|(?:只|全)由|承担", clause):
            continue
        if match and not SUSPENSION.search(SUSPENSION_NEGATED.sub("", clause)):
            continue
        return True
    return False


def whole_load_scope(query):
    """Treat a verified placement on all tiers as distribution, not a part rating."""
    clauses = re.split(r"([，,。!?！？；;]+)", WHOLE_LOAD_PLACEMENT.sub("均布到各层", query))
    for index in range(0, len(clauses), 2):
        text = clauses[index]
        if placed := COMPLETE_DECK_SUPPORT.search(text) or DECK_SUPPORT.search(text):
            if (FULL_SUPPORT_AREA.search(placed[0]) and not OTHER_ACCOUNT_OF_LOAD.search(text) and not UNREALIZED_OPERATION.search(text)
                    and not PLACEMENT_NEGATED.search(text[:placed.start()])):
                clauses[index] = text[:placed.start()] + "整面承托" + text[placed.end():]
    return "".join(clauses)


def unsupported_reason(field, query, name, comparison=False, *, outer_fit=None, operation=None, directed=False):
    use = query if operation is None else operation
    if assembly_state(use)[0]:
        return "现有记录只覆盖完整商品，无法确认拆改或缺件后的规格。"
    contact = _current_load_placement(use) if field == "load_limit" else use
    if field == "load_limit" and localized_load(whole_load_scope(contact)):
        return "当前资料只登记整件的承重，缺少所问部件或这一层的承重资料。"
    if field == "load_limit" and suspended_load(use):
        return "当前资料未登记悬吊、侧面固定或该接触点承担载荷的限值。"
    if comparison and field == "load_limit" and _unsupported_load_environment(use):
        return "现有承重资料未覆盖你描述的场地、承托面或组装状态。"
    if field in {"net_weight", "material", "load_limit"} and _unsupported_subject(query, name):
        return "现有记录只覆盖主体，没有查到问题所指部分的同项资料。"
    if field == "net_weight":
        for match in REMOVAL.finditer(query):
            object_text = re.split(r"的话|的时候|后|净重|重量|自重|多重", match["object"], maxsplit=1)[0]
            if object_text and not PACKAGING.fullmatch(object_text):
                return "当前净重记录未覆盖去除该部件后的状态。"
    if field == "fit_limit":
        outside = fit_uses_outer_dimensions(query, name) if outer_fit is None else outer_fit
        if about_external_dimensions(query) or NON_WIDTH.search(query) or outside:
            return "现有记录只覆盖能放入这款商品的物品宽度。请提供本款外尺寸后再核对。"
    if field == "time_limit" and clock_restart(use):
        return "规格卡只登记单次计时上限。断电后是否保留原进度，现有资料未说明。"
    changed_load = field == "load_limit" and (POINT_LOAD.search(contact) or UNSUPPORTED_LOAD_PURPOSE.search(use))
    if changed_load or field in ADDED_EFFECT and ADDED_EFFECT[field].search(contact):
        return "现有记录未覆盖额外的用途、对象或工况，无法据此确认。"
    if comparison and not directed and field in LIMIT_RELATION and not LIMIT_RELATION[field].search(query):
        return "请说明要核对的用法；仅有数值和单位无法确认应该使用哪项规格。"
    return None

