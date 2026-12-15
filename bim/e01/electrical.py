"""Rebuild E01 electrical coordination schedules. Read-only by default. Stdlib Python 3.11+.

This reader is intentionally restricted to the hash-pinned D01 IFC, whose
rectangular straight conduit geometry is checked before computing intersections.
No installed wire, circuit protection or real site clearance is inferred.
"""
import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import re
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

IFC = "bim/d01/mep/176furnish-D01-MEP.ifc"
DATA = "bim/d01/mep/coordination-D01.json"
LIGHTS = "bim/revit-r105/lighting/L06.csv"
CONTROL = "bim/d01/qa/control-index.csv"
HASHES = {
    IFC: "86d94a3130c0d08dc5106f37f11985327c868571daec8fd2d5c021de6b17fc66",
    DATA: "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520",
    LIGHTS: "cfe9c3d7e9b7dcec5ea05ee27c5d731b28e7fe97912815e4c45b2ee5f312991f",
    CONTROL: "06029371f98c9fb519a58da3a8a14b32ea0a04dbc0ad3bc5be1e41aac41755a6",
}


def require(test, object_id):
    if not test:
        raise ValueError(f"E01 input or invariant changed: {object_id}")


def encode(rows):
    stream = io.StringIO(newline="")
    csv.writer(stream, lineterminator="\n").writerows(rows)
    return stream.getvalue().encode("utf-8-sig")


def load(repo):
    blobs = {}
    for name, expected in HASHES.items():
        blob = (repo / name).read_bytes()
        require(hashlib.sha256(blob).hexdigest() == expected, name)
        blobs[name] = blob.decode("utf-8-sig")
    return blobs


def check_ifc(text, segments):
    """Follow IFC occurrences to their actual single swept solids; not an IFC validator."""
    step = dict(re.findall(r"^(#\d+)=(.+);$", text, flags=re.M))

    def parts(ref, entity):
        item = step[ref]
        require(item.startswith(entity + "(") and item.endswith(")"), ref)
        return item[len(entity) + 1:-1].split(",")

    def vector(ref, entity="IFCDIRECTION"):
        vals = ",".join(parts(ref, entity)).strip("()")
        return tuple(map(float, vals.split(",")))

    def axes(ref):
        p, z, x = parts(ref, "IFCAXIS2PLACEMENT3D")
        return vector(p, "IFCCARTESIANPOINT"), vector(z), vector(x)

    # Product references the same storey. Reject any non-identity parent placement.
    identity = ((0, 0, 0), (0, 0, 1), (1, 0, 0))
    ref = "#25"
    while ref != "$":
        ref, placement = parts(ref, "IFCLOCALPLACEMENT")
        require(axes(placement) == identity, placement)
    by_tag = {s["id"]: s for s in segments.values()}
    seen = set()
    for ref, item in step.items():
        if not item.startswith("IFCCABLECARRIERSEGMENT("):
            continue
        fields = parts(ref, "IFCCABLECARRIERSEGMENT")
        tag, guid = fields[-2].strip("'"), fields[0].strip("'")
        s = by_tag[tag]
        require(tag not in seen and guid == s["ifc_guid"] and fields[-1] == ".CONDUITSEGMENT.", tag)
        seen.add(tag)
        storey, local = parts(fields[-4], "IFCLOCALPLACEMENT")
        xyz, axis, across = axes(local)
        require(storey == "#25" and xyz == tuple(s["a"]), tag)
        require(sum(abs(x) for x in across) == 1 and math.hypot(*across) == 1, tag)
        require(sum(a*b for a, b in zip(axis, across)) == 0, tag)
        shape = parts(fields[-3], "IFCPRODUCTDEFINITIONSHAPE")
        body = parts(shape[-1].strip("()"), "IFCSHAPEREPRESENTATION")
        require(len(shape) == 3 and body[1:3] == ["'Body'", "'SweptSolid'"] and len(body) == 4, tag)
        profile, origin, direction, length = parts(body[-1].strip("()"), "IFCEXTRUDEDAREASOLID")
        require(axes(origin) == identity and vector(direction) == identity[1], tag)
        require(float(length) == s["length"] and
                [x+v*float(length) for x, v in zip(xyz, axis)] == s["b"], tag)
        section = parts(profile, "IFCRECTANGLEPROFILEDEF")
        require(section[:3] == [".AREA.", "$", "$"] and
                tuple(map(float, section[3:])) == (s["d"], s["d"]), tag)
    require(seen == set(by_tag) and len(seen) == 1126, "IFC conduit set")


