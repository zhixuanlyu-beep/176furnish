"""Draw the D01 family-entry obstruction at fixed Y; no proposed route."""
from html import escape
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
d = json.loads((HERE / "../d01/field/witnesses.json").read_text())
aabb = d["world_AABB_xyz_minmax_mm"]
review = json.loads((HERE / "../d01/mep/review.json").read_text())
gate = review["hvac"]["family_entry"]
y = d["field_points"]["P3"]["cut_Y_mm"]
s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 720" role="img" aria-labelledby="title desc">',
     '<title id="title">E01 family hall section P3 — HOLD</title>',
     '<desc id="desc">D01 geometric section showing overlapping supply and return ducts intersecting the modeled head, and the 85 mm gap above the door leaf.</desc>',
     '<rect width="1100" height="720" fill="#f7fafc"/>',
     '<g font-family="sans-serif" fill="#102638">']


def label(x, y, words, size=19):
    s.append(f'<text x="{x:g}" y="{y:g}" font-size="{size}">{escape(words)}</text>')


def line(x1, y1, x2, y2, stroke="#42576d"):
    s.append(f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{stroke}"/>')


def box(x, y, w, h, fill, stroke, opacity=1):
    s.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}" '
             f'stroke="{stroke}" fill-opacity="{opacity:g}" stroke-width="2"/>')


def px(x):
    return 70 + (x + 2400) * 0.44


def pz(z):
    return 510 - (z - 1940) * 0.44


label(70, 50, "176furnish E01 | Family hall section P3 — HOLD", 28)
label(70, 82, f"Existing D01 model at Y={y:g} mm; X–Z section, concept finished floor datum", 17)
for z in (2015, 2100, 2457.5, 2487.5, 2642.5, 2672.5, 2800):
    line(62, pz(z), 730, pz(z), "#c0cdd9")
for tag, fill, stroke, opacity in [
    ("family_entry_header", "#a8b8ca", "#6c8097", 0.35),
    ("FA-0086.1", "#00a8b0", "#00777e", 0.3),
    ("EA-0098.1", "#e36b32", "#a8431a", 0.3),
]:
    x0, y0, z0, x1, y1, z1 = aabb[tag]
    if not y0 < y < y1:
        raise ValueError(f"{tag} does not cross section")
    box(px(x0), pz(z1), (x1-x0)*.44, (z1-z0)*.44, fill, stroke, opacity)
line(70, pz(gate["door_leaf_top_mm"]), 730, pz(gate["door_leaf_top_mm"]), "#523385")
label(743, 138, "Z 2800  modeled head top")
label(170, 165, "Modeled solid head", 18)
label(375, 210, "EA-0098.1  return: Z 2487.5–2672.5", 17)
label(375, 249, "FA-0086.1  supply: Z 2457.5–2642.5", 17)
label(385, 287, "Overlapping envelope: 185 mm × 155 mm", 17)
label(743, pz(2100)+6, "Z 2100  head underside", 18)
label(743, pz(2015)+6, "Z 2015  door leaf top datum", 18)
line(705, pz(2015), 705, pz(2100), "#b43b27")
label(626, (pz(2015)+pz(2100))/2+5, "85 mm", 17)
label(70, 550, "Section geometry only. Door-leaf line is a datum, not a width or swing depiction.", 17)
label(70, 585, "185 mm bare duct needs 100 mm more height even before insulation and installation.", 17)
label(70, 620, "Field check: actual head/beam underside, ceiling, and approved existing passage.", 17)
label(70, 655, "Do not cut, resize duct, or release installation from this diagram.", 17)
s.append("</g></svg>")
print("\n".join(s))
