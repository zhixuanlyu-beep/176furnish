"""Rebuild E01 joinery / finishes coordination evidence. Python 3.9+, stdlib only.

Run without arguments to compare both outputs. --write regenerates them beside this file.
D01 is immutable. Quantities are design-space controls, not fabrication dimensions.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import re
from collections import defaultdict
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
D01 = HERE.parent / "d01"
PINS = {
    "layout-D01.json": "138a20c3a98020c6750c9c7aa54c471f490d141953058d3d56e60425aebad7b1",
    "mep/coordination-D01.json": "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520",
    "mep/176furnish-D01-MEP.ifc": "86d94a3130c0d08dc5106f37f11985327c868571daec8fd2d5c021de6b17fc66",
}
ROOMS = {
    "Hall": "玄关／过厅", "Study": "家庭厅", "Bedroom_A": "主卧",
    "Bedroom_B": "儿童房", "Bedroom_D": "客房", "Bath_A": "主卫",
    "Bath_Public": "客卫", "Kitchen": "厨房", "C_Prep_Dining": "餐区／西厨",
    "Living": "客厅", "Balcony_A": "休闲阳台", "Balcony_B": "洗烘阳台",
}


def read(name):
    buf = (D01 / name).read_bytes()
    if hashlib.sha256(buf).hexdigest() != PINS[name]:
        raise ValueError(f"Source changed: {name}. Re-audit model, dimensions and drawing before rebasing.")
    return json.loads(buf) if name.endswith(".json") else buf.decode("utf-8")


def number(n):
    return f"{n:.6f}".rstrip("0").rstrip(".")


def inside(box, pt):
    x, y, w, h = box
    return x < pt[0] < x + w and y < pt[1] < y + h


def span(a, size_a, b, size_b):
    return max(0, min(a + size_a, b + size_b) - max(a, b))


def overlap(a, b):
    return span(a[0], a[2], b[0], b[2]) * span(a[1], a[3], b[1], b[3])


def zones(plan, ifc):
    """Partition all rectangle boundaries, not a raster. Check against 13 pinned IFC area tags."""
    blocks = list(plan["walls"].values()) + [
        o["box"] for o in plan["openings"].values()
        if o["kind"] == "window" or o["kind"].startswith("bay")
    ]
    # Only the fixed D01 export carries these contiguous tuples; not a general IFC reader.
    tags = re.findall(
        r"'SourceRoom',\$,IFCTEXT\('([^']+)'\),\$\);\s*"
        r"#\d+=IFCPROPERTYSINGLEVALUE\('RawArea_m2',\$,IFCAREAMEASURE\(([\d.]+)\),\$\);\s*"
        r"#\d+=IFCPROPERTYSINGLEVALUE\('ConceptArea_m2',\$,IFCAREAMEASURE\(([\d.]+)\)",
        ifc,
    )
    expect = defaultdict(lambda: [0.0, 0.0])
    for room, raw, net in tags:
        expect[room][0] += float(raw)
        expect[room][1] += float(net)
    if len(tags) != 13 or set(expect) != set(ROOMS) or set(plan["rooms"]) != set(ROOMS):
        raise ValueError("Expected 13 D01 area tuples for 12 rooms, including both Hall parts.")
    for room in ROOMS:
        mask = plan["rooms"][room]
        cuts = [b for b in blocks if any(overlap(b, m) > 0 for m in mask)]
        xs = sorted({v for x, y, w, h in mask + cuts for v in (x, x + w)})
        ys = sorted({v for x, y, w, h in mask + cuts for v in (y, y + h)})
        raw = net = 0
        for a, b in zip(xs, xs[1:]):
            for c, d in zip(ys, ys[1:]):
                p = (a + (b - a)/2, c + (d - c)/2)
                if any(inside(m, p) for m in mask):
                    raw += (b - a)*(d - c)
                    if not any(inside(block, p) for block in cuts):
                        net += (b - a)*(d - c)
        values = (raw / 1e6, net / 1e6)
        if any(abs(i - j) > 1e-6 for i, j in zip(values, expect[room])):
            raise ValueError(f"Area disagreement: {room} {values} vs {expect[room]}")
        yield room, *values


def door_cases(plan):
    groups = defaultdict(list)
    for door in plan["doors"].values():
        groups[door["opening"]].append(door)
    if len(groups) != 8 or sum(map(len, groups.values())) != 9:
        raise ValueError("Door schedule changed")
    for name in sorted(groups):
        leaves = groups[name]
        x, y, w, h = plan["openings"][name]["box"]
        axis = 0 if w > h else 1
        # For swing leaves, bound the nominal frame by the outer ends of the closed leaves.
        # Use opening edges for the sliding leaf; its closed box overlaps the jambs.
        if leaves[0].get("kind") == "sliding":
            lo, hi = (x, x + w) if axis == 0 else (y, y + h)
        else:
            lo = min(v["closed_box"][axis] for v in leaves)
            hi = max(v["closed_box"][axis] + v["closed_box"][axis+2] for v in leaves)
        for use_both in ([False, True] if len(leaves) == 2 else [False]):
            start, gaps = lo, []
            opened = [
                v["open_box" if use_both or i == 0 else "closed_box"]
                for i, v in enumerate(leaves)
            ]
            for box in sorted(opened, key=lambda b: b[axis]):
                a = max(lo, box[axis])
                b = min(hi, box[axis] + box[axis+2])
                if b > a:
                    gaps.append(max(0, a - start))
                    start = max(start, b)
            gaps.append(max(0, hi - start))
            suffix = ("／双开" if use_both else "／主扇") if len(leaves) == 2 else ""
            yield name, suffix, max(w, h), max(gaps)


def make_csv(plan, nodes, ifc):
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["编号", "区或洞口", "对象", "模型核算项", "结果", "单位", "限制／动作"])
    ids = set()

    def add(tag, room, source, item, n, unit, note):
        if tag in ids:
            raise ValueError(f"Duplicate ID {tag}")
        ids.add(tag)
        writer.writerow([tag, room, source, item, number(n), unit, note])

    area = list(zones(plan, ifc))
    for i, (room, raw, net) in enumerate(area, 1):
        add(f"F{i:02d}", room, ROOMS[room], "扣墙及窗台后投影", net, "m²",
            f"原掩膜 {number(raw)}；扣 {number(raw-net)}。不扣家具，不含损耗，不作订货量。")
    add("F00", "全屋", "13 IfcSpace", "分区投影之和", sum(v[2] for v in area), "m²",
        f"原掩膜和 {number(sum(v[1] for v in area))}；不作建筑面积或实铺量。")
    for i, (name, state, rough, opening) in enumerate(door_cases(plan), 1):
        add(f"DO{i:02d}", name, f"洞口 {number(rough)}{state}", "全开名义投影通段", opening, "mm",
            "不含把手、门挡、实际门框和施工偏差；不证明可全开、疏散或无障碍达标。")
    # Strict centre-in-envelope test. A service inside a cupboard need not be a clash.
    furniture = plan["furniture"]
    for key in sorted(furniture):
        f = furniture[key]
        x, y, w, h = f["box"]
        z = f.get("z", 0)
        for code in sorted(nodes):
            node = nodes[code]
            a, b, c = node["xyz"]
            if node["kind"] not in {"VALVE", "TRAP", "CLEAN", "OUT"}:
                continue
            if inside(f["box"], (a, b)) and z < c < z + f["height"]:
                add(f"S-{key}-{code}", f["room"], f"{key} / {code}", "中心到最近平面边界",
                    min(a-x, x+w-a, b-y, y+h-b), "mm",
                    f"{node['name']} @ ({a},{b},{c})；中心在控制体内，需核操作面及完整拆换路径，非实体碰撞。")

    f = {key: item["box"] for key, item in furniture.items()}
    a = plan["accessories"]
    u = {key: item["box"] for key, item in plan["use_zones"].items()}
    op = plan["openings"]
    hw = plan["hardware_assumptions"]

    def detail(tag, room, source, item, n, note, unit="mm"):
        add("J"+tag, room, source, item, n, unit, note)

    shoe = f["shoe"]
    clearance = plan["doors"]["family_entry_main_leaf"]["open_box"][0] - sum(shoe[::2])
    detail("01", "Hall", "shoe / family_entry_main_leaf", "全开门至鞋柜东端，扣把手和安装假设",
           clearance - hw["room_door_handle_projection_mm"] - hw["installation_route_allowance_mm"],
           f"裸间距 {number(clearance)}，仅计50把手和10预留。")
    detail("02", "Study", "shoe / study_shallow", "鞋柜背与浅柜南端", f["study_shallow"][1] - sum(shoe[1::2]),
           "非储物位；核背板、收口和检修。")
    bed = f["bedA"]
    detail("03", "Bedroom_A", "bedA / A_bedside_east / A_bedside_west", "床架各外伸100后的最小侧几间隔",
           min(bed[0] - sum(f["A_bedside_west"][::2]), f["A_bedside_east"][0] - sum(bed[::2])) - 100,
           "端面饰层、插头、线缆未计。")
    detail("04", "Bedroom_B", "B_door_leaf / wardrobeB", "门扇闭态北沿至柜前Y差",
           sum(plan["doors"]["B_door_leaf"]["closed_box"][1::2]) - sum(f["wardrobeB"][1::2]),
           "入口截面上界参考；非全程净距。")
    shelf = a["B_head_shelf"]
    detail("05", "Bedroom_B", "B_head_shelf / bedB", "沿X伸入床上方的投影",
           span(*shelf["box"][::2], *f["bedB"][::2]), "并非实体冲突；坐起高度与防坠待核。")
    guest = f["bedD"]
    detail("06", "Bedroom_D", "bedD / D_wardrobe_access", "床架各外伸50后与柜前操作带的交叠宽",
           span(guest[0]-50, guest[2]+100, *u["D_wardrobe_access"][::2]),
           "仅操作带重叠，不是与柜体重叠。")
    detail("07", "Bedroom_D", "P02-PT-04 / D_bedside", "插座中心至薄搁板东沿X差",
           nodes["P02-PT-04"]["xyz"][0] - sum(f["D_bedside"][::2]), "非导线长度；明确床头哪一侧使用。")
    detail("08", "Bath_Public", "shower_public / SW-B-SH", "淋浴矩形最远角到地漏中心直线",
           max(math.hypot(x-nodes["SW-B-SH"]["xyz"][0], y-nodes["SW-B-SH"]["xyz"][1])
               for x in (f["shower_public"][0], sum(f["shower_public"][::2]))
               for y in (f["shower_public"][1], sum(f["shower_public"][1::2]))),
           "不代表实际坡长、坡率、找坡或降板已成立。")
    detail("09", "Bath_Public", "public_changing / public_basin_use", "换衣和洗漱操作区交叠",
           overlap(u["public_changing"], u["public_basin_use"]), "按单人顺序使用。", "mm²")
    detail("10", "Kitchen", "hob / prep / sink", "北排对名义净宽的剩余量",
           plan["rooms"]["Kitchen"][0][2] - sum(f[k][2] for k in ("hob", "prep", "sink")),
           "未留独立找方或端封预算；不能按三段净尺寸下单。")
    detail("11", "Kitchen", "P05-PT-01 / sink", "中心在盆柜西缘以西",
           f["sink"][0] - nodes["P05-PT-01"]["xyz"][0], "核洗碗机深度、插头和邻柜检修面。")
    for i, key in enumerate(("combi_steam_oven", "built_in_microwave"), 12):
        app = plan["appliances"][key]
        for count in (4, 6):
            chairs = [item for k, item in f.items() if k.startswith(f"chair{count}_")
                      and span(*f["tower"][::2], *item[::2]) > 0]
            gap = min(c[1] for c in chairs) - sum(f["tower"][1::2])
            detail(f"{i}-{count}", "C_Prep_Dining", f"{key} / {count}座", "门全开及操作人后剩余纵深",
                   gap - app["opening"] - app["operator"],
                   f"关门至椅 {number(gap)}；椅后撤100须再减100，不作旁通道。")
    detail("14", "C_Prep_Dining", "fridge / island", "冰箱前缘至岛台南侧",
           f["island"][1] - sum(f["fridge"][1::2]), "未扣开门、取抽屉、插接、人体和搬修。")
    detail("15", "Living", "screen_down / D_door_leaf", "幕布南端到全开门板北沿，扣名义把手",
           u["screen_down"][1] - sum(plan["doors"]["D_door_leaf"]["open_box"][1::2]) -
           hw["room_door_handle_projection_mm"], "只适用于名义投影，非整段通道。")
    detail("16", "Balcony_A", "balconyA_hanging / wall_balconyA_head2_0", "展开晾晒区北沿至墙南面",
           plan["walls"]["wall_balconyA_head2_0"][1] - sum(u["balconyA_hanging"][1::2]),
           "不含衣物外摆与窗扇；不证实可固定。")
    north = op["balconyB_north"]["box"]
    cab = a["laundry_detergent"]
    # Sill and height are pinned IFC properties, not measured values.
    m = re.search(r"IFCWINDOW\('[^']+',\$,'balconyB_north'.*?'Sill_mm',\$,IFCLENGTHMEASURE\(([\d.]+)\).*?"
                  r"'WindowHeight_mm',\$,IFCLENGTHMEASURE\(([\d.]+)\)", ifc, re.S)
    if not m or tuple(map(float, m.groups())) != (900, 1500):
        raise ValueError("North window elevation changed")
    dx = span(*north[::2], *cab["box"][::2])
    dz = span(*map(float, m.groups()), cab["z"], cab["height"])
    detail("17", "Balcony_B", "laundry_detergent / balconyB_north", "柜背投向北窗的重叠面积",
           dx*dz, f"{number(dx)}×{number(dz)}；非实体碰撞，北面未证实有承重载体。", "mm²")
    detail("18", "Balcony_B", "laundry_detergent / balconyB_north", "柜背距洞口内沿",
           north[1] - sum(cab["box"][1::2]), "洞口边界不是玻璃表面；不得按实墙挂柜。")
    return stream.getvalue().encode("utf-8-sig")


def make_svg(plan, nodes):
    """Four owner-readable model extracts. Individual panels have independent scales."""
    ink, dim, teal, coral = "#183546", "#446174", "#006b66", "#b73f24"
    block, water, attention = "#e8eef1", "#d2efe9", "#ffdfcd"
    pic = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1240" viewBox="0 0 1600 1240">',
        '<title>E01 住宅工程接口详图：洗烘、厨房、客房、客卫</title>',
        '<desc>按 D01 原坐标绘制的局部核验图。不同图框比例不同，非现场尺寸、施工图或开孔依据。</desc>',
        '<style>text{font-family:"Noto Sans CJK SC","Microsoft YaHei","PingFang SC",sans-serif}</style>',
    ]

    def text(x, y, label, size=19, color=ink, weight=400, anchor="start"):
        pic.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{color}" '
                   f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(label))}</text>')

    def rect(x, y, w, h, fill, stroke="none", dash="", opacity=1):
        pic.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
                   f'fill="{fill}" fill-opacity="{opacity}" stroke="{stroke}" stroke-width="1.7" '
                   f'stroke-dasharray="{dash or "none"}"/>')

    def line(x, y, x2, y2, color=dim, dash="none"):
        pic.append(f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                   f'stroke="{color}" stroke-width="1.8" stroke-dasharray="{dash}"/>')

    def dot(x, y, color=coral):
        pic.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="6" stroke="white" stroke-width="1.5" fill="{color}"/>')

    def xy(x, y):
        return left + (x - origin_x) * scale, bottom - (y - origin_y) * scale

    def draw(box, fill=block, edge=dim, label="", dash="", opacity=1):
        x, y, w, h = box
        px, py = xy(x, y+h)
        rect(px, py, scale*w, scale*h, fill, edge, dash, opacity)
        if label:
            text(px+w*scale/2, py+h*scale/2+6, label, 18, ink, 500, "middle")

    def mark(tag, color=coral):
        x, y = xy(*nodes[tag]["xyz"][:2])
        dot(x, y, color)
        return x, y

    def note(x, y, headline, *body):
        text(x, y, headline, 21, ink, 700)
        for j, txt in enumerate(body):
            text(x, y+32*(j+1), txt, 18, dim)

    f = {key: val["box"] for key, val in plan["furniture"].items()}
    rect(0, 0, 1600, 1240, "#f3f5f3")
    rect(0, 0, 1600, 119, ink)
    text(52, 49, "176furnish   /   E01     建筑装修与设备检修", 31, "white", 700)
    text(52, 91, "D01 协调模型摘图    ·    原始户型及预留点不动    ·    单位 mm    ·    各图独立比例", 20, "#bcd8dc")
    text(1540, 71, "设计协调   /   未放行", 24, "#ffcbab", 700, "end")
    for x, y, heading in [
        (50, 145, "01   洗烘阳台  /  向北看 · X–Z 立面"),
        (810, 145, "02   厨房北排  /  俯视 · 北向上"),
        (50, 635, "03   客房床柜  /  俯视 · 北向上"),
        (810, 635, "04   客卫  /  俯视 · 北向上"),
    ]:
        rect(x, y, 740, 470, "white", "#cbd7d9")
        text(x+28, y+45, heading, 25, ink, 700)
        line(x+28, y+65, x+712, y+65, "#dce3e6")

    left, bottom, scale, origin_x, origin_y = 145, 573, .121, 4096, 0
    win = plan["openings"]["balconyB_north"]["box"]
    cab = plan["accessories"]["laundry_detergent"]
    machine = plan["furniture"]["laundry"]
    draw([origin_x, 0, 997, 2800], "#fbfbf8")
    draw([win[0], 900, win[2], 1500], water, teal)
    draw([machine["box"][0], 0, machine["box"][2], machine["height"]], block, dim, "洗烘", "", .91)
    draw([cab["box"][0], cab["z"], cab["box"][2], cab["height"]], attention, coral, "壁柜", "", .95)
    for z in (0, 900, 1800, 2400, 2800):
        _, py = xy(origin_x, z)
        text(126, py+6, z, 16, dim, 400, "end")
        line(131, py, 145, py)
    line(*xy(cab["box"][0]+cab["box"][2], cab["z"]+250), 310, 319, coral)
    text(327, 307, "700 × 500 柜背全落在窗洞投影内", 22, coral, 700)
    text(327, 339, "北窗 X4216–5093，Z900–2400。", 18, dim)
    text(327, 369, "柜背距窗洞内沿 34，不是贴实墙。", 18, dim)
    note(327, 433, "先核固定与检修，再定柜",
         "禁止以玻璃、窗框或设备顶面承托。", "阀门 CW-W-V、清扫口 SW-W-CO", "投影在机位内，须证明能触及并拆换。")
    text(77, 598, "窗洞以绿色标示；立面投影重叠不等于实体相撞。", 16, dim)

    left, bottom, scale, origin_x, origin_y = 865, 433, .278, 1720, 2124
    for key, label in (("hob", "灶台   680"), ("prep", "备菜   800"), ("sink", "水槽   776")):
        draw(f[key], water if key == "sink" else block, dim)
        x, y, w, h = f[key]
        tx, ty = xy(x+w/2, y+147)
        text(tx, ty, label, 19, ink, 500, "middle")
    for tick in (1720, 2400, 3200, 3976):
        px, py = xy(tick, 2724)
        text(px, py-15, tick, 16, dim, 400, "middle")
    draw(plan["parts"]["dishwasher"], attention, coral)
    x, y = mark("P05-PT-01")
    line(x-6, y, x-42, y, coral)
    text(x-48, y+5, "P05-PT-01", 17, coral, 700, "end")
    x, y = mark("SW-K-CO", teal)
    text(x-12, y+6, "SW-K-CO", 16, teal, 700, "end")
    text(863, 473, "680 + 800 + 776 = 2256，未留端封和找方余量。", 21, ink, 700)
    text(863, 515, "插座预留中心 X3190，仍在分界线以西 10。", 19, coral, 700)
    text(863, 550, "红线只示洗碗机面板。用整机深度和插头弯折尺寸复核，", 18, dim)
    text(863, 580, "不可把“隔邻柜”标签当成柜内可检修的证明。", 18, dim)

    left, bottom, scale, origin_x, origin_y = 87, 1055, .098, 0, -6262
    draw(plan["rooms"]["Bedroom_D"][0], "#fafbfa")
    draw(plan["use_zones"]["D_wardrobe_access"]["box"], water, teal, "", "5 4")
    draw(f["wardrobeD"], block, dim, "柜")
    bed = f["bedD"]
    draw([bed[0]-50, bed[1]-50, bed[2]+100, bed[3]+100], "none", coral, "", "5 3")
    draw(bed, block, dim, "1500 × 2000")
    draw(f["D_bedside"], attention, coral)
    qx, qy = mark("P02-PT-04")
    text(qx, qy-13, "04", 16, coral, 700, "middle")
    x, y = mark("P02-PT-05")
    text(x, y-14, "05", 16, coral, 700, "middle")
    text(87, 1087, "绿区：柜前 900 操作带；虚线：外伸 50 的床架。", 16, dim)
    note(502, 779, "柜前操作余量", "床垫至柜 938。", "床架外伸 50 后只余", "888，侵入操作带 12。")
    note(502, 943, "西侧还要扣插座", "P02-PT-05 东缘 X311。", "至外扩床架余 577，", "620 方框不能照搬。")

    left, bottom, scale, origin_x, origin_y = 857, 996, .178, -780, 1370
    draw(plan["rooms"]["Bath_Public"][0], "#fafbfa")
    wet = f["shower_public"]
    draw(wet, water, teal)
    draw(f["Bath_Public_wc"], block, dim, "厕")
    draw(f["Bath_Public_basin"], block, dim, "盆")
    change = plan["use_zones"]["public_changing"]["box"]
    draw(change, attention, coral, "换衣", "5 4", .6)
    px, py = mark("SW-B-SH", teal)
    line(px, py, *xy(wet[0]+wet[2], wet[1]), teal, "6 4")
    mark("SW-B-FD", teal)
    text(897, 898, "淋浴", 18, teal, 700, "middle")
    text(913, 948, "900 × 1354", 15, teal, 500, "middle")
    draw(plan["doors"]["bath_door_leaf"]["open_box"], ink, ink)
    draw(plan["openings"]["bath_door"]["box"], "none", dim, "", "5 4")
    text(857, 1068, "移门西停靠", 16, dim)
    text(1040, 1068, "洞口 800", 16, dim)
    note(1311, 770, "地漏只是预留", "虚线 1301.7 是", "地漏到最远角的", "平面直线，不是", "坡长或高差。")
    note(1311, 957, "操作区共享", "换衣与用盆重叠", "480 × 600；", "单人错时使用。")

    text(52, 1158, "核验顺序：实测完成面与基层 → 取得真实产品外形及拆换图 → 放样运动和检修 → 对应专业签认。", 21, ink, 600)
    text(52, 1198, "数据源：layout-D01.json、coordination-D01.json、D01 IFC 与客房路线复核。图省略无关构件，勿按图量尺或开孔。", 18, dim)
    pic.append("</svg>")
    return ("\n".join(pic)+"\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate both E01 architecture outputs")
    args = parser.parse_args()
    plan = read("layout-D01.json")
    nodes = read("mep/coordination-D01.json")["nodes"]
    ifc = read("mep/176furnish-D01-MEP.ifc")
    outputs = {"arch-check.csv": make_csv(plan, nodes, ifc), "arch-details.svg": make_svg(plan, nodes)}
    for name, data in outputs.items():
        path = HERE / name
        if args.write:
            path.write_bytes(data)
        if path.read_bytes().replace(b"\r\n", b"\n") != data:
            raise SystemExit(f"Generated output differs: {name}")
        print(f"{name}: OK ({len(data)} bytes)")


if __name__ == "__main__":
    main()
