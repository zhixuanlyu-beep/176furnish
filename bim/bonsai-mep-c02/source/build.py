"""Build typed IFC4 coordination systems on an immutable R10.5 C01 source."""
import argparse, collections, csv, hashlib, json, math, uuid, sys
from pathlib import Path
import numpy as np
import ifcopenshell as I
from ifcopenshell import guid
from ifcopenshell.util import placement
from design import *
arg=argparse.ArgumentParser()
arg.add_argument('base',type=Path); arg.add_argument('output',type=Path)
opts=arg.parse_args(); base=opts.base; out=opts.output
out.mkdir(exist_ok=True,parents=True)
f=I.open(str(base)); orig_names={x.Name:x for x in f.by_type('IfcElement')}
original_data={o.id():str(o) for o in f}
unit=f.by_type('IfcProject')[0].UnitsInContext
assert unit.Units[0].Prefix=='MILLI'
level=f.by_type('IfcBuildingStorey')[0]
body=next(x for x in f.by_type('IfcGeometricRepresentationSubContext') if x.ContextIdentifier=='Body')
orig_place=placement.get_local_placement(level.ObjectPlacement)
assert np.max(abs(orig_place-np.eye(4)))<1e-9
f.header.file_name.name='176furnish-R105-C01-MEP-C02.ifc'
f.header.file_name.time_stamp='2026-12-14T13:12:02+08:00'
f.header.file_name.originating_system='IfcOpenShell 0.9.0.post1 | 176furnish MEP coordination'
f.header.file_description.description=('176furnish R10.5 C01 MEP-C02: concept coordination only, not for construction',)
def uid(label):
    return guid.compress(uuid.uuid5(uuid.NAMESPACE_DNS,'176furnish-mep-c02:'+label).hex)
def new(typ,label,**kw):
    return f.create_entity(typ,GlobalId=uid(typ+label),**kw)
def pt(x):return f.create_entity('IfcCartesianPoint',Coordinates=tuple(float(v) for v in x))
def direction(x):return f.create_entity('IfcDirection',DirectionRatios=tuple(float(v) for v in x))
zz=direction((0,0,1)); xx=direction((1,0,0)); orig=pt((0,0,0))
a0=f.create_entity('IfcAxis2Placement3D',Location=orig,Axis=zz,RefDirection=xx)
def pl(pos,axis=None,along=None,parent=level.ObjectPlacement):
    a=f.create_entity('IfcAxis2Placement3D',Location=pt(pos),Axis=direction(axis) if axis is not None else zz,RefDirection=direction(along) if along is not None else xx)
    return f.create_entity('IfcLocalPlacement',PlacementRelTo=parent,RelativePlacement=a)
styles={}
def style(color,t=0):
    key=(color,t)
    if key in styles:return styles[key]
    rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    c=f.create_entity('IfcColourRgb',Name=color,Red=rgb[0],Green=rgb[1],Blue=rgb[2])
    shading=f.create_entity('IfcSurfaceStyleShading',SurfaceColour=c,Transparency=t)
    st=f.create_entity('IfcSurfaceStyle',Name='MEP '+color,Side='BOTH',Styles=(shading,))
    styles[key]=st
    return st
def geometry(size,depth,shape,color,t=0):
    if shape=='c':
        profile=f.create_entity('IfcCircleProfileDef',ProfileType='AREA',Radius=float(size)/2)
    else:
        u,v=(size,size) if isinstance(size,(int,float)) else size
        profile=f.create_entity('IfcRectangleProfileDef',ProfileType='AREA',XDim=float(u),YDim=float(v))
    solid=f.create_entity('IfcExtrudedAreaSolid',SweptArea=profile,Position=a0,ExtrudedDirection=zz,Depth=float(depth))
    f.create_entity('IfcStyledItem',Item=solid,Styles=(style(color,t),))
    rep=f.create_entity('IfcShapeRepresentation',ContextOfItems=body,RepresentationIdentifier='Body',RepresentationType='SweptSolid',Items=(solid,))
    return f.create_entity('IfcProductDefinitionShape',Representations=(rep,))
