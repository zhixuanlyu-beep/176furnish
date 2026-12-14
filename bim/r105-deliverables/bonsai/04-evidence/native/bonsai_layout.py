"""Headless Bonsai native IFC round-trip and portable study view for R10.5.
Blender 4.5.17 LTS with Bonsai 0.9.0-post1-py311 enabled, not standalone Python.
The source IFCs are read-only; only native Bonsai save-as is used for model writes.
"""
import bpy, bonsai, bonsai.tool as tool
import ifcopenshell as ios, ifcopenshell.geom as geom
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.unit import calculate_unit_scale
import sys, json, hashlib
from pathlib import Path
from collections import Counter
import numpy as np
from mathutils import Quaternion, Vector

def need(cond, reason):
    if not cond:
        raise RuntimeError(str(reason))

def h(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canonical_step(path):
    parts = path.read_bytes().splitlines(keepends=True)
    need(sum(v.startswith(b"FILE_NAME(") for v in parts)==1, "unexpected header")
    return b"".join(v for v in parts if not v.startswith(b"FILE_NAME("))

def witness(f):
    need(f and f.schema=="IFC4" and calculate_unit_scale(f)==.001, "schema/unit")
    roots = [x.GlobalId for x in f.by_type('IfcRoot')]
    need(len(roots)==len(set(roots)), "duplicate GUID")
    prod = [x for x in f.by_type('IfcProduct') if x.Representation]
    need(len(prod)==(178 if variant=="6p" else 176), "wrong number of represented products")
    classes=Counter(x.is_a() for x in prod)
    need([classes[t] for t in ["IfcSpace","IfcDoor","IfcWall","IfcWindow"]]==[13,8,39,8],"envelope")
    need(len(f.by_type("IfcBuildingStorey"))==1,"missing or extraneous storey")
    need(set(f.by_type("IfcRelContainedInSpatialStructure")[0].RelatedElements)==set(f.by_type("IfcElement")), "IFC containment")
    cfg=geom.settings()
    cfg.set("use-world-coords",True)
    records=[]
    bpy.context.view_layer.update()
    for x in sorted(prod,key=lambda e:e.Name):
        o=tool.Ifc.get_object(x)
        need(o is not None and o.type=='MESH' and tool.Ifc.get_entity(o)==x, ("broken IFC link",x.Name))
        need(len(o.data.vertices) and len(o.data.polygons),("empty mesh",x.Name))
        m=geom.create_shape(cfg,x)
        p=np.asarray(m.geometry.verts).reshape((-1,3))
        q=np.array([tuple(o.matrix_world@v.co) for v in o.data.vertices])
        need(np.isfinite(p).all() and np.isfinite(q).all(), ("nonfinite",x.Name))
        a=1000*np.r_[p.min(axis=0),p.max(axis=0)]
        b=1000*np.r_[q.min(axis=0),q.max(axis=0)]
        error=float(abs(a-b).max())
        need(error<.01,("world bbox mismatch",x.Name,a,b))
        o.data.calc_loop_triangles()
        def vol(points,tris):
            t=points[np.asarray(tris).reshape((-1,3))]-points.mean(axis=0)
            return float(np.einsum('ij,ij->i',t[:,0,:],np.cross(t[:,1,:],t[:,2,:])).sum()/6)
        ref=vol(p,m.geometry.faces)
        got=vol(q,[tuple(t.vertices) for t in o.data.loop_triangles])
        need(ref>0 and got>0 and abs(ref-got)<2e-5,("volume",x.Name,ref,got))
        rp=get_pset(x,"R105_Reference")
        need(rp and rp["Revision"]=="R10.5" and rp["Source"],("pset",x.Name))
        records.append(dict(guid=x.GlobalId,ifc_class=x.is_a(),name=x.Name,
            ifc_bbox_mm=np.round(a,6).tolist(),mesh_aabb_delta_mm=round(error,9),
            ifc_volume_m3=round(ref,10),mesh_volume_delta_m3=round(abs(ref-got),12),
            faces=len(o.data.polygons),triangles=len(o.data.loop_triangles),
            source=rp['Source'],visible=bool(o.visible_get())))
    need(len(set(r["name"] for r in records))==len(prod),"duplicate name")
    need(len(set(r["guid"] for r in records))==len(prod),"duplicate GUID")
    need(sum(o.type=="MESH" for o in bpy.data.objects)==len(prod),"unexpected mesh")
    need(len(bpy.data.objects)==len(prod)+4,"unexpected object count")
    controls={a["name"]:a["ifc_bbox_mm"] for a in records}
    need(controls["island"]==[2300,-975,0,3900,-225,850],"island")
    need(controls["child_chair"][0]==(3356 if variant=="4p-C01" else 3376),"chair")
    need(("table6" if variant=="6p" else "table4") in controls,"dining")
    area=round(sum(get_pset(x,"R105_Reference")["ConceptArea_m2"] for x in f.by_type("IfcSpace")),6)
    need(area==121.446272,"concept masks")
    return dict(schema=f.schema, represented_products=len(prod), linked_meshes=len(records),
        objects=len(bpy.data.objects),visible_meshes=sum(r['visible'] for r in records),
        unique_root_ids=len(roots),classes=dict(sorted(classes.items())),concept_masks_m2=area,
        max_bbox_delta_mm=max(r["mesh_aabb_delta_mm"] for r in records),
        max_volume_delta_m3=max(r["mesh_volume_delta_m3"] for r in records),
        world_bounds_mm=[min(r["ifc_bbox_mm"][i] for r in records) for i in range(3)]+
        [max(r["ifc_bbox_mm"][i] for r in records) for i in range(3,6)],
        products=records)

def viewport(snapshot):
    hidden=[]
    for o in bpy.data.objects:
        if o.type!='MESH':continue
        x=tool.Ifc.get_entity(o)
        off=x.is_a("IfcCovering") or x.is_a("IfcSpace")
        if off: hidden.append(x.Name)
        o.hide_viewport=off
        o.hide_render=off
        o.select_set(False)
    need(len(hidden)==26,"ceiling/space view")
    box=snapshot["world_bounds_mm"]
    center=Vector([(a+b)/2000 for a,b in zip(box[:3],box[3:])])
    for screen in bpy.data.screens:
        for a in screen.areas:
            if a.type!='VIEW_3D':continue
            s=a.spaces.active
            s.overlay.show_overlays=False
            s.shading.type='SOLID'
            s.shading.color_type='MATERIAL'
            s.shading.light='STUDIO'
            s.shading.show_cavity=True
            s.shading.cavity_type='BOTH'
            s.shading.show_object_outline=True
            s.shading.object_outline_color=(.11,.11,.11)
            s.shading.show_shadows=False
            s.shading.background_type='VIEWPORT'
            s.shading.background_color=(.115,.123,.128)
            r=s.region_3d
            r.view_perspective='ORTHO'
            r.view_rotation=Quaternion((1,0,0,0))
            r.view_location=center
            r.view_distance=19.0
    scene=bpy.context.scene
    scene.name="176furnish | C01"
    scene['Layout']='R10.5 / IFC4 / C01 / 4 seats / mm / +X east, +Y north'
    scene['View']='Top view. IfcCovering and IfcSpace are disabled in viewport and render only.'
    scene['Use']='Open sibling IFC with Bonsai for BIM edits. Concept only; not construction documentation.'
    bpy.context.view_layer.objects.active=None
    bpy.context.view_layer.update()

expected={
    "4p-C01":"a3ee67d112274fd7e503fdc2ebbc46e7638f18b2df668981b9e18a2221b38358",
    "4p":"6d305b8ed6580b9da8997d3f468113c5fc2d021857b425d84c18c91e71391b94",
    "6p":"3972a446b7942739a99d4c7c536db571c2cdb36e95a994b1811bafc7d2bc7c4f"}
mode,variant,src,dest=sys.argv[sys.argv.index("--")+1:]
src,dest=Path(src).resolve(),Path(dest).resolve()
dest.mkdir(parents=True,exist_ok=True)
evidence=dest/'evidence';evidence.mkdir(exist_ok=True)
stem="176furnish-R105-"+variant
original=src/(stem+".ifc")
ifc=dest/(stem+"-Bonsai.ifc")
blend=ifc.with_suffix(".blend")
report=dict(action=mode,option=variant,blender=bpy.app.version_string,blender_build=bpy.app.build_hash.decode(),
            bonsai=bonsai.bbim_semver["version"],ifcopenshell=ios.version,python=sys.version.split()[0],
            source_commit="80eb279d219868b8c735a52b4d278f24b1179052",layout_commit="b488a214c7655681e50efed061445afb90de3705")
if mode in ["save","open"]:
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o,do_unlink=True)
    path=original if mode=="save" else ifc
    if mode=="save":
        need(h(original)==expected[variant],"input fingerprint")
        need(not ifc.exists() and (variant!="4p-C01" or not blend.exists()),"use new empty destination; will not replace a model")
    status=bpy.ops.bim.load_project(filepath=str(path),should_start_fresh_session=False,
        skip_recent=True,skip_autosave_recovery=True,import_without_ifc_data=False)
    need(status=={"FINISHED"},"Bonsai load")
    report["bim.load_project"]=sorted(status)
