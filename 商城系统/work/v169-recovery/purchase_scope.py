"""Suggest a line from the authorized purchase snapshot. A suggestion is never a selection."""

from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from unicodedata import normalize

from service_ellipsis import FOREIGN, MENTION_ONLY, QUOTED_INSTRUCTION, READ_HEAD, ellipsis_model, requests_write_with_read
from service_intent import OUTSIDE, TIME_LIMITED_RETURN
from service_intent_model import vector
from service_revision import THIRD_PARTY


WEIGHT = Path(__file__).with_name('purchase-scope-weights.json')
ORDINAL = re.compile(r'第\s*([一二三四五六七八九十0-9]+)\s*(?:个商品|个产品|件商品|项商品|个购买项|商品行|种东西|项(?![a-z0-9]))', re.I)
NUMBER = '零一二三四五六七八九'
SIZE = re.compile(r'(?<![a-z0-9])(?:[sml]|x[sl]|xxl|xxxl|[2-6][0-9])\s*(?:码|号)|[二三四五六][一二三四五六七八九十零]{1,2}码|(?:加大|特大|大|中|小)号', re.I)
COLOR = re.compile(r'(?:深灰|浅灰|米白|藏蓝|深蓝|浅蓝|玫红|粉红|黑|白|红|蓝|绿|灰|紫|粉|棕|银|金|黄|橙|米|卡其)色')
SIDE = re.compile(r'([左右])(?:侧|装|手款)')
PORTS = re.compile(r'([二三四五六七八九2-9])\s*口')
PIECES = re.compile(r'[,，。；;？！!?、]+|(?:另外|顺便|同时|并且|以及|还想|还要|再帮我)(?=\s*(?:查|看|核对|我|这|那|要|想))')
ADDITIONAL_OBJECTS = re.compile(r'以及|还有|与|和|及(?=这|那|我)')
TOPIC = re.compile(r'(?:原发|换发|回寄|寄回|退回|发货|发出|寄出)(?:的)?(?:包裹|快递|物流|运单)|'
                   r'(?:还|仍然)?(?:能不能|能否|可不可以|可否|是否可以|可以|能)(?:再|继续)?(?:申请|办理)?(?:退货|换货|退换)|'
                   r'(?:已经|已|刚刚|刚|实际)?(?:记账|入[账帐])(?:的)?(?:退款|退费|返款)|'
                   r'包裹|物流|快递|运单|退件|退货|换货|退换|退款|退费|实退|售后|退(?:回)?的(?:钱|款)|退了(?:多少|几)|'
                   r'申请进度|已退金额|记账金额|已退(?:几|多)')
