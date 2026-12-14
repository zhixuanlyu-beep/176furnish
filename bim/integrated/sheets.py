import json,sys
from pathlib import Path
from matplotlib import pyplot as plt, rcParams, font_manager
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
D=Path(sys.argv[1]); font=Path(sys.argv[2])
font_manager.fontManager.addfont(str(font)); rcParams.update({'font.family':font_manager.FontProperties(fname=str(font)).get_name(),'axes.unicode_minus':False,'pdf.fonttype':42})
L=json.loads((D/'layout-integrated.json').read_text()); R=json.loads((D/'routes-B01.json').read_text())
ink='#142f42'; muted='#526c7e'; green='#00786e'; warn='#9d441e'; line='#c9d7df'; bg='#f5f9fa'
rooms={'Hall':('玄关／过厅',(-2200,1680)),'Study':('家庭厅',(-1600,4900)),'Bedroom_A':('主卧',(3820,7210)),'Bedroom_B':('儿童房',(2750,5080)),'Bedroom_D':('客房',(2380,-5830)),'Bath_A':('主卫',(510,9780)),'Bath_Public':('客卫',(350,2065)),'Kitchen':('厨房',(3010,1540)),'C_Prep_Dining':('餐区／西厨',(1990,-2060)),'Living':('客厅',(-2480,-1530)),'Balcony_A':('休闲阳台',(-2220,-5749)),'Balcony_B':('洗烘阳台',(4585,1300))}
colors={'entry':'#006f88','guest':'#7b589b','laundry':'#c37c2e'}
changed={'bedD':(976,-5262,1500,2000),'D_bedside':(1040,-3258,400,120),'family_side_table':(-2650,3820,350,350)}
def rect(ax,coords,fc,ec='none',lw=.6,**kw):ax.add_patch(Rectangle(coords[:2],coords[2],coords[3],fc=fc,ec=ec,lw=lw,**kw))
def frame(no, title,tag):
 f=plt.figure(figsize=(420/25.4,297/25.4),facecolor='white'); f.text(.042,.95,'176furnish   /   B01   /   BIMCraft',color=green,fontsize=13)
 f.text(.04,.895,title,color=ink,fontsize=28); f.text(.042,.857,tag,color=muted,fontsize=11)
 f.text(.954,.915,no,ha='right',color=green,fontsize=19)
 f.add_artist(Line2D([.04,.955],[.082,.082],transform=f.transFigure,color=line,lw=.9))
 f.text(.042,.05,'X 向东 · Y 向北 · 尺寸 mm · 2026-12-14 · 仅用于设计协调，不用于施工或采购',color=muted,fontsize=9)
 f.text(.953,.05,'基线 R10.5 / C01 / MEP-C02',ha='right',color=muted,fontsize=9)
 return f
def plan(ax,limits,routes=(),detail=False):
 ax.set_xlim(*limits[0]);ax.set_ylim(*limits[1]);ax.set_aspect('equal');ax.axis('off')
 for name,rs in L['rooms'].items():
  for q in rs:rect(ax,q,'#edf3f5',zorder=0)
 for q in L['walls'].values():rect(ax,q,'#70828e',zorder=1)
 for o in L['openings'].values():
  rect(ax,o['box'],'#d3eef6' if o['kind'] in ('bay_south','bay_east','window') else '#ffffff','#90afb8',.32,zorder=2)
 for n,v in L['furniture'].items():
  if v['room']=='Dining_6':continue
  rect(ax,v['box'],'#95d3c1' if n in changed else '#a8bfcc',green if n in changed else '#6f8b9a',.8 if n in changed else .45,zorder=3)
 for n in routes:
  pts=R[n]['4']['waypoints_mm']; xs,ys=zip(*pts);ax.plot(xs,ys,color=colors[n],ls='--',lw=1.25,zorder=5)
  ax.scatter([xs[0],xs[-1]],[ys[0],ys[-1]],s=12,color=colors[n],zorder=6)
 if not detail:
  for _,(name,(x,y)) in rooms.items():ax.text(x,y,name,fontsize=7.8,color=ink,ha='center',va='center',zorder=7,bbox={'facecolor':'white','edgecolor':'none','alpha':.78,'pad':1.4})
 if detail:
  for n,q in changed.items():rect(ax,q,'none',warn,.8,ls='--',zorder=4)
