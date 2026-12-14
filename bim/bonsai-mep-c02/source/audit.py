"""Independent read-back of the serialized IFC and conservative geometry screens."""
import collections, csv, itertools, json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Polygon, box
from shapely.strtree import STRtree
import ifcopenshell as I
import ifcopenshell.geom as G
import ifcopenshell.validate as V
from ifcopenshell.util.placement import get_local_placement
D=Path(sys.argv[2]); base=I.open(sys.argv[1])
f=I.open(str(next(D.glob('*.ifc'))))
j=json.loads((D/'coordination.json').read_text()); ls=j['segments']; n=j['nodes']; es=j['edges']
cfg=G.settings(); cfg.set('use-world-coords',True)
def writecsv(fn,fields,rows):
    with (D/f'{fn}.csv').open('w',newline='',encoding='utf-8-sig') as of:
        w=csv.DictWriter(of,fields); w.writeheader(); w.writerows(rows)
def bnds(x):
    s=G.create_shape(cfg,x); p=np.asarray(s.geometry.verts).reshape(-1,3)*1000
    assert len(p)>0 and np.isfinite(p).all()
    return p.min(axis=0),p.max(axis=0)
original_equal=all(str(f.by_id(x.id()))==str(x) for x in base)
assert original_equal
logger=V.json_logger()
V.validate(f,logger,express_rules=True)
violations=logger.statements
(D/'ifc-validation.json').write_text(json.dumps(violations,default=str,ensure_ascii=False,indent=1))
roots=f.by_type('IfcRoot'); assert len({x.GlobalId for x in roots})==len(roots)
reps=[x for x in f.by_type('IfcElement')+f.by_type('IfcSpace') if x.Representation]
aabb={}
for p in reps:
    aabb[p.id()]=bnds(p)
cn=f.by_type('IfcRelConnectsPorts')
ports=f.by_type('IfcDistributionPort')
pc={p.id():get_local_placement(p.ObjectPlacement)[:3,3] for p in ports}
worst=max(float(np.linalg.norm(pc[x.RelatingPort.id()]-pc[x.RelatedPort.id()])) for x in cn)
assert worst<=1e-6
assert len(ports)==2*len(cn)
assert all(sum(len(v.RelatedObjects) for v in f.get_inverse(p) if v.is_a('IfcRelNests'))>=1 for p in ports)
# Directed expected service network readability; assert no isolated scheduled branches.
network={}
for sid in j['systems']:
    ns={x['id'] for x in n.values() if x['sys']==sid}; adj=collections.defaultdict(set)
    for x in es:
        if x['sys']!=sid:continue
        adj[x['a']].add(x['b']);adj[x['b']].add(x['a'])
    comps=[]
    while ns:
        seed=min(ns); todo=[seed]; ns.remove(seed); cc=[]
        while todo:
            u=todo.pop();cc.append(u); vs=adj[u]&ns; ns-=vs;todo+=sorted(vs)
        comps.append(sorted(cc))
    network[sid]=[len(x) for x in comps]
    assert all(len(x)>1 for x in comps),(sid,comps)
# Screen route volume against unchanged architectural envelopes. Bounding box is conservative, not a survey.
def padded(lo,hi):
    xy=np.minimum(lo[:2],hi[:2]-.00001); return box(*xy,*hi[:2])
obs=[]
for x in base.by_type('IfcElement'):
    if x.id() not in aabb: continue
    nm=x.Name or ''
    if x.is_a('IfcCovering'): g='吊顶包络'
    elif x.is_a('IfcWall'):g='壁体'
    elif x.is_a('IfcSlab'):g='地面／楼板占位'
    elif x.is_a('IfcDoor') or x.is_a('IfcWindow'):g='门窗'
    elif x.is_a('IfcFurnishingElement') or x.is_a('IfcSanitaryTerminal'):g='家具／洁具'
    elif nm.endswith('_header') or nm.endswith('_sill'):g='门楣／窗台'
    else:continue
    a,b=aabb[x.id()];obs.append((nm,g,a,b))
tree=STRtree([padded(a,b) for _,_,a,b in obs])
class_by={k:v['shape'] for k,v in j['systems'].items()}
def tab(x):
    return '给排水' if x in ('CW','HW','SW','PW','CD') else '暖通' if x in ('KE','FA','EA','EXA','EXB','REF') else '弱电／接地' if x in ('NET','CTL','EQ') else '强电'
clash=[]
for seg in ls:
    p=f.by_guid(seg['ifc_guid']); a,b=aabb[p.id()]
    assert p.Tag==seg['id']
    for ix in tree.query(padded(a,b)):
        nm,g,c,d=obs[ix];lo=np.maximum(a,c);hi=np.minimum(b,d); overlap=hi-lo
        if np.min(overlap)<1: continue
        # Face-to-face axis profile calculation is not universal; distinguish padded screen from true mesh intersection.
        action='湿区或台柜安装接口、检修方向与设备实物复核' if g=='家具／洁具' else '走原通道／改绕；未确认前不得穿梁、开孔或切板'
        if g=='吊顶包络':action='实测板底与吊顶系统；不把概念层作为净空证明'
        clash.append(dict(discipline=tab(seg['sys']),system=seg['sys'],route=seg['edge'],segment=seg['id'],host=nm,category=g,
                       x_mm=round((lo[0]+hi[0])/2,1),y_mm=round((lo[1]+hi[1])/2,1),z_mm=round((lo[2]+hi[2])/2,1),action=action))
