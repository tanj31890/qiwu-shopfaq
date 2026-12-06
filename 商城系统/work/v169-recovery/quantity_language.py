"""Read the object and scope of a Chinese quantity or accessory question."""

import re


PACKAGE_UNITS = "套盒包箱袋罐筒匣联筐瓶桶"
ITEM_UNITS = "个只枚片件颗张支块根份条本把副对组床卷台双扇粒门盏样种节"
NUMBER = re.compile(rf"多少|几[{ITEM_UNITS}{PACKAGE_UNITS}]?")
PACKAGE = re.compile(
    rf"(?:每(?:一|个)?|一(?:整|个)?|单(?:一|个)?|原(?:装)?|整|这(?:一|个)?|本)(?:大|小)?([{PACKAGE_UNITS}])|"
    rf"([{PACKAGE_UNITS}])(?:子)?(?:里面|里头|内侧|内|里|中|装(?:中|内|里))"
)
PACKAGE_CONTEXT = re.compile(r"包装|开箱|拆(?:开|箱|封)|开[盒袋]|随[盒包箱袋桶瓶套]|出厂配置|[外内][盒箱袋]|[盒袋箱]装")
SUPPLY = re.compile(
    r"随附|附带|附送|附赠|自带|配送|随货|跟着|标配|配发|赠送|配给|配套给|(?:另(?:外|行)?|额外)买|单独(?:买|配)|自备|带不带|配不配|给不给|送不送|"
    r"(?:一起|一块儿?|一道|一同|顺便)(?:给|拿|发|带|装|配|附)|随(?:这(?:一|几)?|同|整)(?:[组套盒瓶件]|商品)|"
    r"(?:会不会|是否|会|有没有|有无)(?:额外|另外|多)?(?:给|送|带|配)"
)
PRESENCE = re.compile(r"有没有|有无|有不有|是否|会不会|给不给|带不带|送不送|带没带|配不配|需不需要|用不用|要不要|(?:吗|吧|(?<!什)么)$|还是")
SUPPLY_SLOT = re.compile(
    r"(?:(?:有没有|有无|会不会)(?:额外|另外|多)(?:给|送|带|配|放|装)|有没有|有无|有不有|是否有|会不会(?:有|给|配|送|带)|给不给|带不带|送不送|配不配|带没带|有(?:配|附|带)(?!件|合|方)|"
    r"随附(?:有)?|附带(?:有)?|附送(?:有)?|附赠(?:有)?|自带(?:有)?|赠送(?:有)?|标配(?:有)?|"
    r"包含(?:有)?|包括(?:有)?|配(?:了|有)|送(?:了|有)?|带(?:了|有)?|给(?:到|了|有)?|拿(?:到|出来|出)|取(?:到|出)|收到|领到|"
    r"(?:另(?:外|行)?|额外|单独)(?:买|配|准备)|有)\s*"
)
PURCHASE = re.compile(
    r"(?:买|拍|订|购|下单)(?:了|过|到|下|入)?(?:总计|总共|一共|共)?\s*$|"
    r"(?:订单|这单|这一单|这笔|这次)(?:里|上|中)?(?:买|订|下单)?(?:了|有|包含|记录了)?(?:总计|总共|一共|共)?\s*$"
)
CAPACITY = re.compile(
    r"(?:能|可|可以|最多|容得下|能不能|能否)(?:够|以|同时|用来|最多|装下)?"
    r"(?:容纳|放置|承放|装载|容下|收纳|放|装|塞|盛|挂|搁|摆|晾|吊|夹|铺|架|托|撑|放下|装下|塞下|挂下|带得下|承载)(?:得?下|着|住|进去)?|"
    r"(?:容纳|挂得下|装得下|放得下|塞得下|盛得下|收得下|装得进|放得进|容得下)"
)
REQUIREMENT = re.compile(
    r"(?:需要|需用|须用|得用|要用|少不了|离不开|得|要)(?:备齐|备|自备|准备|购买|配备|配|补|加|装上|装|用|放|加装|另买)?|"
    r"(?:装配|安装|装好|拼装|运行|开机|组装|正常使用)(?:一.{0,4})?(?:用|需|得|要)"
)
REQUIRED_OUTCOME = re.compile(r"才(?:能|够|行|装|可)|方能")
COUNT_VERB = re.compile(r"拿到|拿出(?:来)?|取出|取到|分到|领到|收到|找到|看到|数出|数得出|算出|凑齐|有|含|放|装|配|带|给|送|附")
NON_QUANTITY = re.compile(
    r"多少钱|多少元|几块钱|几元|几毛|价格多少|多少费|需要花钱吗|要加钱吗|要另收费|多少钱买|运费|退款|"
    r"多少(?:毫米|厘米|公分|英寸|伏|瓦|安培|毫升|升|千克|公斤|克|斤|毫克|分钟|小时|天|百[分级])|"
    r"几(?:毫米|厘米|公分|英寸|伏|瓦|安培|毫升|升|千克|公斤|克|斤|分钟|小时|天)|"
    r"(?:成分|配料|材质|材料|电压|规格|涂层|镀层|孔径|长度|宽度|高度|深度|厚度|湿度|硬度|外径|内径|颜色|外观)(?:是|有|多少|怎么样)"
    r"|什么(?:材质|颜色|外观|成分|材料)|配料表|过敏原|添加剂|(?:含不含|含有|包含|还有|有无|有没有含?)(?:乳制品|酒精|咖啡因|乳糖|坚果|奶|盐|糖)(?![包袋瓶罐粒片])"
)
BARE = re.compile(r"^(?:(?:请问|想问|问下|想知道|想确认|这个|这件|这款|这里|里面|里头|原来|一共|到底)\s*)*(?:有|配|带|给)?\s*$")
LEFT_TRIM = re.compile(r"^(?:(?:请问|想问(?:一下)?|问下|想知道|想确认|麻烦(?:看下|确认)|帮我(?:查下|看下)|我想(?:问|确认)|给我(?:查|看)|这个|这件|这款|它|一共|到底|既有|有些|里面|里头|内侧|(?:装配|组装|安装|使用)(?:时|的时候))\s*)+")
RIGHT_TRIM = re.compile(r"(?:来着|了吧|了吗|是不是|对吧|是吗|没有|[吗么嘛呢呀啊吧了哦哈])+$")
CLAUSE_END = re.compile(r"(?<=\w)\s*(?:还是|需要|才够|才能|才行|才可以|才合适|就够|够用|分别|都要|多少|不要|另外买|要另|另买|算够|合适|可以吗|要不要|一起(?:装|带|给|塞|配)).*$")
GENERIC = {"东西", "这个", "这款", "这件", "这块", "它", "它们", "我", "我们", "你", "里面", "里边", "下面", "那里", "这儿", "配件", "吗", "么", "来着", "啥", "什么", "有", "能", "个", "只", "件", "多少", "分装", "装好", "拿出来", "点数", "不用", "不必", "不需要", "不需"}
LOCAL_QUANTITY = re.compile(r"(?:(?:大约|大概|一共|至少|最少|总共|实际|另外|还|约)\s*)*")
VOLUME = re.compile(r"(?:容量|容积|液体量|液体体积)(?:是|能有|有|为)?(?:多少|多大)(?:\s*(?P<label_unit>毫升|公升|升|ml|l))?|(?:多少|几)\s*(?P<unit>毫升|公升|升|ml|l)(?!级)", re.I)
COMPATIBILITY = re.compile(r"(?:可不可以|能不能|能否|是否|可以|可|能)?(?:同时)?(?:适不适合|适用|适配|兼容|支持|用于|用在|搭配|配合|接到|替代|顶替|换用)\s*(?P<entity>.+)")
COMPATIBILITY_QUESTION = re.compile(r"(?:能|可|可以|能不能|能否|是否|不)(?:相互|互相)?(?:通用|兼容|混用|换用|搭配)(?:吗|么|不|吧)?$")
COMPATIBILITY_CONTEXT = re.compile(r"(?:挪去装|换去装|移去|挪到|移到|搬到|换到|装到|装在|装上|用在|接到|配到|配合|搭配|接上|装)(?P<entity>.+)")
NOUN_TRAILER = re.compile(r"(?:收到的?是|配到的?是|给到的?是|拿到的?是|拿到的|附的是|能给到吗|一起给我|一起给|一块儿?给|随后给)$")
TOPIC_FOCUS = re.compile(r"(?:(?:如果|要是)?(?:我)?(?:只(?:想|要)?(?:先)?(?:数|问|核对|确认|查)|就确认|主要想问|需要核对的是))\s*")
TOPIC_MODIFIER = re.compile(r"(?:^.{1,8}(?:用的|要用的|装的|放的)|^带.{1,5}的|^能(?:卸|取|拆|拿)(?:下|掉|出)来的|^能(?:卸|取|拆|拿)(?:下|掉|出)的|^(?:两侧|两边|左右(?:两边)?|内侧|外侧|旁边|旁侧|上面|下面|额外|另外|备用|替换用)的)")
COUNT_NOUN = re.compile(r"(?:件数|个数|数量)(?:能|可以|可否|能否|是否|帮|查|核|是|有|呢)")
SWITCH_TARGET = re.compile(r"(?:换成|改用|改成|换用)\s*(?P<entity>[^?？]+)$")
SUBSTITUTION = re.compile(
    r"(?P<modal>能不能|可不可以|能否|可否|是否|不能|不可以|可以|能|可)?\s*"
    r"(?:使用|采用|用|拿|以|把|将)\s*(?P<entity>[\w\-· ]{1,42}?)\s*(?:来|去)?"
    r"(?:充当|作为|当作|当成|当|代替|替代|顶替)(?P<role>.+)"
)
SUBSTITUTION_QUESTION = re.compile(r"能不能|可不可以|能否|可否|是否|会不会|行不行|可行不|[吗么吧]$|能用不$")
SUBSTITUTION_FOLLOWUP = re.compile(r"^(?:这样|这么|那样)?(?:用的话)?(?:会不会不(?:合适|兼容|匹配)|能不能用|是否合适|行不行|会不会有问题)$")
JOINED_CONTENT = re.compile(r"(?:连同|连带)(?P<item>[\w\-·]{1,22}?)(?:一起|一同|一道)(?:装|放|给|发|寄|附|配)")
COLLOQUIAL_SUPPLY = re.compile(rf"(?:带|配|附|送)(?:一)?[{ITEM_UNITS}{PACKAGE_UNITS}](?P<item>[\w\-·]{{1,22}}?)(?:不|吗|么)$")
PACKED_FORM = re.compile(r"(?:分好|分成|分装成|分装为|分装在|各自装进)(?P<item>(?:独立(?:的)?|单独(?:的)?|分开的)?(?:小|内)?(?:袋|包|盒|瓶))")
PACKED_WITH = re.compile(r"(?:一同|一起|一道|顺带)(?:配|附|给|送|放)(?P<item>.+)$")
ORDER_SELECTION = re.compile(r"下单|订单|拍下|结算|成交")
CHOSEN_AMOUNT = re.compile(r"(?:勾(?:选)?|挑|选(?:购)?)(?:了|过|定)(?:共|总共|一共)?$")
SOURCE_REPORT = re.compile(r"(?:品牌|厂家|产品|包装|官网|说明书|商品页|资料|文章).{0,8}(?:标注|标明|写(?:着|的|过|了|是)|列明|记载)")
BOUND_NOUN = re.compile(
    r"(?:把|将)(?P<placed>[\w\-·]{1,20}?)(?:单(?:独)?(?:拿|取)|拿|取|单数|数一数|(?:一同|一起)?(?:附|放|装)(?:在|进|入))|"
    r"^(?P<packed>[\w\-·]{1,16}?)(?:合在|装在|装成|分装在)|"
    r"(?:在|只算|只看)(?P<holder>[\w\-·]{1,16}?)(?:里|内|中)(?=实际|能|可|的|这边|$)|"
    r"(?:留在|落在|汇到|流到|汇进|流进)(?:上面|下面|上边|底下|底部)?的?(?P<destination>[\w\-·]{1,16})$"
)
PREDICATE_START = re.compile(
    r"^(?:(?:在|从|往)(?=[这那里内外上下前后包盒箱])|把(?=它|这|那|放|拿|装|收|拆)|"
    r"随[货包箱套]|给我|给你|一起(?:给|发|拿|带)|一块儿?给|会(?:跟|同|拿|给|带)|"
    r"出厂(?:已经|随)|已经(?:随|有|装)|能否|只好|才|能不能|需要|算(?:下来|起来)|面没写|边没写|没写|没标|没说|有写|有标|没有写|没有标)"
)
META_CONTINUATION = re.compile(r"^(?:还是|或者|还是说).{0,10}(?:没写|未写|没标|没说|未公布|未列明|没注明|没有注明|没有说明)$")


