"""Cross-check the integrated 176furnish design release; Python standard library only."""
import argparse
import copy
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re

BIM = Path(__file__).resolve().parent.parent
R = BIM.parent
OUT = BIM / "integrated"
B01, C02, REV, ARC = (BIM / d for d in
    ("bimcraft-b01", "bonsai-mep-c02", "revit-r105", "r105-deliverables"))
LAYOUT_SHA = "43d05041bb114d46940afd5bd437956f020de4da9d7da26662963cc46629ba45"
MAP = {"entry": "入户收纳", "laundry": "洗烘归柜", "guest": "客房入口"}
MODES = {
    "entry": "620 mm 方形；从户内侧门槛起；门 90°，换鞋凳收起，鞋柜关闭",
    "laundry": "620 mm 方形；北排椅未拉出，折叠台收起，不挂晾，不占用基站候选位",
    "guest": "620 mm 方形；幕布放下及单椅有人；止于客房 Y=−4200",
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"))

def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def stable(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"

def manifest(path):
    count = 0
    for s in path.read_text(encoding="utf-8-sig").splitlines():
        if not s.strip():
            continue
        digest, name = s.split(maxsplit=1)
        name = name.lstrip("*")
        root = path.parent / "PNG" if path.parent.name == "renders" else path.parent
        target = (root / name).resolve()
        assert target.is_relative_to(root.resolve()), name
        assert sha(target) == digest.lower(), (path, name)
        count += 1
    assert count > 0, path
    return count

def step(path):
    data = path.read_text(encoding="utf-8")
    lines = re.findall(r"^#(\d+)=(.*);$", data, flags=re.M)
    assert len(lines) == len(set(i for i, _ in lines)), path
    return dict(lines)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="Rebuild the integrated artifacts after checking inputs.")
    args = parser.parse_args()
    basepath = R / "data/layout.json"
    assert sha(basepath) == LAYOUT_SHA == sha(C02/"source/layout.json")
    base = load(R, "data/layout.json")
    b01 = load(B01, "layout-B01.json")
    checks = load(B01, "verification-B01.json")
    route = load(OUT, "routes-B01.json")
    mep_route = load(OUT, "route-mep-screen-B01.json")
    assert all(base[k] == b01[k] for k in ("rooms","walls","openings","doors","axes","units"))
    assert {k for k in base["furniture"] if base["furniture"][k] != b01["furniture"][k]} == {
        "bedD", "D_bedside", "family_side_table", "child_chair"}
    assert b01["furniture"]["child_chair"]["box"][0] == 3356
    for move in checks["placements"]:
        name=move["source_name"]
        before = base["furniture"][name]["box"]
        after = b01["furniture"][name]["box"]
        assert [after[i]-before[i] for i in range(2)] == move["translation_mm"][:2]
        assert after[2:] == before[2:]

    c02ifc=C02/"176furnish-R105-C01-MEP-C02.ifc"
    b01ifc=B01/"176furnish-B01-coordination.ifc"
    assert sha(c02ifc)==checks["ifc_input_sha256"] and sha(b01ifc)==checks["ifc_output_sha256"]
    c01 = step(REV/"ifc/176furnish-R105-4p-C01.ifc")
    c02 = step(c02ifc)
    active = step(b01ifc)
    assert len(c01) == 5881 and all(c02[k]==v for k,v in c01.items())
    assert set(c02)==set(active)
    changed=sorted(int(k) for k in active if c02[k]!=active[k])
    assert changed == [3336,5613,5783] == checks["ifc_only_changed_data_rows"]
    assert all(active[str(k)].startswith("IFCCARTESIANPOINT(") for k in changed)
    count=Counter(v.split("(",1)[0] for v in active.values())
    for name,value in checks["preserved"].items():
        if name=="IfcDistributionSystem":  # IfcOpenShell includes subclasses
            assert count["IFCDISTRIBUTIONSYSTEM"]+count["IFCDISTRIBUTIONCIRCUIT"]==value
        else:
            assert count[name.upper()]==value,(name,count[name.upper()],value)
    assert checks["ifc_schema_messages"]==0 and not checks["new_or_increased_AABB_overlap_over_1mm3"]

    lights=REV/"lighting/L06.csv"
    assert sha(lights)==sha(C02/"source/L06.csv")
    light_ids=[r["灯位编号"] for r in rows(lights)]
    mapping=rows(C02/"04-照明控制映射.csv")
    extra = [r for r in mapping if r["灯参考点ID"] == "L01-LV-CT"]
    assert len(extra) == 1 and "独立预留" in extra[0]["控制组（不是强电回路）"]
    light_groups = [r for r in mapping if r not in extra]
    mapped=[x for r in light_groups for x in r["灯参考点ID"].split("；")]
    cirtags={r["回路"] for r in rows(C02/"03-配电回路表.csv")}
    ifc_lights = count["IFCLIGHTFIXTURE"]
    assert len(light_ids)==ifc_lights==67 and Counter(light_ids)==Counter(mapped) and len(set(light_ids))==67
    assert len({r["控制组（不是强电回路）"] for r in light_groups})==32
    assert len(cirtags)==35 and all(r["馈线"] in cirtags for r in mapping)

    vent=ARC/"ventilation"
    vent_geometry=load(vent,"geometry.json")
    assert all(base["openings"][k]["box"] == v for k,v in vent_geometry["openings_mm"].items())
    vent_rows=rows(vent/"summary.csv")
    assert len(vent_rows)==len({v["case"] for v in vent_rows})==58
    vent_residual=max(abs(float(v["node_max_error_m3h"])) for v in vent_rows)
    assert vent_residual<1e-5

    integrated=copy.deepcopy(b01)
    reference=integrated.pop("workflow_routes")
    other_candidates=integrated.pop("route_candidates")
    integrated["workflow_routes"]={}
    integrated["coordination_release"]={
        "revision":"B01-integrated", "status":"设计协调，非施工或采购",
        "architecture_source_sha256":LAYOUT_SHA, "B01_source_sha256":sha(B01/"layout-B01.json"),
        "coordination_ifc":"../bimcraft-b01/176furnish-B01-coordination.ifc",
        "BIMCraft_native":"../bimcraft-b01/176furnish-B01.bimc",
        "reference_only_workflow_routes":reference,
        "reference_only_route_candidates":other_candidates,
    }
    for key,label in MAP.items():
        assert route[key]["4"]==route[key]["6"]
        if key == "laundry":
            assert route[key]["4"]["length_mm"] == 15295 and route[key]["4"]["min_to_obstacle_mm"] == 20
            assert sum(not s["hits"] and not s["outside_floor_mm2"] for v in route["laundry_chair_states"].values() for s in v) == 7
        t=route[key]["4"]
        assert not t["hits"] and t["outside_floor_mm2"]==0
        m=mep_route[key]
        integrated["workflow_routes"][label]={
            "points":t["waypoints_mm"], "width_mm":620, "modes":MODES[key],
            "building_furniture_min_gap_mm":t["min_to_obstacle_mm"],
            "C02_0_to_2000_mm_AABB_flags":len(m["C02_added_AABB_hits_in_0_to_2000_mm"]),
            "status":"design-screening-only",
        }
    assert [integrated["workflow_routes"][n]["C02_0_to_2000_mm_AABB_flags"] for n in MAP.values()]==[7,3,0]
    prior_route=load(B01,"routes-B01.json")["laundry"]["4"]
    current_route=route["laundry"]["4"]
    assert prior_route["waypoints_mm"][0]==current_route["waypoints_mm"][0]
    assert prior_route["waypoints_mm"][-1]==current_route["waypoints_mm"][-1]
    prior_flags=len(load(B01,"route-mep-screen-B01.json")["laundry"]["C02_added_AABB_hits_in_0_to_2000_mm"])
    assert prior_flags==16 and prior_route["min_to_obstacle_mm"]==10
    assert current_route["length_mm"]-prior_route["length_mm"]==520

    tests={
        "package_manifests":{p.relative_to(BIM).as_posix():manifest(p) for p in sorted(p for source in (B01, C02, REV, ARC) for p in source.rglob("SHA256SUMS.txt"))},
        "unchanged_architecture_layout_sha256":LAYOUT_SHA,
        "c01_ifc_DATA_rows_preserved_in_C02":len(c01),
        "B01_ifc_DATA_rows":len(active), "B01_changed_IFC_points":changed,
        "preserved_ifc_classes":checks["preserved"],
        "lighting_verified":{"reference_points":67,"controls":32,"independent_scene_control_reserves":1,"C02_circuits":35},
        "ventilation_reference":{"cases":58,"max_node_error_m3h":vent_residual,"openings_unchanged":True},
        "workflow_routes":integrated["workflow_routes"],
        "same_endpoints_laundry_comparison":{"length_mm":[prior_route["length_mm"],current_route["length_mm"]],"min_building_furniture_mm":[10,20],"C02_AABB_flags":[16,3]},
        "limits":["Not a construction, survey or procurement release.", "Ventilation is steady wind-only research, not mechanical airflow or monitoring.", "Entry and laundry working envelopes contain pre-existing MEP flags.", "Use BIMCraft native for editing and B01 coordination IFC only for IFC data exchange."],
    }
    for name, obj in (("layout-integrated.json",integrated),("verification-integrated.json",tests)):
        path=OUT/name
        content=stable(obj)
        if args.write:
            path.write_text(content,encoding="utf-8",newline="\n")
        else:
            assert path.read_text(encoding="utf-8")==content,name
    print("Pass: package hashes, immutable layout, C01/C02/B01 IFC, L06 controls, ventilation and routes.")

if __name__=="__main__":
    main()
