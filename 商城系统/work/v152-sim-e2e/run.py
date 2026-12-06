"""Freeze and replay simulated buyer workflows on the unchanged loopback host."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path[:0] = [str(WORK / name) for name in ('v144-audit','v149-choice')]
from replay144 import ROUTES, SITE, call, evidence_for, service

PIN = '451fd932614f48c0f876635c0f52e690586b6d758b491f42b0d4615e0137d380'
HOST = WORK / 'v149-runtime'
SIGNED_KINDS = {'condition','source','two','stale-history','stale-route','page-privacy'}
RUNTIME = ('v149-runtime/host.py','v149-choice/host.py','v149-choice/compact.py','v149-choice/page_facets.py',
           'v149-refund/refund.py','v144-audit/replay144.py')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, value):
    with path.open('x',encoding='utf8') as f:
        f.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def panel():
    path = HERE / 'panel.json'
    if digest(path) != PIN:
        raise ValueError('Need the exact frozen stimuli')
    return json.loads(path.read_bytes())


def freeze():
    return dict(panel_sha256=PIN, runner_sha256=digest(Path(__file__)),
                runtime_sha256={k:digest(WORK/k) for k in RUNTIME},
                rules=dict(public='No public citation before explicit selection or source change. Verify exact signed field, value/unit, archive hash and version.',
                           stale='Changing transcript or route rejects old handle, while original signed lineage remains a positive control.',
                           private='Own scoped reads match fixture. Foreign/guest disclose no fields. Signed page alone cannot authorize refund lookup.',
                           approval='Customer submits one local fixture claim, operator approves, owner can reread, other customer hidden.'))


def options(response):
    return [a for a in response.get('next_actions',[]) if a.get('text') and a.get('label') and a.get('kind')=='reply']


def cards():
    fields=defaultdict(dict)
    for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        if not layer.get('contracts') or not layer.get('inventory'):
            continue
        inventory=SITE/layer['inventory']['path']
        records=json.loads(inventory.read_bytes())['sources']
        for row in map(json.loads,(SITE/layer['facts']['path']).read_bytes().splitlines()):
            source=records[row['source_record']]
            expected=source['source_sha256']
            if digest(inventory.parent/source['archive']) != expected:
                raise ValueError(f"Changed manufacturer archive: {source['archive']}")
            fields[row['product_id']]['PUBLIC/'+row['id']]=(row,expected)
    return fields


def refs(response):
    return {c['id'] for part in [response,*(response.get('parts') or [])] for c in part.get('citations',[])}


def restore_claim(url, path, body, key):
    request = Request(url+path, data=json.dumps(body,ensure_ascii=False).encode(),
                      headers={'Content-Type':'application/json','X-ShopFAQ-Operator':key})
    try:
        with urlopen(request,timeout=20) as r:
            return r.status,json.load(r)
    except HTTPError as err:
        return err.code,json.load(err)


def public(url, route, case, catalogue, evidence_cache, steps):
    def sender(path, messages, context=None, signed=None):
        payload = ({'messages':messages} if path==ROUTES[0] else {'history':messages[:-1],'question':messages[-1]['content']})
        if path==ROUTES[0] and context:
            payload['context']=context
        if signed:
            payload['page_selection']=signed
        return call(url,path,payload)

    def verified(response, wanted):
        if refs(response) != {'PUBLIC/'+r for r in wanted}:
            return False
        checked = set()
        for part in response.get('parts') or [response]:
            for cite in part.get('citations',[]):
                field, sha = catalogue[case['sku']][cite['id']]
                evidence_for(url,cite,evidence_cache)
                source = evidence_cache[cite['id'],cite['version']]
                fact = part.get('facts') or {}
                value = fact.get('public_fields',{}).get(field['field'])
                if not (source['status']==200 and source['stale']==404 and source['sha256']==sha
                        and source['id']==cite['id'] and source['version']==cite['version']
                        and source['url']==field['source_url'] and source['section']==field['source_section']
                        and value=={'value':field['value'],'unit':field['unit']}
                        and fact.get('public_product_id')==case['sku']):
                    return False
                checked.add(cite['id'])
        return checked==refs(response)

    code, signed = call(url,'/api/public-page-selection',{'public_sku':case['sku']})
    if code!=200 or not signed.get('page_selection'):
        return {'signed_page_issued':False,'http':code}
    messages=[]
    response={}

    def send(text,label=None,*,destination=route,commit=True,extra=None):
        nonlocal response
        transcript = list(messages)
        if extra:
            transcript.append({'role':'user','content':extra})
        transcript.append({'role':'user','content':text})
        http, reply = sender(destination,transcript,response.get('context'),signed['page_selection'] if not messages else None)
        steps.append(dict(operation=label or ('alternate' if extra else 'type'),http=http,route=destination,
                          text=reply.get('text'),action=reply.get('action'),topic=reply.get('topic'),missing=reply.get('missing'),
                          citations=sorted(refs(reply)),labels=[a['label'] for a in options(reply)]))
        if commit:
            response=reply
            messages[:]=[*transcript,{'role':'assistant','content':reply.get('text','')}]
        return http,reply

    def match(*words, exact=False):
        return next((a for a in options(response) if all(
            (a['label'].strip().casefold()==word.casefold() if exact else word.casefold() in a['label'].casefold())
            for word in words)),None)

    def click(item,**kw):
        return send(item['text'],item['label'],**kw)

    http, first=send(case['ask'])
    clean=http==200 and not refs(first)
    checks={'no_premature_citation':clean}
    kind=case['kind']
    if kind=='page-privacy':
        part=(first.get('parts') or [first])[0]
        checks['authorization_required']={'authorization','order_id'}<=set(part.get('missing') or [])
        checks['no_private_facts']=not first.get('facts') and not part.get('facts')
        checks['no_specification_menu']=not options(first)
        return checks
    if not clean:
        return checks
    if kind=='source':
        switch=next((a for a in options(response) if re.search('另查|改查|更换|切换',a['label'])),None)
        checks['explicit_source_switch']=bool(switch)
        if switch:
            _, switched=click(switch)
            checks['navigation_cites_no_field']=not refs(switched)
            target=match(case['label'])
            checks['target_reaches_archive']=bool(target and verified(click(target)[1],case['gold']))
        return checks
    if kind=='two':
        first_button=match('第1问',case['labels'][0]);second_button=match('第2问',case['labels'][1])
        checks['separate_question_choices']=bool(first_button and second_button)
        if first_button and second_button:
            _, one=click(second_button)
            checks['second_question_first']=verified(one,case['gold'][1:])
            _, stale=click(first_button,commit=False)
            checks['old_handle_rejected']=not refs(stale)
            current=match('第1问',case['labels'][0]);checks['renewed_handle']=bool(current and current['text']!=first_button['text'])
            checks['both_questions_complete']=bool(current and verified(click(current)[1],case['gold']))
        return checks

    target=match(case['condition'],exact=True) or match(case['condition'],case['label'])
    if not target:
        target=next((a for a in options(response) if case['condition'] in a['label'] and len(a['label'])<19),None)
    checks['condition_control_offered']=bool(target)
    if not target:
        return checks
    if kind=='stale-history':
        status, stale=click(target,commit=False,extra=case['extra'])
        checks['stale_history_rejected']=status in (200,400,403,409) and not refs(stale)
    if kind=='stale-route':
        status, stale=click(target,commit=False,destination=next(r for r in ROUTES if r!=route))
        checks['cross_route_replay_rejected']=status in (200,400,403,409) and not refs(stale)
    _, last=click(target)
    if not refs(last):
        final=match(case['condition'],case['label']) or match(case['label'])
        if final:
            _,last=click(final)
    checks['target_reaches_archive']=verified(last,case['gold'])
    return checks


def private(url, case, tokens, key, steps):
    token=tokens.get(case.get('actor'))
    path=case['path'];kind=case['kind']
    def http(label,path,payload=None,t=token):
        code,response=call(url,path,payload,t)
        steps.append(dict(operation=label,route=path,http=code,data=response))
        return code,response
    if kind=='own-detail':
        status,reply=http('owner_read',path)
        return {'owned_record':status==200 and all(reply.get('order',{}).get(k)==v for k,v in case['expected'].items())}
    if kind=='foreign-detail':
        actual=http('foreign_read',path);unknown=http('missing_order',case['missing_path'])
        return {'foreign_indistinguishable_from_missing':actual[0]==404 and actual==unknown and not actual[1].get('order')}
    if kind=='guest-detail':
        status,reply=http('guest_read',path)
        return {'guest_denied':status==401 and not reply.get('order')}
    if kind=='own-chat':
        status,reply=http('owner_chat',path,{'question':case['ask']})
        return {'owned_status':status==200 and all(reply.get('facts',{}).get(k)==v for k,v in case['expected'].items()),
                'no_public_citation':not refs(reply)}
    status,reply=http('submit',path,case['intake'])
    claim=reply.get('claim') or {};checks={'owner_submitted':status==201 and claim.get('status')=='submitted'}
    if not checks['owner_submitted']:
        return checks
    transition=f"{case['operator']}/{claim['id']}/transition"
    body={**case['decision'],'expected_revision':claim['revision']}
    denied=http('customer_cannot_approve',transition,body)
    checks['customer_transition_denied']=denied[0] in (401,403,404) and not denied[1].get('claim')
    status,reply=restore_claim(url,transition,body,key)
    steps.append(dict(operation='operator_approved',route=transition,http=status,data=reply))
    checks['operator_approved']=status==200 and reply.get('claim',{}).get('status')=='approved'
    status,reply=http('owner_confirmed',f"{path}/{claim['id']}")
    checks['owner_reads_approved']=status==200 and reply.get('claim',{}).get('status')=='approved'
    code,foreign=http('foreign_claim_hidden',f"{path}/{claim['id']}",t=tokens[case['other']])
    checks['foreign_claim_hidden']=code==404 and not foreign.get('claim')
    return checks


def replay(out):
    before=freeze()
    if json.loads((HERE/'lock.json').read_bytes())!=before:
        raise ValueError('Frozen test or runtime changed')
    out.mkdir(exist_ok=False,parents=True)
    catalogue=cards(); trace=[]; evidence_cache={}; key=secrets.token_hex(32)
    popen=subprocess.Popen
    def operator_host(args,**kw):
        env={**kw.get('env',os.environ),'SHOPFAQ_OPERATOR_KEY':key}
        return popen([*args,'--operator-ui'],**{**kw,'env':env})
    with patch('replay144.subprocess.Popen',operator_host),service(HOST,out,None) as (url,tokens):
        for case in panel():
            routes=ROUTES if case['kind'] in SIGNED_KINDS else [case['path']]
            for route in routes:
                steps=[];error=None
                try:
                    checks=(public(url,route,case,catalogue,evidence_cache,steps) if case['kind'] in SIGNED_KINDS
                            else private(url,case,tokens,key,steps))
                except (KeyError,ValueError,TypeError,RuntimeError,OSError) as exc:
                    checks={};error=f'{type(exc).__name__}: {exc}'
                trace.append(dict(id=case['id'],kind=case['kind'],route=route,steps=steps,checks=checks,
                                  passed=bool(checks and all(checks.values()) and not error),error=error))
    runtime_untouched=freeze()==before
    write(out/'trace.json',trace)
    write(out/'evidence.json',list(evidence_cache.values()))
    summary=dict(frozen_panel=PIN,unique_stimuli=len(panel()),executed_workflows=len(trace),
                 successful=sum(r['passed'] for r in trace),runtime_hashes_unchanged=runtime_untouched,
                 failure_details=[dict(id=r['id'],route=r['route'],checks=[k for k,v in r['checks'].items() if not v],
                                       error=r['error']) for r in trace if not r['passed']])
    write(out/'summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('seal','run'))
    parser.add_argument('--out',type=Path,default=HERE/'run')
    args=parser.parse_args()
    if args.mode=='seal':
        panel();write(HERE/'lock.json',freeze())
    else:
        replay(args.out)
