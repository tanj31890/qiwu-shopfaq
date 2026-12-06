"""Keep a request for a measured quantity separate from a neighbouring catalogue label."""

import re


SHOE_INTERIOR = re.compile(
    r"(?:鞋垫|鞋里|鞋内|靴里|靴内).{0,10}(?:内长|多长(?!时间)|(?:几|多少)(?:厘米|毫米|公分))|"
    r"(?:脚尖|鞋头).{0,10}(?:后跟|脚跟).{0,8}(?:鞋|靴).{0,6}(?:多长|几厘米|多少厘米)|"
    r"鞋(?:子|靴)?(?:垫|内)(?:的)?(?:实际|实测)?(?:纵向)?长度|(?:鞋|靴)(?:垫)?内长"
)
SHOE_INTERIOR_FIELD = re.compile(r"(?:鞋垫|鞋|靴)内长|鞋垫(?:实测)?长(?:度)?|鞋内(?:实测)?长(?:度)?")
FIXING_DIMENSION = re.compile(
    r"(?:螺钉|螺丝|膨胀螺栓|墙塞)[^，。？！]{0,12}(?:牙距|螺距|螺纹|直径|长度|多长(?!时间)|多粗|几毫米|多少毫米)"
)
FIXING_FIELD = re.compile(r"(?:螺钉|螺丝|螺栓|墙塞).{0,8}(?:尺寸|规格|直径|长度|螺距|螺纹|型号)")
CAPACITY_QUESTION = re.compile(r"容积|(?:多少|几)(?:毫升|公升|升(?!温)|ml\b)", re.I)
CAPACITY_FIELD = re.compile(r"容积|容量|净含量|液体体积")
SELECTED_SIZE = re.compile(r"当前|现在|选中|点的|我选的|页面上")
SIZE_LABEL = re.compile(r"(?:床型|床号|尺寸档|尺码档|尺码|鞋号).{0,6}(?:字样|名称|标记|标签|标的是)|"
                        r"(?:写|标).{0,5}(?:哪种|哪个|什么)(?:床型|尺码|鞋号)")
SIZE_MEASUREMENT = re.compile(r"实测|内长|能兜|能包|合适|对照|换算|胸围|脚长|床垫厚|厘米|英寸|多少毫米")
CONTACT_SIDE = re.compile(r"贴(?:着|近)?.{0,7}(?:狗毛|皮肤|身子|身体|里面).{0,8}(?:那[一]?面|的?一?层|里布)|"
                          r"内[衬里]|里面(?:那|这)?(?:一)?层|贴身(?:的)?(?:面|那层)")
CONTACT_MATERIAL = re.compile(r"什么料|啥料|材质|什么(?:材|布)|啥(?:材|布)|用的.{0,3}料|衬的是")
EXCLUDE_CONTACT = re.compile(r"(?:不要|不问|不用|别(?:看|问|管)).{0,5}(?:内[衬里层]|里面|贴身)")
ALL_AXES = re.compile(r"长(?:度)?[、，,和与及×x\s]*宽(?:度)?[、，,和与及×x\s]*高(?:度)?|三个方向的(?:长短|尺寸)")
OTHER_AXES = re.compile(r"净空|内部|内侧|内尺寸|内长|外包装|装箱|可调范围|打开后|展开后|收起来")
LENGTH_UNIT = r"(?:毫米|厘米|公分|英寸|mm\b|cm\b|in(?:ch(?:es)?)?\b)"
LENGTH_ASK = re.compile(rf"(?:多少|几(?:个)?)\s*{LENGTH_UNIT}|{LENGTH_UNIT}(?:数值?|厚|宽)|"
                        r"实测(?:的)?.{0,5}(?:厚度|内径|宽度|尺寸)|多[宽厚]", re.I)
LENGTH_VALUE = re.compile(rf"\d(?:[\d.]*\d)?\s*{LENGTH_UNIT}", re.I)
MEASUREMENT_EXCLUDED = re.compile(r"(?:不用|不想|无需|不必|先不|别)(?:看|问|查|量|核对)|^(?:不看|不问|不查|不量)|"
                                  r"(?:知道|查到|核对过)了")
