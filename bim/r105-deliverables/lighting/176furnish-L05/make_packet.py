import csv,json,math
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.colors import HexColor
R=Path('results')
pd=R/'176furnish-L05-全屋照明优化.pdf'
pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'));f='STSong-Light'
c=canvas.Canvas(str(pd),pagesize=(595.28,841.89));c.setTitle('176furnish R10.5 / L05 Robust Optimization')
W,H=595.28,841.89
def tx(x,y,t,n=11,col='#273d43'):
 c.setFont(f,n);c.setFillColor(HexColor(col));c.drawString(x,y,str(t))
def par(y,s,x=43,n=11,width=507,lead=17):
 for line in s.splitlines():
  ss=''
  for a in line:
   if pdfmetrics.stringWidth(ss+a,f,n)>width:
    tx(x,y,ss,n);y-=lead;ss=a
   else:ss+=a
  tx(x,y,ss,n);y-=lead
 return y
def page(n,t,sub):
 c.setFillColor(HexColor('#10454a'));c.rect(0,730,W,112,stroke=0,fill=1)
 tx(43,802,'176FURNISH    /    R10.5    /    LIGHTING L05',12,'#a6d8d3');tx(43,771,t,26,'#ffffff');tx(43,749,sub,10,'#dbedea')
 tx(43,25,'候选域内的仿真最优；点位与调光须经现场确认。',10,'#5d7579');tx(530,25,f'{n:02}',10,'#5d7579')
res=json.load(open(R/'retained.json')); w=res['winner']; best=res['data'][w]
names={'L04':'L04 基线灯位','grid':'全屋均布','edge':'全屋周边布光','task':'全屋随家具与动线','spot':'岛台三筒灯','islandShift':'岛台双线灯向北移','mix':'混合：优先保留各房间优点','mixD':'混合：客房衣柜端部补光','mixWide':'混合：端部补光及局部更高输出','Dends':'混合：客房两端再靠近暗区'}
rows=lambda p: list(csv.DictReader(open(R/p,encoding='utf-8-sig')))
directfile='03_direct.csv'
raw=rows(directfile)
values={(x['profile'],x['scenario'],x['room'],x['plane']):x for x in raw}
labels={'Bedroom_D':'客房','Bedroom_B':'儿童房','Study':'共享书房','Bath_A':'主卫','Bath_Public':'公卫','C_Prep_Dining':'备餐餐区','Kitchen':'厨房','Balcony_A':'生活阳台 A','Balcony_B':'洗衣阳台','Living':'客厅','Hall':'走廊','Bedroom_A':'主卧'}
def pct(x):return f'{100*x:.1f}%'
page(1,'全屋无主灯：带约束找最优','正常与低顶深墙、双人岛台和六人餐桌共同约束，统一比较十套候选。')
tx(43,687,'优先至少达到各项目标的同一个比例，再把总出光量压低。',12)
tx(43,665,'目标比例是最弱项的达成比，不是达标房间的百分比，也不是施工合规。',10)
for x,t in [(43,'候选设计'),(292,'最弱项比例'),(422,'模拟总出光量')]:tx(x,630,t)
for i,(k,x) in enumerate(sorted(res['data'].items(),key=lambda p:(-p[1]['alpha'],p[1]['lumen']))):
 y=605-25*i
 if k==w:
  c.setFillColor(HexColor('#e2f3ef'));c.roundRect(37,y-8,516,22,4,stroke=0,fill=1)
 tx(43,y,names[k],10)
 tx(292,y,pct(x['alpha']),10)
 tx(422,y,f'{x["lumen"]:,.0f} lm',10)
