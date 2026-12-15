"""Check E01 source identity and reproducible D01 duct witness index."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

E01 = Path(__file__).resolve().parent
ROOT = E01.parents[1]
D01 = ROOT / "bim/d01"
SIGNOFF = ("实测值及单位", "现场证据编号", "核验日期", "专业签认")
GATE_IDS = {"STR-01", "ARC-01", "ARC-02", "W-01", "W-02", "W-03",
            "V-01", "V-02", "V-03", "E-01", "E-02", "L-01", "C-01"}


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def read(relative):
    return json.loads((D01 / relative).read_text(encoding="utf-8"))


def render_duct_register():
    items = read("mep/review.json")["hvac"]["clashes"]
    check([x["id"] for x in items] == [f"V{i:02}" for i in range(1, 24)], "D01 witness IDs changed")
    result = io.StringIO(newline="")
    writer = csv.writer(result, lineterminator="\n")
    writer.writerow(["见证ID", "类型", "对象1", "对象2", "IFC_GUID_1", "IFC_GUID_2",
                     "X_mm", "Y_mm", "Z_mm", "交叠Z下限_mm", "交叠Z上限_mm",
                     "交叠_mm3", "用途"])
    for x in items:
        writer.writerow([x["id"], x["kind"], *x["tags"], *x["guids"],
                         *x["centroid_mm"], *x["overlap_z_mm"], x["volume_mm3"],
                         "模型定位，非施工洞口"])
    return result.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-duct-register", action="store_true")
    args = parser.parse_args()
    if args.print_duct_register:
        print(render_duct_register(), end="")
        return
    manifest = E01 / "D01-INPUTS.sha256"
    sources = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        p = (ROOT / name).resolve()
        check(p.is_relative_to(D01) and name not in sources, f"Invalid source: {name}")
        check(hashlib.sha256(p.read_bytes()).hexdigest() == digest, f"Source drift: {name}")
        sources[name] = digest
    check(len(sources) == 8 and "bim/d01/mep/176furnish-D01-MEP.ifc" in sources,
          "Invalid source manifest coverage")
    with (E01 / "hold-register.csv").open(newline="", encoding="utf-8-sig") as f:
        holds = list(csv.DictReader(f))
    check(len(holds) == len(GATE_IDS) and {r["编号"] for r in holds} == GATE_IDS,
          "Lost or duplicate gate")
    for row in holds:
        check(row["状态"] == "HOLD" and all(not row[k].strip() for k in SIGNOFF),
              f"Published template contains unverified sign-off: {row['编号']}")
        check(all(row[k].strip() for k in ("对象", "现场动作", "解除条件", "责任专业")),
              f"Incomplete gate: {row['编号']}")
    check(read("layout/circulation.json")["laundry"]["release"] == "HOLD", "Laundry hold changed")
    check((E01 / "duct-hit-register.csv").read_text(encoding="utf-8-sig") == render_duct_register(),
          "Duct witness register drift")
    print(f"E01: {len(sources)} frozen D01 inputs; {len(holds)} unsigned field gates; 23 matching duct witnesses.")


if __name__ == "__main__":
    main()
