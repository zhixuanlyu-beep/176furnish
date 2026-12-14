"""Optional IfcOpenShell probe for the controls, carrier tags and end points in review.py."""
from collections import Counter
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as element
import ifcopenshell.util.placement as placement
import ifcopenshell.util.unit as unit
import numpy as np

from review import CN, DIM, LIVE, LR, LV, check, ifc_tag, networks


def probe(data,path):
    f = ifcopenshell.open(str(path))
    check(f.schema == 'IFC4' and unit.calculate_unit_scale(f)==.001, 'expected IFC4 in mm')
    n = data['graph']['nodes']
    systems = data['graph']['systems']
    check(Counter(s.Name for s in f.by_type('IfcSpace')) ==
          Counter([k for k in CN if k != 'Hall']+['Hall_1','Hall_2']), 'IFC spaces')
    check([s.Name for s in f.by_type('IfcBuildingStorey')]==['L01'], 'IFC storey')
    check(Counter(x.GlobalId for x in f.by_type('IfcDistributionCircuit')) ==
          Counter(systems[s]['ifc_guid'] for s in data['graph']['circuits']), 'IFC circuits')
    expected = {k:v for k,v in n.items() if v['kind'] in LIVE or '-LG-' in k or k==LV}
    check(len(expected)==186, 'control probe scope')
    selected = {ifc_tag(k) for k in expected}
    parent,_,traces = networks(data)
    segments = {parent[t]['id']+'.1':parent[t] for k in expected for t in traces[k][:-1]}
    selected |= segments.keys()
    objects = [o for o in f.by_type('IfcElement') if o.Tag in selected]
    by_tag = {o.Tag:o for o in objects}
    check(len(objects)==len(by_tag) and by_tag.keys()==selected,'missing / duplicate IFC Tag')
    for cls,kind in [('IfcLightFixture','LIGHT'),('IfcSwitchingDevice','SW'),('IfcOutlet','OUT')]:
        check(Counter(o.Tag for o in f.by_type(cls)) ==
              Counter(ifc_tag(k) for k,v in expected.items() if v['kind']==kind),cls)
    cfg = ifcopenshell.geom.settings()
    cfg.set(cfg.USE_WORLD_COORDS,True)

    def bbox(o):
        shape = ifcopenshell.geom.create_shape(cfg,o)
        verts = np.array(shape.geometry.verts).reshape(-1,3)*1000
        return verts.min(axis=0),verts.max(axis=0)

    def membership(o,sid):
        rel = [r.RelatingGroup.GlobalId for r in o.HasAssignments if r.is_a('IfcRelAssignsToGroup')]
        check(rel==[systems[sid]['ifc_guid']], 'IFC feeder '+o.Tag)

    def ports(o):
        return {p.Name:placement.get_local_placement(p.ObjectPlacement)[:3,3]
                for r in o.IsNestedBy for p in r.RelatedObjects if p.is_a('IfcDistributionPort')}

    def match(a,b):
        return np.allclose(a,b,rtol=0,atol=1e-5)

    for k,v in expected.items():
        obj = by_tag[ifc_tag(k)]
        check(obj.GlobalId==data['guid'][ifc_tag(k)],'GUID '+k)
        membership(obj,v['sys'])
        ps = ports(obj)
        check(ps and all(match(x,v['xyz']) for x in ps.values()),'IFC port '+k)
        lo,hi = bbox(obj)
        if k==LR:
            check(np.all(lo<=v['xyz']) and np.all(v['xyz']<=hi), 'floor lamp light point')
            continue
        props = element.get_pset(obj,'MEP_Coordination')
        check(props['PointId']==k and props['Room']==v['room'] and props['System']==v['sys'],k)
        check(props.get('LightingControlGroup')==v.get('lighting_group'), k)
        check(match([props['Nominal'+a+'_mm'] for a in 'XYZ'],v['xyz']),k)
        check(match((hi+lo)/2,v['xyz']),'IFC shape centre '+k)
        if v['kind'] in DIM:
            check(match(hi-lo,DIM[v['kind']]),'IFC envelope '+k)
        if v['kind']=='J':
            check(obj.is_a('IfcJunctionBox'),k)
    for tag,e in segments.items():
        obj = by_tag[tag]
        membership(obj,e['sys'])
        ps = ports(obj)
        check(match(ps['IN'],e['pts'][0]) and match(ps['OUT'],e['pts'][1]),tag)
        if n[e['b']]['kind'] in DIM:
            lo,hi = bbox(obj)
            check(match((hi-lo)[:2], [e['size']]*2) and
                  match([lo[2],hi[2]],sorted(p[2] for p in e['pts'])),tag)
    print(f'{path.name}: {len(expected)} endpoints/boxes, {len(segments)} carrier segments verified.')
