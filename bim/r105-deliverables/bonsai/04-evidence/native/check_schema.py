"""Validate IFC4 EXPRESS in IfcOpenShell and compare fresh Bonsai process reports."""
from pathlib import Path
import sys, json, hashlib
import ifcopenshell, ifcopenshell.validate as v
from collections import Counter
D=Path(sys.argv[1]).resolve()
E=D/'evidence'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(ok,why):
    if not ok:raise RuntimeError(why)
summary=[]
for option in ('4p-C01','4p','6p'):
    prefix='176furnish-R105-'+option
    path=D/(prefix+'-Bonsai.ifc')
    log=v.json_logger()
    v.validate(str(path),log,express_rules=True)
    need(not log.statements,str(log.statements)[:1000])
    print(option, 'EXPRESS messages:',len(log.statements),flush=True)
    first=json.loads((E/(prefix+'-save.json')).read_text())
    second=json.loads((E/(prefix+'-open.json')).read_text())
    need(first["only_FILE_NAME_header_changed"] and second["reopened_mesh_records_match"],"native round trip")
    need(first['ifc_sha256']==second['ifc_sha256']==digest(path),'fingerprint')
    need(first['products']==second['products'],"reopen equivalent")
    f=ifcopenshell.open(path)
    need("Bonsai" in f.header.file_name.originating_system, "IFC not saved in Bonsai")
    need(Counter(o.GlobalId for o in f.by_type('IfcProduct') if o.Representation)==Counter(r["guid"] for r in first["products"]),"GUID coverage")
    row={k:first[k] for k in ('option','schema','classes','objects','linked_meshes','ifc_name','ifc_sha256',
        'step_except_FILE_NAME_sha256','only_FILE_NAME_header_changed','world_bounds_mm','concept_masks_m2',
        'max_bbox_delta_mm','max_volume_delta_m3','blender','bonsai','ifcopenshell')}
    row.update(fresh_Bonsai_IFC_reopen=True,schema_and_express_messages=len(log.statements))
    if option=='4p-C01':
        b=json.loads((E/(prefix+'-blend.json')).read_text())
        need(b['relocated'] and b['reopened_mesh_records_match'] and b["visible_meshes"]==150
            and b['reopened_blend_sha256']==digest(path.with_suffix('.blend')),'paired .blend')
        row.update(relocated_sibling_IFC_reopen=True,visible_blend_meshes=150,blend_sha256=b['reopened_blend_sha256'])
    summary.append(row)
path=E/'Bonsai-summary.json'
path.write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
print('PASS:',len(summary),'Bonsai IFC4 models and one relocated Blender view.')