RING_INNER = re.compile(r"内孔|内径|戒圈内(?:侧|沿)|内圈.{0,6}(?:直径|多宽|宽度)")
RING_INNER_FIELD = re.compile(r"(?:戒圈|戒指|指环)?(?:实测)?(?:内径|内圈直径|内孔直径|内孔宽度)")
SOCK_THICKNESS = re.compile(rf"织层|织物.{{0,6}}(?:厚[度薄]|多厚)|布层|厚度|多厚|{LENGTH_UNIT}厚|"
                            rf"厚(?:几(?:个)?|多少)\s*{LENGTH_UNIT}", re.I)
SOCK_THICKNESS_FIELD = re.compile(r"(?:实测|织物|布料|织层|袜底|袜身)*(?:厚度)")
STONE_CARAT = re.compile(r"(?:多少|几(?:个)?|总(?:共|计))\s*克拉|克拉(?:总重|数)")
STONE_CARAT_FIELD = re.compile(r"克拉|(?:镶石|宝石|钻石)重量")
JEWELLERY = {"手链", "戒指", "耳饰", "项链", "饰品"}
TOTAL_LOAD_SCOPE = re.compile(r"整(?:个|套|排)(?:的)?(?:架子|挂架|挂钩|挂杆|衣架)|整架|总(?:承重|载荷|负载)|"
                              r"(?:所有|全部|每个|[一二两三四五六七八九十\d]+个).{0,6}(?:钩|挂点).{0,8}(?:都挂|一起|同时|合计)")
LOAD_ASK = re.compile(r"承重|载荷|负载|能承受|能承载|挂(?:多重|多少|几斤)|承(?:受)?(?:多重|多少|几斤)")
TOTAL_LOAD_FIELD = re.compile(r"(?:整架|整体|整套|整排|整件|合计|总)(?:最大)?(?:承重|载荷|负载)|最大总(?:承重|载荷|负载)")
COMBINED_STORAGE = re.compile(r"(?:整车|全车|所有层|整排|整套|整架)(?:的)?(?:一起挂|同时装|加在一起|装满|合计|总|[两三四五\d]+层同时)|"
                              r"(?:篮子|篮筐|架子|钩子|层板)(?:都|全部)?(?:同时|一起|合起来)(?:装|挂|放|载|承)|总(?:承重|负载|载荷)")
STORAGE_LOAD = re.compile(r"承重|负载|载荷|承受|(?:吊|装|挂|放|载|搁)(?:多少(?:重量|斤|公斤)|多重|几斤)")
SCOPE_SPLIT = re.compile(r"[，,。；;？！?!]")
SCOPE_CONTINUATION = re.compile(r"那(?:一)?(?:面|段|层|部分|块)|这(?:一)?(?:面|段|层|块)|^(?:这[套款把个]|它)|(?:写|说|标)它|"
                                r"^(?:品牌|官网|标签)?(?:上)?(?:标的|标了|写的是|写了|写成)")
OTHER_OFFER = re.compile(r"另一(?:款|种规格|个型号)|别的(?:款|型号|规格)|其他(?:款|型号|规格)|两款")
HEIGHT_ASK = r"多高|几(?:个)?(?:毫米|厘米|公分|英寸)|多少(?:毫米|厘米|公分|英寸)|高度|标[的为]多少"
WRITING_CORE = r"铅(?:笔)?芯|铅条|替芯|笔芯|笔尖|珠尖|笔头|出铅(?:口|的孔)"
CORE_GRADE = r"硬度|软硬|偏软|偏硬|(?:是|标|写|选).{0,4}\b(?:HB|[2-9]?[BH])\b"
DRINK_CATEGORIES = {"饮品", "绿茶", "红茶", "白茶", "乌龙茶", "花草茶", "普洱茶",
                    "香料茶", "冷泡茶", "抹茶", "冲调粉", "气泡饮", "茶饮浓缩液"}
