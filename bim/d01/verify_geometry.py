"""Independent D01-vs-B01 IFC regression: retain exact geometric witnesses and compare port subgraphs."""
from collections import Counter
from pathlib import Path
import argparse,hashlib,json
import ifcopenshell as Ifc
import ifcopenshell.geom as geom
import numpy as np

home=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('candidate',type=Path)
p.add_argument('--out',type=Path)
args=p.parse_args()
ref=home.parent/'bimcraft-b01'/'176furnish-B01-coordination.ifc'

def req(condition,msg):
    if not condition: raise RuntimeError(msg)

def available(p):
    model=Ifc.open(str(p))
    req(model.schema=='IFC4',p)
    return model

def feature(model):
    # World geometry checked, not STEP instance number. Each triangle uses its three
    # coordinates in a stable order; identical model surfaces may have different meshing.
    settings=geom.settings()
    settings.set('use-world-coords',True)
    v=geom.iterator(settings,model,4)
    req(v.initialize(),'IFC geometry iterator')
    products={}
    while True:
        sh=v.get()
        el=model.by_id(sh.id)
        coords=np.array(sh.geometry.verts,dtype=np.float64).reshape(-1,3)
        f=np.array(sh.geometry.faces,dtype=np.int64).reshape(-1,3)
        pts=np.rint(coords*1e5).astype('<i8') # 0.01 mm
        # Keep face composition, ignoring vertex numbering and winding.
        canonical=np.sort(np.ascontiguousarray(pts[f]).view([('x','<i8'),('y','<i8'),('z','<i8')]),axis=1).view('<i8').reshape(-1,9)
        ordered=canonical[np.lexsort(canonical[:,::-1].T)]
        value=hashlib.sha256(ordered.tobytes()).hexdigest()
        req(el.GlobalId not in products,el.GlobalId)
        products[el.GlobalId]=(el.is_a(), getattr(el,'Tag',None), value)
        if not v.next():break
    return products

def relationships(m):
    owners={}
    for n in m.by_type('IfcRelNests'):
        for child in n.RelatedObjects:
            if child.is_a('IfcDistributionPort'):
                req(child.GlobalId not in owners,child.GlobalId)
                owners[child.GlobalId]=n.RelatingObject.GlobalId
    ports={e.GlobalId for e in m.by_type('IfcDistributionPort')}
    def pair(e):return e.RelatingPort.GlobalId,e.RelatedPort.GlobalId
    edges={pair(e) for e in m.by_type('IfcRelConnectsPorts')}
    req(set(owners)==ports,'unowned or multiply owned ports')
    req(len(edges)==len(m.by_type('IfcRelConnectsPorts')),'duplicate port pair')
    req(all(x in ports and y in ports for x,y in edges),'edge references missing port')
    return owners,edges

before=available(ref);after=available(args.candidate)
orig=feature(before);new=feature(after)
req(set(new)<=set(orig),'new geometry added without an explicit only-changes rule')
req(all(new[k]==orig[k] for k in new),'retained IFC geometry, name or type changed')
removed=set(orig)-set(new)
req(removed and all(orig[k][0] in ('IfcCableCarrierSegment','IfcCableCarrierFitting') for k in removed), 'unexpected removed products')
p0,r0=relationships(before);p1,r1=relationships(after)
removed_owner_ports={k for k,v in p0.items() if v in removed}
cut_attachment_ports={v for x,y in r0 for u,v in ((x,y),(y,x)) if u in removed_owner_ports and p0[v] not in removed}
# A removed spur also removes its own junction-side socket; all other
# retained owners and port GUIDs must match exactly.
req(p1=={k:v for k,v in p0.items() if k not in removed_owner_ports|cut_attachment_ports},'retained ports changed ownership')
req(r1=={(x,y) for x,y in r0 if x in p1 and y in p1},'retained port pair changed')
classes=['IfcWall','IfcDoor','IfcWindow','IfcSpace','IfcDistributionCircuit','IfcDistributionSystem','IfcLightFixture']
def gids(m,tag):return {e.GlobalId for e in m.by_type(tag)}
for klass in classes:
    req(gids(before,klass)==gids(after,klass),'protected identity set differs: '+klass)
witnesses=('CW-0022.1','L03-S0507.1','L03-LT-AN-01','family_entry_header','FA-0086.1','EA-0098.1')
tags={tag for k,tag,value in new.values()}
req(all(tag in tags for tag in witnesses),'one field location not retained')
result={
 'B01_input_sha256':hashlib.sha256(ref.read_bytes()).hexdigest(),
 'D01_input_sha256':hashlib.sha256(args.candidate.read_bytes()).hexdigest(),
 'represented_products':[len(orig),len(new)],
 'retained_geometries_equal_count':len(new),
 'removed_by_type':dict(sorted(Counter(orig[k][0] for k in removed).items())),
 'removed_GUID_to_tag':{k:orig[k][1] for k in sorted(removed)},
 'ports':[len(p0),len(p1)],
 'connections':[len(r0),len(r1)],
 'removed_attachment_ports':sorted(cut_attachment_ports),
 'protected_classes':{k:len(gids(after,k)) for k in classes},
 'verified_field_locations':list(witnesses),
 'limits':'Quantized world mesh triangles at 0.01 mm; intended single-tool repeatability, not survey accuracy. Port topology check does not certify circuit wiring, HVAC, hydraulic or physical installation.',
}
blob=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
if args.out:args.out.write_text(blob,encoding='utf-8')
print(blob,end='')