def package_units(text):
    text = re.sub(r"(?<!每)(?<!一)(?<!单)包装", "", text)
    return {a or b for a, b in PACKAGE.findall(text)}


def clean_noun(text):
    text = LEFT_TRIM.sub("", text.strip(" :：的"))
    text = re.sub(r"^(?:里边|内里)?(?:那种|这种|那款|那把|这把|那只|这只|那份|这份|这样一[个只件把])", "", text)
    text = NOUN_TRAILER.sub("", text)
    core = TOPIC_MODIFIER.sub("", text)
    if len(RIGHT_TRIM.sub("", core).strip(" 的")) > 1:
        text = core
    text = re.sub(r"^(?:(?:用来|用于).{1,8}|.{1,12}时能.{1,8})的", "", text)
    text = CLAUSE_END.sub("", text)
    text = RIGHT_TRIM.sub("", text).strip(" :：的")
    if (not text or text in GENERIC or len(text) > 20 or PREDICATE_START.search(text)
            or SOURCE_REPORT.search(text) or not re.fullmatch(r"[\w\-· ]+", text)):
        return ""
    return text


def front_noun(prefix):
    # A named object can be topicalized before the interrogative. Ignore the
    # owner, package and request words surrounding that noun slot.
    prefix = re.split(r"(?:里面|里头|包装内|包装里|随附的|带来的|附带的|配的|给的|送的|中的|里的|要用的)", prefix)[-1]
    prefix = re.sub(r"^(?:这?(?:笔|次|单)|我|我们|订单里|这(?:一|整)?[套盒包箱袋])(?:的)?", "", prefix)
    prefix = PACKAGE.sub("", prefix)
    prefix = re.sub(r"在$", "", prefix)
    prefix = re.sub(r"(?:会|是否|也会|能|能不能)?(?:跟|随|同|与).{1,16}(?:一起|一块儿?|一道)$", "", prefix)
    prefix = NOUN_TRAILER.sub("", prefix)
    prefix = re.sub(r"(?:总共|一共|到底|一台|一件|总计|共|有|够|会不会|会|是否|能|可|接着|收到了|随货|里面|里头|内|里|下单|买了|订了|装了|凑齐了?|这次|这单|我们|我)+$", "", prefix)
    return clean_noun(re.sub(r"在$", "", prefix))