def prod(typ,label,name,color,p,size=50,depth=42,shape='r',axis=None,along=None,pred='NOTDEFINED',trans=0,desc=''):
    return new(typ,label,Name=name,Tag=label,Description=desc,PredefinedType=pred,ObjectPlacement=pl(p,axis,along),Representation=geometry(size,depth,shape,color,trans))
def prop(p,name,keyval):
    kv=[]
    for k,v in keyval.items():
        if v is None or v=='': continue
        tv, val= ('IfcBoolean',v) if isinstance(v,bool) else ('IfcInteger',v) if type(v)==int else ('IfcReal',float(v)) if isinstance(v,(int,float)) else ('IfcText',str(v))
        kv.append(f.create_entity('IfcPropertySingleValue',Name=k,NominalValue=f.create_entity(tv,val)))
    ps=new('IfcPropertySet',p.GlobalId+name,Name=name,HasProperties=kv)
    new('IfcRelDefinesByProperties',p.GlobalId+name,RelatedObjects=[p],RelatingPropertyDefinition=ps)
types=I.ifcopenshell_wrapper.schema_by_name('IFC4')
allowed=set(types.declaration_by_name('IfcDistributionSystemEnum').enumeration_items())
for k,sy in systems.items(): assert sy['type'] in allowed,(k,sy['type'])
model_sys={}
for k,sy in systems.items():
    model_sys[k]=new('IfcDistributionCircuit' if k in circs else 'IfcDistributionSystem',k,Name=k+' '+sy['name'],LongName=sy['name'],PredefinedType=sy['type'])
members=collections.defaultdict(dict)
new_elements={}; port_map=collections.defaultdict(list); port_coords={}; port_pairs=[]
def member(s,*ps):
    for p in ps: members[s][p.id()]=p
def port(what,key,p,role,s,axis=None):
    M=np.linalg.inv(placement.get_local_placement(what.ObjectPlacement))
    local=(M @ np.r_[p,1])[:3]
    rel_axis=(M[:3,:3] @ np.asarray(axis)) if axis is not None else None
    ref=None if rel_axis is None else basis(rel_axis)
    label=what.GlobalId+':'+key
    q=new('IfcDistributionPort',label,Name=key,FlowDirection=role,ObjectPlacement=pl(local,rel_axis,ref,parent=what.ObjectPlacement),SystemType=systems[s]['type'])
    port_map[what].append(q); port_coords[q.id()]=list(p)
    return q
def link(a,b):
    dist=math.dist(port_coords[a.id()],port_coords[b.id()])
    assert dist<1e-6
    new('IfcRelConnectsPorts',a.GlobalId+':'+b.GlobalId,RelatingPort=a,RelatedPort=b)
    port_pairs.append((a.GlobalId,b.GlobalId))
def basis(v):
    u=np.array([0.,0,1]) if abs(v[2])<.9 else np.array([1.,0,0])
    w=np.cross(u,v); return w / np.linalg.norm(w)
