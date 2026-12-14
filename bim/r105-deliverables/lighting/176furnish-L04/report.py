from pathlib import Path
import csv,json,math
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.colors import HexColor
R=Path('results')
def rows(n):return list(csv.DictReader((R/n).open(encoding='utf-8-sig')))
conf=rows('01_metrics.csv');dots=rows('02_points.csv')
by={(r['case'],r['plane']):r for r in conf}
def m(case,p,*args):
 return ' / '.join(str(round(float(by[case,p][k]))) for k in args)
pd=R/'176furnish-L04-厂家配光验证.pdf'
pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'));f='STSong-Light'
c=canvas.Canvas(str(pd),pagesize=(595.28,841.89));c.setTitle('176furnish R10.5 / L04 Fixture Photometry')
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
 tx(43,802,'176FURNISH    /    R10.5    /    LIGHTING L04',12,'#a6d8d3');tx(43,771,t,26,'#ffffff');tx(43,749,sub,10,'#dbedea')
 tx(43,25,'厂家文件复算；不等于可直接采购或施工。',10,'#5d7579');tx(530,25,f'{n:02}',10,'#5d7579')
def color(v,low=175,hi=410):
 a=min(1,max(0,(v-low)/(hi-low)))
 return HexColor('#%02x%02x%02x'%tuple(int(i+(j-i)*a) for i,j in zip((41,87,167),(248,187,76))))
def heat(case,plane,x,y,w,h):
 a=[r for r in dots if r['case']==case and r['plane']==plane];assert a
 xx=sorted({float(r['x_mm']) for r in a});yy=sorted({float(r['y_mm']) for r in a})
 dx=w/len(xx);dy=h/len(yy)
 for r in a:
  u=xx.index(float(r['x_mm']));v=yy.index(float(r['y_mm']))
  c.setFillColor(color(float(r['lux'])));c.rect(x+u*dx,y+v*dy,dx+.12,dy+.12,stroke=0,fill=1)
 tx(x,y-17,'左：备餐端',9);tx(x+w-43,y-17,'右：水槽端',9)
p='island_dense';s='island_sink_dense'
page(1,'岛台双线灯：厂家配光复核','相同点位、相同夜间背景、三个旧／新对照。')
tx(43,690,'压力条件：净高 2.65 m、墙反射率 0.45、两人分别站水槽和备餐位。')
tx(43,668,'84 个岛台点 + 25 个水槽点；P10 是偏暗的第 10 百分位。单位 lx。')
for x,t in [(43,'布法'),(264,'全台平均 / P10 / 最低'),(460,'水槽最低')]:tx(x,628,t)
for i,(k,t) in enumerate([('I_off','岛台组关闭（背景）'),('I_L02','L02 三只顶灯，模型'),('I_L03','L03 近顶双线灯，模型'),('I_eq','厂家 IES 双线灯，同 2,052 lm'),('I_eq_shiftN','同光量，向北平移 105 mm'),('I_eq_shiftS','同光量，向南平移 105 mm'),('I_rated','厂家 IES 双线灯，约 3,799 lm')],1):
 y=628-27*i
 tx(43,y,t);tx(264,y,m(k+'_dual',p,'mean','p10','min'));tx(460,y,m(k+'_dual',s,'min'))
par(412,'Signify 910505100038 是工业宽束参考，并非装修采购推荐。厂家文件内发光面长 650 mm，灯体图标注 665 mm；模型保留灯底距顶 100 mm。DALI 控制的光通量比例不等于控制器设置百分比。额定档提高了输出，不能证明更高光效或更好的无眩光表现。',n=11)
direct={a['plane']:a for a in rows('04_island_58pct_direct.csv') if a['case']=='dual'}
par(347,f"额定光量的 58%（每段约 1,102 lm）独立重算：全台 P10 {float(direct[p]['p10']):.0f} lx，水槽最低 {float(direct[s]['min']):.0f} lx。仅作为样板起点，不是控制器 58% 档。",n=10)
for x,t in [(43,'L02 三顶灯'),(304,'厂家双线灯，同光通量')]:tx(x,310,t,12)
heat('I_L02_dual',p,43,161,243,124);heat('I_eq_dual',p,305,161,243,124)
for j in range(6):
 value=175+j*47;c.setFillColor(color(value));c.rect(60+j*54,91,54,11,fill=1,stroke=0);tx(60+j*54,76,value,8)
tx(386,78,'lx，跨图同一色阶',9)
c.showPage()
page(2,'镜前双侧灯：把形状和亮度分开','真实光强分布加有限发光面；近距离眩光仍需样板。')
tx(43,687,'低顶深色墙；主卫 60 点、公卫 72 点，脸部高度 1.51–1.78 m。')
for x,t in [(43,'布法'),(260,'主卫：最低 / 最高'),(425,'公卫：最低 / 最高')]:tx(x,640,t)
for i,(k,t) in enumerate([('M_off','镜灯组关闭（背景）'),('M_L02','L02 上方灯，模型'),('M_L03','L03 双侧灯，模型'),('M_eq','厂家双侧 IES，同光量'),('M_rated','厂家双侧 IES，额定档')],1):
 y=640-32*i
 tx(43,y,t);tx(260,y,m(k+'_low_dark','mirror_A_dense','min','max'));tx(425,y,m(k+'_low_dark','mirror_P_dense','min','max'))
par(425,'LEDVANCE 4099854401794 产品页注明不支持调光。最低开关档标称 720 lm（3000 K）或 780 lm（4000 K），仍远高于 L03 每侧 126/136.5 lm 的建模光量。等光量一行只验证光分布，不是它能实际运行的档位。这一款不应直接用作 L03 的镜边灯。\n保留双侧柔光思路，选更低输出且可调、明确允许竖装的薄灯。先核对左右出光、柜门、镜面反光、湿区位置及驱动低档稳定性；本次未测眩光，也未模拟发光面的近场图。\n两份 IES 以厂家编号及 SHA256 固定；10 m 轴向测试误差小于 0.4%。未修改平面布局、全屋原灯光方案或 GitHub。',n=11,lead=19)
c.linkURL('https://www.signify.com/global/prof/indoor-luminaires/waterproof-and-cleanroom/waterproof-luminaires/philips-coreline-waterproof/910505100038_EU/product',(43,113,210,136),relative=0)
tx(43,119,'Signify：岛台参考产品',11,'#10454a')
c.linkURL('https://www.ledvance.com/en-int/professional-lighting/products/luminaires/professional-luminaires/linear-luminaires/mirror-light-with-ip44-protection/mirror-light-with-multi-select-function-and-up-to-130-lmw-c355779?productId=330021',(43,86,245,109),relative=0)
tx(43,92,'LEDVANCE：镜前参考产品与各档光量',11,'#10454a')
c.showPage();c.save()