def prior_topic(clause):
    """Only carry a bounded noun topic or a clause explicitly focusing an object."""
    focus = TOPIC_FOCUS.search(clause)
    if focus:
        return clean_noun(clause[focus.end():])
    bound = BOUND_NOUN.search(clause)
    if bound:
        return clean_noun(next(value for value in bound.groups() if value))
    placed = re.search(r"(?:盒|箱|袋|套|包)(?:子)?(?:里|内|外|里面|内侧)的(?P<object>.+)$", clause)
    if placed:
        return clean_noun(placed['object'])
    if (re.search(r"不是|不算|准备|打算|想把|买了|订了|先说|再说|开箱|拆开|放进|另外问|包装", clause)
            or package_units(clause)):
        return ""
    return clean_noun(clause)


def count_slot(clause, number, before):
    suffix = clause[number.end():]
    # A classifier can be part of the number match, or follow 多少 separately.
    # The suffix after a classifier is the slot for the counted object.
    classifier = number.group()[-1] if len(number.group()) > 1 and number.group()[-1] != "少" else ""
    if not classifier and suffix[:1] and suffix[:1] in ITEM_UNITS + PACKAGE_UNITS:
        classifier, suffix = suffix[:1], suffix[1:]
    noun = clean_noun(suffix)
    if not noun and before:
        noun = front_noun(before)
    return noun, classifier


