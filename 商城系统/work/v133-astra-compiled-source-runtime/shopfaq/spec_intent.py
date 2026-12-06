"""Small, conservative normalizations for typed specification questions."""

from fractions import Fraction
import re

from product_guidance import CN, number


NUMBER = rf"(?:\d+(?:\.\d+)?|[{CN}]+(?:[点點][{CN}]+)?)"
ASK = re.compile(r"多少|多重|多宽|多大|多长|多久|什么|啥|哪|怎么|能不能|可不可以|有没有|有无|吗|么|呢|咋|幾|唔|響|话我知|[行用装放]不[行用装放]")
WEIGHT_SHORT_FORM = r"多重|有多重|净重|自重|整件多少克|单件有多重|净的有多重|只算本体多重"
SHORT_SPEC = re.compile(rf"(?:那|它|请问|这个)?\s*(?:{WEIGHT_SHORT_FORM}|啥材质|什么材质|啥料的?|什么料的?|最大承重|能装多少|"
                        r"(?:还有)?(?:容量|材质|材料|用料|承重|续航|尺寸|配件|说明书)(?:是多少|怎么样|如何|多大|多少)?)[呀啊吗呢?？。]*")
SHORT_WEIGHT = re.compile(rf"(?:那|它|请问|这个)?\s*(?:{WEIGHT_SHORT_FORM})[呀啊吗呢?？。]*")
PART_SPEC = re.compile(r"(?:内胆|水箱|储水盒|盖子|遥控器|电源线|配件|滤网|支脚|座面|提手|替换件).{0,10}"
                       r"(?:材质|材料|容量|容积|多重|重量|净重|几克|多大|尺寸|多宽|能装|承重|额定功率)")
COMPONENT_SCOPE = re.compile(r"(?:滤芯|表带|拉链头|扶手|靠背|椅腿|椅脚|条腿|滑轮|轮子|提带|肩带|卡扣|托盘|"
                             r"螺丝|铆钉|支架|脚垫|盖板|边框|底座|侧板|隔板|抽屉|内衬|垫片|单层|单边|单角|每层|每格)"
                             r"(?:本身|自身|单独|这部分|那个|的)?(?:是|最|能|有|顶多|可以)?"
                             r".{0,7}(?:材质|材料|容量|容积|多重|重量|净重|几克|多大|尺寸|多宽|多长|能装|负重|承重|顶多|扛|撑|功率|用料|什么做的|什么做)")
PACKAGE_SPEC = re.compile(r"毛重|(?:带|连同|加上|含)(?:着|上)?(?:外)?包装.{0,14}(?:多重|重量|多大|尺寸|宽)|"
                          r"(?:运输毛重|装箱重|包装箱外|外包装的)(?:.{0,7}(?:尺寸|重|宽|高|长))?")
INSTALL_SPEC = re.compile(r"安装.{0,8}(?:开孔|开槽|开口|预留|净空|台面孔)|预留.{0,7}(?:间距|距|宽|高|深)|"
                          r"(?:窗口|墙孔|柜体开口|门洞).{0,5}(?:多宽|多大|尺寸|宽度|高度)|"
                          r"开孔.{0,6}(?:宽|尺寸|直径|多大)|散热间距|安装位")
