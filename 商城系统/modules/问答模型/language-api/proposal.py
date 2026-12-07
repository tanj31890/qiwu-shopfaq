"""A learned selection may nominate a verified record or offer a signed user choice."""
import json
import math
import re
from threading import Lock

from authority_route import protected
from candidate_text import load_candidates
from catalogue_adjudication import PRIVATE_SOURCE,PUBLIC_TOPICS,physical
from catalogue_browser import COMMAND,ROOT_REQUEST
from catalogue_candidate_plan import SECRET
from catalogue_context import requirements
from catalogue_pdf_specs import PdfSpecQuestion
from catalogue_source_table import TableQuestion
from catalogue_question_positions import positions
from catalogue_reading import CatalogueConstraints
from commerce_mixed_authority import SIGNED,transaction
from ground_state import UNRESOLVED
from grounded import FORBIDDEN,INCOMPATIBLE
from product_guidance import norm
from public_scope_shadow import PRIVATE,ORDER_REFERENCE,admitted_public_turns
from storage_fields import Verifier
from rank_client import fingerprint


def clean(text):
    return (not any(rx.search(text) for rx in (PRIVATE,PRIVATE_SOURCE,SECRET,SIGNED,ORDER_REFERENCE,FORBIDDEN,INCOMPATIBLE,UNRESOLVED))
            and not physical(text) and not transaction(text) and not text.startswith(COMMAND) and not ROOT_REQUEST.fullmatch(text))


def valid(proposal,candidates):
    if not isinstance(proposal,dict) or set(proposal)!={'id','score'}:return False
    score=proposal['score']
    return (isinstance(proposal['id'],str) and proposal['id'] in candidates and type(score) in (int,float)
            and math.isfinite(score) and 0<=score<=1)


HEADING_REQUEST=re.compile(r'(?:请问|请查|请|帮我|麻烦|想看|想知道|查一下|核对|厂商|原厂|厂家|官网|官方|页面|规格表|说明书|资料|文档|手册|规格|标注|列出|公布|标称|记录|给出|填写|写着|显示|写的|标的|表中|表里|里面|这一项|那一项|这一栏|那一栏|这个字段|一栏|一项|对应|具体|数值|数据|内容|写|填|的|是|为|多少|什么|如何|呢|吗|[，,。？?：:\s])+',re.I)


def witnessed(entry,focus,turns,ver):
    context=turns[:-1]
    # Any typed condition must additionally be understood from the original
    # question. Many columns share one label across variants and conditions.
    cond=ver.condition_values(entry,turns,[len(turns)-1,0,len(turns[-1])])
    if cond is None:return False
    if ver.field(entry,focus,focus,context):return True
    if entry.contract['conditions']:return False
    if 'pdf_spec' in entry.contract:
        claim=PdfSpecQuestion(entry.contract,entry.row)
        if claim.matches(focus) and claim.allowed(focus,context,entry.record):return True
    if 'source_table' in entry.contract:
        claim=TableQuestion(entry.contract,entry.row)
        if claim.customer_matches(focus,'') and claim.allowed_ask(focus,context,entry.record,focus,[]):return True
    label=entry.row['label'].strip()
    if len(label)<2 or focus.casefold().count(label.casefold())!=1:return False
    before,after=re.split(re.escape(label),focus,maxsplit=1,flags=re.I)
    if not all(not p or HEADING_REQUEST.fullmatch(p) for p in (before,after)):return False
    return (all(CatalogueConstraints.from_request(norm(t)).permits(entry.row,None,entry.record) for t in [*context,focus])
            and all(req.permits(ver.judge.catalogue,entry.row) for t in [*context,focus] for req in requirements(t,ver.judge.catalogue)))


