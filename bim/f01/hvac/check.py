"""F01 HVAC evidence intake; electronic completeness is not field approval.

Run from a project checkout: python3 -B bim/f01/hvac/check.py
An external observation file can be supplied with --record PATH.
"""
import argparse
from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
from math import dist, isfinite
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IFC = "bim/d01/mep/176furnish-D01-MEP.ifc"
B01 = "bim/bimcraft-b01/176furnish-B01-coordination.ifc"
COORD = "bim/d01/mep/coordination-D01.json"
REVIEW = "bim/d01/mep/review.json"
WITNESSES = "bim/d01/field/witnesses.json"
FROZEN = {
    B01: "7aa6b6739eb2bad0dfe8c4bc9daabaa706cec61e2e0ca6c7d6cd3a1e7cbe574a",
    IFC: "86d94a3130c0d08dc5106f37f11985327c868571daec8fd2d5c021de6b17fc66",
    COORD: "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520",
    REVIEW: "c5012f983d647a3ed34aa6417b514e08c1bda55407302a8cf946a72e566e21a6",
    WITNESSES: "d620d7f9a915ed51094b978d52361c75e17fa7e7357fa72f806f24e7e22d1083",
    "bim/e01/HVAC.md": "7c26507d2a27f33bb66376492e82adbe5f76dbc95d4937bc9cab73ab64e704ff",
}
FRESH_LEGS = {"FA": "FA-0081", "EA": "EA-0093"}
P3_LEGS = {"FA-0086", "EA-0098"}
ROUTES = ("保留既有通道", "合法绕行", "分区重做")
HOOD_TERMINALS = ("FA-T-A", "FA-T-B", "FA-T-D", "FA-T-F", "FA-T-L",
                  "EA-T-F", "EA-T-L", "EA-T-C")
CLOSED_CASES = ("三卧与家庭厅门关", "三卧门关家庭厅门开")
ROOMS = {
    "A": "FA-T-A", "B": "FA-T-B", "D": "FA-T-D", "F": "FA-T-F",
}
CONDENSATE = {f"CD-{i}-OUT": f"CD-{102+2*i:04}" for i in range(1, 6)}
TEMPLATE = HERE / "witness.blank.json"


def require(condition, error):
    if not condition:
        raise ValueError(error)


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, f"重复键：{k}")
        result[k] = v
    return result


def bad_constant(value):
    raise ValueError(f"不能用 {value} 作为实测数值")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique_object, parse_constant=bad_constant)


def blank():
    return {
        "schema": "176-f01-hvac-witness-v1",
        "model_sha256": FROZEN[IFC],
        "site": {k: None for k in (
            "visit_date", "datum_mm_ref", "drawing_revision", "instrument_log_ref",
            "photo_index_ref", "building_contact_ref")},
        "routing": {
            "option": None,
            "p3_disposition_ref": None,
            "route_sheet_ref": None,
            "opening_permission_ref": None,
            "structure_review_ref": None,
            "fire_review_ref": None,
            "overall_clashes_review_ref": None,
            "service_clearance_ref": None,
            "pressure_and_acoustic_basis_ref": None,
            "continuous_protected_route": None,
            "retains_current_eight_terminal_connections": None,
            "sections": [],
        },
        "exterior": {
            "pairing_and_separation_ref": None,
            "contamination_and_reentry_review_ref": None,
            "stated_independent_outside_openings": None,
            "FA": dict(path_ref=None, as_built_photo_ref=None, route_continuous_to_outside=None),
            "EA": dict(path_ref=None, as_built_photo_ref=None, route_continuous_to_outside=None),
        },
        "transfer": {
            "accepted_basis_ref": None,
            "prior_duct_and_controls_release_ref": None,
            "background_ref": None,
            "run_config_ref": None,
            "closed_runs": [dict(
                condition=condition,
                terminals_m3h={k: None for k in HOOD_TERMINALS},
                unintended_terminal_reverse_observed=None,
                rooms={room: dict(
                    path_proof_ref=None,
                    flow_direction=None,
                    inside_minus_hall_pa=None,
                    occupied_point_laeq_dba=None,
                    background_laeq_dba=None,
                    occupied_point_air_speed_mps=None,
                    criterion_review_ref=None,
                ) for room in ROOMS},
            ) for condition in CLOSED_CASES],
            "open_door_baseline_ref": None,
            "kitchen_bath_independent_condition_ref": None,
        },
        "drainage": {
            key: dict(
                route_approval_ref=None, receiver_ref=None,
                test_record_ref=None, leak_or_backflow_seen=None,
                elevations_mm=None, uncertainty_mm_per_point=None,
                surveyed_floor_ref=None, installation_state_ref=None,
            )
            for key in CONDENSATE
        },
    }


