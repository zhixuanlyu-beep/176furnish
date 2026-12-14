"""Deterministic technical axonometry and a real section of the B01 IFC. Model read-only."""
from pathlib import Path
from collections import Counter, defaultdict
import argparse,hashlib,json,math
import numpy as np
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Rectangle,Circle
from matplotlib.collections import PolyCollection,LineCollection
from matplotlib.colors import to_rgb
from matplotlib import font_manager
from matplotlib.backends.backend_pdf import PdfPages
import ifcopenshell as IFC
import ifcopenshell.geom as geom
from shapely.geometry import MultiPoint

p=argparse.ArgumentParser()
for name in ['ifc','coordination','layout','font','out']:p.add_argument(name,type=Path)
p.add_argument('--dpi',type=int,default=200)
p.add_argument('--expected-sha',required=True)
p.add_argument('--products',type=int,required=True)
args=p.parse_args(); out=args.out;out.mkdir(exist_ok=True,parents=True)
font_manager.fontManager.addfont(str(args.font))
mpl.rcParams.update({'font.family':font_manager.FontProperties(fname=str(args.font)).get_name(),'pdf.fonttype':42,'axes.unicode_minus':False,'svg.hashsalt':'176furnish-MEP-V01'})
D=json.loads(args.coordination.read_text()); layout=json.loads(args.layout.read_text())
source=hashlib.sha256(args.ifc.read_bytes()).hexdigest()
assert source==args.expected_sha
m=IFC.open(str(args.ifc))
M={e.id():e for e in m.by_type('IfcProduct')}
sysid={s['ifc_guid']:k for k,s in D['systems'].items()}
cat_of={
 **dict.fromkeys(('CW','HW','SW','PW'),'water'),
 **dict.fromkeys(('FA','EA','KE','EXA','EXB','REF','CD'),'air'),
 **dict.fromkeys(('NET','CTL'),'low'),
}
cat_of.update({k:('light' if v[2]=='L' else 'power') for k,v in D['circuits'].items()})
cat_of['EQ']='power'
assign=defaultdict(set)
for rel in m.by_type('IfcRelAssignsToGroup'):
 key=sysid.get(rel.RelatingGroup.GlobalId)
 if key in cat_of:
  for e in rel.RelatedObjects:assign[e.id()].add(key)
setg=geom.settings();setg.set('use-world-coords',True)
it=geom.iterator(setg,m,4)
entries={};assert it.initialize()
grp_priority=('FA','EA','CW','HW','SW','PW','NET','CTL','EQ')
while True:
 s=it.get(); e=M[s.id]
 t=e.is_a(); tag=getattr(e,'Tag','') or (e.Name or '')
 v=np.array(s.geometry.verts).reshape(-1,3); f=np.array(s.geometry.faces).reshape(-1,3)
 if len(v) and len(f):
  if assign[e.id()]:
   opts=assign[e.id()]; key=min(opts,key=lambda k:(0 if tag.startswith(k+'-') else 1,grp_priority.index(k) if k in grp_priority else 100,k))
  elif tag=='DB1':key='BOARD'
  else:key=None
  if key=='BOARD':cat='power'
  elif key:cat=cat_of[key]
  else:cat=t
  entries[e.id()]={'v':v,'f':f,'tag':tag,'cat':cat,'key':key,'type':t,'guid':e.GlobalId}
 if not it.next():break
assert len(entries)==args.products,(len(entries),args.products)
by_tag={a['tag']:a for a in entries.values()}
assert len([v for v in entries.values() if v['type']=='IfcLightFixture' and v['key']])==67
# The original floor lamp is assigned to lighting and counted once.
grp_colors={'water':'#194fc8','air':'#03785f','power':'#b55200','low':'#7d39b1','light':'#ca7210'}
scheme={'CW':'#157ed3','HW':'#eb4a55','SW':'#8e5539','PW':'#af35ac','FA':'#068570','EA':'#8ab454','KE':'#db661b','EXA':'#e4a337','EXB':'#e4a337','REF':'#1178be','CD':'#8a64d3','NET':'#b72f9a','CTL':'#6948bf','EQ':'#46733c','BOARD':'#253044'}
BASE='#152d43'; MUTE='#4f6b7f'; PANEL='#ecf2f5'; BG='#f8fbfd'; ACC='#08796c'; RULE='#d4e1e8'
def poly(ax,p,fc,ec='none',lw=.4,**kw):ax.add_patch(Polygon(p,closed=True,facecolor=fc,edgecolor=ec,lw=lw,**kw))
def rect(x,y,w,h,z):
 return np.array([[x,y,z],[x+w,y,z],[x+w,y+h,z],[x,y+h,z]])