def last_match(pattern, text):
    return next(iter(reversed(list(pattern.finditer(text)))), None)


def quantity_frame(clause, inherited_scope):
    quantity = last_match(NUMBER, clause)
    if not quantity or NON_QUANTITY.search(clause):
        return None
    left = clause[:quantity.start()]
    purchase = PURCHASE.search(left)
    capacity = last_match(CAPACITY, left)
    required = last_match(REQUIREMENT, left)
    if required and not LOCAL_QUANTITY.fullmatch(left[required.end():]):
        required = None
    supply = last_match(SUPPLY, left)
    container = package_units(clause)
    unit = next(iter(container)) if len(container) == 1 else None

    if purchase or (ORDER_SELECTION.search(left) and CHOSEN_AMOUNT.search(left)):
        noun, classifier = count_slot(clause, quantity, left[:purchase.start()] if purchase else "")
        return {"kind": "purchase", "object": noun, "unit": classifier or None}
    if capacity and (not required or capacity.end() > required.end()):
        noun, _ = count_slot(clause, quantity, "")
        return {"kind": "capacity", "object": noun, "unit": unit}
    if (required and (not supply or required.end() > supply.end())) or REQUIRED_OUTCOME.search(clause[quantity.end():]):
        noun, _ = count_slot(clause, quantity, left[:required.start()] if required else "")
        return {"kind": "required", "object": noun, "unit": unit}
    verb = last_match(COUNT_VERB, left)
    context = bool(container or PACKAGE_CONTEXT.search(left) or supply or inherited_scope)
    fronted = bool(verb and LOCAL_QUANTITY.fullmatch(left[verb.end():]) and front_noun(left[:verb.start()])
                   and not re.search(r"(?:上|侧|尾|底|表面|接口)有$", left))
    if not context and not (verb and BARE.fullmatch(left)) and not fronted:
        return None
    noun, classifier = count_slot(clause, quantity, left[:verb.start()] if verb else left)
    if noun and classifier and classifier in PACKAGE_UNITS and re.search(r"分装|独立装|封装成", left):
        noun = classifier + noun
    return {"kind": "count", "object": noun, "unit": unit}


