"""R10.5 / C01 digital acceptance; IFC4 vertical prism profiles only, millimetres.
Run: python audit.py layout.json C01.ifc [baseline4.ifc baseline6.ifc] > audit.json
Needs IfcOpenShell, NumPy and Shapely (tested with Bonsai 0.9.0-post1 runtime).
No changes to the input files. No field measurement, approval or code inference.
"""
import hashlib, json, sys
from collections import Counter
from itertools import combinations
from pathlib import Path
import ifcopenshell, ifcopenshell.util.placement as pp, ifcopenshell.util.unit as un
import numpy as np
import shapely as sh
from shapely.affinity import translate
assert __debug__
def SHA(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rect(b):
    x,y,w,d=b
    return sh.box(x,y,x+w,y+d)
def coords(b):
    x,y,w,d=b
    return [x,y,x+w,y+d]
def I(a,b):return a.intersection(b).area
def A(v):return round(v/1e6,6)
def bound(b):return list(b.bounds)
def sweep(g,dx,dy):
    assert g.equals(g.convex_hull)
    return g.union(translate(g,xoff=dx,yoff=dy)).convex_hull
def pair(S,T):
    return sum(I(p,q)*(min(U,V)-max(u,v)) for p,u,U in S for q,v,V in T if min(U,V)>max(u,v) and p.intersects(q))
def shape(S):
    return sh.union_all([p for p,u,U in S])
def path(g,w): # Exact XY sweep of an axis-aligned square, including the turns
    r=w/2
    return sh.union_all([sweep(sh.box(x-r,y-r,x+r,y+r),X-x,Y-y) for (x,y),(X,Y) in zip(g,g[1:])])
def read(file):
    f=ifcopenshell.open(str(file)); assert f.schema=='IFC4' and un.calculate_unit_scale(f)==.001
    names={};bodies={};ids={}; count=0
    for p in f.by_type('IfcProduct'):
        if not p.Representation:
            assert p.is_a() in ('IfcSite','IfcBuilding','IfcBuildingStorey')
            continue
        n=p.Name; assert n not in names and p.GlobalId not in ids.values()
        names[n]=p.is_a(); ids[n]=p.GlobalId
        T=pp.get_local_placement(p.ObjectPlacement)
        solids=[]
        r,=p.Representation.Representations;assert r.RepresentationType=='SweptSolid'
        for s in r.Items:
            assert s.is_a('IfcExtrudedAreaSolid') and tuple(s.ExtrudedDirection.DirectionRatios)==(0,0,1)
            M=T@pp.get_axis2placement(s.Position); assert np.allclose(M[:3,:3],np.eye(3))
            x,y,z=M[:3,3]; profile=s.SweptArea
            assert profile.is_a()=='IfcArbitraryClosedProfileDef' and profile.OuterCurve.is_a('IfcPolyline')
            pts=[(float(p.Coordinates[0]+x),float(p.Coordinates[1]+y)) for p in profile.OuterCurve.Points]
            assert pts[0]==pts[-1]
            assert all(a==u or b==v for (a,b),(u,v) in zip(pts,pts[1:]))
            poly=sh.Polygon(pts)
            assert poly.area>0 and poly.is_valid and s.Depth>0
            solids.append((poly,float(z),float(z+s.Depth))); count+=1
        assert all(pair([i],[j])<1e-3 for i,j in combinations(solids,2))
        bodies[n]=solids
    assert count==len(f.by_type('IfcExtrudedAreaSolid'))
    return names,bodies,ids
def stat(file,d):
    names,P,ids=read(file)
    group=lambda t:[k for k in names if names[k]==t]
    physical=[n for n in names if names[n]!='IfcSpace']
    wall=sh.union_all([rect(b) for b in d['walls'].values()]); newwall=sh.union_all([shape(P[k]) for k in group('IfcWall')])
    assert wall.symmetric_difference(newwall).area<.001
    for k in group('IfcWall'):
        assert shape(P[k]).difference(rect(d['walls'][k])).area<.001
    blocked=wall.union(sh.union_all([rect(op['box']) for op in d['openings'].values() if op['kind'].startswith(('window','bay'))]))
    areas={}
    for k,v in d['rooms'].items():
        actual=sh.union_all([shape(P[s]) for s in group('IfcSpace') if s==k or s.startswith(k+'_')])
        req=sh.union_all([rect(b) for b in v]).difference(blocked)
        assert actual.symmetric_difference(req).area<.001
        areas[k]=A(actual.area)
    leaves=0
    for k in group('IfcDoor'):
        want=[rect(leaf['closed_box']) for leaf in d['doors'].values() if leaf['opening']==k]
        assert len(want)==len(P[k]); leaves+=len(want)
        assert sh.union_all(want).symmetric_difference(shape(P[k])).area<.001
    for k in group('IfcWindow'):
        assert shape(P[k+'_sill']).symmetric_difference(rect(d['openings'][k]['box'])).area<.001
    seats=4 if 'table4' in P else 6
    offsets={}
    active={n:o for n,o in d['furniture'].items() if not o['room'].startswith('Dining_') or o['room']==f'Dining_{seats}'}
    for k,o in active.items():
        a=coords(o['box']); b=bound(shape(P[k])); delta=[round(v-u,6) for u,v in zip(a,b)]
        if any(delta): offsets[k]=delta
    assert not offsets or offsets=={'child_chair':[-20.,0.,-20.,0.]}
    overlaps={}
    for a,b in combinations(physical,2):
        v=pair(P[a],P[b])
        if v>1:overlaps[a+' / '+b]=round(v,4)
    c=P['child_chair']; desk=P['child_desk']
    assert set(names).issuperset(active)
    return P,ids,dict(file=file.name,sha256=SHA(file),count=len(P),physical=len(physical),physical_pairs=len(physical)*(len(physical)-1)//2,classes=dict(Counter(names.values())),prisms=sum(map(len,P.values())),active_layout_furniture=len(active),offsets_xyxy_mm=offsets,door_leaves=leaves,wall_union_m2=A(newwall.area),spaces_m2=areas,space_total_m2=round(sum(areas.values()),6),closed_clashes_mm3=overlaps)
def compare(P,G,U,V):
    common=set(P)&set(U)
    assert all(G[n]==V[n] for n in common)
    def ident(a,b):
        return len(a)==len(b) and all(z==w and Z==W and x.equals(y) for (x,z,Z),(y,w,W) in zip(a,b))
    return dict(common=len(common),changed=[n for n in sorted(common) if not ident(P[n],U[n])],only_first=sorted(set(P)-set(U)),only_second=sorted(set(U)-set(P)))
def tray(P,d):
    k='chair4_3' if 'table4' in P else 'chair6_5'
    a,b,A,B=shape(P[k]).bounds
    x,y,X,Y=shape(P['tower']).bounds
    overlap=min(A,X)-max(a,x); assert overlap>0
    out={'south_chair':k,'common_X_mm':overlap,'gap_Y_mm':b-Y}
    for name in ('combi_steam_oven','built_in_microwave'):
        spec=d['appliances'][name]
        out[name]={dy:b-Y-dy-spec['opening']-spec['operator'] for dy in (0,100)}
    return out
def chair(P,d):
    c=P['child_chair']; desk=P['child_desk']
    leg=max(desk[1:],key=lambda s:sum(s[0].bounds)); seat=c[0];top=desk[0];back=c[-1]
    assert seat[1:]==(320,380) and leg[0].bounds==(3866,3334,3906,3374)
    assert top[1:]==(705,750) and back[0].bounds[1]==top[0].bounds[3]
    note=dict(gap_leg_X=leg[0].bounds[0]-seat[0].bounds[2],gap_desktop_Y=back[0].bounds[1]-top[0].bounds[3],
              contact_area_mm2=back[0].intersection(top[0]).length*max(0,min(back[2],top[2])-max(back[1],top[1])))
    for dx,dy in [(0,500),(20,0)]:
        moving=[(sweep(g,dx,dy),z,Z) for g,z,Z in c]
        note[f'{dx},{dy}']={n:v for n,o in P.items() if n not in {'child_chair'} and n not in d['rooms'] and n not in ('Hall_1','Hall_2') and (v:=pair(moving,o))>1}
        c=[(translate(g,xoff=dx,yoff=dy),z,Z) for g,z,Z in c]
    assert shape(c).equals(rect(d['use_zones']['child_pull']['box']))
    return note
def circulation(P,d):
    rooms=set(d['rooms'])|{'Hall_1','Hall_2'}
    door_names={o['opening'] for o in d['doors'].values()}
    fixed={k:sh.union_all([q for q,z,Z in S if z<1800 and Z>0]) for k,S in P.items() if k not in rooms|door_names}
    fixed={k:q for k,q in fixed.items() if not q.is_empty}
    ground=sh.union_all([shape(S) for k,S in P.items() if k.endswith('_floor') or k.startswith('Threshold_')])
    # All internal routes start at or inside entry, except unmodelled exterior.
    inside=sh.box(-3650,1500,9500,10000).union(sh.box(-5000,-10000,9500,1500))
    # Exclude only X < -3650 on entrance section, never the living room.
    f=d['hardware_assumptions']; jamb=f['jamb_end_allowance_mm']; handle=f['room_door_handle_projection_mm']
    frame={}; openleaves={}; door_report={}
    for k in sorted(door_names):
        x,y,w,h=d['openings'][k]['box']; openleaves[k]={}
        if w>h:frame[k]=sh.union_all([rect((a,y,jamb,h)) for a in (x,x+w-jamb)])
        else:frame[k]=sh.union_all([rect((x,b,w,jamb)) for b in (y,y+h-jamb)])
        for lid,leaf in d['doors'].items():
            if leaf['opening']!=k:continue
            a,b,u,v=leaf['open_box']
            margin=leaf.get('handle_projection_mm',handle)
            q=rect((a,b-margin,u,v+2*margin) if u>v else (a-margin,b,u+2*margin,v))
            openleaves[k][lid]=q
        rough=rect((x,y,w,h)); pieces=rough.difference(sh.union_all([frame[k],*openleaves[k].values()]))
        # Local clear width at the door, accounting for any leaf/handle envelope projecting into the reveal
        stations=[y,y+h] if w>h else [x,x+w]
        for q in openleaves[k].values():
            l,t,r,b=q.bounds
            a,b=(t,b) if w>h else (l,r)
            if a<stations[1] and b>stations[0]:stations.extend((max(a,stations[0]),min(b,stations[1])))
        stations=sorted(set(stations))
        cut=[]
        for a,b in zip(stations,stations[1:]):
            m=(a+b)/2;line=sh.LineString([(x,m),(x+w,m)] if w>h else [(m,y),(m,y+h)])
            cut.append(max([p.length for p in sh.get_parts(pieces.intersection(line))] or [0]))
        door_report[k]=dict(rough=max(w,h),trimmed=max(w,h)-2*jamb,open_assumed=min(cut))
    def obs(op,state=None,robot=False,shower=False,master_handle_mm=None):
        o=fixed.copy()
        for k in door_names:
            o[k+'_jamb']=frame[k]
            if k in op:o.update(openleaves[k])
            else:o[k]=shape(P[k])
        if master_handle_mm is not None:
            k='master_bath_door_leaf'
            x,y,w,h=d['doors'][k]['open_box']; g=master_handle_mm
            o[k]=rect((x,y-g,w,h+2*g))
        if state and state!='stored':o['child_chair']=rect(d['use_zones'][state]['box'])
        if robot:o['robot_station']=rect(d['installation_candidates']['robot_laundry']['box'])
        if shower:o['shower_public']=sh.union_all([q for q,z,Z in P['shower_public'] if z>=50])
        return o
    def check(g,w,o):
        s=path(g,w)
        missing=s.intersection(inside).difference(ground).area
        hits={k:round(v,4) for k,q in o.items() if (v:=I(s,q))>.001}
        return dict(missing_mm2=round(missing,4),hits_mm2=hits)
    def trial(g,op,**kw):
        o=obs(op,**kw); tests={w:check(g,w,o) for w in (600,620,650,900)}
        lo,hi=0,1001
        while hi-lo>1:
            w=(lo+hi)//2;v=check(g,w,o)
            if v['hits_mm2'] or v['missing_mm2']>.001:hi=w
            else:lo=w
        return dict(points=g,opens=sorted(op),**kw,limit_fixed_path_mm=lo if lo!=1000 else '>=1000',test=tests)
    fit={}
    R=d['route_candidates']; W=d['workflow_routes']
    M=R['入户至主卧A']; B=R['入户至卧室B']; B2=B[:-2]+[(0,3758),(1000,3758),(1000,3800)]+W['儿童飘窗到达']['points'][1:]
    K=[(-3950,2300),(-2600,2300),(-2600,860),(4500,860),(4500,875)]
    living=[(-3950,2300),(-2650,2300)]
    L=['entry','balconyB_door','bath_door']
    fit['R0']=trial(R['入户至洗烘完整候选'],L)
    fit['R1']=trial(K,L)
    fit['R1_robot']=trial(K,L,robot=True)
    fit['kitchen']=trial(W['备餐就餐']['points'],L)
    fit['A']=trial(M,['entry','family_entry','A_door'])
    fit['A_night']=trial(W['夜间如厕']['points'],['master_bath_door'])
    for h in (0,15,16,50):
        axis=(9372+8737+h)/2
        g=W['夜间如厕']['points'][:-2]+[(1800,axis),(950,axis)]
        fit['A_centered_h'+str(h)]=trial(g,['master_bath_door'],master_handle_mm=h)
    fit['B_legacy']=trial(B,['entry','family_entry','B_door'])
    for state in ('stored','child_pull','child_seated'):
        fit['B_'+state]=trial(B2,['entry','family_entry','B_door'],state=state)
    fit['D']=trial(living+W['客房入口']['points'],['entry','D_door'])
    fit['Balcony_A']=trial(living+W['客房与阳台休闲']['points'],['entry'])
    fit['Bath_Public']=trial(W['洗浴换衣']['points'],['bath_door'],shower=True)
    return dict(doors=door_report,routes=fit)
if __name__=='__main__':
    root=Path(sys.argv[1]);raw=root.read_bytes();d=json.loads(raw)
    digest=hashlib.sha256(raw.replace(b'\r\n',b'\n').rstrip(b'\n')).hexdigest()
    assert digest=='de7e9fc82158d5dec47c20b6b3749c7cdfae442eaefc10f825a536aeba4dc756'
    files=list(map(Path,sys.argv[2:])); models=[stat(f,d) for f in files]
    P,G,stats=models[0]; assert stats['offsets_xyxy_mm']
    results=dict(layout_normalized_LF_no_trailing_newline_sha256=digest,prism_stats=[v for p,g,v in models],
        cross=[compare(P,G,p,g) for p,g,v in models[1:]],
        chair_test=chair(P,d),circulation=circulation(P,d),tower_sensitivity=[tray(p,d) for p,g,v in models])
    print(json.dumps(results,ensure_ascii=False,indent=2,sort_keys=True))
