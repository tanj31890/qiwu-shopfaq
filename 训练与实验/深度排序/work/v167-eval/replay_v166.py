"""Replay the previously published dialogue panel after explicit catalogue choices."""

import argparse
from pathlib import Path
import sys


WORK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(WORK/'v167-runtime'), str(WORK/'v166-test')]
from comparison import execute
from benchmark import read_json, write_json


def values(**fields):
    return {name:dict(value=v, unit=unit) for name,(v,unit) in fields.items()}


# Transcription of the public descriptions into structured simulated catalogue fields.
DOCUMENTS = {
    'JNP-1': ('611A','出厂',values(接口=('燕尾18','code'), 孔距=(32,'mm'), 每盒=(4,'count'))),
    'JNP-2': ('611B','出厂',values(接口=('燕尾18','code'), 孔距=(36,'mm'), 每盒=(6,'count'))),
    'JNP-3': ('878','出厂',values(接口=('燕尾18','code'), 孔距=('3.2','cm'))),
    'JNP-4': ('611B','出厂',values(孔距=(32,'mm'), 每盒=(8,'count'))),
    'QMD-1': ('524M','无内衬',values(净宽=('12.0','cm'), 每套=(3,'count'))),
    'QMD-2': ('524M','无内衬',values(净宽=(120,'mm'), 每套=(3,'count'))),
    'QMD-3': ('524M','无内衬',values(净宽=(119,'mm'), 每套=(3,'count'))),
    'QMD-4': ('524M','有内衬',values(净宽=(110,'mm'), 每套=(3,'count'))),
    'YGC-1': ('406S','展开',values(净高=(385,'mm'))), 'YGC-2': ('406T','展开',values(净高=('43.5','cm'))),
    'YGC-3': ('406T','折叠',values(厚度=(8,'cm'))), 'YGC-4': ('406S','展开',values(净高=(395,'mm'))),
    'YGC-5': ('406T','展开',values(净高=(445,'mm'))),
    'FLK-1': ('771K','盒装',values(每盒=(2,'count'), 每袋=(5,'count'), 接口=('P9','code'))),
    'FLK-2': ('870','原厂固定座',values(每台=(4,'count'), 接口=('P7','code'))),
    'FLK-3': ('870','可拆固定座',values(每台=(4,'count'), 接口=('P9','code'))),
    'MXK-1': ('789R','装上止挡',values(净深=(16,'cm'), 接口=('D4','code'))),
    'MXK-2': ('789L','装上止挡',values(净深=(185,'mm'), 接口=('D6','code'))),
    'MXK-3': ('179','左支座',values(净深=(180,'mm'), 接口=('D6','code'))),
    'MXK-4': ('789L','拆下止挡',values(净深=(205,'mm'))),
}


def group(product, condition, field, *sources):
    scope = dict(product=product, condition=condition, field=field)
    return [dict(scope, source=name) for name in sources] if sources else [scope]


def job(key, op, *inputs, **options):
    return dict(key=key, op=op, inputs=list(inputs), **options)


def choices(case):
    last = case['turns'][-1]
    product_family = case['documents'][0]['id'].split('-')[0]
    if product_family == 'JNP':
        variant = '611B' if '611B' in last else '611A'
        def g(product, field):
            return group(product, '出厂', field)
        return [job('fit','match',g(variant,'接口'),g('878','接口'),g(variant,'孔距'),g('878','孔距')),
                job('pieces','multiply',g(variant,'每盒'),quantity=2)]
    if product_family == 'QMD':
        width = group('524M','无内衬','净宽','栖墨道摆拍托架商品尺规','栖墨道摆拍托架包装尺规')
        pieces = group('524M','无内衬','每套')
        return [job('width','consensus',width), job('pieces','multiply',pieces,quantity=4)]
    if product_family == 'YGC':
        short, tall = (group(product,'展开','净高') for product in ('406S','406T'))
        return [job('delta','difference',tall,short), job('fits','at_most',short,limit=390)]
    if product_family == 'FLK':
        host = '可拆固定座' if '改装后的' in last else '原厂固定座' if '没改过' in last else '未确认'
        layers = [group('771K','盒装',k) for k in ('每盒','每袋')]
        return [job('pieces','multiply',*layers,quantity=3),
                job('full_units','capacity',*layers,group('870',host,'每台'),group('771K','盒装','接口'),
                    group('870',host,'接口'),quantity=3)]
    if product_family == 'MXK':
        tray = '789L' if '789L' in last else '789R'
        condition = '拆下止挡' if '拆了' in last else '装上止挡'
        depth = group(tray,condition,'净深')
        return [job('fit','match',group(tray,condition,'接口'),group('179','左支座','接口'),depth,
                    group('179','左支座','净深'),minimum=[1]),job('depth','read',depth)]
    raise ValueError('No explicit menu translation for the public development scenario')


def predict(public, out):
    records = []
    for case in read_json(public)['cases']:
        rows = []
        for published in case['documents']:
            ref, source, state = (published[name] for name in ('id','source','state'))
            product, condition, fields = DOCUMENTS[ref]
            rows.append(dict(id=ref, product=product, condition=condition, source=source,
                             title=source, status=state, fields=fields))
        claims = execute(rows, choices(case))
        records.append(dict(id=case['id'], claims=claims))
    write_json(out, dict(cases=records))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('public', type=Path)
    p.add_argument('predictions', type=Path)
    a = p.parse_args()
    predict(a.public, a.predictions)
