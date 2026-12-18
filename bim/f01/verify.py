"""Check the unfilled F01 handoff release against the E01/D01 baseline."""
import argparse
import csv
import hashlib
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
E01 = HERE.parent / "e01"
DISCIPLINES = ("arch", "plumbing", "electrical", "hvac")
SIGNOFF = ("实测值及单位", "现场证据编号", "核验日期", "专业签认",
           "测量基准/仪器", "现场版本")
MANIFEST = HERE / "SHA256SUMS.txt"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def holds(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result = {row["编号"]: row for row in rows}
    require(len(rows) == len(result) == 13, f"Missing or duplicate holds: {path.name}")
    return result


def check_holds(path):
    source = holds(E01 / "hold-register.csv")
    field = holds(path)
    require(source.keys() == field.keys(), "HOLD IDs differ from E01")
    for key, new in field.items():
        require(new["状态"] == source[key]["状态"] == "HOLD", f"Early release: {key}")
        require(all(new[field] == "" for field in SIGNOFF), f"Unexpected sign-off: {key}")
        for field in ("对象", "现场动作", "解除条件", "责任专业"):
            require(new[field] and new[field] == source[key][field], f"Weakened gate: {key}/{field}")
        require(re.fullmatch(r"G[0-4](?:/G[0-4])*", new["阶段"]) and new["交底备注"],
                f"Missing handoff: {key}")


def manifest():
    paths = sorted(path for path in HERE.rglob("*") if path.is_file() and path != MANIFEST
                   and "__pycache__" not in path.parts)
    require(not any(path.is_symlink() for path in paths), "Symlinks not permitted")
    for name in DISCIPLINES:
        require(any(path.relative_to(HERE).parts[0] == name for path in paths),
                f"Missing discipline: {name}")
    return "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
                   f"{path.relative_to(HERE).as_posix()}\n" for path in paths)


def local_links():
    for path in sorted(HERE.rglob("*.md")):
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            parsed = urlsplit(link)
            if parsed.scheme or not parsed.path:
                continue
            target = (path.parent / unquote(parsed.path)).resolve()
            require(target.is_relative_to(ROOT) and target.exists(),
                    f"{path.relative_to(ROOT)}: unavailable release link {link}")


def negative_controls(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as temp:
        target = Path(temp) / "hold.csv"
        for field, value in (("状态", "PASS"), ("专业签认", "not measured"),
                             ("解除条件", "无"), ("编号", rows[1]["编号"])):
            altered = [dict(rows[0], **{field: value}), *rows[1:]]
            with target.open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(altered)
            try:
                check_holds(target)
            except ValueError:
                continue
            raise ValueError(f"Mutation accepted: {field}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-manifest", action="store_true", help="release assembly only")
    args = parser.parse_args()
    path = HERE / "FIELD-HANDOFF.csv"
    check_holds(path)
    negative_controls(path)
    subprocess.run([sys.executable, "-B", str(E01 / "check_release.py")], cwd=ROOT, check=True)
    found = manifest()
    local_links()
    if args.write_manifest:
        MANIFEST.write_bytes(found.encode())
    else:
        require(MANIFEST.read_bytes() == found.encode(), "F01 delivery files differ from manifest")
    print(f"F01: {len(found.splitlines())} verified files, four disciplines, "
          "13 unsigned holds, four rejected sign-off mutations.")


if __name__ == "__main__":
    main()