def inclusion_frame(clause, inherited_scope):
    if NON_QUANTITY.search(clause):
        return None
    container = package_units(clause)
    unit = next(iter(container)) if len(container) == 1 else None
    item_slot = COLLOQUIAL_SUPPLY.search(clause)
    if not item_slot and PRESENCE.search(clause):
        item_slot = JOINED_CONTENT.search(clause) or PACKED_FORM.search(clause) or PACKED_WITH.search(clause)
    if item_slot and (noun := clean_noun(item_slot['item'])):
        return {"kind": "included", "object": noun, "unit": unit}
    if not PRESENCE.search(clause):
        return None
    if not (SUPPLY.search(clause) or container or PACKAGE_CONTEXT.search(clause) or inherited_scope):
        return None
    bound = BOUND_NOUN.search(clause)
    if bound and bound['placed']:
        return {"kind": "included", "object": clean_noun(bound['placed']), "unit": unit}
    slot = last_match(SUPPLY_SLOT, clause)
    before, after = (clause[:slot.start()], clause[slot.end():]) if slot else (clause, "")
    if slot and PACKAGE_CONTEXT.search(after) and re.match(r"(?:放|装)(?:进|在|入)", after):
        after = ""
    after = re.sub(rf"^(?:一[{ITEM_UNITS}{PACKAGE_UNITS}]|随货的|附带的|额外的)\s*", "", after)
    noun = clean_noun(after) or front_noun(before)
    if not after.strip("吗么吧呢 ") and re.search(r"(?:买|购|订)(?:了)?这(?:件|款|个|套|盒)", before):
        noun = ""
    return {"kind": "included", "object": noun, "unit": unit}


def volume_frame(clause, volume):
    prefix = clause[:volume.start()]
    capacity = last_match(CAPACITY, prefix)
    physical_verb = re.search(r"(?:盛装|装下|盛下|盛|容纳|装|放)\s*$", prefix)
    source = prefix[:capacity.start()] if capacity else prefix[:physical_verb.start()] if physical_verb else prefix
    source = re.sub(r"(?:(?:合起来|加起来|(?:装|盛|塞)满(?:后)?|那格|该槽|这个|大约|大概|约))+$", "", source)
    source = re.sub(r"(?:容量|容积|液体量|液体体积)?(?:最大|最多)?(?:是|为|有|最多|能|可|大约)+$", "", source)
    if re.fullmatch(r"(?:大约|大概|约|约莫|那格|该槽|这个)", source):
        source = ""
    unit = (volume['label_unit'] or volume['unit'] or '').lower()
    unit = {"ml": "毫升", "l": "升", "公升": "升"}.get(unit, unit)
    return {"kind": "volume", "object": front_noun(source), "unit": unit or None}


def compatibility_entity(match):
    noun = re.sub(r"^(?:我|我们)(?=(?:的|另一|这|那))", "", match['entity']).lstrip("的")
    noun = re.sub(r"^(?:同时|分别)?(?:适配|兼容|搭配|接入)", "", noun)
    noun = clean_noun(noun)
    return re.sub(r"(?:上|下)(?:使用|安装)?$", "", noun)