def project(az= -60,el=49):
 t,q=np.deg2rad([az,el])
 normal=np.array([math.cos(t)*math.cos(q),math.sin(t)*math.cos(q),math.sin(q)])
 east=np.array([-math.sin(t),math.cos(t),0.])
 north=np.cross(normal,east)
 return np.stack((east,north,normal),axis=1)
def col(e,allmode):
 k=e['key'];g=e['cat']
 if allmode and g in grp_colors:return grp_colors[g]
 if k in scheme:return scheme[k]
 if g=='light':return '#e67818' if e['type']=='IfcLightFixture' else '#dd9b12'
 if g=='power':
  if k and k[0:2]=='AC':return '#c74438'
  if k and (k.startswith('K') or k.startswith('W') or k.startswith('B')):return '#df7b17'
  return '#b65c22'
 return '#bfd0dc'
def scene(ax, groups, allmode=False, az=-61, el=52):
 P=project(az,el)
 patterns=[]
 for vv in layout['rooms'].values():
  for x,y,w,h in vv:
   a=rect(x/1000,y/1000,w/1000,h/1000,-.025)@P
   poly(ax,a[:,:2],'#e5edf2','#c4d5e0',.36,zorder=1);patterns.extend(a[:,:2])
 # Show low architectural wall footprints, intentionally cut away to expose overhead services.
 for name,q in layout['walls'].items():
  x,y,w,h=[v/1000 for v in q]; low=rect(x,y,w,h,-.02);high=rect(x,y,w,h,.14)
  lo,hi=low@P,high@P
  poly(ax,lo[:,:2],'#d2e0e9',zorder=2)
  for i in range(4):poly(ax,np.array([lo[i],lo[(i+1)%4],hi[(i+1)%4],hi[i]])[:,:2],'#b7cbd8',zorder=2)
  poly(ax,hi[:,:2],'#d4e0e8','#c0d2dc',.24,zorder=2)
 # Render real IFC fixture and furniture meshes, unselected systems fully hidden.
 back=[]; main=[]; n=Counter()
 for e in entries.values():
  g=e['cat'];tag=e['tag']
  if g in groups:
   priority=main; color=col(e,allmode); n[g]+=1
   opacity=0.92 if allmode else .99
  elif g in ('IfcFurniture','IfcSanitaryTerminal','IfcElectricAppliance') and not e['key']:
   priority=back;color='#c7d6e0' if tag not in ('bedD','D_bedside','family_side_table') else '#aad2c8';opacity=.85
  else:continue
  tri=e['v'][e['f']]
  normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
  lens=np.linalg.norm(normal,axis=1)
  selector=lens>1e-10
  tri=tri[selector];normal=normal[selector]/lens[selector,None]
  pts=tri@P
  nl=np.clip(np.abs(normal@np.array([-.45,-.45,math.sqrt(.595)])),0,1)
  shade=(.60+.40*nl) if priority is main else (.83+.17*nl)
  rgb=np.clip(shade[:,None]*np.array(to_rgb(color)),0,1)
  rgba=np.c_[rgb,np.full(len(rgb),opacity)]
  priority.append((pts,rgba))
 for items,z in [(back,3),(main,5)]:
  if items:
   ps=np.concatenate([v for v,c in items]);cs=np.concatenate([c for v,c in items]);idx=np.argsort(ps[:,:,2].mean(1),kind='stable')
   artist=PolyCollection(ps[idx,:,:2],facecolors=cs[idx],edgecolors='face',linewidth=.18 if z==5 else .09,antialiaseds=True,zorder=z,rasterized=True)
   ax.add_collection(artist)
 g=np.asarray(patterns);lo=g.min(0);hi=g.max(0)
 ax.set_xlim(lo[0]-.75,hi[0]+.65);ax.set_ylim(lo[1]-.75,hi[1]+2.40);ax.set_aspect('equal');ax.axis('off')
 assert all(n[x]>0 for x in groups)
 return P,n