CAFFEINE_SUBJECT = r"咖啡因|提神成分"
CAFFEINE_GRADE = r"归.{0,5}档|哪.{0,3}(?:档|级|等)|等级|级别|分档|有无|有没有|是否含|(?:高|低).{0,5}(?:低|中等)"
CAFFEINE_MEASURE = r"毫克|\bmg\b|多少(?:的)?咖啡因|咖啡因.{0,8}(?:具体|多少|数值)|(?:摄入|含有).{0,6}(?:几|多少)"
FORM_ASK = r"还是|哪.{0,4}(?:种|类)|(?:什么|哪种)(?:样子|形态)|售卖形态"
FORM_CUE = r"拆.{0,7}(?:包装|袋|盒)|打开.{0,6}(?:包装|袋|盒)|到手|拿出来|产品形态|售卖形态"
FORM_SUBSTANCE = r"散叶|散茶|茶叶|叶子|茶袋|茶包|粉|颗粒|整根|整粒|茶饼|浓缩液|气泡饮|产品形态|售卖形态"
FORM_EXCLUDED = r"怎么|如何|放多少|几(?:个|包|杯)|(?:保质|冲泡)期|包装材质|能不能|适不适合|有没有配"
FOOD_RECEIPT = re.compile(r"收到|收到了|实收|实物|我(?:刚)?拆了|拆开(?:一看|发现)|到货(?:后发现|了)|订单|买错|发错|发成|寄错|寄成|退货|换货|登记|售后|不一致|不一样|不符")
DRINK_RULES = (
    ("咖啡因标示", CAFFEINE_SUBJECT, CAFFEINE_GRADE,
     rf"{CAFFEINE_MEASURE}|过敏|失眠|孕|儿童|能不能|能否|是不是更|比.{0,8}更"),
    ("产品形态", FORM_CUE, FORM_SUBSTANCE, FORM_EXCLUDED),
)
FOOD_FIELD_LABELS = {"咖啡因标示": "咖啡因等级或有无标示", "产品形态": "售卖形态", "形态": "售卖形态"}
DRINK_UNLISTED = (
    (rf"(?:{CAFFEINE_SUBJECT}).{{0,18}}(?:{CAFFEINE_MEASURE})|(?:{CAFFEINE_MEASURE}).{{0,8}}(?:{CAFFEINE_SUBJECT})",
     r"咖啡因(?:具体)?(?:含量|数值)", "咖啡因的具体含量"),
    (r"(?:茶饼|茶砖|压制).{0,15}(?:直径|厚度|多厚|多宽|多少(?:厘米|毫米)|几(?:厘米|毫米))",
     r"(?:茶饼|茶砖).*(?:直径|厚度|尺寸)", "茶饼的实测尺寸"),
    (r"(?:茶叶|叶子|茶树|茶青).{0,20}(?:种植产地|产区|哪里种|哪儿种|(?:哪里|哪儿)采摘|哪个茶园摘)|"
     r"(?:哪里的|哪儿的|哪座山).{0,6}(?:种|采摘)",
     r"(?:种植|茶叶|茶树|茶青).*(?:产地|产区)|^(?:产地|产区)$", "茶叶的种植产地"),
)
TABLETOP_CATEGORIES = {"拼图", "立体拼图", "纸牌桌游"}
PUZZLE_PIECES = r"小(?:块|板块|板|片)|拼图块|片数|几片|多少片|(?:几|多少)块(?:拼图|要拼)"
PUZZLE_COMPLETED = r"拼(?:完|好|成|起来)|(?:合|对)好[以后]*|最后(?:那|一)?张图|整幅|成品"
PUZZLE_PACKAGE = r"(?:外包装|包装盒|盒子|盒装).{0,10}(?:长宽|有多大|多高|尺寸|多宽|多长|多少厘米|几厘米|占地)"
PUZZLE_PIECE_THICKNESS = r"(?:一|每|单)(?:个|片|小?块)?(?:拼图|板块|小片|碎片).{0,10}(?:厚度|厚|毫米)"
CARDS_PER_PLAYER = r"(?:每(?:一)?(?:个)?(?:人|位(?:玩家)?|玩家)|(?:开局|起手|开场|开牌)).{0,16}(?:发|摸|拿|抽).{0,8}(?:几张|多少张|张数)"
PLAYER_COUNT = r"(?:几|多少)(?:个|位)?(?:人|玩家)|(?:玩家|参与|游戏)(?:人)?数"
CARD_COUNT = r"(?:几|多少)张|张数|牌数"
TABLETOP_UNLISTED = {
    "拼图": (
        (PUZZLE_PACKAGE, r"(?:外包装|包装盒|盒子).*(?:尺寸|长宽|大小)", "包装盒尺寸"),
        (PUZZLE_PIECE_THICKNESS, r"(?:单片|单块|每片).*(?:厚度|厚)", "单片厚度"),
    ),
    "立体拼图": (
        (PUZZLE_PACKAGE, r"(?:外包装|包装盒|盒子).*(?:尺寸|长宽|大小)", "包装盒尺寸"),
        (PUZZLE_PIECE_THICKNESS, r"(?:单片|单块|每片).*(?:厚度|厚)", "单片厚度"),
    ),
    "纸牌桌游": (
        (CARDS_PER_PLAYER, r"(?:每人|每位玩家|起手|开局).*(?:牌数|张数)", "开局每位玩家的发牌数"),
    ),
}
TABLETOP_FIELD_LABELS = {"人数": "游戏人数", "牌数": "整副牌的张数"}
PUZZLE_RULES = (
    ("拼成尺寸", PUZZLE_COMPLETED,
     r"长宽|尺寸|横.{0,6}竖|多大的框|占.{0,4}多少|宽.{0,6}长|(?:多|几)(?:大|宽|长|厘米|英寸)",
     r"外包装|包装盒|盒子|每块|一小块|单片|厚|装得下|放得下|能不能放"),
    ("片数", PUZZLE_PIECES, r"多少|几|总数|片数", r"缺|丢|补|每(?:一)?块|单片|年龄|几岁|难度"),
    ("插画作者", r"画|图案|封面|插画", r"谁.{0,6}画|哪(?:个|位)(?:画师|作者)|谁.{0,4}执笔|作者是谁",
     r"版权|授权|能否转载|能不能转载"),
)
WRITING_UNLISTED = (
    (r"(?:线条|笔画|划痕|写出来的线|画出来的线).{0,10}(?:线宽|宽度|多宽|多粗|几毫米|多少毫米)|实测(?:的)?(?:线宽|笔画宽度)",
     r"线宽|笔画宽度", "落笔后的实际线宽"),
    (rf"(?:{WRITING_CORE}).{{0,12}}(?:从头到尾|头尾|全长|总长|实际长度|长度|多长(?!时间))",
     r"(?:铅芯|替芯|笔芯)(?:全长|长度)", "笔芯或铅芯从头到尾的长度"),
    (r"(?:笔杆|笔身|握位|握把).{0,10}(?:外径|直径|粗细|多粗|几毫米|多少毫米)",
     r"(?:笔杆|笔身|握位|握把)(?:直径|外径|粗细)", "笔身握持处的粗细"),
)
RETAIL_SCOPE_RULES = {
    **dict.fromkeys(DRINK_CATEGORIES, DRINK_RULES),
    "调味料": (("形态", FORM_CUE, FORM_SUBSTANCE, FORM_EXCLUDED),),
    **dict.fromkeys(("拼图", "立体拼图"), PUZZLE_RULES),
    "纸牌桌游": (
        ("人数", r"玩|一桌|一局|玩家|人数", PLAYER_COUNT,
         r"几岁|年龄|单独|线上|队伍|多少轮|几轮"),
        ("牌数", r"牌|卡片|卡牌", CARD_COUNT,
         rf"{CARDS_PER_PLAYER}|替换|补发|剩下|缺失|丢失"),
        ("品牌适用年龄", r"年龄|几岁", r"几岁|门槛|年龄(?:范围|要求)|从.{0,6}岁",
         r"适不适合|合不合适|能不能|安不安全"),
        ("玩法", r"牌|游戏|规则", r"怎么.{0,8}玩|如何.{0,8}玩|规则|怎么.{0,5}配对",
         r"怎么发|怎么抽|怎么算|几张|每轮|出牌顺序|完整"),
    ),
    "书写文具": (
        ("铅芯硬度", WRITING_CORE, CORE_GRADE,
         r"莫氏|抗折|折断|断芯|书写效果|与.{0,6}相比"),
        ("笔芯或笔尖规格", WRITING_CORE,
         r"直径|横截面|粗细|多[粗细宽]|多少毫米|几毫米|多少\s*mm|几\s*mm",
         r"线宽|笔画宽度|笔杆|笔身|握位|兼容|通用|能装|能塞|能用|从头到尾|全长|总长|实际长度"),
    ),
    "电脑外设": (
        ("键盘布局", r"全尺寸|全键|配列|键位排布|按键排布", r"比[例率]|百分[之比]|几成|全尺寸还是",
         r"毫米|厘米|桌面|左右(?:边|沿)|长宽|几(?:个)?键|按键数量|键数|键盘宽"),
        ("连接方式", r"连接|配对|连上|接上|接入", r"哪些|哪几|有(?:没有|什么)|还有什么|怎么|如何|能走",
         r"同时|几台|多少台|多台|切换|延迟|距离|续航|兼容|驱动|回报率|系统|倒是"),
        ("传感器", r"传感器|(?:感应|感测|追踪|跟踪|光学).{0,8}(?:芯片|元件|硬件)",
         r"型号|哪(?:个|款|颗)|什么(?:型|款)", r"能否替换|供电|维修|固件|刷新率|回报率"),
    ),
    "日常袜": (
        ("纤维标示", r"纱线|纤维|(?:毛|羊毛).{0,4}织|织.{0,6}(?:毛|料)",
         r"哪(?:一)?种|什么(?:料|纤维|毛)|用的是|成分名称|纤维名称",
         r"百分之|[%％]|比例|占比|含量|防水|防滑|会不会|耐磨"),
    ),
    "首饰": (
        ("镶石", r"镶石|镶(?:的|上去|嵌).{0,8}(?:石|钻|宝石)|石头|石料|宝石|钻石",
         r"哪(?:一)?(?:种|类)|什么(?:石料|材质|材料|石头|做)|是哪类|材料名称",
         r"克拉|尺寸|毫米|直径|分量|多少克|多重|造型|形状|轮廓|切工|有没有证书"),
        ("金属材质", r"金属|金层|链条|链节|爪托|戒圈|镀层",
         r"哪(?:一)?种金|什么金|金属.{0,8}(?:是什么|什么料|什么材质)|哪(?:一)?种(?:料|材质)",
         r"掉色|会褪|褪色|露底|实测|微米|过敏|镍|克重|净重|多少(?:克|毫米)"),
    ),
    "女士鞋靴": (
        ("闭合", r"搭扣|鞋带|带子|绑带|鞋面.{0,4}扣", r"怎么扣|如何扣|可调|调整|调松|调紧|扣紧",
         r"更换|换货|修理|替换|零件|有几条|长度|厘米|毫米"),
        ("鞋跟高度", r"鞋跟|后跟|跟高|后脚.{0,10}(?:撑|垫|抬).{0,5}(?:起|高)", HEIGHT_ASK,
         r"整个鞋|鞋底厚|内长|净空|靴口|外底|前掌|加厚垫"),
        ("靴筒高度", r"靴筒|靴帮|鞋帮.{0,12}(?:到|至|往上).{0,5}(?:口|上沿)|靴子.{0,6}(?:筒|上沿)", HEIGHT_ASK,
         r"围一圈|周长|围度|有多宽|内径|净空|筒围|能不能塞|腿围|小腿围|外包装|加厚垫"),
    ),
    "睡眠枕": (
        ("支撑度", r"软|硬|承托|支撑感", r"偏软|偏硬|(?:软|硬).{0,6}(?:一档|一些|还是|级别)|(?:承托|支撑感).{0,6}(?:哪|什么)",
         r"多少|几厘米|几毫米|有多高|压完|压实|侧睡|治|颈椎|矫正|会不会|睡姿"),
    ),
    "绘画文具": (
        ("纸面设计", r"背面|反面|翻到.{0,5}背后|后一面|背页",
         r"(?:能|可|拿来|用来).{0,6}(?:画|涂)|空白|留白|印(?:有|了|着|图)|有图",
         r"洇|透|渗|水彩|墨|纸张定量|克重|防水|吸水|磅|几张"),
    ),
}
RETAIL_HEIGHT_FIELDS = {"鞋跟高度", "靴筒高度"}