SUBPART = re.compile(
    r"(?:(?:靠|贴|最|偏|右|左)?(?:上|下|前|后|两|四|一)(?:头|边|端|侧|角|腿|根|点|个孔)|"
    r"(?<!放)(?<!放在)(?<!搁)(?<!搁在)(?<!摆)(?<!摆在)(?:上|下|前|后|一)面|"
    r"(?:单|任一|一|一个|一个个|每|每一)(?:颗|块|片|只|脚|条|根|处|角|端|侧|点|排|格|仓|节|层|边|个零件)|"
    r"(?:接缝|缝线|衬里|扣子|上盖|外盖|密封圈|转轴|轴承|铰链|外壳|螺帽|铆接|帽沿|里布|胶条|边缘|"
    r"连接处|接口处|底部|上端|横杆|内桶|轮毂|内盖|外盖))"
    r"[^。！？!?；;]{0,12}(?:材料|材质|用料|哪种料|啥料|什么料|制[成造]|什么做|负荷|承重|载重|负重|能扛|能承|能顶|能压|扛得|"
    r"顶得|撑住|容量|容积|多重|几克|有多宽|有多高|多宽|宽度|尺寸|净重|多长|放多重|能放多少)"
)
UNBOUND_CONDITION = re.compile(
    r"(?:只在|只靠|改用|改为用|不装|没装|卸下|拆掉|拆除|拆了|去除|取下|拔了|换掉|"
    r"除掉|去掉|漏装).{0,14}(?:的情况下|之后|以后|的话|时[，,]|还(?:能|可)|能不能|"
    r"怎么|行吗|可以吗|承重|净重|能(?:塞|夹|放|盛|容纳)|多(?:大|小|宽|高|重|久))"
    r"|(?:受到|遭到|出现|遇到|当.{0,12}发生)(?:挤压|形变|变形|重击|摩擦|跳动|冲击|长压|漏电|断连)"
    r"|(?:低于|高于|超过|零下|摄氏|温度为).{0,9}(?:度|℃|温度).{0,12}(?:使用|能不能|承重|可不可以|容积)"
    r"|(?:户外|阳台|车里|冰箱|浴室|洗碗机|微波炉|烤箱|洗衣机|洗衣|暴晒|洗澡|淋雨|雨天)"
    r".{0,12}(?:时|的情况下|下运行|能不能|可不可以|继续|照样|还能|仍可|能放|可以放)"
    r"|(?:使用|负载|装|放).{0,8}(?:后|之后|以后).{0,13}(?:会不会|还能|能不能|还可以|仍然能)"
    r"|(?:哪怕|即使|如果|假如|要是|只要|必须|要求|考虑).{0,20}(?:改动|改装|多次|连续|持久在线|"
    r"浸泡|密封|防漏|火源|室内外|船上|行驶|离电|拔电|组装|使用者|落地|跌落|外界|酸|碱|温差|拆开)"
)
PACKAGE_ONLY = re.compile(r"^(?:就|只|是)?(?:不|没)(?:含|算|带|加上)|^(?:去掉|拆掉|拆开|去除)(?:外)?(?:包装|纸盒|外壳盒|盒子)")
DIMENSION_OBJECT = re.compile(r"(?:外边缘|最外沿|外轮廓|外壳|外边框|两个边|凸缘|凸出来|展开后|折起来|总外|实际占地|左到右|最外端|"
                              r"本体的?外|整体占|横截面|口沿|周长|周围一圈|径向|直径|壁厚|门框|门洞|"
                              r"安得下|选.{0,3}收纳袋|过.{0,3}门)")
OWNED_PART = re.compile(
    r"(?:这(?:件|个|一?款|台|只|把|双|套)|它|商品|产品|整件|整机)(?:本身)?的\s*"
    r"(?P<object>[\u3400-\u9fff]{1,12}?)(?:的|是|用的)?\s*"
    r"(?:(?:什么|哪种|啥)(?:材质|材料|料)|(?:材质|用料|重量|净重|尺寸|容量|承重|负重)是(?:什么|多少))")
ARTICLE_MODIFIER = re.compile(r"^(?:(?:额定|标准|标称|整个|整体|主体|本身|本体|结构|主要|实际|总|最大|最高|普通|原始|有效|空的|允许|净|上限|负荷|材料|材质|"
                              r"到底|一般|通常|实际|主要用的|用的是|的|是|为|用|具体|那个|这个|这款))+$")
