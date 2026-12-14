"""Generate the D01 field card from pinned actual model coordinates; does not edit the model."""
import argparse,json
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt,font_manager as fm
from matplotlib.patches import Rectangle,Polygon
p=argparse.ArgumentParser()
p.add_argument('font',type=Path);p.add_argument('--out',type=Path);a=p.parse_args()
h=Path(__file__).resolve().parent
out=a.out or h/'D01-三处放样核验.pdf'
root=h.parents[2]; K=json.loads((h/'witnesses.json').read_text()); B=K['world_AABB_xyz_minmax_mm']
L=json.loads((root/'bim/integrated/layout-integrated.json').read_text())
fm.fontManager.addfont(str(a.font));mpl.rcParams.update({'font.family':fm.FontProperties(fname=str(a.font)).get_name(),'axes.unicode_minus':False,'pdf.fonttype':42})
ink='#142f42'; faded='#506e82'; g='#00786e'; danger='#a1482b'; light='#eef4f7'
fig=plt.figure(figsize=(420/25.4,297/25.4),facecolor='white')
fig.text(.04,.95,'176furnish  /  D01  /  现场卡 01',color=g,fontsize=14)
fig.text(.039,.896,'先量这三处，再改线或改路线',color=ink,fontsize=28)
fig.text(.04,.858,'以下为设计模型对照，不是实际安装障碍。现场以同一完成面标高及实物外包络记数。',color=faded,fontsize=11)
def panel(left,title,limits):
 ax=fig.add_axes([left,.403,.285,.392]);ax.set_title(title,loc='left',fontdict={'fontsize':14,'color':ink},pad=10)
 ax.set_xlim(*limits[0]);ax.set_ylim(*limits[1]);ax.set_aspect('equal');ax.grid(alpha=.35,color='#b5c9d5')
 ax.set_facecolor(light);ax.set_axisbelow(True)
 for s in ax.spines.values():s.set_color('#d3e2ea')
 ax.tick_params(labelsize=7,colors=faded)
 return ax
def rc(ax,x,y,w,h,col,edge='none',**kw):
 ax.add_patch(Rectangle((x,y),w,h,facecolor=col,edgecolor=edge,lw=.85,**kw))
def bbox(ax,key,dim=(0,1),fc='#7cabdd',alpha=.85):
 v=B[key]; x,y=dim
 rc(ax,v[x],v[y],v[x+3]-v[x],v[y+3]-v[y],fc,alpha=alpha)
def notes(x,lines):
 for i,(title,body) in enumerate(lines):
  j=.343-.103*i
  fig.text(x,j,title,color=g,fontsize=12)
  fig.text(x,j-.058,body,color=ink,fontsize=9.6,linespacing=1.52)
x=.042
ax=panel(x,'P1  洗烘取篮点 · 平面 X/Y',((4090,5010),(485,1275)))
rc(ax,4190,565,620,620,'#bcd9cd',g,alpha=.65)
bbox(ax,'CW-0022.1')
rc(ax,4787.5,565,22.5,620,'none',danger,hatch='////')
ax.annotate('向西 22.5 mm 仅到相切',xy=(4770,875),xytext=(4200,950),fontsize=8.3,color=g,arrowprops={'arrowstyle':'->','color':g,'lw':.7})
ax.text(4220,595,'原 620 方形取篮包络',fontsize=8.2,color=faded)
ax.set_xlabel('X / mm',fontsize=8,color=faded);ax.set_ylabel('Y / mm',fontsize=8,color=faded)
notes(x,[('记录实物篮和站位','量带载篮外宽、外深、篮底及篮顶高度；\n记录能拿篮的位置和机器门实际开启状态。'),('再找管与完成面','冷水包络 Z=538–562 mm（模型）；实测含\n接头、保护罩与墙柜突出。不要先改中段路线。')])
x=.365
ax=panel(x,'P2  主卧归柜段 · 平面 X/Y',((-520,460),(6395,7230)))
rc(ax,-310,6415,620,785,'#bcd9cd',g,alpha=.65)
bbox(ax,'L03-S0507.1',fc='#8757ad')
bbox(ax,'L03-LT-AN-01',fc='#d08218')
ax.axvline(0,lw=.75,ls='--',color=g)
ax.annotate('竖预留与光学点同处',xy=(-20,6850),xytext=(-440,7060),fontsize=8.2,color=ink,arrowprops={'arrowstyle':'-','lw':.7,'color':faded})
for n in ('wall_A_west_0',):
 xx,yy,ww,hh=L['walls'][n];rc(ax,xx,yy,ww,hh,'#93aabd')
ax.text(14,6450,'篮中心线',fontsize=8,color=faded)
ax.set_xlabel('X / mm',fontsize=8,color=faded)
notes(x,[('判定有没有突出件','坐标（−20，6850）；模型竖件 Z=280–2673。\n名义最近墙在约 400 mm 外，勿默认已暗装。'),('不要把光学点当灯体','AN-01 是参考点；若实际有灯，量其突出。\n记录完成面、外露线槽和开启柜门的外包络。')])
x=.688
ax=panel(x,'P3  家庭厅门楣 · X/Z 剖面',((-2450,-891),(2000,2900)))
bbox(ax,'family_entry_header',(0,2),'#bdcdd9',.68)
bbox(ax,'FA-0086.1',(0,2),'#2a9b81',.63)
bbox(ax,'EA-0098.1',(0,2),'#a8bb65',.73)
r=B['FA-0086.1'];s=B['EA-0098.1'];mn=[max(r[k],s[k]) for k in (0,2)];mx=[min(r[k],s[k]) for k in (3,5)]
rc(ax,mn[0],mn[1],mx[0]-mn[0],mx[1]-mn[1],'none',danger,hatch='////')
ax.annotate('185 × 155 mm 型体重叠',xy=(-1800,2580),xytext=(-1660,2410),fontsize=8.1,color=danger,arrowprops={'arrowstyle':'-','lw':.7,'color':danger})
ax.set_xlabel('X / mm ｜ Y=2784 mm 切片',fontsize=8,color=faded)
notes(x,[('先确认合法可走空间','实测梁底、吊顶底和现有合法服务洞口。\n另量保温后风管包络及维修空间。'),('无测量时保持暂缓','这张图说明模型冲突，不算可打孔、可绕梁\n或可选设备的依据。现场由适格人员复核。')])
fig.add_artist(plt.Line2D([.042,.96],[.119,.119],transform=fig.transFigure,color='#d3e2ea',lw=.7))
fig.text(.042,.085,'关联：12 区放样核验表、B01 协调 IFC、B01 机电渲染 V01  ·  X 东 / Y 北 / Z 向上  ·  仅供现场核验定位',color=faded,fontsize=9)
fig.savefig(out)
