"""已购商品字段问答的方法图；图内观测均来自同一订单行和已发布权重。"""
import json

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyArrowPatch, Rectangle, PathPatch, Polygon, Ellipse
from matplotlib.path import Path

INK, SLATE, HAIR = '#273443', '#485C6C', '#C5CFD7'
WISTERIA, PURPLE = '#E1CEEB', '#704E82'
MINT, TEAL = '#BEE2D4', '#326C5C'
ICE, BLUE = '#C1E2F3', '#386681'
PEACH, COPPER = '#F6D9BC', '#875333'
FONTS = {'label':'Deng.ttf', 'heading':'STZHONGS.TTF', 'quote':'simkai.ttf',
         'record':'msyh.ttc', 'latin':'constan.ttf', 'id':'consola.ttf'}


def draw_method(out, experiment, results):
    trace = json.loads((out/'P01-字段分数.json').read_text('utf8'))
    trials = trace['same_line']
    fields = trace['fields']
    case = results['runs']['tuned']['rows'][0]['case']
    assert case['id'] == trace['case'] == 'P01'
    catalogue = experiment.parent/'商城系统/work/v133-astra-compiled-source-runtime/shopfaq/data/market-purchase-demo.json'
    item = next(v['purchase'] for v in json.loads(catalogue.read_text('utf8'))['products'] if v['id'] == 'SKU201')
    report = {r['case']['id']:r['response']['product_answer'] for r in results['runs']['tuned']['rows']}
    optimum = fields.index(report['P01']['field'])
    assert optimum == np.argmax(trace['tuned'])
    fig = plt.figure(figsize=(7.12, 7.12 * 125/184), facecolor='white')
    ax = fig.add_axes([0,0,1,1], xlim=(0,184), ylim=(131,4), frameon=False)
    ax.set_axis_off()

    def text(x,y,s,size=6.8,*,ha='left',color=INK,weight='normal',math=False,face='label'):
        # Quarter-point optical steps keep captions, headings and math consistent at print size.
        size=round(size*4)/4
        kw = {'fontsize':size,'fontweight':weight,'math_fontfamily':'stix'} if math else {'fontproperties':FontProperties(fname='C:/Windows/Fonts/'+FONTS[face],size=size,weight=weight)}
        ax.text(x,y,s,ha=ha,va='center',color=color,**kw)

    def line(x,y,X,Y,color=HAIR,lw=.55,ls='-',zorder=2):
        ax.plot((x,X),(y,Y),color=color,lw=lw,ls=ls,solid_capstyle='butt',zorder=zorder)

    def wire(pts,color=SLATE,ls='-',lw=.74):
        for (x,y),(X,Y) in zip(pts[:-2],pts[1:-1]):
            line(x,y,X,Y,color,lw,ls)
        # Set head dimensions in print points, independently of the connector width.
        # The last straight leg must fit both the tip and a distinguishable shaft.
        points_per_unit=fig.get_figwidth()*72/184
        leg=np.linalg.norm(np.subtract(pts[-1],pts[-2]))*points_per_unit
        if leg<4.9:
            raise ValueError(f'Short arrow terminal at {pts[-1]}: {leg:.2f} pt')
        ax.add_patch(FancyArrowPatch(pts[-2],pts[-1],arrowstyle='-|>,head_length=1.85,head_width=.91',
                                    color=color,lw=lw,mutation_scale=1,shrinkA=0,shrinkB=0,
                                    linestyle=ls,zorder=3))

    def box(x,y,w,h,fill='white',edge='none',lw=.55,z=1):
        ax.add_patch(Rectangle((x,y),w,h,fc=fill,ec=edge,lw=lw,zorder=z))

    def curve(p,color,lw=.7,ls='-'):
        ax.add_patch(PathPatch(Path(p,[Path.MOVETO,Path.CURVE4,Path.CURVE4,Path.CURVE4]),
                               fill=False,edgecolor=color,lw=lw,linestyle=ls,zorder=2))

    def raster(x,y,w,h,values,cmap,vmin,vmax):
        rows,cols=values.shape
        ax.pcolormesh(np.linspace(x,x+w,cols+1),np.linspace(y,y+h,rows+1),values,
                      cmap=cmap,vmin=vmin,vmax=vmax,edgecolors='none',antialiased=False,zorder=1.5)
        box(x,y,w,h,'none',HAIR,.4,2)

    def field_mark(x,y,idx,sz=13):
        """One compact line illustration per field, reused as a key in the readout."""
        k=np.sqrt(sz/13)
        col=COPPER if idx==optimum else SLATE
        def stroke(vertices,lw=.67):
            xs,ys=zip(*vertices)
            ax.plot(x+k*np.array(xs),y+k*np.array(ys),color=col,lw=lw,zorder=4,
                    solid_capstyle='round',solid_joinstyle='round')
        def silhouette(vertices,fill):
            facet([(x+k*u,y+k*v) for u,v in vertices],fill,col,.54,4)
        if fields[idx]=='商品用途':
            # This order records the use as a snack. A bite distinguishes it from raw grain.
            silhouette([(-1.28,-.63),(-.86,-1.22),(-.12,-1.44),(.41,-1.31),
                        (.36,-.81),(.60,-.55),(.99,-.55),(.99,-.18),(1.31,-.03),
                        (1.19,.62),(.68,1.15),(-.03,1.33),(-.84,1.08),(-1.33,.43)],'#E9EFF3')
            ax.scatter(x+k*np.array([-.62,.14,-.34]),y+k*np.array([-.45,.38,.76]),
                       s=1.0*k*k,color=col,lw=0,zorder=5)
        elif fields[idx]=='标签过敏原':
            # The order explicitly declares milk. Put the warning on a milk carton.
            silhouette([(-1.18,-.61),(-.68,-1.36),(.73,-1.36),(1.19,-.65),
                        (1.19,1.32),(-1.18,1.32)],'#EDF1F6')
            stroke([(-1.18,-.61),(.52,-.61),(.73,-1.36)],.46)
            stroke([(.52,-.61),(.52,1.31)],.42)
            stroke([(-.31,-.27),(-.31,.42)],.80)
            ax.scatter(x-.31*k,y+.85*k,s=1.35,color=col,zorder=5,linewidths=0)
        elif fields[idx]=='标签配料':
            # A low mixing bowl with loose grains above its rim.
            silhouette([(-1.38,-.15),(1.38,-.15),(1.17,.48),(.74,.94),(.35,1.12),
                        (-.36,1.12),(-.82,.91),(-1.14,.51)],PEACH)
            stroke([(-.58,1.26),(.58,1.26)],.53)
            for u,v in [(-.76,-.76),(-.03,-1.28),(.61,-.65)]:
                ax.add_patch(Ellipse((x+u*k,y+v*k),.48*k,.64*k,angle=32,
                                     fc=COPPER,ec='none',zorder=4))
        else:
            # A foil snack wrapper seen horizontally: serrated crimps, puffed centre, biscuit print.
            silhouette([(-1.65,-1.00),(-1.27,-.76),(-.72,-.92),(.62,-.92),(1.22,-.76),
                        (1.65,-1.00),(1.48,-.49),(1.68,-.21),(1.49,.10),(1.67,.44),
                        (1.48,.75),(1.64,1.03),(1.19,.79),(.58,.97),(-.68,.97),(-1.23,.79),
                        (-1.65,1.03),(-1.49,.53),(-1.67,.20),(-1.49,-.13),(-1.67,-.46)],'#E2EBF0')
            stroke([(-1.12,-.69),(-1.12,.73)],.48)
            stroke([(1.09,-.69),(1.09,.73)],.48)
            ax.add_patch(Ellipse((x,y),1.04*k,1.04*k,fc='#F2F5F7',ec=col,lw=.32,zorder=5))
    def facet(points, fill, stroke=SLATE, width=.46, level=1.8):
        ax.add_patch(Polygon(points, closed=True, facecolor=fill, edgecolor=stroke,
                             linewidth=width, joinstyle='round', zorder=level))

    def add_node(x,y,r):
        ax.add_patch(Ellipse((x,y),2*r,2*r,fc='white',ec=SLATE,lw=.68,zorder=3))
        line(x-r*.57,y,x+r*.57,y,SLATE,.72,zorder=4)
        line(x,y-r*.57,x,y+r*.57,SLATE,.72,zorder=4)

    def norm_node(x,y):
        # An in-line normalization operator after the residual sum.
        box(x-1.55,y-1.48,3.10,2.96,'#EDF4F8',BLUE,.48,2.2)
        text(x,y,'LN',6.0,ha='center',face='latin',color=BLUE)

    def speech(x,y,w,h,color,fill):
        # Single tail, kept clear of the first and last glyphs at print size.
        facet([(x+.55,y),(x+w-.55,y),(x+w,y+.55),(x+w,y+h-.55),(x+w-.55,y+h),
               (x+2.7,y+h),(x+1.15,y+h+1.02),(x+1.23,y+h),(x+.55,y+h),
               (x,y+h-.55),(x,y+.55)],fill,color,.48,1.7)

    def query_mark(x,y):
        curve([(x-.53,y-.36),(x-.54,y-1.16),(x+.7,y-1.21),(x+.66,y-.45)],SLATE,.60)
        curve([(x+.66,y-.45),(x+.65,y-.14),(x+.02,y-.05),(x+.02,y+.35)],SLATE,.60)
        ax.scatter(x+.02,y+.88,s=1.35,fc=SLATE,lw=0,zorder=4)

    # A. Directly distinguish training signal, the two trainable branches and
    # checkpoint observations. The intensity uses a common scale for both matrices.
    box(1.1,1,181.8,26.2,'#F9F6FA')
    # The train-set example makes hardness visible: the closest distractor
    # measures the correct part on the wrong frame. Character overlap is the
    # ordering used in engine.pairs; the rest supply the random-negative pool.
    source=experiment/'深度排序/work/v169-targeted-fit'
    with (source/'train.jsonl').open(encoding='utf8') as stream:
        training=next(row for row in map(json.loads,stream) if row.get('case_id')=='chair-26EA1015E-09')
    cards=json.loads((source/'cards.json').read_text('utf8'))
    descriptions=json.loads((source/'descriptions.json').read_text('utf8'))
    # engine.prepare renders the focus and recent history before negative mining.
    history='；'.join(turn[-90:] for turn in training['turns'][-4:-1])
    query_text='当前子问：'+training['focus'][-160:]+('。前文：'+history if history else '')
    def overlap(item_id):
        content=descriptions.get(item_id,'')+'\n'+cards[item_id]
        return (-len(set(query_text) & set(content)),item_id)
    ranked=sorted(set(training['ids'])-set(training['gold']),key=overlap)
    assert '宽座架：支撑横杆长度' in cards[training['gold'][0]]
    assert '窄座架：支撑横杆长度' in cards[ranked[0]]
    assert any('脚垫孔径' in cards[i] for i in ranked[4:])
    text(2.4,9.8,'组内采样',8.1,face='heading',color=PURPLE)
    text(17.0,9.8,'问宽座架横撑长度',7.1,color=SLATE)
    def chair(cx,span,fill,col):
        left,right=cx-span/2,cx+span/2
        dy=1.38
        # Two rear legs continue into a slatted back; seat and rails share
        # one oblique projection, so the measured bar stays on the near face.
        for X in (left+1.3,right+1.3):
            line(X,12.4,X+.45,20.35,SLATE,.62)
        facet([(left+1.3,12.25),(right+1.3,12.25),(right+1.38,14.1),(left+1.38,14.1)],fill,SLATE,.50)
        facet([(left,16.2),(right,16.2),(right+1.34,16.2-dy),(left+1.34,16.2-dy)],fill,SLATE,.55)
        facet([(left,16.2),(right,16.2),(right,16.9),(left,16.9)],'#EDE8EA',SLATE,.45)
        for X,spread in ((left,-.4),(right,.4)):
            line(X,16.75,X+spread,21.25,SLATE,.77)
        line(left-.21,19.3,right+.21,19.3,col,1.65)
        for X in (left-.21,right+.21):
            ax.scatter(X,19.3,facecolor=fill,edgecolor=col,lw=.45,s=4.4,zorder=3)
        # A redrawn shared reference span shows which frame is too narrow.
        return left,right
    chair(6.5,6.4,MINT,TEAL)
    narrow_l,narrow_r=chair(17.1,3.7,'#E6E9ED',SLATE)
    for X in (17.1-3.2,17.1+3.2):
        line(X,18.2,X,21.15,SLATE,.53,':')
    line(17.1-3.2,20.65,narrow_l-.25,20.65,SLATE,.6)
    line(narrow_r+.25,20.65,17.1+3.2,20.65,SLATE,.6)
    ax.plot([1.95,2.50,3.75],[14.4,15.15,13.55],color=TEAL,lw=.94,solid_capstyle='round')
    line(12.75,13.65,14.05,14.95,SLATE,.82);line(12.75,14.95,14.05,13.65,SLATE,.82)
    # Sampling from remaining records: a raised-hole foot pad drawn above
    # a fan of alternatives. The arrow indicates the draw, not a model score.
    for shift in (1.1,.55,0.0):
        facet([(23.5+shift,17.1-shift),(27.1+shift,16.65-shift),
               (27.6+shift,20.3-shift),(24.0+shift,20.75-shift)],'#EDF2F8',BLUE,.43)
    wire([(27.75,17.18),(30.02,15.06)],BLUE,lw=.55)
    # The hole belongs to a solid foot pad. Its cylindrical side separates it from a printed eye.
    xx=np.linspace(-1,1,30)
    ax.fill_between(31.85+1.76*xx,14.25+.72*np.sqrt(1-xx**2),
                    15.85+.72*np.sqrt(1-xx**2),fc=ICE,ec=BLUE,lw=.49,zorder=3)
    ax.add_patch(Ellipse((31.85,14.25),3.52,1.44,fc='#E8F1F6',ec=BLUE,lw=.55,zorder=4))
    ax.add_patch(Ellipse((31.85,14.25),1.12,.56,fc=SLATE,ec=BLUE,lw=.36,zorder=5))
    # The answer-type sampler appends a null document. An empty slot distinguishes
    # an absent match from an excluded candidate.
    assert training['scenario']=='sim_rank_explicit'
    box(35.95,13.45,4.66,5.50,'white',SLATE,.50)
    text(38.28,16.20,r'$\varnothing$',7.65,ha='center',math=True,color=SLATE)
    for X,label,col in [(6.8,'正确字段',TEAL),(17.1,'相似错项',SLATE),(27.7,'随机错项',SLATE),(38.15,'均不匹配',SLATE)]:
        text(X,22.85,label,6.05,ha='center',color=col)
    # This one bracket collects all candidate scores, including the null candidate.
    line(2.8,24.4,2.8,25.95,SLATE,.5)
    line(2.8,25.95,10.6,25.95,SLATE,.5)
    text(21.4,25.95,'同组候选一起评分',5.8,ha='center',color=SLATE)
    line(32.15,25.95,41.5,25.95,SLATE,.5)
    line(41.5,24.4,41.5,25.95,SLATE,.5)
    text(51.7,9.5,'组内排序损失',7.1,ha='center',face='heading')
    # The horizontal coordinate is the correct candidates' normalized mass.
    # The two inset strips illustrate exact points on the same -log(p) curve.
    prob=np.linspace(.07,1,120)
    px=lambda t:46.55+12.9*t
    ly=lambda t:22.15+3.0*np.log(t)
    line(46.55,13.5,46.55,22.15,SLATE,.46)
    line(46.55,22.15,59.65,22.15,SLATE,.46)
    ax.plot(px(prob),ly(prob),c=PURPLE,lw=.84)
    text(53.6,13.05,r'$-\log p_G$',6.4,ha='center',math=True,color=PURPLE)
    for v in (.22,.78):
        x,y=px(v),ly(v)
        line(x,y+.36,x,22.15,HAIR,.42,':')
        ax.scatter(x,y,s=5.5,fc=PURPLE,ec='white',lw=.26,zorder=4)
        box(x-2.52,22.80,5.04,1.15,'#EEF1F3',SLATE,.27)
        box(x-2.52,22.80,5.04*v,1.15,MINT,TEAL,.27)
    text(52.72,25.78,r'$p_G$',7.1,ha='center',math=True,color=TEAL)
    wire([(41.5,25.95),(42.75,25.95),(42.75,19.6),(45.75,19.6)],SLATE,lw=.50)
    line(61.4,10,61.4,25,HAIR,.5)
    # One projection at inference. The base and adapter receive the same token;
    # A, B and the scale are traversed in that order. Q and V have independent weights.
    spec=trace['lora_projection']['query']
    assert spec==trace['lora_projection']['value']
    assert spec['input']==spec['output'] and 0<spec['rank']<spec['input']
    text(63.6,9.55,'Q、V 各自的低秩投影',7.05,face='heading')
    text(64.6,18.2,'$x$',7.05,ha='center',math=True)
    line(65.95,18.2,68.45,18.2,SLATE,.61)
    ax.scatter(68.45,18.2,s=6,fc=SLATE,lw=0,zorder=4)
    # The lock identifies the parameters inside its block, not an operation on x.
    wire([(68.45,18.2),(68.45,14.55),(75.15,14.55)],SLATE,lw=.57)
    box(75.45,12.26,24.55,4.55,'#EAF6FB','#89AFBF',.47)
    # The lock is attached to the parameter label inside the frozen branch.
    curve([(76.85,14.45),(76.85,12.59),(78.66,12.59),(78.66,14.45)],BLUE,.60)
    box(76.48,14.13,2.53,1.77,ICE,BLUE,.48,3)
    line(77.75,14.68,77.75,15.39,SLATE,.53,zorder=4)
    text(82.35,14.55,'冻结',6.0,ha='center',color=BLUE)
    line(85.6,12.92,85.6,16.12,'#AAC7D3',.44)
    text(92.92,14.55,'$W_0x+b_0$',6.65,ha='center',math=True)
    wire([(100.13,14.55),(108.15,14.55),(108.15,16.84)],SLATE,lw=.59)

    # The three ports denote vector spaces, not samples or pooling. The fan envelopes
    # encode width schematically; the dimension labels give the exact architectural widths.
    y=22.52
    wire([(68.45,18.2),(68.45,y),(71.25,y)],PURPLE,lw=.58)
    def vector_port(x,height):
        box(x-.39,y-height/2,.78,height,'#AD92BF',PURPLE,.43,3)
    for x,h in [(72.05,4.30),(82.70,1.22),(93.35,4.30)]:vector_port(x,h)
    for xl,xr,hl,hr in [(72.5,82.22,2.05,.50),(83.18,92.9,.50,2.05)]:
        facet([(xl,y-hl),(xr,y-hr),(xr,y+hr),(xl,y+hl)],'#EEE7F2','none',0,1.65)
        for f in [-1,-.44,.44,1]:
            line(xl,y+f*hl,xr,y+f*hr,PURPLE,.43 if abs(f)==1 else .31)
    text(76.87,18.85,'降维 A',6.2,ha='center',color=PURPLE)
    text(88.5,18.85,'升维 B',6.2,ha='center',color=PURPLE)
    for x,value in [(72.05,spec['input']),(82.7,spec['rank']),(93.35,spec['output'])]:
        text(x,26.26,str(value)+' 维',5.85,ha='center',color=SLATE)

    line(93.74,y,95.55,y,PURPLE,.55)
    box(95.55,20.92,7.56,3.20,'#F5EFF7','#BBA7C7',.43)
    line(96.83,y-.48,97.79,y+.48,PURPLE,.72)
    line(96.83,y+.48,97.79,y-.48,PURPLE,.72)
    text(100.37,y,r'$\alpha/r$',6.55,ha='center',math=True,color=PURPLE)
    wire([(103.25,y),(108.15,y),(108.15,19.58)],PURPLE,lw=.57)
    add_node(108.15,18.2,1.15)
    wire([(109.46,18.2),(112.05,18.2)],SLATE,lw=.58)
    text(114.03,18.2,'$y$',7.05,ha='center',math=True)
    text(108.15,26.26,'逐通道相加',5.95,ha='center',color=SLATE)
    line(117.0,10.1,117.0,25.6,HAIR,.45)
    text(119.0,9.8,'层间更新幅度',6.8)
    text(138.1,9.8,r'$\Vert\Delta W_\ell\Vert_F$',6.4,math=True,color=SLATE)
    norm=np.array([trace['delta_frobenius'][s] for s in ('query','value')])
    cfg=json.loads((experiment.parent/'商城系统/models/bge-reranker-v2-m3/config.json').read_text('utf8'))
    assert norm.shape==(2,cfg['num_hidden_layers'])
    # One shared height scale makes differences across projections and layers legible.
    X=np.linspace(123.8,151.5,norm.shape[1])
    scale=np.ceil(norm.max())
    depth_y=lambda v: 23.1-10.1*v/scale
    for value in range(int(scale)+1):
        y_grid=depth_y(value)
        line(X[0],y_grid,X[-1],y_grid,HAIR,.47)
        text(122.2,y_grid,str(value),6.0,ha='right',face='latin',color=SLATE)
    # The two independent series have no interval or uncertainty band.
    for series,col,sty,name in zip(norm,[PURPLE,PURPLE],['-','--'],['Q','V']):
        ax.plot(X,depth_y(series),c=col,lw=.86,ls=sty)
        ax.scatter(X[-1],depth_y(series[-1]),s=6,fc=col if name=='Q' else 'white',ec=col,lw=.50,zorder=4)
        text(153.2,depth_y(series[-1]),name,7,face='latin',color=col)
    text(123.5,25.4,'浅层',6.4,color=SLATE);text(155.1,25.4,'深层',6.4,ha='right',color=SLATE)
    text(136.6,25.4,'编码器层序',6.1,ha='center',color=SLATE)
    line(158.2,10,158.2,25,HAIR,.5)
    readout=trace['readout']
    text(171.5,9.8,'评分头更新　均方根',6.35,ha='center',face='heading')
    changes=readout['head_rms_update']
    maximum=max(changes.values())
    baseline=23.0
    line(160.45,baseline,182.10,baseline,SLATE,.5)
    for center,key,title in [(165.75,'dense','隐层'),(177.0,'out_proj','读出')]:
        for j,(name,color,edge) in enumerate([('weight','white',PURPLE),('bias',WISTERIA,PURPLE)]):
            h=7.45*changes[key+'.'+name]/maximum
            x=center+(-3.12 if j==0 else .87)
            box(x,baseline-h,2.14,h,color,edge,.49)
            text(x+1.07,baseline-h-1.0,f'{changes[key+"."+name]*1000:.2f}',5.75,
                 ha='center',face='latin',color=PURPLE)
        text(center,25.65,title,6.05,ha='center')
    text(182.0,12.45,r'$\times 10^{-3}$',5.8,ha='right',math=True,color=SLATE)
    for x,label,fill in [(160.65,'权重','white'),(168.25,'偏置',WISTERIA)]:
        box(x,11.98,1.1,.97,fill,PURPLE,.36)
        text(x+1.65,12.45,label,5.85,color=PURPLE)

    # B. The same ranker independently produces one scalar for each field pair.
    for x,fill,col,meaning in [(87,ICE,BLUE,'基座与观测'),(111,WISTERIA,PURPLE,'学习与评分'),
                               (136,MINT,TEAL,'匹配与核验'),(161,PEACH,COPPER,'本例证据')]:
        box(x,31.8,1.38,1.38,fill,col,.42)
        text(x+2.38,32.5,meaning,6.05,color=col)
    text(3,32.5,'成交规格检索',8.8,face='heading')
    text(3,38.1,'炉屿燕麦脆饼　原味标准盒',7.25,face='record',color=SLATE)
    speech(2.2,40.22,45.5,4.7,'#91ACAA','#F5FAF8')
    text(3.35,42.6,'这款饼干是拿哪些东西做出来的？',7.45,face='quote')
    # Selected order facts generate one query/document pair per field. The folded
    # sheet carries actual role excerpts; the full query is shared across the batch.
    face=[(2.2,47),(40.8,47),(44.6,50.3),(44.6,71.6),(2.2,71.6)]
    facet([(x+.9,y+1.1) for x,y in face],'#DFE8EC','#B7C9CF',.46)
    facet([(x+.43,y+.55) for x,y in face],'#F1F5F7','#BCCBD2',.4)
    facet(face,'#F9FBFB','#94AFB7',.55,1.95)
    facet([(40.8,47),(40.8,50.3),(44.6,50.3)],'#D7E4E9','#94AFB7',.42,2)
    text(4.2,49.7,'成交字段',6.8,face='heading',color=BLUE)
    text(23.2,49.7,'描述摘录',6.8,face='heading',color=BLUE)
    excerpts=['可以用来做什么','对什么成分过敏','配方中的原料','几小包独立包装']
    for idx,(name,snippet) in enumerate(zip(fields,excerpts)):
        assert any(snippet in phrase for phrase in trace['field_roles'][name])
        y=54+idx*4.85
        if idx==optimum:box(2.5,y-1.95,41.8,3.9,'#F7E4D5',z=2.1)
        field_mark(4.7,y,idx);text(7,y,name,6.6);text(23.2,y,snippet,6.6)
    # Two inputs physically join a single XLM-R pair in tokenizer order.
    # The customer text enters along the outside of the source sheet.
    curve([(2.18,42.7),(.65,42.7),(.72,44.3),(.72,47.1)],SLATE,.62)
    # One question is paired with each candidate, padded to the same batch width.
    wire([(.72,47.1),(.72,77.4),(9.3,77.4)],SLATE,lw=.59)
    wire([(32.1,72.9),(32.1,75.5)],BLUE,lw=.58)
    text(10.0,77.0,'同一问题',6.1,color=SLATE)
    text(24.5,77.0,'逐字段配对',6.25,color=BLUE)
    segments=trace['segments'];width=len(segments[0]); assert all(len(seq)==width for seq in segments)
    for j,seq in enumerate(segments):
        y=80.3+2.65*j
        field_mark(5.0,y,j,8)
        x=7.4
        for start in range(len(seq)):
            if start and seq[start]==seq[start-1]:continue
            stop=start+1
            while stop<len(seq) and seq[stop]==seq[start]:stop+=1
            colors={'q':'#CCD3DA','card':ICE,'special':SLATE,'pad':'#F0F2F4'}
            box(x+start*.33,y-.62,(stop-start)*.33,1.24,colors[seq[start]])
        if j==optimum:
            box(x-.15,y-.83,width*.33+.3,1.66,'none',COPPER,.46,3)
    input_y=80.3+optimum*2.65
    line(44.6,input_y,49.3,input_y,SLATE,.65)
    wire([(49.3,input_y),(49.3,61.7)],SLATE,lw=.65)
    line(49.3,61.7,49.3,52.8,SLATE,.65)
    full=np.asarray(trace['attention_blocks']); roles=trace['attention_groups']
    heads=np.asarray(trace['attention_per_head']); crop=np.asarray(trace['selected_q_card_attention'])
    qi=[i for i,k in enumerate(roles) if k==0]; ki=[i for i,k in enumerate(roles) if k==1]
    assert np.allclose(heads.mean(0),full) and np.allclose(full[np.ix_(qi,ki)],crop)
    blue=LinearSegmentedColormap.from_list('attn',['#F5FBFD',ICE,'#83B7CC','#365E78'])
    text(54,37.5,'BGE',8.9,face='latin')
    text(61.8,37.5,'交叉编码',8,face='heading')
    text(88.9,37.5,'多头注意力与投影',7.15)
    text(115.6,37.5,'逐词元前馈',7.15)
    # Three representative heads have distinct, measured scores. Colour intensity uses
    # the same maximum across all heads. Only the separate magnification uses a head mean.
    # A single hidden state branches into three distinct projections. Solid
    # connectors carry activations; Δ is a parameter term, never a fourth input.
    ax.scatter(49.3,52.8,s=6,fc=SLATE,lw=0,zorder=3)
    text(48.25,52.8,'$H$',6.4,ha='right',math=True)
    line(49.3,52.8,51.4,52.8,SLATE,.65)
    line(51.4,47.2,51.4,64.9,SLATE,.65)
    sample=trace['cls_slices']
    for y,role,trainable in [(47.2,'查询 Q',True),(56.8,'键 K',False),(64.9,'值 V',True)]:
        edge=PURPLE if trainable else BLUE
        wire([(51.4,y),(53.43,y)],SLATE,lw=.54)
        text(56.8,y-2.45,role,5.95,ha='center',color=edge)
        # The plotted observation uses the first query and keys/values from
        # across the sequence. The ellipsis marks omitted token positions.
        for index,x in enumerate([54.10,55.75,58.20]):
            active=index==0 or role!='查询 Q'
            fill=(WISTERIA if trainable else ICE) if active else 'white'
            box(x,y-.67,1.07,1.34,PURPLE if role=='值 V' else fill,edge if active else HAIR,.40)
        for x in (57.27,57.73):
            ax.scatter(x,y,s=.49,fc=SLATE,ec='none',zorder=3)
    # Separate inlets for the two dot-product operands; the value stream bypasses it.
    # Leave a common clear exit after the last token in each sequence.
    output_port=60.35
    wire([(output_port,47.2),(62.80,48.22)],SLATE,lw=.55)
    wire([(output_port,56.8),(60.90,56.8),(60.90,50.04),(62.80,50.04)],SLATE,lw=.55)
    box(62.96,47.44,7.84,3.40,'#EBF6FC','#94BACC',.47)
    text(66.88,49.14,r'$Q_h K_h^{\mathsf{T}}$',6.0,ha='center',math=True)
    wire([(64.6,50.84),(64.6,55.50)],SLATE,lw=.53)
    text(68.0,53.05,r'$/\sqrt{d_h}$',6.1,ha='center',math=True)
    box(61.9,55.9,8.85,2.97,'#F3F6F9',HAIR,.44)
    text(66.3,57.38,'softmax',6.1,ha='center',face='latin')
    # Show the first token's attention for three distinct heads; each head has its
    # own weights and value projection before its output joins the common vector.
    nheads=len(heads); selected=[0,nheads//2-1,nheads-1]
    sample=trace['cls_slices']; head_vals=np.asarray(sample['heads'])
    assert head_vals.shape[0]==nheads and cfg['num_attention_heads']==nheads
    assert roles[0] is None and np.allclose(heads[:,0,:].sum(axis=1),1,atol=1e-5)
    line(70.75,57.35,71.9,57.35,SLATE,.53)
    line(71.9,47.8,71.9,58.8,SLATE,.55)
    lane_y=[47.8,53.3,58.8]
    palette=['#76AEC8','#98CADD',ICE]
    weights=heads[selected,0,:]
    # Preserve probability mass and token order at the printed size.
    bins=np.array_split(np.arange(weights.shape[1]),10)
    band_mass=np.stack([weights[:,idx].sum(axis=1) for idx in bins],axis=1)
    reference=np.array([heads[:,0,idx].sum(axis=1).mean() for idx in bins])
    assert np.isclose(reference.sum(),1.,atol=1e-5)
    mass_scale=max(band_mass.max(),reference.max())
    assert np.allclose(band_mass.sum(axis=1),1.,atol=1e-5)
    terms=np.asarray(sample['value_contributions'])
    assert terms.shape==heads[:,0,:].shape and np.allclose(terms.sum(1),head_vals[:,0],atol=2e-5)
    partial=np.column_stack([np.zeros(nheads),terms.cumsum(axis=1)])
    scale=1.9/np.abs(partial[selected]).max()
    # A and V enter on separate ports. Inside, each step accumulates a real
    # group's contribution to the same channel; the last dot is its true output.
    box(82.3,44.95,10.4,16.7,'#F1F6FA','#A3BECA',.47)
    for k,(idx,y,fill) in enumerate(zip(selected,lane_y,palette)):
        wire([(71.9,y),(74.0,y)],SLATE,lw=.48)
        row=band_mass[k]; xx=np.linspace(74.45,79.35,len(row))
        ax.bar(xx,3.4*row/mass_scale,width=.39,bottom=y+1.12-3.4*row/mass_scale,
               color=BLUE,edgecolor='none',zorder=2)
        ax.stairs(y+1.12-3.4*reference/mass_scale,np.linspace(xx[0]-.27,xx[-1]+.27,len(row)+1),
                  baseline=None,color=PURPLE,lw=.48,zorder=3)
        line(xx[0]-.22,y+1.12,xx[-1]+.22,y+1.12,HAIR,.42)
        wire([(79.7,y),(82.18,y)],SLATE,lw=.51)
        xx=np.linspace(83.15,91.6,len(partial[idx])); yy=y-scale*partial[idx]
        line(xx[0],y,xx[-1],y,'#B6CBDA',.45)
        ax.step(xx,yy,where='post',c=BLUE,lw=.69,zorder=3)
        ax.scatter(xx[-1],yy[-1],s=4.2,fc=BLUE,lw=0,zorder=4)
        end=47.2+idx*.78
        curve([(91.85,yy[-1]),(94,yy[-1]),(94.6,end),(96.5,end)],BLUE,.65)
    for j in range(nheads):
        y=47.2+.78*j
        # Every head contributes its observed first-channel value. Signed colour
        # shares one symmetric scale across the full concatenation.
        peak=max(np.abs(head_vals[:,0]).max(),1e-12)
        strength=abs(head_vals[j,0])/peak
        tint=np.array([58,90,150] if head_vals[j,0]>=0 else [239,165,180])
        fill=(255+(tint-255)*strength)/255
        box(96.5,y-.39,2.05,.78,fill,'white',.16,2.8)
    box(96.5,47.2-.39,2.05,nheads*.78,'none',BLUE,.48,3.0)
    text(76.5,43.05,'分段权重',6.0,ha='center',color=BLUE)
    text(87.55,43.05,'首通道累加',6.0,ha='center',color=BLUE)
    wire([(output_port,64.9),(84.8,64.9),(84.8,61.8)],SLATE,lw=.64)
    text(97.6,45.25,'拼接',6.25,ha='center',color=BLUE)
    line(98.55,53.05,100.55,53.05,SLATE,.54)
    # Line weight shows |W_ij| and dash style shows the sign. Input/output nodes
    # have different fills so the three products and sums survive grayscale printing.
    coeff=np.asarray(sample['output_weights']); assert coeff.shape==(3,3)
    levels=coeff/max(np.abs(coeff).max(),1e-12)
    for i,yi in enumerate([49.7,53.0,56.3]):
        for j,yj in enumerate([49.7,53.0,56.3]):
            val=levels[j,i]
            line(100.9,yi,105.2,yj,BLUE if val>=0 else PURPLE,
                 .32+abs(val)*.76,'-' if val>=0 else (0,(1.4,1.15)))
    for xx,fill in [(100.9,'white'),(105.2,ICE)]:
        ax.scatter([xx]*3,[49.7,53.0,56.3],s=8,fc=fill,ec=BLUE,lw=.62,zorder=4)
    text(103.2,60,r'$W_O$',7.5,ha='center',math=True)
    line(105.53,53,106.66,53,SLATE,.53)
    add_node(107.65,53,.99)
    line(108.64,53,109.2,53,SLATE,.58)
    norm_node(110.75,53)
    line(49.3,52.8,49.3,45.6,SLATE,.56)
    curve([(49.3,45.6),(51.1,39.4),(107.65,37.9),(107.65,47.6)],SLATE,.56)
    wire([(107.65,47.6),(107.65,51.95)],SLATE,lw=.55)
    # Each narrow section is d channels and each expanded section is 4d.
    assert cfg['intermediate_size']==4*cfg['hidden_size']
    for x,height,col in [(112.9,2.5,BLUE),(116.0,10,BLUE),(120.9,10,PURPLE),(124.0,2.5,BLUE)]:
        line(x,53-height/2,x,53+height/2,col,.94)
    for f in np.linspace(-1,1,5):
        line(112.9,53+1.25*f,116,53+5*f,'#A4C1D2',.59)
        line(120.9,53+5*f,124,53+1.25*f,'#A4C1D2',.59)
    from math import erf,sqrt
    X=np.linspace(-2.3,2.3,90)
    gelu=.5*X*(1+np.array([erf(v/sqrt(2)) for v in X]))
    line(116.35,53.55,120.55,53.55,HAIR,.43)
    line(118.45,49.3,118.45,56.9,HAIR,.43)
    ax.plot(118.45+.88*X,53.55-1.8*gelu,c=PURPLE,lw=.91)
    text(118.5,59.7,'GELU',6.5,ha='center',face='latin')
    text(113.3,57.65,'$d$',6.35,ha='center',math=True)
    text(118.4,46.4,'$4d$',6.6,ha='center',math=True)
    text(124,57.65,'$d$',6.35,ha='center',math=True)
    line(112.3,53,112.88,53,SLATE,.57)
    line(124,53,125.16,53,SLATE,.53)
    add_node(126.15,53,.99)
    line(127.14,53,127.45,53,SLATE,.55)
    norm_node(129,53)
    curve([(112.62,53),(112.62,40.2),(126.15,40.2),(126.15,49.3)],SLATE,.52)
    wire([(126.15,49.3),(126.15,51.95)],SLATE,lw=.52)
    # The norm emits a sequence, not just the highlighted token. A bracket receives
    # its entire matrix; the classifier wire starts on the first row only.
    text(140.6,37.5,'首词元读出',7.25,ha='center',face='heading')
    text(155.65,37.5,'单通道求和',7.25,ha='center',face='heading')
    rows=np.asarray(readout['token_rows'])
    assert rows.shape==(4,12)
    wire([(130.75,53),(133.45,53)],lw=.57)
    line(133.85,45.75,133.85,60.25,SLATE,.55)
    for y in (45.75,60.25):line(133.85,y,134.7,y,SLATE,.55)
    cap=np.abs(rows).max()
    for j,row in enumerate(rows):
        y=47.4+3.7*j
        tint,edge=(WISTERIA,PURPLE) if j==0 else ('#F1F5F7','#A3B7C3')
        box(135.25,y-1.45,11.4,2.9,tint,edge,.52 if j==0 else .34)
        for x,v in zip(np.linspace(135.95,145.95,len(row)),row):
            line(x,y,x,y-1.24*v/cap,edge,.72,zorder=3)
    text(141,43.7,r'$h_{\rm CLS}$',6.95,ha='center',color=PURPLE,math=True)
    # A single dense channel illustrates the affine map. The same map, with
    # its own weights and bias, is applied to every output channel.
    transfer=readout['transfer'];uu=np.asarray(transfer['u']);vv=np.asarray(transfer['v'])
    parts=np.asarray(transfer['max_terms'])
    assert np.allclose(np.tanh(uu),vv,atol=2e-6) and np.isclose(parts.sum(),uu[-1],atol=2e-5)
    # Each step starts at the preceding measured level. The zero-height bias
    # at print resolution is a point; enlarging its bar would distort the arithmetic.
    wire([(146.78,47.4),(149.0,47.4)],PURPLE,lw=.52)
    levels=np.r_[0.,np.cumsum(parts)]
    height=lambda v:51.25-9.4*v/levels.max()
    lefts=[149.45,154.25,159.05]; bar_w=1.50
    line(149.50,height(0),162.25,height(0),HAIR,.43)
    for k,(left,old,new,caption) in enumerate(zip(lefts,levels[:-1],levels[1:],['偏置','正项','负项'])):
        if k:
            line(lefts[k-1]+bar_w,height(old),left,height(old),SLATE,.43,':')
            box(left,min(height(old),height(new)),bar_w,abs(height(new)-height(old)),
                WISTERIA if new>=old else 'white',PURPLE,.50,2)
        else:
            line(left+bar_w/2,height(new),left+bar_w,height(new),PURPLE,.42)
            ax.scatter(left+bar_w/2,height(new),s=5.5,fc='white',ec=PURPLE,lw=.55,zorder=4)
        text(left+bar_w/2,53.50,caption,5.65,ha='center',color=SLATE)
    top=height(levels[-1])
    line(lefts[-1]+bar_w,top,161.14,top,PURPLE,.54)
    ax.scatter(162.7,top,marker='D',s=7.5,fc=WISTERIA,ec=PURPLE,lw=.55,zorder=4)
    text(163.25,top+2.70,r'$u_k$',6.1,ha='center',math=True,color=PURPLE)
    wire([(164.20,top),(166.38,top)],PURPLE,lw=.54)

    cx,cy=174.45,47.5
    ux=lambda v:cx+2.43*v
    vy=lambda v:cy-3.7*v
    text(174.0,37.5,'逐通道激活',7.25,ha='center',face='heading')
    text(174.0,41.05,r'$v_k=\tanh(u_k)$',6.1,ha='center',math=True,color=PURPLE)
    for val,mark in ((1,'1'),(-1,'−1')):
        line(ux(-2.8),vy(val),ux(2.85),vy(val),HAIR,.42,'--')
        text(ux(-2.8)-.38,vy(val),mark,5.6,ha='right',face='latin',color=SLATE)
    line(cx,42.85,cx,52.15,SLATE,.45)
    wire([(ux(-2.80),cy),(ux(3.28),cy)],SLATE,lw=.45)
    text(ux(2.99),cy+1.8,'$u_k$',5.85,ha='center',math=True,color=SLATE)
    inputs=np.linspace(-2.82,2.82,111)
    ax.plot(ux(inputs),vy(np.tanh(inputs)),color=PURPLE,lw=.85,zorder=3)
    observed=np.asarray(readout['dense']);output=np.asarray(readout['activated'])
    assert np.allclose(output,np.tanh(observed),atol=2e-6)
    ax.scatter(ux(observed),vy(output),s=4.8,fc=ICE,ec=BLUE,lw=.31,zorder=3.5)
    # The same diamond identifies the illustrated channel in the sum, curve and vector.
    ax.scatter(ux(uu[-1]),vy(vv[-1]),s=9,marker='D',fc=WISTERIA,ec=PURPLE,lw=.55,zorder=4)
    box(150.0,56.80,31.2,3.9,'#F7F3F9','#BDAAC8',.45)
    text(155.55,58.75,'输出向量',5.85,ha='center',color=PURPLE)
    line(161.15,57.37,161.15,60.16,'#D0BFD8',.43)
    for xx,ss in [(163.75,'$v_1$'),(166.6,r'$\cdots$'),(171.0,'$v_k$'),(174.9,r'$\cdots$'),(178.5,'$v_d$')]:
        text(xx,58.75,ss,6.35,ha='center',math=True,color=PURPLE)
    ax.scatter(168.93,58.75,s=6.5,marker='D',fc=WISTERIA,ec=PURPLE,lw=.48,zorder=4)
    wire([(174.45,53.45),(174.45,56.60)],PURPLE,lw=.52)
    wire([(180.1,60.81),(180.1,64.12)],PURPLE,lw=.60)
    bias=readout['bias']; products=np.asarray(readout['dot_groups'])
    sums=np.r_[0,bias,bias+np.cumsum(products)]
    assert np.isclose(sums[-1],trace['tuned'][optimum],atol=.002)
    box(134.7,62.35,46.9,21.60,'#F6F1F8',z=.8)
    text(136.1,64.85,'全通道合成字段分',6.9,face='heading',color=PURPLE)
    text(177.7,64.85,r'$s_i=b+\sum_k w_kv_k$',6.45,ha='right',math=True)
    line(136.0,67.45,180.15,67.45,'#D7CCDE',.40)
    domain=max(abs(sums).max(),.05)
    def level(v):return 75.25-5.9*v/domain
    line(136.0,level(0),179.85,level(0),HAIR,.5)
    for j,(old,new) in enumerate(zip(sums[:-1],sums[1:])):
        x=136.55+j*4.02; w=2.1
        if j:line(x-4.02+w,level(old),x,level(old),SLATE,.42,':')
        color=SLATE if j==0 else PURPLE
        box(x,min(level(old),level(new)),w,max(abs(level(old)-level(new)),.10),
            WISTERIA if new>=old else 'white',color,.50,2)
    last=136.55+8*4.02+2.1
    line(last,level(sums[-1]),176.5,level(sums[-1]),PURPLE,.57)
    ax.scatter(177.05,level(sums[-1]),s=17,fc=PURPLE,ec='white',lw=.45,zorder=4)
    text(137.6,86.2,'偏置',6.0,ha='center',color=SLATE)
    text(155.2,86.2,'各组通道的贡献',6.0,ha='center',color=SLATE)
    # Centre the label in the result column, beyond the last contribution bar.
    text(177.05,level(sums[-1])-3.20,'字段分',6.25,ha='center',color=PURPLE)
    # The scored pair shown above is the first ranked row below; the other fields
    # undergo the identical forward pass. Keep the connector in the outside gutter.
    

    # Two diagnostic views sit directly below the operations they measure.
    # Attention is an observation of the last layer, never input to the decision gate.
    detail=trace['phrase_attention']; vals=np.asarray(detail['mean_per_token'])
    assert vals.shape==(6,3) and len(detail['sections'])==6
    line(50.9,68.25,101.9,68.25,'#C7D7DF',.48)
    text(51.15,70.2,'末层注意力观测　问题短语与字段描述',6.65,face='heading',color=BLUE)
    mx,my,mw,mh=62.5,76.8,32.9,13.15
    # Each row is a complete field-description section, each column a contiguous utterance span.
    raster(mx,my,mw,mh,vals,blue,0,vals.max())
    for j,label in enumerate(detail['query']):
        text(mx+(j+.5)*mw/3,74.65,label,5.85,ha='center',color=SLATE)
    for j,label in enumerate(['字段名','含义','部件','参照','方向','规格']):
        text(mx-.8,my+(j+.5)*mh/6,label,5.65,ha='right',color=SLATE)
        if j:line(mx,my+j*mh/6,mx+mw,my+j*mh/6,'white',.40)
    for j in (1,2):line(mx+j*mw/3,my,mx+j*mw/3,my+mh,'white',.4)
    raster(96.8,my,1.0,mh,np.linspace(1,0,40)[:,None],blue,0,1)
    text(98.15,my+.45,f'{vals.max():.2%}',5.4,face='latin')
    text(98.15,my+mh-.4,'0',5.6,face='latin')

    line(118.5,61.2,118.5,68.14,PURPLE,.53,':')
    line(104.2,68.25,131.25,68.25,'#C7D7DF',.48)
    pre,post=np.asarray(sample['pre']),np.asarray(sample['post'])
    edges=np.asarray(sample['bin_edges']);assert pre.sum()==post.sum()==cfg['intermediate_size']
    xx=104.4+26.6*(edges-edges[0])/(edges[-1]-edges[0])
    zero=104.4-26.6*edges[0]/(edges[-1]-edges[0]); center=80.6
    assert len(pre)%2==0
    pre=pre.reshape(-1,2).sum(1);post=post.reshape(-1,2).sum(1);xx=xx[::2]
    amp=6.3/np.sqrt(max(pre.max(),post.max()))
    text(104.4,70.2,'末层前馈　首词元',6.75,face='heading',color=BLUE)
    for counts,sign,fill,edge in [(pre,-1,ICE,BLUE),(post,1,WISTERIA,PURPLE)]:
        ax.bar(xx[:-1]+np.diff(xx)*.07,sign*amp*np.sqrt(counts),np.diff(xx)*.86,bottom=center,
               align='edge',fc=fill,ec=edge,lw=.27)
    line(zero,74.8,zero,87.1,SLATE,.4,':')
    text(130.7,76,'GELU 前',6.0,ha='right',color=BLUE)
    text(130.7,85.1,'GELU 后',6.0,ha='right',color=PURPLE)
    text(zero,88.45,'0',5.9,ha='center',face='latin')
    text(131,88.5,'柱高 ∝ √频数',5.65,ha='right',color=SLATE)

    # The lower band reads from the ranking at right to the matching order line at left.
    # Markers are shared across stages; one short connector per stage boundary.
    b,t=map(np.asarray,(trace['base'],trace['tuned']))
    order=t.argsort()[::-1]; assert order[0]==optimum
    def decision_stage(x,number,title,color):
        # The decision path wraps around from the scoring head and reads right to left.
        ax.add_patch(Ellipse((x,92.9),3.0,3.0,fc='white',ec=color,lw=.43))
        text(x,92.9,str(number),6.05,ha='center',face='id',color=color)
        text(x+2.35,92.9,title,7.45,face='heading',color=color)
    decision_stage(137.65,1,'候选字段排序',INK)
    for x,lab,fill in [(158.3,'基座','white'),(170.9,'微调',PURPLE)]:
        ax.scatter(x,92.9,s=10,fc=fill,ec=SLATE if fill=='white' else PURPLE,lw=.65)
        text(x+1.35,92.9,lab,6.1,color=SLATE)
    lo=np.floor(min(b.min(),t.min())); hi=np.ceil(max(b.max(),t.max()))
    def sx(v):return 151.9+(v-lo)*28.1/(hi-lo)
    for rank,i in enumerate(order):
        y=102.05+rank*5.43
        if rank==0:box(138.5,y-2.26,42.3,4.52,'#FCF2EA')
        field_mark(140.25,y,i,11)
        name={'商品用途':'用途','标签配料':'配料','每盒独立袋数':'袋数','标签过敏原':'过敏原'}[fields[i]]
        text(150.5,y,name,6.55,ha='right',color=COPPER if rank==0 else SLATE)
        line(151.9,y,180,y,HAIR,.39)
        line(sx(b[i]),y,sx(t[i]),y,PURPLE,.92)
        ax.scatter(sx(b[i]),y,s=12,fc='white',ec=SLATE,lw=.65,zorder=4)
        ax.scatter(sx(t[i]),y,s=10,fc=PURPLE,ec=PURPLE,lw=.46,zorder=5)
    xwin=sx(t[order[0]])
    # A matched pair of filled points is the same scalar on two different axes.
    # Use a vertical leader and keep its lane clear of both the key and the axis labels.
    wire([(177.05,level(sums[-1])+.83),(xwin,100.95)],PURPLE,lw=.53)
    for value in [-8,-4,0]:
        x=sx(value);line(x,120.4,x,121.1,SLATE,.47)
        text(x,122.8,str(value).replace('-','−'),6.0,ha='center',face='latin')
    text(150.45,122.8,'字段分',6.0,ha='right',color=SLATE)
    # A horizontal bracket shows the gap on the same scale as the four scores.
    u,v=map(sx,[t[order[1]],t[order[0]]])
    line(u,126,v,126,COPPER,.56)
    for x in (u,v):line(x,125.45,x,126.55,COPPER,.55)
    text(u-1.1,126,'微调首、次名分差',6.0,ha='right',color=COPPER)

    # Display each binary decision at the measured position relative to its own threshold.
    def metrics(logits):
        second,first=sorted(logits)[-2:]
        return np.array([first,first-second])
    threshold=np.array([-2.5,2.5]); verdict=np.stack([metrics(t),metrics(b)])-threshold
    assert (verdict>=0).tolist()==[[True,True],[True,False]]
    assert results['runs']['base']['rows'][0]['response']['product_answer']['method']=='clarify'
    decision_stage(100.65,2,'首位分与分差判定',TEAL)
    text(124.15,97.3,'首名得分',6.0,ha='center',color=SLATE)
    text(111.55,97.3,'首、次名分差',6.0,ha='center',color=SLATE)
    def tick(x,y,col):
        ax.plot([x-.85,x-.28,x+.9],[y,y+.6,y-.71],c=col,lw=.83,
                solid_capstyle='round',solid_joinstyle='round',zorder=4)
    for j,(name,y,shade) in enumerate([('微调',102.05,PURPLE),('基座',111.,BLUE)]):
        text(134.65,y,name,6.0,ha='right',color=shade)
        for col,x in enumerate([124.15,111.55]):
            passed=verdict[j,col]>=0
            edge=TEAL if passed else SLATE
            box(x-3.72,y-1.65,7.44,3.30,'#EFF8F4' if passed else '#F3F5F7',edge,.39)
            if passed:tick(x-2.30,y,TEAL)
            else:
                line(x-2.85,y-.53,x-1.79,y+.53,edge,.65)
                line(x-2.85,y+.53,x-1.79,y-.53,edge,.65)
            text(x+.84,y,'达标' if passed else '不足',5.55,ha='center',color=edge)
        line(127.87,y,129.52,y,shade,.53)
        wire([(120.25,y),(115.53,y)],shade,lw=.56)
        if (verdict[j]>=0).all():
            wire([(107.68,y),(101.05,y)],TEAL,lw=.61)
    # Both models rank all four candidates. The bracket hands each complete
    # ranking to its own decision row; a winner alone cannot supply the margin.
    line(138.4,99.8,138.4,120.1,SLATE,.46)
    for yy in [99.8,120.1]:line(138.4,yy,139.15,yy,SLATE,.46)
    for yy,col in [(102.05,PURPLE),(111,SLATE)]:
        wire([(138.4,yy),(135.85,yy)],col,lw=.50)
    wire([(111.55,112.85),(111.55,116.65)],SLATE,lw=.56)
    speech(102.0,116.95,16.7,4.65,'#A3B1BB','#F6F9FB')
    query_mark(103.85,119.3)
    text(111.3,119.27,'请核对字段',6.45,ha='center',color=SLATE)

    tr=trials['P01'];terms=np.asarray(tr['support_terms']);bias=tr['support_bias']
    cutoff=trace['support_threshold'];totals=np.r_[bias,bias+np.cumsum(terms)]
    assert np.isclose(totals[-1],tr['support_score']) and totals[-1]>=cutoff
    decision_stage(63.45,3,'相关性核验',TEAL)
    box(64.9,97.25,36.2,23.7,'#F5FAF7')
    limits=[min(0,cutoff,totals.min()),max(cutoff,totals.max())]
    def wx(v):return 80.0+18.6*(v-limits[0])/(limits[1]-limits[0])
    for j,(lab,old,new) in enumerate(zip(['首位分','分差','二字覆盖','四字覆盖','二字覆盖差','四字覆盖差'],totals,totals[1:])):
        y=99.1+3.65*j
        text(78.55,y,lab,6.05,ha='right',color=SLATE)
        if j:line(wx(old),y-3.65,wx(old),y,SLATE,.44,':')
        if j==0:ax.scatter(wx(old),y,s=5,fc='white',ec=SLATE,lw=.50,zorder=4)
        if old!=new:
            line(wx(old),y,wx(new),y,MINT,2.28)
            line(wx(new),y-.62,wx(new),y+.62,TEAL,.65)
        else:ax.scatter(wx(new),y,s=7,fc='white',ec=TEAL,lw=.54,zorder=4)
    y=124.05
    line(wx(totals[-1]),118,wx(totals[-1]),y,SLATE,.42,':')
    line(wx(cutoff),y,wx(totals[-1]),y,TEAL,.62)
    line(wx(cutoff),y-.85,wx(cutoff),y+.85,TEAL,.6)
    ax.scatter(wx(totals[-1]),y,s=8,fc=TEAL,lw=0,zorder=4)
    text(wx(totals[-1]),127.2,'总分',6.1,ha='center',color=TEAL)
    text(wx(cutoff),127.2,'阈值',6.1,ha='center',color=TEAL)
    box(64.9,122.05,12.3,4.0,'#E4F1E9',TEAL,.4)
    tick(66.5,124.05,TEAL)
    text(72.25,124.05,'范围相符',6.2,ha='center',color=TEAL)
    wire([(wx(cutoff)-.3,y),(77.38,y)],TEAL,lw=.54)

    # The actual accepted field and its purchased value share one highlighted row.
    # The field reappears in the reply, so the lookup can be followed in both directions.
    decision_stage(3.5,4,'成交记录与回复',COPPER)
    text(60.4,92.9,case['order']+' / '+case['line'],6.7,ha='right',face='id',color=SLATE)
    tear=[(x,116.55 if k%2==0 else 115.96) for k,x in enumerate(np.linspace(60.8,2.3,43))]
    facet([(2.3,96.65),(60.8,96.65),*tear],'#FBF5EF','#D6C3B6',.47,.8)
    for x,lab in [(4.0,'顾客问法'),(19.7,'成交字段')]:text(x,99,lab,6.15,color=SLATE)
    text(59.6,99,'标签原文',6.15,ha='right',color=SLATE)
    for j,(key,query) in enumerate([('P02','致敏成分'),('P03','独立小包'),('P01','饼干原料')]):
        y=103.2+j*5.2;ans=report[key];f=ans['field'];idx=fields.index(f)
        assert ans['method']=='model' and np.argmax(trials[key]['tuned'])==idx
        if j==2:box(2.75,y-1.97,57.65,3.96,PEACH)
        text(4.0,y,query,6.45)
        field_mark(17.4,y,idx,12);text(19.7,y,f,6.5,face='record')
        val=item['fields'][f];answer=str(val['value'])+val.get('display_unit','')
        assert answer in ans['text']
        text(59.65,y,answer,6.6,ha='right',face='record',color=COPPER if j==2 else INK)
    wire([(64.65,124.05),(62.55,124.05),(62.55,113.6),(60.65,113.6)],COPPER,lw=.61)
    assert report['P35']['method']=='direct' and report['P25']['method']=='clarify'
    # Place the direct lookup beside its original row; isolated missing data has its own reply.
    wire([(17.4,118.4),(17.4,115.65)],COPPER,':',.5)
    text(17.4,120.2,'直接点名配料',6.25,ha='center',color=COPPER)
    # The quoted text is copied from the same order field selected by the ranker.
    # The small bowl is the field key, shared with the original and the ranked row.
    answer=report['P01']['text']
    value=str(item['fields'][fields[optimum]]['value'])
    assert value in answer
    wire([(55.6,116.44),(55.6,118.28)],COPPER,lw=.48)
    speech(36,118.34,24.5,4.35,'#C69C81','#FEF6EF')
    field_mark(38.2,120.43,optimum,8)
    text(40.4,120.48,value,6.25,face='record',color=COPPER)
    text(3.45,126,'询问钠含量',6.35)
    wire([(15.4,126),(20.6,126)],SLATE,':',.54)
    ax.add_patch(Rectangle((21.0,124.15),12.3,3.7,fc='#FAFBFC',ec=SLATE,lw=.45,
                           linestyle=(0,(2,1.3)),zorder=1.7))
    text(27.15,126,'资料缺项',6.15,ha='center',color=SLATE)
    wire([(33.6,126),(37.2,126)],SLATE,':',.54)
    speech(37.6,123.78,16.85,4.45,'#A3B1BB','#F6F9FB')
    query_mark(39.3,126)
    text(46.95,126,'请核对字段',6.35,ha='center',color=SLATE)
    plt.rcParams['pdf.fonttype']=42
    for ext in ('pdf','png'):
        fig.savefig(out/('01-问答模型结构.'+ext),dpi=450,facecolor='white')
    for label in ax.texts:
        label.set_visible(False)
    fig.savefig(out/'图1-去字对照.png',dpi=250,facecolor='white')
    plt.close(fig)
