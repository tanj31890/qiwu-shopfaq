"""Intersect the buyer's untouched question with physically checked source predicates."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from catalogue_adjudication import ACTIVE_SCOPE, physical, PRIVATE_SOURCE, PUBLIC_TOPICS
from catalogue_document_integrity import final_document_check
from catalogue_original_witness import DECLARATION, DOC
from catalogue_scope_certificate import OWNER_BEFORE, OWNER_AFTER, PURPOSE, SOURCE_STANCE
from catalogue_source_equivalence import resolve, _verified_rows
from catalogue_source_language import (FORMAT_ONLY, MEDIUM, PHYSICAL, SCOPE_CHANGE, YESNO,
    phrases, strip_intervals, residue, WHOLE)
from public_scope_shadow import admitted_public_turns, ORDER_REFERENCE, PRIVATE
from catalogue_candidate_plan import SECRET

LANGUAGE=Path(__file__).parent/'compiled-source/language.json'
LANGUAGE_SHA='38744f035b1e96d484a1690050033d9685af1d6371850a53b688db48def94c3f'
SPLIT=re.compile(r"[^？?。；;！!]+[？?。；;！!]?")
NO=re.compile(r"未|没|不|否|撤|改装|替换|更换|假如|假设|如果|要是|可能|听说|据说|并非|除了|比较|相比|换算|折合|[<>≤≥]")
LINK=re.compile(r"^\s*(?:另外|另外一个问题|另一(?:项|栏|个问题)|再问一下|再单独问|接着问|顺便问)(?:只|也)?")
LEAD=re.compile(r"^(?:请问|请|问下|我想知道|我想问|帮忙查一下|帮我查一下|麻烦查一下|请帮我查一下|请查一下)\s*")
NONCOMMIT=re.compile(r"不|没|未|并非|如果|假设|假如|可能|别人|听说|[“”「」『』\x22]")

def questions(text):
    """Only complete, non-overlapping, independent interrogatives. Preserve the entire host."""
    items=list(SPLIT.finditer(text))
    if not 1<=len(items)<=8 or ''.join(x[0] for x in items)!=text:return []
    if any(not x[0].rstrip().endswith(('?','？')) for x in items):return []
    return [m.span() for m in items]

def owner_text(text,name):
    hits=phrases([name],text)
    if len(hits)!=1:return None
    a,b=hits[0]
    before=text[:a].strip(); after=text[b:].strip(' ，,。!?？!；;')
    if (OWNER_BEFORE.fullmatch(before) or DECLARATION.fullmatch(before)) and OWNER_AFTER.fullmatch(after):
        return name
    return None

class CompiledFields:
    def __init__(self,judge):
        self.judge=judge
        self.catalogue=judge.catalogue
        content=LANGUAGE.read_bytes()
        if sha256(content).hexdigest()!=LANGUAGE_SHA:raise ValueError('Changed source-language review')
        language={r['ref']:r for r in json.loads(content)['rows']}
        self.by_owner=defaultdict(list)
        for datum in _verified_rows():
            ref=datum['source_ref'].removeprefix('PUBLIC/')
            lex=language[ref]; row=self.catalogue.docs[ref]
            evidence=self.catalogue.evidence(datum['source_ref'],self.catalogue.version)
            if (ref not in judge.claims or not evidence or
                (datum['owner'],lex['sku'],lex['printed_value'],lex['raw_unit'],datum['locator'],datum['source_sha256'])!=
                (row['product_id'],row['product_id'],row['value'],row['unit'],evidence['source_section'],evidence['source_record']['source_sha256'])):
                raise ValueError('Source row is not installed with the reviewed original')
            self.by_owner[datum['owner']].append((datum,lex))

    def enforce_instance(self,commerce,route,turns,parts,page):
        # A public page authenticates the catalogue owner. An explicit request
        # for the buyer's own physical item cannot be satisfied by any of its
        # manufacturer rows, including citations created by the older path.
        if page not in self.by_owner:return
        current=questions(turns[-1])
        if len(current)!=len(parts):return
        active=False
        for raw in turns[:-1]:
            if NONCOMMIT.search(raw):return
            for text in re.split('[。；;，,]',raw):
                if not text:continue
                mentions=self.catalogue._dialogue_mentions(text)
                if any(ids!={page} for _,_,ids in mentions):return
                target_names=[word for _,lex in self.by_owner[page] for group in lex['term_roles']['required_groups'] for word in group]
                if phrases(target_names,text):return
                if (PHYSICAL.search(text) or physical(text)) and ACTIVE_SCOPE.search(text):active=True
                elif DOC.search(text):active=False
        if not active:return
        out=list(parts)
        for i,(a,b) in enumerate(current):
            text=turns[-1][a:b]
            if DOC.search(text) or NONCOMMIT.search(text):continue
            refs=parts[i].get('citations',[])
            if refs and all(c.get('id','').startswith('PUBLIC/') and
                            self.catalogue.docs.get(c['id'][7:],{}).get('product_id')==page for c in refs):
                out[i]=self.catalogue._reply('uncovered','现有原厂资料无法核对您收到的这件实物。',page,missing=['actual_item'])
        if out!=parts:
            result=commerce._public_catalogue_response(dict(facts={},parts=out))
            if route=='/api/commerce/knowledge':result.update(decision='multi_scope' if len(out)>1 else 'uncovered',strategy='rules')
            return result

    def history(self,turns,verified):
        """Unknown historical conditions are retained as a reason to abstain."""
        owners=set();public=False;docs=set()
        for turn in turns:
            if physical(turn) or NO.search(turn) or SCOPE_CHANGE.search(turn):return
            for text in re.split('[，,。；;]',turn):
                text=text.strip()
                if not text:continue
                candidates={sku for sku in self.by_owner if owner_text(text,self.catalogue.products[sku]['name'])}
                if candidates:
                    owners.update(candidates);continue
                if SOURCE_STANCE.fullmatch(text) or PURPOSE.fullmatch(text):
                    public|=bool(DOC.search(text))
                    docs.update(k for rx,k in MEDIUM if rx.search(text))
                    continue
                return
        if verified:
            if owners and owners!={verified}:return
            owners.add(verified)
        if len(owners)==1:return next(iter(owners)),public,docs

    def match(self,sku,text,nominal,docs):
        if sku not in self.by_owner:return
        if not (nominal or DOC.search(text)) or any(rx.search(text) for rx in (PHYSICAL,PRIVATE_SOURCE,NO,YESNO)) or physical(text):return
        span=LINK.sub('',LEAD.sub('',text.strip()))
        active_docs=docs|{k for rx,k in MEDIUM if rx.search(span)}
        if len(active_docs)>1:return
        candidates=[]
        for datum,lex in self.by_owner[sku]:
            if active_docs and datum['document'] not in active_docs:continue
            roles=lex['term_roles']
            if not all(phrases(group,span) for group in roles['required_groups']):continue
            if not roles['subject'] and any(phrases(other['term_roles']['subject'],span)
                                           for _,other in self.by_owner[sku] if other['ref']!=lex['ref'] and other['term_roles']['subject']):continue
            if datum['unit_policy']=='verbatim_only' and not FORMAT_ONLY.search(span):continue
            words=[word for group in roles['required_groups'] for word in group]
            terms=[w for q in datum['source_conditions'] if q['required'] for w in q['terms']]
            remain=strip_intervals(span,phrases(words+terms,span))
            for rx,_ in MEDIUM:remain=rx.sub(' ',remain)
            if not roles['subject']:remain=WHOLE.sub(' ',remain)
            if residue(remain):continue
            variant=datum['variants'][0]
            # A required source selector must have its own literal in the
            # buyer's local words. Only singleton published alternatives qualify.
            needs=variant['required']
            groups=[q['terms'] for q in datum['source_conditions'] if q['required']]
            if len(groups)!=len(needs) or any(len(v)!=1 for v in needs.values()) or not all(phrases(g,span) for g in groups):continue
            reading='verbatim' if FORMAT_ONLY.search(span) else 'nominal'
            result=resolve(sku,variant['subject'],variant['measure'],reading=reading,document=next(iter(active_docs),'any'),
                selectors={key:values[0] for key,values in needs.items()},
                projection='verbatim_no_unit' if datum['unit_policy']=='verbatim_only' else 'published')
            if result['status']=='unique' and result['evidence']['source_ref']==datum['source_ref']:
                candidates.append((datum,lex))
        if len(candidates)!=1:return
        datum,lex=candidates[0]
        original=self.catalogue.evidence(datum['source_ref'],self.catalogue.version)
        if (not original or original['source_section']!=datum['locator'] or
                original['source_record']['source_sha256']!=datum['source_sha256']):return
        detail=datum['restriction']
        answer=self.catalogue._reply('answer',f"原厂资料在 {lex['source_witness']} 栏标为 {datum['printed_literal']}。{detail}",sku,[original])
        answer['facts']['compiled_source']={'source_sha256':datum['source_sha256'],'locator':datum['locator']}
        return answer

    def answer(self,commerce,route,payload,reply,verified_page_sku):
        minimal=payload.get('messages') if route=='/api/chat' else [*payload.get('history',[]),{'role':'user','content':payload.get('question')}]
        if isinstance(minimal,list) and 1<=len(minimal)<=9 and all(isinstance(m,dict) and m.get('role')=='user'
                and isinstance(m.get('content'),str) and len(m['content'])<=1200 for m in minimal):
            prior=self.enforce_instance(commerce,route,[m['content'] for m in minimal],reply.get('parts') or [reply],verified_page_sku)
            if prior is not None:reply=prior
        admitted=admitted_public_turns(self.catalogue,route,payload)
        if not admitted:return reply
        turns,_=admitted
        messages=payload.get('messages',payload.get('history',[]))
        if any(m.get('role')!='user' for m in messages):return reply
        if any(rx.search(t) for rx in (PRIVATE,SECRET,ORDER_REFERENCE,PRIVATE_SOURCE) for t in turns):return reply
        owner=self.history(turns[:-1],verified_page_sku)
        if not owner:return reply
        sku,nominal,docs=owner
        sections=questions(turns[-1])
        parts=reply.get('parts') or [reply]
        if not sections or len(sections)!=len(parts) or any(p.get('topic') not in PUBLIC_TOPICS for p in parts):return reply
        if any(p.get('facts',{}).get('product_id') not in (None,sku) for p in parts):return reply
        out=list(parts)
        proposals=[self.match(sku,turns[-1][a:b],nominal or verified_page_sku==sku,docs) for a,b in sections]
        # A complete second question may still inherit a shared qualifier
        # outside its own characters. Unknown neighbouring material is never
        # erased to manufacture a new supported answer.
        if len(sections)>1 and not all(proposals):return reply
        for index,(start,end) in enumerate(sections):
            if parts[index].get('citations') or parts[index].get('action')=='answer':continue
            if any(r in {'product_id','hardware_revision','variant'} for r in parts[index].get('missing',[])) and not verified_page_sku:continue
            # A shared first clause may bind all later fields. In this route
            # mixed real-world, qualified, or pending neighbours keep their
            # original response unless each clause independently states scope.
            if len(sections)>1 and any(NO.search(turns[-1][a:b]) or physical(turns[-1][a:b]) or
                                      not DOC.search(turns[-1][a:b]) for a,b in sections):continue
            addition=proposals[index]
            if addition:out[index]=addition
        if out==parts:return reply
        result=commerce._public_catalogue_response(dict(facts={},parts=out))
        if route=='/api/commerce/knowledge':
            result.update(decision='multi_scope' if len(out)>1 else 'public_specification',strategy='rules')
        return final_document_check(self.judge,commerce,route,payload,result)
