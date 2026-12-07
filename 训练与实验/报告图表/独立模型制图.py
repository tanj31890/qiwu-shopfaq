"""绘制单页正文组合图，字段排序与端到端回答分别取自各自的配对试验。"""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Circle, Rectangle, Wedge
from matplotlib.offsetbox import AnnotationBbox, DrawingArea
from 问答配对制图 import expanded_records
import numpy as np

HERE = Path(__file__).resolve().parent
INK, MUTED, GRID = "#263C4B", "#526977", "#D5DFE4"
OUTCOMES = ["correct", "explicit_abstain", "implicit_abstain", "wrong_answer"]
LABELS = ["正确回答", "明确拒答", "未答", "错答"]
FILLS = ["#416BA5", "#B2C7E5", "#D4C2D9", "#EBA4B7"]
ARMS = ["bm25", "bge_small", "frozen_reranker", "released"]
MODELS = ["BM25", "BGE 双编码", "BGE 交叉编码", "课程 LoRA"]
RANK_COLORS = ("#416BA5", "#C2ADD0", "#E596AF")
GROUPS = ["regression_direct", "regression_followup", "new_families_direct", "new_families_followup"]


def configure():
    fp = font_manager.FontProperties(fname="C:/Windows/Fonts/msyh.ttc")
    font_manager.fontManager.addfont(fp.get_file())
    plt.rcParams.update({"font.family": fp.get_name(), "font.size": 7.5,
                         "text.color": INK, "axes.unicode_minus": False, "pdf.fonttype": 42})


def heading(fig, x, y, letter, name):
    italic = font_manager.FontProperties(fname="C:/Windows/Fonts/georgiai.ttf")
    heading_font = font_manager.FontProperties(fname="C:/Windows/Fonts/Dengb.ttf")
    fig.text(x, y, letter, size=10.4, va="center", fontproperties=italic, color="#6C577C")
    fig.text(x + .027, y, name, size=8.45, va="center", fontproperties=heading_font)
    fig.add_artist(Rectangle((x,y-.041),.469,.0017,transform=fig.transFigure,fc="#DCD6E1",lw=0))


def rank_profile(fig, rows, purchases, extra):
    ax=fig.add_axes([.016,.618,.478,.282])
    ax.axis("off")
    ax.set(xlim=(-12.0,64),ylim=(4.12,-1.54))
    # A column always follows the same question across methods. Wider gaps mark a
    # change in product family rather than another example.
    groups=[sorted([r for r in rows if r["group"]==g],key=lambda r:r["family"]) for g in GROUPS]
    assert [len(subset) for subset in groups]==[12,12,6,6]
    assert all([r["family"] for r in groups[i]]==[r["family"] for r in groups[i+1]] for i in (0,2))
    rank_colors=RANK_COLORS
    positions=[]
    left=0
    for g,subset in enumerate(groups):
        positions.append(left)
        for i,row in enumerate(subset):
            for j,arm in enumerate(ARMS):
                rank=row["ranks"][arm]
                ax.add_patch(Rectangle((left+i,j+.035),.97,.90,fc=rank_colors[rank-1],ec="white",lw=.15))
        ax.text(left+(len(subset)-.1)/2,-.16,["直接问","追问"][g%2],ha="center",va="bottom",size=6.7)
        left+=len(subset)+(.90 if g==1 else .35)
    for g,n,title in [(0,12,"已有家族"),(2,6,"新家族")]:
        lo,hi=positions[g],positions[g+1]+n
        ax.plot([lo,hi],[-.77,-.77],c=GRID,lw=.75)
        ax.text((lo+hi)/2,-.88,f"{title}　各{n}题",ha="center",va="bottom",size=6.6)
    benchmarks=((40.0,'三选一',rows),(46.7,'成交',purchases),
                (53.4,'目标',extra['panels']['advantage']['rows']),
                (60.1,'未见',extra['panels']['unseen']['rows']))
    for x,title,cases in benchmarks:
        ax.text(x,-.16,title,ha='center',va='bottom',size=6.3)
        ax.text(x,-.97,str(len(cases))+'题',ha='center',size=6.0,color=MUTED)
    for j,(arm,name) in enumerate(zip(ARMS,MODELS)):
        ax.text(-.55,j+.49,name,ha="right",va="center",size=6.6)
        for x,_,cohort in benchmarks:
            fill='#5C7FB8'
            hits=sum(r['ranks'][arm]==1 for r in cohort)
            glyph=DrawingArea(13,13)
            for lo,hi,color in [(0,360,'#EEF1F8'),(90-360*hits/len(cohort),90,fill)]:
                glyph.add_artist(Wedge((6.5,6.5),6.3,lo,hi,width=1.65,fc=color,ec='none'))
            ax.add_artist(AnnotationBbox(glyph,(x,j+.49),frameon=False,pad=0))
            ax.text(x,j+.49,str(hits),ha='center',va='center',size=6.7,zorder=6,
                    fontproperties=font_manager.FontProperties(fname="C:/Windows/Fonts/cambriab.ttf"))
    for k, (fill, label) in enumerate(zip(rank_colors, ["第一名", "第二名", "第三名"])):
        x = .306 + k*.057
        fig.add_artist(Rectangle((x,.941),.009,.018,transform=fig.transFigure,fc=fill,lw=0))
        fig.text(x+.013,.950,label,ha="left",va="center",fontsize=6.0)


