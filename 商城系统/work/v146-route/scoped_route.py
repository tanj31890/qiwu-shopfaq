"""Route a witnessed public product and distinct buyer questions to an isolated local selector."""
import re

from authority_route import protected
from catalogue_adjudication import PUBLIC_TOPICS
from catalogue_browser import COMMAND,ROOT_REQUEST
from catalogue_property_scope import ScopedRegister
from catalogue_question_positions import INTRO,positions
from catalogue_scope_certificate import PURPOSE,SOURCE_STANCE
from catalogue_source_table import TableQuestion
from catalogue_withdrawal import Withdrawal,BUYER,CONFIRM,ID,RETRACT,SCOPE,REJECT_EVENT
from ground_state import CLAUSE,OWNER_PREFIX,OWNER_TAIL,UNRESOLVED
from product_guidance import norm
from proposal import PublicSelector,clean,valid,witnessed
from public_catalog import _has_extension
from public_scope_shadow import admitted_public_turns
from storage_fields import Verifier


IDENTITY_WORDS=re.compile(r'我|我们|请|把|将|先|刚才|之前|上次|先前|前面|原来|刚刚|那个|这个|那款|这款|报过|报的|说的|填的|选的|选定的|确认的|填报的|上一|先前的|以前的|的|了|已|暂时|当前|本次|已选|型号|货号|款号|选择|作废|取消|撤回|撤销|收回|不再按|不再用|不用|[:：\s]')
SWITCH=re.compile(r'改选|改看|改为|改成|更正为|重新(?:确认|选择)|(?:最终|最后)(?:选|确认)')
WRAPPER=re.compile(r'^(?:另外|再问(?:一下)?|顺便(?:再)?问(?:一下)?|还想问|也想问|还有)[，,：:\s]*')


def retire(phrase,ver):
    if not (RETRACT.search(phrase) and ID.search(phrase)) or SCOPE.search(phrase) or REJECT_EVENT.search(phrase):return False
    text=ver.pattern.sub('',phrase)
    return not IDENTITY_WORDS.sub('',text).strip()


def subject(ver,turns,page):
    cat=ver.judge.catalogue
    browser=ver.browser
    active=page
    changes=Withdrawal(cat,typed=True)
    ledger=ScopedRegister(cat)
    for turn in turns[:-1]:
        for m in CLAUSE.finditer(turn):
            phrase=m[0].strip()
            if not phrase:continue
            changes.observe(phrase,ledger)
            ledger.read(phrase)
            if retire(phrase,ver):
                active=None
                continue
            if (SOURCE_STANCE.fullmatch(phrase) or PURPOSE.fullmatch(phrase)) and clean(phrase):continue
            hits=ver.hits(phrase)
            if len(hits)!=1:return None
            match,ids=hits[0]
            if len(ids)!=1 or _has_extension(norm(phrase),match.start(),match.end()):return None
            sku=next(iter(ids))
            if sku not in browser.by_sku:return None
            left,right=phrase[:match.start()].strip(),phrase[match.end():].strip()
            if left and not OWNER_PREFIX.fullmatch(left) and not SWITCH.fullmatch(left.removeprefix('我')):return None
            if right and not OWNER_TAIL.fullmatch(right):return None
            if UNRESOLVED.search(phrase):return None
            if active!=sku and active is not None and not SWITCH.search(left):return None
            if page is not None and page!=sku:return None
            if BUYER in changes.events and changes.events[BUYER]!=sku:return None
            active=sku
    return active


