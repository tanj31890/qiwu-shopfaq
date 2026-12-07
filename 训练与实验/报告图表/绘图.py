from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Wedge
from PIL import Image
from 方法图 import draw_method
import sys

O=Path(__file__).resolve().parent
from runpy import run_path
run_path(str(O.parents[1] / "prepare_layout.py"))["prepare"]()
R=O.parents[1]/'训练与实验'
D=json.loads((R/'验收证据/模型/purchased-model-results.json').read_text('utf8'))
font_manager.fontManager.addfont('C:/Windows/Fonts/msyh.ttc')
plt.rcParams.update({'font.family':font_manager.FontProperties(fname='C:/Windows/Fonts/msyh.ttc').get_name(),
                     'font.size':7.4,'pdf.fonttype':42,'axes.unicode_minus':False,
                     'axes.edgecolor':'#9CADBF','axes.linewidth':.55,'xtick.major.width':.55,
                     'ytick.major.width':.55,'xtick.major.size':2.2,'ytick.major.size':2.2,
                     'text.color':'#253850','xtick.color':'#344B62','ytick.color':'#344B62'})
verdicts=['correct','explicit_abstain','implicit_abstain','wrong_answer']
vnames=['正确','明确拒答','未答','错答']
vcolors=['#5C7FB8','#B3C4E0','#D4C2D2','#EFA5B4']
grid='#DBE3EC'
def tidy(ax):
 ax.spines[['right','top']].set_visible(False);ax.set_axisbelow(True);ax.grid(axis='y',color=grid,lw=.5)
def save(fig,name):
 for ext in ('pdf','png'):fig.savefig(O/(name+'.'+ext),dpi=400,facecolor='white')
 plt.close(fig)
def label(ax,x,y,s,**kw):
 ax.text(x,y,s,ha='center',va='center',**kw)

if not {'--data-only', '--figure-3'}.intersection(sys.argv):
 draw_method(O,R,D)
from matplotlib.patches import Rectangle
from 问答配对制图 import draw_ablation, field_audit_records, paired_records, selected_item_retest
if '--figure-3' not in sys.argv:
 draw_ablation(O)
paired = paired_records(O)

# Both fans preserve catalogue order, question slots and outcome colours.
fig=plt.figure(figsize=(7.12,4.30))
upper,lower=fig.subfigures(2,1,height_ratios=(2.22,2.08))
extra=json.loads((O/'新增商品问答结果.json').read_bytes())['rows']
original=paired['generalization']
categories=list(dict.fromkeys(r['case']['category'] for r in original))
assert len(categories)==10

def achieved(record,arm):
 verdict=record[arm]['verdict']
 expected='explicit_abstain' if record['case']['group']=='unsupported' else 'correct'
 return verdict==expected

numeric=font_manager.FontProperties(fname='C:/Windows/Fonts/cambriab.ttf')
heading_font=font_manager.FontProperties(fname='C:/Windows/Fonts/Dengb.ttf')
short_names={'香薰蜡烛':'香薰','书写文具':'文具','猫用餐具':'猫餐具','移动电源':'充电宝',
             '随行杯壶':'杯壶','电脑外设':'外设','双肩背包':'背包'}
catalogue=[]
for cat in categories:
 slots=[]
 for subset in [original,extra]:
  items=[r for r in subset if r['case']['category']==cat]
  available=sorted([r for r in items if r['case']['group']=='paraphrase'],key=lambda r:r['case']['id'])
  missing=[r for r in items if r['case']['group']=='unsupported']
  assert 1<=len(available)<=2 and len(missing)==1
  slots.extend(available+[None]*(2-len(available))+missing)
 catalogue.append((short_names.get(cat,cat),slots))