def extra_rank_cases(fig, packet):
    """Each aligned two-half tile shows the rank before and after tuning."""
    fills=RANK_COLORS
    for x,w,key,title in ((.027,.269,'advantage','目标明确'),(.314,.175,'unseen','未见商品')):
        rows=packet['panels'][key]['rows']
        ranks=[tuple(r['ranks'][arm] for arm in ('frozen_reranker','released')) for r in rows]
        before=sum(a==1 for a,b in ranks)
        after=sum(b==1 for a,b in ranks)
        up = sum(b < a for a, b in ranks)
        down = sum(b > a for a, b in ranks)
        fig.text(x,.568,f'{title}  {before}→{after}/{len(ranks)}　升{up} 降{down}',fontsize=6.0,color=INK)
        for j,pair in enumerate(ranks):
            for rank,y in zip(pair,(.543,.523)):
                fig.add_artist(Rectangle((x+j*w/len(ranks),y),w/len(ranks),.020,
                               transform=fig.transFigure,fc=fills[rank-1],ec='white',lw=.25))


def overlap_distance(a, b, shared):
    """Solve the distance between circles whose areas and intersection are counts."""
    r, t = math.sqrt(a/math.pi), math.sqrt(b/math.pi)
    low, high = abs(r-t), r+t
    if shared == min(a,b):
        return low
    if shared == 0:
        return high
    for _ in range(52):
        d=(low+high)/2
        ca=np.clip((d*d+r*r-t*t)/(2*d*r),-1,1)
        cb=np.clip((d*d+t*t-r*r)/(2*d*t),-1,1)
        area=r*r*math.acos(ca)+t*t*math.acos(cb)-.5*math.sqrt(
            max(0,(-d+r+t)*(d+r-t)*(d-r+t)*(d+r+t)))
        if area>shared:
            low=d
        else:
            high=d
    return (low+high)/2


def rank_transitions(fig, rows):
    # An observation is one gold/distractor pair. Both models see that same pair.
    ax=fig.add_axes([.512,.518,.480,.367])
    ax.set_aspect('equal')
    ax.set(xlim=(-.92,7.58),ylim=(-.24,3.08))
    ax.axis('off')
    names=('BM25','BGE 双编码','冻结 BGE 交叉编码')
    for col,(arm,name) in enumerate(zip(ARMS[:3],names)):
        x=.92+2.55*col
        ax.text(x,2.76,name,ha='center',va='center',fontsize=7.0,weight='bold')
        for idx,suffix in enumerate(('direct','followup')):
            y=2.11-1.37*idx
            records=[r for r in rows if r['group'].endswith(suffix)]
            pairs=[(r['scores'][arm][r['gold']]>r['scores'][arm][other],
                    r['scores']['released'][r['gold']]>r['scores']['released'][other])
                   for r in records for other in r['candidates'] if other!=r['gold']]
            assert len(pairs)==36
            both=pairs.count((True,True))
            old=pairs.count((True,False))
            new=pairs.count((False,True))
            neither=pairs.count((False,False))
            size=.168
            r=size*math.sqrt((both+old)/math.pi)
            t=size*math.sqrt((both+new)/math.pi)
            distance=size*overlap_distance(both+old,both+new,both)
            x0=x-(distance+t-r)/2
            x1=x0+distance
            left=Circle((x0,y),r,fc='#E3AEBE',ec='none')
            right=Circle((x1,y),t,fc='#B3C4E0',ec='none')
            ax.add_patch(left);ax.add_patch(right)
            lens=Circle((x1,y),t,fc='#D4C2D2',ec='none')
            ax.add_patch(lens);lens.set_clip_path(left)
            for center,radius,color in ((x0,r,'#876C7D'),(x1,t,'#3A5A96')):
                ax.add_patch(Circle((center,y),radius,fc='none',ec=color,lw=.53))
            for value,anchor,position,align in (
                (old,(x0-r,y),(x-.76,y),'right'),
                (new,(x1+t,y),(x+.76,y),'left')):
                ax.annotate(str(value),anchor,position,ha=align,va='center',fontsize=6.8,
                            arrowprops=dict(arrowstyle='-',lw=.45,color=MUTED,shrinkA=1,shrinkB=.4))
            lens_mid=(max(x0-r,x1-t)+min(x0+r,x1+t))/2
            ax.text(lens_mid,y,str(both),ha='center',va='center',fontsize=7.5,weight='bold')
            ax.text(x,y-.59,f'均未领先 {neither}',ha='center',va='top',fontsize=5.55,color=MUTED)
            if col==0:
                ax.text(-.86,y,'直接问' if idx==0 else '追问',ha='left',va='center',fontsize=6.3)
    fig.text(.526,.887,'每图 18 题 × 2 个干扰项',fontsize=5.95,color=MUTED)
    fig.text(.983,.887,'左：仅基线　交集：均领先　右：仅 LoRA',fontsize=5.95,ha='right',color=MUTED)


