"""Withdraws no issue; produces fixed, bounded model geometry witnesses."""
import argparse,csv,json,math,hashlib
from pathlib import Path
import numpy as np
import ifcopenshell
import ifcopenshell.geom as geom
from shapely.geometry import Point,box
from shapely.ops import unary_union

here=Path(__file__).resolve().parent
root=here.parents[2]
bim=root/'bim'
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,default=here/'witnesses.json')
a=parser.parse_args()
c=bim/'bimcraft-b01'; i=bim/'integrated'
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
p=c/'176furnish-B01-coordination.ifc'
sha=hashlib.sha256(p.read_bytes()).hexdigest()
assert sha==read(c/'verification-B01.json')['ifc_output_sha256']
IFC=ifcopenshell.open(str(p))
elts={e.Tag:e for e in IFC.by_type('IfcElement') if getattr(e,'Tag',None)}
settings=geom.settings();settings.set('use-world-coords',True)
def bounds(name):
    el=elts[name]
    s=geom.create_shape(settings,el)
    xy=np.array(s.geometry.verts).reshape(-1,3)*1000
    return np.r_[xy.min(0),xy.max(0)]
def rect(b):return box(*b[:2],*b[3:5])
def rounded(a):return [float(round(x,4)) for x in a]
route=read(i/'routes-B01.json')
P=route['laundry']['4']['waypoints_mm']
assert P[0]==[4500,875] and P[1]==[2600,875]
assert route['laundry']['6']['waypoints_mm']==P
def disk(dx,dy=0,w=620):
    x,y=np.array(P[0])+np.array([dx,dy]);h=w/2
    return box(x-h,y-h,x+h,y+h)
walls=read(i/'layout-integrated.json')['walls']
wallsh={n:box(x,y,x+w,y+h) for n,(x,y,w,h) in walls.items()}
def nearest(x,y):
    d,k=min((v.distance(Point(x,y)),n) for n,v in wallsh.items())
    return {'name':k,'center_plan_distance_mm':round(d,4)}
tags=['CW-0022.1','L03-S0507.1','L03-LT-AN-01','family_entry_header','FA-0086.1','EA-0098.1']
b={n:bounds(n) for n in tags}
cold=rect(b[tags[0]]); assert math.isclose(disk(0).intersection(cold).area,13950)
m=[]
for dx in (0,10,22.5,23,50):
    q=disk(-dx)
    m.append({'west_of_original_start_mm':dx,'plan_overlap_mm2':round(q.intersection(cold).area,4),'plan_gap_to_this_AABB_mm':round(q.distance(cold),4)})
def seg(u,v,w=620):
    h=w/2
    assert u[0]==v[0] or u[1]==v[1]
    return box(min(u[0],v[0])-h,min(u[1],v[1])-h,max(u[0],v[0])+h,max(u[1],v[1])+h)
sweep=unary_union([seg(u,v) for u,v in zip(P,P[1:])])
assert math.isclose(sweep.intersection(rect(b[tags[1]])).area,400)
assert sweep.intersection(rect(b[tags[2]])).area>0
def intersection3(a,b):
    return np.maximum(np.minimum(a[3:],b[3:])-np.maximum(a[:3],b[:3]),0)
joint=intersection3(b[tags[4]],b[tags[5]])
assert np.allclose(joint,[185,1980,155],rtol=0,atol=.0001)
anchor={
 'base_ifc_sha256':sha,
 'basis':'B01 model; measured boxes not yet supplied; no drawing set released for construction',
 'field_points':{
 'P1':{'label':'洗烘固定取篮点','plan_reference_mm':P[0],
       'existing_tag':tags[0],'cold_AABB_mm':rounded(b[tags[0]]),
       'nearest_nominal_wall':nearest(4800,875),
       'sample_only_local_pickup_motion':m,
       'measure':'带载篮外宽/外深、实际提手与篮底/顶高、能站和拿篮的位置，以及冷水现装外包络（包含配件和护罩）。在未确认点位前不要求把起点西移。'},
 'P2':{'label':'主卧交接段低位参考点和竖管','plan_reference_mm':[-20,6850],
       'conduit_tag':tags[1],'optical_reference_tag':tags[2],
       'conduit_plan_hit_mm2':round(sweep.intersection(rect(b[tags[1]])).area,4),
       'nearest_nominal_wall':nearest(-20,6850),
       'measure':'以墙面、柜面或合法独立构造为准，记录真实垂直件的位置和突出量、光学参考是否对应实体灯具；不可默认藏在图中墙内。'},
 'P3':{'label':'家庭厅门楣与送回风','cut_Y_mm':2784,'model_tags':tags[3:],
       'duct_geom_overlap_xyz_mm':rounded(joint),
       'measure':'实测梁底、吊顶底和既有合法穿越位置；记录保温后的设备/管件圆角与检修空间。未经批准不得打梁或移动管路。'},
 },
 'world_AABB_xyz_minmax_mm':{n:rounded(q) for n,q in b.items()},
 'limits':['模型筛查不等同已安装障碍','光学参考点不是灯体','只模拟一次提篮局部平移，不能推导整条路线安全','结构、湿区和供配电须由适格人员现场核验'],
}
a.output.write_text(json.dumps(anchor,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('P1, P2, P3 matched pinned IFC; no model changes.')