for idx,(arm,name) in enumerate([('base','原始交叉编码器'),('tuned','课程 LoRA')]):
 left=.003+idx*.246
 ax=upper.add_axes([left,.008,.246,.79])
 ax.set_aspect('equal'); ax.axis('off')
 ax.set(xlim=(-1.83,1.83),ylim=(-.21,1.73))
 upper.text(left+.123,.643,name,ha='center',va='center',fontproperties=heading_font,fontsize=7.0)
 for i,(cat,slots) in enumerate(catalogue):
  hi=180-i*18;lo=hi-17.7;mid=np.deg2rad((hi+lo)/2)
  for j,r in enumerate(slots):
   radius=.55+j*.124+(.047 if j>=3 else 0)
   color=vcolors[verdicts.index(r[arm]['verdict'])] if r else 'white'
   ax.add_patch(Wedge((0,0),radius,lo,hi,width=.124,fc=color,
                      ec='white' if r else '#8596A5',lw=.61))
  records=[r for r in slots if r is not None]
  count=sum(achieved(r,arm) for r in records)
  ang=np.rad2deg(mid)-90
  label(ax,1.48*np.cos(mid),1.48*np.sin(mid),f'{cat}\n{count}/{len(records)}',
        fontsize=6.25,rotation=ang,linespacing=1.12)
 n=sum(achieved(r,arm) for r in original+extra)
 label(ax,0,.07,f'{n}/{len(original)+len(extra)}',fontsize=10,fontproperties=numeric)
 label(ax,0,-.14,'达标题数',fontsize=6.4)

result_handles=[Rectangle((0,0),1,1,fc=c,label=t) for c,t in zip(vcolors,vnames)]
result_handles.append(Rectangle((0,0),1,1,fc='white',ec='#A7ADB5',lw=.45,label='无题'))
upper.text(.019,.948,'十类留出商品与新问法',fontproperties=heading_font,fontsize=8.2)
upper.legend(handles=result_handles,loc='upper left',bbox_to_anchor=(.019,.861),ncol=5,
           frameon=False,borderaxespad=0,handlelength=.64,handletextpad=.25,columnspacing=.9,fontsize=6.1)
upper.text(.019,.744,'内圈为留出题，外圈为新问法',ha='left',fontsize=6.1,color='#526775')
upper.text(.493,.365,'达标为答对或\n明确拒答缺项',ha='left',va='top',
           linespacing=1.37,fontsize=5.9,color='#526775')
# Keep the original CPU scheduling conditions separate. Each published ms field
# preserves the corresponding raw HTTP request duration.
timing_batches = [
 ('端到端同题结果.json', ('coverage', 'validation'), '覆盖与验证'),
 ('新增问答配对.json', ('impact', 'transfer'), '原订单与迁移订单'),
]
edges = [0, .1, 1, 5, 10, 20, np.inf]
bin_labels = ['<0.1', '0.1–1', '1–5', '5–10', '10–20', '≥20']
matrices = []
for filename, panels, title in timing_batches:
 records = json.loads((O/filename).read_bytes())['panels']
 assert all(records[k]['transport'] == 'loopback_http' for k in panels)
 rows = [row for key in panels for row in records[key]['rows']]
 values = np.array([[row[arm]['ms']/1000 for arm in ('base', 'tuned')] for row in rows])
 assert np.all(np.isfinite(values) & (values > 0))
 counts, _, _ = np.histogram2d(values[:, 0], values[:, 1], bins=(edges, edges))
 assert counts.sum() == len(rows)
 matrices.append((title, len(rows), counts.astype(int), np.median(values, axis=0)))

total_pairs = sum(n for _, n, _, _ in matrices)
assert total_pairs == 176
max_count = max(counts.max() for _, _, counts, _ in matrices)
upper.text(.564, .948, '商城 HTTP 同题耗时', fontproperties=heading_font, fontsize=8.2)
upper.text(.988, .948, f'{total_pairs} 对', ha='right', fontsize=6.5)
upper.text(.739, .948, '横轴基座，纵轴 LoRA（秒）', fontsize=6.1)
upper.add_artist(Rectangle((.538, .569), .009, .022, fc='#E2E7ED',ec='#7C8E9C',
                         lw=.5, transform=upper.transSubfigure))
upper.text(.550, .569, '同档', fontsize=6.1)

