"""Render training and retrospective intent diagnostics in the same layout."""
from hashlib import sha256
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np


KEYS = ('recent', 'assistant', 'older', 'recheck', 'business')
NAMES = ('顾客原话', '客服原答', '较早提问', '重新核对', '业务咨询')
FILLS = ('#D783A0', '#A1BADD', '#B7A2C0', '#83B7B1', '#557BB4')
INK = '#1F3B73'
SECONDARY = '#3A5A96'


def read_scores(path, digest):
    source = json.loads(path.read_bytes())
    assert source['head_sha256'] == digest
    order = [source['labels'].index(key) for key in KEYS]
    scores = np.array([row['scores'] for row in source['rows']])[:, order]
    actual = np.array([KEYS.index(row['label']) for row in source['rows']])
    labelled = scores[np.arange(len(actual)), actual].copy()
    predicted = scores.argmax(axis=1)
    scores[np.arange(len(actual)), actual] = -np.inf
    rivals = scores.argmax(axis=1)
    return actual, predicted, rivals, labelled - scores.max(axis=1)


def paired_confusion(fig, comparison):
    from matplotlib.colors import to_rgb
    short = ('原话', '原答', '早问', '复核', '业务')
    expected, base, course = comparison
    gained = np.count_nonzero((base != expected) & (course == expected))
    lost = np.count_nonzero((base == expected) & (course != expected))
    fig.text(.515, .824, f'新增命中 {gained}　新增错分 {lost}',
             ha='right', fontsize=6.6, color=INK, weight='bold')
    for idx,(responses, name) in enumerate(((base, '余弦原型'), (course, '课程意图头'))):
        counts = np.zeros((5,5),dtype=int)
        np.add.at(counts,(expected,responses),1)
        x = .018 if idx==0 else .315
        ax = fig.add_axes([x,.086,.210,.527])
        ax.set(xlim=(-.5,4.5),ylim=(4.5,-.5))
        ax.axis('off')
        fig.text(x+.105,.683,f'{name}　{counts.trace()}/{counts.sum()}',ha='center',
                 fontsize=7.35,weight='bold',color=INK)
        for j,label in enumerate(short):
            ax.text(j,-.63,label,ha='center',va='bottom',size=6.0)
        for i, row in enumerate(counts):
            if idx==0:
                ax.text(5.54,i,NAMES[i],ha='center',va='center',size=6.25)
            for j,count in enumerate(row):
                fraction = count / max(1,row.sum())
                if count:
                    tip = '#3A5A96' if i==j else '#EFA5B4'
                    tint = np.array(to_rgb(tip))
                    face = 1 - (1-tint)*(.23+.77*np.sqrt(fraction))
                else:
                    face = '#F3F6FB'
                ax.add_patch(Rectangle((j-.475,i-.46),.95,.92,fc=face,ec='none'))
                if count:
                    ax.text(j,i,str(count),ha='center',va='center',fontsize=7.8,
                            color='white' if i==j and fraction>.52 else INK,
                            weight='bold' if i==j else 'normal')
    fig.text(.273,.683,'实际意图',ha='center',fontsize=5.8,color=SECONDARY)
    fig.text(.020,.824,'蓝格命中，粉格错分',ha='left',
             fontsize=6.0,color=SECONDARY)


