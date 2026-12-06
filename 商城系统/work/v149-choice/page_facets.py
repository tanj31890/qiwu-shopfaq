"""Signed product-page choices for a published value whose table has several measurement conditions."""
import re
from dataclasses import replace

from catalogue_pdf_specs import COLORS
from catalogue_record import requested_record
from choice import Scope
from context_route import admissible,public_part
from matrix import MASS,NOT_BODY_MASS,OTHER,read
from proposal import PRIVATE_SOURCE,SECRET,SIGNED
from public_scope_shadow import PRIVATE,ORDER_REFERENCE

BAND=re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(?:GHz|吉赫(?:兹)?)(?![a-z])',re.I)
RADIO=re.compile(r'无线|wi[ -]?fi|wlan|频带|频段|ghz',re.I)
RATE=re.compile(r'速率|速度|带宽|每秒|Mbps|兆比特',re.I)
COLOUR=re.compile(r'颜色|配色|色款|黑色|白色')
BODY=re.compile(r'机身|裸机|相机')
PUBLICATIONS={
    'manual':re.compile(r'使用手册|说明书|用户手册|用户指南|用户指引'),
    'specification':re.compile(r'规格书|规格表'),
    'product_page':re.compile(r'产品页|产品网页|商品页'),
}
SOURCE_ONLY=re.compile(r'只|仅|限于|没.{0,5}同意|尚未.{0,5}同意|先不|不要|别用|不用|不想用|未经.{0,4}同意|不得用')
EXCLUDES_SOURCE=re.compile(r'没.{0,5}同意|尚未.{0,5}同意|先不|不要|别用|不用|不想用|未经.{0,4}同意|不得用')
EXCLUDE=re.compile(r'售后|退货|退款|余额|账号|账户|下单|物流|维修|质保|保修|到手|发货|包装|外箱|订单|序列号|故障|定制|样品|损坏|第三方|实测|实物|实际上')
MULTI_FIELD=re.compile(r'电压|功耗|内存|像素|尺寸|长度|高度|承重|净含量|网口|WAN|LAN|以太网|有线',re.I)
CLAUSES=re.compile(r'[^。？！!?；;\n]+')
BARE_UNIT=re.compile(r'裸机(?!身)|(?:不把|排除|去掉|不计入|不算入)(?:存储卡|记忆卡|内存卡|卡|电池)(?:和|与|及|、)(?:电池|存储卡|记忆卡|内存卡|卡)(?:算(?:进|在)(?:去|内))?')
PICK_BAND=re.compile(r'选|决定|确认|查|看|按|采用|为准')
UNSURE=re.compile(r'还没|没(?:有)?(?:选|定)|不确|尚未|未定|哪[个种]|还是|或|如果|假设|不查|不看|不要|取消|撤回')
ONLY_BAND=re.compile(r'我|现在|决定|确定|确认|想|要|就|选(?:择)?|查(?:看)?|看|按|采用|的|那[一]?档|这[一]?档|频带|频段|厂商|官方|标称|无线|最高|速率|速度|为准|[。.!！,，\s]')

def public_only(j,sku,turns):
    # The page attests one SKU. A second named product or a private transaction
    # cannot be inferred from a condition selector.
    for text in turns:
        if any(rx.search(text) for rx in (OTHER,PRIVATE_SOURCE,SECRET,SIGNED,PRIVATE,ORDER_REFERENCE,EXCLUDE)):return False
        if any(set(ids)-{sku} for _,_,ids in j.catalogue._dialogue_mentions(text.casefold())):return False
    return True

def selected_band(text):
    if UNSURE.search(text):return
    matches={v.group(1) for v in BAND.finditer(text)}
    if len(matches)!=1 or ONLY_BAND.sub('',BAND.sub('',text)):return
    if PICK_BAND.search(text) or BAND.fullmatch(text.strip('。 ')):return next(iter(matches))

