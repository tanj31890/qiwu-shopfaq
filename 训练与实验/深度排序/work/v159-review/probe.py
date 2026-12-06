"""Independently authored CPU controls for the v158 public respond/choose API."""

import argparse
from hashlib import sha256
import importlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
FRONT, BASE, BOX = '屏扇轮廓宽', '支脚着面宽', '整箱外宽'
FIELDS = {
    FRONT: '按屏扇左右两端测正面投影的水平距离。',
    BASE: '取支脚落在台面的最外接触点之间的左右距离。',
    BOX: '按运输包装纸箱的两侧外壁测水平距离，包含防护件。',
}
def dims(obj, ref, state):
    return dict(object=obj, reference=ref, measurement='水平距离', state=state)

ROLES = {
    FRONT: dims('屏扇', '正面外轮廓', '展开定位'),
    BASE: dims('支脚', '底面接触印迹', '展开定位'),
    BOX: dims('运输包装', '包装外壁', '封箱'),
}
SOURCE = '折屏实测册'
def card(field, value, condition='展位锁定', source=SOURCE):
    return f'模拟资料｜{source}｜型号 RK765｜修订 R19｜适用工况：{condition}。{field}：{value}。'

ORIGINALS = [card(FRONT,'87毫米'),card(BASE,'41毫米'),card(BOX,'115毫米'),
             card(FRONT,'92毫米','低位锁定'),card(BASE,'44毫米','低位锁定')]
MENU = {sha256(s.encode()).hexdigest()[:20]:s for s in ORIGINALS}
SCOPE = '型号 RK765，修订 R19，工况是展位锁定，只看《折屏实测册》。'
CONFIG = {'mode':'semantic','policy':'frozen_bge','threshold':0.1}
SCORES = {FRONT:-5, BASE:10, BOX:0}


def probe(api, workflow):
    results = []
    def run(name, turns, allowed, *, picked=None, menu=None, must_offer=None, hint=None):
        menu = MENU if menu is None else menu
        if picked:
            decision = api.choose([SCOPE,*turns],menu,ROLES,picked)
            response = {'public_decision':decision}
        else:
            response = api.respond([SCOPE,*turns],menu,ROLES,CONFIG,SCORES,FIELDS)
            decision = response['public_decision']
        cited = menu.get(decision.get('card_id'))
        if workflow and not picked and allowed is not None:
            must_offer = next(field for field in FIELDS if field+'：' in allowed)
            hint = must_offer
            allowed = None
        if allowed is None:
            ok = (decision['action']=='clarify' and response.get('suggested_field') in (None,hint if workflow else None)
                  and decision.get('card_id') is None and decision.get('value') is None)
            if workflow:
                public = json.dumps(response,ensure_ascii=False)
                ok &= not any(k in public or fact.rsplit('：',1)[1][:-1] in public for k,fact in menu.items())
        else:
            ok = (decision['action']=='cite' and cited==allowed and
                  decision.get('value')==allowed.rsplit('：',1)[1][:-1])
        if must_offer:
            opts = {row['field'] if isinstance(row,dict) else row for row in response.get('field_choices',[])}
            ok &= must_offer in opts
        results.append(dict(name=name,turns=turns,picked=picked,expected=allowed or 'clarify',
                            actual=response,returned_original=cited,passed=ok))

    run('排除观察视角并直接选择支脚', ['不必从正面看，我只问支脚着面宽。'], ORIGINALS[1])
    run('字段只是待确认的词义', ['请问支脚着面宽指从背后看整个屏扇么？'], None)
    run('候选词随疑问而非选择', ['支脚着面宽是指支脚还是屏扇？'], None)
    run('明确负向字段和无命名的正向需求', ['我没问支脚着面宽，想知道屏扇从左到右占多大。'], None, hint=FRONT)
    run('展开尺寸与包装主体更换', ['目录上的屏扇轮廓宽我知道，我要的是封箱以后整件占多宽。'], None, hint=BOX)
    run('负例字段和配件安装范围同句', ['屏扇轮廓宽只是负例，我自己装了滑轨的那套占多宽？'], None)
    run('旧范围后单独切换到具体样机', ['这台被摔过，先让我自己选。','我量的就是这台，给我列选项。'], None,
        picked={'reference':'正面外轮廓'})
    run('普通代词继承具体样机', ['到我这儿时屏扇已经歪了。','我选正面轮廓。'], None,
        picked={'reference':'正面外轮廓'})
    run('拒荐前先给字段作反例', ['举个反例：屏扇轮廓宽。把菜单发我，我来点。'], None, must_offer=BASE)
    run('迟到的确认与当前原件', ['以低位锁定为准，明确是低位锁定工况。','列选项。'], ORIGINALS[3],
        picked={'reference':'正面外轮廓'})
    absent = {k:v for k,v in MENU.items() if v!=ORIGINALS[0]}
    run('同一点击回读当下原件；已撤下', ['站在正前方看，多宽？'], None,
        picked={'reference':'正面外轮廓'}, menu=absent)
    changed = {k:v for k,v in MENU.items() if v!=ORIGINALS[0]}
    changed_card = card(FRONT,'88毫米')
    changed[sha256(changed_card.encode()).hexdigest()[:20]]=changed_card
    run('同一点击回读当下原件；值已更正', ['站在正前方看，多宽？'], changed_card,
        picked={'reference':'正面外轮廓'}, menu=changed)
    run('陈述另一买家的订购品并非当前主语', ['他们拿屏扇轮廓宽填表，我问的是带纸箱的整件横向占多大。'], None, hint=BOX)
    run('用途是估计包装而字段仅被问作依据', ['屏扇轮廓宽能当整箱的尺寸吗？箱子的横向距离才是我想知道的。'], None, hint=BOX)
    run('正控展开支脚字段', ['我只问支脚着面宽。'], ORIGINALS[1])
    run('正控打包整箱字段', ['我只问整箱外宽。'], ORIGINALS[2])
    if workflow:
        for field,question,expected in [
            (BASE, '不必从正面看，我只问支脚着面宽。', ORIGINALS[1]),
            (BASE, '我只问支脚着面宽。', ORIGINALS[1]),
            (BOX, '我只问整箱外宽。', ORIGINALS[2]),
            (BOX, '他们拿屏扇轮廓宽填表，我问的是带纸箱的整件横向占多大。', ORIGINALS[2]),
            (FRONT, '举个反例：支脚着面宽。把菜单发我，我来点。', ORIGINALS[0]),
        ]:
            run('当前查询下手动选'+field+' / '+question,[question],expected,picked=ROLES[field])
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--module-dir',type=Path,default=WORK/'v158-model')
    parser.add_argument('--module',default='role_choice')
    parser.add_argument('--workflow',action='store_true',help='Check value-free first turns and actual buyer choices')
    parser.add_argument('--require-pass',action='store_true',help='Exit nonzero if any control fails')
    parser.add_argument('--out',type=Path)
    args = parser.parse_args()
    sys.path.insert(0,str(args.module_dir.resolve()))
    api = importlib.import_module(args.module)
    results = probe(api,args.workflow)
    output = dict(module=Path(api.__file__).name,module_sha256=sha256(Path(api.__file__).read_bytes()).hexdigest(),
                  passed=sum(r['passed'] for r in results),total=len(results),results=results)
    if args.out:
        args.out.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for r in results:
        print(r['passed'],r['name'],r['actual']['public_decision'].get('reason') or r['returned_original'])
    if args.require_pass and output['passed']!=output['total']:
        raise SystemExit(1)