RETURN_WINDOW_TOPIC = re.compile(r'(?:退换货|退货|换货|退换|售后)(?:的)?(?:期限|时限|有效期|窗口期?|时间范围|时效|截止|期)')
WINDOW_PREDICATE = re.compile(
    r'(?:现在|目前|今天|到现在|截至今天)?\s*'
    r'(?:(?:是否|是不是|有没有|有没|已经|早就|还|仍然|仍|尚|还没|没有|没|未)\s*){0,3}'
    r'(?:(?:在不在|在|处于|超出|超过|过了|过|错过|赶上)|'
    r'(?:还剩|还有|剩下|剩余)(?:几天|多少天|多久|多长时间)(?:才|就)?到)$'
)
LOCATOR_POLITE = re.compile(r'^(?:我|现在|接下来|就|只|还|接着|再|先|告诉我|眼前|此刻|请|帮我|帮忙|想|麻烦|需要|要|看|问|知道|查|核对|确认|一下|手里的|在看|的是|的是想|的是问)+\s*')
POINTER = re.compile(r'(?:的)?那(?:一)?[个件条盒瓶只套份架款双把]|的这(?:一)?[个件条盒瓶只套份架款双把]')
PACKAGE_POINTER = re.compile(r'(?:的)?[这那](?:一)?[盒套瓶](?=(?:内|里头|里边|里面|里|中)?(?:带|附|装|有|含|配))')
INNER_SUBJECT = re.compile(r'^(?:在)?(?:里面|里边|里头|内部|盒里|包装里)[这那](?:一)?[盒瓶份件]([^,，。？！?!]{2,14}?)的')
SUBJECT = re.compile(r'(?:我找的是|我说的是|我只问|我要问的是|买的是|买的|穿的是|指的是|就是想查|就问|是说)\s*([^,，。？！?!]{1,40})')
ITEM_EVENT = re.compile(r'^(?:这|那)(?:一)?[件个条盒瓶只套份架款双把]\s*([^,，。?!？!]{1,16}?)(?:签收|收到了|到手|收货)')
POSITION_FIRST = re.compile(r'(?:排最前|排在最前|最上面|排名第一)(?:的)?那(?:个(?:商品)?|一?行|一?件商品)')
NOUN_CONTEXT = re.compile(r'号(?:的|那件|鞋|雨衣)|码|买的|我找的是|我说的是|指的是|我只问|号的那')
GENERIC = re.compile(r'(?:^(?:我买的|我购买的|买的|购买的|我这单的|本单买的|这单买的|这单的|这一单|本订单|本单|这单|订单里|单里|那盒|这盒|那套|这套|那只|这只|那件|这件|那瓶|这瓶|那个|这个|那款|这款|该行|本行|这行|商品行|\s+|的))+|(?:的|那件|这个|那款|那条|那一个|这一款|这件|的目前|当前|现在|\s+)+$')
NO_ITEM = re.compile(r'(?:\d+|[一二三四五六七八九十]+)?(?:个|件|盒|套|只|瓶|条|份|架|个货|号|个商品|商品|东西|所购|物品)?|'
                     r'(?:这|那|该|本)(?:一)?(?:个|件|盒|套|只|瓶|条|份|架|双|把)|'
                     r'(?:第[一二三四五六七八九十0-9]+(?:件|个|号|份|架|票|次|包))|(?:当前|刚才|今天|昨天|原来|原先|昨晚|本次|现在|这笔|那笔|这一笔|上一笔|'
                   r'相应|对应|什么|行里|里面|里边|里头|内部|盒里|包装里|商品行|本商品|该商品|这商品行|本商品行|这一行|给我|本人|申请|审核|售后|这次|最新|有没有|上次|本次|原支付|原来配送|'
                     r'(?:刚|已)?(?:提交|递交|发起)(?:过)?|原发|原寄|原件|原来的?|新发|换发|回寄|返还|退回|寄回|承运|退回来的?|包裹记录|账本|退件|替换件|新件|那一票|这一票|已经|到哪|停在|怎么|哪里|'
                     r'换下来的?|换来的?|换发件|换发来的?|补发件|回寄件|绑定的?|最新的?|状态|时间|是否|能否|能不能|当初|我的|我的那笔)(?:的)?')
ACCOUNT_FOREIGN = re.compile(r'(?:她|他|(?:我)?(?:妹妹|哥哥|妈妈|爸爸)|我爸|我妈|我对象|同事|同学|同桌|室友|朋友|别人|客户)'
                             r'(?:买的|购买的|订的|拍的|下单的|名下|自己买|自己.{0,3}(?:拍|下单)|从(?:他|她)(?:的)?账号|账号|另下|另买|另外下)')
EXPLICIT_ACTION = re.compile(r'(?:然后|再|接着|顺便|并且|也|直接)(?:请|帮我|给我|替我|现在|把){0,4}'
                             r'[^，。?!]{0,10}(?:收货地址改了|改派|取消取件|取消上门|取消订单|撤掉申请|撤销申请)')
PURPOSE_HINT = re.compile(r'(.{2,16}?)(?:用|用的)')


def normalized(text):
    return re.sub(r'[^\u3400-\u9fffa-z0-9]', '', normalize('NFKC', text).casefold())


def purpose_match(hint, product, question):
    """Recognize an explicit usage description from authored product information."""
    match = PURPOSE_HINT.fullmatch(hint)
    if not match and not re.search(re.escape(hint) + r'(?:的)?[这那](?:一)?[盒瓶套件款架]', question):
        return False
    from purchased_answers import PURPOSES

    purpose = PURPOSES.get(product["id"], "")
    phrase = normalized(match[1] if match else hint)
    return len(phrase) >= 2 and any(phrase in normalized(clause) for clause in PIECES.split(purpose))


