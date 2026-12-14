import argparse, hashlib, json
from pathlib import Path
import ifcopenshell as ifc
from ifcopenshell.util.placement import get_local_placement
import ifcopenshell.geom as geom
import ifcopenshell.validate as validation
from shapely.geometry import box
from shapely.ops import unary_union
import numpy as np
parser=argparse.ArgumentParser()
for x in ('baseline','native_baseline','native_reopen','source_layout','out'):
 parser.add_argument(x,type=Path)
a=parser.parse_args(); a.out.mkdir(exist_ok=True)
changes={
 'bedD':('3TU6hfvlDNBxRwa5jST1eU',[-38,-50,0]),
 'D_bedside':('2X6$7QQnrGSQ0nlMbhLCNs',[-38,20,0]),
 'family_side_table':('1nZpjfE5HKEfnIuNA7$XTz',[330,-20,0]),
}
def fmt(v):return np.asarray(v).round(8).tolist()
def matrix(e):return get_local_placement(e.ObjectPlacement)
source=ifc.open(str(a.baseline)); base_ifc=ifc.open(str(a.native_baseline)); candidate=ifc.open(str(a.native_reopen))
source_step={e.id():str(e) for e in source}
source_sha=hashlib.sha256(a.baseline.read_bytes()).hexdigest()
src=json.loads(a.source_layout.read_text()); layout=json.loads(a.source_layout.read_text())
# The checked-in source predates the already-published C01 chair correction.
assert layout['furniture']['child_chair']['box'][0] == 3376
layout['furniture']['child_chair']['box'][0]=3356
initial=matrix(source.by_guid('2RCqZh3arVoOv1cwuoz9zC'))
assert initial[0,3]==3356, initial
translated=[]; expected_steps=set()
for name,(guid,expected) in changes.items():
 e=source.by_guid(guid); n=base_ifc.by_guid(guid); m=candidate.by_guid(guid)
 assert np.allclose(matrix(e),matrix(n),atol=1e-7,rtol=0)
 old,new=matrix(n),matrix(m)
 assert np.allclose(old[:3,:3],new[:3,:3],atol=1e-9,rtol=0)
 delta=new[:3,3]-old[:3,3]
 assert np.allclose(delta,expected,atol=1e-7,rtol=0)
 pos=e.ObjectPlacement; point=pos.RelativePlacement.Location
 assert len(source.get_inverse(pos))==len(source.get_inverse(pos.RelativePlacement))==len(source.get_inverse(point))==1
 new_world=matrix(e); new_world[:3,3]+=delta
 local=(np.linalg.inv(matrix(type('Ref',(),{'ObjectPlacement':pos.PlacementRelTo})()))@new_world)[:3,3] if pos.PlacementRelTo else new_world[:3,3]
 point.Coordinates=tuple(float(x) for x in local)
 assert np.allclose(matrix(e),new,atol=1e-7,rtol=0)
 expected_steps.add(point.id())
 for j in range(2):layout['furniture'][name]['box'][j]+=expected[j]
 translated.append({'source_name':name,'guid':guid,'world_before_mm':fmt(old[:3,3]),'world_after_mm':fmt(new[:3,3]),'translation_mm':fmt(delta),'changed_step_point':point.id()})
target=a.out/'176furnish-B01-coordination.ifc'
source.header.file_name.name=target.name
source.header.file_name.originating_system='BIMCraft 1.0.0-pre.1 measured translations applied by IfcOpenShell'
source.header.file_description.description=('176furnish B01 concept layout coordination; not for construction',)
source.write(str(target))
reopen=ifc.open(str(target)); after_step={e.id():str(e) for e in reopen}
assert set(after_step)==set(source_step)
changed={k for k in after_step if after_step[k]!=source_step[k]}
assert changed==expected_steps,(changed,expected_steps)
logger=validation.json_logger()
validation.validate(str(target),logger,express_rules=True)
assert not logger.statements,logger.statements[:3]
room=layout['rooms']['Bedroom_D'][0]; ward=layout['furniture']['wardrobeD']['box']
guest=[]
for basis in (src,layout):
 f=basis['furniture']; x,y,w,h=f['bedD']['box']; sx,sy,sw,sh=f['D_bedside']['box']
 raw=(x-room[0],ward[0]-(x+w),y-room[1],sy-y-h)
 assert min(raw[:3])>0
 guest.append({'nominal_mm':raw,'plus50_mm_each_edge':[round(q-50,2) for q in raw], 'both_sides_900_max_overhang_mm':min(raw[0],raw[1])-900})
