"""Review sheet for the adopted same-endpoint D01 guest route; original files untouched."""
from pathlib import Path
import argparse,json
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib import font_manager
from shapely.geometry import box
from shapely.ops import unary_union

h=Path(__file__).resolve().parent
d=h.parent; root=d.parents[1]
p=argparse.ArgumentParser()
p.add_argument('font',type=Path);p.add_argument('--out',type=Path,default=h/'客房入口同端点复核.pdf')
a=p.parse_args()
font_manager.fontManager.addfont(str(a.font))
mpl.rcParams.update({'font.family':font_manager.FontProperties(fname=str(a.font)).get_name(),'pdf.fonttype':42,'axes.unicode_minus':False})
l=json.loads((d/'layout-D01.json').read_text())
old=l['historical_reference_only']['B01_guest_workflow']['points']; now=l['workflow_routes']['客房入口']['points']
def rect(ax,x,y,w,h,**kw):ax.add_patch(Rectangle((x,y),w,h,**kw))
ink='#142f42'; faint='#50677a'; accent='#047c70'; oldc='#865e9a'
fig=plt.figure(figsize=(420/25.4,297/25.4),facecolor='white')
fig.text(.04,.95,'176furnish  /  D01  /  动线 01',color=accent,fontsize=14)
fig.text(.039,.894,'客房入口：同一对起终点，增加转角余量',color=ink,fontsize=26)
fig.text(.04,.852,'平面几何与模型机电包络联合复核，墙、门、家具及固定服务位置不动。',color=faint,fontsize=11)
ax=fig.add_axes([.05,.19,.60,.59]);ax.set_aspect('equal')
for vv in l['rooms'].values():
 for q in vv:rect(ax,*q,fc='#ecf2f4',ec='none',zorder=0)
for q in l['walls'].values():rect(ax,*q,fc='#858f9b',ec='none',zorder=1)
for op in l['openings'].values():rect(ax,*op['box'],fc='#d9edf7' if op['kind'] in ('window','bay_east','bay_south') else 'white',ec='#b2cbd5',lw=.35,zorder=2)
for n in ('lounge_chair','wardrobeD','bedD','D_bedside','side_table','floor_lamp','sofa'):
 rect(ax,*l['furniture'][n]['box'],fc='#a8bfcc',ec='#6f8b9a',lw=.5,zorder=3)
for n in ('screen_down','lounge_legs'):
 rect(ax,*l['use_zones'][n]['box'],fc='none',ec=oldc,lw=.8,ls='--',zorder=3)
z=unary_union([box(min(x,X)-310,min(y,Y)-310,max(x,X)+310,max(y,Y)+310) for (x,y),(X,Y) in zip(now,now[1:])])
ax.fill(*z.exterior.xy,color='#abd9cd',alpha=.45,zorder=3)
ax.plot(*zip(*old),color=oldc,linestyle='--',lw=1.9,label='B01 路线中心线',zorder=4)
ax.plot(*zip(*now),color=accent,lw=1.5,label='D01 路线中心线',zorder=5)
ax.scatter(*zip(now[0],now[-1]),s=35,color=accent,ec='white',zorder=6)
ax.annotate('同一起点',now[0],xytext=(-3100,-3050),color=ink,fontsize=11,arrowprops={'arrowstyle':'-','color':faint})
ax.annotate('同一终点\n止于客房入口内',now[-1],xytext=(1000,-4500),color=ink,fontsize=11,arrowprops={'arrowstyle':'-','color':faint})
ax.set_xlim(-3830,3450);ax.set_ylim(-5680,-2300)
ax.set_xlabel('X / mm',color=faint);ax.set_ylabel('Y / mm',color=faint)
ax.tick_params(labelsize=8,colors=faint)
ax.legend(loc='upper right',ncol=1,frameon=True,fontsize=9)
for s in ax.spines.values():s.set_color('#c9d8df')
for i,(title,lines) in enumerate([
 ('同端点，代价 +32 mm',['长度 3790 → 3822 mm。','建筑／家具最小余量 18 → 34 mm。','机电模型外包络最小余量 18 → 43 mm。']),
 ('适用状态',['四座与六座布置均复算。','幕布放下、休闲椅有人、房门按模型展开。','620 方形包络，不是轮椅或人员规范净宽。']),
 ('终点之后单独核查',['不把入口段通过延伸到床边或柜前。','实测床框、清洁插座和门把手后再复算。','图纸仅供协调，不修改机电或发布施工许可。'])
]):
 y=.745-i*.173
 fig.text(.685,y,title,color=accent,fontsize=13)
 for j,t in enumerate(lines):fig.text(.685,y-.043-j*.028,t,fontsize=10.1,color=ink)
fig.add_artist(plt.Line2D([.042,.955],[.09,.09],transform=fig.transFigure,color='#d2e0e6',lw=.8))
fig.text(.042,.056,'X 向东、Y 向北 · 坐标为模型座标 · B01 对照与 D01 路线路径及验收证据见 circulation.json',fontsize=9,color=faint)
fig.savefig(a.out)
