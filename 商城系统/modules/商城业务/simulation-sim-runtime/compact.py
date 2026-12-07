"""Rank only the display order of signed public choices and ask for missing matrix axes."""
from collections import Counter,OrderedDict
from contextvars import ContextVar
from dataclasses import replace
from math import log
import re
from time import monotonic

from authority_route import protected
from catalogue_browser import COMMAND,FROM_TRANSPORT,ROOT_REQUEST,SIGNED_ACTION,TO_TRANSPORT,digest
from catalogue_question_positions import positions
from catalogue_scope_certificate import SOURCE_STANCE
from choice import Choices,Scope, present
from context_route import admissible,public_part
from itsdangerous import BadData
from itsdangerous.encoding import base64_decode,base64_encode
from proposal import clean
from public_scope_shadow import admitted_public_turns
from matrix import MASS,NOT_BODY_MASS,OTHER,axis_declaration,natural_reply,read
from page_facets import ask_on_page
from public_catalog import _has_extension,norm

EXPAND='shopfaq.public.eligible-fields.1'
OPEN=ContextVar('source_fields_expanded',default=None)
ROLE_WORDS={
    'width':'左右 横向 宽度 最宽 多宽','height':'竖直 上下 垂直 高度 多高',
    'depth':'前后 从前到后 纵深 深度 多深','length':'长度 多长',
    'print_speed':'每分钟 一分钟 每分 几页 多少页 页数 打印速率 ppm',
    'first_page_out':'首页 第一页 首张 开始 第一张 首次',
    'temperature':'温度 摄氏度 气温','humidity':'湿度 湿气 百分比',
    'weight':'重量 多少克 几克 质量 多重 多沉 称重',
    'voltage':'电压 伏数 几伏 多少伏 电池平台 标称电压',
}
WORDS=re.compile(r'[a-z0-9]+|[\u3400-\u9fff]+')


def terms(text):
    result=set()
    for block in WORDS.findall(text.casefold()):
        if block.isascii():result.add(block)
        else:
            result.update(block)
            result.update(block[i:i+2] for i in range(len(block)-1))
    return result


def search_text(e,cat,descriptions):
    text=present(e,cat,descriptions)+' '+e.row['field']+' '+descriptions.get(e.ref,'')
    keys=e.row['field'].casefold().split('_')
    for word in {e.row['field'],*keys}:
        text+=' '+ROLE_WORDS.get(word,'')
    return text


def shortlist(browser,descriptions,rows,ask,limit):
    if len(rows)<=limit:return list(rows)
    query=terms(ask)
    documents=[terms(search_text(browser.by_sku[sku][ref],browser.cat,descriptions)) for sku,ref in rows]
    frequency=Counter(token for doc in documents for token in doc)
    scores=[]
    for idx,doc in enumerate(documents):
        value=sum((.15 if len(t)==1 else 1)*log((len(rows)+1)/frequency[t]) for t in query&doc)
        if value>0:scores.append((-value,idx))
    scores.sort()
    return [rows[i] for _,i in scores[:limit]]


