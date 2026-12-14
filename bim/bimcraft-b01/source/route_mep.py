"""Screen the carrying route prism against C02 added geometry, not installed equipment."""
import json, sys
from pathlib import Path
import ifcopenshell as I, ifcopenshell.geom as geom
import numpy as np
from shapely.geometry import box
from shapely.ops import unary_union
old=I.open(sys.argv[1]); c02=I.open(sys.argv[2])
orig={e.GlobalId for e in old.by_type('IfcRoot')}
routes=json.loads(Path(sys.argv[3]).read_text())
settings=geom.settings(); settings.set('use-world-coords',True)
it=geom.iterator(settings,c02,4)
items=[]; assert it.initialize()
while True:
 s=it.get()
 if s.guid not in orig:
  coords=np.array(s.geometry.verts).reshape(-1,3)*1000
  if coords.size:
   start,end=coords.min(0),coords.max(0)
   if end[2]>0 and start[2]<2000:
    items.append([c02.by_id(s.id).Name,box(*start[:2],*end[:2]),float(start[2]),float(end[2])])
 if not it.next(): break
ret={}
for n in ('entry','laundry','guest'):
 p=routes[n]['4']['waypoints_mm']
 sweep=unary_union([box(min(x,X)-310,min(y,Y)-310,max(x,X)+310,max(y,Y)+310) for (x,y),(X,Y) in zip(p,p[1:])])
 hits=[[name,round(sweep.intersection(b).area,4),z0,z1] for name,b,z0,z1 in items if sweep.intersection(b).area>1e-6]
 best=min((sweep.distance(b),name) for name,b,*_ in items)
 ret[n]={'C02_added_AABB_hits_in_0_to_2000_mm':hits,'minimum_plan_distance_to_added_AABB_mm':round(best[0],4),'nearest':best[1]}
assert not ret['guest']['C02_added_AABB_hits_in_0_to_2000_mm']
assert abs(ret['guest']['minimum_plan_distance_to_added_AABB_mm']-18)<1e-6
Path(sys.argv[4]).write_text(json.dumps(ret,ensure_ascii=False,indent=2)+'\n')
print([(k,len(v['C02_added_AABB_hits_in_0_to_2000_mm']),v['minimum_plan_distance_to_added_AABB_mm']) for k,v in ret.items()])