def bb(shape):
 va=np.asarray(shape.geometry.verts).reshape(-1,3)*1000.
 return np.r_[va.min(0),va.max(0)]
def overlap(a,b):return float(np.prod(np.maximum(np.minimum(a[3:],b[3:])-np.maximum(a[:3],b[:3]),0)))
settings=geom.settings();settings.set('use-world-coords',True)
before=ifc.open(str(a.baseline))
bounds={}
it=geom.iterator(settings,before,4)
assert it.initialize()
while True:
 sh=it.get()
 bounds[sh.id]=bb(sh)
 if not it.next():break
assert len(bounds)==2970,len(bounds)
new_conflicts=[]; existing_overlaps=[]; targets={before.by_guid(g).id() for g,_ in changes.values()}
for name,(guid,expected) in changes.items():
 el=before.by_guid(guid)
 nxt=reopen.by_guid(guid)
 shp=geom.create_shape(settings,nxt)
 new=bb(shp); original=bounds[el.id()]
 assert np.allclose(new,original+np.tile(expected,2),rtol=0,atol=1e-6)
 for elt_id,b in bounds.items():
  if elt_id in targets:continue
  old=overlap(original,b); new_volume=overlap(new,b)
  if old>1:existing_overlaps.append([name,before.by_id(elt_id).Name,round(old,2),round(new_volume,2)])
  if new_volume-max(1,old)>1:
   other=before.by_id(elt_id);new_conflicts.append([name,other.is_a(),other.Name,round(old,2),round(new_volume,2)])
 # Changed objects occupy different plan regions (bed and shelf boxes separated in Y).
 for other,(og,odelta) in changes.items():
  if other!=name: assert overlap(new,bounds[before.by_guid(og).id()]+np.tile(odelta,2))<1
# Count independently over serialized release; ports and circuits remain byte-for-byte identical entities.
retained={t:len(reopen.by_type(t)) for t in ('IfcWall','IfcDoor','IfcWindow','IfcSpace','IfcDistributionPort','IfcRelConnectsPorts','IfcDistributionCircuit','IfcDistributionSystem')}
assert retained=={'IfcWall':39,'IfcDoor':8,'IfcWindow':8,'IfcSpace':13,'IfcDistributionPort':5520,'IfcRelConnectsPorts':2760,'IfcDistributionCircuit':35,'IfcDistributionSystem':49}
native_counts={t:len(candidate.by_type(t)) for t in retained}
layout['revision']='B01 | BIMCraft layout delta on immutable 176furnish R10.5 C01 / MEP C02'
layout['bimcraft_B01']={'source_C02_sha256':source_sha,'layout_numeric_moves':translated,'status':'design coordination, not construction; C02 fixed service points unchanged; existing constraints still apply'}
# All unmodified top-level content preserved, including original footprint and pre-existing openings.
for k in src.keys()-{'revision','furniture'}:assert src[k]==layout[k]
(a.out/'layout-B01.json').write_text(json.dumps(layout,ensure_ascii=False,indent=2)+'\n')
report={'ifc_input_sha256':source_sha,'ifc_output_sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'ifc_schema_messages':len(logger.statements),'ifc_only_changed_data_rows':sorted(changed),'represented_products_screened':len(bounds),'placements':translated,'guest':guest,'preserved':retained,'BIMCraft_direct_ifc_export_do_not_use_as_coordination':native_counts,'existing_AABB_overlaps':existing_overlaps,'new_or_increased_AABB_overlap_over_1mm3':new_conflicts}
(a.out/'verification-B01.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False,indent=1))
