"""Select the authority for an active anonymous question, without reading a private record."""
from dataclasses import dataclass
import re

from catalogue_candidate_plan import SECRET
from commerce_api import requested_order_operations
from commerce_mixed_authority import DOCUMENT_SCOPE, SIGNED, MixedAuthority
from inquiry_parts import MODEL_OWNER, ORDER_REFERENCE, PERSONAL_ORDER
from transaction_target import GENERIC, HYPOTHETICAL, INSTANCE, QUERY, REPORTED, SHIP, transaction_target


SENTENCE = re.compile(r"[^。！？?!；;\r\n]+[？?]?")
CLAUSE = re.compile(r"[^，,。；;！？?!\r\n]+")
PRIVATE_OWNER = re.compile(r"(?:本人|我们?|我自己)(?:的|这|那|刚下的|之前下的)?(?:一?[个笔张件份票])?(?:订单|单子?|快递|运单|包裹)")
CARRIER = re.compile(r"快递|货运|承运|物流|运单|包裹")
PROGRESS = re.compile(r"在哪|到哪|走到|到了没|送到|送达|签收|派送|揽收|派件|进度|轨迹|状态|物流记录|单号|收件登记|何时|什么时候")
SUPPLY = re.compile(r"装箱|箱单|清单|随(?:附|货|包|箱|单|盒)|(?:另(?:外|行)?|加|多)(?:给|配|发|装|送)|配发|发给|寄给|发的|寄的|实发|实寄|打包|发来|寄来|装了|装进|包含|附带|附送|附赠|出库")
ORDER_RECORD = re.compile(r"商家|卖家|店铺|订单(?:行|明细|记录|清单)|履约|仓库|发货单|装箱单")
WITHDRAW = re.compile(r"撤回|收回|不(?:再|是|用|要)?(?:看|管|问|查|算|按)|别(?:替我)?(?:查|看|问)|先放[一一下边旁]|不是.{0,4}口径")
PUBLIC = re.compile(DOCUMENT_SCOPE.pattern + r"|手册|说明书|商品页|产品页|文档|出厂清单|出厂配置|原本的装箱清单")
HANDLE = re.compile(r"(?:我(?:的|们)?(?:手[上头里边]|面前|眼前|桌上)|手[上头里边](?:这|那|的)|手持|手边|[这那](?:件|个|台|箱|盒|把|支)实物|现场|开箱|拆箱|拆包|拆开|实际拿到|到手的|实物|实拍)")
MOUNT = re.compile(r"(?:挂|装|安|放|接|扣|摆|固定|插|贴)(?:着|在|上了|上去|到|上的)|实测|实物|现场")
ACTUAL = re.compile(r"实(?:际|测|物)|眼下|眼前|目前|此刻|现在|手[里头上边]|这(?:一)?(?:箱|盒)(?:里|内)")
MEASURE = re.compile(r"多[重长宽高深大]|(?:几|多少)[^，,。？?]{0,6}(?:磅|公斤|千克|克|毫米|厘米|米|英寸|寸|度|升|伏|瓦)|重量|尺寸|温度|湿度|电压|承重|行程|容量|长度|高度|宽度|厚度|测量|称重|实测|量出")
CONTENTS = re.compile(r"(?:有|少|缺|剩|附|带|放|装|收到).{0,25}(?:吗|么|没有|了没|什么|哪些|几)|有没有|是否有|里面|箱内|盒内|箱里|开箱|清点")
LACK = re.compile(r"(?:没(?:有)?|尚未|未曾|没有来得及)(?:拍|称|量|测|核验|清点|开箱|拆封|看过)|没(?:有)?(?:给|让).{0,4}(?:看|核对)")
QUESTION = re.compile(QUERY.pattern + r"|多[重高长宽深]|几(?:个|件|台|盒|磅|斤|度|组)|能确定|能肯定|请核实|帮我找", re.I)
COURTESY = re.compile(r'(?:那就|请|麻烦|希望|能否|能不能|可不可以|可否|可以|能|帮忙|帮我|再|顺便)*(?:查询|核实|核对|确认|查|看)(?:一下|一下子|一查|一看|下)?(?:吗|么|呢|吧)?')


@dataclass(frozen=True)
class Request:
    start: int
    end: int
    text: str
    authority: str | None


def owns_order(text):
    return bool(PRIVATE_OWNER.search(text) or PERSONAL_ORDER.search(text))


def unsupported(text):
    return bool(HYPOTHETICAL.search(text) or GENERIC.search(text) or REPORTED.search(text)
                or MODEL_OWNER.search(text) or requested_order_operations(text))


def declared_order_source(previous):
    """Only the immediately preceding buyer turn can declare a source for ellipsis."""
    if unsupported(previous):
        return False
    source = None
    for match in CLAUSE.finditer(previous):
        text = match[0]
        public = bool(PUBLIC.search(text))
        private = owns_order(text)
        if public and private:
            return False
        if public or private:
            if WITHDRAW.search(text):
                source = None
            elif public:
                source = 'document'
            elif ORDER_RECORD.search(text) or SUPPLY.search(text):
                source = 'order'
            else:
                source = None
    return source == 'order'