SOLID_OBJECT = re.compile(r"平板(?!款)|ipad|笔记本电脑|笔电|电脑|登机箱|行李箱|手机|纸张|文件夹|卡纸|a[34]\s*纸")
PLACE_OBJECT = re.compile(r"装下|放下|装得下|放得下|装不装得下|放不放得下|装进去|塞进去|放进去")
GENERIC_ITEM = re.compile(r"^(?:请问|我想问|麻烦看下)?\s*(?:这[个件款台只]|那[个件款台只]|它|这个东西)")
ITEM_QUESTION = re.compile(r"多重|多沉|材质|材料|啥做|参数|规格|尺寸|容量|能装|装得下|能放|怎么卖|多少钱|重量|放不放|续航|充电")
SUBJECTLESS_SPEC = re.compile(r"^(?:(?:请问|想问一下|想了解一下|请教一下|麻烦问下|具体|一般|大概|好看|看起来不错|是挺好看的|"
                              r"这|它)(?:的|是)?[，,、\s]*)*"
                              r"(?:(?:是)?(?:什么|啥|哪种)(?:材质|材料|型号|规格)|"
                              r"(?:主体|部件|内胆|水箱|电池)?(?:材质|净重|尺寸|容积|容量|续航|寿命).{0,14}"
                              r"(?:多少|多大|多久|什么|咋样|怎么样|如何|多长)|"
                              r"(?:大|小)(?:盒|瓶|包|号|款)的?怎么卖|怎么卖|(?:还)?(?:能|可以)(?:装|放|用)(?:下|多少|几)"
                              r"|能装.{1,10}(?:吗|不|嘛)|(?:多少|几多)钱|(?:支持|能不能)快充"
                              r"|(?:表带|滤[芯网]|过滤网|配件|电池|充电线|电源线|线|螺丝|内衬).{0,12}"
                              r"(?:什么材质|啥材质|多久|多长|型号|更换|配套)|容易漏水|(?:有没|要不要|要自己)安装)")
ITEM_CAPABILITY = re.compile(r"尺码|穿多大|穿几码|怎么穿|怎么装|如何安装|自己安装|安装方式|怎么用|使用方法|"
                             r"装箱清单|配了|自带|配件|防水|漏水|更换|电池|保养|清洗|怎么洗")
NAMED_DEICTIC = re.compile(r"(?:这|那)(?:个|件|款|台|只|部|双|把|套)(?P<subject>[\u3400-\u9fffA-Za-z0-9-]{1,16}?)"
                            r"的(?:材质|材料|净重|自重|容量|承重|尺寸|重量|续航|年用电|年耗电|能效)")
GENERIC_SUBJECTS = frozenset({"商品", "产品", "东西", "物品", "型号", "款式", "机型", "整机", "主体", "本体", "这个", "那个"})
RECORD_SUBJECT = re.compile(
    r"(?:(?:整机|整件|主体|本体|款式|版本|型号|产品|商品|官方|原厂|规格(?:卡|表)|标称|额定|在册|登记|标注)(?:上|的)?)+"
)
CORRECTION = re.compile(r"改成|换成|改问|改选|更正为?|最后(?:还是|选|买的是)|最终(?:还是|选)|其实我选|"
                        r"(?:刚(?:才)?|我)?说(?:错|岔)了|搞错了|真正(?:要|想)查的是|"
                        r"(?:[，,。；;]|^)\s*(?:我)?(?:说的?是|问的?是|指的?是|我说的是|应该是|实际是|只想问|还是问|想查的?是)")
CONDITIONAL_APPLICATION = re.compile(
    r"(?:湿|沾水|浸水|下雨|雨淋|泡水|潮湿|冬天|严寒|结冰|冻成冰|解冻|高温|低温|室外|户外|冰箱里|暴晒|冷冻|热水|开水|"
    r"倾斜|不平|斜着|斜放|倒放|侧放|折起|折叠时|收拢|伸开|撑开|悬挂时|挂墙|垂直安装|水平安装|悬空|震动|颠簸|跑起来|站上去|跳|"
    r"冲击|偏心|集中受力|替换|混用|非原装|防漏|抗摔|能反复|长时间使用)"
    r".{0,20}(?:能不能|是否|仍然|还[能行]|也[能行]|吗|[行用装放]不[行用装放]|多大|多少|承重|定时|多久|容积|容量|净重|尺寸|材质)"
    r"|(?:承重|载重|容积|容量|计时|定时).{0,15}(?:带振动|在户外|雨淋|冲击|防漏|竖着|横放|倒过来)")
