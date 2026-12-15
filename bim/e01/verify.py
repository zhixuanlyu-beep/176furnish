"""Verify E01 outputs and independent read-only discipline replays."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import re

E = Path(__file__).resolve().parent
R = E.parents[1]


def verify():
    manifest = E / "SHA256SUMS.txt"
    records = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        file = E / name
        if not file.resolve().is_relative_to(E) or name in records:
            raise SystemExit(f"Unsafe or duplicate manifest path: {name}")
        records[name] = digest
        if sha256(file.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"E01 file changed: {name}")
    files = {str(p.relative_to(E)) for p in E.rglob("*") if p.is_file()
             and p != manifest and "__pycache__" not in p.parts}
    if files != set(records):
        raise SystemExit(f"E01 manifest does not describe its files: {sorted(files ^ records.keys())}")
    for file in E.glob("*.md"):
        for destination in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf-8")):
            link = urlsplit(destination)
            if link.scheme or not link.path:
                continue
            target = (file.parent / unquote(link.path)).resolve()
            if not target.is_relative_to(R) or not target.exists():
                raise SystemExit(f"{file.name}: broken link {destination}")
    for script in ("check_release.py", "check_arch.py", "plumbing.py", "electrical.py", "electrical_trials.py", "verify_air.py"):
        subprocess.run([sys.executable, "-B", str(E / script)], cwd=R, check=True)
    candidate = json.loads((E / "plumbing-W01-candidate.json").read_text(encoding="utf-8"))
    replay = json.loads(subprocess.check_output([sys.executable, "-B", str(E / "plumbing.py"), "--json"], cwd=R))
    keys = {"source_sha256", "release", "moved", "new_nodes", "candidate_edges"}
    if set(candidate) != keys or candidate != {k: replay[k] for k in keys}:
        raise SystemExit("W01 candidate replay drift")
    svg = subprocess.check_output([sys.executable, "-B", str(E / "draw_section.py")], cwd=R)
    if svg != (E / "P3-family-section.svg").read_bytes():
        raise SystemExit("P3 section replay drift")
    print(f"E01: {len(files)} package files and all local document links verified.")


if __name__ == "__main__":
    verify()
