"""Compose the three extended evaluations at their own denominators."""
from collections import defaultdict
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Polygon, Rectangle

HERE=Path(__file__).resolve().parent
INK='#233654'
BLUE='#3A5A96'
PALE='#B3C4E0'
PINK='#EFA5B4'
GRID='#DDE5F0'
ARMS=('bm25','bge_small','frozen_reranker','released')
FONT='C:/Windows/Fonts/msyh.ttc'

def heading(fig,x,y,letter,text):
    fig.text(x,y,letter,color=BLUE,fontsize=9.2,fontstyle='italic',va='center')
    fig.text(x+.024,y,text,color=INK,fontsize=8.4,weight='bold',va='center')

def rank_panel(fig, rows):
    ax = fig.add_axes((.025, .665, .469, .237))
    ax.axis('off')
    sizes = sorted({len(row['candidates']) for row in rows})
    groups = [[row for row in rows if len(row['candidates']) == size] for size in sizes] + [rows]
    ax.set(xlim=(-1.03, len(groups)), ylim=(4, -.31))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list(
        'rank', ['#E9EFF8', '#9EB7DC', '#496FA9', '#203B71'])
    norm = matplotlib.colors.Normalize(.60, .90)
    for j, subset in enumerate(groups):
        name = f'{sizes[j]} 个候选' if j < len(sizes) else '全部'
        ax.text(j + .50, -.08, f'{name}　{len(subset)} 题', ha='center', va='bottom', fontsize=6.25)
        for i, arm in enumerate(ARMS):
            hit = sum(row['ranks'][arm] == 1 for row in subset)
            fraction = hit / len(subset)
            fill = cmap(norm(fraction))
            label_color = 'white' if fraction >= .77 else '#0B1A32'
            ax.add_patch(Rectangle((j + .022, i + .055), .956, .9, fc=fill, ec='none'))
            ax.text(j + .10, i + .50, f'{fraction:.1%}', fontsize=7.8, weight='bold',
                    ha='left', va='center', color=label_color)
            ax.text(j + .88, i + .50, f'{hit} 题', fontsize=5.9,
                    ha='right', va='center', color=label_color)
    for i, name in enumerate(('BM25', 'BGE 双编码', '冻结交叉编码', '课程 LoRA')):
        ax.text(-.085, i + .50, name, ha='right', va='center', fontsize=6.6,
                weight='bold' if i == 3 else 'normal')
    scale = fig.add_axes((.154, .635, .323, .012))
    scale.imshow(np.linspace(.6, .9, 240)[None, :], cmap=cmap, norm=norm,
                 aspect='auto', extent=(60, 90, 0, 1))
    scale.set(yticks=[], xticks=[60, 70, 80, 90], xticklabels=['60%', '70%', '80%', '90%'])
    scale.tick_params(axis='x', length=0, pad=1, labelsize=5.7)
    for spine in scale.spines.values():
        spine.set_visible(False)
    fig.text(.039, .640, '首位命中率', fontsize=6.15, va='center', color=BLUE)
    gained = sum(row['ranks']['released'] == 1 and row['ranks']['frozen_reranker'] > 1 for row in rows)
    lost = sum(row['ranks']['frozen_reranker'] == 1 and row['ranks']['released'] > 1 for row in rows)
    fig.text(.032, .562, 'LoRA 较冻结交叉编码', fontsize=6.1, va='center')
    fig.text(.195, .562, f'新增 {gained}', fontsize=6.5, weight='bold', color=BLUE, va='center')
    fig.text(.263, .562, f'失去 {lost}', fontsize=6.5, weight='bold', color='#9C3C59', va='center')
    fig.text(.333, .562, f'净增 {gained-lost} 题（{(gained-lost)/len(rows)*100:+.1f} 个百分点）',
             fontsize=6.1, va='center')


