"""Public comparison-menu CPU replay. All turns use the simulated storefront directory."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys

import field_suggestions as lane

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK/'v168-runtime'))
sys.path.insert(0, str(WORK/'v167-runtime'))
sys.path.insert(0, str(WORK/'v167-eval'))
from sim_dimensions import catalogue
from space import execute


# Manually written diagnostic descriptions, fixed before scoring or inspecting model output.
CASES = {
    ('晴屿折叠箱 45L', '展开'): [
        ('从地板一直到箱盖最高的地方，我该看哪项？', '外高'),
        ('搁板很浅，我想核对从前脸一直到箱子背后占多远', '外深'),
        ('要从两个柜门之间穿进去，我在量箱子左到右', '外宽')],
    ('素原骑行包 K9', '扩容'): [
        ('装满后朝车尾凸出去多少，前到后这一项', '包深'),
        ('想从包底量到最上面', '包高'),
        ('左右两边张开后占多大一段', '包宽')],
    ('曲岛办公椅 C8', 'R2 装好'): [
        ('是坐垫前沿坐人的地方有多宽，不含扶手', '座面前宽'),
        ('两边扶手外侧到外侧，搬过窄门要看哪个？', '整椅外宽'),
        ('椅背到最前面伸出多远', '整椅外深'),
        ('装好以后从地面到靠背最顶上', '整椅外高'),
        ('随一套配的那些垫圈合起来有几个', '每套垫圈')],
    ('霁木脚轮 R2', '现款'): [
        ('想核对一盒拆出来几个小袋', '每盒袋数'),
        ('单独撕开一袋里面有几个轮子', '每袋件数'),
        ('我要配架子的螺纹，对哪个规格？', '接口')],
    ('霁木层架 T4', '现款'): [
        ('装成一架一共得用几个配件', '每台用量'),
        ('两头能不能拧到一起查哪一个', '接口')],
    ('浅屿桌夹灯 S1', '夹具张开'): [
        ('桌板边比较厚，夹口最多能卡多厚的板子', '最大厚度'),
        ('我想看供电插头的连接制式', '接口')],
    ('松岸滤芯 K6', '替换盒装'): [
        ('我只拆一小袋，里面装几支？', '每袋件数'),
        ('整盒里分装成多少袋？', '每盒袋数'),
        ('与水壶的连接规格怎么查', '接口')],
    ('松岸净水壶 W8', '现款'): [
        ('一整台壶一次装机需要多少个配件', '每台用量'),
        ('与耗材对接的制式该点哪一项', '接口')],
}


def run():
    rows = catalogue()
    results, hits, confirmations = [], Counter(), Counter()
    for (product, condition), cases in CASES.items():
        for question, expected in cases:
            body = dict(product=product, condition=condition, question=question)
            out = lane.suggest(rows, body)
            assert out['mode'] == 'model' and set(out) == {'mode','fields'}
            valid = sorted({field for r in rows if r['product']==product and r['condition']==condition
                            and r['status']=='active' for field in r['fields']})
            assert sorted(out['fields']) == valid
            first = out['fields'][0]
            lexical = min(valid, key=lambda f: (-len(set(f)&set(question)), f))
            hits.update(dict(model=int(first==expected), directory=int(valid[0]==expected), lexical=int(lexical==expected)))
            results.append(dict(**body, expected=expected, first=first, lexical=lexical))
            # A real buyer can select any field including one ranked below the model's top.
            for field in valid:
                claim, = execute(rows, [dict(key='1', op='read', inputs=[[dict(product=product,
                                                                              condition=condition, field=field)]])])
                assert claim['status'] in ('answered','conflict','missing')
                confirmations[claim['status']] += 1
                if claim['status']=='answered':
                    assert claim['citations']
                if product=='浅屿桌夹灯 S1' and field=='最大厚度':
                    assert claim['status']=='conflict' and 'SIM-LAMP-3' not in claim['citations']
    import torch
    import transformers
    return {'device':'cpu','base':lane.MODEL,'weights':'frozen','cases':len(results),
            'base_files':json.loads((lane.HERE/'bge.json').read_bytes())['files'],
            'torch':torch.__version__, 'transformers':transformers.__version__,
            'runtime_sha256':lane.source_pin(),'replay_sha256':lane.digest(__file__),
            'families':len(CASES),'correct_first':dict(hits),'confirmed_reads':dict(confirmations),'rows':results}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    os.environ[lane.BASE_ENV] = str(args.base)
    if os.environ.get(lane.MANIFEST_ENV) or os.environ.get(lane.PIN_ENV):
        raise ValueError('This check evaluates the frozen BGE base')
    report = run()
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n', encoding='utf-8')
    print(report['correct_first'], report['cases'])