CHARGING_CATEGORIES = {"充电线", "充电器", "移动电源"}
CHARGING_UNLISTED = (
    (r"(?<!无)线(?:缆|材)?.{0,12}(?:多长(?!时间)|(?:几|多少)(?:米|厘米|英尺|英寸))|"
     r"(?:有没有|是否).{0,4}(?:标|写)(?:了|出|明)?(?:线长|线的长度)|"
     r"(?:线长|线(?:缆)?的?长度).{0,4}(?:多少|几米|多长)|^线长(?:呢)?\s*$|"
     r"(?:几|多少)(?:米|厘米|英尺|英寸).{0,5}(?:长|线)",
     {"线长", "内置线长", "随附线长"}, "线长"),
    (r"(?:两头|两端|两边|每一?头|各一?端).{0,14}(?:插头|接头|接口|连接器)|(?:插头|接头|接口|连接器).{0,8}(?:两头|两端)",
     {"线缆两端接口"}, "线缆两端接口"),
    (r"(?:每[个一]?口|单口|各个口|逐口|多口|同时充|(?:空着|闲着|剩下)的口).{0,18}(?:瓦|功率|分配)|"
     r"(?:功率|瓦数).{0,8}(?:分配|分到)",
     {"多口功率分配", "各端口功率"}, "所问端口使用条件下的功率分配"),
    (r"(?:屏幕|显示器|视频|画面).{0,10}(?:刷新率|多少赫兹|几赫兹)",
     {"刷新率", "视频刷新率"}, "视频刷新率"),
    (r"(?:实际|实测).{0,10}(?:充电功率|跑多(?:少)?瓦|能到多(?:少)?瓦|几瓦|多少瓦)",
     {"实测充电功率"}, "连接该设备后的实际充电功率"),
    (r"(?:数据传输|传输数据|拷贝数据|传数据|拷文件).{0,10}(?:速率|速度|带宽|Gbps)|"
     r"传输速率|(?:数据|标称|标示).{0,5}带宽",
     {"标示传输速率", "传输速率"}, "数据传输速率"),
)