def add(p):new_elements[p.id()]=p;return p
board=add(prod('IfcElectricDistributionBoard','DB1','DB1 户内强电箱 | 位置及进线待核','#36485e',(-3110,1310,1410),(400,110),610,desc='可检修候选；不在柜内封死；上级供电和接地未验证'))
prop(board,'MEP_DesignStatus',{'Status':'概念协调，非施工','Supply':'核实相数、总开关、容量及接地型式','Position':'入户干区，最终应实测原箱、可检修前距与既有进线','Protection':'逐回路复核短路、过载、漏电、接地、压降及选择性'})
node_product={}
hrv=None
for key,v in nodes.items():
    k=v['kind']; s=v['sys']; color=systems[s]['color']; p=np.array(v['xyz'],dtype=float)
    cls='IfcJunctionBox'; d=24; size=26; trans=0; pred='NOTDEFINED'
    if s in circs or s in ('NET','CTL','EQ'): pass
    elif systems[s]['shape']=='DUCT':cls='IfcDuctFitting';size=65;d=24;pred='JUNCTION'
    else: cls='IfcPipeFitting';size=50 if s=='SW' else 32;d=26;pred='JUNCTION'
    if k=='BOARDPORT':
        node_product[key]=board;member(s,board);continue
    if k=='FIX' and v['host'] in orig_names and orig_names[v['host']].is_a('IfcDistributionElement'):
        q=orig_names[v['host']];node_product[key]=q;member(s,q);continue
    if k=='BEND':cls='IfcCableCarrierFitting';size=22;d=20;pred='BEND'
    if k=='OUT': cls='IfcOutlet'; size=(82,30);d=75
    if k=='SW': cls='IfcSwitchingDevice';size=(86,34);d=76
    if k=='LIGHT' and key.endswith('-LR-01') and 'floor_lamp' in orig_names:
        q=orig_names['floor_lamp'];node_product[key]=q;member(s,q);continue
    if k=='LIGHT':cls='IfcLightFixture';size=18;d=12
    if k=='FIX':cls='IfcFlowTerminal';size=42;d=36;pred=None
    if k=='BOUND':cls='IfcBuildingElementProxy';size=68;d=65;pred='NOTDEFINED';trans=.35
    if k=='CLEAN':cls='IfcPipeFitting';size=67;d=34;pred='JUNCTION'
    if k=='TRAP':cls='IfcPipeFitting';size=57;d=30;pred='NOTDEFINED'
    if k=='VALVE':cls='IfcValve';size=52;d=38;pred='ISOLATING'
    if k=='AIR':cls='IfcAirTerminal';size=(165,98);d=32;pred='GRILLE'
    if k=='FAN':cls='IfcAirToAirHeatRecovery' if s in ('FA','EA') else 'IfcFan';size=(210,160);d=115;pred='NOTDEFINED';trans=.3
    if k=='AC':cls='IfcUnitaryEquipment';size=(180,100);d=80;pred='AIRCONDITIONINGUNIT';trans=.25
    if k=='NETCAB':cls='IfcCommunicationsAppliance';size=(285,115);d=360;pred='NOTDEFINED';trans=.1
    if k=='BOUND':# actual IFC distribution port must nest under distribution element, so use loadable pipe/duct fitting or junction box to mark boundary.
        cls='IfcDuctFitting' if systems[s]['shape']=='DUCT' else 'IfcPipeFitting' if systems[s]['shape']=='PIPE' else 'IfcJunctionBox'
    if pred is None: # abstract parent avoided
        cls='IfcSanitaryTerminal';pred='NOTDEFINED'
    if key in ('FA-HRV','EA-HRV') and hrv is not None:
        node_product[key]=hrv;member(s,hrv);continue
    if key in ('FA-HRV','EA-HRV'):
        q=add(prod('IfcAirToAirHeatRecovery','HRV1','HRV1 独立全热换气机（包络和检修方向待厂家）','#427d56',(3650,1000,2420),(430,420),250,pred='NOTDEFINED',trans=.35))
        hrv=q; node_product[key]=q;member(s,q)
        prop(q,'MEP_Coordination',{'System':'FA + EA','DesignStatus':'一台主机，四气路分别标注；非选型包络','Filtration':'核过滤阻力、控制、朝阳冬季防冻及维修通道','Airflow':'90/150 m³/h 为项目对照工况，不是调试结果'})
        continue
    q=add(prod(cls,key,key+' '+v['name'],color,(p[0],p[1],p[2]-d/2),size,d,'c' if k=='LIGHT' else 'r',pred=pred,trans=trans,desc=v['status']))
    node_product[key]=q;member(s,q)
    prop(q,'MEP_Coordination',{'System':s,'PointId':key,'Room':v['room'],'DesignStatus':v['status'],
        'NominalX_mm':p[0],'NominalY_mm':p[1],'NominalZ_mm':p[2],'HostReference':v['host'],
        'LightingControlGroup':v.get('lighting_group'),'ShapeAsEnvelopeNotProduct':True})
