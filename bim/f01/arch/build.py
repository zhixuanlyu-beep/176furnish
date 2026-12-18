"""Generate the F01 architecture review from the frozen D01/E01 input. Stdlib only.

Default checks version pins, recomputes the geometry and compares generated files.
--write updates only sibling deliverables. No model write, no site-release claim.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from dataclasses import dataclass
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PINS = {
    "bim/d01/layout-D01.json": "138a20c3a98020c6750c9c7aa54c471f490d141953058d3d56e60425aebad7b1",
    "bim/d01/mep/176furnish-D01-MEP.ifc": "86d94a3130c0d08dc5106f37f11985327c868571daec8fd2d5c021de6b17fc66",
    "bim/d01/mep/coordination-D01.json": "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520",
}
LAYOUT, IFC, MEP = PINS
E01_COMMIT = "58d150c9b6c3ba4275ef45ae5cd4a3c2de9403e6"
TAGS = {
    "P05-PT-01": "IFCOUTLET",
    "P05-S0951.1": "IFCCABLECARRIERSEGMENT",
    "CW-0018.1": "IFCPIPESEGMENT",
    "SW-0051.1": "IFCPIPESEGMENT",
    "CW-0022.1": "IFCPIPESEGMENT",
    "CW-W-V": "IFCVALVE",
    "SW-W-CO": "IFCPIPEFITTING",
    "SW-W-WM-TR": "IFCPIPEFITTING",
    "P12-PT-01": "IFCOUTLET",
    "P13-PT-01": "IFCOUTLET",
    "P02-PT-05": "IFCOUTLET",
    "balconyB_north": "IFCWINDOW",
}
IDENTITY = ((0, 0, 0), (0, 0, 1), (1, 0, 0))
EPS = 1e-8


def need(test, msg):
    if not test:
        raise ValueError(str(msg))


def split(data):
    """Top-level STEP arguments, honoring escaped apostrophes and aggregate nesting."""
    start, depth, quote, parts, i = 0, 0, False, [], 0
    while i < len(data):
        char = data[i]
        if char == "'":
            if quote and i+1 < len(data) and data[i+1] == "'":
                i += 2
                continue
            quote = not quote
        elif not quote:
            if char == "(":
                depth += 1
            if char == ")":
                depth -= 1
            if char == "," and depth == 0:
                parts.append(data[start:i])
                start = i+1
        if depth < 0:
            raise ValueError("Negative STEP nesting")
        i += 1
    need(not quote and depth == 0, "Malformed STEP fields")
    return [*parts, data[start:]]


def aggregate(ref):
    need(ref[:1] == "(" and ref[-1:] == ")", ref)
    return split(ref[1:-1])


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def interval(x, xx, y, yy):
    return max(0, min(xx, yy)-max(x, y))


def box_json(box):
    return [[round(x, 6) for x in e] for e in box]


@dataclass(frozen=True)
class Solid:
    guid: str
    origin: tuple
    axis: tuple
    u: tuple
    v: tuple
    length: float
    profile: str
    data: tuple

    def bbox(self):
        end = tuple(a+self.length*b for a, b in zip(self.origin, self.axis))
        if self.profile == "circle":
            r, = self.data
            off = [r*math.hypot(x, y) for x, y in zip(self.u, self.v)]
            offsets = [( -o, o) for o in off]
        else:
            coords = [[x*self.u[i]+y*self.v[i] for x, y in self.data] for i in range(3)]
            offsets = [(min(vals), max(vals)) for vals in coords]
        lo = [min(a,b)+c for a,b,(c,d) in zip(self.origin, end, offsets)]
        hi = [max(a,b)+d for a,b,(c,d) in zip(self.origin, end, offsets)]
        return lo, hi

    def circle_cut(self, axis_index, value):
        """Exact two coordinate extrema of elliptic slice, provided no end-cap cuts it."""
        need(self.profile == "circle", "not circular")
        r, = self.data
        a = self.axis[axis_index]
        need(abs(a) > EPS, "parallel axis, use a different section")
        station = (value-self.origin[axis_index])/a
        max_station_shift = r*math.hypot(self.u[axis_index], self.v[axis_index])/abs(a)
        need(max_station_shift < station < self.length-max_station_shift,
             "the selected slice cuts an end-cap or misses")
        positions = []
        for k in range(3):
            if k == axis_index:
                continue
            mid = self.origin[k]+station*self.axis[k]
            radius = r*math.hypot(
                self.u[k]-self.axis[k]*self.u[axis_index]/a,
                self.v[k]-self.axis[k]*self.v[axis_index]/a,
            )
            positions.append([mid-radius, mid+radius])
        return positions


def parse_ifc(text):
    step = dict(re.findall(r"^(#\d+)=(.+);$", text, flags=re.M))

    def entity(ref, tag):
        body = step[ref]
        need(body.startswith(tag+"(") and body.endswith(")"), (ref, tag))
        return split(body[len(tag)+1:-1])

    def coord(ref, tag="IFCDIRECTION"):
        result = tuple(float(s) for s in aggregate(entity(ref, tag)[0]))
        need(all(math.isfinite(v) for v in result), ref)
        return result

    def axes(ref):
        a, b, c = entity(ref, "IFCAXIS2PLACEMENT3D")
        return coord(a, "IFCCARTESIANPOINT"), coord(b), coord(c)

    def placement(ref):
        parent, local = entity(ref, "IFCLOCALPLACEMENT")
        seen = {ref}
        while parent != "$":
            need(parent not in seen, "cyclic IFC placement")
            seen.add(parent)
            parent, p_axes = entity(parent, "IFCLOCALPLACEMENT")
            need(axes(p_axes) == IDENTITY, "non-identity IFC ancestor")
        return axes(local)

    lookup = {}
    wanted = set(TAGS.values())
    for ref, value in step.items():
        kind = value.partition("(")[0]
        if kind not in wanted:
            continue
        f = entity(ref, kind)
        tag = f[2].strip("'").split(" ", 1)[0]
        if tag not in TAGS:
            continue
        need(tag not in lookup and kind == TAGS[tag], (tag, kind))
        p, axis, u = placement(f[5])
        need(len(axis) == len(u) == len(p) == 3, tag)
        need(abs(dot(axis, u)) < EPS and abs(math.hypot(*axis)-1) < EPS
             and abs(math.hypot(*u)-1) < EPS, tag)
        v = cross(axis, u)
        _, _, rep = entity(f[6], "IFCPRODUCTDEFINITIONSHAPE")
        rep, = aggregate(rep)
        _, label, typ, bodies = entity(rep, "IFCSHAPEREPRESENTATION")
        need(label == "'Body'" and typ == "'SweptSolid'", (tag, label, typ))
        body, = aggregate(bodies)
        prof, pos, d, length = entity(body, "IFCEXTRUDEDAREASOLID")
        need(axes(pos) == IDENTITY and coord(d) == IDENTITY[1] and float(length) > 0, tag)
        family = step[prof].partition("(")[0]
        vals = entity(prof, family)
        need(vals[:2] == [".AREA.", "$"], prof)
        if family == "IFCCIRCLEPROFILEDEF":
            need(vals[2] == "$" and float(vals[3]) > 0, tag)
            shape, values = "circle", (float(vals[3]),)
        elif family == "IFCRECTANGLEPROFILEDEF":
            w, h = map(float, vals[3:])
            need(vals[2] == "$" and min(w, h) > 0, tag)
            shape, values = "poly", ((-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2))
        elif family == "IFCARBITRARYCLOSEDPROFILEDEF":
            points = aggregate(entity(vals[2], "IFCPOLYLINE")[0])
            values = tuple(coord(q, "IFCCARTESIANPOINT") for q in points)
            need(values[0] == values[-1] and len(values) > 3 and all(len(q) == 2 for q in values), tag)
            shape = "poly"
        else:
            raise ValueError((tag, family))
        lookup[tag] = Solid(f[0].strip("'"), p, axis, u, v, float(length), shape, values)
    need(set(lookup) == set(TAGS), set(TAGS) - lookup.keys())
    return lookup


def projection_limits(w, d, slot_x, slot_y):
    """Angles in [0,90°] for this projection screen, not a transport solver."""
    diag = math.hypot(w, d)
    need(d <= slot_x < w and d <= slot_y < w, "model widths do not match the planned case")
    # X = diag*cos(theta-alpha); Y = diag*cos(theta-beta).
    alpha = math.atan2(d, w)
    beta = math.atan2(w, d)
    lower = math.degrees(alpha + math.acos(slot_x / diag))
    upper = math.degrees(beta - math.acos(slot_y / diag))
    need(0 <= upper <= 90 and 0 <= lower <= 90, "invalid angle")
    return lower, upper


def ranges_guest(wall_width, nominal_west, wardrobe_goal, travel_goal, extension, reserve=0):
    """Robust interval for signed X translation, for two fixed cross-sections only."""
    return [travel_goal + reserve - nominal_west + extension,
            wall_width - wardrobe_goal - reserve - extension]


def calculate(plan, ifc, mep):
    solids = parse_ifc(ifc)
    for segment in mep["segments"]:
        tag = segment["id"]
        if tag not in ("CW-0018.1", "SW-0051.1", "CW-0022.1", "P05-S0951.1"):
            continue
        shape = solids[tag]
        endpoint = [p+v*shape.length for p,v in zip(shape.origin, shape.axis)]
        need(shape.guid == segment["ifc_guid"], tag)
        need(math.dist(shape.origin, segment["a"]) < EPS
             and math.dist(endpoint, segment["b"]) < EPS, tag)
        if shape.profile == "circle":
            need(segment["d"] == 2*shape.data[0], tag)
    boxes = {k: s.bbox() for k, s in solids.items()}
    bounds = {k: box_json(v) for k, v in sorted(boxes.items())}
    f, openings, a = plan["furniture"], plan["openings"], plan["accessories"]
    prep, sink = f["prep"]["box"], f["sink"]["box"]
    seam = sink[0]
    lo, hi = boxes["P05-PT-01"]
    need(prep[0]+prep[2] == seam and prep[1:2] == sink[1:2] and prep[3] == sink[3], "cabinet seam")
    need(lo[0] < seam < hi[0] and prep[1] < lo[1] < hi[1] < prep[1]+prep[3], "outlet seam crossing")
    shadow = {
        "CW-0018.1": solids["CW-0018.1"].circle_cut(0, seam),
        "SW-0051.1": solids["SW-0051.1"].circle_cut(0, seam),
        "P05-PT-01": [[lo[1], hi[1]], [lo[2], hi[2]]],
    }
    for tag, (y, z) in shadow.items():
        need(prep[1] < y[0] < y[1] < prep[1]+prep[3] and 0 < z[0] < z[1] <= f["prep"]["height"], tag)
    panel = [seam-9, seam+9]
    hits_x = interval(*panel, lo[0], hi[0])
    # Three selected obstructions only. Their min-Y bounds are exact independent of X within the slice.
    min_y = min(v[0][0] for v in shadow.values())
    need(min_y == shadow["SW-0051.1"][0][0] and solids["SW-0051.1"].axis[1] == 0, "rear datum")
    panel_caps = {str(gap): min_y-prep[1]-gap for gap in (0, 10, 25, 50)}
    panel_west = lo[0]-9
    dw = plan["parts"]["dishwasher"]
    need(dw[0]+dw[2] == seam, "dishwasher panel")
    kitchen = {
        "seam_x_mm": seam, "outlet_width_in_prep_mm": seam-lo[0], "outlet_width_in_sink_mm": hi[0]-seam,
        "example_panel_thickness_mm": 18, "example_panel_outlet_mm3": hits_x*(hi[1]-lo[1])*(hi[2]-lo[2]),
        "seam_cut_yz_mm": {k: box_json(v) for k,v in shadow.items()},
        "front_y_mm": prep[1], "back_y_mm": prep[1]+prep[3],
        "selected_objects_frontmost_y_mm": min_y,
        "front_panel_depth_upper_bounds_mm": panel_caps,
        "rear_y_length_at_contact_mm": prep[1]+prep[3]-min_y,
        "sink_side_seam_max_x_mm": panel_west,
        "fixed_washer_west_to_panel_left_face_mm": panel_west-9-dw[0],
        "outlet_east_shift_to_clear_panel_only_mm": seam+9-lo[0],
    }

    lx,ly,lw,ld = f["laundry"]["box"]
    rx,ry,rw,rd = plan["rooms"]["Balcony_B"][0]
    opening = plan["doors"]["balconyB_door_leaf"]
    _, cy, _, cd = opening["closed_box"]
    _, oy, _, od = opening["open_box"]
    need(cy == oy and od < cd, opening)
    ap = [oy+od, cy+cd]
    gap_y = ap[1]-ap[0]
    con_y = 1400
    con_cut = solids["CW-0022.1"].circle_cut(1, con_y)
    left = con_cut[0][0]-rx
    right = rx+rw-con_cut[0][1]
    need(right < min(lw,ld) < left, "balcony split")
    lower, upper = projection_limits(lw, ld, left, gap_y)
    profiles = []
    for angle in (0, 5, 30, 45, 60, 85, 90):
        t = math.radians(angle)
        x, y = lw*math.cos(t)+ld*math.sin(t), lw*math.sin(t)+ld*math.cos(t)
        profiles.append({"theta_deg": angle, "gap_at_pipe_mm": round(left-x, 6),
                         "gap_at_door_mm": round(gap_y-y, 6)})
    w = boxes["balconyB_north"]
    cab = a["laundry_detergent"]
    cx, cby, cwidth, cdepth = cab["box"]
    cz, ch = cab["z"], cab["height"]
    wx = interval(cx, cx+cwidth, w[0][0], w[1][0])
    wz = interval(cz, cz+ch, w[0][2], w[1][2])
    disp = openings["balconyB_north"]["box"][1]-(cby+cdepth)
    machine_box = ([lx, ly, f["laundry"].get("z",0)], [lx+lw, ly+ld, f["laundry"]["height"]])
    in_machine = {}
    for tag in ("CW-W-V","SW-W-CO","SW-W-WM-TR","P12-PT-01","P13-PT-01"):
        b = boxes[tag]
        centre = [(i+j)/2 for i,j in zip(*b)]
        need(max(abs(i-j) for i,j in zip(centre,mep["nodes"][tag]["xyz"])) < EPS, tag)
        overlap = [interval(i,j,k,l) for i,j,k,l in zip(*b,*machine_box)]
        in_machine[tag] = dict(overlap_mm_per_axis=overlap, volume_mm3=math.prod(overlap),
                               gap_y_mm=max(0, machine_box[0][1]-b[1][1], b[0][1]-machine_box[1][1]))
    laundry = {
        "north_cabinet_window_projection_mm2": wx*wz,
        "cabinet_back_to_window_opening_inside_edge_mm": disp,
        "cabinet_back_to_ifc_window_envelope_mm": w[0][1]-(cby+cdepth),
        "device_dims_mm": [lw, ld], "nominal_room_x_span_mm":[rx,rx+rw],
        "pipe_cut_y_mm": con_y, "pipe_cut_xz_mm": box_json(con_cut),
        "clear_left_at_pipe_mm": left, "clear_right_at_pipe_mm": right,
        "clear_aperture_y_interval_mm": ap, "clear_aperture_mm": gap_y,
        "unrotated_centre_allowed_y_mm": [ap[0]+ld/2, ap[1]-ld/2],
        "pipe_screen_min_theta_deg": round(lower, 6),
        "door_screen_max_theta_deg": round(upper, 6),
        "same_orientation_screen_passes": lower <= upper,
        "rotation_width_max_mm": round(math.hypot(lw,ld),6),
        "rotation_allowance_in_room_mm": round(rw-math.hypot(lw,ld),6),
        "profiles": profiles, "product_vs_control_volume": in_machine,
    }
    bx, by, bw, bd = f["bedD"]["box"]
    fx = f["wardrobeD"]["box"][0]
    outlet_east = boxes["P02-PT-05"][1][0]
    east = fx-(bx+bw)
    west = bx-outlet_east
    trials = []
    for ext in (0,10,20,22.5,25,50,100):
        for extra in (0,10):
            x = ranges_guest(east,west,900,620,ext,extra)
            trials.append(dict(extension_per_side_mm=ext, reserve_each_section_mm=extra,
                               translate_east_min_mm=x[0], translate_east_max_mm=x[1],
                               passes_cross_sections=x[0] <= x[1],
                               shortfall_mm=max(0,x[0]-x[1])))
    guest = {"wardrobe_front_x_mm":fx, "outlet_east_edge_x_mm":outlet_east,
             "nominal_east_mm":east,"nominal_west_mm":west,"target_east_mm":900, "target_west_mm":620,
             "shared_extra_budget_mm":east+west-900-620,
             "trials":trials}
    return {"schema":1,"baseline":E01_COMMIT,"scope":"Design coordination only / not field-verified",
            "source_sha256":PINS, "ifc_guids":{k:v.guid for k,v in sorted(solids.items())},
            "ifc_aabbs_mm":bounds, "kitchen":kitchen,"laundry":laundry,"guest":guest}


class Sheet:
    INK = "#162f43"
    DIM = "#415d70"
    PALE = "#eef3f5"
    LINE = "#c6d4da"
    BLUE = "#19708d"
    WATER = "#d6f0ee"
    TEAL = "#096a63"
    WARM = "#f9e5d8"
    RED = "#a23324"

    def __init__(self, id_, title, desc):
        self.s = ['<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" '
                  'viewBox="0 0 1440 1018" role="img" aria-labelledby="sheet-title sheet-desc">',
                  f'<title id="sheet-title">{escape(title)}</title>',
                  f'<desc id="sheet-desc">{escape(desc)}</desc>',
                  '<style>text{font-family:"DejaVu Sans","Noto Sans CJK SC","Microsoft YaHei","PingFang SC",sans-serif}</style>']
        self.rect(0, 0, 1440, 1018, "#f6f8f7")
        self.rect(0, 0, 1440, 118, self.INK)
        self.text(48, 43, "176furnish   /   F01   建筑专业协调", 22, "#c9e5e5", 600)
        self.text(48, 91, title, 34, "white", 700)
        self.text(1394, 45, f"{id_}    |    HOLD", 24, "#ffcbb6", 700, "end")
        self.text(1394, 88, "单位 mm   ·   非施工图   ·   勿按图量尺", 18, "#dbe7eb", 400, "end")
        self.line(48, 960, 1392, 960, self.LINE)
        self.text(48, 991, "D01/E01 冻结模型   ·   X 东、Y 北、Z 向上   ·   Z0 为模型参考完成面   ·   厂家和实测证据均待提供", 18, self.DIM, 500)
        self.text(1392, 991, "F01  /  "+id_, 18, self.DIM, 600, "end")

    def rect(self, x, y, w, h, fill, edge="none", dash="", opacity=1):
        self.s.append(f'<rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" fill="{fill}" '
                      f'fill-opacity="{opacity}" stroke="{edge}" stroke-dasharray="{dash or "none"}" stroke-width="1.6"/>')

    def line(self, x, y, xx, yy, color=None, dash="none", width=1.6):
        self.s.append(f'<line x1="{x:.3f}" y1="{y:.3f}" x2="{xx:.3f}" y2="{yy:.3f}" '
                      f'stroke="{color or self.DIM}" stroke-dasharray="{dash}" stroke-width="{width}"/>')

    def ellipse(self, x, y, rx, ry, fill, edge=None):
        self.s.append(f'<ellipse cx="{x:.3f}" cy="{y:.3f}" rx="{rx:.3f}" ry="{ry:.3f}" fill="{fill}" '
                      f'stroke="{edge or self.TEAL}" stroke-width="1.6"/>')

    def text(self, x, y, txt, size=21, col=None, weight=400, anchor="start"):
        self.s.append(f'<text x="{x:.3f}" y="{y:.3f}" fill="{col or self.INK}" text-anchor="{anchor}" '
                      f'font-size="{size}" font-weight="{weight}">{escape(str(txt))}</text>')

    def panel(self, x, y, w, h, title, sub=""):
        self.rect(x, y, w, h, "white", self.LINE)
        self.text(x+25, y+40, title, 25, self.INK, 700)
        if sub:
            self.text(x+25, y+73, sub, 18, self.DIM)
        self.line(x+25, y+(86 if sub else 56), x+w-25, y+(86 if sub else 56), self.LINE)

    def notes(self, x, y, lines, size=20, step=33, color=None):
        for i, txt in enumerate(lines):
            self.text(x, y+i*step, txt, size, color or self.DIM)

    def dim(self, x, xx, y, txt, color=None):
        self.line(x, y, xx, y, color)
        for v in (x, xx):
            self.line(v, y-7, v, y+7, color)
        self.text((x+xx)/2, y-10, txt, 18, color or self.DIM, 700, "middle")

    def extract(self):
        return ("\n".join([*self.s, "</svg>"])+"\n").encode()


def kitchen_svg(result):
    k = result["kitchen"]
    s = Sheet("AR01", "厨房北排  |  备菜柜与水槽柜分界",
              "左图为原 IFC 在 X=3200 的 Y–Z 切片；右图为盒体跨缝的 X 向区间。并非安装图。")
    s.panel(48, 145, 785, 645, "01  分界剖面：假设连续侧板会挡住什么", "X3200，左为柜前／南，右为柜后／北。断面只画所选关键构件。")
    s.panel(855, 145, 537, 645, "02  插座跨缝，不能按标签下单", "X 方向尺寸窗，示意 18 mm 侧板居中。")
    sx, sy, scale = 126, 675, 0.49

    def xy(y, z):
        return sx+(y-k["front_y_mm"])*scale, sy-z*scale

    s.rect(sx, sy-850*scale, 600*scale, 850*scale, s.PALE, s.LINE)
    rear = k["selected_objects_frontmost_y_mm"]
    x = xy(rear, 0)[0]
    s.rect(x, sy-850*scale, xy(k["back_y_mm"],0)[0]-x, 850*scale, s.WARM, opacity=.68)
    s.line(x, sy-850*scale, x, sy, s.RED, "6 5")
    s.text(148, 281, "前板试算的最大范围", 17, s.DIM)
    s.text(148, 306, "需验证固定与检修", 16, s.DIM)
    for v in (0, 450, 850):
        x0,y0 = xy(k["front_y_mm"],v)
        s.line(x0-9,y0,x0,y0)
        s.text(x0-13,y0+6,f"Z{v}",16,s.DIM,400,"end")
    positions = {"CW-0018.1": 353,"P05-PT-01": 450,"SW-0051.1": 585}
    titles = {"CW-0018.1":"冷水管 Ø25 模型体", "P05-PT-01":"插座模型盒", "SW-0051.1":"排水管 Ø50 模型体"}
    for tag, (yb, zb) in k["seam_cut_yz_mm"].items():
        xc,yc = xy(sum(yb)/2,sum(zb)/2)
        rx,rz = (yb[1]-yb[0])*scale/2,(zb[1]-zb[0])*scale/2
        col = s.RED if tag == "P05-PT-01" else s.TEAL
        if tag == "P05-PT-01":
            s.rect(xc-rx,yc-rz,rx*2,rz*2,s.WARM,col)
        else:
            s.ellipse(xc,yc,rx,rz,s.WATER,col)
        y = positions[tag]
        s.line(xc+rx,yc,482,y-12,col)
        s.text(494,y,tag+"  "+titles[tag],19,col,700)
        s.text(494,y+27,f"Y {yb[0]:g}–{yb[1]:g}   |   Z {zb[0]:.1f}–{zb[1]:.1f}",18,s.DIM)
    s.dim(sx,xy(rear,0)[0],721,"351   前侧名义长度")
    s.dim(xy(rear,0)[0],xy(k["back_y_mm"],0)[0],721,"249   后带",s.RED)
    s.text(126,756,"Y2124",17,s.DIM)
    s.text(xy(k["back_y_mm"],0)[0],756,"Y2724",17,s.DIM,400,"end")
    a,b = result["ifc_aabbs_mm"]["P05-PT-01"]
    xp = lambda mm: 904+(mm-3110)*2.96
    for pos in (a[0], b[0]):
        s.line(xp(pos),285,xp(pos),486,s.LINE,"4 4")
    s.rect(xp(3191),305,(3209-3191)*2.96,143,s.WARM,s.RED)
    s.line(xp(3200),274,xp(3200),484,s.RED,"5 4")
    s.rect(xp(a[0]),354,(b[0]-a[0])*2.96,43,"#bbdce5",s.BLUE,opacity=.93)
    s.text(xp(3200),291,"X3200",18,s.RED,700,"middle")
    s.text(xp(a[0]),478,"3149",17,s.DIM,500,"middle")
    s.text(xp(b[0]),478,"3231",17,s.DIM,500,"middle")
    s.dim(xp(a[0]),xp(3200),528,"备菜侧 51")
    s.dim(xp(3200),xp(b[0]),528,"盆柜侧 31")
    s.text(886,582,"40,500 mm³",26,s.RED,700)
    s.notes(886,619,["盒体与示例侧板的模型重叠量。","留在原位不等于邻柜内可检修；",
                     "无实测板、整机、插头或拆换余量。"],18,33)
    s.text(886,753,"本图不定位开孔，也不批准移点。",18,s.RED,700)
    s.panel(48,811,1344,129,"决定：冻结北排下料，先把柜体、设备和机电合成一张剖面")
    s.notes(75,899,["核真正的侧板后缘与支承、整机安装腔及软线弯折；证明洗碗机不挪机即可安全断电，两个管路均可拆换。"],20)
    return s.extract()


def laundry_svg(result):
    d = result["laundry"]
    s = Sheet("AR02", "洗烘阳台  |  窗侧固定与整机投影",
              "窗与柜背是 X–Z 投影；两处通段是静态几何筛查，不是完整搬运路径。")
    s.panel(48,145,604,490,"01  北立面：柜背不能挂窗面","向北看 · IFC 窗实体与 D01 壁柜坐标。")
    s.panel(674,145,718,490,"02  两处通段不能用同一朝向","上：Y1400 平切 X；下：门洞中横向 Y。")
    win0,win1 = result["ifc_aabbs_mm"]["balconyB_north"]
    scale, left, bottom = .126, 108, 600
    def xz(x,z):
        return left+(x-4096)*scale,bottom-z*scale

    def r(x,z,width,height,col,edge,token):
        xx,yy=xz(x,z+height)
        s.rect(xx,yy,width*scale,height*scale,col,edge)
        if token:
            s.text(xx+width*scale/2,yy+height*scale/2+8,token,18,s.DIM,700,"middle")

    r(4096,0,997,2800,"white",s.LINE,"")
    r(win0[0],win0[2],win1[0]-win0[0],win1[2]-win0[2],s.WATER,s.TEAL,"")
    r(4216,0,750,1800,s.PALE,s.LINE,"机位")
    r(4216,1850,700,500,s.WARM,s.RED,"柜背")
    for z in (0,900,1800,2400,2800):
        xx,yy=xz(4096,z)
        s.line(xx-6,yy,xx,yy)
        s.text(xx-10,yy+5,z,16,s.DIM,400,"end")
    s.text(273,283,"350,000 mm²",28,s.RED,700)
    s.notes(273,323,["700 × 500 柜背完全落在窗洞上。","到洞口内沿 34，到模型窗体 74。","这个空隙不能作为承载或固定面。"],18,37)
    s.text(273,478,"先保留窗扇维护路径",20,s.INK,700)
    s.notes(273,514,["核启闭、取下纱窗和清洁，","确认独立基层后才重开柜深化。"],18,34)
    origin, scale = 733, .55
    pipe, door = d["clear_left_at_pipe_mm"], d["clear_aperture_mm"]
    s.text(origin,264,"A   冷水管 CW-0022.1  左侧",20,s.INK,700)
    s.rect(origin,296,d["device_dims_mm"][0]*scale,34,s.PALE,s.LINE)
    s.rect(origin,296,pipe*scale,34,s.WATER,s.TEAL)
    s.rect(origin+pipe*scale,296,25*scale,34,s.WARM,s.RED)
    s.dim(origin,origin+pipe*scale,369,"691.5   左间距",s.TEAL)
    s.text(1190,317,"机位长边 750",18,s.DIM)
    s.text(origin,408,f"要满足投影：θ ≥ {d['pipe_screen_min_theta_deg']:.3f}°",22,s.RED,700)
    s.text(origin,463,"B   西侧门洞  Y480–1205",20,s.INK,700)
    s.rect(origin,492,door*scale,34,s.WATER,s.TEAL)
    s.rect(origin,496,d["device_dims_mm"][1]*scale,26,"#bbdce5",s.BLUE)
    s.dim(origin,origin+door*scale,568,"725   名义门段",s.TEAL)
    s.text(1190,509,"机位短边 650",18,s.DIM)
    s.text(origin,607,f"要满足投影：θ ≤ {d['door_screen_max_theta_deg']:.3f}°",22,s.RED,700)
    s.panel(48,658,1344,282,"03  厂家现场要带来的不是一个设备尺寸")
    s.notes(78,752,["① 分体／包装尺寸、提手及安全姿态：按实际门套、五金和管路标高重放搬运；禁止假定拆管或破坏成品。",
                    "② CW-W-V、SW-W-CO、SW-W-WM-TR 完全落在控制体内：实物证明关断、清扫和拆换可完成。",
                    "③ P12 / P13 盒到机位南边的 Y 间隔仅 5：需带插头、接线朝向和工具复验。",
                    "④ 原 620 洗烘携篮 HOLD 不变：搬设备、取篮和主卧归柜是三次不同的见证。"],20,39)
    return s.extract()


def guest_svg(result):
    g = result["guest"]
    s = Sheet("AR03", "客房床柜  |  620 通行与 900 柜前操作",
              "上图为 Y−4580 截面的尺寸链，下图给出对床架外伸的平移敏感性。")
    s.panel(48,145,1344,346,"01  东西两处同时保留，预算不是每边都有","Y−4580 可同取插座与衣柜前缘两个侧段，不是完整路线。")
    start, scale = 125,0.372
    px = lambda x: start+(x-g["outlet_east_edge_x_mm"])*scale
    west_edge = g["outlet_east_edge_x_mm"]
    bx = west_edge+g["nominal_west_mm"]
    ex = g["wardrobe_front_x_mm"]-g["nominal_east_mm"]
    east = g["wardrobe_front_x_mm"]
    s.rect(px(west_edge),284,px(bx)-px(west_edge),87,s.WATER,s.TEAL)
    s.rect(px(bx),284,px(ex)-px(bx),87,s.PALE,s.LINE)
    s.rect(px(ex),284,px(east)-px(ex),87,s.WATER,s.TEAL)
    s.text(px(west_edge),267,"X311 插座东缘",19,s.DIM)
    s.text(px(east),267,"X3376 柜前缘",19,s.DIM,400,"end")
    s.text((px(bx)+px(ex))/2,337,"D01 床位   1500",24,s.INK,700,"middle")
    s.dim(px(west_edge),px(bx),427,"627   西侧")
    s.dim(px(ex),px(east),427,"938   东侧")
    s.text(78,469,"扣 620 + 900 后，共余 45 给床架外伸和额外边界。两侧外伸合计超过 45，单靠床平移无法同时满足。",20,s.RED,700)

    s.panel(48,511,836,429,"02  向东平移 ΔX 的可行区间", "两侧宽度的比较；额外预留不是施工公差。")
    s.text(75,630,"每侧外伸",18,s.DIM,700)
    s.text(278,630,"允许 ΔX",18,s.DIM,700)
    s.text(577,630,"余量条件",18,s.DIM,700)
    cases=((0,0),(10,10),(22.5,0),(25,0),(50,0))
    for row,(e,r) in enumerate(cases):
        trial = next(v for v in g["trials"] if v["extension_per_side_mm"] == e and v["reserve_each_section_mm"] == r)
        y = 675+row*48
        s.line(75,y+13,854,y+13,s.LINE)
        s.text(80,y,f"{e:g}",22,s.INK)
        a,b=trial["translate_east_min_mm"],trial["translate_east_max_mm"]
        color=s.TEAL if trial["passes_cross_sections"] else s.RED
        s.text(279,y,f"{a:g}  至  {b:g}" if a<b else f"{a:g}" if a==b else "无区间",22,color,700)
        label = (f"几何差 {trial['shortfall_mm']:g}" if a>b else
                 "刚好相切，不能下单" if a==b else
                 f"每截面再留 {r:g}" if r else "未计安装偏差")
        s.text(577,y,label,18,color,600)

    s.panel(906,511,486,429,"03  样板复验，保留限用条件", "收货前要求真实床架和插座样品。")
    s.notes(938,633,["• 量软包、床脚和插头的突出量。",
                     "• 先试 620 载物，再开柜取最大件。",
                     "• 不改室内墙、门或预留点。",
                     "• D01 入口 620 不延长到衣柜。",
                     "• 仍须保留插座检修及使用条件。"],19,49)
    return s.extract()


RFIS = [
    ("AR01-1", "厨房北排｜柜缝、P05", "X3200；P05-PT-01；P05-S0951.1", "精装墙/台面标高；柜内侧板 x/y/z；实际插座壳体/盖板与插头，加拆卸手和转弯空间；整机占位和固定面", "柜体深化图（版次）+ 带尺照片 + 安装状态断电样板", "电气＋定制柜", "挡板和机壳不挡拔插，可独立隔离；两专业对同一剖面签认"),
    ("AR01-2", "厨房北排｜给水与排水越缝", "CW-0018.1；SW-0051.1", "实测带保温外包围、实际接口/法兰和排水内底；侧板路径、局部支承、净空、抽出方向、手与容器", "综合柜内横剖面 + 阀件/管件安装图 + 清扫和接水见证", "给排水＋定制柜", "有核准的服务带和可移除构件，排水路径、止水维护和柜体承载均复验"),
    ("AR01-3", "厨房北排｜整机与模块", "X1720–3976；parts.dishwasher", "踢脚/台面/吊柜三层最小宽及对角差；实物宽深高和拆换路径，端封、封边及安装公差", "实测表 + 厂家设备版本 + 北排完整定制立面", "建筑＋定制柜＋设备方", "整机安装与移出在实测柜腔重放完成；不按概念面板下料"),
    ("AR02-1", "洗烘阳台｜北窗与柜背", "balconyB_north；laundry_detergent", "窗扇开闭/清洁轨迹、纱窗拆卸、既有保温和防水线，拟固定基材及边界；真实柜悬重", "开窗照片 + 承载核定/固定详图 + 维护样板", "建筑＋结构/物业＋定制柜", "不以玻璃、窗框或未知基层承载；无合法可靠载体则取消该柜"),
    ("AR02-2", "洗烘阳台｜搬机", "balconyB_door；Y1400；CW-0022.1", "两层设备/外包装的宽深高、件重、可搬姿态、扶持和转角；门框/把手最窄净段与实装管罩突出", "厂家搬运书 + 有载模拟录像 + 标出未占用的洁净路线", "建筑＋给排水＋设备方", "按真实设备及固定件验证进退，断水断电和恢复可见证；不将静态角度算例当路线"),
    ("AR02-3", "洗烘阳台｜关水、通水与检修", "CW-W-V；SW-W-CO；SW-W-WM-TR；P12-PT-01；P13-PT-01", "阀门握持/回转及不挪机触达；清扫需手、工具和接水；电源插拔方向、软线与拆换及防水保护", "柜内三维与现场照片 + 关断、清扫和设备断开/恢复的见证", "给排水＋电气＋设备方", "日常关断和清扫不靠拆固定构件；设备拆装及通水复验按厂家批准顺序"),
    ("AR02-4", "洗烘取篮与主卧归柜｜独立 HOLD", "P1；P2；CW-0022.1；L03-S0507.1", "实装带载篮、门扇五金、竖向件；按起终点逐步演练，把椅子状态和手臂空间写明", "全程动作和两处测点证据；开门角度及最窄截面", "建筑＋给排水＋电气", "P1 与 P2 同一实际工况闭合；设备可搬与小件对照均不得代替"),
    ("AR03-1", "客房｜可购床架与柜", "bedD；wardrobeD；P02-PT-05", "床架不对称外伸、被褥及插头突出；柜前沿+把手、实际取用对象、与床位共用的安装公差", "真实产品图或模板 + 同一 X 基准的测点照片", "建筑＋定制柜＋业主", "900/620 若继续作为目标，两个侧段须同时满足；不满足先重选床架或由业主接受有记录的不同用法"),
    ("AR03-2", "客房｜入口与门内深处", "D01 客房终点 Y−4200；东柜门前", "幕布下放、座椅与真门五金；最窄截面、转弯及最大物件可推拉的对向状态，区分终点", "复验同端点并单做深处；注明路径整段和排除的工况", "建筑＋定制柜", "入口通过不代替床边及开柜；实物操作及人身临场型式分别签认"),
]


def csv_field():
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["F01 编号","位置","模型证据","现场记录内容","需附证据","责任签认",
                     "解除条件","当前状态","最小值/最大值及单位","实物型号与安装图版本",
                     "照片/样板/检验记录编号","核验人及日期","施工或采购另行放行号"])
    for row in RFIS:
        writer.writerow([*row,"HOLD", "", "", "", "", ""])
    return out.getvalue().encode("utf-8-sig")


def read_pinned():
    documents = []
    for name, h in PINS.items():
        data = (ROOT/name).read_bytes()
        need(hashlib.sha256(data).hexdigest() == h, f"Hash mismatch {name}")
        documents.append(data.decode("utf-8"))
    return json.loads(documents[0]), documents[1], json.loads(documents[2])


def self_test(plan, ifc, mep, r):
    k, d, g = r["kitchen"], r["laundry"], r["guest"]
    need(k["example_panel_outlet_mm3"] == 40_500, "kitchen box/board overlap")
    need(k["seam_cut_yz_mm"]["CW-0018.1"] == [[2627.5,2652.5],[537.5,562.5]], "CW section")
    need(k["seam_cut_yz_mm"]["SW-0051.1"] == [[2475,2525],[89.208701,139.220179]], "SW oblique section")
    need(k["front_panel_depth_upper_bounds_mm"]["25"] == 326, "selected 25 mm gap trial")
    need(k["fixed_washer_west_to_panel_left_face_mm"] == 531, "same axis washer-front width test")
    need(d["device_dims_mm"] == [750,650] and d["clear_aperture_mm"] == 725, "washer/door")
    need(d["clear_left_at_pipe_mm"] == 691.5 and d["same_orientation_screen_passes"] is False, "projection limit")
    need(d["north_cabinet_window_projection_mm2"] == 350000, "cabinet/window")
    need(all(d["product_vs_control_volume"][v]["gap_y_mm"] == 5
             for v in ("P12-PT-01","P13-PT-01")), "laundry electrical nose")
    need(g["shared_extra_budget_mm"] == 45, "east/west budget")
    need(ranges_guest(938,627,900,620,50) == [43,-12], "impossible large bedframe")
    # Independent numerical cross-check; retain the exact trigonometric cut as the result.
    both, pipe, door = [], [], []
    for i in range(9001):
        deg = i/100
        t = math.radians(deg)
        x, y = 750*math.cos(t)+650*math.sin(t), 750*math.sin(t)+650*math.cos(t)
        if x <= 691.5:
            pipe.append(deg)
        if y <= 725:
            door.append(deg)
        if x <= 691.5 and y <= 725:
            both.append(deg)
    need(not both and (min(pipe),max(door)) == (86.75,6.01), "9001-angle independent screen")
    # Negative controls: deletion, unsupported rotated placement, end-cap,
    # and shifts changing cabinetry/IFC interpretation must not look authentic.
    negative = [
        lambda: calculate(plan, ifc.replace("'P05-PT-01 ", "'IGNORED-P05 ", 1), mep),
        lambda: parse_ifc(ifc.replace("#8967=IFCAXIS2PLACEMENT3D(#8966,#5882,#5883)",
                                      "#8967=IFCAXIS2PLACEMENT3D(#8966,#5882,#5882)",1)),
        lambda: parse_ifc(ifc)["SW-0051.1"].circle_cut(0, 2930),
        lambda: parse_ifc(ifc)["CW-0022.1"].circle_cut(0, 4800),
        lambda: calculate(dict(plan, furniture={**plan["furniture"],
                                                "sink":{**plan["furniture"]["sink"],"box":[3240,2124,776,600]}}),
                          ifc,mep),
    ]
    for probe in negative:
        try:
            probe()
        except ValueError:
            pass
        else:
            raise ValueError("corrupt model or unsupported geometry was not detected")
    rows = list(csv.reader(io.StringIO(csv_field().decode("utf-8-sig"))))
    need(len(rows) == 10 and len({row[0] for row in rows}) == 10
         and all(row[7:] == ["HOLD","","","","",""] for row in rows[1:]), "field register")
    print("self-test: 12 pinned IFC solids, 9,001-angle negative screen, 5 corruption controls, 9 field holds: OK")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate JSON, field register, and three SVGs")
    parser.add_argument("--self-test", action="store_true", help="replay analytical/negative controls")
    p = parser.parse_args()
    plan,ifc,mep = read_pinned()
    r = calculate(plan,ifc,mep)
    files = {
        "evidence.json": (json.dumps(r,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n").encode(),
        "field-rfi-template.csv": csv_field(),
        "AR01-kitchen.svg": kitchen_svg(r),
        "AR02-laundry.svg": laundry_svg(r),
        "AR03-guest.svg": guest_svg(r),
    }
    if p.self_test:
        self_test(plan,ifc,mep,r)
    for name, data in files.items():
        target = HERE/name
        if p.write:
            target.write_bytes(data)
        need(target.read_bytes() == data, f"Generated output differs: {name}")
        print(f"{name}: OK")


if __name__ == "__main__":
    main()
