"""E01 HVAC: check D01 evidence, paths, hold markers and the five HVAC.md tables.

Read-only; Python 3.11+ stdlib. Not an IFC parser for other models, an airflow
simulation, or a clash detector. D01 refine.py performs the solid intersections.
"""
from collections import defaultdict
from hashlib import sha256
import json
from math import acos, degrees, dist, isclose, tan
from pathlib import Path
import re

D01 = {
    "coordination-D01.json": "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520",
    "review.json": "c5012f983d647a3ed34aa6417b514e08c1bda55407302a8cf946a72e566e21a6",
    "176furnish-D01-MEP.ifc": "86d94a3130c0d08dc5106f37f11985327c868571daec8fd2d5c021de6b17fc66",
}
SYSTEMS = ("FA", "EA", "EXA", "EXB", "KE", "REF", "CD")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def load(base):
    data = {}
    for file, digest in D01.items():
        raw = (base / file).read_bytes()
        require(sha256(raw).hexdigest() == digest, f"Reconcile new input: {file}")
        data[file] = json.loads(raw) if file.endswith(".json") else raw.decode()
    return data["coordination-D01.json"], data["review.json"], data["176furnish-D01-MEP.ifc"]


def points(values):
    return ", ".join(f"{v:g}" for v in values)


def refs(line):
    return [int(r) for r in re.findall(r"#(\d+)", line)]


def profile_box(ifc, tag):
    # Only the four verified rectangular D01 proxies: mm, identity frame,
    # 4-corner closed profiles, no rotation, positive Z extrusions.
    def point(n):
        m = re.fullmatch(r"IFCCARTESIANPOINT\(\(([^()]+)\)\);", ifc[n])
        require(m, f"Not a point: #{n}")
        return tuple(map(float, m[1].split(",")))

    (entity,) = [s for s in ifc.values() if f"'{tag}',.ELEMENT." in s]
    placement, shape = refs(entity)
    parent, axis = refs(ifc[placement])
    origin, z, x = refs(ifc[axis])
    require((parent, z, x) == (25, 1, 2), f"Frame: {tag}")
    (body,) = refs(ifc[shape])
    _, solid = refs(ifc[body])
    profile, frame, up = refs(ifc[solid])
    height = float(ifc[solid].rsplit(",", 1)[1].removesuffix(");"))
    centre, az, ax = refs(ifc[frame])
    require((up, az, ax) == (1, 1, 2) and point(centre) == (0, 0, 0), tag)
    (perimeter,) = refs(ifc[profile])
    ring = [point(n) for n in refs(ifc[perimeter])]
    width, depth = map(max, zip(*ring))
    require(ring == [(width, 0), (width, depth), (0, depth), (0, 0), (width, 0)], tag)
    lo = point(origin)
    return lo, tuple(p + w for p, w in zip(lo, (width, depth, height)))


def markers(data, step):
    ifc = {int(m[1]): m[2] for line in step.splitlines()
           if (m := re.fullmatch(r"#(\d+)=(.+;)", line))}
    xyz = {row[0]: row[2] for row in data["special"]}
    props = {obj: pset for line in ifc.values()
             if line.startswith("IFCRELDEFINESBYPROPERTIES(")
             for obj, pset in [refs(line)] if "MEP_FieldHold" in ifc[pset]}
    for code in "ABDF":
        tag = "family_entry_header" if code == "F" else f"{code}_door_header"
        name = f"V-TR-{code}"
        lo, hi = profile_box(ifc, tag)
        p = xyz[name]
        (obj,) = [n for n, line in ifc.items() if f"'{name}',.NOTDEFINED." in line]
        place, _ = refs(ifc[obj])
        parent, frame = refs(ifc[place])
        origin, z, x = refs(ifc[frame])
        require((parent, z, x) == (25, 5882, 5883) and ifc[origin] ==
                "IFCCARTESIANPOINT((" + ",".join(f"{v}." for v in p) + "));", name)
        require(any("'Installable',$,IFCBOOLEAN(.F.)" in ifc[i]
                    for i in refs(ifc[props[obj]])), f"Field hold: {name}")
        require(all(l < c < h for l, c, h in zip(lo, p, hi)), name)
        yield f"| {name} | {points(p)} | {tag} | {points(lo)} | {points(hi)} |"