def measured_field(rows, fields, label):
    for row in rows:
        for field in fields:
            if not label.fullmatch(field) or field not in row["fields"]:
                continue
            value = row["fields"][field]
            if value.get("unit") in {"mm", "cm", "in"} or LENGTH_VALUE.search(str(value.get("value", ""))):
                return True
    return False


def scoped_retail_field(rows, question, fields):
    if len(rows) != 1 or not rows[0].get("store", {}).get("source_url"):
        return None
    row = rows[0]
    category = row.get("category")
    if category in JEWELLERY:
        category = "首饰"
    clauses = [clause.strip() for clause in SCOPE_SPLIT.split(question) if clause.strip()]
    clauses = [clause for clause in clauses if not MEASUREMENT_EXCLUDED.search(clause)]
    text = " ".join(clauses)
    if OTHER_OFFER.search(text):
        return None
    # A scope must identify both the object and the requested property. Exclusions
    # apply across the active request, including units in a different clause.
    def identifies(subject, ask):
        for index, part in enumerate(clauses):
            if not re.search(ask, part, re.I):
                continue
            if re.search(subject, part, re.I):
                return True
            if index and SCOPE_CONTINUATION.search(part) and re.search(subject, clauses[index - 1], re.I):
                return True
        return False

    matches = [field for field, subject, ask, exclude in RETAIL_SCOPE_RULES.get(category, ())
               if not re.search(exclude, text, re.I) and identifies(subject, ask)]
    if len(matches) != 1 or matches[0] not in fields:
        return None
    field = matches[0]
    if field in {"产品形态", "形态"} and not re.search(FORM_ASK, text):
        return None
    if field in RETAIL_HEIGHT_FIELDS and not measured_field(rows, fields, re.compile(field)):
        return None
    return field