segments=[]
for E in edges:
    s=E['sys']; sy=systems[s]; points=E['pts']; pieces=[]
    tp={'PIPE':('IfcPipeSegment','RIGIDSEGMENT','IfcPipeFitting'),'DUCT':('IfcDuctSegment','RIGIDSEGMENT','IfcDuctFitting'),'CONDUIT':('IfcCableCarrierSegment','CONDUITSEGMENT','IfcCableCarrierFitting')}[sy['shape']]
    for j,(a,b) in enumerate(zip(points,points[1:]),1):
        ll=math.dist(a,b); v=(np.array(b,dtype=float)-a)/ll
        uidpart=f'{E["id"]}.{j}'
        q=add(prod(tp[0],uidpart,uidpart+' '+sy['name'],sy['color'],a,E['size'],ll,'c' if sy['shape']=='PIPE' else 'r',v,basis(v),tp[1],.18 if '条件' in E['status'] else 0,desc=E['note']))
        member(s,q)
        drop=a[2]-b[2]; lh=math.hypot(a[0]-b[0],a[1]-b[1])
        slope=drop/lh*100 if lh else None
        prop(q,'MEP_Coordination',{'System':s,'Route':E['id'],'DesignStatus':E['status'],'Length_mm':ll,'Envelope_mm':E['size'],
              'Drop_mm':drop if s in ('SW','CD') else None,'Slope_pct_geometric_only':slope if s in ('SW','CD') else None,
              'StartZ_mm':a[2],'EndZ_mm':b[2],'Note':E['note'],'A':E['a'],'B':E['b']})
        seg=dict(id=uidpart,sys=s,edge=E['id'],i=j,a=a,b=b,d=E['size'],status=E['status'],length=round(ll,3),ifc_guid=q.GlobalId)
        segments.append(seg)
        p1=port(q,'IN',a,'SINK',s,-v);p2=port(q,'OUT',b,'SOURCE',s,v);pieces.append((p1,p2))
    pp=node_product[E['a']]; qq=node_product[E['b']]
    link(port(pp,E['id']+'-out',points[0],'SOURCE',s),pieces[0][0])
    for j in range(len(pieces)-1):
        vertex=points[j+1]; fid=f'{E["id"]}-B{j+1}'; sz=E['size']
        bend=add(prod(tp[2],fid,fid+' 弯头空间占位',sy['color'],(vertex[0],vertex[1],vertex[2]-sz*.33),sz,sz*.66,'c',pred='BEND',desc='接头协调包络；弯曲半径、翻边与厂家尺寸待定'))
        member(s,bend)
        link(pieces[j][1],port(bend,'IN',vertex,'SINK',s));link(port(bend,'OUT',vertex,'SOURCE',s),pieces[j+1][0])
    link(pieces[-1][1],port(qq,E['id']+'-in',points[-1],'SINK',s))
for elem,ports in port_map.items(): new('IfcRelNests',elem.GlobalId,RelatingObject=elem,RelatedObjects=ports)
for sid,sys_ in model_sys.items():
    if members[sid]:
        new('IfcRelAssignsToGroup',sid,RelatedObjects=list(members[sid].values()),RelatingGroup=sys_)
        new('IfcRelServicesBuildings',sid,RelatingSystem=sys_,RelatedBuildings=[f.by_type('IfcBuilding')[0]])
for tag,room,xyz,desc in special:
    x,y,z=xyz
    cls='IfcSensor' if tag.startswith('V-LEAK') else 'IfcBuildingElementProxy'
    marker=add(prod(cls,tag,tag+' '+desc,'#e5a330',(x,y,z),48,48,trans=.35,desc='现场确认标记，不是已安装设施'))
    prop(marker,'MEP_FieldHold',{'Room':room,'Hold':desc,'Installable':False})
new('IfcRelContainedInSpatialStructure','MEP-spatial',RelatedElements=list(new_elements.values()),RelatingStructure=level)
assert all(str(f.by_id(i))==raw for i,raw in original_data.items())
target=out/'176furnish-R105-C01-MEP-C02.ifc'
f.write(str(target))
smeta={k:{**v,'ifc_guid':model_sys[k].GlobalId} for k,v in systems.items()}
(out/'coordination.json').write_text(json.dumps(dict(systems=smeta,nodes=nodes,edges=edges,segments=segments,special=special,circuits=circs,
    logical_edges=logical_edges,light_source=lighting_file.name,baseline_sha256=hashlib.sha256(base.read_bytes()).hexdigest(),counts=dict(nodes=len(nodes),edges=len(edges),
    segments=len(segments),new_elements=len(new_elements),ports=sum(map(len,port_map.values())),
    connections=len(port_pairs),immutable_instances=len(original_data))),ensure_ascii=False,indent=1))
print(len(nodes),len(segments),len(new_elements),len(port_pairs),target.stat().st_size)
