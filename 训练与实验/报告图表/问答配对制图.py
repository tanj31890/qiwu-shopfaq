"""已购商品同题回答比较；面积显示基座和 LoRA 对同一问题的配对结果。"""
import json
from collections import Counter
from math import sqrt
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
INK = "#293C4D"
COLORS = dict(correct="#5C7FB8", explicit_abstain="#B3C4E0",
              implicit_abstain="#D4C2D2", wrong_answer="#EFA5B4")
NAMES = ["正确", "拒答或澄清", "未答", "错答"]
PANELS = [("coverage","覆盖"), ("validation","验证"), ("generalization","商品扩展")]


def paired_records(output):
    fresh=json.loads((output/"端到端同题结果.json").read_bytes())
    if not fresh["complete"]:
        raise ValueError("三个补测面板尚未全部完成")
    records={key:fresh["panels"][key]["rows"] for key,_ in PANELS}
    assert [len(records[k]) for k,_ in PANELS]==[64,48,30]
    questions=[r["case"]["question"] for rows in records.values() for r in rows]
    assert len(questions)==len(set(questions))==142
    return records


def expanded_records(output):
    records=paired_records(output)
    extra=json.loads((output/"新增问答配对.json").read_bytes())
    new=json.loads((output/"新增商品问答结果.json").read_bytes())
    reference=json.loads((output/"端到端同题结果.json").read_bytes())
    assert all(r["complete"] for r in (extra,new,reference))
    assert len({r["adapter_sha256"] for r in (extra,new,reference)})==1
    for key in ("impact","transfer"):
        records[key]=extra["panels"][key]["rows"]
    records["new"]=new["rows"]
    questions=[r["case"]["question"].strip() for rows in records.values() for r in rows]
    assert len(questions)==len(set(questions)) and len(questions)==232
    return records


def field_audit_records(output):
    audit=json.loads((output/"全字段核查结果.json").read_bytes())
    rows=audit["rows"]
    assert audit["complete"] and audit["transport"]=="purchased_product_reply_component"
    assert len(rows)==len({r["case"]["question"] for r in rows})==54
    assert all(r["case"]["group"]=="paraphrase" for r in rows)
    return rows


def selected_item_retest(output, audit):
    packet=json.loads((output/'选中商品全字段复测.json').read_bytes())
    primary=json.loads((output/'全字段核查结果.json').read_bytes())
    assert packet['complete'] and len(packet['rows'])==len(audit)
    for key in ('adapter_sha256','purchased_snapshot_sha256','source_sha256','base_sha256'):
        assert packet[key]==primary[key]
    for long,short in zip(audit,packet['rows'],strict=True):
        original,case=long['case'],short['case']
        assert all(original[key]==case[key] for key in ('line','id','field','need'))
        assert case['question']==original['question'].replace(original['product'],'这件商品')
    return packet['rows']


