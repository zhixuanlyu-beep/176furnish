"""Replay with 176furnish R10.5 scripts on PYTHONPATH and Shapely 2.x."""
import itertools,json,math,sys
from pathlib import Path
from shapely.geometry import box
from shapely.ops import unary_union
import layout_comparison as lc
d=json.loads(Path(sys.argv[1]).read_text())
def b(q):return box(q[0],q[1],q[0]+q[2],q[1]+q[3])
floor=unary_union([b(q) for bs in d['rooms'].values() for q in bs]+[b(a['box']) for a in d['openings'].values() if a['kind'] not in ('window','bay_east','bay_south')])
P={
 'entry': [[-3340,2300],[-1600,2300],[-1600,3800],[-300,3800]],
 'laundry': [[4500,875],[2600,875],[2600,775],[-1610,775],[-1610,3800],[0,3800],[0,7350],[850,7350],[850,7300]],
 'guest': [[-2650,-3560],[500,-3560],[500,-4200]],
}
def test(route,seats,width=620,pulled=()):
 p=P[route];h=width/2
 sweep=unary_union([box(min(x,X)-h,min(y,Y)-h,max(x,X)+h,max(y,Y)+h) for (x,y),(X,Y) in zip(p,p[1:])])
 obs=lc.obstacles(d,seats=seats,pulled=pulled)
 if route=='guest':obs.update({k:d['use_zones'][k]['box'] for k in ('screen_down','lounge_legs')})
 hits=lc.sweep_hits(p,width,obs)
 dist,key=min((sweep.distance(b(v)),k) for k,v in obs.items())
 return {'hits':hits,'outside_floor_mm2':sweep.difference(floor).area,'min_to_obstacle_mm':round(dist,4),'nearest':key,'length_mm':lc.length(p),'waypoints_mm':p}
r={}
for n in P:
 r[n]={str(s):test(n,s) for s in [4,6]}
 for v in r[n].values(): assert not v['hits'] and v['outside_floor_mm2']<1e-6,(n,v)
r['laundry_chair_states']={}
for s in [4,6]:
 ids=[f'chair{s}_{q}' for q in range(s)]
 states=[(),*( (x,) for x in ids),tuple(ids)]
 r['laundry_chair_states'][s]=[{'pulled':v,**test('laundry',s,pulled=v)} for v in states]
# Cabinet operation zones and reading clearance
f=d['furniture']; new=b(f['family_side_table']['box']);old=b([-2650,3820,350,350])
zones=lc.family_zones(d)
r['family_table']={'old_shallow_north_overlap_mm2':old.intersection(b(zones['shallow_north'])).area,'new_shallow_north_overlap_mm2':new.intersection(b(zones['shallow_north'])).area,'new_shallow_north_gap_mm':new.distance(b(zones['shallow_north'])),'new_reading_chair_mm':new.distance(b(f['family_reading_chair']['box'])),'new_reading_legs_mm':new.distance(b(zones['reading']))}
assert r['family_table']['old_shallow_north_overlap_mm2']==101500
assert math.isclose(r['family_table']['new_shallow_north_gap_mm'],40,abs_tol=1e-6), r['family_table']
Path(sys.argv[2]).write_text(json.dumps(r,indent=2,ensure_ascii=False)+'\n')
print({k:r[k] for k in ('entry','laundry','guest','family_table')})
