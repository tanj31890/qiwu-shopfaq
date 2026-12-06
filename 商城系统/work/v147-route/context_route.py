"""Public product context, source-constrained field resolution and explicit manufacturer choices."""
from dataclasses import dataclass
import re

from authority_route import protected
from catalogue_adjudication import PUBLIC_TOPICS
from catalogue_browser import COMMAND,ROOT_REQUEST
from catalogue_context import requirements
from catalogue_defined_field import DefinedFields
from catalogue_question_positions import INTRO,positions
from catalogue_reading import CatalogueConstraints
from catalogue_scope_certificate import PURPOSE,SOURCE_STANCE
from catalogue_source_table import TableQuestion
from ground_state import CLAUSE,FIELD_DECL,REFERENT
from product_guidance import norm
from proposal import PublicSelector,clean,valid,witnessed
from public_catalog import _has_extension
from public_scope_shadow import admitted_public_turns
from scoped_route import WRAPPER,retire,subject
from storage_fields import Verifier
from field_state import ask_matches,axis_tokens,declaration,source_meaning


@dataclass
class Context:
    sku:str
    state:list
    field:str


BROWSE_INTENT=re.compile(r'(?:挑|选择?|看看?|查看|浏览).{0,22}(?:厂商|厂家|原厂|商品|规格|参数|资料|条目)|(?:厂商|厂家|原厂|商品|规格|资料).{0,18}(?:选项|有哪些|有什么|目录|条目)')


def bind(ver,turns,page,layout):
    stripped=[]
    state={}
    declared=''
    for raw in turns[:-1]:
        owner_parts=[]
        for m in CLAUSE.finditer(raw):
            phrase=m[0].strip()
            if not phrase:continue
            if retire(phrase,ver):
                state.clear();declared=''
                owner_parts.append(phrase)
                continue
            if not clean(phrase):return None
            condition=declaration(phrase)
            if condition:
                if condition.axis in state and state[condition.axis].value!=condition.value:return None
                state[condition.axis]=condition
                continue
            named=FIELD_DECL.fullmatch(phrase)
            if named and not ver.hits(phrase) and not (PURPOSE.fullmatch(phrase) or SOURCE_STANCE.fullmatch(phrase)):
                if declared:return None
                declared=named['field'].strip()
                continue
            # Carry a qualifier only inside the same established product scope.
            if ver.hits(phrase) and (state or declared):return None
            owner_parts.append(phrase)
        if owner_parts:stripped.append('，'.join(owner_parts))
    sku=subject(ver,[*stripped,turns[-1]],page)
    if not sku and not state and not declared and all(clean(t) for t in turns):
        owners=ver.owners(turns,layout,0)
        distinct={s for s,_ in owners}
        if len(distinct)==1 and (page is None or page in distinct):
            sku=distinct.pop()
    if not sku or sku not in ver.browser.by_sku:return None
    for m,ids in ver.hits(turns[-1]):
        if ids!={sku} or _has_extension(norm(turns[-1]),m.start(),m.end()):return None
    if declared and (len(layout)!=1 or not REFERENT.fullmatch(turns[-1].strip())):return None
    return Context(sku,list(state.values()),declared)


def admissible(entry,turns,cat):
    return all(DefinedFields.edition_supported(t,entry.record) and
               CatalogueConstraints.from_request(norm(t)).permits(entry.row,None,entry.record) and
               all(r.permits(cat,entry.row) for r in requirements(t,cat)) for t in turns)


def matches_scope(entry,state,ask):
    meaning=source_meaning(entry)
    text_values={(axis,v) for _,axis,v in axis_tokens(ask)}
    values=text_values|{(s.axis,s.value) for s in state}
    return not values or meaning is not None and values=={(meaning.axis,meaning.value)}