def sources():
    source = {}
    for rel, digest in FROZEN.items():
        raw = (ROOT / rel).read_bytes()
        require(sha256(raw).hexdigest() == digest, f"冻结源已变更，需重做 F01 绑定：{rel}")
        if rel.endswith(".json"):
            source[rel] = parse(raw)
    coords, review, witnesses = (source[k] for k in (COORD, REVIEW, WITNESSES))
    require(review["outputs"]["176furnish-D01-MEP.ifc"] == FROZEN[IFC] and
            witnesses["base_ifc_sha256"] == FROZEN[B01], "IFC 证据匹配失败")
    return coords, review, witnesses


def path_counts(edges, removed=()):
    derived = defaultdict(set)
    legs = {}
    adj = defaultdict(list)
    for e in edges.values():
        if e["sys"] in ("FA", "EA") and e["id"] not in removed:
            adj[e["a"]].append(e)
    for t in HOOD_TERMINALS:
        sys, _, _ = t.split("-")
        upstream, downstream = (sys + "-EXT", t) if sys == "FA" else (t, sys + "-EXT")

        def walk(start, end, visited=()):
            if start == end:
                yield visited
            else:
                for e in adj[start]:
                    require(e["id"] not in visited, "循环")
                    yield from walk(e["b"], end, visited + (e["id"],))

        paths = list(walk(upstream, downstream))
        require(len(paths) <= 1, f"多条路径：{t}")
        if paths:
            legs[t] = paths[0]
            for e in paths[0]:
                derived[e].add(t)
    return legs, derived


def model_evidence(coords, review, witnesses):
    hvac = review["hvac"]
    cut = witnesses["field_points"]["P3"]
    entry = hvac["family_entry"]
    edges = {e["id"]: e for e in coords["edges"]}
    segs = {s["id"]: s for s in coords["segments"]}
    stops = {r["id"]: r for r in hvac["clashes"]}
    routes, by_edge = path_counts(edges)
    require(set(routes) == set(HOOD_TERMINALS), "D01 外气路径改变")
    require(cut["cut_Y_mm"] == 2784 and cut["model_tags"] ==
            ["family_entry_header", "FA-0086.1", "EA-0098.1"], "P3 基准")
    require(entry["duct_intersection_xyz_mm"] == cut["duct_geom_overlap_xyz_mm"] ==
            [185.0, 1980.0, 155.0], "P3 相交体")
    for tag in cut["model_tags"]:
        bb = [v for xyz in review["protected"][tag]["bounds_mm"] for v in xyz]
        require(bb == witnesses["world_AABB_xyz_minmax_mm"][tag], f"B01 → D01 断面：{tag}")
    height = entry["header_mm"][0][2] - entry["door_leaf_top_mm"]
    diameters = [segs[k]["d"] for k in cut["model_tags"][1:]]
    require(height == 85 and [d - height for d in diameters] == [100, 100], "P3 模型净高")
    require({tag for tag in stops["V14"]["tags"]} ==
            {"EA-0098.1", "family_entry_header"} and {tag for tag in stops["V15"]["tags"]} ==
            {"FA-0086.1", "family_entry_header"}, "V14/V15")
    no_p3, _ = path_counts(edges, P3_LEGS)
    no_exterior, _ = path_counts(edges, FRESH_LEGS.values())
    require(sorted(set(routes) - set(no_p3)) == ["EA-T-F", "FA-T-A", "FA-T-B", "FA-T-F"] and
            not no_exterior and not by_edge["EA-0099"], "本地连接反证")
    filtered = {i: {tag.split(".")[0] for tag in r["tags"] if tag in segs}
                for i, r in stops.items()}
    focus = P3_LEGS.union(FRESH_LEGS.values())
    remaining = {t: [i for i, affected in filtered.items()
                     if not (focus & affected) and affected.intersection(path)]
                 for t, path in routes.items()}
    require(len(filtered) == 23 and all(remaining.values()), "残余交叠复核")
    final = edges["CD-0112"]["pts"][-2:]
    rise = round(final[0][2] - final[1][2], 3)
    require(dist(*[p[:2] for p in final]) == 170 and rise == 3.74, "CD-0112 复核")
    return dict(p3_gap_mm=height, p3_bare_height_shortfall_mm=diameters[0]-height,
                full_paths=len(routes), paths_without_p3=len(no_p3),
                paths_without_both_exterior_legs=len(no_exterior),
                residual_hits=remaining, CD_5_last_drop_mm=rise)