def retail_food_form_question(rows, question):
    """Recognize a prospective food-form question before trained receipt triage."""
    if len(rows) != 1 or FOOD_RECEIPT.search(question):
        return False
    category = rows[0].get("category")
    if category not in DRINK_CATEGORIES and category != "调味料":
        return False
    return scoped_retail_field(rows, question, ("产品形态", "形态")) is not None


def writing_unavailable(rows, question, fields):
    if len(rows) != 1 or rows[0].get("category") != "书写文具" or not rows[0].get("store", {}).get("source_url"):
        return None
    for clause in SCOPE_SPLIT.split(question):
        clause = clause.strip()
        if MEASUREMENT_EXCLUDED.search(clause):
            continue
        for request, field_pattern, label in WRITING_UNLISTED:
            if re.search(request, clause) and not any(re.search(field_pattern, field) for field in fields):
                return f"当前规格的品牌资料未列出{label}。"
        if (re.search(WRITING_CORE, clause) and re.search(CORE_GRADE, clause, re.I)
                and "铅芯硬度" not in fields):
            return "当前规格的品牌资料未列出铅芯硬度等级。"
    return None


def missing_lighting_detail(rows, question, fields):
    if len(rows) != 1 or rows[0].get("category") not in ("台灯", "壁灯", "吊灯", "吸顶灯", "落地灯"):
        return None
    if re.search(r"(?:涂层|镀层|漆膜|漆层).{0,15}(?:多厚|厚度|毫米厚|微米厚)", question) and not any("厚度" in f and re.search(r"镀|漆|涂", f) for f in fields):
        return "当前规格未列出表面涂层的厚度。"
    if re.search(r"透光率|透射率", question) and not any("透光率" in f or "透射率" in f for f in fields):
        return "当前规格未列出透光率，饰面名称无法确定透过光线的比例。"
    if ("灯罩饰面" in fields and not any(re.search(r"灯罩.*(?:材质|用材|材料)", f) for f in fields)
            and re.search(r"灯罩.{0,12}(?:实木|贴皮|贴木皮|木皮)|实木.{0,6}灯罩", question)):
        return "灯罩饰面是品牌的外观选项，无法据此确定灯罩的基材材质或是否为实木。"
    return None