class ScopedSelector(PublicSelector):
    def apply(self,j,commerce,route,payload,ordinary,page):
        if route not in ('/api/chat','/api/commerce/knowledge') or payload.get('page_selection') and not page:return ordinary
        gate=admitted_public_turns(j.catalogue,route,payload)
        if not gate:return ordinary
        turns,selected=gate
        raws=payload.get('messages',payload.get('history',[]))
        if protected(turns) or any(m['role']!='user' and not clean(m['content']) for m in raws):return ordinary
        if not clean(turns[-1]) or turns[-1].startswith(COMMAND) or ROOT_REQUEST.fullmatch(turns[-1]):return ordinary
        with self.lock:
            if not hasattr(j,'scoped_model_verifier'):j.scoped_model_verifier=Verifier(j)
        ver=j.scoped_model_verifier
        # A withdrawal is the only control permitted to supersede the global
        # ambiguity guard, and is never forwarded as a model input.
        for t in turns[:-1]:
            if any(not (clean(s[0]) or retire(s[0].strip(),ver)) for s in CLAUSE.finditer(t)):return ordinary
        sku=subject(ver,turns,page)
        # A user-supplied product_id alone cannot select the model's catalogue.
        if sku is None or sku not in ver.browser.by_sku or selected not in (None,sku):return ordinary
        if any(ids!={sku} for _,ids in ver.hits(turns[-1])):return ordinary
        layout=positions(turns,combine_axes=True,project_pairs=True)
        parts=ordinary.get('parts') or [ordinary]
        if not 1<=len(layout)<=3 or len(parts)!=len(layout):return ordinary
        spans=[cell.host for cell in layout]
        if len(set(spans))!=len(spans) or any(c.premises or c.target!=c.predicate for c in layout):return ordinary
        if any(p.get('topic') not in PUBLIC_TOPICS or p.get('order') or p.get('handoff') for p in parts):return ordinary
        title=j.catalogue.products[sku]['name']
        updated=list(parts)
        for i,(cell,part) in enumerate(zip(layout,parts)):
            if part.get('action') not in ('clarify','uncovered') or part.get('citations') or part.get('next_action'):continue
            a,b=cell.target
            start,end=cell.host
            if a<start or b>end:return ordinary
            prefix=turns[-1][start:a].strip();suffix=turns[-1][b:end].strip()
            if suffix or prefix and not (INTRO.fullmatch(prefix) or WRAPPER.fullmatch(prefix)):continue
            focus=turns[-1][a:b]
            model_turns=[title,focus]
            rows={'PUBLIC/'+k:e for k,e in ver.browser.applicable(sku,turns,[len(turns),a,b,i+1]).items()}
            if not rows:continue
            cards=[dict(id=k,text=self.cards[k]['text']) for k in sorted(rows)]
            try:
                with self.lock:guess=self.select(model_turns,focus,cards)
            except (OSError,RuntimeError,ValueError,TypeError,KeyError):
                self.event(route,turns,sku,[a,b],'unavailable');continue
            if not valid(guess,rows):
                self.event(route,turns,sku,[a,b],'abstain' if guess is None else 'invalid');continue
            rid,score=guess['id'],guess['score']
            matches=[k for k,e in rows.items() if witnessed(e,focus,model_turns,ver)]
            if matches!=[rid]:
                self.event(route,turns,sku,[a,b],'field_conflict' if matches else 'unverified',rid,score);continue
            entry=rows[rid]
            try:row=ver.browser.read(entry)
            except OSError:row=None
            if not row:
                self.event(route,turns,sku,[a,b],'evidence_failed',rid,score);continue
            self.event(route,turns,sku,[a,b],'direct',rid,score)
            if self.mode=='shadow':continue
            row['facts'].pop('selected_manufacturer_entry',None)
            row['facts']['verified_nlu_selection']=rid
            row['text']=row['text'].removeprefix('所选厂商原件条目。')
            if 'source_table' in entry.contract:TableQuestion(entry.contract,entry.row).decorate(row)
            updated[i]=dict(row,span=dict(start=a,end=b))
        if all(before is after for before,after in zip(parts,updated)):return ordinary
        reply=commerce._public_catalogue_response(dict(parts=updated,facts={}))
        if any(p is original and p.get('action') in ('clarify','uncovered') for p,original in zip(updated,parts)):
            for action in ordinary.get('next_actions',()):
                if action not in reply['next_actions']:reply['next_actions'].append(action)
        if route=='/api/commerce/knowledge':reply.update(decision='public_specification',strategy='rules')
        return reply
