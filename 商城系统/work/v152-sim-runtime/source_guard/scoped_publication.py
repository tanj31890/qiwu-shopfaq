"""Filter an issued public source menu by an explicit whole-inquiry publication limit."""
from dataclasses import replace
import re

TYPES={
    'manual':r'使用说明书|用户说明书|使用手册|用户手册|用户指南|说明书',
    'specification':r'产品规格表|技术规格表|规格书|规格表',
    'product_page':r'厂商产品网页|厂商网页|产品网页|产品页|商品页',
}
DOC={key:re.compile(value) for key,value in TYPES.items()}
ONLY=re.compile(r'(?:我(?:们)?|本次|这次|现在|目前|想|要|先|请|本次咨询)*'
    r'(?:只|仅)(?:允许|同意|授权)?(?:看|读|查阅|查询|查|参考|使用|用|按|接受|核对)'
    r'(?:随(?:箱|附|机(?:器)?)|厂商|官方|原厂|提供|附带|的|该型号|本型号|这款商品)*'
    r'(?P<document>'+('|'.join('(?:'+v+')' for v in TYPES.values()))+r')(?:为准|即可|就行)?')
NEGATED=re.compile(r'不要|不用|别用|别切|不能|不作为|不允许|不同意|不采用|未同意|没同意|排除|不使用')

def declared_type(text):
    sentences=[s.strip() for s in re.split(r'[。？！!?；;\n]',text) if s.strip()]
    declarations=[]
    for s in sentences:
        m=ONLY.fullmatch(s)
        if m:declarations.append(next(k for k,rx in DOC.items() if rx.fullmatch(m['document'])))
    if len(set(declarations))!=1:return
    permitted=declarations[0]
    for s in sentences:
        if any(k!=permitted and rx.search(s) for k,rx in DOC.items()) and not NEGATED.search(s):return
    return permitted

def install():
    import compact
    previous=compact.CustomerChoices.apply
    def guarded(self,j,c,route,payload,normal,page):
        response=previous(self,j,c,route,payload,normal,page)
        if not page:return response
        gate=compact.admitted_public_turns(j.catalogue,route,payload)
        if not gate:return response
        turns,selected=gate
        if len(turns)!=1 or selected not in (None,page) or compact.protected(turns):return response
        publication=declared_type(turns[0])
        parts=response.get('parts') or [response]
        if not publication or any(p.get('citations') or not compact.public_part(p) for p in parts):return response
        browser=j.manufacturer_browser
        scope=None
        for action in response.get('next_actions',()):
            candidate=[*turns,action.get('text','')]
            check=self.inspect(browser,route,candidate) or self.expanded(browser,route,candidate)
            if check:scope=check[0];break
        if not scope or scope.sku!=page or scope.alternate or scope.resolved:return response
        rows=tuple(tuple(ref for ref in group if browser.by_sku[page][ref].record.publication==publication)
                   for group in scope.rows)
        if rows==scope.rows:return response
        msg=('以下是指定来源中已收录的条目。请核对字段名称。如所问字段没有列出，可以另查其他厂商原件。' if any(rows) else
             '当前收录资料中没有符合你指定来源的这些字段。如要查看其他厂商原件，请先选择换来源。')
        part=j.catalogue._reply('clarify',msg,page)
        result=c._public_catalogue_response(dict(parts=[part],facts={}))
        result['next_actions']=self.buttons(browser,route,turns,replace(scope,rows=rows))
        if route=='/api/commerce/knowledge':result.update(decision='public_specification',strategy='rules')
        return result
    compact.CustomerChoices.apply=guarded