def strict_shape(value, shape, label):
    if isinstance(shape, dict):
        require(isinstance(value, dict) and set(value) == set(shape), f"字段变动：{label}")
        for key in shape:
            strict_shape(value[key], shape[key], f"{label}.{key}")
    elif isinstance(shape, list):
        require(isinstance(value, list), f"列表格式不合：{label}")
        if shape:
            require(len(shape) == len(value), f"工况缺项：{label}")
            for i, item in enumerate(shape):
                strict_shape(value[i], item, f"{label}[{i}]")
    elif shape is not None:
        require(value == shape, f"固定标签变动：{label}")


def present(ref):
    return isinstance(ref, str) and bool(ref.strip())


def refs_present(d):
    missing = []
    for k, v in d.items():
        if v is None or v == "":
            missing.append(k)
        else:
            require(present(v), f"应填项目档案引用：{k}")
    return missing


def number(value, label, *, signed=False, positive=False):
    if value is None:
        return False
    require(type(value) in (float, int) and isfinite(value) and
            (signed or value >= 0) and (not positive or value > 0), f"数值格式或单位错误：{label}")
    return True


def flag(value, label):
    require(value is None or type(value) is bool, f"用 true/false/null：{label}")
    return value


def evaluate(record):
    strict_shape(record, blank(), "witness")
    site = record["site"]
    if site["visit_date"] is not None:
        require(isinstance(site["visit_date"], str), "复测日期应为 YYYY-MM-DD")
        require(date.fromisoformat(site["visit_date"]).isoformat() == site["visit_date"], "复测日期")
    missing_site = refs_present(site)
    groups = {}
    route = record["routing"]
    selected = route["option"]
    require(selected is None or selected in ROUTES, "路线决策值不在约定中")
    gates = {}
    if selected is None:
        gates["route"] = "待选择"
    elif selected == ROUTES[2]:
        gates["route"] = "分区方案需另编、另审，禁止用本表替代"
    else:
        gates["route"] = "现有接口方案的证据收集"
    refs = {
        k: v for k, v in route.items() if k not in (
            "option", "continuous_protected_route", "retains_current_eight_terminal_connections",
            "sections")
    }
    incomplete_route = refs_present(refs)
    route_flags = [flag(route[k], k) for k in (
        "continuous_protected_route", "retains_current_eight_terminal_connections")]
    margins = []
    seen = set()
    section_keys = {
        "section_id", "legs", "arrangement", "clear_w_mm", "clear_h_mm",
        "items", "interduct_gap_mm", "uncertainty_w_mm", "uncertainty_h_mm", "evidence_ref",
    }
    for s in route["sections"]:
        require(isinstance(s, dict) and set(s) == section_keys, "断面字段")
        key = s["section_id"]
        require(present(key) and key not in seen, "断面编号空白或重复")
        seen.add(key)
        require(isinstance(s["legs"], list) and len(s["legs"]) in (1, 2) and
                all(leg in FRESH_LEGS for leg in s["legs"]) and
                len(set(s["legs"])) == len(s["legs"]), f"风管断面必须是独立的 FA/EA 标记：{key}")
        arrangement = s["arrangement"]
        require(arrangement in ({"single"} if len(s["legs"]) == 1 else {"side", "stack"}),
                f"断面排布方式：{key}")
        require(isinstance(s["items"], dict) and set(s["items"]) == set(s["legs"]), "断面风管缺项")
        ws, hs = [], []
        for leg, item in s["items"].items():
            require(isinstance(item, list) and len(item) == 2 and
                    all(number(x, f"{key}/{leg}", positive=True) for x in item), "安装包络缺项")
            w, h = item
            ws.append(w)
            hs.append(h)
        for label in ("clear_w_mm", "clear_h_mm", "uncertainty_w_mm",
                      "uncertainty_h_mm", "interduct_gap_mm"):
            require(number(s[label], f"{key}/{label}",
                           positive=label.startswith("clear_")), f"断面量测未填全：{key}")
        gap = s["interduct_gap_mm"]
        require(len(ws) == 2 or gap == 0, "单管断面不填管间距")
        w_need = sum(ws) + gap if arrangement == "side" else max(ws)
        h_need = sum(hs) + gap if arrangement == "stack" else max(hs)
        require(present(s["evidence_ref"]), f"断面量测无证据引用：{key}")
        margins.append(dict(section=key, legs=s["legs"],
                            width_mm=round(s["clear_w_mm"]-s["uncertainty_w_mm"]-w_need, 6),
                            height_mm=round(s["clear_h_mm"]-s["uncertainty_h_mm"]-h_need, 6)))
    families = {leg for m in margins for leg in m["legs"]}
    exterior = record["exterior"]
    ex_refs = refs_present({k: exterior[k] for k in (
        "pairing_and_separation_ref", "contamination_and_reentry_review_ref")})
    ex_flags = [flag(exterior["stated_independent_outside_openings"], "external independence")]
    for leg in FRESH_LEGS:
        leaf = exterior[leg]
        ex_refs += refs_present({k: v for k, v in leaf.items() if k.endswith("_ref")})
        ex_flags.append(flag(leaf["route_continuous_to_outside"], leg))
    common = not missing_site
    geom_failure = any(min(m["width_mm"], m["height_mm"]) <= 0 for m in margins)
    gates["cross_section"] = margins
    groups["P3"] = ("现场/初筛不通过" if False in route_flags or geom_failure else
                    "另案会审" if selected == ROUTES[2] else
                    "证据可送审" if selected in ROUTES[:2] and common and not incomplete_route
                    and all(route_flags) and families == set(FRESH_LEGS) else "待核")
    groups["EXTERIOR"] = ("现场/初筛不通过" if False in ex_flags else
                          "证据可送审" if common and all(ex_flags) and not ex_refs else "待核")
    tr = record["transfer"]
    tr_refs = refs_present({k: v for k, v in tr.items() if k != "closed_runs"})
    reversed_air = [
        flag(run["unintended_terminal_reverse_observed"], run["condition"])
        for run in tr["closed_runs"]
    ]
    for run in tr["closed_runs"]:
        for k, value in run["terminals_m3h"].items():
            if not number(value, f"{run['condition']}：{k}"):
                tr_refs.append(k)
        for room, obs in run["rooms"].items():
            tr_refs.extend(refs_present({k: v for k, v in obs.items() if k.endswith("_ref")}))
            require(obs["flow_direction"] in (None, "房内到厅", "厅到房内", "无稳定方向"),
                    f"{room} 的实测方向不在约定中")
            if obs["flow_direction"] is None:
                tr_refs.append("flow_direction")
            for k, value in obs.items():
                if k.endswith(("_pa", "_dba", "_mps")) and not number(value, f"{room}：{k}",
                                                                      signed=k.endswith("_pa")):
                    tr_refs.append(k)
    groups["TRANSFER"] = ("现场/初筛不通过" if True in reversed_air else
                          "证据可送审" if common and not tr_refs
                          and all(r is False for r in reversed_air) else "待核")
    drain_margins = {}
    for key, obs in record["drainage"].items():
        missing = refs_present({k: v for k, v in obs.items() if k.endswith("_ref")})
        seen_leak = flag(obs["leak_or_backflow_seen"], key)
        z = obs["elevations_mm"]
        u = obs["uncertainty_mm_per_point"]
        require((z is None) == (u is None), f"{key} 标高必须与单点不确定度一齐填写")
        safe = None
        if z is not None:
            require(isinstance(z, list) and isinstance(u, list) and len(z) == len(u) >= 3 and
                    all(number(x, key, signed=True) for x in z) and
                    all(number(x, key) for x in u), f"{key} 逐测点格式错误")
            safe = min(a-b-ua-ub for a, b, ua, ub in zip(z, z[1:], u, u[1:]))
            drain_margins[key] = round(safe, 6)
        groups[key] = ("现场/初筛不通过" if seen_leak is True or (safe is not None and safe <= 0)
                       else "证据可送审" if common and not missing and seen_leak is False
                       and safe is not None else "待核")
    return {"record_status": groups, "routing_evidence": gates,
            "minimum_condensate_vertical_margin_mm": drain_margins,
            "actual_release": "HOLD: 本表不产生法定或施工放行"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", type=Path, help="outside-repository observation copy")
    p.add_argument("--require-record-ready", action="store_true", help="exit 2 if not all groups ready for review")
    a = p.parse_args()
    try:
        model = model_evidence(*sources())
        packaged = parse(TEMPLATE.read_bytes())
        require(packaged == blank(), "发布模板不是全空模板，不能替换真实测量")
        r = evaluate(parse(a.record.read_bytes()) if a.record else packaged)
    except (ValueError, TypeError, AttributeError, KeyError, OSError) as err:
        p.exit(1, f"F01 HVAC: {err}\n")
    print(json.dumps({"model_d01": model, **r}, ensure_ascii=False, indent=2))
    pending = any(s != "证据可送审" for s in r["record_status"].values())
    return 2 if a.require_record_ready and pending else 0


if __name__ == "__main__":
    raise SystemExit(main())
