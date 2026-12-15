"""Reproduce W01: D01 wet service centreline audit and an unapproved design alternative.

Python 3.10+; no external dependencies, model writes, physical material takeoff, or IFC
replacement. Run from the repository root. Use --json to inspect each candidate edge.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import combinations, pairwise
import json
from math import dist
from pathlib import Path

SOURCE = Path("bim/d01/mep/coordination-D01.json")
PIN = "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520"
WET = ("CW", "HW", "SW", "CD", "PW")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def segments(edges):
    for key, edge in edges.items():
        for i, (a, b) in enumerate(pairwise(edge["pts"]), 1):
            require(dist(a, b) > 0, f"zero segment {key}.{i}")
            yield f"{key}.{i}", edge["sys"], a, b, edge["size"]


def alternative(nodes, edges):
    """Branch centreline proposals only. All FIX, VALVE, CLEAN and BOUND points remain fixed."""
    xyz = {k: n["xyz"] for k, n in nodes.items()}
    xyz.update({
        "CW-MN": [3770, 1650, 2370],
        "HW-MN": [3770, 1570, 2305],
        "W01-CW-J": [3700, 870, 2370],
        "W01-HW-J": [645, 790, 2305],
        "W01-B-J": [260, 2380, -75.2],
        "SW-B-SH-TR": [-560, 2480, -56.8],
        "W01-K-J1": [2930, 2590, 117],
        "W01-K-J2": [3300, 2590, 109.6],
        "W01-K-J3": [3590, 2590, 103.8],
    })
    changes = {}

    def change(key, src, dst, *via, template=None):
        ref = edges[template or key]
        changes[key] = dict(sys=ref["sys"], size=ref["size"], a=src, b=dst,
                            pts=[xyz[src], *via, xyz[dst]],
                            lineage=template or key, status="HOLD / test only")

    change("CW-0004", "CW-A-V", "CW-A-BAS-T")
    change("CW-0009", "CW-B-V", "CW-B-SH-T")
    change("CW-0011", "CW-B-WC-T", "CW-B-BAS-T")
    change("CW-0021", "CW-W-V", "CW-W-WM-T")
    change("CW-0024", "CW-W-WM-T", "CW-W-RB-T")
    change("CW-0060", "CW-METER", "CW-MN")
    change("CW-0063", "CW-MN", "CW-K-IN", [3810, 1650, 2370], [3810, 2640, 2370])
    change("HW-0068", "HW-METER", "HW-MN")
    change("HW-0071", "HW-MN", "HW-K-IN", [3810, 1570, 2305], [3810, 2535, 2305])
    change("W01-CW-M", "CW-MN", "W01-CW-J", [3700, 1650, 2370], template="CW-0061")
    change("CW-0061", "W01-CW-J", "CW-JH")
    change("CW-0066", "W01-CW-J", "CW-W-IN", [4860, 870, 2370], *edges["CW-0066"]["pts"][4:-1])
    change("HW-0032", "HW-B-V", "HW-B-BAS-T")
    change("W01-HW-M", "HW-MN", "W01-HW-J", [3700, 1570, 2305], [3700, 790, 2305], template="HW-0069")
    change("HW-0069", "W01-HW-J", "HW-JH")
    change("HW-0072", "W01-HW-J", "HW-B-IN", *edges["HW-0072"]["pts"][2:-1])
    change("SW-0039", "SW-A-BAS-TR", "SW-A-CO")
    change("SW-0043", "SW-B-SH", "SW-B-SH-TR")
    change("SW-0046", "SW-B-FD-TR", "SW-B-CO",
           [905, 2400, -64.102], [380, 2400, -74.605])
    change("SW-0042", "SW-B-BAS-TR", "W01-B-J", [260, 1890, -64.931])
    change("SW-0044", "SW-B-SH-TR", "W01-B-J", [-560, 2380, -58.8])
    change("W01-B-M", "W01-B-J", "SW-B-CO", template="SW-0044")
    for appliance, i, j, z in (("DW", 50, 1, 118.8), ("RO", 52, 2, 111.4), ("SK", 48, 3, 105.2)):
        fixture = "SW-K-" + appliance
        trap = fixture + "-TR"
        xyz[trap] = [*xyz[trap][:2], z]
        change(f"SW-{i:04d}", fixture, trap)
        change(f"SW-{i+1:04d}", trap, f"W01-K-J{j}")
        nxt = "SW-K-CO" if j == 3 else f"W01-K-J{j+1}"
        change(f"W01-K-M{j}", f"W01-K-J{j}", nxt, template=f"SW-{i+1:04d}")
    for key in edges:
        if key not in changes:
            changes[key] = dict(edges[key], lineage=key, status="HOLD / inherited")
    return xyz, dict(sorted(changes.items()))


def directed_routes(nodes, xyz, edges):
    """Check whole oriented forests, including each original boundary and terminal."""
    pred = defaultdict(list)
    oriented = {}
    for k, e in edges.items():
        a, b = e["a"], e["b"]
        require(e["pts"][0] == xyz[a] and e["pts"][-1] == xyz[b], f"endpoint {k}")
        if e["sys"] in ("SW", "CD", "PW"):  # follow from outlet back to each drain
            a, b = b, a
        pred[b].append((a, k))
        oriented[k] = sum(dist(x, y) for x, y in pairwise(e["pts"]))
    roots = {k for k, n in nodes.items()
             if k in ("CW-SOURCE", "HW-SOURCE") or n["sys"] in ("SW", "CD", "PW") and n["kind"] == "BOUND"}
    routes = {}
    used = set()
    for key, n in nodes.items():
        if n["kind"] != "FIX" and not (n["sys"] == "CD" and key.endswith("-UNIT")):
            continue
        path, tip, seen = [], key, set()
        while tip not in roots:
            require(len(pred[tip]) == 1 and tip not in seen, f"invalid parent/cycle {tip}")
            seen.add(tip)
            tip, edge = pred[tip][0]
            require(n["sys"] == edges[edge]["sys"], f"cross-system connection {edge}")
            path.append(edge)
            used.add(edge)
        if n["sys"] in ("CW", "HW"):
            path.reverse()
        routes[key] = {"boundary": tip, "path": path,
                       "mm": round(sum(oriented[x] for x in path), 3)}
    require(used == set(edges), f"unused edges: {set(edges)-used}")
    return routes


def duplicated_axes(parts):
    """Axis-aligned supply spans only. Count multiplicity n as (n-1) redundant copies."""
    groups = defaultdict(list)
    for key, sys, a, b, _ in parts:
        if sys not in ("CW", "HW"):
            continue
        axes = [i for i in range(3) if a[i] != b[i]]
        if len(axes) != 1:
            require(key in ("CW-0059.1", "HW-0067.1"), f"unexpected diagonal {key}")
            continue
        i = axes[0]
        groups[sys, i, *a[:i], *a[i+1:]].append((*sorted((a[i], b[i])), key))
    out = []
    for (sys, i, u, v), runs in sorted(groups.items()):
        limits = sorted({t for lo, hi, _ in runs for t in (lo, hi)})
        for lo, hi in pairwise(limits):
            ids = sorted(k for start, end, k in runs if start <= lo and end >= hi)
            if len(ids) > 1:
                out.append(dict(system=sys, axis="XYZ"[i], fixed_uv=[u, v], span=[lo, hi],
                                segments=ids, excess_mm=(hi-lo)*(len(ids)-1)))
    return out


def shared_projection(parts):
    """Within one gravity system: coincident XY runs closer in Z than summed radii."""
    out = []
    for p, q in combinations([r for r in parts if r[1] in ("SW", "CD")], 2):
        pk, ps, a, b, d1 = p
        qk, qs, c, d, d2 = q
        if ps != qs:
            continue
        for i, j in ((0, 1), (1, 0)):
            if not (a[j] == b[j] == c[j] == d[j]):
                continue
            lo = max(min(a[i], b[i]), min(c[i], d[i]))
            hi = min(max(a[i], b[i]), max(c[i], d[i]))
            if hi <= lo:
                continue

            def z(start, end, pos):
                return start[2] + (end[2]-start[2])*(pos-start[i])/(end[i]-start[i])

            dz = max(abs(z(a, b, t)-z(c, d, t)) for t in (lo, hi))
            if dz < (d1+d2)/2:
                out.append(dict(pair=[pk, qk], axis="XY"[i], fixed=a[j], span=[lo, hi],
                                max_dz_mm=round(dz, 6)))
    return out


def audit(nodes, xyz, edges):
    parts = list(segments(edges))
    falls = []
    for k, sys, a, b, diameter in parts:
        if sys in ("SW", "CD"):
            run = dist(a[:2], b[:2])
            fall = a[2] - b[2]
            require(fall > 0, f"flat/rising {k}")
            falls.append(dict(segment=k, run_mm=round(run, 3), fall_mm=round(fall, 3),
                              grade_pct=round(100*fall/run, 4) if run else None,
                              z_lower_screen_mm=round(min(a[2], b[2])-diameter/2, 3)))
    dup = duplicated_axes(parts)
    totals = {}
    for system in WET:
        lengths = [dist(a, b) for _, sys, a, b, _ in parts if sys == system]
        totals[system] = dict(segments=len(lengths), mm=round(sum(lengths), 3),
                              excess_mm=sum(d["excess_mm"] for d in dup if d["system"] == system))
    return dict(totals=totals, doubled=dup, shared_projection=shared_projection(parts),
                gravity=falls, routes=directed_routes(nodes, xyz, edges),
                short_runs_mm={k: round(dist(a, b), 3) for k, _, a, b, diameter in parts
                               if dist(a, b) < diameter})


def line_distance(a, b, c, d):
    """Finite straight segments: interior stationary point plus four clipped sides."""
    def sub(x, y):
        return tuple(i-j for i, j in zip(x, y))

    def dot(x, y):
        return sum(i*j for i, j in zip(x, y))

    def clip(t):
        return min(1, max(0, t))

    u, v, w = sub(b, a), sub(d, c), sub(a, c)
    uu, uv, vv, uw, vw = dot(u, u), dot(u, v), dot(v, v), dot(u, w), dot(v, w)
    det = uu*vv-uv*uv
    tests = [(0, clip(vw/vv)), (1, clip((uv+vw)/vv)),
             (clip(-uw/uu), 0), (clip((uv-uw)/uu), 1)]
    if det > 1e-7:
        s, t = (uv*vw-vv*uw)/det, (uu*vw-uv*uw)/det
        if 0 <= s <= 1 and 0 <= t <= 1:
            tests.append((s, t))
    return min(sum((x+s*y-t*z)**2 for x, y, z in zip(w, u, v))**0.5 for s, t in tests)


def contact_screen(model, edges):
    """Same-service nonshared ends and cross-service capsule overlap, not solids."""
    parts = list(segments(edges))
    other = []
    for x in model["segments"]:
        if x["sys"] not in WET:
            factor = 1 if model["systems"][x["sys"]]["shape"] == "PIPE" else 2**0.5
            other.append((x["id"], x["sys"], x["a"], x["b"], factor*x["d"]))
    same, cross = [], []
    for i, (p, g, a, b, r) in enumerate(parts):
        for q, h, c, d, t in parts[i+1:] + other:
            if g == h and (a in (c, d) or b in (c, d)):
                continue
            radii = (r+t)/2
            if any(max(x, y)+radii < min(u, v) or max(u, v)+radii < min(x, y)
                   for x, y, u, v in zip(a, b, c, d)):
                continue
            gap = line_distance(a, b, c, d)-radii
            if gap < -1e-6:
                (same if g == h else cross).append(dict(pair=[p, q], gap_mm=round(gap, 3)))
    return dict(nonshared_same_system=same, between_systems=cross)


def run():
    raw = SOURCE.read_bytes()
    require(sha256(raw).hexdigest() == PIN, "D01 source changed; review assumptions first")
    model = json.loads(raw)
    nodes = {k: n for k, n in model["nodes"].items() if n["sys"] in WET}
    edges = {x["id"]: x for x in model["logical_edges"] if x["sys"] in WET}
    xyz = {k: n["xyz"] for k, n in nodes.items()}
    actual = {x["id"]: (x["sys"], x["a"], x["b"], x["d"])
              for x in model["segments"] if x["sys"] in WET}
    require(len(actual) == 160 and actual == {k: (t, a, b, d) for k, t, a, b, d in segments(edges)},
            "logical and physical centreline mismatch")
    old = audit(nodes, xyz, edges)
    new_xyz, proposed = alternative(nodes, edges)
    new = audit(nodes, new_xyz, proposed)
    old["contact"] = contact_screen(model, edges)
    new["contact"] = contact_screen(model, proposed)
    require(not new["contact"]["nonshared_same_system"], "same-system nonshared conflict")
    require(any(set(x["pair"]) == {"SW-0046.1", "SW-0058.1"}
                for x in old["contact"]["nonshared_same_system"]), "missing WC conflict")
    moved = {k: [v, new_xyz[k]] for k, v in xyz.items() if v != new_xyz[k]}
    require(set(moved) == {"CW-MN", "HW-MN", "SW-B-SH-TR", "SW-K-DW-TR",
                            "SW-K-RO-TR", "SW-K-SK-TR"}, "unexpected movement")
    require(len(old["routes"]) == 30 and
            {k: r["boundary"] for k, r in old["routes"].items()} ==
            {k: r["boundary"] for k, r in new["routes"].items()}, "different outlet or source")
    require([old["totals"][k]["excess_mm"] for k in WET[:2]] == [2585, 1025] and
            len(old["shared_projection"]) == 5 and not new["doubled"] and
            not new["shared_projection"] and not new["short_runs_mm"], "unexpected overlap result")
    require(set(nodes) <= {p for e in proposed.values() for p in (e["a"], e["b"])},
            "original point dropped from proposal")
    return dict(source_sha256=PIN, D01=old, W01=new, moved=moved,
                new_nodes={k: v for k, v in new_xyz.items() if k not in xyz},
                candidate_edges=proposed, release="HOLD: topology exercise only; no IFC change")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print expanded evidence to stdout")
    if parser.parse_args().json:
        print(json.dumps(run(), indent=2, ensure_ascii=False))
    else:
        results = run()
        for label in ("D01", "W01"):
            stage = results[label]
            print(label, "routes:", len(stage["routes"]), "projected pairs:", len(stage["shared_projection"]))
            for system, tally in stage["totals"].items():
                print(system, tally)
            print("Capsule warnings:", {k: len(v) for k, v in stage["contact"].items()})
            print("Shorter than envelope diameter:", stage["short_runs_mm"])
        print(results["release"])