def package_owners(question):
    """The owner of a package can be named separately from its contents."""
    names = set()
    for clause in PIECES.split(question):
        match = re.match(r"^(?:看|请查|我问|这款|这件)?([一-鿿]{2,10}?)(?:的(?:包装|盒|袋|箱)(?:内|里|中)|(?:合|装|放)在一[只个]?(?:盒|箱|袋))", clause.strip())
        if match:
            names.add(match[1])
    for chunk in PIECES.split(question):
        if match := PACKAGE_POINTER.search(chunk):
            owner = LOCATOR_POLITE.sub("", chunk[:match.start()].strip())
            if 2 <= len(owner) <= 12:
                names.add(owner)
    return names


def name_suffix_match(hint, product, *, allow_short=False):
    name = (product.get("purchase") or {}).get("name") or product["name"].split("（", 1)[0]
    has_size = bool(size_values(hint))
    if has_size:
        hint = re.sub(r"^(?:(?:我)?选(?:中|择)?的|穿的|买的)?\s*", "", hint)
        hint = SIZE.sub("", hint).strip().removeprefix("的")
    key = normalized(hint)
    name = normalized(name)
    if len(key) >= (2 if allow_short or has_size else 3) and name.endswith(key):
        return True
    if allow_short and key.endswith("子") and len(key) >= 2 and name.endswith(key[:-1]):
        return True
    if has_size:
        # A sized, named garment may be followed immediately by its part.
        # The SKU still has to match the stated variant and uniquely qualify.
        for end in range(min(len(key) - 1, len(name)), 1, -1):
            if name.endswith(key[:end]) and re.match(r"^(?:的|上|内|外|前|后|袖|领|腰|胸|下摆)", key[end:]):
                return True
    return False


def inner_subjects(question):
    return {match[1] for chunk in PIECES.split(question) if (match := INNER_SUBJECT.match(chunk.strip()))}


def size_values(text):
    normalized_text = normalize('NFKC', text).casefold()
    values = set()
    for match in SIZE.findall(normalized_text):
        value = match[:-1].strip()
        value = {'加大':'xl', '特大':'xxl', '大':'l', '中':'m', '小':'s'}.get(value, value)
        if value[0] in NUMBER:
            value = value.replace('十', '')
            value = ''.join(str(NUMBER.index(char)) for char in value)
            if len(value) == 1:
                value += '0'
        values.add(value)
    return values


def size_only(text):
    return SIZE.fullmatch(normalize('NFKC', text).strip()) is not None


def compatible_variant(query, titles):
    def ports(text):
        return {str(NUMBER.index(x)) if x in NUMBER else x for x in PORTS.findall(text)}

    recognizers = (size_values, lambda text: set(COLOR.findall(text)), lambda text: set(SIDE.findall(text)), ports)
    for parse in recognizers:
        specified = parse(query)
        if specified and (len(specified) != 1 or not specified <= set().union(*(parse(title) for title in titles))):
            return False
    return True


def numbered_positions(question):
    values = {1} if POSITION_FIRST.search(question) else set()
    for item in ORDINAL.finditer(question):
        match = item[1]
        if item[0].endswith(('项','种东西')) and not re.search(r'订单|这单|本单|单里|单子|列表|从上往下',
                                                                          question[max(0,item.start()-15):item.start()]):
            values.add(0)
            continue
        if match.isascii():
            values.add(int(match))
        elif len(match) == 1:
            values.add(10 if match == '十' else NUMBER.index(match))
        elif match.startswith('十') and len(match) == 2 and match[1] in NUMBER:
            values.add(10 + NUMBER.index(match[1]))
        else:
            values.add(0)
    return values


def vague_item_reference(question):
    return bool(re.search(r'第[一二三四五六七八九十0-9]+件的|另一个(?:商品|产品|购买项|的)|别的那(?:件|个|款)', question))