# Centerline closest distance for inter-system clearance (distance minus circumscribed profile radii), no accessory allowance.
def segment_distance(a,b,c,d):
    a,b,c,d=map(np.asarray,(a,b,c,d));u=b-a;v=d-c;w=a-c
    A=u@u;B=u@v;C=v@v;D0=u@w;E=v@w
    den=A*C-B*B
    cs=[]
    cc=lambda x:max(0,min(1,x))
    if abs(den)>1e-7:
        s=(B*E-C*D0)/den;t=(A*E-B*D0)/den
        if 0<=s<=1 and 0<=t<=1:cs.append((s,t))
    cs += [(0,cc(E/C)), (1,cc((B+E)/C)), (cc(-D0/A),0), (cc((B-D0)/A),1)]
    return min(float(np.linalg.norm(w+s*u-t*v)) for s,t in cs)
stripes=[]
pbox={seg['id']:aabb[f.by_guid(seg['ifc_guid']).id()] for seg in ls}
def axis_aligned(p,q):return np.count_nonzero(np.abs(p-q)>1.e-6)==1
def signed_box_distance(x,y):
    ll,rr=x; bb,tt=y
    sep=np.maximum(ll-tt,bb-rr)
    if np.max(sep)<=0:return float(np.max(sep))
    return float(np.linalg.norm(np.maximum(sep,0)))
for x in ls:
    p,q=np.array(x['a']),np.array(x['b'])
    r=x['d']*.5*(1 if class_by[x['sys']]=='PIPE' else 2**.5)
    stripes.append((p,q,r))
screen=STRtree([padded(np.minimum(p,q)-r-35,np.maximum(p,q)+r+35) for p,q,r in stripes])
mep=[]
for k,(a,b,r) in enumerate(stripes):
    a0,b0=np.minimum(a,b)-r-35,np.maximum(a,b)+r+35
    for l in screen.query(padded(a0,b0)):
        if k>=l:continue
        one,two=ls[k],ls[l]
        if one['sys']==two['sys'] or {one['sys'],two['sys']}=={'FA','EA'} and one['edge']==two['edge']:continue
        c,d,s=stripes[l]
        if min(b0[2],max(c[2],d[2])+s+35)-max(a0[2],min(c[2],d[2])-s-35)<0:continue
        near=segment_distance(a,b,c,d)-r-s
        exact_box=axis_aligned(a,b) and axis_aligned(c,d) and class_by[one['sys']]!='PIPE' and class_by[two['sys']]!='PIPE'
        if exact_box: near=signed_box_distance(pbox[one['id']],pbox[two['id']])
        if near>=30:continue
        # Different physical reservations; includes conservative corner/parallel approach, not installed clash.
        mep.append(dict(sys_1=one['sys'],id_1=one['id'],sys_2=two['sys'],id_2=two['id'],
                        envelope_clearance_mm=round(near,1),basis='正交矩形段几何' if exact_box else '外接圆近似',category='包络接触或重叠' if near<0 else '不足 30 mm：协调筛查（非法定间距）'))
# Condensate/soil independent path check, net centerline falls calculated, not field slope.
dr=[]
for x in ls:
    if x['sys'] not in ('SW','CD'):continue
    a,b=x['a'],x['b']; run=math.dist(a[:2],b[:2]); fall=a[2]-b[2]
    assert fall>=-1e-6
    dr.append(dict(segment=x['id'],system=x['sys'],run_mm=round(run,3),start_z_mm=a[2],end_z_mm=b[2],
               fall_mm=round(fall,3),grade_pct=round(100*fall/run,3) if run else '',note='条件设计；台柜空间、完成面、防水、通气和实际接口待测'))
writecsv('07-建筑交叉筛查',list(clash[0]),clash)
writecsv('08-机电净距筛查',list(mep[0]),mep)
writecsv('06-排水标高与坡向',list(dr[0]),dr)
print('violations',len(violations),'bnds',len(aabb),'clash',len(clash),'mep',len(mep))
errors=[v for v in violations if v['level']=='error']
stats=dict(schema=f.schema,express_findings=len(violations),express_errors=len(errors),original_instances_verified=len(list(base)),
          product_geometries=len(aabb),port_connection_count=len(cn),port_position_max_error_mm=worst,
          gravity_segments_with_reverse_grade=sum(x['fall_mm']<0 for x in dr),
          gravity_horizontal_zero_grade=[x['segment'] for x in dr if x['grade_pct']==0],
          room_circuit_components=network,
          architecture_screen_rows=len(clash),mep_screen_rows=len(mep),
          screened_room_hosts=dict(collections.Counter(x['category'] for x in clash)),
          intersystem_negative_screen_rows=sum(r['envelope_clearance_mm']<0 for r in mep),
          intersystem_cross_discipline_negative_screen_rows=sum(r['envelope_clearance_mm']<0 and tab(r['sys_1'])!=tab(r['sys_2']) for r in mep),
          architecture_unique_route_host_pairs=len({(q['route'],q['host']) for q in clash}),
          lower_than_finished_floor_routes=sorted({x['edge'] for x in ls if min(x['a'][2],x['b'][2])<0}),
          physical_validation_pass=False,method='IFC serialized readback + EXPRESS + mesh bounds. Host AABB overlaps >=1mm each axis; inter-system exact orthogonal rectangular bounds else centerline distance less circumscribed radius, warning below 30 mm. Approximate screen, no fittings, field or compliance conclusions.')
(D/'verification.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2))
assert not errors,errors[:5]