def box(s):
    """Exact for D01 only: axis-aligned square swept solids with flat ends."""
    radius = s["d"] / 2
    return [(a-radius, a+radius) if a == b else (min(a, b), max(a, b))
            for a, b in zip(s["a"], s["b"])]


def overlaps(segments, roots):
    boxes = {k: box(s) for k, s in segments.items()}
    headers = ["段A", "段B", "段A_GUID", "段B_GUID", "类别", "同为配电首段",
               "交叠X_mm", "交叠Y_mm", "交叠Z_mm", "交叠中心X_mm", "交叠中心Y_mm", "交叠中心Z_mm"]
    out = [headers]
    counts = Counter()
    pairs = set()
    db = [["首段A", "首段B", "轴距X_mm", "共用Z下界_mm", "共用Z上界_mm",
           "共同高度_mm", "截面X重合_mm", "方包络关系"]]
    def group(s):
        return s if s in ("NET", "CTL", "EQ") else "DB"

    checks = 0
    for a, b in itertools.combinations(sorted(segments), 2):
        first, second = segments[a], segments[b]
        sa, sb = first["sys"], second["sys"]
        if sa == sb:
            continue
        checks += 1
        low = [max(x[0], y[0]) for x, y in zip(boxes[a], boxes[b])]
        high = [min(x[1], y[1]) for x, y in zip(boxes[a], boxes[b])]
        dif = [h-l for h, l in zip(high, low)]
        entry = a in roots and b in roots
        if entry:
            dx = abs(first["a"][0] - second["a"][0])
            require(dif[1] == 20 and dif[2] > 0 and dif[0] == 20-dx, (a, b))
            db.append([first["id"], second["id"], dx, low[2], high[2], dif[2], max(0, dif[0]),
                       "正交叠" if dx < 20 else "相切" if dx == 20 else "分离"])
        if min(dif) <= 0:
            continue
        kind = "/".join(sorted((group(sa), group(sb))))
        counts[kind] += 1
        pairs.add((sa, sb))
        center = [(h+l)/2 for h, l in zip(high, low)]
        out.append([first["id"], second["id"], first["ifc_guid"], second["ifc_guid"],
                    kind, "是" if entry else "否", *dif, *center])
    require(Counter(r[-1] for r in db[1:]) == {"正交叠": 130, "相切": 30, "分离": 435}, "DB")
    require(counts == {"DB/DB": 1581, "DB/EQ": 71, "CTL/DB": 18, "DB/NET": 7, "CTL/NET": 2},
            "cross-system count")
    print(f"IFC: {checks} cross-system comparisons, {len(pairs)} system pairs with "
          f"{len(out)-1} positive-volume overlaps (includes 130 DB first pairs)")
    return db, out