def draw_pairs(output, records, audit):
    short=selected_item_retest(output,audit)
    font_manager.fontManager.addfont("C:/Windows/Fonts/Deng.ttf")
    font=font_manager.FontProperties(fname="C:/Windows/Fonts/Deng.ttf")
    headline=font_manager.FontProperties(fname="C:/Windows/Fonts/Dengb.ttf")
    numbers=font_manager.FontProperties(fname="C:/Windows/Fonts/cambriab.ttf")
    with plt.rc_context({"font.family":font.get_name(),"text.color":INK,"pdf.fonttype":42}):
        fig=plt.figure(figsize=(7.12,3.8))
        ax=fig.add_axes([.025,.024,.95,.953]); ax.axis("off")
        ax.set(xlim=(-1.10,5.50),ylim=(-.06,4.74))

        def caption(x,y,value,*,size=7.6,face=font,align="center",color=INK):
            ax.text(x,y,value,ha=align,va="center",fontsize=size,fontproperties=face,color=color)

        def band(x,y,width,value):
            ax.add_patch(Rectangle((x,y-.12),width,.24,fc="#E9EFF5",ec="none"))
            caption(x+width/2,y,value,size=8,face=headline)

        def panel(x,y,title,subset,target,*,title_offset=.81):
            caption(x+.48,y+title_offset,title,size=8.1,face=headline)
            n=len(subset)
            pairs=Counter((r["base"]["verdict"],r["tuned"]["verdict"]) for r in subset)
            baseline=sum(count for (before,_),count in pairs.items() if before==target)
            tuned=sum(count for (_,after),count in pairs.items() if after==target)
            caption(x+.48,y+.54,f"{baseline} → {tuned} / {n}",size=8.1,face=numbers)
            width,height=.87,.39
            row_count=max(1,round(sqrt(n/3)))
            quotient,extra=divmod(n,row_count)
            order=sorted(pairs,key=lambda pair:(pair[1]!=target,pair[0]!=pair[1],
                                                list(COLORS).index(pair[1]),list(COLORS).index(pair[0])))
            tiles=iter(pair for pair in order for _ in range(pairs[pair]))
            top=y+height
            for row_idx in range(row_count):
                count=quotient+int(row_idx<extra)
                w,h=width/count,height*count/n
                top-=h
                for tile_idx in range(count):
                    draw_tile(ax,x+.045+tile_idx*w,top,w,h,*next(tiles))

        band(0,4.56,3.93,"商城接口　176 题")
        for x,(key,title) in enumerate((("impact","原订单"),("transfer","迁移订单"),
                                        ("coverage","覆盖"),("validation","验证"))):
            for y,group,target in ((3.47,"paraphrase","correct"),(2.55,"unsupported","explicit_abstain")):
                label=title if group=="paraphrase" else ""
                panel(x,y,label,[r for r in records[key] if r["case"]["group"]==group],target)

        band(0,2.16,1.93,"商品回答组件　56 题")
        band(2,2.16,1.93,"同一批 54 个字段　两种问法")
        for x,(key,title) in enumerate((("generalization","留出商品"),("new","新问法"))):
            panel(x,1.07,title,[r for r in records[key] if r["case"]["group"]=="paraphrase"],"correct")
            panel(x,.15,"",[r for r in records[key] if r["case"]["group"]=="unsupported"],"explicit_abstain")
        panel(2.5,1.07,"完整商品名",audit,"correct")
        panel(2.5,.15,"指代已选商品",short,"correct",title_offset=.73)
        ax.plot([1.965,1.965],[.12,2.28],color="#C9D3DB",lw=.55)

        # Aggregate the six panels only. The audit reuses the same product fields.
        for top_y,bottom_y,group,target,title in [(3.47,1.07,"paraphrase","correct","有据答对"),
                (2.55,.15,"unsupported","explicit_abstain","缺项拒答")]:
            subset=[r for rows in records.values() for r in rows if r["case"]["group"]==group]
            base,tuned=[sum(r[arm]["verdict"]==target for r in subset) for arm in ("base","tuned")]
            total=len(subset)
            caption(-1.03,top_y+.78,f"{title}　{total} 题",size=7.8,face=headline,align="left")
            caption(-1.03,top_y+.49,f"{base/total:.1%} → {tuned/total:.1%}",face=numbers,align="left")
            caption(-1.03,top_y+.17,f"{(tuned-base)*100/total:+.1f} 个百分点",size=8,color="#244D79",align="left")
            caption(-1.03,bottom_y+.47,title,size=8.3,face=headline,align="left")
        caption(-1.03,4.56,"六组合计",size=8.0,face=headline,align="left")
        controls=[r for rows in records.values() for r in rows if r["case"]["group"]=="control"]
        add_pair_key(ax,4.05,headline,controls)
        for suffix in ("pdf","png"):
            fig.savefig(output/f"02-分题型消融.{suffix}",dpi=400,facecolor="white")
        plt.close(fig)


def draw_tile(ax,x,y,w,h,before,after):
    ax.add_patch(Rectangle((x,y),w,h,fc=COLORS[before],ec="none"))
    ax.add_patch(Rectangle((x+w/2,y),w/2,h,fc=COLORS[after],ec="none"))
    ax.plot([x+w/2,x+w/2],[y,y+h],c="white",alpha=.4,lw=.32)
    ax.add_patch(Rectangle((x,y),w,h,fc="none",ec="white",lw=.95))


def add_pair_key(ax,x,headline,controls):
    ax.add_patch(Rectangle((x,.10),1.26,4.58,fc="#F1F4F7",ec="none"))
    ax.text(x+.13,4.44,"每格一道题",fontproperties=headline,fontsize=8.3,va="center")
    ax.text(x+.355,4.10,"基座",fontsize=7.7,ha="center",va="center")
    ax.text(x+.905,4.10,"LoRA",fontsize=7.7,ha="center",va="center")
    draw_tile(ax,x+.08,3.70,1.10,.20,"implicit_abstain","correct")
    ax.text(x+.13,3.44,"逐行由左至右",fontsize=7.3,va="center")
    for idx,(color,name) in enumerate(zip(COLORS.values(),NAMES)):
        y=3.08-idx*.36
        ax.add_patch(Rectangle((x+.14,y-.081),.15,.162,fc=color,ec="none"))
        ax.text(x+.38,y,name,fontsize=7.0,va="center")
    if controls:
        ax.plot([x+.08,x+1.18],[1.66,1.66],c="#C9D3DB",lw=.6)
        ax.text(x+.13,1.39,"原订单直接读取",fontsize=7.45,va="center")
        width=1.10/len(controls)
        for i,r in enumerate(controls):
            draw_tile(ax,x+.08+i*width,.93,width,.20,r["base"]["verdict"],r["tuned"]["verdict"])
        before,after=[sum(r[arm]["verdict"]=="correct" for r in controls) for arm in ("base","tuned")]
        ax.text(x+.13,.70,f"{before} → {after} / {len(controls)}",fontsize=7.45,va="center")


def draw_ablation(output):
    draw_pairs(output,expanded_records(output),field_audit_records(output))


if __name__=="__main__":
    draw_ablation(HERE)