def tables(base):
    data, review, step = load(base)
    nodes = data["nodes"]
    edges = {e["id"]: e for e in data["edges"] if e["sys"] in SYSTEMS}
    segs = {s["id"]: s for s in data["segments"] if s["sys"] in SYSTEMS}
    length = defaultdict(float)
    by_size = defaultdict(float)
    links = defaultdict(list)
    for k, e in edges.items():
        links[e["a"]].append(k)
        require(e["pts"][0] == nodes[e["a"]]["xyz"] and
                e["pts"][-1] == nodes[e["b"]]["xyz"], k)
        for i, (p, q) in enumerate(zip(e["pts"], e["pts"][1:]), 1):
            s = segs[f"{k}.{i}"]
            require((s["a"], s["b"], s["edge"], s["d"]) == (p, q, k, e["size"]), k)
            require(isclose(dist(p, q), s["length"], abs_tol=0.00051), s["id"])
            length[k] += dist(p, q)
            by_size[s["sys"], s["d"]] += dist(p, q)
    require(len(segs) == sum(len(e["pts"]) - 1 for e in edges.values()) == 97, "Segments")
    result = defaultdict(list)
    for sys in SYSTEMS:
        quantities = "；".join(f"{size}：{l/1000:.3f}"
                               for (code, size), l in sorted(by_size.items()) if code == sys)
        count = sum(s["sys"] == sys for s in segs.values())
        ids = [k for k, e in edges.items() if e["sys"] == sys]
        result["length"].append(f"| {sys} | {len(ids)} | {count} | {quantities} | "
                                f"{sum(length[k] for k in ids)/1000:.3f} |")

    def paths(start, end, used=()):
        if start == end:
            yield used
        else:
            for k in links[start]:
                require(k not in used, f"Cycle: {k}")
                yield from paths(edges[k]["b"], end, used + (k,))

    hits = {}
    for v in review["hvac"]["clashes"]:
        ids = set()
        for tag, guid in zip(v["tags"], v["guids"], strict=True):
            if tag in segs:
                require(guid == segs[tag]["ifc_guid"], tag)
                ids.add(segs[tag]["edge"])
            else:
                require(tag.endswith("_header"), tag)
        hits[v["id"]] = ids
    require(list(hits) == [f"V{i:02}" for i in range(1, 24)], "V01–V23")
    core = {"FA-0086", "EA-0098"}
    exterior = {"FA-0081", "EA-0093"}
    family_rows = {k for k, ids in hits.items() if core & ids}
    outer_rows = {k for k, ids in hits.items() if exterior & ids}
    require(family_rows == set("V01 V03 V06 V08 V10 V14 V15".split()), "Family subset")
    require(outer_rows == set("V16 V17 V22 V23".split()), "Exterior subset")
    used_by = defaultdict(set)
    rooms = [t for t, n in nodes.items() if n["sys"] in ("FA", "EA") and n["kind"] == "AIR"]
    require(len(rooms) == 8, "FA/EA terminals")
    for t in rooms:
        sys = nodes[t]["sys"]
        ext = sys + "-EXT"
        (path,) = paths(ext, t) if sys == "FA" else paths(t, ext)
        require(len(exterior.intersection(path)) == 1, t)
        for k in path:
            used_by[k].add(t)
        ids = [i for i, ks in hits.items() if ks.intersection(path)]
        remaining = set(ids) - family_rows - outer_rows
        require(remaining, f"Unreported clear path: {t}")
        code = "→".join(str(int(e.split("-")[1])) for e in path)
        inner = sum(length[k] for k in path if k not in exterior)
        full = sum(length[k] for k in path)
        result["routes"].append(f"| {t} | {code} | {inner/1000:.3f} / {full/1000:.3f} | "
                                f"{' '.join(i[1:] for i in ids)} | {len(remaining)} |")
    require(used_by["FA-0086"] == {"FA-T-A", "FA-T-B", "FA-T-F"} and
            used_by["EA-0098"] == {"EA-T-F"} and not used_by["EA-0099"], "Service branches")
    require(len(used_by["FA-0083"]) == 5 and used_by["EA-0102"] == {"EA-T-C"}, "V04")
    for v in review["hvac"]["clashes"]:
        affected = sorted(set().union(*(used_by[k] for k in hits[v["id"]])))
        labels = " ".join(("送" if t.startswith("FA-") else "回") + t[-1] for t in affected)
        result["clash"].append(f"| {v['id']} | {' × '.join(v['tags'])} | "
                               f"{points(v['centroid_mm'])} | {labels} |")
    result["markers"] = list(markers(data, step))
    for i in range(1, 6):
        cd, ref = f"CD-{102+2*i:04}", f"REF-{101+2*i:04}"
        p, q, r = edges[cd]["pts"]
        require(edges[cd]["a"] == f"CD-{i}-UNIT" and edges[cd]["b"] == f"CD-{i}-OUT"
                and edges[ref]["a"] == f"REF-{i}-UNIT" and edges[ref]["b"] == f"REF-{i}-EXT"
                and nodes[f"AC{i}-PT-01"]["room"] == nodes[edges[cd]["a"]]["room"]
                == nodes[edges[ref]["a"]]["room"], cd)
        require(p[2] > q[2] > r[2], cd)
        run = dist(p[:2], q[:2]) + dist(q[:2], r[:2])
        fall = p[2] - r[2]
        result["cooling"].append(f"| {i} · {nodes[edges[cd]['a']]['room']} | {cd} | "
                                 f"{p[2]:g} → {q[2]:.10g} → {r[2]:g} | {run:g} / {fall:g} | "
                                 f"{100*fall/run:.2f}% | {ref} / {length[ref]:.1f} | AC{i}-PT-01 |")

    # Independent checks on the geometric counterexamples discussed in the text.
    fa, ea = segs["FA-0083.2"], segs["EA-0102.3"]
    dz = ea["a"][2] - fa["a"][2]
    half = (fa["d"] + ea["d"]) / 2
    require((half - dz, half + dz) == (137.5, 197.5), "V04 separation")
    require((ea["a"][2] + half - dz + ea["d"]/2,
             ea["a"][2] - half - dz - ea["d"]/2) == (2792.5, 2307.5), "V04 limits")
    fa_next = segs["FA-0084.1"]
    require(fa["b"] == fa_next["a"] and ea["a"][0] == ea["b"][0] and
            fa["a"][1] == fa_next["b"][1] == fa["b"][1], "V04 axes")
    require((fa["a"][0] + ea["d"]/2 - ea["a"][0],
             ea["a"][0] + ea["d"]/2 - fa_next["b"][0]) == (1065, 2035), "V04 lateral")
    require(round(dist(nodes["FA-EXT"]["xyz"], nodes["EA-EXT"]["xyz"])) == 2416, "Exterior")
    require(round(sum(length[k] for k in length if edges[k]["sys"] in SYSTEMS[:5])/1000, 3)
            == 59.811, "Duct length")
    require(segs["EXA-0075.2"]["length"] == 10, "EXA offset")
    p, q, r = edges["CD-0112"]["pts"]
    require(isclose(q[2] - r[2], 3.74) and p[2] > r[2] + 4 > q[2], "CD-5 adverse offset")
    # Pressure is a comparison case, not a specified room pressure.
    cases = [(60, 80), (30, 80), (60, 333), (30, 167)]
    pressures = [0.6 * (q / (3600 * 0.60 * area * 1e-4))**2 for q, area in cases]
    require([round(x, 2) for x in pressures] == [7.23, 1.81, 0.42, 0.42],
            "Closed-door pressure cases")
    a, b, c, _ = edges["REF-0109"]["pts"]
    u, v = dist(a, b), dist(b, c)
    angle = acos((dist(a, c)**2 - u*u - v*v) / (2*u*v))
    require(round(degrees(angle), 2) == 164.44 and round(min(u, v)/tan(angle/2), 2) == 19.57,
            "REF-0109 bend")
    return result


def verify(folder):
    report = (folder / "HVAC.md").read_text(encoding="utf-8")
    actual = tables(folder.parent / "d01" / "mep")
    for key, rows in actual.items():
        marker = f"<!-- air:{key} -->"
        table = report.partition(marker + "\n")[2].lstrip().split("\n\n", 1)[0].splitlines()
        require(report.count(marker) == 1 and len(table) >= 2 and table[2:] == rows,
                f"Reconcile HVAC.md table {key}")
    print("E01 HVAC OK: 97 segments, 8 HRV routes, 23 clash references, "
          "4 marker positions, 5 cooling pairs. Field release: HOLD.")


if __name__ == "__main__":
    verify(Path(__file__).resolve().parent)
