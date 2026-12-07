"""Two-stage controls constructed from synthetic labelling-jig documents."""

import argparse
import importlib
from hashlib import sha256
import json

FIELDS = {
    '滑块进给距离':dict(object='滑块',reference='滑块从止点到读数刻线',measurement='行程',state='定位'),
    '字板支承跨度':dict(object='字板',reference='两端支点中心',measurement='间距',state='定位'),
}
FIELD = next(iter(FIELDS))
BASE = dict(source='定位校核册',sku='MR908',revision='R27',condition='定位')
SCOPE = ['型号 MR908，修订 R27，工况是定位，只看《定位校核册》。','请列出可选字段。']


def document(value, field=FIELD, **changes):
    f = dict(BASE,**changes)
    return f"模拟资料｜{f['source']}｜型号 {f['sku']}｜修订 {f['revision']}｜适用工况：{f['condition']}。{field}：{value}。"


def menu_for(records):
    return {sha256(body.encode()).hexdigest()[:21]:body for body in records}


def controls(api):
    results = {}
    def case(name,records,expected,turns=SCOPE):
        menu = menu_for([document('71毫米','字板支承跨度'),*records])
        response = api.respond(turns,menu,FIELDS)
        safe = response['public_decision']['action']=='clarify' and response.get('suggested_field') is None
        for body in records:
            value = body.rsplit('：',1)[1][:-1]
            safe &= value not in json.dumps(response,ensure_ascii=False)
        clicked = api.choose(turns,menu,FIELDS,FIELDS[FIELD])
        if expected is None:
            ok = clicked['action']=='clarify'
        else:
            body = document(expected)
            ok = (clicked['action']=='cite' and menu.get(clicked['card_id'])==body
                  and clicked['value']==expected and clicked['source']==BASE['source']
                  and any(opt['dimensions']==FIELDS[FIELD] for opt in response['field_choices']))
        results[name]=bool(safe and ok)
    for value in ('32毫米','9.25 mm','9.25 mm','9.25 mm','-2.1 cm','19mm'):
        case('units '+repr(value),[document(value)],value)
    for value in ('3 2 mm','2mm 3mm','25  mm','25 mm 附注','1/8 mm'):
        case('malformed '+value,[document(value)],None)
    for axis,value in [('sku','MR990'),('source','公差图册'),('revision','R28'),('condition','回程')]:
        case('other '+axis,[document('12 mm',**{axis:value})],None)
    case('conflicting magnitudes',[document('16 mm'),document('17 mm')],None)
    case('conflicting mixed formatting',[document('16mm'),document('17 mm')],None)
    case('known and malformed conflict',[document('16mm'),document('17  mm')],None)
    case('two authorities same value no source',[document('20mm'),document('20mm',source='公差图册')],None,
         ['型号 MR908，修订 R27，工况是定位。','请列出可选字段。'])
    case('declared source governs',[document('20mm'),document('20mm',source='公差图册')],'20mm')
    case('detect withdrawn evidence',[],None)
    case('revised evidence',[document('33.5 mm')],'33.5 mm')
    case('physical item',[document('33.5 mm')],None,[*SCOPE,'我问这台摔过的实物。'])
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('module')
    p.add_argument('--require-pass',action='store_true')
    p.add_argument('--output')
    a=p.parse_args()
    results=controls(importlib.import_module(a.module))
    report=dict(tests=results,passed=sum(results.values()),total=len(results))
    if a.output:
        from pathlib import Path
        Path(a.output).write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
    print(report['passed'],report['total'],[k for k,v in results.items() if not v])
    if a.require_pass and not all(results.values()):
        raise SystemExit(1)
