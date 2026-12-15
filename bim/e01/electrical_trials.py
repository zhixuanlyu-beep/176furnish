"""Local counterfactuals on the D01 carrier model, not revised IFC or installation routes."""
import argparse
import json
import math
from pathlib import Path

from electrical import DATA, assemble, box, load, require


def overlap(a, b):
    volume = 1
    for (lo, hi), (left, right) in zip(a, b):
        extent = min(hi, right) - max(lo, left)
        if extent <= 0:
            return 0
        volume *= extent
    return volume


def trial(data):
    segments = {m["edge"]: m for m in data["segments"]
                if data["systems"][m["sys"]]["shape"] == "CONDUIT"}
    edges = {e["id"]: e for e in data["edges"] if e["id"] in segments}
    boxes = {k: box(v) for k, v in segments.items()}

    # Independent one-at-a-time tests. Keep both end nodes fixed and all leg directions.
    for prefix, first, last, target in (("P15", 1102, 1105, "P11-S1046"),
                                        ("P16", 1115, 1117, "P12-S1063"),
                                        ("P17", 1129, 1132, "P13-S1077")):
        moving = [f"{prefix}-S{i}" for i in range(first, last+1)]
        for left, right in zip(moving, moving[1:]):
            mid = edges[left]["b"]
            require(mid == edges[right]["a"] and data["nodes"][mid]["kind"] in ("BEND", "WAYPOINT")
                    and data["nodes"][mid]["xyz"][1] == 887, mid)
        require(segments[target]["a"][1] == segments[target]["b"][1] == 887 and
                segments[target]["d"] == segments[moving[1]]["d"] == 14, target)

        def evaluate(y):
            new_boxes, length = {}, 0
            for key in moving:
                src = segments[key]
                a, b = src["a"].copy(), src["b"].copy()
                if key != moving[0]:
                    a[1] = y
                if key != moving[-1]:
                    b[1] = y
                if any((old_b-old_a)*(new_b-new_a) <= 0 for old_a, old_b, new_a, new_b
                       in zip(src["a"], src["b"], a, b) if old_a != old_b):
                    return None
                length += math.dist(a, b)
                new_boxes[key] = box(dict(src, a=a, b=b))
            positive = {}
            for k, bk in new_boxes.items():
                for j, old in boxes.items():
                    if j == k or (j in new_boxes and j < k):
                        continue
                    if edges[k]["a"] == edges[j]["b"] or edges[j]["a"] == edges[k]["b"]:
                        continue  # neighboring legs already share a joint
                    vol = overlap(bk, new_boxes.get(j, old))
                    if vol > 0:
                        positive[k, j] = vol
            return positive, int(length)

        base, base_length = evaluate(887)
        require((moving[1], target) in base, prefix)
        valid, strict, cleared = [], [], []
        cross = lambda hits: sum(segments[j]["sys"] != prefix for _, j in hits)
        for y in range(787, 988):
            result = evaluate(y)
            if result is None:
                continue
            valid.append(y)
            hits, length = result
            if any(vol > base.get(pair, 0) for pair, vol in hits.items()):
                continue
            strict.append(y)
            # At least 1 mm gap for the designated parallel pair, a numerical test only.
            if abs(y-887) >= 15:
                cleared.append((abs(y-887), y, cross(hits), length-base_length))
        best = min(cleared, default=None)
        print(f"{prefix}: direction-preserving {len(valid)}/201; no pair worsened {len(strict)}; "
              f"target gap >=1 mm {len(cleared)}; base cross pairs {cross(base)}; "
              f"min (shift, Y, cross pairs, length delta) {best}")
        require((len(valid), len(strict), best) == {
            "P15": (201, 1, None), "P16": (117, 41, (15, 902, 6, 0)),
            "P17": (201, 14, None)}[prefix], prefix)

    # Simulate removal of a terminal while preserving every other original logical node.
    by_dst = {e["b"]: e for e in edges.values()}
    leaves = {e["b"] for e in data["logical_edges"] if e["sys"] == "P01"}

    def trace(node):
        route = set()
        while node in by_dst:
            e = by_dst[node]
            route.add(e["id"])
            node = e["a"]
        require(node == "P01-DB", node)
        return route

    removed = trace("P01-PT-06") - set().union(*(trace(k) for k in leaves - {"P01-PT-06"}))
    conflicts = sorted((k, j) for k in removed for j in boxes
                       if segments[j]["sys"] != "P01" and overlap(boxes[k], boxes[j]) > 0)
    require(removed == {"P01-S0831", "P01-S0832", "P01-S0833"} and len(conflicts) == 4
            and sum(segments[k]["length"] for k in removed) == 5342, "dry island")
    print(f"P01-PT-06: {sorted(removed)}, 5342 mm, excluded overlap pairs {conflicts}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    blobs = load(parser.parse_args().repo)
    assemble(blobs)  # check source geometry and topology
    trial(json.loads(blobs[DATA]))