def unavailable_topic(rows, question, fields):
    if not all(row.get("store", {}).get("source_url") for row in rows):
        return None
    category = rows[0].get("category")
    if not category:
        return None
    if len(rows) == 1 and (category in DRINK_CATEGORIES or category == "调味料"):
        if category in DRINK_CATEGORIES:
            for part in SCOPE_SPLIT.split(question):
                if MEASUREMENT_EXCLUDED.search(part.strip()) or OTHER_OFFER.search(part):
                    continue
                for request, evidence, label in DRINK_UNLISTED:
                    if re.search(request, part, re.I) and not any(re.search(evidence, field) for field in fields):
                        return f"当前规格的品牌资料未列出{label}。"
        supported = [rule[0] for rule in RETAIL_SCOPE_RULES[category]]
        topic = scoped_retail_field(rows, question, supported)
        if topic and topic not in fields:
            return f"当前规格的品牌资料未列出{FOOD_FIELD_LABELS[topic]}。"
    if len(rows) == 1 and category in TABLETOP_CATEGORIES:
        for part in SCOPE_SPLIT.split(question):
            if MEASUREMENT_EXCLUDED.search(part.strip()) or OTHER_OFFER.search(part):
                continue
            for request, evidence, label in TABLETOP_UNLISTED[category]:
                if re.search(request, part) and not any(re.search(evidence, field) for field in fields):
                    return f"当前规格的品牌资料未列出{label}。"
        supported = [rule[0] for rule in RETAIL_SCOPE_RULES[category]]
        topic = scoped_retail_field(rows, question, supported)
        if topic and topic not in fields:
            return f"当前规格的品牌资料未列出{TABLETOP_FIELD_LABELS.get(topic, topic)}。"
    if len(rows) == 1 and category in CHARGING_CATEGORIES:
        for part in SCOPE_SPLIT.split(question):
            if MEASUREMENT_EXCLUDED.search(part.strip()) or OTHER_OFFER.search(part):
                continue
            for request, evidence, label in CHARGING_UNLISTED:
                if evidence.isdisjoint(fields) and re.search(request, part, re.I):
                    return f"当前规格的品牌资料未列出{label}。"
    if "尺码" in fields and ("鞋" in category or "靴" in category) and SHOE_INTERIOR.search(question):
        if not any(SHOE_INTERIOR_FIELD.search(field) for field in fields):
            return "当前只有品牌尺码标示，资料未给出这双鞋从脚尖到后跟的实测内长。"
    if FIXING_DIMENSION.search(question) and not any(FIXING_FIELD.search(field) for field in fields):
        return "当前规格资料未列出所问的紧固件尺寸。安装方式一栏可用于核对固定位置。"
    if (re.search(r"储物罐|储物盒|收纳罐|水杯|水壶|饮水瓶|收纳瓶", category)
            and CAPACITY_QUESTION.search(question) and not any(CAPACITY_FIELD.search(field) for field in fields)):
        return "当前规格的品牌资料未列出标称容积。"
    clauses = [part for part in re.split(r"[，,。；;？！?]", question) if not MEASUREMENT_EXCLUDED.search(part.strip())]
    if ("戒指" in category and any(RING_INNER.search(part) and ("内径" in part or LENGTH_ASK.search(part)) for part in clauses)
            and not measured_field(rows, fields, RING_INNER_FIELD)):
        return "当前规格的品牌资料未给出戒圈内径的实测尺寸。"
    if (category in JEWELLERY and any(STONE_CARAT.search(part) for part in clauses)
            and not any(STONE_CARAT_FIELD.search(field) for field in fields)):
        return "当前规格的品牌资料未给出所问的镶石克拉数。"
    if ("袜" in category and any(SOCK_THICKNESS.search(part) and LENGTH_ASK.search(part) for part in clauses)
            and not measured_field(rows, fields, SOCK_THICKNESS_FIELD)):
        return "当前规格的品牌资料未给出袜子织物的实测厚度。"
    text = " ".join(clauses)
    if ("单钩承重" in fields and TOTAL_LOAD_SCOPE.search(text) and LOAD_ASK.search(text)
            and not any(TOTAL_LOAD_FIELD.fullmatch(field) for field in fields)):
        return "当前规格只列出单钩承重，品牌资料未给出整架同时使用时的总承重。"
    if category in ("家居收纳", "窄缝收纳推车", "浴室收纳") and COMBINED_STORAGE.search(text) and STORAGE_LOAD.search(text):
        if any(field.endswith("承重") for field in fields) and not any(TOTAL_LOAD_FIELD.fullmatch(field) for field in fields):
            return "品牌资料只列出部件的额定载荷，未给出同时使用时的总承重。"
    return None


def exact_reference(rows, question, fields):
    if len(rows) != 1 or not rows[0].get("store", {}).get("source_url"):
        return None
    attrs = rows[0]["store"]["attributes"]
    if SELECTED_SIZE.search(question) and SIZE_LABEL.search(question) and not SIZE_MEASUREMENT.search(question):
        choices = [field for field in ("尺寸", "尺码") if field in attrs and field in fields
                   and rows[0]["fields"][field]["value"] == attrs[field]]
        if len(choices) == 1:
            return choices[0]
    if "长 × 宽 × 高" in fields and ALL_AXES.search(question) and not OTHER_AXES.search(question):
        return "长 × 宽 × 高"
    # Bind the material cue to the same clause that identifies the layer.
    for clause in re.split(r"[，,。？！?]", question):
        if ("内层" in fields and CONTACT_SIDE.search(clause) and CONTACT_MATERIAL.search(clause)
                and not EXCLUDE_CONTACT.search(clause)):
            return "内层"
    return None