def label(ax,P,num,tag,delta):
 if tag in by_tag:point=by_tag[tag]['v'].mean(0)
 else:point=np.array(D['nodes'][tag]['xyz'])/1000
 a=(point@P)[:2]
 b=a+np.array(delta)
 ax.plot([a[0],b[0]],[a[1],b[1]],color='#466279',lw=.82,zorder=8)
 ax.scatter([a[0]],[a[1]],s=20,fc='white',ec='#466279',lw=.9,zorder=9)
 ax.text(*b,str(num),fontsize=9,weight='bold',ha='center',va='center',color='white',bbox={'boxstyle':'circle,pad=.25','facecolor':BASE,'edgecolor':'white','lw':.65},zorder=10)
def base(num,title,subtitle):
 fig=plt.figure(figsize=(16,10),facecolor=BG)
 fig.text(.039,.95,'176furnish  /  D01 联合机电  /  V02',color=ACC,fontsize=13)
 fig.text(.037,.882,title,color=BASE,fontsize=32)
 fig.text(.04,.838,subtitle,color=MUTE,fontsize=11)
 fig.text(.953,.903,num,fontsize=24,ha='right',color=ACC,weight='bold')
 fig.add_artist(LineCollection([[(.04,.102),(.96,.102)]],transform=fig.transFigure,colors=[RULE],linewidths=1))
 fig.text(.04,.065,'D01 协调 IFC  ·  基线 ea4219b  ·  设计预留，非已安装  ·  不用于施工、开孔或选型',color=MUTE,fontsize=9)
 fig.text(.956,.065,num,ha='right',color=MUTE,fontsize=9)
 return fig
def side(fig,legend,notes,note_roll=None):
 a=fig.add_axes([.743,.166,.22,.595]); a.set_axis_off()
 a.add_patch(Rectangle((0,0),1,1,facecolor=PANEL,edgecolor='none',transform=a.transAxes))
 a.text(.09,.928,'系统图例',color=BASE,fontsize=14,transform=a.transAxes)
 for i,(clr,label) in enumerate(legend):
  y=.857-i*.058
  a.add_patch(Rectangle((.090,y-.012),.095,.019,color=clr,transform=a.transAxes))
  a.text(.225,y,label,fontsize=10.5,va='center',color=BASE,transform=a.transAxes)
 y=.84-len(legend)*.058-.03
 a.plot([.09,.9],[y,y],color=RULE,lw=1,transform=a.transAxes)
 for i,(head,sub) in enumerate(notes):
  yy=y-.062-i*.118
  a.text(.09,yy,head,fontsize=11,color=BASE,weight='bold',transform=a.transAxes)
  a.text(.09,yy-.064,sub,fontsize=9.2,color=MUTE,linespacing=1.4,transform=a.transAxes)
 if note_roll:a.text(.09,.097,note_roll,fontsize=8.7,color=MUTE,linespacing=1.4,transform=a.transAxes)