for idx, (title, n, counts, medians) in enumerate(matrices):
 x_start = [.628, .827][idx]
 ax = upper.add_axes([x_start, .288, .151, .575], sharex=first_ax if idx else None,
                   sharey=first_ax if idx else None)
 if idx == 0:
  first_ax = ax
 ax.patch.set_facecolor('#FAFBFC')
 ax.set_title(f'{title}　{n} 对', fontsize=6.2, pad=3, fontproperties=heading_font)
 ax.set(xlim=(0, 6), ylim=(0, 6), aspect='equal')
 ax.spines[['top', 'right', 'bottom', 'left']].set_visible(False)
 ax.set_xticks(np.arange(6)+.5, [label if j%2==0 else '\n'+label for j,label in enumerate(bin_labels)])
 ax.set_yticks(np.arange(6)+.5, bin_labels)
 ax.tick_params(length=0, labelsize=5.2, pad=1.2, labelleft=idx == 0)
 for x, y in np.ndindex(counts.shape):
  count = counts[x, y]
  if count == 0 and x != y:
   continue
  color = '#E2E7ED'
  if count:
   strength = np.sqrt(count / max_count)
   light=np.array([179,196,224])/255; dark=np.array([31,59,115])/255
   color=light+(dark-light)*strength
  ax.add_patch(Rectangle((x+.038, y+.038), .924, .924, fc=color,
                         ec='#7C8E9C' if x==y else 'none',lw=.5 if x==y else 0))
  if count:
   label(ax, x+.5, y+.5, str(count), fontsize=5.7, weight='bold',
         color='white' if count >= max_count*.40 else '#253850')
 upper.text(x_start+.0755,.214,f'中位数 {medians[0]:.2f} → {medians[1]:.2f} 秒',
            ha='center',fontsize=6.15,color='#253850')
# The audit holds the product categories fixed and asks for each named field.
audit=field_audit_records(O)
short=selected_item_retest(O,audit)
lower.add_artist(Rectangle((.017,.987),.966,.005,fc='#DCE3ED',ec='none',
                           transform=lower.transSubfigure))
lower.text(.02,.908,'具名全字段核查',fontproperties=heading_font,fontsize=7.6)
lower.text(.98,.908,'10 类商品　同一批 54 个字段　每字段两种问法',ha='right',fontsize=6.6)
for idx,(arm,name) in enumerate([('base','原始交叉编码器'),('tuned','课程 LoRA')]):
 left=.008+idx*.304
 ax=lower.add_axes([left,.028,.308,.795])
 ax.set_aspect('equal'); ax.axis('off')
 ax.set(xlim=(-1.83,1.83),ylim=(-.24,1.72))
 lower.text(left+.154,.80,name,ha='center',fontproperties=heading_font,fontsize=6.7)
 for i,cat in enumerate(categories):
  rows=[r for r in audit if r['case']['category']==cat]
  assert rows
  hi=180-i*18;lo=hi-17.7;mid=np.deg2rad((hi+lo)/2)
  same=[r for r in short if r['case']['category']==cat]
  for j,(full,ref) in enumerate(zip(rows,same,strict=True)):
   mid_deg=(lo+hi)/2
   for low,high,r in ((mid_deg,hi,full),(lo,mid_deg,ref)):
    color=vcolors[verdicts.index(r[arm]['verdict'])]
    ax.add_patch(Wedge((0,0),.46+j*.13,low,high,width=.13,fc=color,ec='white',lw=.35))
  count=sum(achieved(r,arm) for r in rows)
  changed=sum(achieved(r,arm) for r in same)
  name=short_names.get(cat,cat)
  label(ax,1.56*np.cos(mid),1.56*np.sin(mid),f'{name} {len(rows)}',
        fontsize=5.95,rotation=np.rad2deg(mid)-90)
  label(ax,1.41*np.cos(mid),1.41*np.sin(mid),f'{count}→{changed}',
        fontsize=6.15,rotation=np.rad2deg(mid)-90,fontproperties=numeric)
 n=sum(achieved(r,arm) for r in audit)
 label(ax,0,.10,f'{n} → {sum(achieved(r,arm) for r in short)}',fontproperties=numeric,fontsize=9.1)

