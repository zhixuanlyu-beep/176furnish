"""Compose the D01 trade-specific handoff without overwriting B01 or R10.5 artifacts."""
from pathlib import Path
import json,argparse,hashlib
here=Path(__file__).resolve().parent
bim=here.parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('mep',type=Path)
p.add_argument('circulation',type=Path)
p.add_argument('--out',type=Path,default=here/'layout-D01.json')
a=p.parse_args()
root=bim/'integrated'/'layout-integrated.json'
l=read(root)
original_rooms={k:l[k] for k in ('rooms','walls','openings','doors','furniture')}
assert len(l['hvac_paths'])==5 and len(l['service_points'])==13
base=l.pop('coordination_release')
historical={
    'description':'R10.5 参考候选，不代表已选设备或叠加于 C02/D01 的系统。重复点号须看版本。保留只供回溯。',
    'hvac_paths':l.pop('hvac_paths'),
    'service_points':l.pop('service_points'),
    'workflow_routes':base.pop('reference_only_workflow_routes'),
    'route_candidates':base.pop('reference_only_route_candidates')
}
if not a.mep.is_file():raise FileNotFoundError(a.mep)
actual=a.mep.resolve().relative_to(here)
circulation=a.circulation.resolve().relative_to(here)
new_guest=read(a.circulation)['adopted']['客房入口']
old_guest=l['workflow_routes']['客房入口']
assert new_guest['points'][0]==old_guest['points'][0] and new_guest['points'][-1]==old_guest['points'][-1]
assert new_guest['width_mm']==620 and new_guest['building_furniture_min_gap_mm']==34
assert new_guest['MEP_min_gap_mm']==43 and new_guest['C02_0_to_2000_mm_AABB_flags']==0
historical['B01_guest_workflow']=old_guest
l['workflow_routes']['客房入口']=new_guest
laundry=l['workflow_routes']['洗烘归柜']
laundry['status']='held-pending-door-swing-and-MEP-site-verification'
laundry['limitation']='原报告只检测门已开启后的携篮状态；主卧门按模型扫掠约 52–56° 与 L03-S0507.1 预留相交，须核实际门扇和立管载体。'

l['revision']='D01 | design coordination, not construction'
l['historical_reference_only']=historical
l['coordination_release']={
    'revision':'D01','status':'设计协调；现场放行仍未完成',
    'baseline_commit':'ea4219b9c90010fed278881ce0379893d89e04b1',
    'B01_integrated_layout_sha256':hashlib.sha256(root.read_bytes()).hexdigest(),
    'D01_coordination_IFC':actual.as_posix(),
    'B01_native_editable_layout_reference':'../bimcraft-b01/176furnish-B01.bimc',
    'workflow_note':'D01 客房入口沿用 B01 起终点，620 方形轨迹更新；入户维持 B01；洗烘保留原路径对照、明确暂缓。其他新候选只作对照。',
    'route_evidence':circulation.as_posix(),
    'lighting_control_note':'L06 为光学点索引；控制映射来自 C02，D01 图元拓扑更正不产生实体开关定型。',
    'field_points':'field/witnesses.json','field_checklist':'field/12区放样核验.csv',
}
for k,v in original_rooms.items():
    assert l[k]==v # geometry work in this branch is IFC fixed-interface topology, not new constraints
a.out.write_text(json.dumps(l,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