views=[
 ('01','机电总览','轴测剖切：墙体降为底部投影，露出吊顶以上的预留路由。分系统细节见后页。',('water','air','power','low','light'),True,
  [(grp_colors[k],v) for k,v in [('water','给排水'),('power','强电保护管与配电'),('light','照明与控制入口'),('low','网络与弱电控制'),('air','送排风与空调')]],
  [(1,'DB1',(-1.2,1.3)),(2,'FA-EXT',(1.3,1.4)),(3,'SW-A-OUT',(-.7,.8))],
  [('1  配电箱 DB1','入户干区；上级容量和接地待查。'),('2  进排风预留','洗烘阳台近外墙，不是已定位孔。'),('3  主卫排水','接点、标高和合法支管须实测。')],None),
 ('02','给排水管道','显示冷热水、污废水及基站备用泵排的 IFC 几何。冷凝水见 05。',('water',),False,
  [(scheme[k],v) for k,v in [('CW','生活冷水'),('HW','生活热水'),('SW','生活污废水'),('PW','基站备用泵排')]],
  [(1,'SW-A-OUT',(-.75,1.1)),(2,'SW-B-OUT',(-1.2,-.7)),(3,'SW-W-RB-OUT',(1.0,1.25))],
  [('1  主卫接驳','坑距、污水支管及标高待核。'),('2  客卫接驳','至少保留现状通用退路；不得猜孔位。'),('3  洗烘阳台','基站备用泵排；不能接雨水。')],'岛台沿用干岛台前提，图上旧槽位\n几何不等于预留了上下水。'),
 ('03','强电与配电','显示的是线管、线盒和末端预留，不是单根电线、线芯规格或施工接线图。',('power',),False,
  [('#b65c22','基础强电／一般末端'),('#c74438','空调设备独立电源'),('#df7b17','厨卫与洗烘专用预留'),(scheme['BOARD'],'配电箱'),(scheme['EQ'],'保护接地／等电位')],
  [(1,'DB1',(-1.10,1.40)),(2,'P01-PT-01',(-1.3,-.35)),(3,'EQ-ROOT',(-1.6,-.95))],
  [('1  配电起点','35 条为全项目拟分配回路，\n不是本页判定的已装回路数。'),('2  影音／幕布电源','分开预留电源与数据信号。'),('3  保护接地','电气核实供电、保护及箱体位置。')],None),
 ('04','照明与弱电','显示照明馈线、L06 光学点、网络与调光控制预留；颜色不代表实物。',('light','low'),False,
  [('#e67818','L06 光学参考点'),('#dd9b12','照明馈线／实体控制入口'),(scheme['NET'],'网络／光纤与数据'),(scheme['CTL'],'调光／控制弱电')],
  [(1,'L05-SW-Bedroom_D',(1.3,-.1)),(2,'L01-LT-H-01',(-1.4,1.25)),(3,'NET-PT-09',(-1.75,-.15))],
  [('1  客房开关','位置沿用 C02；核床头可达。'),('2  光学点 L06','67 个参考点、32 个控制组；\n不等同于 67 个可采购灯体。'),('3  入户弱电盒位','面板或线管不能突入实际通道。')],'另有独立观影控制接口预留，不增加\n发光模型；不承诺照度或调光协议。'),
 ('05','新风、排风与空调','新风、厨房油烟、卫浴排气分开显示；冷媒用双管总包络表达。',('air',),False,
  [(scheme[k],v) for k,v in [('FA','独立送风'),('EA','回风／独立排风'),('KE','厨房油烟'),('EXA','两卫独立排气'),('REF','空调冷媒双管包络'),('CD','空调冷凝水')]],
  [(1,'FA-0086.1',(-1.35,1.35)),(2,'KE-SHAFT',(1.30,.8)),(3,'CD-1-OUT',(-.8,-.85))],
  [('1  家庭厅门楣','送回风概念包络冲突，详见 06。'),('2  厨房油烟','独立竖井接口待实测确认。'),('3  冷凝水','不得假设直排雨水或滴落外立面。')],None),
]
counts={}
with PdfPages(out/'176furnish-D01-MEP-V02.pdf',metadata={'Title':'176furnish D01 | 机电渲染 V02','Author':'176furnish','Subject':'设计协调，非施工'}) as pdf:
 for num,title,sub,groups,am,legend,labels,notes,roll in views:
  fig=base(num,title,sub)
  a=fig.add_axes([.012,.126,.716,.681]); P,n=scene(a,groups,am)
  for nn,tag,dd in labels:label(a,P,nn,tag,dd)
  side(fig,legend,notes,roll);counts[num]=dict(n)
  pdf.savefig(fig,dpi=args.dpi)
  fig.savefig(out/f'{num}-{title}.png',dpi=args.dpi,facecolor=BG)
  plt.close(fig)

 # True section at the center of the represented Family Hall header.
 fig=base('06','家庭厅门楣｜IFC 模型剖切','Y = 2784 mm；以 X/Z 画出门楣与送回风管截面。色块相叠表示模型冲突，并非施工允许范围。')
 a=fig.add_axes([.082,.225,.61,.53])
 tags=['family_entry_header','FA-0086.1','EA-0098.1','CW-0062.4']
 section={}
 def slice_at(e,y):
  found=[]
  for tri in e['v'][e['f']]:
   for q,r in zip(tri,np.roll(tri,-1,axis=0)):
    if (q[1]-y)*(r[1]-y)>0:continue
    if abs(q[1]-r[1])<1e-10:continue
    t=(y-q[1])/(r[1]-q[1]); v=q+t*(r-q)
    found.append((round(v[0]*1000,7),round(v[2]*1000,7)))
  if len(found)<3:return None
  g=MultiPoint(found).convex_hull
  return g if g.geom_type=='Polygon' else None
 for tag in tags:
  g=slice_at(by_tag[tag],2.784)
  if g is not None:section[tag]=g
 assert all(k in section for k in tags[:3])
 header,fa,ea=[section[x] for x in tags[:3]]
 clash=fa.intersection(ea);assert abs(clash.area-185*155)<.01,clash.area
 for tag,color in zip(tags,['#c6d4de','#339f8a','#a9ba61','#2276b8']):
  g=section.get(tag)
  if g is not None:poly(a,list(g.exterior.coords),color,BASE if tag==tags[0] else color,.9,alpha=.38 if tag==tags[0] else .73,zorder=2)
 poly(a,list(clash.exterior.coords),'none','#ad3829',.95,hatch='////',zorder=5)
 for ypos,x0,x1,text in [(2530,-1650,-1110,'FA-0086.1  送风'),(2680,-1650,-1060,'EA-0098.1  回／排风')]:
  a.annotate(text,xy=(-1845,ypos),xytext=(x0,ypos+14),fontsize=11,color=BASE,arrowprops={'arrowstyle':'-','color':MUTE,'lw':.6})
 a.annotate('重叠截面 185 × 155 mm',xy=(-1860,2590),xytext=(-2320,2460),ha='left',fontsize=10,color='#9f402a',arrowprops={'arrowstyle':'-','color':'#9f402a','lw':.8})
 if tags[3] in section:
  a.annotate('CW-0062.4  冷水预留',xy=section[tags[3]].centroid.coords[0],xytext=(-2300,2240),fontsize=10,color='#14629a',arrowprops={'arrowstyle':'-','color':'#14629a','lw':.7})
 a.text(-2350,2764,'原门楣模型包络',fontsize=11,color=MUTE)
 a.set(xlim=(-2520,-860),ylim=(1980,2940),xlabel='X / mm',ylabel='Z / mm');a.set_aspect('equal')
 a.set_axisbelow(True);a.grid(alpha=.3,color='#a5bac9')
 for q in a.spines.values():q.set_color(RULE)
 a.tick_params(colors=MUTE,labelsize=8)
 side(fig,[('#c6d4de','原门楣模型包络'),('#339f8a','独立新风送风'),('#a9ba61','回／排风'),('#a84732','送回风重叠截面')],
 [('停工核验，不打梁','先量梁底、吊顶底、已有合法孔洞和\n系统实际尺寸，再决定路由。'),('只解释模型','切片是概念实体，不证明真实结构\n开孔条件，也不是变更施工建议。')], '剖切目的：优先解决实际服务带\n问题，不在图上把冲突隐藏。')
 counts['06']={'tagged_slice_members':list(section),'overlap_xz_area_mm2':round(clash.area,3),'slice_y_mm':2784}
 pdf.savefig(fig,dpi=args.dpi)
 fig.savefig(out/'06-家庭厅门楣剖切.png',dpi=args.dpi,facecolor=BG)
 plt.close(fig)
(out/'渲染核验.json').write_text(json.dumps({'input_ifc_sha256':source,'ifc_products_with_geometry':len(entries),'feature_counts_by_page':counts,
 'limits':'Geometry read from the SHA-pinned coordination IFC. Architectural walls cut to low context in axonometry only; no edits. Candidate geometries, not as built.'},ensure_ascii=False,indent=2)+'\n')
print(counts)