tx(43,336,'优选布灯：'+names[w],14,'#10454a')
pars=('本轮固定建筑与家具、无主灯和独立夜灯回路，只动候选灯位、额定光量和日常调光。每套候选逐一求线性优化，并保留原始约束与数值对偶证书。照度采用正常与低顶深墙上相同调光，双人条件专门校验水槽与岛台。'
'\n硬约束避免用书桌、镜前和下厨余量换取全屋评分。最暗一成点的平均值比看一个 P10 分位点更不容易掩盖暗角。洗衣机后的服务窄缝仍在模型里，但不是使用面；只用机前 24 点约束日常工作。'
'\n总出光量不是瓦数。不同灯具、墙材、窗帘、家具和人眼反光会改变实房结果。没有改仓库、下单或出施工图。')
par(301,pars,lead=18)
c.showPage()
page(2,'关键测点复算与取舍','使用不同求解器独立追踪，不把求解矩阵预测当实测。')
for x,t in [(43,'压力情形 / 工作面'),(259,'L04 平均 / 最低 lx'),(433,'L05 平均 / 最低 lx')]:tx(x,688,t)
parts=[('low','Bedroom_D','general','客房一般面'),('low','Bedroom_B','desk_child','儿童桌'),('low','Study','desk_study','共享书桌'),('low','Kitchen','desk_sink','厨房水槽'),('dual','C_Prep_Dining','island_dense','双人遮挡全岛台'),('dual','C_Prep_Dining','island_sink_dense','双人遮挡岛台水槽'),('low','Bath_A','mirror_A_dense','主卫人脸垂直面'),('low','Bath_Public','mirror_P_dense','公卫人脸垂直面'),('six','C_Prep_Dining','desk_dining6','六人餐桌')]
for i,(sc,r,p,t) in enumerate(parts):
 y=655-26*i;tx(43,y,t,10)
 for n,x in [('base',259),('optimized',433)]:
  d=values[n,sc,r,p];tx(x,y,f'{float(d["mean"]):.1f} / {float(d["min"]):.1f}',10)
tx(43,407,'当前限制与现场验证',14,'#10454a')
bounds='；'.join(labels.get(x.split('/')[1],x.split('/')[1])+' '+('最暗一成' if x.endswith('tail') else '平均') for x in best['limiting_constraints'] if '/' in x) or '达到目标上限，继续加光不是本轮目标'
par(378,f'优化矩阵内限制优选方案的是：{bounds}。判定适用于这十套布局及其输出边界，不能外推为任意灯位、任意灯具或真实住家全局最优。施工前需复核完成面净高、位置、灯具配光和稳定最低档；客房看衣柜开门与两端暗位，岛台保留双人操作样板。\n公卫镜灯仍沿用上一轮修正：南灯研究坐标 y=1400 mm，成品墙面净宽、柜门和支架不碰后才定孔。观影和夜间保留原方案，未将模型预测的调光占比当作开关设置。',lead=19)
c.showPage()
page(3,'灯位修改与交付边界','R10.5 坐标，X 向东、Y 向北、Z 自完成地面，毫米。')
if w=='mixWide':
 tx(43,684,'客房仍用三处，不加中心主灯',14,'#10454a')
 par(656,'客房三处（X,Y）：(730,−4330)、(3060,−3470)、(3060,−5920)。后两处照顾衣柜两端，同组设计满输出 2,958 lm，与初版 2,550 lm 不同。2.80 m 名义顶下出光面约 2.70 m；低顶测试随之降低。位置不是钻孔单。',lead=19)
 tx(43,558,'书桌单独调光，不凭全屋平均照度',14,'#10454a')
 par(531,'儿童桌和共享桌两组分别预留 1,000/1,300 lm 总额定输出，配光形状仍是原近似。正式选型请取得实际 IES、测桌面照度与眩光，不按瓦数代换。书房基础照明使用均布坐标，完整回路、点位和输出见复算包。',lead=19)
 tx(43,433,'岛台和镜前保留独立回路',14,'#10454a')
 par(406,'岛台仍为两条近顶线灯，研究中心 X=2690/3510、Y=−575。求解档位是整体工作场景，不等于每次经过都要全屋同开。厨房基础组若在合用场景被分配到零，仍要保留回路，作为关闭台面灯时的单独入口照明。夜灯、观影、床头阅读保持各自控制。',lead=19)
tx(43,304,'复核顺序',14,'#10454a')
par(278,'先量天花完成面和柜体位置，再以同点位、同出光量复测客房两个暗端、书桌、水槽和镜前。现场暗区、视觉不适或调光不稳都可以否决矩阵结果。模型中眼位照度代理不是眩光指标。高精度复查餐桌和两书桌达到设定值；另一档射线设置分别约 199.6、499.6、499.3 lx，说明没有可直接施工的余量。',lead=19)
c.showPage();c.save();print(pd)