class PublicSelector:
    def __init__(self,select,mode,receipt,site):
        self.select=select
        self.mode=mode
        self.receipt=receipt
        self.cards=load_candidates(site)
        self.lock=Lock()

    def event(self,route,turns,owner,focus,outcome,rid=None,score=None):
        if self.receipt:
            row=dict(route=route,request_digest=fingerprint(turns),sku=owner,focus=focus,outcome=outcome,id=rid,score=score,mode=self.mode)
            with self.lock,self.receipt.open('a',encoding='utf8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')

    def apply(self,j,commerce,route,payload,ordinary,page_sku):
        if route not in ('/api/chat','/api/commerce/knowledge'):return ordinary
        gate=admitted_public_turns(j.catalogue,route,payload)
        if not gate:return ordinary
        turns,selected=gate
        msgs=payload.get('messages',payload.get('history',()))
        if (not all(clean(t) for t in turns) or protected(turns)
                or any(m['role']!='user' and not clean(m['content']) for m in msgs)):
            return ordinary
        parts=ordinary.get('parts') or [ordinary]
        layout=positions(turns,combine_axes=True,project_pairs=True)
        if len(parts)!=1 or len(layout)!=1:return ordinary
        part=parts[0]
        if part.get('action') not in ('clarify','uncovered') or part.get('citations') or part.get('topic') not in PUBLIC_TOPICS:return ordinary
        if part.get('order') or part.get('handoff') or part.get('next_action'):return ordinary
        with self.lock:
            if not hasattr(j,'nlu_field_verifier'):j.nlu_field_verifier=Verifier(j)
        ver=j.nlu_field_verifier
        browser=j.manufacturer_browser
        owners=ver.owners(turns,layout,0)
        anchors={s for s,_ in owners}
        # A complete literal product-name turn is an independently reviewable
        # owner, including when the older span planner split a hyphenated SKU.
        named_turn=False
        if len(turns)==2:
            key=norm(turns[0].strip('。！？?! '))
            names={s for s in browser.by_sku if norm(j.catalogue.products[s]['name'])==key}
            if len(names)==1 and browser.names.get(key)==names:
                anchors.update(names)
                named_turn=True
        if page_sku:anchors.add(page_sku)
        if len(anchors)!=1:return ordinary
        sku=anchors.pop()
        if sku not in browser.by_sku or selected not in (None,sku):return ordinary
        if any(ids!={sku} for t in turns for _,ids in ver.hits(t)):return ordinary
        a,b=layout[0].target
        anchor=[len(turns),a,b,1]
        rows={'PUBLIC/'+key:e for key,e in browser.applicable(sku,turns,anchor).items()}
        if not rows:return ordinary
        focus=turns[-1][a:b]
        cards=[dict(id=k,text=self.cards[k]['text']) for k in sorted(rows)]
        try:
            with self.lock:proposal=self.select(list(turns),focus,cards)
        except (OSError,RuntimeError,ValueError,TypeError,KeyError):
            self.event(route,turns,sku,[a,b],'unavailable')
            return ordinary
        if proposal is None or not valid(proposal,rows):
            self.event(route,turns,sku,[a,b],'abstain' if proposal is None else 'invalid')
            return ordinary
        rid,score=proposal['id'],proposal['score']
        # Strip only a uniquely witnessed SKU occupying an explicit heading in
        # the current focus. It is a source selector, never part of the field.
        field=focus
        hits=ver.hits(focus)
        if len(hits)==1 and hits[0][0].start()==0 and hits[0][1]=={sku}:
            field=focus[hits[0][0].end():].lstrip(' 的，,:：')
        matching=[k for k,e in rows.items() if witnessed(e,field,turns,ver)]
        entry=rows[rid]
        if matching and rid not in matching:
            self.event(route,turns,sku,[a,b],'field_conflict',rid,score)
            return ordinary
        direct=matching==[rid] and (not layout[0].premises and (owners or named_turn or len(turns)==1))
        row=None
        if direct:
            try:row=browser.read(entry)
            except OSError:pass
            if not row:
                self.event(route,turns,sku,[a,b],'evidence_failed',rid,score)
                return ordinary
        self.event(route,turns,sku,[a,b],'direct' if direct else 'confirm',rid,score)
        if self.mode=='shadow':return ordinary
        if direct:
            row['facts'].pop('selected_manufacturer_entry',None)
            row['facts']['verified_nlu_selection']=rid
            row['text']=row['text'].removeprefix('所选厂商原件条目。')
            if 'source_table' in entry.contract:TableQuestion(entry.contract,entry.row).decorate(row)
            response=commerce._public_catalogue_response(dict(parts=[row],facts={}))
            if route=='/api/commerce/knowledge':response.update(decision='public_specification',strategy='rules')
            return response
        if route=='/api/commerce/knowledge' and len(payload.get('history',()))>6:return ordinary
        # The browser rechecks route, complete turn digest, SKU, anchor, source
        # version and file upon an actual user click. The label has no values.
        label=entry.row['label']+' · '+entry.record.document_id
        if entry.contract['conditions']:
            label+=' · '+'、'.join(f'{k}={v}' for k,v in sorted(entry.contract['conditions'].items()))
        # If the publication repeats one heading in this scope, expose the
        # original locator so the customer can distinguish the alternatives.
        if sum(e.row['label']==entry.row['label'] for e in rows.values())>1:label+=' · '+entry.row['source_section']
        action=browser.action(route,turns,sku,'read',entry.ref,anchor,'查看可能相关的厂商条目：'+label)
        return dict(ordinary,next_actions=[action,*ordinary.get('next_actions',())])
