"""Sign buyer-initiated source changes and reissue other public choices after each selection."""
from collections import OrderedDict
from dataclasses import dataclass,replace
import json
from pathlib import Path
import re
import secrets
from time import monotonic

from authority_route import protected
from catalogue_adjudication import PUBLIC_TOPICS
from catalogue_browser import COMMAND,FROM_TRANSPORT,GROUP_LABEL,ROOT_REQUEST,SIGNED_ACTION,TO_TRANSPORT,digest
from catalogue_pdf_specs import ASSEMBLED,BARE_BODY,COLOR,COLORS,PdfSpecQuestion
from catalogue_question_positions import positions
from catalogue_record import requested_record
from catalogue_source_table import TableQuestion,field_forms
from context_route import ContextSelector,admissible,bind,matches_scope,public_part
from ground_state import CLAUSE
from itsdangerous import BadData
from itsdangerous.encoding import base64_decode,base64_encode
from product_guidance import norm
from proposal import clean
from public_scope_shadow import admitted_public_turns
from storage_fields import Verifier

ROLE='shopfaq.public-field-choice.2'
SPEECH=re.compile(r'我|我们|确认|选择|选定|只查|只看|查|问|核对|填写|记录|当前|现在|这次|本次|仍按|按|以|配色|颜色|机型|外观|外壳|配置|称量|计重|口径|条件|方案|组合|这项|该项|采用|就是|指的是|应当|为准|单独|仅|只|用|取|选|算|是|为|的|与|及|和|[，,、。:：\s]')
SUBJECT={'body_only':'仅机身','including_battery_and_card':'包含电池及存储卡','wood':'木材','steel':'钢材','masonry':'砖石'}


def camera_state(raw):
    matches=[]
    for m in COLOR.finditer(raw):
        key=next((k for k,v in COLORS.items() if m[0].casefold()==k or m[0].startswith(v[0])),None)
        if key:matches.append((m.span(),'exterior_color',key))
    for pattern,value in ((ASSEMBLED,'including_battery_and_card'),(BARE_BODY,'body_only')):
        matches.extend((m.span(),'configuration',value) for m in pattern.finditer(raw))
    if not matches:return None
    residue=raw
    for (a,b),_,_ in sorted(matches,reverse=True):residue=residue[:a]+' '+residue[b:]
    if SPEECH.sub('',residue).strip():return None
    return [(k,v) for _,k,v in matches]


def present(entry,cat,descriptions):
    row=entry.row
    c=entry.contract
    cn=next((s for s in sorted(cat.field_labels.get(entry.ref,()),key=lambda v:(len(v),v)) if re.search('[一-龥]',s)),None)
    if not cn and c.get('source_table'):
        cn=next((v for v in sorted(field_forms(c['source_table']['key']),key=lambda v:(len(v),v)) if re.search('[一-龥]',v)),None)
    cn=cn or descriptions.get(entry.ref) or GROUP_LABEL.get(entry.group,'规格')
    extra=[]
    for v in c['conditions'].values():extra.append(COLORS.get(v,SUBJECT.get(v,str(v))))
    selector=c.get('source_table',{}).get('selector','').strip(': ')
    if selector:extra.append(selector)
    kind={'product_page':'厂商产品页','specification':'厂商规格表','spec_sheet':'厂商规格表','manual':'厂商手册'}.get(entry.record.publication,'厂商原件')
    return ' · '.join(dict.fromkeys([cn,row['label'],*extra,kind]))


@dataclass(frozen=True)
class Scope:
    sku:str
    rows:tuple
    resolved:tuple=()
    alternate:bool=False
    prior:tuple=()