def draw_plate(output, stem, data, heading, x_limit, comparison):
    actual, predicted, rivals, margins = data
    fig = plt.figure(figsize=(7.12,2.35))
    ridges = fig.add_axes([.655,.145,.326,.635])
    ridges.set_ylim(4.51,-.5)
    for x, letter, title in ((.019,'a','同题意图识别'),(.554,'b',heading)):
        fig.text(x,.93,letter,color=SECONDARY,fontsize=10.8,style='italic')
        fig.text(x+.027,.93,title,fontsize=8,weight='bold')
    fig.legend(handles=[
        Line2D([],[],c=SECONDARY,lw=1.6,label='四分位距'),
        Line2D([],[],c=SECONDARY,ls='none',marker='D',ms=3.4,mfc='white',label='中位数'),
    ],loc='upper right',bbox_to_anchor=(.981,.976),ncol=2,frameon=False,
       borderaxespad=0,handlelength=1.,handletextpad=.28,columnspacing=.5,fontsize=6.0)
    fig.add_artist(Line2D([.529,.529],[.094,.972],transform=fig.transFigure,color='#B3C4E0',lw=.55))
    paired_confusion(fig,comparison)
    comparison_note = ('公共 BGE-small 编码　余弦原型基线'
                       if stem == '05-当前模型意图分布' else '12 个购物背景，各含五类末轮问法')
    fig.text(.270, .865, comparison_note, ha='center', fontsize=6.2, color=SECONDARY)
    cohort_title = "既有复测" if stem == "05-当前模型意图分布" else "模拟压力题"
    fig.text(.519,.93,f'{cohort_title} {len(comparison[0])} 题',ha='right',fontsize=7.0)
    for j,(name,fill) in enumerate(zip(('原话','原答','早问','复核','业务'),FILLS)):
        x=.690+.060*j
        fig.add_artist(Rectangle((x,.854),.010,.029,transform=fig.transFigure,fc=fill,ec='none'))
        fig.text(x+.012,.87,name,va='center',fontsize=5.5)
    fig.text(.678,.87,'竞争类',ha='right',va='center',fontsize=5.55,color=SECONDARY)

    bandwidth = .40
    grid = np.linspace(*x_limit, 440)
    kernels = np.exp(-.5 * ((grid[:, None] - margins) / bandwidth) ** 2) / (bandwidth * np.sqrt(2*np.pi))
    height = .62 / max(kernels[:, actual == i].mean(axis=1).max() for i in range(5) if np.any(actual == i))
    ridges.axvspan(x_limit[0], 0, color='#E3AEBE', alpha=.17, lw=0)
    ridges.axvline(0, color=SECONDARY, lw=.85, zorder=6)
    for i in range(5):
        baseline = i + .28
        values = margins[actual == i]
        ridges.axhline(baseline, color='#B3C4E0', lw=.5)
        ridges.text(-.022, i, f'{NAMES[i]}　{len(values)} 条\n中位 {np.median(values):.2f}', transform=ridges.get_yaxis_transform(),
                    ha='right', va='center', fontsize=5.55)
        if not len(values):
            continue
        layers = np.zeros_like(grid)
        for j, color in enumerate(FILLS):
            part = kernels[:, (actual == i) & (rivals == j)].sum(axis=1) / len(values)
            ridges.fill_between(grid, baseline-height*(layers+part), baseline-height*layers, fc=color, lw=0)
            layers += part
        ridges.plot(grid, baseline-height*layers, color=SECONDARY, lw=.55)
        ridges.vlines(values[values < 0], baseline+.02, baseline+.17, color=INK, lw=.65)
        low, middle, high = np.percentile(values, (25, 50, 75))
        ridges.hlines(baseline, low, high, color=SECONDARY, lw=1.6)
        ridges.plot(middle, baseline, marker='D', ms=3.4, mfc='white', mec=SECONDARY, mew=.65)
    ridges.set(xlim=x_limit, xticks=np.arange(2*np.ceil(x_limit[0]/2), x_limit[1]+.01, 2))
    ridges.text(.995, 1.02, '标注得分 − 最强竞争得分', transform=ridges.transAxes,
                ha='right', va='bottom', fontsize=6.25)
    ridges.text(.012, 1.02, '负分差', transform=ridges.transAxes, va='bottom', fontsize=6.05)
    ridges.tick_params(axis='y', left=False, labelleft=False)
    ridges.tick_params(axis='x', length=2.5, width=.55, pad=2)
    ridges.spines[['left', 'right', 'top']].set_visible(False)
    ridges.spines['bottom'].set(color='#8AA6CE', linewidth=.55)

    for ext in ('pdf', 'png'):
        fig.savefig(output / f'{stem}.{ext}', dpi=400, facecolor='white')
    plt.close(fig)


def draw_intent(output, model):
    digest = sha256(model.read_bytes()).hexdigest()
    training = read_scores(output / '意图训练分差.json', digest)
    packet = json.loads((output/'意图原型同题对照.json').read_bytes())
    assert packet['head_sha256'] == digest
    rows = packet['rows']
    assert set(packet['labels']) == set(KEYS)
    assert len({r['question'] for r in rows}) == len(rows)
    def compare(records):
        return tuple(np.array([KEYS.index(row[key]) for row in records])
                     for key in ('label','prediction_prototype','prediction_head'))
    def margins_for(records):
        scores=np.array([[r['scores'][packet['labels'].index(k)] for k in KEYS] for r in records])
        actual,_,predicted=compare(records)
        assert np.array_equal(scores.argmax(axis=1),predicted)
        gold=scores[np.arange(len(actual)),actual].copy()
        scores[np.arange(len(actual)),actual]=-np.inf
        return actual,predicted,scores.argmax(axis=1),gold-scores.max(axis=1)
    old=[r for r in rows if r['cohort']=='original']
    extra=[r for r in rows if r['cohort']=='stress']
    assert len(old)==97 and len(extra)==60
    testing=margins_for(extra)
    # Show each panel's observed score range plus the same kernel padding.
    bounds = [(np.floor(margins.min() - .8), np.ceil(margins.max() + .8))
              for margins in (training[3], testing[3])]
    font = 'C:/Windows/Fonts/Deng.ttf'
    font_manager.fontManager.addfont(font)
    with plt.rc_context({
        'font.family': [font_manager.FontProperties(fname=font).get_name(), 'DejaVu Sans'],
        'font.size': 7.2, 'pdf.fonttype': 42, 'axes.unicode_minus': False,
        'text.color': INK, 'xtick.color': INK, 'ytick.color': INK,
    }):
        draw_plate(output,'05-当前模型意图分布',training,'训练分差　304 题',bounds[0],compare(old))
        draw_plate(output,'05-非训练问法复测',testing,'新增问法分差',bounds[1],compare(extra))


if __name__ == '__main__':
    out = Path(__file__).resolve().parent
    head = out.parents[1] / '商城系统/models/bge-small-zh-dialogue/intent.json'
    draw_intent(out, head)