def public_part(part):
    return (not part.get('order') and not part.get('handoff') and not part.get('next_action') and
            (part.get('topic') in PUBLIC_TOPICS or not part.get('topic') and
             part.get('action') in ('clarify','uncovered') and not part.get('citations') and
             set(part.get('missing') or ()) <= {'product_id','public_product_id','public_field'}))


def raw_field(focus,ver,sku):
    hits=ver.hits(focus)
    if not hits:return focus
    if len(hits)!=1:return None
    m,ids=hits[0]
    if ids!={sku} or m.start()!=0:return None
    return focus[m.end():].lstrip(' 的，,:：')


def labels(rows):
    # Include the actual published selector when multiple rows share a heading.
    for rid,entry in rows.items():
        text=entry.row['label']
        selector=entry.contract.get('source_table',{}).get('selector','').strip(': ')
        axes=entry.contract['conditions']
        if selector:text+=' · '+selector
        if axes:text+=' · '+'、'.join(str(k)+'='+str(v) for k,v in sorted(axes.items()))
        yield rid,text+' · '+entry.record.document_id


class ContextSelector(PublicSelector):
    def apply(self,j,commerce,route,payload,ordinary,page):
        if route not in ('/api/chat','/api/commerce/knowledge') or payload.get('page_selection') and not page:return ordinary
        gate=admitted_public_turns(j.catalogue,route,payload)
        if not gate:return ordinary
        turns,selected=gate
        if not clean(turns[-1]) or protected(turns) or turns[-1].startswith(COMMAND) or ROOT_REQUEST.fullmatch(turns[-1]):return ordinary
        msgs=payload.get('messages',payload.get('history',()))
        if any(m['role']!='user' and not clean(m['content']) for m in msgs):return ordinary
        layout=positions(turns,combine_axes=True,project_pairs=True)
        parts=ordinary.get('parts') or [ordinary]
        with self.lock:
            if not hasattr(j,'context_model_verifier'):j.context_model_verifier=Verifier(j)
        ver=j.context_model_verifier
        if not layout:
            if (self.mode=='shadow' or not page or selected not in (None,page) or
                    not BROWSE_INTENT.search(turns[-1]) or not all(clean(t) for t in turns) or
                    any(ids!={page} for t in turns for _,ids in ver.hits(t)) or
                    any(p.get('citations') or p.get('action') not in ('clarify','uncovered') for p in parts) or
                    not all(public_part(p) for p in parts) or page not in ver.browser.by_sku):
                return ordinary
            title=j.catalogue.products[page]['name']
            action=dict(kind='reply',label='浏览 '+title+' 的全部厂商原件条目',
                        text='请浏览「'+title+'」的厂商资料目录。')
            return dict(ordinary,next_actions=[action,*ordinary.get('next_actions',())])
        if len(layout)>3 or len(layout)!=len(parts) or not all(public_part(p) for p in parts):return ordinary
        if len({c.host for c in layout})!=len(layout) or any(c.target!=c.predicate for c in layout):return ordinary
        bound=bind(ver,turns,page,layout)
        if not bound or selected not in (None,bound.sku):return ordinary
        sku=bound.sku
        title=j.catalogue.products[sku]['name']
        updated=list(parts)
        actions=[]
        for i,(cell,part) in enumerate(zip(layout,parts)):
            if part.get('action') not in ('uncovered','clarify') or part.get('citations'):continue
            a,b=cell.target
            focus=turns[-1][a:b]
            anchor=[len(turns),a,b,i+1]
            field=raw_field(focus,ver,sku)
            if not field:continue
            context=list(bound.state)
            premises=[turns[-1][l:r] for l,r in cell.premises]
            safe=True
            for pre in premises:
                value=declaration(pre)
                if value:context.append(value)
                elif not (PURPOSE.fullmatch(pre) or SOURCE_STANCE.fullmatch(pre)):safe=False
            left,right=cell.host
            before=turns[-1][left:a].strip(' ，,')
            after=turns[-1][b:right].strip(' ，,')
            if after or before and not (INTRO.fullmatch(before) or WRAPPER.fullmatch(before) or before in premises):safe=False
            if len(set((s.axis,s.value) for s in context))!=len({s.axis for s in context}):continue
            effective=bound.field or field
            local=[title,*[s.raw for s in context],*([bound.field] if bound.field else []),focus]
            eligible=ver.browser.applicable(sku,turns,anchor)
            rows={'PUBLIC/'+k:e for k,e in eligible.items() if matches_scope(e,context,effective)}
            if not rows:continue
            # Restrict direct proof to positive, understood source constraints.
            # Incomplete premises can still support opening a fresh catalogue browser.
            proved=[]
            if safe:
                for rid,e in rows.items():
                    if not admissible(e,[*turns[:-1],*premises,focus],j.catalogue):continue
                    if (not context and witnessed(e,effective,[title,effective],ver)) or ask_matches(e,effective,context):
                        proved.append(rid)
            supported_once=len(proved)==1
            cards=[dict(id=k,text=self.cards[k]['text']) for k in sorted(rows)]
            try:
                with self.lock:guess=self.select(local,focus,cards)
            except (OSError,ValueError,TypeError,RuntimeError,KeyError):
                guess=None
            guessed=guess['id'] if valid(guess,rows) else None
            score=guess['score'] if guessed else None
            if supported_once:
                rid=proved[0]
                try:row=ver.browser.read(rows[rid])
                except OSError:row=None
                if row:
                    mode='direct_model' if rid==guessed else 'direct_source'
                    self.event(route,turns,sku,[a,b],mode,guessed,score)
                    if self.mode!='shadow':
                        row['facts'].pop('selected_manufacturer_entry',None)
                        row['facts']['verified_source_selection']=rid
                        if rid==guessed:row['facts']['verified_nlu_selection']=rid
                        row['text']=row['text'].removeprefix('所选厂商原件条目。')
                        if 'source_table' in rows[rid].contract:TableQuestion(rows[rid].contract,rows[rid].row).decorate(row)
                        updated[i]=dict(row,span=dict(start=a,end=b))
                    continue
            self.event(route,turns,sku,[a,b],'offer' if safe else 'browse',guessed,score)
            if self.mode=='shadow' or route=='/api/commerce/knowledge' and len(payload.get('history',()))>6:continue
            if not safe:
                actions.append(ver.browser.browse_action(route,turns,sku,anchor))
                continue
            # These are explicit source choices. No model prediction is accepted as
            # the customer's response, and a listing neither cites nor exposes a value.
            short={k:v for k,v in rows.items() if k in proved} if proved else rows
            if guessed in short and admissible(short[guessed],[*turns[:-1],*premises,focus],j.catalogue):
                short={guessed:short[guessed],**short}
            else:guessed=None
            if len(short)>6:
                if guessed:
                    label=next(labels({guessed:rows[guessed]}))[1]
                    actions.append(ver.browser.action(route,turns,sku,'read',rows[guessed].ref,anchor,'可选原件：'+label))
                actions.append(ver.browser.browse_action(route,turns,sku,anchor))
            else:
                for rid,label in labels(short):
                    actions.append(ver.browser.action(route,turns,sku,'read',rows[rid].ref,anchor,'查看 '+label))
        if self.mode=='shadow':return ordinary
        changed=any(p is not old for p,old in zip(updated,parts))
        if not changed and not actions:return ordinary
        if changed:
            reply=commerce._public_catalogue_response(dict(parts=updated,facts={}))
            if route=='/api/commerce/knowledge':reply.update(decision='public_specification',strategy='rules')
        else:reply=dict(ordinary)
        if actions or any(p is old and p.get('action') in ('clarify','uncovered') for p,old in zip(updated,parts)):
            options=[]
            for action in [*actions,*ordinary.get('next_actions',()),*reply.get('next_actions',())]:
                if action not in options:options.append(action)
            reply['next_actions']=options
        return reply