def classify(text, history, local_background):
    if unsupported(text) or PUBLIC.search(text) or WITHDRAW.search(text):
        return None
    if not QUESTION.search(text):
        return None
    owner = owns_order(text)
    target = transaction_target(text)
    if PROGRESS.search(text) and ((owner or INSTANCE.search(text)) and CARRIER.search(text)
            or target and target.scope == 'order_record' and target.topic == 'shipping' and owner and SHIP.search(text)):
        return 'tracking'
    if owner and SUPPLY.search(text):
        return 'fulfillment'

    # A nominal property has a public source. A particular article, package
    # or live measurement requires local observation, even if a SKU is known.
    previous = (history[-1] if history else '') + '。' + local_background
    handled = HANDLE.search(text) or (HANDLE.search(previous) or LACK.search(previous)) and ACTUAL.search(text)
    measured = MEASURE.search(text)
    if ((handled and (measured or CONTENTS.search(text)))
            or measured and ACTUAL.search(text) and (MOUNT.search(text) or LACK.search(previous))):
        return 'physical_measure' if measured else 'physical_contents'
    if history and declared_order_source(history[-1]) and SUPPLY.search(text):
        return 'fulfillment'
    return None


def requests(turns):
    if not turns or len(turns) > 9:
        return []
    text = turns[-1]
    result = []
    background = []
    for match in SENTENCE.finditer(text):
        phrase = match[0].strip()
        if not phrase:
            continue
        # Punctuation marks a whole question. A comma can introduce a qualifier
        # or an omitted-source declaration and never produces an extra answer.
        if phrase.endswith(('？','?')) or QUESTION.search(phrase) and not LACK.search(phrase):
            result.append(Request(match.start(), match.end(), phrase,
                                  classify(phrase, turns[:-1], '。'.join(background))))
            background = []
        else:
            background.append(phrase)
    return result


def protected(turns):
    # A preceding order or physical observation is not input to a public state model.
    return any(any(q.authority for q in requests(turns[:i+1])) or declared_order_source(text)
               for i, text in enumerate(turns))


def replacement(kind):
    if kind == 'tracking':
        part = MixedAuthority.authorization_required('我的订单物流进度')
        part.update(topic='shipping', missing=['authorization','order_id'],
                    text='请先在店铺登录已授权的顾客账户并选择本人订单，在订单页查看承运商和包裹的最新物流记录。')
    elif kind == 'fulfillment':
        part = MixedAuthority.authorization_required('我的订单装箱记录')
        part.update(topic='order', missing=['authorization','order_id','order_line'],
                    text='请在店铺登录已授权的顾客账户并选择本人订单和对应商品，再核对订单行、卖家装箱或发货记录。')
    else:
        message = ('仅凭型号无法确认这件实物的实际测量值。请提供对应实物的现场测量记录；如需核对重量，请称重后记录单位。'
                   if kind == 'physical_measure' else '仅凭型号无法确认当前实物里有哪些物品。请查看包装并逐项清点，或提供能看清物品的开箱照片。')
        part = MixedAuthority.unconfirmed_physical(message)
    return part


def respond(commerce, route, payload, ordinary):
    if route not in ('/api/chat','/api/commerce/knowledge') or 'variant' in payload:
        return ordinary
    if any(k not in ('as_of','pending','public_product_id') and v is not None for k,v in payload.get('context',{}).items()):
        return ordinary
    rows = payload['messages'] if route == '/api/chat' else [*payload.get('history',[]),dict(role='user',content=payload['question'])]
    if not rows or rows[-1]['role'] != 'user' or any(r['role'] not in ('assistant','user') for r in rows):
        return ordinary
    turns = [r['content'] for r in rows if r['role']=='user']
    if any(SECRET.search(t) or SIGNED.search(t) or ORDER_REFERENCE.search(t) for t in turns):
        return ordinary
    parsed = requests(turns)
    parts = ordinary.get('parts') or [ordinary]
    if not 1 <= len(parsed) <= 3 or not any(q.authority for q in parsed):
        return ordinary
    # Authenticated requests never use this finalizer. Preserve existing tools,
    # handoffs and nonpublic evidence even on the anonymous surface.
    if any(p.get('order') or p.get('handoff') or p.get('action')=='tool' or any(not c['id'].startswith('PUBLIC/') for c in p.get('citations',[])) for p in parts):
        return ordinary
    if len(parsed)!=len(parts):
        if len(parsed)!=1 or not 1<len(parts)<=3 or any(p.get('action') not in ('uncovered','clarify') or p.get('citations') for p in parts):
            return ordinary
        bodies=[m[0].strip() for m in CLAUSE.finditer(parsed[0].text)]
        if sum(not COURTESY.fullmatch(c) for c in bodies)!=1:
            return ordinary
        parts=[parts[0]]
    updated = []
    for query, part in zip(parsed,parts):
        if query.authority:
            updated.append(dict(replacement(query.authority),span=dict(start=query.start,end=query.end)))
        else:
            updated.append(part)
    response = commerce._public_catalogue_response(dict(parts=updated,facts={}))
    if any(not q.authority and p.get('action') in ('uncovered','clarify') for q,p in zip(parsed,parts)):
        for action in ordinary.get('next_actions',()):
            if action not in response['next_actions']:
                response['next_actions'].append(action)
    if route=='/api/commerce/knowledge':
        response.update(decision='multi_scope' if len(parts)>1 else 'private_order' if parsed[0].authority in ('tracking','fulfillment') else 'physical_item',strategy='rules')
    return response