def catalogue_panel(fig, rows):
    ax = fig.add_axes((.535, .623, .448, .293))
    ax.axis('off')
    ax.set(xlim=(-20, 55), ylim=(8.5, -.85))
    fields = ('颜色', '尺寸', '尺码', '长 × 宽 × 高')
    groups = [[row for row in rows if row['case']['field'] == field] for field in fields]
    groups.append([row for row in rows if row['case']['field'] not in fields])
    statuses = ('correct', 'clarified', 'wrong', 'no_answer')
    colors = dict(zip(statuses, (BLUE, PALE, PINK, '#D6CAD3')))
    ax.text(0, -.49, '每格 1 个商品　左上基座，右下 LoRA', fontsize=6.15, va='center', color=BLUE)
    ax.text(55, -.49, '对 / 澄 / 错', fontsize=5.9, ha='right', va='center', color=BLUE)
    start = .19
    columns = 43
    for name, subset in zip((*fields, '其他字段'), groups):
        pairs = sorted((row['base']['verdict'], row['tuned']['verdict']) for row in subset)
        height = (len(pairs) + columns - 1) // columns
        mid = start + height / 2
        ax.text(-1.05, mid, f'{name}　{len(subset)} 题', ha='right', va='center', fontsize=6.25)
        for index, (base, tuned) in enumerate(pairs):
            row, x = divmod(index, columns)
            y = mid + (row - (height - 1) / 2) * .43 - .17
            ax.add_patch(Polygon([(x, y), (x + .90, y), (x, y + .34)],
                                 fc=colors[base], ec='none'))
            ax.add_patch(Polygon([(x + .90, y), (x + .90, y + .34), (x, y + .34)],
                                 fc=colors[tuned], ec='none'))
        outcomes = ' / '.join(str(sum(tuned == status for _, tuned in pairs)) for status in statuses[:3])
        ax.text(55, mid, outcomes, ha='right', va='center', fontsize=6.1)
        start += height + .27
    names = ('答对', '澄清', '错答', '未答')
    for j, (status, name, fill) in enumerate(zip(statuses, names, colors.values())):
        x = .535 + j * .112
        fig.add_artist(Rectangle((x, .550), .012, .023, transform=fig.transFigure, fc=fill, ec='none'))
        counts = [sum(row[arm]['verdict'] == status for row in rows) for arm in ('base', 'tuned')]
        fig.text(x + .016, .562, f'{name} {counts[0]}→{counts[1]}', va='center', fontsize=6.3)
    fig.text(.535, .595, '右列为 LoRA 题数　下方汇总为基座 → LoRA', fontsize=6.05, color=BLUE)


def package_panel(fig, rows):
    colors = (PALE, BLUE, PINK, '#EAE5ED')
    for x, kind, title in zip((.027, .354, .681), ('count', 'included', None),
                              ('包装件数', '是否随附', '非包装问法')):
        ax = fig.add_axes((x, .088, .292, .335))
        ax.axis('off')
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.text(.5, .94, title, ha='center', va='center', fontsize=7.4, weight='bold')
        for col, split in enumerate(('short_dev', 'long_dev')):
            subset = [row for row in rows if row['split'] == split and row['expected'][0] == kind]
            base = sum(row['syntax']['exact'] for row in subset)
            tuned = sum(row['released']['exact'] for row in subset)
            both = sum(row['syntax']['exact'] and row['released']['exact'] for row in subset)
            parts = (both, tuned - both, base - both, len(subset) - base - tuned + both)
            cells = [fill for count, fill in zip(parts, colors) for _ in range(count)]
            row_count = 12
            columns = (len(cells) + row_count - 1) // row_count
            center = .244 + .51 * col
            start = center - columns * .022 / 2
            top = .215 + row_count * .038
            ax.text(center, top + .085,
                    f'{"短问" if col == 0 else "长问"}（{len(subset)} 条）',
                    ha='center', va='center', fontsize=6.25, color=BLUE)
            for index, fill in enumerate(cells):
                cell_x, y = divmod(index, row_count)
                ax.add_patch(Rectangle((start + cell_x * .022, top - (y + 1) * .038),
                                       .022, .038, fc=fill, ec='white', lw=.23))
            ax.text(center, .105, f'{base} → {tuned}', ha='center', va='center',
                    fontsize=7.25, weight='bold')
    fig.text(.465, .462, '每格 1 条', fontsize=6.05, color=BLUE, va='center')
    for i, (fill, label) in enumerate(zip(colors, ('均正确', '新增正确', '转为错误', '均未达标'))):
        x = .585 + i * .100
        fig.add_artist(Rectangle((x, .450), .012, .024, transform=fig.transFigure, fc=fill, ec='none'))
        fig.text(x + .018, .462, label, va='center', fontsize=6.2)