lower.text(.638,.71,'每格顺时针：全称 →「这件商品」',fontsize=6.4,color='#435A76')
lower.text(.638,.551,'回答结果',fontproperties=heading_font,fontsize=6.7)
for i,name in enumerate(('全称','指代')):
 lower.text(.824+.11*i,.551,name,ha='center',fontsize=6.3)
for i,(verdict,name,color) in enumerate(zip(verdicts,vnames,vcolors)):
 y=.463-.083*i
 lower.add_artist(Rectangle((.638,y-.013),.012,.039,fc=color,ec='none',transform=lower.transSubfigure))
 lower.text(.656,y,name,va='center',fontsize=6.15)
 for col,records in enumerate((audit,short)):
  counts=[sum(r[arm]['verdict']==verdict for r in records) for arm in ('base','tuned')]
  lower.text(.824+.11*col,y,f'{counts[0]} → {counts[1]}',ha='center',va='center',fontproperties=numeric,fontsize=6.65)
lower.text(.932,.651,'基座 → LoRA',ha='center',fontsize=6.25,color='#435A76')
save(fig,'03-商品泛化与回答耗时')
if '--figure-3' in sys.argv:
 sys.exit(0)

from 语料组合图 import draw_corpus
draw_corpus(O)

from 意图分布图 import draw_intent
draw_intent(O, R.parent / '商城系统/models/bge-small-zh-dialogue/intent.json')

from 独立模型制图 import draw_benchmark
draw_benchmark(O)
from 扩展评测制图 import draw_extended
draw_extended(O)
if '--compact' in sys.argv:
 from 收紧图版 import compact_plates
 compact_plates(O)
names=['01-问答模型结构','02-分题型消融','03-商品泛化与回答耗时','04-排序语料结构','05-当前模型意图分布','05-非训练问法复测','06-独立模型同题排序','07-扩展样本同题比较']
# Each column stacks at native aspect ratio; avoid padding every plate to its neighbour.
from PIL import ImageDraw, ImageFont
tiles=[];tile=1300;gap=14
legend_font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',20)
for name in names:
 with Image.open(O/(name+'.png')) as src:
  im=src.convert('RGB');im=im.resize((tile,round(im.height*tile/im.width)),Image.Resampling.LANCZOS)
 index,title=name.split('-',1)
 label='图 5 补充' if title=='非训练问法复测' else '图 '+str(int(index))
 card=Image.new('RGB',(tile,im.height+38),'white')
 band=ImageDraw.Draw(card)
 band.rectangle((0,0,tile,33),fill='#EEF2F9')
 band.text((12,2),label+'　'+title,font=legend_font,fill='#253B60')
 card.paste(im,(0,38))
 tiles.append(card)
# Preserve reading order down each column while keeping their heights balanced.
heights=[tile.height+gap for tile in tiles]
split=min(range(1,len(tiles)),key=lambda k:abs(sum(heights[:k])-sum(heights[k:])))
columns=[tiles[:split],tiles[split:]]
aspects=[sum(im.height/im.width for im in col) for col in columns]
left_width=round((2*tile*aspects[1]+gap*(len(columns[1])-len(columns[0])))/sum(aspects))
widths=[left_width,2*tile-left_width]
columns=[[im.resize((w,round(w*im.height/im.width)),Image.Resampling.LANCZOS)
          for im in col] for w,col in zip(widths,columns)]
heights=[sum(im.height+gap for im in col) for col in columns]
canvas=Image.new('RGB',(2*tile+3*gap,max(heights)+gap),'#F7F8F8')
for j,col in enumerate(columns):
 y=gap
 for im in col:
  canvas.paste(im,(gap+j*(left_width+gap),y));y+=im.height+gap
canvas.save(O/'图版总览.jpg',quality=95)