def descriptors(question):
    found = set()
    chunks = PIECES.split(question)
    additional = [part for chunk in chunks if (hit := TOPIC.search(chunk))
                  for part in ADDITIONAL_OBJECTS.split(chunk[hit.end():])[1:]]
    for chunk in chunks + additional:
        text = chunk.strip()
        hit = TOPIC.search(text)
        timing = TIME_LIMITED_RETURN.search(text)
        head = text[:(timing or hit).start()].strip().rstrip('：:').strip() if timing or hit else text
        if ORDINAL.search(head) or POSITION_FIRST.search(head):
            continue
        # The words before a deadline may describe its status, after an item name or on their own.
        window_topic = hit and RETURN_WINDOW_TOPIC.match(text, hit.start())
        if window_topic and not timing:
            head = WINDOW_PREDICATE.sub('', head).strip()
        prefix = READ_HEAD.match(head) or LOCATOR_POLITE.match(head)
        if prefix:
            head = head[prefix.end():]
        spans = []
        if timing or window_topic or (hit and (prefix or head.endswith('的'))):
            spans.append(head)
        if (package := PACKAGE_POINTER.search(text)) and package.start() and not hit:
            spans.append(text[:package.start()].strip())
            for part in ADDITIONAL_OBJECTS.split(text[package.end():])[1:]:
                if (anchor := POINTER.search(part)) and anchor.start():
                    spans.append(part[:anchor.start()].strip())
        else:
            spans.extend(text[:anchor.start()].strip() for anchor in POINTER.finditer(text)
                         if anchor.start() and not TOPIC.search(text[:anchor.start()]))
        if subject := SUBJECT.search(text):
            referent = TOPIC.split(subject[1], maxsplit=1)[0]
            if size_values(referent) or POINTER.search(text) or re.search(r'就(?:这|那)|我(?:找|说|问)的是|指的是', text):
                spans.append(referent)
        if narrated := ITEM_EVENT.search(text):
            spans.append(narrated[1])
        if size_values(text) and NOUN_CONTEXT.search(text) and not re.search(r'换成|改成|兑换|想换|可以换|能换', text):
            spans.append(head)
        for span in spans:
            for part in ADDITIONAL_OBJECTS.split(span):
                part = GENERIC.sub('', LOCATOR_POLITE.sub('', part)).strip()
                part = re.sub(r'^(?:在)?(?:这笔|这个|这|本|该)订单(?:里|的)?', '', part).strip()
                part = re.sub(r'^给.{1,9}?买的|^这(?=架子|件衣服|双鞋)', '', part).strip()
                part = re.sub(r'(?:我拿到了?|我收到了?|已拿到|已收到|我签收了)$', '', part).strip()
                if re.fullmatch(r"(?:(?:当前|现在)(?:所选|选定|选中)?|所选|选中的?)(?:的)?(?:这(?:一)?(?:件|个|款)?)?(?:订单)?(?:商品|产品)(?:行)?(?:上|里|中)?", part):
                    continue
                key = normalized(part)
                if 1 <= len(key) <= 28 and not NO_ITEM.fullmatch(key) and not re.fullmatch(r'(?:sku|l)\d+', key):
                    found.add(part)
    # An expanded noun phrase and its short qualifier in one message still denote one object.
    return tuple(sorted(item for item in found if not any(item != other and normalized(item) in normalized(other)
                                                         for other in found)))


def invalid_reference(question):
    return foreign_reference(question) or any(rule.search(question) for rule in (QUOTED_INSTRUCTION, MENTION_ONLY,
                                                                                OUTSIDE, EXPLICIT_ACTION)) or requests_write_with_read(question)


def foreign_reference(question):
    return any(rule.search(question) for rule in (FOREIGN, THIRD_PARTY, ACCOUNT_FOREIGN))


def surfaces(product):
    purchase = product.get('purchase') or {}
    name = purchase.get('name', product['name'])
    category = product.get('category', '')
    context = (purchase.get('catalogue_reference') or {}).get('condition')
    tags = []
    for pattern, aliases in (
        ('烘焙|饼干|脆饼|点心', ('吃', '吃的', '饼干', '零食', '小饼干', '点心')),
        ('冷藏饮品|发酵豆饮', ('冷藏一瓶', '冷藏饮料', '喝的', '豆乳')),
        ('冷冻主食|速冻', ('冷冻', '冰箱冷冻', '冷冻食品')),
        ('雨衣|雨披', ('防雨衣', '防雨的', '下雨天穿的', '下雨天套在身上的')),
        ('晾衣|晾晒', ('架子', '晒衣架', '晾衣服用的', '折叠晒衣架')),
        ('模型船|船模', ('船模', '玩具船', '会响的船模')),
        ('沙滩筛|沙滩工具', ('玩沙子的', '沙子筛', '沙滩那一套')),
        ('首饰链条|细链|项链', ('戴脖子上的', '项链', '首饰链')),
        ('猫砂踏板|猫砂垫板', ('猫砂板', '猫出来时踩的', '猫砂脚垫')),
    ):
        if re.search(pattern, name + category):
            tags.extend(aliases)
    if context and '靠墙' in context:
        tags.extend(('贴着墙放', '贴墙放', '收起来靠墙'))
    return tuple(dict.fromkeys(x for x in (product['name'], name, purchase.get('edition'), context,
                                           *product.get('aliases', ()), *product.get('short_aliases', ()),
                                           category, *tags) if x))