def ranking_summary(rows):
    families=defaultdict(list)
    for row in rows:
        families[row['family']].append(row)
    # Paired cluster bootstrap: one draw resamples entire product families, preserving
    # all four arms and all questions belonging to the selected family.
    groups=list(families.values())
    draws=np.random.default_rng(20261207).integers(len(groups),size=(10000,len(groups)))
    scores={}
    for arm in ARMS:
        hit=lambda row: row['ranks'][arm]==1
        gained=sum(not hit(row) and row['ranks']['released']==1 for row in rows)
        lost=sum(hit(row) and row['ranks']['released']!=1 for row in rows)
        deltas=np.array([np.mean([int(row['ranks']['released']==1)-int(hit(row)) for row in group])
                         for group in groups])
        interval=np.quantile(deltas[draws].mean(axis=1),[.025,.975])
        scores[arm]=dict(n=len(rows),top1=sum(map(hit,rows)),
            family_macro_delta_lora=float(deltas.mean()),family_cluster_interval_95=interval.tolist(),
            top2=sum(row['ranks'][arm]<=2 for row in rows),
            mrr=float(np.mean([1/row['ranks'][arm] for row in rows])),
            family_macro_top1=float(np.mean([np.mean([hit(row) for row in group])
                                             for group in families.values()])),
            lora_only_correct=gained,baseline_only_correct=lost)
    return scores

def draw_extended(out):
    ranks=json.loads((out/'公共字段全量排序.json').read_bytes())['rows']
    catalogue=json.loads((out/'商城目录规格问答配对.json').read_bytes())['rows']
    packaging=json.loads((out/'包装语义全开发集.json').read_bytes())['rows']
    if len(catalogue)!=len({r['case']['line'] for r in catalogue}) or len(catalogue)!=len({r['case']['category'] for r in catalogue}):
        raise ValueError('Expected one different SKU per eligible category')
    if any(r['ranks'][a]!=r['orders'][a].index(r['gold'])+1 for r in ranks for a in ARMS):
        raise ValueError('Gold field rank disagrees with its recorded order')
    if any(r[a]['exact']!=(r[a]['pred']==r['expected']) for r in packaging for a in ('released','syntax')):
        raise ValueError('Package exact match disagrees with the annotated target')
    summary=dict(field_ranking=ranking_summary(ranks),
        catalogue={arm:{k:sum(r[arm]['verdict']==k for r in catalogue)
                        for k in ('correct','clarified','no_answer','wrong')} for arm in ('base','tuned')},
        packaging={split:{arm:sum(r[arm]['exact'] for r in packaging if r['split']==split)
                          for arm in ('syntax','released')} for split in ('short_dev','long_dev')})
    (out/'扩展评测汇总.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    font_manager.fontManager.addfont(FONT)
    with plt.rc_context({'font.family':font_manager.FontProperties(fname=FONT).get_name(),'pdf.fonttype':42,'text.color':INK}):
        fig=plt.figure(figsize=(7.8,3.95))
        heading(fig,.026,.969,'a',f'四路字段排序　{len(ranks)} 题')
        heading(fig,.535,.969,'b',f'跨类目规格问答　{len(catalogue)} 个商品')
        heading(fig,.026,.462,'c',f'包装语义消融　{len(packaging):,} 条')
        fig.text(.270,.462,'严格匹配数（规则 → 联合解析）',va='center',fontsize=6.1,color=BLUE)
        fig.add_artist(Rectangle((.02,.512),.965,.002,transform=fig.transFigure,fc=GRID,lw=0))
        rank_panel(fig,ranks)
        catalogue_panel(fig,catalogue)
        package_panel(fig,packaging)
        for suffix in ('png','pdf'):
            fig.savefig(out/f'07-扩展样本同题比较.{suffix}',dpi=400,facecolor='white')
        plt.close(fig)
if __name__=='__main__':
    draw_extended(HERE)
