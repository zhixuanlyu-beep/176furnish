import hashlib, json, sys, html
from pathlib import Path
src,output=map(Path,sys.argv[1:])
assert hashlib.sha256(src.read_bytes()).hexdigest() in {'6f829616d12784ddb3e6509442221c031b2dca5fa51ae6bd064fd5b103b23a46','43d05041bb114d46940afd5bd437956f020de4da9d7da26662963cc46629ba45'}, 'wrong source layout'
d=json.loads(src.read_text())
O=[]
def out(x): O.append(x)
def rect(x,y,w,h,fill,stroke='none',sw=1,rx=0):
 out(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
def txt(x,y,t,sz=17,c='#152b37',bold=False,center=False):
 out(f'<text x="{x:.2f}" y="{y:.2f}" fill="{c}" font-size="{sz}" font-weight="{700 if bold else 400}" text-anchor="{"middle" if center else "start"}">{html.escape(t)}</text>')
scale=.0455
def xy(x,y): return 115+(x+4400)*scale, 147+(10300-y)*scale
def box(b,fill,stroke='none',sw=1,rx=0):
 x,y,w,h=b; x,y=xy(x,y+h);rect(x,y,w*scale,h*scale,fill,stroke,sw,rx)
def line(x1,y1,x2,y2,c='#607680',sw=2):
 out(f'<path d="M{x1:.2f},{y1:.2f} L{x2:.2f},{y2:.2f}" stroke="{c}" stroke-width="{sw}" fill="none"/>')
out('<svg xmlns="http://www.w3.org/2000/svg" width="1180" height="1050" viewBox="0 0 1180 1050" font-family="Noto Sans CJK SC, Microsoft YaHei, sans-serif">')
rect(0,0,1180,1050,'#f4f7f7')
txt(54,57,'176furnish  /  全屋布局导览',34,bold=True)
txt(56,92,'R10.5 · C01 四座方案  |  概念协调模型  |  北向朝上',17,'#42606b')
rect(48,120,675,871,'#ffffff','#dfe8e9',1,14)
rect(744,120,387,871,'#ffffff','#dfe8e9',1,14)
for k,bs in d['rooms'].items():
 for b in bs: box(b, '#e9f4ee' if k.startswith('Balcony') else '#e8f1f4' if k.startswith('Bath') or k=='Kitchen' else '#f2f0e8')
for b in d['walls'].values(): box(b,'#344b55')
for o in d['openings'].values():
 kind=o['kind'];b=o['box']
 if 'window' in kind or 'bay' in kind: box(b,'#91c7d3','#4c8999',.7)
 elif kind in ('door','removed_door','connected','double_glass_door'): box(b,'#f2f0e8')
for a in d['doors'].values():
 if a.get('open_box'): box(a['open_box'],'#b78e64','#755b45',.55)
for k,a in d['furniture'].items():
 if k=='table6' or k.startswith('chair6_'):continue
 b=list(a['box'])
 if k=='child_chair': b[0]-=20
 kind=a['kind']
 fill=('#c79869' if kind in ('cabinet','wardrobe','table','desk','shelf') else '#b1c7bb' if kind in ('bed','sofa','chair') else '#b2c7cb')
 box(b,fill,'#71868b' if k!='child_chair' else '#ca6735',.8,2)
labels={
 'Bedroom_A':('主卧 A',2880,7050),'Bath_A':('主卫',410,9360),'Bedroom_B':('卧室 B',2640,4335),
 'Study':('家庭厅 / 书房',-1870,5000),'Hall':('玄关',-3350,2145),'Bath_Public':('公卫',485,1840),
 'Kitchen':('厨房',3050,945),'Living':('客厅',-2900,-1700),'C_Prep_Dining':('餐区',1700,-2150),
 'Bedroom_D':('卧室 D',1910,-5780),'Balcony_A':('休闲阳台',-2750,-5860),'Balcony_B':('生活阳台',4550,980)}
for _,(t,x,y) in labels.items():
 xx,yy=xy(x,y); txt(xx,yy,t,13,'#203b48',True,True)
for i,x,y in [(1,3685,3230),(2,2560,-760),(3,-3650,2450)]:
 xx,yy=xy(x,y);out(f'<circle cx="{xx}" cy="{yy}" r="11" fill="#aa4f27" stroke="white" stroke-width="1.5"/>');txt(xx,yy+4,str(i),12,'#ffffff',True,True)
line(103,218,103,173);line(103,173,96,186);line(103,173,110,186);txt(103,163,'N',15,center=True,bold=True)
line(77,953,168,953,'#486977',2);line(77,948,77,959);line(122.5,948,122.5,959);line(168,948,168,959)
for x,t in [(77,'0'),(122.5,'1 m'),(168,'2 m')]: txt(x,977,t,12,'#42606b',center=True)
txt(769,165,'全屋导航',26,bold=True)
def block(y,n,title,ls):
 out(f'<circle cx="785" cy="{y-8}" r="13" fill="#aa4f27"/>');txt(785,y-3,str(n),14,'#ffffff',True,True)
 txt(806,y,title,20,bold=True)
 for i,t in enumerate(ls):txt(772,y+35+25*i,t,15,'#42606b')
block(218,1,'卧室 B：书椅与桌腿',['C01 仅将收纳态书椅西移 20 mm。','实物椅脚、桌腿公差仍需复测。'])
block(344,2,'餐区：用餐与操作',['四座为主方案，六座另有模型。','对比时逐一检查餐椅拉出、柜门、','设备取物与岛台通道。'])
block(494,3,'玄关：检查完整通行线',['从入户门一路检查至洗烘位，','不能只量某一段缝宽。'])
line(769,598,1105,598,'#dce6e7',1)
txt(769,633,'图例',20,bold=True)
for i,(c,t) in enumerate([('#344b55','墙体'),('#91c7d3','玻璃 / 窗'),('#b78e64','开启态门扇示意'),('#b1c7bb','软装 / 床椅'),('#c79869','柜台 / 桌')]):
 yy=662+34*i;rect(771,yy-12,19,15,c,'#71868b',.5,2);txt(805,yy,t,15,'#42606b')
line(769,830,1105,830,'#dce6e7',1)
txt(769,863,'这不是施工图',20,bold=True)
for i,t in enumerate(['本图为同源平面导览，不是软件截图。','柜体、设备、材料和标高以实测及','最终选型为准；三维几何见 IFC。']): txt(769,899+24*i,t,15,'#42606b')
txt(57,1022,'几何依据：项目 R10.5 layout.json；已标注 C01 书椅修正。家具显示概念外包络，不显示灯光或暖通。',14,'#42606b')
out('</svg>')
output.write_text('\n'.join(O))