def outcome_transitions(fig, data):
    counts=np.zeros((4,4),int)
    for split in ("impact","transfer","coverage","validation"):
        for row in data[split]:
            counts[OUTCOMES.index(row["base"]["verdict"]),OUTCOMES.index(row["tuned"]["verdict"])]+=1
    assert counts.sum()==176
    from matplotlib.patches import Ellipse, FancyArrowPatch
    ax=fig.add_axes([.016,.031,.476,.365])
    ax.set(xlim=(0,10),ylim=(0,4)); ax.axis("off")
    left,right=counts.sum(axis=1),counts.sum(axis=0)
    # Place one outcome inside the triangle of the other three. Every nonzero
    # transition then has its own route, including the two opposing directions.
    positions=[(8.30,1.97),(1.46,.67),(4.18,1.96),(1.46,3.32)]
    ellipse_width=1.90
    ellipse_height=.98
    nodes=[]
    for j,((x,y),label) in enumerate(zip(positions,LABELS)):
        node=Ellipse((x,y),ellipse_width,ellipse_height,facecolor=FILLS[j],
                     edgecolor="white",lw=.9,zorder=3)
        ax.add_patch(node)
        nodes.append(node)
        ink="white" if j==0 else INK
        ax.text(x,y+.13,label,ha="center",va="center",size=7.3,color=ink,weight="bold",zorder=4)
        ax.text(x,y-.17,f"{left[j]} → {right[j]}　同 {counts[j,j]}",
                ha="center",va="center",size=5.6,color=ink,zorder=4)
    from matplotlib.path import Path as MplPath
    routes={
        (1,0):((2.43,.75),(5.2,.78),(7.47,1.70)),
        (0,1):((7.56,1.64),(5.46,-.10),(2.39,.45)),
        (2,0):((5.15,1.96),(6.20,1.96),(7.31,1.96)),
        (3,0):((2.40,3.42),(5.61,3.65),(7.65,2.36)),
        (3,1):((1.46,2.81),(1.46,2),(1.46,1.18)),
        (3,2):((2.17,2.98),(2.86,2.63),(3.46,2.30)),
        (2,1):((3.45,1.62),(2.82,1.32),(2.19,1.01))}
    assert set(routes)=={(i,j) for i,j in np.ndindex(counts.shape) if i!=j and counts[i,j]}
    for (i,j),points in routes.items():
        count=counts[i,j]
        color="#3A5A96" if j==0 else ("#EFA5B4" if i==0 else "#8291A3")
        width=.65+.25*math.sqrt(count)
        path=MplPath(points,[MplPath.MOVETO,MplPath.CURVE3,MplPath.CURVE3])
        arrow=FancyArrowPatch(path=path,arrowstyle="-|>",mutation_scale=5+width,
                              color=color,lw=width,zorder=1)
        ax.add_patch(arrow)
        tx,ty=np.average(points,axis=0,weights=[1,2,1])
        ax.text(tx,ty,str(count),ha="center",va="center",fontsize=7.05,
                color="#1F3B73" if j==0 else INK,weight="bold",
                bbox=dict(fc="white",ec="none",pad=.28),zorder=2)
    ax.text(8.32,.93,f"新增答对 {sum(counts[1:, 0])} 题",ha="center",va="center",
            size=7.35,color="#1F3B73",weight="bold")
    ax.text(8.32,.50,f"净增 {right[0]-left[0]} 题",ha="center",va="center",size=6.6,color="#3A5A96")


