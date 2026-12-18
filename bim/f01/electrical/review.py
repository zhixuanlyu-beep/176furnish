"""F01 electrical handoff: hash-pinned coordination geometry, not wiring or construction approval."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from html import escape
import io
import itertools as it
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
IFC = "bim/d01/mep/176furnish-D01-MEP.ifc"
MEP = "bim/d01/mep/coordination-D01.json"
LAYOUT = "bim/d01/layout-D01.json"
CIRCUITS = "bim/e01/electrical-circuits.csv"
PATHS = "bim/e01/electrical-paths.csv"
GROUPS = "bim/e01/electrical-groups.csv"
PANELS = "bim/d01/qa/panel-holds.csv"
TERMINALS = "bim/d01/qa/terminal-holds.csv"
PINS = {
    IFC: "86d94a3130c0d08dc5106f37f11985327c868571daec8fd2d5c021de6b17fc66",
    MEP: "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520",
    LAYOUT: "138a20c3a98020c6750c9c7aa54c471f490d141953058d3d56e60425aebad7b1",
    CIRCUITS: "881fb8a622ebd0d36668618f41b9d6b04e666675eacfe806883c96adc0636613",
    PATHS: "2420a4b1b084bf706702bd19b8db83c524fae10fab73f642cc107a5f4a4c12c5",
    GROUPS: "f82a2073ea606a3b166c44b30308b7fe1349dbc455fd51a0dca5c88500a117c8",
    PANELS: "74036883ba5437767f5012f8a83812e4173f5369f019393cb50064b8f0e4cb06",
    TERMINALS: "d5f62bcdbf72dc4aa7a66bf8281780d37a6c0e7a2832a760b97df23b3d2b117a",
}
DIM = {"SW": (86, 34, 76), "OUT": (82, 30, 75)}
SCREEN_POINTS = ("P01-PT-01", "NET-PT-04", "NET-PT-10")


def need(ok, reason):
    if not ok:
        raise ValueError(f"F01 electrical: {reason}")


def read(repo):
    values = {}
    for path, expected in PINS.items():
        blob = (repo / path).read_bytes()
        need(sha256(blob).hexdigest() == expected, f"source changed: {path}")
        s = blob.decode("utf-8-sig")
        values[path] = (json.loads(s) if path.endswith(".json") else
                        list(csv.DictReader(io.StringIO(s))) if path.endswith(".csv") else s)
    return values


def csv_bytes(rows):
    buf = io.StringIO(newline="")
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def dims(a, b):
    return tuple(max(0, min(u, v) - max(l, r)) for (l, u), (r, v) in zip(a,b))


def has(a,b):
    return min(dims(a,b)) > 0


def xyzstr(vals):
    return " / ".join(format(x, "g") for x in vals)


def eb(node):
    return tuple((c - w/2, c + w/2) for c, w in zip(node["xyz"], DIM[node["kind"]]))


def fb(furn):
    x,y,w,h = furn["box"]
    return ((x,x+w),(y,y+h),(furn["z"],furn["z"] + furn["height"]))


def slide(box, axis, shift):
    return tuple((a + shift, b + shift) if i == axis else (a,b) for i,(a,b) in enumerate(box))


def linebox(s):
    a,b,d = s["a"],s["b"],s["d"]
    need(sum(x != y for x,y in zip(a,b)) == 1, s["id"])
    return tuple((min(x,y),max(x,y)) if x != y else (x-d/2,x+d/2) for x,y in zip(a,b))


class StepEvidence:
    """Small parser restricted to hash-pinned IFC occurrences and DB1 solid."""
    def __init__(self, text):
        self.entities = dict(re.findall(r"^(#\d+)=(.+);$", text, flags=re.M))
        tags = {}
        for ref, row in self.entities.items():
            m = re.match(r"IFC[A-Z]+\('([^']+)'.*,\s*'([^']+)',\s*\.[A-Z]+\.\)$", row)
            if m and len(m[1]) == 22:
                tags.setdefault(m[2], []).append((m[1], ref))
        self.tags = tags

    def tag(self, key):
        key = {"L01-LT-LR-01": "floor_lamp"}.get(key, key)
        need(len(self.tags.get(key,[])) == 1, f"IFC Tag missing or ambiguous: {key}")
        return self.tags[key][0]

    def arg(self, ref, typ):
        s = self.entities[ref]
        need(s.startswith(typ+"(") and s.endswith(")"), f"{ref} is not {typ}")
        return s[len(typ)+1:-1].split(",")

    def v(self, ref, typ):
        return tuple(map(float, ",".join(self.arg(ref,typ)).strip("()").split(",")))

    def axes(self, ref):
        p,z,x = self.arg(ref,"IFCAXIS2PLACEMENT3D")
        return self.v(p,"IFCCARTESIANPOINT"), self.v(z,"IFCDIRECTION"), self.v(x,"IFCDIRECTION")

    def board(self):
        guid, ref = self.tag("DB1")
        b = self.arg(ref,"IFCELECTRICDISTRIBUTIONBOARD")
        ref, local = self.arg(b[-4],"IFCLOCALPLACEMENT")
        start, z, x = self.axes(local)
        identity = ((0,0,0),(0,0,1),(1,0,0))
        need((z,x) == identity[1:], "DB1 has changed orientation")
        while ref != "$":
            ref, place = self.arg(ref,"IFCLOCALPLACEMENT")
            need(self.axes(place) == identity, "DB1 parent is not identity")
        rep = self.arg(b[-3],"IFCPRODUCTDEFINITIONSHAPE")
        shp = self.arg(rep[-1].strip("()"),"IFCSHAPEREPRESENTATION")
        need(len(rep)==3 and shp[1:3]==["'Body'","'SweptSolid'"] and len(shp)==4,
             "DB1 is not one body")
        profile, pos, axis, d = self.arg(shp[-1].strip("()"),"IFCEXTRUDEDAREASOLID")
        args = self.arg(profile,"IFCRECTANGLEPROFILEDEF")
        need(self.axes(pos) == identity and self.v(axis,"IFCDIRECTION") == z and args[:3] == [".AREA.","$","$"],
             "DB1 section origin")
        w,h = map(float,args[-2:])
        x,y,z = start
        return guid, ((x-w/2,x+w/2),(y-h/2,y+h/2),(z,z+float(d)))


def grid_options(n, size, gap, limits):
    out = []
    for rows in range(1,n+1):
        cols = (n + rows - 1)//rows
        w, d = (v*size + (v-1)*gap for v in (cols,rows))
        if w <= limits[0] and d <= limits[1]:
            assert w >= size and d >= size
            out.append((cols,rows,w,d,cols*rows-n))
    return out


def db_outputs(dataset, step, segments):
    mep = dataset[MEP]
    nodes = mep["nodes"]
    first = {}
    for edge in mep["edges"]:
        if nodes[edge["a"]]["kind"] != "BOARDPORT":
            continue
        last = edge["a"]
        need(last not in first and last == edge["sys"]+"-DB" and nodes[last]["host"]=="DB1",
             str(edge["id"]))
        row = segments[edge["id"]+".1"]
        need(row["ifc_guid"] == step.tag(row["id"])[0] and
             row["a"] == nodes[last]["xyz"] and row["a"][:2] == row["b"][:2] and row["d"] == 20,
             row["id"])
        first[last] = row
    guid, board = step.board()
    z = board[2][1]
    need(guid == "1$Kyeut45IAOmDqYkgr6w0" and board == ((-3310,-2910),(1255,1365),(1410,2020)) and len(first)==35,
         "DB1 reference changed")
    boxes = [linebox(s) for s in first.values()]
    need(all(b[2][0] < z < b[2][1] and all(l <= x <= y <= h for (l,h),(x,y) in zip(board[:2],b[:2]))
             for b in boxes), "all first tubes should cross box top within contour")
    count = Counter("交叠" if has(a[:2],b[:2]) else
                    "相切" if all(min(y,v)>=max(x,u) for (x,y),(u,v) in zip(a[:2],b[:2])) else "分离"
                    for a,b in it.combinations(boxes,2))
    need(count == {"交叠":130,"相切":30,"分离":435}, "DB1 top intersection")
    current = tuple(max(b[i][1] for b in boxes)-min(b[i][0] for b in boxes) for i in range(2))
    width,depth = (h-l for l,h in board[:2])
    options = [["理论筛选框","方截面_mm","纯几何间内距_mm","列","行","总宽_mm","总深_mm","余格","宽余_mm","深余_mm"]]
    for label, limits in [("当前束投影（并非可用净空）",current),("DB1 概念外廓（非箱内净尺寸）",(width,depth))]:
        for gap in (0,5,10):
            bs = grid_options(35,20,gap,limits)
            if bs:
                for cols,rows,w,d,spare in bs:
                    options.append([label,20,gap,cols,rows,w,d,spare,limits[0]-w,limits[1]-d])
            else:
                options.append([label,20,gap,"无可容纳 35 根的矩形网格","","","","","",""])
    need(current == (156,20) and not grid_options(35,20,0,current), "DB original occupied rectangle")
    need(grid_options(35,20,10,(400,110)) == [(12,3,350,80,1),(9,4,260,110,1)],
         "DB section examples")
    return first, board, options


def collect_paths(dataset, first, segments, step):
    rows = {r["功能末端"]:r for r in dataset[PATHS]}
    mep = dataset[MEP]
    nodes = mep["nodes"]
    downstream = {e["b"]:e for e in mep["edges"] if e["id"]+".1" in segments}
    need(len(rows)==156 and len(downstream)==1126,"path cardinality")
    for tag,row in rows.items():
        n = nodes[tag]
        need(n["sys"] == row["系统"] and n["kind"] == row["类型"] and
             n["xyz"] == [float(row[x+"_mm"]) for x in "XYZ"], tag)
        leaf = tag
        route = []
        while leaf in downstream:
            edge = downstream[leaf]
            need(edge["sys"]==n["sys"] and len(route)<len(downstream), tag)
            route.append(edge["id"]+".1")
            leaf = edge["a"]
        need(leaf==row["根"] and route[::-1]==row["根至末端直达物理段序列"].split(), tag)
        need(sum(segments[r]["length"] for r in route) == int(row["根端直达_mm"]),tag)
    out = [["编号","回路","用途","箱出线标识","首段","首段GUID","首段XY_mm","最远末端","最远直达_mm",
            "功能末端ID_按图核对","模型输入功率_W_仅P07P08","状态","实际设备型号／铭牌证据","原箱位或核准新箱位",
            "审定单线图版本","现场线缆路径证据","验收报告","签认人及日期"]]
    for row in dataset[CIRCUITS]:
        if row["系统"] not in mep["circuits"]:
            continue
        sys,root = row["系统"],row["根标识"]
        s = first[root]
        nearest_largest = max(int(r["根端直达_mm"]) for r in rows.values() if r["系统"]==sys)
        need(int(row["直达最远_mm"]) == nearest_largest and row["首段"]==s["id"], sys)
        affected = sorted(k for k,v in rows.items() if v["系统"]==sys)
        need(len(affected)==sum(int(row[k]) for k in ("OUT","LIGHT","SW","末端J")) and
             len(set(step.tag(k)[0] for k in affected))==len(affected), sys)
        out.append(["F01-EC-"+sys,sys,row["用途"],root,s["id"],s["ifc_guid"],xyzstr(s["a"][:2]),
                    row["最远功能末端"],nearest_largest," ".join(affected),
                    row["模型输入功率_W_空白未定"],"HOLD","","","","","",""])
    need(len(out)==36,"all 35 circuits")
    return rows,out


def screen_trials(nodes, plan):
    boxes = {k:eb(nodes[k]) for k in SCREEN_POINTS}
    screens = dict(screen=fb(plan["furniture"]["screen"]), screen_down=fb(plan["use_zones"]["screen_down"]))
    rest = {k:fb(v) for k,v in plan["furniture"].items() if
            k != "screen" and k != "table6" and not k.startswith("chair6_")}
    yzc = {tuple(sorted((a,b))) for a,b in it.combinations(boxes,2) if has(boxes[a][1:],boxes[b][1:])}
    need(len(yzc)==2, "screen endpoint interaction graph")
    result = []
    for direction in ("东","西"):
        s = 1 if direction=="东" else -1
        near = (max(b[0][1] for b in screens.values()) + 42 if s==1 else
                min(b[0][0] for b in screens.values()) - 42)
        # Projection to nearest support lane gives a lower bound; same-side integer
        # centers must differ by >=83 mm for each Y/Z interaction edge. Enumerate
        # the nearest and next lane to certify the exact minimax/L1 solution.
        candidates = []
        for bits in it.product((0,1),repeat=3):
            x = {k:near+s*p*83 for k,p in zip(SCREEN_POINTS,bits)}
            if any(abs(x[a]-x[b])<83 for a,b in yzc):
                continue
            offsets = {k:x[k]-nodes[k]["xyz"][0] for k in SCREEN_POINTS}
            cost = (max(map(abs,offsets.values())),sum(map(abs,offsets.values())))
            # Any point in a third lane travels farther than this minimax candidate.
            candidates.append((cost, tuple(x.values()),offsets))
        best = min(candidates)
        need(all(abs(near+s*166-nodes[k]["xyz"][0])>best[0][0] for k in SCREEN_POINTS),
             "screen minimax needs more than two projection lanes")
        moved = {k:slide(boxes[k],0,best[2][k]) for k in SCREEN_POINTS}
        need(not any(has(a,b) for a,b in it.combinations(moved.values(),2)), "screen endpoint clearance")
        need(not any(has(a,b) for a in moved.values() for b in screens.values()), "screen clearance")
        clashes = [(k,o) for k,b in moved.items() for o,e in rest.items() if has(b,e)]
        needed = []
        for k,x in zip(SCREEN_POINTS,best[1]):
            _,y,z = nodes[k]["xyz"]
            nearest = min((math.hypot(max(a-x,x-a-w,0),max(b-y,y-b-h,0)),tag)
                          for tag,(a,b,w,h) in plan["walls"].items())
            needed.append((k,(x,y,z),best[2][k],nearest,
                           sorted(o for q,o in clashes if q==k)))
        result.append((direction,*best[0],needed))
    need([(t[0], t[1], t[2]) for t in result]==[("东",155,369),("西",150,372)],
         "screen alternative costs")
    return result


def hardware(dataset, step, segments, rows):
    nodes, plan = dataset[MEP]["nodes"],dataset[LAYOUT]
    matrix = [["见证ID","检查类型","对象A","A_GUID","A节点XYZ_mm","A到达末段_Tag","对象B","B_GUID_如有",
               "B节点XYZ_mm_如有","B到达末段_Tag_如有","基线XYZ搭接_mm","现场处置"]]
    positions = [["见证ID","部位","模型变化_限局部","点或部位","参考XYZ_mm","相对变化_mm",
                  "剩余同轴长度_mm_如有","在四座固定家具外包络的剩余交叠","最近概念墙及投影间距_mm_如有",
                  "状态"]]

    def row(tag):
        return (step.tag(tag)[0],xyzstr(nodes[tag]["xyz"]),rows[tag]["根至末端直达物理段序列"].split()[-1])

    for i,r in enumerate(dataset[PANELS],1):
        a,b = r["照明入口"],r["另一面板"]
        chk = xyzstr(dims(eb(nodes[a]),eb(nodes[b])))
        ida,idb = row(a),row(b)
        need(chk==r["交叠XYZ_mm"] and ida[2]==r["照明立段"] and idb[2]==r["对应立段"],a)
        aa,bb = (linebox(segments[key]) for key in (ida[2],idb[2]))
        pre = dims(aa,bb)
        model_coax = int(pre[2]) if pre[0]==pre[1]==20 else 0
        need(model_coax==int(r["同轴重合长_mm"]),a)
        ident="F01-ES-%02d"%i
        matrix.append([ident,"面板/立段",a,*ida,b,*idb,chk,r["实测动作"]])
        x,y,z = nodes[b]["xyz"]
        firstz = nodes[a]["xyz"][2]
        dz = firstz+77-z
        dx = nodes[a]["xyz"][0] + 87 - x
        vertical = dims(aa,(bb[0],bb[1],(bb[2][0]+dz,bb[2][1])))
        horizontal = dims(aa,slide(bb,0,dx))
        need(not has(eb(nodes[a]),slide(eb(nodes[b]),2,dz)) and
             not has(eb(nodes[a]),slide(eb(nodes[b]),0,dx)) and min(horizontal)==0, a)
        need(vertical[2]==1188 if model_coax else min(vertical)==0, a)
        positions.append([ident,r["受控区"],"只增高另一面板及其立段下端（反例，不是推荐）",b,
                          xyzstr((x,y,z+dz)),dz,1188 if model_coax else 0,"未核家具","",
                          "HOLD：仅面板让开，不能认定立段解决"])
        positions.append([ident,r["受控区"],"只横移另一面板与立段（条件排布）",b,
                          xyzstr((x+dx,y,z)),dx,0,"未核家具","",
                          "HOLD：未重接顶侧／检查真实固定载体"])
    for i,r in enumerate(dataset[TERMINALS],1):
        a,b = r["末端"],r["对象"]
        box = (fb(plan["use_zones"][b]) if r["类别"]=="末端／动态区" else
               eb(nodes[b]) if r["类别"]=="末端／末端" else fb(plan["furniture"][b]))
        chk = xyzstr(dims(eb(nodes[a]),box))
        need(chk==r["交叠XYZ_mm"],(a,b,chk))
        matrix.append(["F01-ET-%02d"%i,r["类别"],a,*row(a),b,
                       *(row(b) if b in rows else ("","","")),chk,r["处理"]])
    for direction, worst, total, points in screen_trials(nodes,plan):
        for tag,new,delta,nearest,hits in points:
            positions.append(["F01-EA-"+("E" if direction=="东" else "W"),"幕布",
                              f"同{direction}侧分两列；最小最大位移{worst}；总位移{total}",tag,
                              xyzstr(new),delta,""," ".join(hits),
                              f"{nearest[1]} / {nearest[0]:.1f}",
                              "HOLD：仅测试面盒/幕布，未证有固定载体、不改末端"])
    need(len(matrix)==30 and len(positions)==27,"interface counts")
    return matrix,positions


def scene_outputs(dataset, rows):
    groups = dataset[GROUPS]
    all_points = {n for group in groups for n in group["光点"].split()}
    need(len(groups)==32 and len(all_points)==67,"group setup")
    out = [["编号","馈线","入口","控制组","本组预留盒","独立点亮应响应的参考点","其余应保持关闭的参考点数",
            "辨识试验_非日常场景","L06场景已为零","L06处于模型上限","需加验的相邻组／独立项","状态",
            "实物驱动及地址","实际可控灯ID→参考点对应表","实测事件／数值与单位","证据号","签认及日期"]]
    pairs = {"CT":"CC","BN1":"BA","BS":"BN2","AR1":"AW","BM2":"BP","LR":"P01-PT-04"}
    for g in groups:
        ids = g["光点"].split()
        for target in ids:
            need((g["馈线"]+"-LT-"+target) in rows,target)
        out.append(["F01-EL-"+g["控制组"],g["馈线"],g["照明入口"],g["控制组"],g["本组预留盒"],
                    " ".join(ids), len(all_points)-len(ids),
                    "以审定映射为准；测试前其余组关闭，逐组开／调／关并回查；安全照明另行保障",
                    "是" if float(g["L06场景合计_lm"]) == 0 else "否",
                    "是" if g["L06场景合计_lm"] == g["L06出光上限合计_lm"] else "否",
                    pairs.get(g["控制组"],""),"HOLD","","","","",""])
    need(sum(r[8]=="是" for r in out[1:])==8 and sum(r[9]=="是" for r in out[1:])==5,
         "L06 conditions")
    return out


def sheet(first, board):
    buf = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 730" width="980" height="730" role="img">',
           '<title>176furnish F01 配电箱顶部出线协同剖面</title>',
           '<desc>DB1 模型箱体，不是实际孔位。原35路重叠，多列仅展示理论外廓内占位。</desc>',
           '<rect width="980" height="730" fill="#f4f7fa"/>',
           '<g font-family="Noto Sans CJK SC, sans-serif" fill="#123042">']
    def t(x,y,txt,size=15,weight="400", color="#123042"):
        buf.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(txt)}</text>')

    def rect(x,y,w,d,fill,stroke):
        buf.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{d:g}" fill="{fill}" stroke="{stroke}"/>')

    t(42,47,"176furnish  /  F01 电气协同",26,"700")
    t(43,77,"DB1 顶部 XY 截面 · 模型见证 Z = 2020 mm · 仅用于会审",16)
    t(43,119,"A 现状见证：130 对正交叠，另 30 对相切",20,"700")
    x0,y0,scale=44,145,1.84
    w=board[0][1]-board[0][0]
    d=board[1][1]-board[1][0]
    rect(x0,y0,w*scale,d*scale,"#ffffff","#476c83")
    for i,s in enumerate(sorted(first.values(),key=lambda v:v["a"][0])):
        b=linebox(s)
        color="#e95756" if i%2 else "#fc9b84"
        rect(x0+(b[0][0]-board[0][0])*scale,y0+(board[1][1]-b[1][1])*scale,
             s["d"]*scale,s["d"]*scale,color,"#ab3734")
    t(x0+15,y0+32,"DB1 概念外框：400 × 110 mm；不是箱内净空",15,"600")
    t(x0+114,y0+152,"原首段沿 X 每 4 mm 排布，35 根共占 156 × 20 mm 投影。",15)
    t(x0+114,y0+181,"P01-S0817.1 与 P02-S0853.1 垂直重合截面为 16 × 20 mm。",15)
    t(806,186,"X → 东",14,"600")
    t(806,213,"Y ↑ 北",14,"600")
    t(806,250,"同一比例",14)
    t(43,438,"B 几何反例：12 列 × 3 行可以装进外框，不代表可接线",20,"700")
    x0,y0,scale=44,465,1.84
    rect(x0,y0,w*scale,d*scale,"#ffffff","#476c83")
    for i in range(36):
        col,row=i%12,i//12
        rect(x0+(25+col*30)*scale,y0+(15+row*30)*scale,20*scale,20*scale,
             "#e4eaf0" if i==35 else "#5d9ec3","#2c6784")
    t(806,522,"350 × 80 mm",19,"700")
    t(806,551,"间距算例 10 mm",15)
    t(806,576,"非规定净距",15)
    t(43,704,"不含箱内部件、引管方向、端子接线空间、散热、弯曲或后续路径；不得据此开孔。",15,"600","#a13830")
    buf.append('</g></svg>')
    return ("\n".join(buf)+"\n").encode()


def outputs(inputs):
    step = StepEvidence(inputs[IFC])
    mep = inputs[MEP]
    seg = {s["id"]:s for s in mep["segments"] if mep["systems"][s["sys"]]["shape"]=="CONDUIT"}
    first,board,packing = db_outputs(inputs,step,seg)
    rows,circuits = collect_paths(inputs,first,seg,step)
    witnesses,alternatives = hardware(inputs,step,seg,rows)
    return {name:csv_bytes(records) for name,records in {
        "db-section.csv":packing,"circuit-field.csv":circuits,"interface-witnesses.csv":witnesses,
        "interface-trials.csv":alternatives,"lighting-field.csv":scene_outputs(inputs,rows)}.items()} | {
            "db-section.svg":sheet(first,board)}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--repo",type=Path,default=HERE.parents[2])
    parser.add_argument("--write",action="store_true",help="regenerate only this discipline's outputs")
    args=parser.parse_args()
    out=outputs(read(args.repo))
    for name,data in out.items():
        p=HERE/name
        if args.write:
            p.write_bytes(data)
        else:
            need(p.read_bytes()==data, name+" does not match replay")
    print("F01 electrical: source DB1, 35 circuit roots, 156 paths, 29 issue pairs, 26 local alternatives and 32 control groups verified; only coordination.")


if __name__=="__main__":
    main()
