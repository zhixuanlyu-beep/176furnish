from pathlib import Path
from mathutils import Quaternion,Vector
import sys,json,collections,hashlib
import bpy,addon_utils
mod='bl_ext.user_default.bonsai'
addon_utils.enable(mod,default_set=False,persistent=False)
assert addon_utils.check(mod)[1],mod
import bonsai,bonsai.tool as tool,ifcopenshell as I
args=sys.argv[sys.argv.index('--')+1:]
p=Path(args[0]).resolve()
status=bpy.ops.bim.load_project(filepath=str(p),should_start_fresh_session=False,skip_recent=True,skip_autosave_recovery=True,import_without_ifc_data=False)
assert 'FINISHED' in status,status
f=tool.Ifc.get(); assert f and f.schema=='IFC4'
pr=[o for o in f.by_type('IfcProduct') if o.Representation and not o.is_a('IfcDistributionPort')]
miss=[]; linked=collections.Counter()
for v in pr:
    o=tool.Ifc.get_object(v)
    if o is None or o.type!='MESH' or not len(o.data.polygons) or tool.Ifc.get_entity(o)!=v: miss.append((v.Name,v.is_a()))
    else:
        linked[v.is_a()]+=1
        hidden=v.is_a('IfcCovering') or v.is_a('IfcSpace') or v.is_a('IfcCableCarrierSegment') or v.is_a('IfcCableCarrierFitting')
        o.hide_set(hidden);o.hide_render=hidden
for s in bpy.data.screens:
    for a in s.areas:
        if a.type=='VIEW_3D':
            a.spaces.active.region_3d.view_perspective='ORTHO'
            a.spaces.active.region_3d.view_rotation=Quaternion((1,0,0,0))
            a.spaces.active.region_3d.view_location=Vector((.45,1.45,0))
            a.spaces.active.region_3d.view_distance=23
            a.spaces.active.shading.color_type='MATERIAL'
            a.spaces.active.overlay.show_overlays=False
bpy.context.scene.name='176furnish MEP C02 | coordination only'
bpy.context.scene['Use']='Open sibling IFC with Bonsai. Design coordination only. Cable segments and ceilings hidden in this review view; use IFC systems to isolate.'
bpy.context.scene['Date']='2026-12-14'
assert not miss,miss[:30]
d=dict(blender=bpy.app.version_string,bonsai=bonsai.bbim_semver['version'],ifcopenshell=I.version,native_operator='bpy.ops.bim.load_project',represented_ifc_products=len(pr),mesh_associations=sum(linked.values()),class_counts=dict(linked),unlinked=miss,ifc_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
p.with_name('Bonsai-open.json').write_text(json.dumps(d,indent=2))
if len(args)>1 and args[1]=='save':
    bd=p.with_suffix('.blend')
    tool.Ifc.set_path(p.name)
    bpy.ops.wm.save_as_mainfile(filepath=str(bd),compress=True)
print('NATIVE PASS',json.dumps(d))