def assemble(blobs):
    data = json.loads(blobs[DATA])
    systems = {s: v for s, v in data["systems"].items() if v["shape"] == "CONDUIT"}
    circuits, nodes = data["circuits"], data["nodes"]
    require(set(systems) == set(circuits) | {"NET", "CTL", "EQ"} and len(circuits) == 35,
            "circuit set")
    roots = {s: s + ("-DB" if s in circuits else "-ROOT") for s in systems}

    def predecessors(table):
        incoming = {}
        for e in data[table]:
            if e["sys"] in systems:
                a, b = e["a"], e["b"]
                require(b not in incoming and b != roots[e["sys"]] and
                        nodes[a]["sys"] == nodes[b]["sys"] == e["sys"], e["id"])
                incoming[b] = e
        return incoming

    physical, logical = predecessors("edges"), predecessors("logical_edges")
    segments = {m["edge"]: m for m in data["segments"] if m["sys"] in systems}
    require(len(logical) == 295 and len(physical) == len(segments) == 1126, "graph sizes")
    require(set(physical) | set(roots.values()) ==
            {k for k, v in nodes.items() if v["sys"] in systems}, "node set")
    for n, e in physical.items():
        s = segments[e["id"]]
        require(s["sys"] == e["sys"] and s["id"] == e["id"]+".1" and
                e["pts"] == [s["a"], s["b"]] == [nodes[e["a"]]["xyz"], nodes[n]["xyz"]] and
                sum(x != y for x, y in zip(s["a"], s["b"])) == 1 and
                math.dist(s["a"], s["b"]) == s["length"] and s["d"] == e["size"], e["id"])
    check_ifc(blobs[IFC], segments)

    def route(node, tree):
        hops = []
        start = node
        while node in tree:
            e = tree[node]
            hops.append(e["id"])
            require(len(hops) <= len(tree), start)
            node = e["a"]
        require(node == roots[nodes[start]["sys"]], start)
        return tuple(reversed(hops))

    dist = lambda path: int(sum(segments[e]["length"] for e in path))
    routes = {n: route(n, physical) for n in set(physical) | set(roots.values())}
    leaves = sorted(set(logical) - {e["a"] for e in logical.values()})
    incidence = Counter(e for n in leaves for e in routes[n])
    all_nodes = Counter(e for n in logical for e in routes[n])
    require(len(leaves) == 156 and len(all_nodes) == 1126, "traces")
    require(sum(dist((e,)) for e in segments) == 940963, "total")
    require(sum(dist((e,)) for e in segments if segments[e]["sys"] in circuits) == 791547,
            "35 circuits")
    db_roots = {e["id"] for e in physical.values() if e["sys"] in circuits and e["a"] == roots[e["sys"]]}
    require(len(db_roots) == 35 and all(segments[e]["a"][1] == 1310 for e in db_roots), "box")
    db, clashes = overlaps(segments, db_roots)
    paths = [["系统", "根", "功能末端", "类型", "用途", "节点房间字段", "X_mm", "Y_mm", "Z_mm",
              "根端直达_mm", "仅此功能末端经过_mm", "保持其余全部原逻辑节点时独占_mm",
              "直接逻辑上游", "未经过直接逻辑上游的回退单程_mm", "按逻辑顺序访问时总行程_mm",
              "逻辑边序列", "根至末端直达物理段序列"]]
    bypass = {}
    for n in leaves:
        v, path, prev = nodes[n], routes[n], logical[n]["a"]
        back = dist([e for e in routes[prev] if e not in path])
        if back:
            bypass[n] = back
        current = n
        while current in logical:
            upstream = logical[current]["a"]
            if current != n:
                require(routes[current][:len(routes[upstream])] == routes[upstream], current)
            current = upstream
        paths.append([v["sys"], roots[v["sys"]], n, v["kind"], v["name"], v["room"], *v["xyz"],
                      dist(path), dist([e for e in path if incidence[e] == 1]),
                      dist([e for e in path if all_nodes[e] == 1]), prev, back, dist(path)+2*back,
                      " ".join(route(n, logical)), " ".join(segments[e]["id"] for e in path)])
    require(len(bypass) == 13 and sum(p[11] for p in paths[1:] if p[2] == "P01-PT-06") == 5342,
            "branch deductions")
    print("13 non-through upstream nodes, one-way backtrack (mm):", bypass)
    summary = [["系统", "用途", "根标识", "首段", "原逻辑边数", "物理段数", "中心线总长_mm",
                "OUT", "LIGHT", "SW", "末端J", "最远功能末端", "直达最远_mm",
                "直达各功能末端累加_mm", "直达绕开上游点数", "模型输入功率_W_空白未定"]]
    for s in sorted(systems):
        ids = [n for n in leaves if nodes[n]["sys"] == s]
        types = Counter(nodes[n]["kind"] for n in ids)
        longest = max(ids, key=lambda n: dist(routes[n]))
        edge_ids = [e for e in segments if segments[e]["sys"] == s]
        first = {routes[n][0] for n in ids}
        require(len(first) == 1, s)
        summary.append([s, systems[s]["name"], roots[s], segments[first.pop()]["id"],
                        sum(e["sys"] == s for e in logical.values()), len(edge_ids), dist(edge_ids),
                        *(types[k] for k in ("OUT", "LIGHT", "SW", "J")),
                        longest, dist(routes[longest]), sum(dist(routes[n]) for n in ids),
                        sum(n in bypass for n in ids), circuits[s][1] if s in circuits else None])

    lamps = {r["灯位编号"]: r for r in csv.DictReader(io.StringIO(blobs[LIGHTS]))}
    groups = defaultdict(list)
    light_ids = set()
    for row in csv.DictReader(io.StringIO(blobs[CONTROL])):
        point = row["L06光点"]
        if not point:
            require(row["预留盒"] == "L01-LV-CT", "LV")
            continue
        target, switch, lg = row["C02光点"], row["控制入口"], row["预留盒"]
        src = lamps[point]
        require(point not in light_ids and src["原回路"] == row["组号"] and
                src["原房间"] == nodes[target]["room"] and
                nodes[target]["kind"] == "LIGHT" and nodes[switch]["kind"] == "SW" and
                nodes[target]["sys"] == nodes[switch]["sys"] == row["馈线"] and
                logical[target]["a"] == lg and nodes[target]["xyz"] ==
                [float(src[k]) for k in ("X_mm", "Y_mm", "原参考层高坐标Z_mm")], target)
        require((target in bypass) == (row["箱至光点树经本组盒"] == "否"), target)
        light_ids.add(point)
        groups[(row["馈线"], switch, row["服务区"], row["组号"], lg)].append(row)
    require(light_ids == set(lamps) and len(lamps) == 67 and len(groups) == 32, "L06/control")
    schedule = [["馈线", "照明入口", "服务区", "控制组", "本组预留盒", "参考点数", "光点",
                 "L06场景合计_lm", "L06低侧合计_lm", "L06出光上限合计_lm", "需独立核对"]]
    for key, rows in sorted(groups.items()):
        names = [x["L06光点"] for x in rows]
        lumens = [sum(Decimal(lamps[n][col]) for n in names) for col in
                  ("L06_逐灯模型场景lm", "L06_高低工况的低侧lm", "L06_模型出光上限lm")]
        notes = [r["L06光点"] + "：" + r["复核"] for r in rows if r["复核"]]
        if not lumens[0]:
            notes.append("本场景为零；另做独立点亮测试")
        if lumens[0] == lumens[2]:
            notes.append("模型场景已达上限；另核实际光度余量")
        schedule.append([*key, len(rows), " ".join(names), *lumens, "；".join(notes)])
    print(f"Verified {len(summary)-1} roots, {len(paths)-1} terminal paths, {len(schedule)-1} groups.")
    return {f"electrical-{name}.csv": encode(rows) for name, rows in
            (("circuits", summary), ("paths", paths), ("db", db),
             ("overlaps", clashes), ("groups", schedule))}


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=here.parent.parent)
    parser.add_argument("--out", type=Path, help="new directory for regeneration, no overwrites")
    args = parser.parse_args()
    tables = assemble(load(args.repo))
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for name, content in tables.items():
        if args.out:
            (args.out / name).write_bytes(content)
        else:
            require((here / name).read_bytes() == content, name)
    print("Wrote 5 files." if args.out else "Checked 5 files byte for byte.")


if __name__ == "__main__":
    main()
