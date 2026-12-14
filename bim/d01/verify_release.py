"""Verify the D01 coordination branch's files and lineage (Python standard library)."""
import argparse,csv,hashlib,json,re
from pathlib import Path
from urllib.parse import unquote,urlsplit

d=Path(__file__).resolve().parent
bim=d.parent
root=bim.parent

def need(v,msg):
    if not v:raise RuntimeError(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):
    return json.loads(p.read_text(encoding='utf-8'))
def manifests():
    for p in sorted(d.rglob('*')):
        if not p.is_file() or p in (d/'SHA256SUMS.txt',d/'.gitattributes'):continue
        need(p.resolve().is_relative_to(d.resolve()) and not p.is_symlink(),f'not contained: {p}')
        rel=p.relative_to(d)
        need(not any(part.startswith('.') or part=='__pycache__' for part in rel.parts) and
            p.suffix.lower() in ('.ifc','.json','.csv','.md','.py','.pdf','.png','.txt','.svg','.bcfzip','.html'),f'unexpected artifact: {rel}')
        yield f'{sha(p)}  {rel.as_posix()}\n'
def check_relative(p):
    for url in re.findall(r'\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
        u=urlsplit(url)
        if not u.scheme and u.path:
            q=(p.parent / unquote(u.path)).resolve()
            need(q.is_relative_to(root.resolve()) and q.exists(),f'broken local link in {p}: {url}')

a=argparse.ArgumentParser(description=__doc__)
a.add_argument('--rebuild-manifest',action='store_true')
opts=a.parse_args()
base=load(bim/'integrated'/'layout-integrated.json')
layer=load(d/'layout-D01.json')
need(all(base[k]==layer[k] for k in ('walls','openings','doors','rooms','furniture','axes','units')), 'authored architecture/furniture change unexpected')
for k in ('hvac_paths','service_points'):
    need(k not in layer and base[k]==layer['historical_reference_only'][k],f'history promoted: {k}')
need(len(layer['historical_reference_only']['hvac_paths'])==5,'legacy HVAC five rows')
need(len(layer['historical_reference_only']['service_points'])==13,'legacy service points 13 rows')
guest=layer['workflow_routes']['客房入口']
need(guest['length_mm']==3822 and guest['MEP_min_gap_mm']==43 and guest['building_furniture_min_gap_mm']==34,'guest improvement evidence absent')
need(layer['workflow_routes']['洗烘归柜']['status'].startswith('held-'),'laundry hold must remain')
need(guest['points'][0]==base['workflow_routes']['客房入口']['points'][0] and guest['points'][-1]==base['workflow_routes']['客房入口']['points'][-1],'guest endpoints changed')
old=bim/'bimcraft-b01'/'176furnish-B01-coordination.ifc'
candidate=(d/layer['coordination_release']['D01_coordination_IFC']).resolve()
need(candidate.is_relative_to(d.resolve()),candidate)
report=load(d/'geometry-regression.json')
need(report['B01_input_sha256']==sha(old) and report['D01_input_sha256']==sha(candidate), 'IFC evidence mismatch')
need(report['protected_classes']=={'IfcWall':39,'IfcDoor':8,'IfcWindow':8,'IfcSpace':13,'IfcDistributionCircuit':35,'IfcDistributionSystem':49,'IfcLightFixture':67},'protected class counts')
g0,g1=report['represented_products']
need(g0==2970 and g1==report['retained_geometries_equal_count']==2956,'retained shape count')
mep=load(d/'mep'/'review.json')
for rel, expected in mep['inputs'].items():
    p = (root / rel).resolve()
    need(p.is_relative_to(root.resolve()) and sha(p)==expected,'wrong original MEP input: '+rel)
need(layer['coordination_release']['B01_integrated_layout_sha256']==sha(bim/'integrated'/'layout-integrated.json'),'D01 overlay is not anchored to B01 layout')
removed = {row[k] for row in mep['removed'] for k in ('node_guid','segment_guid')}
need(removed==set(report['removed_GUID_to_tag']),'removed IFC geometry and graph delta disagree')
need(mep['outputs'][candidate.name]==sha(candidate),'MEP IFC hash mismatch')
need(mep['outputs']['coordination-D01.json']==sha(d/'mep'/'coordination-D01.json'),'MEP JSON hash mismatch')
need(mep['after']['logical_edges']==407 and mep['after']['circuits']==35 and mep['after']['original_points']==469,'MEP required retention')
need(mep['after']['ports']==report['ports'][1]==5492 and mep['after']['connections']==report['connections'][1]==2746,'MEP topology count mismatch')
need(mep['express_findings']==0 and mep['same_logical_and_root_paths'] is True,'IFC schema or path equivalence not confirmed')
need(load(d/'layout'/'circulation.json')['candidate_ifc_sha256']==sha(candidate),'circulation replay is stale')
for file_name,count in [('control-index.csv',68),('panel-holds.csv',10),('room-matrix.csv',12),('legacy-services.csv',13)]:
    with (d/'qa'/file_name).open(encoding='utf-8-sig',newline='') as f:
        need(len(list(csv.reader(f)))==count+1,'unexpected crosswalk row count: '+file_name)

draw=load(d/'visual'/'渲染核验.json')
need(draw['ifc_products_with_geometry']==g1 and draw['input_ifc_sha256']==sha(candidate),'render is stale')
need(len(list((d/'visual').glob('0[1-6]-*.png')))==6,'six images required')
need((d/'visual'/'176furnish-D01-MEP-V02.pdf').stat().st_size>500000,'incomplete trade render booklet')
with (d/'field'/'12区放样核验.csv').open(encoding='utf-8-sig',newline='') as f:
    checks=list(csv.reader(f))
need(len(checks)==13 and all(row[-2:]==['',''] for row in checks[1:]),'field should remain unmeasured')
edges=load(d/'field'/'witnesses.json')
need(edges['base_ifc_sha256']==sha(old) and set(edges['field_points'])=={'P1','P2','P3'},'P1-P3 anchored to inherited IFC')
for p in sorted(d.rglob('*.md')):
    check_relative(p)
content=''.join(manifests())
if opts.rebuild_manifest:
    (d/'SHA256SUMS.txt').write_text(content,encoding='utf-8',newline='\n')
else:
    need((d/'SHA256SUMS.txt').read_text(encoding='utf-8')==content,'D01 manifest mismatch')
print(f'D01: {len(content.splitlines())} files verified; {g1} unchanged retained meshes, architecture frozen; source, visuals, and links match.')