class CustomerChoices(Choices):
    def __init__(self,*args):
        super().__init__(*args)
        self.pending=OrderedDict()

    def buttons(self,browser,route,turns,scope):
        actions=super().buttons(browser,route,turns,scope)
        if scope.alternate:return actions
        raw=[t for t in turns if not t.startswith(COMMAND)]
        layout=positions(raw,combine_axes=True,project_pairs=True)
        cursor=0;new=[];key=None
        for i,refs in enumerate(scope.rows):
            if i in dict(scope.resolved):continue
            available=actions[cursor:cursor+len(refs)]
            cursor+=len(refs)
            ask=raw[-1][slice(*layout[i].target)] if len(layout)==len(scope.rows) else raw[-1]
            all_items=[(scope.sku,r) for r in refs]
            chosen=all_items if OPEN.get()==i else shortlist(browser,self.descriptions,all_items,ask,3 if len(scope.rows)==1 else 2)
            by_id=dict(zip(all_items,available))
            new.extend(by_id[item] for item in chosen)
            if len(chosen)<len(refs):
                if key is None:key=self.register(scope)
                signed=browser.signer.dumps([EXPAND,browser.version,route,digest(turns),key,i])
                token=signed.encode('ascii').hex().translate(TO_TRANSPORT)
                label=(f'第{i+1}问 · ' if len(scope.rows)>1 else '')+f'查看更多同来源字段（共{len(refs)}项）'
                new.append(dict(kind='reply',label=label,text=COMMAND+'〔'+token+'〕'))
        return new+actions[cursor:]

    def expanded(self,browser,route,turns):
        m=SIGNED_ACTION.fullmatch(turns[-1])
        if not m:return None
        try:
            data=bytes.fromhex(m[1].translate(FROM_TRANSPORT))
            sig=data.rsplit(b'.',1)[-1]
            if base64_encode(base64_decode(sig))!=sig:return None
            role,version,r,h,key,i=browser.signer.loads(data,max_age=300)
            if (role,version,r,h)!=(EXPAND,browser.version,route,digest(turns[:-1])):return None
            with self.lock:cache=self.choice_cache.get(key)
            if not cache or cache[0]<=monotonic():return None
            scope=cache[1]
            if type(i) is int and 0<=i<len(scope.rows) and i not in dict(scope.resolved):return scope,i
        except (BadData,ValueError,TypeError,KeyError):return None

    def saved(self,key,scope=None):
        with self.lock:
            now=monotonic()
            while self.pending and (len(self.pending)>=512 or next(iter(self.pending.values()))[0]<=now):
                self.pending.popitem(last=False)
            if scope is not None:self.pending[key]=(now+300,scope)
            item=self.pending.get(key)
            return item[1] if item and item[0]>now else None

    def matrix_scope(self,j,turns,page,selected):
        # Earlier complete declarations may explicitly retract the colour or
        # configuration; unresolved product identity still cannot bind a source.
        query=turns[-1]
        if not clean(query) or not MASS.search(query) or NOT_BODY_MASS.search(query):return
        browser=j.manufacturer_browser
        sku=page
        for statement in turns[:-1]:
            if axis_declaration(statement):continue
            title=re.fullmatch(r'\s*(?:我(?:咨询|想问|要查|看的(?:是)?|问的(?:是)?)\s*)?(.+?)[。.!！]?\s*',statement)
            matches=[s for s in browser.by_sku if title and
                     title[1].strip().casefold()==j.catalogue.products[s]['name'].casefold()]
            if len(matches)!=1 or sku and sku!=matches[0]:return
            sku=matches[0]
        if not sku or sku not in browser.by_sku or selected not in (None,sku):return
        mentions={s for _,_,ids in j.catalogue._dialogue_mentions(query.casefold()) for s in ids}
        if mentions:return
        layout=positions(turns,combine_axes=True,project_pairs=True)
        if len(layout)!=1 or any(not SOURCE_STANCE.fullmatch(query[a:b].strip()) for a,b in layout[0].premises):return
        a,b=layout[0].target
        rows=browser.applicable(sku,turns,[len(turns),a,b,1])
        eligible=tuple(k for k,e in rows.items() if e.contract.get('pdf_spec',{}).get('kind')=='mass'
            and set(e.contract['conditions'])=={'exterior_color','configuration'} and admissible(e,turns,j.catalogue))
        if eligible:return Scope(sku,(eligible,))

    def ask_axes(self,j,c,route,turns,scope,state,selected):
        def compatible(ref):
            cond=j.manufacturer_browser.by_sku[scope.sku][ref].contract['conditions']
            return all(cond.get(k)==v for k,v in state.items())
        refs=tuple(ref for ref in scope.rows[0] if compatible(ref))
        if not refs:return None
        scope=replace(scope,rows=(refs,))
        absent=[k for k in ('exterior_color','configuration') if k not in state]
        if len(refs)==1 and not absent and selected:
            browser=j.manufacturer_browser
            try:row=browser.read(browser.by_sku[scope.sku][refs[0]])
            except OSError:row=None
            if not row:return None
            row['facts'].pop('selected_manufacturer_entry',None)
            row['facts']['buyer_confirmed_conditions']=state
            row['text']=row['text'].removeprefix('所选厂商原件条目。')
            parts=[row]
        else:
            if not absent:return None
            what={'exterior_color':'机身颜色','configuration':'称重时是否包括电池和存储卡'}
            question='请确认'+'和'.join(what[k] for k in absent)+'。可以直接回复，也可以选择下面对应的原厂条目。'
            parts=[j.catalogue._reply('clarify',question,scope.sku,missing=absent)]
            # Keep full alternatives from the applicable source for a subsequent
            # user correction; the signed button list reflects the current axes.
            if selected:self.saved((route,digest(turns),scope.sku),selected)
        out=c._public_catalogue_response(dict(parts=parts,facts={}))
        if absent:out['next_actions']=self.buttons(j.manufacturer_browser,route,turns,scope)
        if route=='/api/commerce/knowledge':out.update(decision='public_specification',strategy='rules')
        return out

    def apply(self,j,c,route,payload,normal,page):
        admitted=admitted_public_turns(j.catalogue,route,payload)
        if not admitted or (payload.get('page_selection') and not page):return normal
        turns,selected=admitted
        browser=j.manufacturer_browser
        base_parts=normal.get('parts') or [normal]
        if (page and not turns[-1].startswith(COMMAND) and
            all(p.get('action')=='clarify' and 'product_id' in (p.get('missing') or ()) and not p.get('citations') for p in base_parts)):
            # Preserve the native identity decision before either public browser
            # can offer a source tied to the product page that was contradicted.
            current=norm(turns[-1])
            mentions=j.catalogue._dialogue_mentions(current)
            conflict=any(_has_extension(current,a,b) or page not in owners for a,b,owners in mentions)
            if conflict or not mentions and j.catalogue._different_selected_product(current,page):
                return dict(normal,next_actions=[a for a in normal.get('next_actions',()) if a.get('kind')!='reply'])
        if turns[-1].startswith(COMMAND):
            more=self.expanded(browser,route,turns)
            if more:
                scope,index=more
                if selected not in (None,scope.sku) or page not in (None,scope.sku):return normal
                current=OPEN.set(index)
                try:
                    reply=self.render(j,c,route,turns,scope)
                    return reply or normal
                finally:OPEN.reset(current)
            return super().apply(j,c,route,payload,normal,page)
        orig=super().apply(j,c,route,payload,normal,page)
        if protected(turns) or any(OTHER.search(t) for t in turns) or any(t.startswith(COMMAND) for t in turns):return orig
        parts=orig.get('parts') or [orig]
        if not all(public_part(part) for part in parts):return orig
        if len(turns)>1 and natural_reply(turns[-1]) and clean(turns[-1]):
            names={sku for raw in turns for _,_,ids in j.catalogue._dialogue_mentions(raw.casefold()) for sku in ids}
            binding=page or (next(iter(names)) if len(names)==1 else None)
            if binding and selected in (None,binding) and not names-{binding}:
                pending=self.saved((route,digest(turns[:-1]),binding))
                if pending:
                    response=self.ask_axes(j,c,route,turns,pending,read(turns),pending)
                    if response:return response
        options=orig.get('next_actions',())
        scope=None
        for option in options:
            with_option=[*turns,option.get('text','')]
            verified=self.inspect(browser,route,with_option) or self.expanded(browser,route,with_option)
            if verified:scope=verified[0];break
        if page:
            suggestion=ask_on_page(self,j,c,route,turns,page,selected,orig,prior_scope=scope)
            if suggestion:return suggestion
        if not scope and len(parts)==1 and not parts[0].get('citations'):
            scope=self.matrix_scope(j,turns,page,selected)
        if not scope:return orig
        if (len(parts)==1 and not parts[0].get('citations') and MASS.search(turns[-1])
                and not NOT_BODY_MASS.search(turns[-1]) and len(scope.rows)==1):
            matching=tuple(ref for ref in scope.rows[0] if browser.by_sku[scope.sku][ref].contract.get('pdf_spec',{}).get('kind')=='mass'
                           and set(browser.by_sku[scope.sku][ref].contract['conditions'])=={'exterior_color','configuration'})
            if matching and not ROOT_REQUEST.fullmatch(turns[-1]):
                allowed=replace(scope,rows=(matching,))
                state=read(turns)
                if set(state)!={'exterior_color','configuration'}:
                    # A scoped source menu is already authorized for this exact buyer
                    # turn. A later unbound bare colour cannot establish a product.
                    self.saved((route,digest(turns),scope.sku),allowed)
                    response=self.ask_axes(j,c,route,turns,allowed,state,False)
                    if response:return response
                else:
                    compatible=tuple(ref for ref in matching if browser.by_sku[scope.sku][ref].contract['conditions']==state)
                    if len(compatible)==1:
                        picked=replace(allowed,rows=(compatible,))
                        part=j.catalogue._reply('clarify','已按确认的颜色和称重条件筛选。请查看对应的厂商原件。',scope.sku)
                        response=c._public_catalogue_response(dict(parts=[part],facts={}))
                        response['next_actions']=self.buttons(browser,route,turns,picked)
                        if route=='/api/commerce/knowledge':response.update(decision='public_specification',strategy='rules')
                        return response
        # Remove duplicate native launchers only when this response already offers
        # the signed same-SKU menu and an explicit source change.
        curated=[]
        for action in options:
            text=action.get('text','')
            prev=browser.decision(route,[*turns,text])
            if prev and prev[0]==scope.sku:continue
            root=ROOT_REQUEST.fullmatch(text)
            if root and browser.names.get(root[1].casefold())=={scope.sku}:continue
            if action not in curated:curated.append(action)
        refreshed=list(parts)
        for i,part in enumerate(parts):
            if part.get('citations') or part.get('action') not in ('clarify','uncovered'):continue
            generic=(set(part.get('missing',()))=={'product_id'} or
                     part.get('text') in ('缺少能核实该项的资料。','该型号的公开资料没有覆盖这项规格。'))
            if generic and i<len(scope.rows) and scope.rows[i]:
                prefix='第'+str(i+1)+'问' if len(parts)>1 else '已选 '+j.catalogue.products[scope.sku]['name']
                refreshed[i]=j.catalogue._reply('clarify',prefix+'。请选择要核对的厂商字段。',scope.sku)
        if any(a is not b for a,b in zip(parts,refreshed)):
            orig=c._public_catalogue_response(dict(parts=refreshed,facts={}))
            if route=='/api/commerce/knowledge':orig.update(decision='public_specification',strategy='rules')
        return dict(orig,next_actions=curated)