def answerability(fig, data):
    # Both halves read from left to right. Each has its own question denominator.
    ax=fig.add_axes([.519,.050,.477,.350])
    ax.set(aspect="equal",xlim=(-1.95,5.28),ylim=(-1.39,1.45))
    ax.axis("off")
    groups=[(('impact','transfer'),'原单与迁移'),(('coverage','validation'),'覆盖与验证'),
            (('generalization','new'),'留出与新问法')]
    n_plotted=sum(r['case']['group'] in ('paraphrase','unsupported')
                  for splits,_ in groups for k in splits for r in data[k])
    assert n_plotted==226
    for j,(splits,name) in enumerate(groups):
        rows=[r for k in splits for r in data[k]]
        center=j*2.12
        ax.text(center,1.23,name,ha="center",va="center",size=8.0,weight="bold")
        for upper,group,focus in [(True,"paraphrase","correct"),(False,"unsupported","explicit_abstain")]:
            subset=[r for r in rows if r["case"]["group"]==group]
            total=len(subset)
            counts=[sum(r["tuned"]["verdict"]==v for r in subset) for v in OUTCOMES]
            assert sum(counts)==total and total>0
            angle=180.
            cy=.023 if upper else -.023
            for count,fill in zip(counts,FILLS):
                if not count:
                    continue
                end=angle+(-1 if upper else 1)*180*count/total
                lo,hi=sorted((angle,end))
                ax.add_patch(Wedge((center,cy),.99,lo,hi,width=.385,
                                   facecolor=fill,edgecolor="white",lw=.65))
                mid = np.deg2rad((lo + hi) / 2)
                ax.text(center+.795*np.cos(mid),cy+.795*np.sin(mid),str(count),
                        ha="center",va="center",size=6.3,color="white" if fill == FILLS[0] else INK)
                angle=end
            ax.text(center,.25 if upper else -.25,f"{counts[OUTCOMES.index(focus)]}/{total}",
                    va="center",ha="center",size=8.1,weight="semibold")
        ax.plot([center-.97,center+.97],[0,0],c=GRID,lw=.45)
    ax.text(-1.22,.73,"有据题\n答对",ha="right",va="center",size=6.9,color="#425D80")
    ax.text(-1.22,-.64,"缺项题\n明确拒答",ha="right",va="center",size=6.9,color="#3F7289")
    for y, k in [(0.34, 0), (0.14, 1), (-.06, 2), (-.26,3)]:
        ax.add_patch(Rectangle((-1.94,y-.055),.12,.11,fc=FILLS[k],lw=0))
        ax.text(-1.76,y,LABELS[k],ha="left",va="center",size=5.6)


def draw_benchmark(out:Path):
    configure()
    packet=json.loads((out/"同题排序结果.json").read_bytes())
    data=expanded_records(out)
    paired_meta=json.loads((out/"端到端同题结果.json").read_bytes())
    assert packet["adapter_sha256"]==paired_meta["adapter_sha256"]
    rows=packet["rows"]
    assert len(rows)==len({r["id"] for r in rows})==36
    assert all(len(r["candidates"])==3 for r in rows)
    fig=plt.figure(figsize=(7.80,3.48))
    fig.add_artist(Rectangle((.504,.030),.0009,.946,transform=fig.transFigure,fc=GRID,lw=0))
    fig.add_artist(Rectangle((.011,.508),.978,.0015,transform=fig.transFigure,fc=GRID,lw=0))
    heading(fig,.011,.950,"a","字段排序　同题首位命中")
    heading(fig,.519,.950,"b","正确字段能否胜过同题干扰项")
    heading(fig,.011,.458,"c","商城接口　基座 → LoRA　176 题")
    heading(fig,.519,.458,"d","有据作答与缺项处理　226 题")
    purchases=json.loads((out/'成交规格排序补测.json').read_bytes())
    assert purchases['checkpoints_sha256']['released_adapter']==packet['adapter_sha256']
    assert len(purchases['rows'])==36
    extra=json.loads((out/'优势与未见四路排序补测.json').read_bytes())
    assert extra['adapter_sha256']==packet['adapter_sha256']
    rank_profile(fig,rows,purchases["rows"],extra)
    extra_rank_cases(fig,extra)
    rank_transitions(fig,rows)
    outcome_transitions(fig,data)
    answerability(fig,data)
    for ext in ("pdf","png"):
        fig.savefig(out/f"06-独立模型同题排序.{ext}",dpi=400,facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    draw_benchmark(HERE)