class Choices(ContextSelector):
    def __init__(self,select,mode,receipt,site):
        def contextual(turns,focus,cards):
            joined=[turns[0],'；'.join(turns[1:-1]),turns[-1]] if len(turns)>3 else turns
            return select(joined,focus,cards)
        super().__init__(contextual,mode,receipt,site)
        self.choice_cache=OrderedDict()
        self.descriptions={}
        descriptions=Path(__file__).resolve().parent.parent/'v146-semantic/cross-12000/descriptions.json'
        if descriptions.is_file():self.descriptions=json.loads(descriptions.read_bytes())

    def register(self,scope):
        now=monotonic();key=secrets.token_hex(12)
        with self.lock:
            while self.choice_cache and (len(self.choice_cache)>=512 or next(iter(self.choice_cache.values()))[0]<=now):
                self.choice_cache.popitem(last=False)
            self.choice_cache[key]=(now+300,scope)
        return key

    def inspect(self,browser,route,turns):
        match=SIGNED_ACTION.fullmatch(turns[-1])
        if not match:return None
        try:
            raw=bytes.fromhex(match[1].translate(FROM_TRANSPORT))
            sig=raw.rsplit(b'.',1)[-1]
            if base64_encode(base64_decode(sig))!=sig:return None
            role,version,r,h,key,op,i,ref=browser.signer.loads(raw,max_age=300)
            if role!=ROLE or version!=browser.version or r!=route or h!=digest(turns[:-1]):return None
            with self.lock:value=self.choice_cache.get(key)
            if not value or value[0]<=monotonic():return None
            scope=value[1]
            if not 0<=i<len(scope.rows):return None
            if op=='read' and ref not in scope.rows[i] or op not in ('read','all'):return None
            return scope,op,i,ref
        except (BadData,ValueError,TypeError,KeyError):return None

    def buttons(self,browser,route,turns,scope):
        key=self.register(scope)
        h=digest(turns)
        def make(op,i,ref,label):
            signed=browser.signer.dumps([ROLE,browser.version,route,h,key,op,i,ref])
            token=signed.encode('ascii').hex().translate(TO_TRANSPORT)
            return dict(kind='reply',label=label,text=COMMAND+'〔'+token+'〕')
        actions=[]
        for i,items in enumerate(scope.rows):
            if i in dict(scope.resolved):continue
            prefix=('第'+str(i+1)+'问 · ') if len(scope.rows)>1 else ''
            for ref in items:
                row=browser.by_sku[scope.sku][ref]
                actions.append(make('read',i,ref,prefix+present(row,browser.cat,self.descriptions)))
        if not scope.alternate:
            actions.append(make('all',0,'','另查 '+browser.cat.products[scope.sku]['name']+' 的全部厂商原件（可选其他资料来源）'))
        return actions

    def render(self,j,c,route,turns,scope):
        browser=j.manufacturer_browser
        parts=[]
        for i,ref in sorted(scope.resolved):
            try:row=browser.read(browser.by_sku[scope.sku][ref])
            except (KeyError,OSError):row=None
            if not row:return None
            if (i,ref) in scope.prior:
                row['facts'].pop('selected_manufacturer_entry',None)
                row['text']=row['text'].removeprefix('所选厂商原件条目。')
            parts.append(row)
        if not parts:
            parts=[j.catalogue._reply('clarify','请选择要查的厂商原件条目。每个选项列出公开字段和出处；可以选择与先前问题不同的资料来源。',scope.sku)]
        reply=c._public_catalogue_response(dict(parts=parts,facts={}))
        # Renew every outstanding question's options against the new user transcript.
        reply['next_actions']=self.buttons(browser,route,turns,scope)
        if route=='/api/commerce/knowledge':reply.update(decision='public_specification',strategy='rules')
        return reply

    def apply(self,j,c,route,payload,ordinary,page):
        gate=admitted_public_turns(j.catalogue,route,payload)
        if not gate or (payload.get('page_selection') and not page):return ordinary
        turns,selected=gate
        browser=j.manufacturer_browser
        msgs=payload.get('messages',payload.get('history',()))
        if self.mode!='shadow' and turns[-1].startswith(COMMAND):
            decision=self.inspect(browser,route,turns)
            if not decision:return ordinary
            scope,op,index,ref=decision
            if selected not in (None,scope.sku) or page not in (None,scope.sku):return ordinary
            if op=='all':
                complete=tuple(sorted(browser.by_sku[scope.sku]))
                scope=replace(scope,rows=tuple(complete for _ in scope.rows),alternate=True)
            else:
                done=dict(scope.resolved)
                if index in done:return ordinary
                done[index]=ref
                scope=replace(scope,resolved=tuple(done.items()))
            result=self.render(j,c,route,turns,scope)
            return result or ordinary
        if any(m['role']!='user' and not clean(m['content']) for m in msgs):return ordinary
        if any(t.startswith(COMMAND) for t in turns):return ordinary
        orig=super().apply(j,c,route,payload,ordinary,page)
        if self.mode=='shadow' or protected(turns) or not all(clean(t) for t in turns):return orig
        if ROOT_REQUEST.fullmatch(turns[-1]):return orig
        with self.lock:
            if not hasattr(j,'choice_state_verifier'):j.choice_state_verifier=Verifier(j)
        ver=j.choice_state_verifier
        layout=positions(turns,combine_axes=True,project_pairs=True)
        parts=orig.get('parts') or [orig]
        if any(not public_part(p) for p in parts):return orig
        axes={};owner_turns=[];raw_state=[]
        for t in turns[:-1]:
            keep=[]
            for piece in CLAUSE.finditer(t):
                text=piece[0].strip()
                values=camera_state(text)
                if values:
                    for k,v in values:axes.setdefault(k,set()).add(v)
                    raw_state.append(text)
                else:keep.append(text)
            if keep:owner_turns.append('，'.join(keep))
        bound=bind(ver,[*owner_turns,turns[-1]],page,layout) if layout else None
        owners={s for t in turns for _,ids in ver.hits(t) for s in ids}
        sku=bound.sku if bound else page
        if not sku:
            valid=[browser.decision(route,[*turns,a.get('text','')]) for a in orig.get('next_actions',())]
            nominations={v[0] for v in valid if v}
            if len(nominations)==1:sku=nominations.pop()
        if not sku or sku not in browser.by_sku or owners-{sku} or selected not in (None,sku):return orig
        if not any(p.get('action') in ('uncovered','clarify') and not p.get('citations') for p in parts):return orig
        keys=[];changed=False;output=list(parts);resolved=[]
        preferred={}
        for action in orig.get('next_actions',()):
            v=browser.decision(route,[*turns,action.get('text','')])
            if v and v[0]==sku and v[1]=='read':preferred.setdefault(v[3][3],v[2])
        aligned=bool(layout and len(layout)==len(parts))
        if not aligned:keys=[()]
        else:
            for i,(cell,p) in enumerate(zip(layout,parts)):
                a,b=cell.target;focus=turns[-1][a:b]
                available=browser.applicable(sku,turns,[len(turns),a,b,i+1])
                if raw_state and bound:
                    # Only full source-specific colour/configuration clauses may establish a mass.
                    pieces=[(k,e) for k,e in available.items() if e.contract.get('pdf_spec',{}).get('kind')=='mass'
                            and all(axes.get(key)=={value} for key,value in e.contract['conditions'].items())
                            and set(axes)==set(e.contract['conditions'])]
                    if len(pieces)==1 and p.get('action') in ('uncovered','clarify') and not cell.premises and cell.predicate==cell.target:
                        k,e=pieces[0]
                        claim=PdfSpecQuestion(e.contract,e.row)
                        if (cell.host==cell.target and not any(pat.search(focus) for pat in (COLOR,ASSEMBLED,BARE_BODY))
                                and claim.matches(focus) and admissible(e,[*turns[:-1],focus],j.catalogue)
                                and not any(ver.hits(t) for t in raw_state)):
                            model_turns=[j.catalogue.products[sku]['name'],'；'.join(raw_state),focus]
                            with self.lock:
                                try:guess=self.select(model_turns,focus,[dict(id='PUBLIC/'+rid,text=self.cards['PUBLIC/'+rid]['text']) for rid in sorted(available)])
                                except (RuntimeError,ValueError,KeyError,TypeError,OSError):guess=None
                            try:row=browser.read(e)
                            except OSError:row=None
                            if row:
                                rid='PUBLIC/'+k
                                row['facts'].pop('selected_manufacturer_entry',None)
                                row['facts']['verified_source_selection']=rid
                                from proposal import valid
                                predicted=guess['id'] if valid(guess,{'PUBLIC/'+v for v in available}) else None
                                if predicted==rid:row['facts']['verified_nlu_selection']=rid
                                self.event(route,turns,sku,[a,b],'direct_model' if predicted==rid else 'direct_source',predicted,guess['score'] if predicted else None)
                                row['text']=row['text'].removeprefix('所选厂商原件条目。')
                                claim.decorate(row)
                                output[i]=row;changed=True
                citations=output[i].get('citations',())
                if len(citations)==1:
                    ref=citations[0]['id'].removeprefix('PUBLIC/')
                    if ref in available:resolved.append((i,ref))
                picked={k:e for k,e in available.items()
                        if matches_scope(e,bound.state if bound else (),focus) and
                        all(key not in axes or len(axes[key])!=1 or axes[key]=={val}
                            for key,val in e.contract['conditions'].items())}
                if raw_state:
                    mass={k:e for k,e in picked.items() if e.contract.get('pdf_spec',{}).get('kind')=='mass'
                          and PdfSpecQuestion(e.contract,e.row).matches(focus)}
                    if mass:
                        picked=mass
                        if output[i].get('action') in ('clarify','uncovered'):
                            pending=[s for key,s in (('exterior_color','机身颜色'),('configuration','计重时包含的配件'))
                                     if len(axes.get(key,()))!=1]
                            if pending:
                                output[i]=j.catalogue._reply('clarify','请确认'+'和'.join(pending)+'，再选择对应的厂商原件条目。',sku)
                                changed=True
                best=preferred.get(i+1)
                ordered=([best] if best in picked else [])+[k for k in picked if k!=best]
                keys.append(tuple(ordered))
        if changed:
            orig=c._public_catalogue_response(dict(parts=output,facts={}))
            if route=='/api/commerce/knowledge':orig.update(decision='public_specification',strategy='rules')
        if aligned and len(resolved)==len(keys):return orig
        scope=Scope(sku,tuple(keys),tuple(resolved),prior=tuple(resolved))
        own=self.buttons(browser,route,turns,scope)
        # Keep public navigation, mixed business actions and all source citations intact.
        return dict(orig,next_actions=[*own,*orig.get('next_actions',())])
