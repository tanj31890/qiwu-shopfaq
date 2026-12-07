"""Source-side matching for an independently confirmed owner and buyer-supported scope.
It neither admits a user nor proves an interpretation of their words.
"""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json

TABLE=Path(__file__).with_name('compiled-source')/'datum.json'
TABLE_SHA='248c73f29c19e2b4204e5ddf0fe17949f3e9b71d0a1c7f5dc5029f26ddb247a6'

@lru_cache(maxsize=1)
def _verified_rows():
    data=TABLE.read_bytes()
    if sha256(data).hexdigest()!=TABLE_SHA:raise ValueError('Source table changed')
    return json.loads(data)['rows']

# Compositional subject expressions. Each expansion must independently match a
# verified row with every introduced selector; synonyms never expand across SKUs.
EXPRESSIONS={
    'lan_port':('network_port',{'link':'lan'}),
    'shipment':('packaged_product',{'mass_basis':'shipping'}),
    'single_armrest':('armrest',{'relative_to':'single_armrest'}),
}
def same(value,allowed):
    return any(type(value) is type(a) and value==a for a in allowed)

def normalize(subject,measure,selectors):
    if subject in EXPRESSIONS:
        subject,implied=EXPRESSIONS[subject]
        for axis,val in implied.items():
            if axis in selectors and not same(selectors[axis],[val]):return None
            selectors[axis]=val
    if subject=='armrest' and measure=='separation' and selectors.get('relative_to')=='armrest_pair':
        subject='armrest_pair'
    if 'energy_source' in selectors:
        if selectors['energy_source']!='battery_installed' or selectors.get('battery_state','installed')!='installed':return None
        selectors.pop('energy_source');selectors['battery_state']='installed'
    band=selectors.get('band_ghz')
    if type(band) in (float,int) and band in (2.4,5):selectors['band_ghz']='2.4' if band==2.4 else '5'
    return subject,selectors

def projectable(form,variant,projection):
    if form=='verbatim_no_unit':return projection=='verbatim_no_unit'
    if projection in ('published','verbatim'):return True
    if projection=='named_axes':return form=='approximate_dimensions' and variant['measure']=='dimensions'
    if projection=='single_nominal':return form in ('nominal_measurement','approximate_count','discrete_count') or bool(variant.get('components'))
    if projection=='exact_count':return form=='discrete_count'
    if projection=='upper_limit':return form=='upper_limit'
    if projection=='interval':return form=='interval'
    return False

def resolve(owner, subject, measure, *, reading='nominal',document='any',selectors=None,projection='published'):
    def fail(reason):return {'status':'unsupported','reason':reason,'evidence':None}
    if not all(type(x) is str and x for x in (owner,subject,measure,reading,document,projection)):
        return fail('invalid_scope')
    if reading not in ('nominal','verbatim'):return fail('unsupported_reading')
    if selectors is None:selectors={}
    if type(selectors) is not dict or not all(type(k) is str and type(v) in (str,int,float,bool) for k,v in selectors.items()):
        return fail('invalid_selector')
    norm=normalize(subject,measure,selectors.copy())
    if norm is None:return fail('conflicting_selector')
    subject,selectors=norm
    matches=[];needs=set();target_found=False;selector_match=False
    for r in _verified_rows():
        if r['owner']!=owner or document not in ('any',r['document']):continue
        for v in r['variants']:
            if (subject,measure)!=(v['subject'],v['measure']):continue
            target_found=True
            options={**v['published'],**v['required']}
            if not all(k in options and same(val,options[k]) for k,val in selectors.items()):continue
            missing=v['required'].keys()-selectors.keys()
            if missing:
                needs.update(missing)
                continue
            selector_match=True
            if not projectable(r['form'],v,projection):continue
            e={k:r[k] for k in ('source_ref','owner','source_sha256','locator','document','form','units','unit_policy','printed_literal','restriction')}
            e.update(subject=v['subject'],measure=v['measure'],required=v['required'],published=v['published'])
            if 'components' in v:e.update(components=v['components'],qualifier=v['qualifier'])
            if r['form']=='verbatim_no_unit':e['unit_missing']=True
            matches.append(e)
    if len(matches)==1:return dict(status='unique',reason='verified_original_row',evidence=deepcopy(matches[0]))
    if len(matches)>1:return dict(status='ambiguous',reason='multiple_verified_original_rows',evidence=None)
    if needs:return dict(status='clarify',reason='missing_required_selector',missing=sorted(needs),evidence=None)
    if selector_match:return fail('unsupported_projection')
    return fail('unverified_selector' if target_found else 'unverified_target_or_document')


