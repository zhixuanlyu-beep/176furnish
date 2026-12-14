"""Verify the published D01 entry, optionally rerunning discipline checks."""
from pathlib import Path
from urllib.parse import unquote, urlsplit
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile

R = Path(__file__).resolve().parents[1]
D = R / "bim/d01"


def require(ok, condition):
    if not ok:
        raise SystemExit(condition)


def run(path, *args):
    subprocess.run([sys.executable, "-B", str(path), *map(str, args)], cwd=R, check=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def local_links(path):
    for destination in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
        link = urlsplit(destination)
        if link.path and not link.scheme:
            target = (path.parent / unquote(link.path)).resolve()
            require(target.is_relative_to(R) and target.exists(), f"{path.relative_to(R)}: missing {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    for p in [R / "README.md", R / "AGENTS.md", R / "bim/README.md", R / "bim/integrated/README.md",
              *sorted(D.rglob("*.md"))]:
        local_links(p)
    for line in (R / "reports/manifest.sha256").read_text(encoding="utf-8").splitlines():
        h, name = line.split("  ", 1)
        path = (R / name).resolve()
        require(path.is_relative_to(R) and digest(path) == h, f"Frozen root manifest mismatch: {name}")

    layout = json.loads((D / "layout-D01.json").read_text(encoding="utf-8"))
    release = layout["coordination_release"]
    require(release["revision"] == "D01", "main index references wrong edition")
    active = (D / release["D01_coordination_IFC"]).resolve()
    require(active == D / "mep/176furnish-D01-MEP.ifc", "D01 must be the active IFC")
    require(layout["workflow_routes"]["洗烘归柜"]["status"].startswith("held-"), "Laundry hold missing")
    run(R / "bim/integrated/verify_release.py")
    run(D / "verify_release.py")
    if args.full:
        with tempfile.TemporaryDirectory(prefix="176-main-") as tmp:
            tmp = Path(tmp)
            run(D / "mep/refine.py", "--repo", ".")
            run(D / "verify_geometry.py", active, "--out", tmp / "geometry.json")
            require(digest(tmp / "geometry.json") == digest(D / "geometry-regression.json"), "D01 geometry replay drift")
            run(D / "layout/circulation.py", "--root", ".", "--ifc", active, "--output", tmp / "routes.json")
            require(digest(tmp / "routes.json") == digest(D / "layout/circulation.json"), "D01 route replay drift")
            run(D / "qa/review.py", "--root", ".", "--candidate-ifc", active)
            run(D / "comfort/comfort.py", "--root", ".")
    print("176furnish: D01 is active; B01 and R10.5 remain distinct and verified.")


if __name__ == "__main__":
    main()