VALUE_CORRECTION = re.compile(rf"实际(?:是|为|测得|量出|称得|(?=\s*{NUMBER}))|准确(?:是|为|值是)|"
                              r"(?:重新(?:量|测|称)|重(?:测|称)|重量(?=了|过|得|一下))(?:了|后|得)?(?:是|为)?|"
                              r"更正为|(?:我|刚才|刚刚)?(?:说|记|报|录|看)(?:错|反|岔)了[，,\s]*(?:应该是|是|实际是)?")
CONTAINERS = "杯瓶份盒包袋个件盘箱壶罐桶碗盆块只支本"
COUNTED = re.compile(rf"(?<![第0-9.{CN}])(?P<count>{NUMBER})\s*(?P<container>[{CONTAINERS}])")
PER_BEFORE = re.compile(rf"(?:各(?:自)?(?:有|装|为|是|重)?|每(?:一)?[{CONTAINERS}](?:的)?(?:有|装着|装了|装|是|重|为)?|"
                        rf"单[{CONTAINERS}](?:是|有|装|重)?|一[{CONTAINERS}](?:是|有|装|重))[\s,，]*$")
PER_AFTER = re.compile(rf"^\s*(?:[/／]\s*[{CONTAINERS}]|每[{CONTAINERS}]|一[{CONTAINERS}](?:装|重|的)?|(?:一个|一份)的量)")
TOTAL = re.compile(r"一股脑|都(?:盛|倒|放|装|用)|全(?:盛|倒|放|装|塞)|一起|一回|一共|合计|总共|加起来|"
                   r"合着|合在一起|一趟|一锅|一次(?:[全都性]|能)|同一(?:锅|次)|同时")
INDIVIDUAL = re.compile(rf"(?<!不)(?<!没)(?<!不要)(?<!没有)分开|各自(?:装|倒|放|盛)|分别装|一[{CONTAINERS}]一[{CONTAINERS}]|"
                        r"只(?:倒|放|装)一|一次只|逐个|"
                        r"不(?:要)?一起|(?:并非|并不|不是|不会|不)(?:全|都)(?:要|会|准备|打算)?(?:倒|灌|盛|装|放)")
SHARED_BATCH_PLAN = (
    r"(?:水|液体|饮料|样品|货物)?(?:现在|这次|本次)?"
    r"(?:并非|并不|不是|不会|不)?(?:都|一起|一并|同时)(?:打算|准备|要|将)?(?:盛|倒|放|灌|装|摆)"
)
EXPLICIT_ADD = re.compile(r"相加|加(?:上|了|一份)|再(?:加|放|倒|搁)|另(?:放|加|装)|加起来|\+|合计在一起|"
                          r"(?:另有|还有).{0,50}(?:合计|一并|合在一起|一起(?:装|放|盛|塞|倒|灌))|"
                          rf"(?:两|二|三|四|[2-9])(?:份|杯|壶|批|包|罐|盆)[^，,。；;!?！？]{{0,12}}"
                          r"(?:一块|一起|一同|一并|全都|都|同时)(?:倒|放|盛|灌|装)(?:进|入|到|在)\s*(?:同|这|该|本)|"
                          r"(?:都(?:打算|要|准备)?(?:同时)?|一并|一同|一起)(?:倒|放|盛|灌|装)(?:进|入|到|在)"
                          r"\s*(?:我(?:们)?(?:的)?)?(?:同一|这|该|本)(?:一)?(?:个|只|件)?(?:桶|罐|瓶|壶|杯|容器)")