def body(f,x,y,hd,lines):
 f.text(x,y,hd,color=green,fontsize=13)
 for k,s in enumerate(lines):f.text(x,y-.038-k*.025,s,fontsize=10.5,color=ink)
with PdfPages(D/'176furnish-B01-integrated-layout.pdf') as pdf:
 f=frame('A-01','全屋布局与综合通行核验','以四人餐区的 C01 为主模型；六人餐区仅进入通行敏感性核验。墙体、门窗及原户型图不改。')
 ax=f.add_axes([.055,.113,.52,.704]);plan(ax,((-4650,6900),(-6630,10370)),('entry','laundry','guest'))
 ax.annotate('N',xy=(-4290,9400),xytext=(-4290,8340),ha='center',va='center',color=ink,arrowprops={'arrowstyle':'-|>','color':ink,'lw':1.1},fontsize=10)
 ax.plot([-4200,-2200],[-6330,-6330],lw=1.25,color=ink);ax.text(-3200,-6590,'2 m',ha='center',fontsize=8,color=ink)
 body(f,.6,.777,'01   家庭厅 · 恢复浅柜取物空间',['挪动边几，不动柜体、门洞和阅读椅。','入户门槛 → 家庭厅：620 方篮扫掠无命中。','与最近固定包络余 51；不含门外转入。'])
 body(f,.6,.607,'02   客房 · 平衡床两侧',['无外伸床架：床西／柜前均 938。','床架每侧外伸 50 后，两侧各 888。','客厅 → 客房入口段保守筛查余量 18；不含深处。'])
 body(f,.6,.437,'03   洗烘 · 保留错时使用',['北排餐椅拉出 500 时，仍可能阻断。','绕行多 520 mm，平面余量从 10 增至 20。','机电包络提示 16 → 3，仍需现场核实。'])
 body(f,.6,.267,'底图与路线图例',['方篮为正方形工具包络，不是人体或规范宽度。','实色为家具；绿底为本轮移动家具。'])
 for k,n in enumerate(('entry','laundry','guest')):
  f.add_artist(Line2D([.598,.621],[.151-k*.020,.151-k*.020],transform=f.transFigure,color=colors[n],ls='--',lw=1.5))
  f.text(.632,.147-k*.020,{'entry':'入户至家庭厅','laundry':'洗烘至主卧衣柜','guest':'客厅至客房'}[n],fontsize=8.8,color=muted)
 pdf.savefig(f); plt.close(f)
 f=frame('A-02','改动详图与放行条件','青绿色：B01 新定位；棕色虚线：C02 原定位。以下尺寸为模型外包络，不代替实测。')
 ax=f.add_axes([.04,.40,.42,.37]); plan(ax,((-3650,-950),(3000,5420)),('entry',),True)
 ax.text(-2295,4000,'F01',fontsize=9,color=ink); ax.text(-3450,5200,'家庭厅 · F01',fontsize=11,color=ink)
 ax=f.add_axes([.53,.40,.42,.37]); plan(ax,((-420,4060),(-6450,-2690)),('guest',),True)
 ax.text(1585,-4380,'F02',fontsize=10,color=ink);ax.text(1440,-3110,'F03',fontsize=8,color=ink)
 ax.text(1700,-6110,'客房 · F02 / F03',fontsize=11,color=ink)
 body(f,.055,.351,'家具定位 · 西南角 X / Y',['F01 边几：−2320 / 3800，350 × 350；','浅柜北段操作区重叠 101,500 mm² → 0，平面间隔 40。','F02 客床：938 / −5312，1500 × 2000；F03 搁板：1002 / −3238。','床足 1000 → 950；床头至搁板 4 → 74。'])
 body(f,.54,.351,'不放行施工的三处核验',['01  客房实测床框。要求床两侧均 900 时，每侧外伸不超过 38。','02  检查固定充电和阅读灯相对床头的新位置；不得先移电气。','03  复测门楣、两卫排污、配电及通道伸出的机电接点。','先由专业方确认，不能凭模型穿梁、预订设备或放线。'])
 f.text(.055,.132,'保留 C02 原机电数据：35 条拟分配回路、5,520 个端口、2,760 对端口连接。未宣称既有机电冲突消解。',color=muted,fontsize=9.5)
 pdf.savefig(f); plt.close(f)