def ask_on_page(choice,j,c,route,turns,page,selected,ordinary):
    browser=j.manufacturer_browser
    if not page or page not in browser.by_sku or selected not in (None,page):return
    parts=ordinary.get('parts') or [ordinary]
    if (any(p.get('citations') or not public_part(p) for p in parts) or not public_only(j,page,turns)
        or any(t.startswith('选择厂商资料〔') for t in turns)):return
    latest=turns[-1]
    confirmation=selected_band(latest) if len(turns)==2 else None
    if len(turns)>1 and not confirmation:return
    question=turns[0]
    scoped=Scope(page,((),))
    def reply(prompt,scope,axis=None,short=None):
        part=j.catalogue._reply('clarify',prompt,page,missing=[axis] if axis else [])
        out=c._public_catalogue_response(dict(parts=[part],facts={}))
        actions=choice.buttons(browser,route,turns,scope)
        if short:
            for action in actions:
                check=choice.inspect(browser,route,[*turns,action['text']])
                if check and check[1]=='read' and check[3] in short:action['label']=short[check[3]]
        out['next_actions']=actions
        if route=='/api/commerce/knowledge':out.update(decision='public_specification',strategy='rules')
        return out
    allowed_kinds=set()
    excluded_kinds=set()
    for segment in re.split(r'[。，,？！!?；;\n]',question):
        if not SOURCE_ONLY.search(segment):continue
        found={k for k,rx in PUBLICATIONS.items() if rx.search(segment)}
        (excluded_kinds if EXCLUDES_SOURCE.search(segment) else allowed_kinds).update(found)
    installed={e.record.publication for e in browser.by_sku[page].values()}
    if allowed_kinds or excluded_kinds:
        if any(browser.decision(route,[*turns,a.get('text','')]) for a in ordinary.get('next_actions',())):return
        if (installed-excluded_kinds)&(allowed_kinds or installed):return
        # An explicitly different publication is a new demand. No row is
        # selected from it until the customer elects to switch and chooses one.
        return reply('已保留你对资料来源的限制。你也可以另查这款商品的厂商原件，自行选择其他来源。',scoped)
    if MULTI_FIELD.search(question):return
    requirements=[requested_record(t[0]) for t in CLAUSES.finditer(question)]
    rows={k:e for k,e in browser.by_sku[page].items() if
          all(r.permits(e.record,e.row) for r in requirements) and admissible(e,[question],j.catalogue)}
    if RADIO.search(question) and RATE.search(question):
        pairs={k:m for k,e in rows.items() if e.contract.get('relation')=='frequency' and
               e.contract.get('unit','').lower()=='mbps' and (m:=BAND.fullmatch(e.contract.get('source_table',{}).get('selector','').strip(' :')))}
        if len(pairs)<2 or len({m[1] for m in pairs.values()})!=len(pairs):return
        if confirmation is not None:
            matches=tuple(k for k,m in pairs.items() if m[1]==confirmation)
            if len(matches)==1:return reply('已按你选择的频段筛选。请选择要查看的原件字段。',replace(scoped,rows=(matches,)))
            return
        if BAND.search(question) and not UNSURE.search(question):return
        labels={k:m[1]+' GHz' for k,m in pairs.items()}
        return reply('请确认要查哪个无线频段，再查看厂商标称速率。',replace(scoped,rows=(tuple(pairs),)),'frequency',labels)
    if BODY.search(question) and MASS.search(question) and COLOUR.search(question) and not NOT_BODY_MASS.search(question):
        state=read([BARE_UNIT.sub('空机身',question)])
        if 'exterior_color' in state or len(state)!=1:return
        config=state['configuration']
        pairs={k:e for k,e in rows.items() if e.contract.get('pdf_spec',{}).get('kind')=='mass'
               and set(e.contract['conditions'])=={'configuration','exterior_color'} and e.contract['conditions']['configuration']==config}
        labels={k:COLORS.get(e.contract['conditions']['exterior_color'],'') for k,e in pairs.items()}
        if len(labels)<2 or not all(labels.values()) or len(set(labels.values()))!=len(labels):return
        config_label='仅机身' if config=='body_only' else '含电池和卡'
        return reply('已保留'+config_label+'的称重条件。请确认机身颜色。',replace(scoped,rows=(tuple(pairs),)),'exterior_color',
                     {k:v+'（'+config_label+'）' for k,v in labels.items()})
