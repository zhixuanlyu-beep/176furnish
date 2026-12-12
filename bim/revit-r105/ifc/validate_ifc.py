"""File-based tests for the R10.5 baseline pair and independent C01 coordination variant.

Independently compare analytical prism volumes in mm to kernel tessellation in
metres. Do not mistake these checks for an Autodesk Revit import test.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

import ifcopenshell
from ifcopenshell import geom, validate
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.unit import calculate_unit_scale
import numpy as np

from export_ifc import HERE, SOURCE, build, inputs


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def volume_mm3(prism):
    assert prism.is_a('IfcExtrudedAreaSolid')
    assert prism.ExtrudedDirection.DirectionRatios == (0.,0.,1.)
    pts = [p.Coordinates for p in prism.SweptArea.OuterCurve.Points]
    assert pts[0]==pts[-1] and len(pts)>=5
    area = .5*sum(x*Y-X*y for (x,y),(X,Y) in zip(pts,pts[1:]))
    assert area>0 and prism.Depth>0
    return area*prism.Depth


def audit(path,layout,n,c01=False):
    events = validate.json_logger()
    validate.validate(str(path), events, express_rules=True)
    assert len(events.statements)==0, str(events.statements[:3])
    f = ifcopenshell.open(path)
    assert f.schema=='IFC4'
    assert calculate_unit_scale(f)==.001 and calculate_unit_scale(f,'AREAUNIT')==1.
    assert len({o.GlobalId for o in f.by_type('IfcRoot')})==len(f.by_type('IfcRoot'))
    items = [o for o in f.by_type('IfcProduct') if o.Representation]
    keys = {o.Name:o for o in items}
    assert len(keys)==len(items)
    classes = dict(sorted(Counter(o.is_a() for o in items).items()))
    assert [classes[k] for k in ('IfcSpace','IfcWall','IfcDoor','IfcWindow')]==[13,39,8,8]
    assert len(f.by_type('IfcOpeningElement'))==0
    assert set(f.by_type('IfcRelContainedInSpatialStructure')[0].RelatedElements)==set(f.by_type('IfcElement'))
    assert set(f.by_type('IfcBuildingStorey')[0].IsDecomposedBy[0].RelatedObjects)==set(f.by_type('IfcSpace'))
    assert {o.Name for o in f.by_type('IfcWall')}==set(layout['walls'])
    assert {o.Name for o in f.by_type('IfcDoor')}=={v['opening'] for v in layout['doors'].values()}
    for k,item in layout['furniture'].items():
        expected = not item['room'].startswith('Dining_') or item['room']==f'Dining_{n}'
        assert (k in keys)==expected
    for k in ('former_C_door','former_kitchen_door','C_west_opening'):
        assert k not in keys and k+'_header' not in keys
    assert 'robot_station' not in keys
    assert len(keys['family_entry'].Representation.Representations[0].Items)==2
    cfg = geom.settings()
    cfg.set('use-world-coords',True)
    bounds = {}
    area = {}
    greatest_error = 0.
    sweeps = tris = 0
    checks = {}
    for o in items:
        rep, = o.Representation.Representations
        assert rep.RepresentationType=='SweptSolid'
        analytic = sum(volume_mm3(prism) for prism in rep.Items)/1e9
        sweeps += len(rep.Items)
        mesh = geom.create_shape(cfg,o)
        coords = np.array(mesh.geometry.verts).reshape((-1,3))
        faces = np.array(mesh.geometry.faces).reshape((-1,3))
        assert np.isfinite(coords).all() and len(faces)
        tris += len(faces)
        T = coords[faces]
        v = float(np.einsum('ij,ij->i',T[:,0,:],np.cross(T[:,1,:],T[:,2,:])).sum()/6)
        err = abs(v-analytic)
        assert analytic>0 and v>0 and err < 1.e-8, (o.Name,v,analytic)
        greatest_error = max(greatest_error,err)
        b = np.round(np.concatenate([coords.min(axis=0), coords.max(axis=0)])*1000.,6).tolist()
        bounds[o.Name] = b
        props = get_pset(o,'R105_Reference')
        assert props['Revision']=='R10.5' and props['Source']
        if o.is_a('IfcSpace'):
            a = props['ConceptArea_m2']
            assert abs(a-v/2.8)<1.e-8
            area[o.Name] = round(a,6)
        if not props['Source'].startswith('furniture/') or not props['SourceRoom'].startswith('Dining_'):
            checks[o.Name] = [o.GlobalId,o.is_a(),b,round(v,8)]
    assert abs(sum(area.values())-121.446272)<1.e-8 and area['Bath_A']==2.38
    assert abs(sum(get_pset(o,'R105_Reference')['PlanArea_m2'] for o in f.by_type('IfcWall'))-13.12068)<1.e-8
    controls = {
        'island':[2300,-975,0,3900,-225,850],
        'Bath_A':[-420,8557,0,1280,9957,2800],
        'bedB':[740,4847,100,2740,6047,1050],
        'balconyA_connection_header':[-3572,-5260,2100,-1572,-5140,2800],
        'bath_door':[150,1195,15,1050,1230,2015],
        'shoe_infill':[-3380,2724,2400,-2480,3124,2800],
        'combi_steam_oven':[1900,-2998,650,2500,-2398,1100],
        'built_in_microwave':[1900,-2998,1200,2500,-2398,1580],
        'table'+str(n):[700 if n==4 else 500,-900,30,2300,-150,750],
    }
    controls['child_chair'] = [3356 if c01 else 3376,2994,30,3856 if c01 else 3876,3494,800]
    chair_props = get_pset(keys['child_chair'],'R105_Reference')
    assert chair_props['SourceX_mm']==3376
    if c01:
        assert chair_props['TuckedOffsetX_mm']==-20 and chair_props['Option']=='C01'
        assert chair_props['TuckedCentreX_mm']==3606 and chair_props['TuckedCentreY_mm']==3244
    else:
        assert 'TuckedOffsetX_mm' not in chair_props
    for k,b in controls.items():
        assert bounds[k]==b,(k,bounds[k],b)
    return checks, {
        'filename':path.name, 'sha256':checksum(path), 'schema':f.schema,
        'schema_and_express_messages':len(events.statements),
        'classes':classes, 'elements':len(f.by_type('IfcElement')),
        'products_with_geometry_checked':len(items), 'swept_solids':sweeps, 'triangles':tris,
        'max_abs_tessellated_volume_difference_m3':greatest_error,
        'net_reference_masks_m2':dict(sorted(area.items())),
        'mask_total_m2':round(sum(area.values()),6), 'wall_union_m2':13.12068,
        'checked_world_extents_mm':controls,
    }


def verify(source,folder,output):
    if not __debug__:
        raise SystemExit('Checks require assertions: do not use Python -O.')
    layout,style = inputs(source)
    summary = {'revision':'R10.5','commit':SOURCE,'ifcopenshell':ifcopenshell.version,
               'source_bytes_sha256':{p:checksum(source/p) for p in ('layout.json','style3d.json')},
               'autodesk_revit_tested':False, 'options':[]}
    controls = []
    with tempfile.TemporaryDirectory() as tmp:
        for n,c01 in ((4,False),(6,False),(4,True)):
            build(source,Path(tmp),n,c01=c01)
            suffix = '-C01' if c01 else ''
            path = folder/f'176furnish-R105-{n}p{suffix}.ifc'
            check,report = audit(path,layout,n,c01)
            controls.append(check)
            # Byte identity is expected in the pinned environment. Axis profile ordering may vary
            # across different GEOS builds; fail visibly rather than silently approving a diff.
            assert path.read_bytes()==(Path(tmp)/path.name).read_bytes(),str(path)+' replay differs'
            report['identical_rebuild'] = True
            summary['options'].append(report)
    assert controls[0]==controls[1], 'unrelated GUID, class, extent or volume changed'
    summary['matching_non_dining_product_records'] = len(controls[0])
    assert set(controls[0])==set(controls[2])
    changed = [k for k,v in controls[2].items() if controls[0][k]!=v]
    assert changed==['child_chair']
    before,after = controls[0]['child_chair'],controls[2]['child_chair']
    assert before[:2]==after[:2] and before[-1]==after[-1]
    assert np.array_equal(np.subtract(after[2],before[2]),[-20,0,0,-20,0,0])
    summary['C01_changed_non_dining_records']=changed
    summary['C01_scope']='Stored child chair west 20 mm only. No moving clearance or Revit claim.'
    payload = json.dumps(summary,indent=2,ensure_ascii=False)+'\n'
    if output:
        output.write_text(payload,encoding='utf-8')
    print(payload)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,default=HERE/'data')
    ap.add_argument('--folder',type=Path,default=HERE)
    ap.add_argument('--report',type=Path,help='optional JSON destination')
    args = ap.parse_args()
    verify(args.source,args.folder,args.report)