ACTIVE_RECEIVER = re.compile(
    r"(?:倒|盛|灌)(?:进|入|到)(?:我(?:们)?(?:的)?)?(?:同一|这|该|本)(?:一)?(?:个|只|件)?"
    r"(?:桶|罐|瓶|壶|杯|容器)"
)
TERMS = {
    "幾多": "多少", "有幾重": "有多重", "幾重": "多重", "點用": "怎么用", "點樣": "怎么",
    "係咩": "是什么", "乜嘢": "什么", "乜料": "什么料", "咩料": "什么料", "裝到": "装得下",
    "裝唔裝得落": "能不能装得下", "放唔放得落": "能不能放得下", "放得落": "放得下",
    "撐唔撐得住": "能不能撑得住", "頂唔頂得住": "能不能顶得住", "扛不扛得住": "能不能扛得住",
    "承重量幾多": "承重多少", "裝得晒": "可以装完", "淨重": "净重", "體積": "体积",
    "機身": "机身", "闊度": "宽度", "電池": "电池", "螢幕": "屏幕", "屏幕尺寸": "屏幕尺寸",
    "多沉": "多重", "几重": "多重", "啥材料": "什么材料", "材制": "材质", "才质": "材质", "重亮": "重量",
    "啥做的": "什么做的", "啥子": "什么", "多大分量": "多重", "承钟": "承重", "陈重": "承重", "荣量": "容量",
    "裝得下": "装得下", "承載": "承载", "能裝": "能装", "材料質地": "材质", "體重": "体重", "擺放": "摆放",
}
TERM_PATTERN = re.compile("|".join(map(re.escape, sorted(TERMS, key=len, reverse=True))))


def normalize_terms(query):
    return TERM_PATTERN.sub(lambda match: TERMS[match[0]], query)


def has_special_scope(query):
    if (PART_SPEC.search(query) or COMPONENT_SCOPE.search(query) or INSTALL_SPEC.search(query)
            or SUBPART.search(ACTIVE_RECEIVER.sub("倒入容器", query))):
        return True
    if any(not ARTICLE_MODIFIER.fullmatch(item["object"]) for item in OWNED_PART.finditer(query)):
        return True
    return bool(PACKAGE_SPEC.search(query) and not re.search(r"不(?:含|算|带)|不计|去掉|拆掉|去除", query))


def applies_only_under_extra_conditions(query):
    if CONDITIONAL_APPLICATION.search(query):
        return True
    return any(not PACKAGE_ONLY.match(fragment.strip()) and UNBOUND_CONDITION.search(fragment)
               for fragment in re.split(r"[，,。；;]", query)) or bool(
        UNBOUND_CONDITION.search(query) and not re.search(r"(?:去掉|拆掉|去除)(?:外)?(?:包装|纸盒|盒子)", query))


INSTANCE_ALTERATION = re.compile(
    r"(?<!不)(?<!没)(?<!未)(?<!没有)(?:改装|拆装(?:改动|改过)?|改(?:动|过配置)|重配|"
    r"(?:更换|换掉|换了?|替换|加装|拆除)(?:过|了)?[^，,；;。!?！？]{1,18}?)(?:过|了)?(?:之后|以后|后)"
)
INSTANCE_OBSERVATION = re.compile(r"目前|当前|实际|现在|实物|实测|重新(?:测|量|称)|(?:这|那)(?:件|台|只|把|款|辆)")
CATALOGUE_READ = re.compile(
    r"(?:只(?:想)?|还是|转而|接下来|仅)?(?:查|问|核对|看|按|读|报|给出|以)"
    r"(?:一下|一下子|的)?\s*(?:原版|原始|原厂|出厂|厂家|厂商|官方|认证表|额定|标称)"
)


def requests_changed_instance(query):
    """Recognize a request for observations of changed goods, which model files cannot provide."""
    change = INSTANCE_ALTERATION.search(query)
    if change is None:
        return False
    target = query[change.end():]
    instance = INSTANCE_OBSERVATION.search(target)
    if instance is None:
        return False
    original = CATALOGUE_READ.search(target)
    if original is None:
        return True
    first, second = sorted((original, instance), key=lambda match: match.start())
    return bool(re.search(r"[?？。；;]", target[first.end():second.start()]))


def about_external_dimensions(query):
    return bool(DIMENSION_OBJECT.search(query) or re.search(
        r"(?:外观|外部|外部实际|本体实际|占地|运输|上沿|台面|底面|开口|竖向|上下|垂直).{0,14}(?:长宽|多宽|多高|宽度|尺寸|高度|厚度)", query)
        or re.search(rf"(?:长度|高度|厚度|深度|长|高|厚|深|直径)(?:是|为|约)?\s*{NUMBER}\s*(?:厘米|公分|cm|毫米|mm|米)", query))