def grams(text, width):
    return Counter(text[i:i+width] for i in range(len(text)-width+1))


@lru_cache(maxsize=2048)
def text_embedding(text):
    inherited = ellipsis_model()
    hidden = inherited['hidden_bias'][:]
    for token, value in vector(text, inherited['embeddings']):
        for i, component in enumerate(inherited['embeddings'][token][1:]):
            hidden[i] += value * component
    return tuple(math.tanh(x) for x in hidden)


def features(query, titles):
    key = normalized(query)
    query_embedding = text_embedding(key)
    values = []
    for title in titles:
        name = normalized(title)
        if not name:
            continue
        hits = [sum((grams(key, width) & grams(name, width)).values()) for width in (1, 2, 3)]
        query_hits = [count / max(1, len(key)-i) for i, count in enumerate(hits)]
        title_hits = [count / max(1, len(name)-i) for i, count in enumerate(hits)]
        overlap = SequenceMatcher(None, key, name, autojunk=False)
        match = overlap.find_longest_match().size
        embedding = text_embedding(name)
        distance = sum((x-y)**2 for x,y in zip(query_embedding, embedding, strict=True)) / len(embedding)
        values.append([*query_hits, *title_hits, overlap.ratio(), match/max(1,len(key)),
                       match/max(1,len(name)), min(len(key),len(name))/max(1,len(key),len(name)),
                       float(key in name), float(name in key), float(key[-2:] == name[-2:]), 1-distance/4])
    return [max(column) for column in zip(*values, strict=True)] if values else [0.]*14


@lru_cache(maxsize=1)
def learned_weights():
    model = json.loads(WEIGHT.read_bytes())
    if model['format'] != 'shopfaq-purchase-confirmation-v1':
        raise ValueError('Unrecognized purchase reference model')
    return model


def score(values, model):
    hidden = (math.tanh(bias + math.fsum(a*b for a,b in zip(weights, values, strict=True)))
              for bias, weights in zip(model['bias'], model['hidden'], strict=True))
    return model['offset'] + math.fsum(weight * x for weight,x in zip(model['output'], hidden, strict=True))


def ordered_candidates(query, candidates, arm='learned', model=None):
    ranking = []
    for line, titles in candidates:
        if not compatible_variant(query, titles):
            continue
        values = features(query, titles)
        # A model can rank only textually supported candidates inside this owned order.
        exact_short = any(normalized(query) == normalized(title) for title in titles)
        if ((values[1] and values[0] < .22) or (not values[1] and values[0] < .54)
                or (len(normalized(query)) < 2 and not exact_short)):
            continue
        if arm == 'rules':
            strength = .55*values[1] + .30*values[0] + .15*values[6]
        else:
            strength = score(values, learned_weights() if model is None else model)
        ranking.append((strength, line))
    return sorted(ranking, reverse=True)


def proposed_line(query, candidates, arm='learned', model=None):
    ranked = ordered_candidates(query, candidates, arm, model)
    if not ranked:
        return None
    top, line = ranked[0]
    next_best = ranked[1][0] if len(ranked) > 1 else -math.inf
    if arm == 'rules':
        reference = (learned_weights() if model is None else model)['rule_reference']
        threshold, gap = reference['threshold'], reference['margin']
    else:
        expected = learned_weights() if model is None else model
        threshold, gap = expected['threshold'], expected['margin']
    return line if top >= threshold and top-next_best >= gap else None