def substitute_entity(clause, previous, terminal_question=False):
    """In 'use X as Y', the noun governed by the use verb is the candidate."""
    match = SUBSTITUTION.search(clause)
    if not match or not (SUBSTITUTION_QUESTION.search(clause) or (terminal_question and match['modal'])):
        return ""
    candidate = match['entity']
    if re.fullmatch(r"(?:它|这个|这一款|这种|该款)(?:临时|暂时|先|暂且)?(?:拿|用)?", candidate):
        introduced = SWITCH_TARGET.search(previous)
        if introduced:
            return compatibility_entity(introduced)
        # The pronoun is the selected item. The counterpart after the
        # substitution predicate is the item whose compatibility needs checking.
        counterpart = clean_noun(match["role"])
        return "" if counterpart in {"原配", "替换件", "替代", "原件"} else counterpart
    return clean_noun(re.sub(r"(?:一同|一起|同时)$", "", candidate))


def syntax_frame(text):
    """Recover the frame of the last locally expressed question."""
    clauses = [part.strip() for part in re.split(r"[，,。；;?!！？]", text) if part.strip()]
    for index in range(len(clauses) - 1, -1, -1):
        clause = clauses[index]
        if META_CONTINUATION.fullmatch(clause):
            continue
        previous = clauses[index - 1] if index else ""
        previous_units = package_units(previous)
        continuation = (re.search(r"^(?:(?:我)?(?:想问|问的是|问))?(?:它)?(?:里面|里头|内有|还有|还(?:附|配)|这[套盒包箱袋]|随货)", clause)
                        or re.search(r"(?:能|会|可以|还能)(?:拿到|拿出|取出|数出|看到)", clause)
                        or re.match(r"(?:总共|一共|共计)(?:几|多少)|不(?:用|必|需(?:要)?)(?:另(?:外|行)?|额外|单独)(?:买|配|准备)", clause)
                        or COUNT_NOUN.search(clause))
        inherited = bool(continuation and (PACKAGE_CONTEXT.search(previous) or previous_units))
        volume = VOLUME.search(clause)
        if volume and not re.search(r"净含量|每(?:[一瓶盒袋])|标了|标注|实付|多少(?:元|钱)", clause):
            frame = volume_frame(clause, volume)
            if not frame['object']:
                frame['object'] = prior_topic(previous)
            return frame, False
        if NON_QUANTITY.search(clause):
            return None, True
        replacement = substitute_entity(clause, previous, index == len(clauses) - 1 and text.rstrip().endswith(('?', '？')))
        if not replacement and SUBSTITUTION_FOLLOWUP.fullmatch(clause):
            replacement = substitute_entity(previous + clause, clauses[index - 2] if index > 1 else "")
        if replacement:
            return {"kind": "compatibility", "object": replacement, "unit": None}, False
        target = COMPATIBILITY.search(clause)
        if target and (PRESENCE.search(clause) or re.search(r"能否|能不能|适不适合|可以|适配|兼容|可不可以", clause)):
            if re.search(r"用(?:它|这(?:种|款)|该款)(?:来)?(?:替代|代替|顶替)", clause):
                target = SWITCH_TARGET.search(previous) or target
            noun = compatibility_entity(target)
            if noun:
                return {"kind": "compatibility", "object": noun, "unit": None}, False
        if COMPATIBILITY_QUESTION.search(clause) and (target := COMPATIBILITY_CONTEXT.search(previous)):
            noun = compatibility_entity(target)
            if noun:
                return {"kind": "compatibility", "object": noun, "unit": None}, False
        if SOURCE_REPORT.search(clause) and not SUPPLY.search(clause) and not NUMBER.search(clause):
            return None, True
        if COUNT_NOUN.search(clause) and (inherited or PACKAGE_CONTEXT.search(clause) or package_units(clause)):
            prefix = clause[:COUNT_NOUN.search(clause).start()]
            topic = front_noun(prefix).rsplit('的', 1)[-1]
            frame = {"kind": "count", "object": topic, "unit": None}
        else:
            frame = quantity_frame(clause, inherited) if NUMBER.search(clause) else inclusion_frame(clause, inherited)
        if frame:
            if not frame["object"] and frame["kind"] in {"count", "included"}:
                frame["object"] = prior_topic(previous)
            if (inherited and frame["kind"] in {"count", "included"} and not package_units(clause)
                    and len(previous_units) == 1):
                frame["unit"] = next(iter(previous_units))
            return frame, False
    return None, False