def needs_item(query):
    query = normalize_terms(query)
    return bool(SUBJECTLESS_SPEC.search(query) or SHORT_SPEC.fullmatch(query)
                or GENERIC_ITEM.search(query) and (ITEM_QUESTION.search(query) or ITEM_CAPABILITY.search(query)))


def selection_text(query):
    """Remove common confirmation words before testing an exact catalogue selector."""
    query = re.sub(r"^(?:我查的(?:是)?|我(?:问|说)的(?:是)?|型号(?:是)?|款式(?:是)?|就选|就|选择|选|是)\s*", "", query)
    return query.rstrip(" \t。！？!?，,")


def names_different_subject(query, allowed_names):
    return any(match["subject"] not in GENERIC_SUBJECTS and
               not RECORD_SUBJECT.fullmatch(match["subject"]) and
               not any(name.endswith(match["subject"]) or
                       match["subject"] in {"瓶子", "盒子", "架子", "凳子", "夹子", "壶子"}
                       and name.endswith(match["subject"][:-1]) for name in allowed_names)
               for match in NAMED_DEICTIC.finditer(query))


def measurement_pattern(units):
    # NFKC turns cm³ into cm3. A linear dimension cannot consume the prefix of
    # an area or volume; adjacent compound lengths such as 1m2cm still work.
    suffix = "|".join(re.escape(symbol) + (r"(?!\^?[23](?![a-z0-9]))" if symbol in {"m", "cm", "dm", "mm"} else "")
                      for symbol in sorted(units, key=len, reverse=True))
    return re.compile(rf"(?<![0-9.\-])(?:(?P<number>{NUMBER})\s*(?P<unit>{suffix})(?![a-z])(?P<half>半)?|"
                      rf"(?P<only_half>半)(?P<half_unit>{suffix})(?![a-z]))")


def measurement_values(text, units):
    """Return original quantity, unit and normalized rational, with no rounding."""
    pattern = measurement_pattern(units)
    values = []
    uncertain_count = False
    has_total = TOTAL.search(text)
    individual = INDIVIDUAL.search(text)
    counts = [(count, Fraction(number(count["count"].replace("點", "点"))))
              for count in COUNTED.finditer(text)]
    previous = None
    for match in pattern.finditer(text):
        raw, unit = match["number"], match["unit"] or match["half_unit"]
        if raw is None:
            numeric = Fraction(1, 2)
        else:
            numeric = Fraction(number(raw.replace("點", "点")))
        if match["half"]:
            numeric += Fraction(1, 2)
        normalized = numeric * Fraction(str(units[unit]))
        if re.search(r"(?:负|零下|[-−–])\s*$", text[max(0, match.start() - 5):match.start()]):
            return []
        before = text[max(0, match.start() - 42):match.start()]
        after = text[match.end():match.end() + 18]
        for_each = PER_BEFORE.search(before) or PER_AFTER.search(after)
        repeated = [(count, n) for count, n in counts if n > 1]
        if for_each and repeated:
            if not individual and (len(repeated) != 1 or not has_total):
                uncertain_count = True
            multiplier = repeated[0][1] if not individual and has_total and len(repeated) == 1 else 1
            if not 1 <= multiplier <= 1000 or multiplier.denominator != 1:
                return []
            label = match[0] if multiplier == 1 else f"{repeated[0][0][0]} × {match[0]}"
            values.append((label, normalized * multiplier))
            previous = None
        else:
            factor = Fraction(str(units[unit]))
            if previous and factor < previous[1] and normalized < previous[1] and not text[previous[0]:match.start()].strip():
                amount, total = values.pop()
                values.append((amount + match[0], total + normalized))
            else:
                values.append((match[0], normalized))
            previous = (match.end(), factor)
    if uncertain_count:
        return []
    if len(values) > 1 and not individual and EXPLICIT_ADD.search(text):
        return [(" + ".join(label for label, _ in values), sum(value for _, value in values))]
    return values