elif mode=="blend":
    need(Path(bpy.data.filepath).resolve().name==blend.name, "open .blend before this script")
    path=Path(bpy.data.filepath).resolve().with_suffix(".ifc")
    stored=tool.Blender.get_bim_props().ifc_file
    need(stored==path.name and Path(tool.Ifc.get_path()).resolve()==path,"relative sibling IFC link")
    need(h(path)==h(ifc),"relocated IFC mismatch")
    report["sibling_ifc"]=stored
    report["reopened_blend_sha256"]=h(Path(bpy.data.filepath))
    report["relocated"]=path.parent!=dest
else:raise ValueError(mode)

f=tool.Ifc.get()
need(Path(tool.Ifc.get_path()).resolve()==path,"resolved model path")
snap=witness(f)
if mode=="save":
    status=bpy.ops.bim.save_project(filepath=str(ifc),should_save_as=True,skip_recent=True)
    need(status=={"FINISHED"} and ifc.is_file(),"Bonsai save-as")
    report["bim.save_project"]=sorted(status)
    need(h(original)==expected[variant],"input changed")
    report["source_sha256"]=h(original)
    need(canonical_step(original)==canonical_step(ifc),"unexpected STEP round-trip change beyond FILE_NAME")
    report["only_FILE_NAME_header_changed"]=True
    if variant=="4p-C01":
        viewport(snap)
        tool.Project.get_project_props().use_relative_project_path=True
        tool.Blender.get_bim_props().ifc_file=ifc.name
        bpy.context.preferences.filepaths.save_version=0
        status=bpy.ops.wm.save_as_mainfile(filepath=str(blend),compress=True,relative_remap=False)
        need(status=={"FINISHED"} and blend.is_file(),"saving .blend")
        report["blend_sha256"]=h(blend)
        report["saved_view"]="North up. All 13 IfcCovering and 13 IfcSpace hidden, not removed."
else:
    initial=json.loads((evidence/(stem+"-save.json")).read_text())
    comparable=lambda d:[{k:v for k,v in r.items() if k!='visible'} for r in d['products']]
    need(initial["ifc_sha256"]==h(path),"reopen digest")
    need(comparable(initial)==comparable(snap),"different geometry or link mapping")
    report["reopened_mesh_records_match"]=True
    if mode=="blend":
        need(snap["visible_meshes"]==150, ("unexpected view",snap["visible_meshes"]))
        need(initial["blend_sha256"]==report["reopened_blend_sha256"],"blend mismatch")
        need(all(r["visible"]==(r["ifc_class"] not in ("IfcCovering","IfcSpace")) for r in snap["products"]),"unexpected hidden elements")
report.update(snap)
report["ifc_sha256"]=h(ifc)
report["ifc_name"]=ifc.name
report["step_except_FILE_NAME_sha256"]=hashlib.sha256(canonical_step(ifc)).hexdigest()
(evidence/(stem+"-"+mode+".json")).write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
print("BONSAI_RESULT",json.dumps({k:v for k,v in report.items() if k!="products"},sort_keys=True))
