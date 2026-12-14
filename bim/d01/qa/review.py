#!/usr/bin/env python3
"""Replay the B01/C02 control handoff. No model writes; no new wiring assumed."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import argparse
import csv
import io
import json
import math
import re

HERE = Path(__file__).resolve().parent
BASE = '43d05041bb114d46940afd5bd437956f020de4da9d7da26662963cc46629ba45'
IFC = '7aa6b6739eb2bad0dfe8c4bc9daabaa706cec61e2e0ca6c7d6cd3a1e7cbe574a'
CN = dict(Hall='玄关／过厅', Study='家庭厅', Bedroom_A='主卧', Bedroom_B='儿童房',
          Bedroom_D='客房', Bath_A='主卫', Bath_Public='客卫', Kitchen='厨房',
          C_Prep_Dining='餐区／西厨', Living='客厅', Balcony_A='休闲阳台', Balcony_B='洗烘阳台')
LIVE = ('LIGHT', 'OUT', 'SW')
LV = 'L01-LV-CT'
LR = 'L01-LT-LR-01'
DIM = {'SW': (86, 34, 76), 'OUT': (82, 30, 75)}
MAP = {'入户收纳':'entry', '洗烘归柜':'laundry', '客房入口':'guest'}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def index(rows, key):
    rows = list(rows)
    result = {r[key]:r for r in rows}
    check(len(result) == len(rows), f'duplicate {key}')
    return result


def fmt(values):
    return ' / '.join(f'{x:g}' for x in values)


def table(header, rows):
    out = io.StringIO(newline='')
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(header.split())
    for row in rows:
        check(len(row) == len(header.split()), row)
        writer.writerow(row)
    return out.getvalue().encode('utf-8-sig')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def ifc_tag(k):
    return 'floor_lamp' if k == LR else k


def load(root):
    # Only this exact B01 snapshot admits the fast, single-line Tag lookup.
    b = root/'bim'
    i, c = b/'integrated', b/'bonsai-mep-c02'
    files = dict(base=root/'data/layout.json', integrated=i/'layout-integrated.json',
                 graph=c/'coordination.json', routes=i/'routes-B01.json',
                 screen=i/'route-mep-screen-B01.json', old=b/'bimcraft-b01/layout-B01.json',
                 lights=b/'revit-r105/lighting/L06.csv', copy=c/'source/L06.csv',
                 ifc=b/'bimcraft-b01/176furnish-B01-coordination.ifc')
    for no in ('01','02','03','04','10'):
        files[no], = c.glob(no+'-*.csv')
    hashes = {v.relative_to(root).as_posix():digest(v) for v in files.values()}
    check(digest(files['base']) == BASE and digest(files['ifc']) == IFC, 'not the frozen B01/R10.5 inputs')
    check(digest(files['lights']) == digest(files['copy']), 'L06 source mismatch')
    data = {'sha256':hashes, 'ifc':files['ifc']}
    for k,p in files.items():
        if p.suffix == '.csv':
            with p.open(encoding='utf-8-sig', newline='') as f:
                data[k] = list(csv.DictReader(f))
        elif p.suffix == '.json':
            data[k] = json.loads(p.read_text(encoding='utf-8'))
    step = files['ifc'].read_text(encoding='utf-8')
    tags = re.findall(r"^#\d+=IFC(?:SWITCHINGDEVICE|OUTLET|LIGHTFIXTURE|JUNCTIONBOX)\('([^']+)'.*?,#\d+,#\d+,'([^']+)',\.\w+\.\);$", step, re.M)
    data['guid'] = {tag:guid for guid,tag in tags}
    check(len(tags) == len(data['guid']) == len(set(g for g,t in tags)), 'Tag/GUID cardinality')
    return data


def release(d):
    layout, old, base = (d[k] for k in ('integrated','old','base'))
    meta = layout['coordination_release']
    check(set(layout['rooms']) == set(CN), 'room taxonomy')
    for key in ('rooms','walls','openings','doors','service_points'):
        check(layout[key] == old[key] == base[key], key)
    check(layout['furniture'] == old['furniture'], 'B01 furniture')
    check(set(layout['workflow_routes']) == set(MAP) and 'route_candidates' not in layout, 'live workflow keys')
    for key in ('workflow_routes','route_candidates'):
        check(meta['reference_only_'+key] == old[key] == base[key], key)
    trace = {}
    for label,en in MAP.items():
        r, ar = layout['workflow_routes'][label], d['routes'][en]['4']
        pts = r['points']
        check(r['width_mm'] == 620 and pts == ar['waypoints_mm'] != old['workflow_routes'][label]['points'], label)
        check(ar == d['routes'][en]['6'] and not ar['hits'] and ar['outside_floor_mm2'] == 0, en)
        check(ar['min_to_obstacle_mm'] == r['building_furniture_min_gap_mm'], en)
        check(all((x == u) != (y == v) for (x,y),(u,v) in zip(pts,pts[1:])), 'route axes')
        check(sum(math.dist(a,b) for a,b in zip(pts,pts[1:])) == ar['length_mm'], label)
        ids = [hit[0].split()[0] for hit in d['screen'][en]['C02_added_AABB_hits_in_0_to_2000_mm']]
        check(len(ids) == r['C02_0_to_2000_mm_AABB_flags'], label)
        trace[en] = {'length_mm':ar['length_mm'], 'B01_C02_flags':ids}
    return trace


def coverage(d):
    graph = d['graph']
    n = graph['nodes']
    points = index(d['01'], '点号')
    circuits = index(d['03'], '回路')
    rooms = index(d['10'], '区域')
    check(circuits.keys() == graph['circuits'].keys() and len(circuits) == 35, 'circuit keys')
    check(set(rooms) == set(CN.values()), 'room schedule')
    primary = {k:v for k,v in n.items() if v['kind'] not in ('J','BEND','BOARDPORT')}
    physical = {}
    for k,v in primary.items():
        x,y,z = v['xyz']
        matches = [rm for rm,bxs in d['integrated']['rooms'].items()
                   if any(a<=x<=a+w and b<=y<=b+h for a,b,w,h in bxs)]
        check(len(matches) == 1, (k,matches))
        physical[k] = matches[0]
    crossing = {k:[v['room'],physical[k]] for k,v in primary.items() if physical[k] != v['room']}
    check(crossing == {'CD-1-OUT':['Living','Balcony_A'], 'L05-SW-Balcony_A':['Balcony_A','Living']}, crossing)
    q = {k:v for k,v in n.items() if v['kind'] not in ('J','BEND')}
    q.update({k:{'sys':'SITE','xyz':xyz,'room':rm,'name':name} for k,rm,xyz,name in graph['special']})
    check(q.keys() == points.keys(), 'C02 01 point identities')
    for k,v in q.items():
        p = points[k]
        check(list(map(float, [p[a+'_mm'] for a in 'XYZ'])) == v['xyz'], 'C02 point XYZ '+k)
        check((p['系统'],p['房间'],p['用途'],p['照明控制组']) ==
              (v['sys'],CN[v['room']],v['name'],v.get('lighting_group','')), 'point metadata '+k)
    for cid,row in circuits.items():
        endpoints = [k for k,v in n.items() if v['sys'] == cid and v['kind'] in LIVE]
        check(Counter(row['末端点号'].split('；')) == Counter(endpoints), 'terminal list '+cid)
        check(set(row['终端房间'].split('；')) == {CN[n[k]['room']] for k in endpoints}, 'terminal rooms '+cid)
    records = []
    for rm,label in CN.items():
        keys = {k for k,v in primary.items() if v['room'] == rm}
        systems = {v['sys'] for v in n.values() if v['room']==rm}
        check(Counter(rooms[label]['点号（不含转角）'].split('；')) == Counter(keys), label)
        check(set(rooms[label]['服务系统'].split('、')) == systems, 'service systems '+rm)
        here = {k for k in physical if physical[k] == rm}
        lights = [k for k in keys if n[k]['kind'] == 'LIGHT']
        check(lights and all(physical[k] == rm for k in lights), label)
        groups = {n[k]['lighting_group'] for k in lights}
        feed, = {n[k]['sys'] for k in lights}
        sw = feed+'-SW-'+rm
        records.append([label, 'Hall_1；Hall_2' if rm == 'Hall' else rm,
                        len(keys),len(here),'；'.join(sorted(keys-here)), '；'.join(sorted(here-keys)),
                        '；'.join(sorted(systems-{n[k]['sys'] for k in keys})),
                        sum(n[k]['kind']=='BOUND' for k in keys), len(lights), len(groups),
                        '；'.join(sorted(groups)),feed,sw,CN[physical[sw]]])
    return physical, crossing, table('功能区 IFC空间 清单点数 XY落区点数 归此区但点在外 点在此但归外区 仅有内部节点等的系统 待核界面数 光点数 控制组数 组号 馈线 控制入口 入口XY落区', records)


def networks(d):
    n, graph = d['graph']['nodes'], d['graph']
    normalized = set(graph['circuits']) | {'NET','CTL','EQ'}
    segs = index(d['02'], '分段ID')
    physical = [e for e in graph['edges'] if e['sys'] in normalized]
    parents = index(physical, 'b')
    logical = index((e for e in graph['logical_edges'] if e['sys'] in normalized), 'b')
    for e in physical:
        a,b = e['a'],e['b']
        check(e['sys'] == n[a]['sys'] == n[b]['sys'], e['id'])
        check(e['pts'] == [n[a]['xyz'], n[b]['xyz']], e['id'])
        s = segs[e['id']+'.1']
        check(e['sys'] == s['系统'] and e['id'] == s['路线ID'], e['id'])
        check([float(s[u+i]) for u in '起终' for i in 'XYZ'] == sum(e['pts'],[]), e['id'])
    traces = {}
    for k,v in n.items():
        if v['sys'] not in normalized:
            continue
        path = [k]
        while path[-1] in parents:
            a = parents[path[-1]]['a']
            check(a not in path, 'carrier cycle '+a)
            path.append(a)
        end = '-DB' if v['sys'] in graph['circuits'] else '-ROOT'
        check(path[-1] == v['sys']+end, 'disconnected '+k)
        traces[k] = path
    return parents, logical, traces


def lighting(d, physical, parent, logical, traces):
    n, guid = d['graph']['nodes'], d['guid']
    source = index(d['lights'], '灯位编号')
    groups = index(d['04'], '控制组（不是强电回路）')
    check(len(groups) == 33 and len(source) == 67, 'groups and lights')
    mapped, missing, via, records = [], [], [], []
    for group,r in groups.items():
        feed,sw = r['馈线'],r['实体控制入口']
        room = sw.split('-SW-')[1]
        check(n[sw]['kind'] == 'SW' and n[sw]['sys'] == feed and sw == feed+'-SW-'+room, sw)
        check(r['房间'] == CN[room], group)
        for light in r['灯参考点ID'].split('；'):
            if light == LV:
                check('独立预留' in group and sw == 'L01-SW-Living' and n[LV]['kind']=='J', group)
                records.append(['仅控制预留',CN[room],'','LV',feed,sw,CN[physical[sw]],LV,fmt(n[LV]['xyz']),
                                '', '',LV,guid[LV],'不发光','','','不计入光点、32组或新增回路'])
                continue
            p = source[light]
            point = feed+'-LT-'+light
            driver = feed+'-LG-'+group+'-'+room
            target, box = n[point], n[driver]
            check([float(p[x]) for x in ('X_mm','Y_mm','原参考层高坐标Z_mm')] == target['xyz'], 'L06 XYZ '+light)
            check(group == p['原回路'] == target['lighting_group'], 'L06 group '+light)
            check(room == p['原房间'] == target['room'] == box['room'], 'L06 room '+light)
            check(feed == target['sys'] == box['sys'] and box['kind']=='J', 'feeder '+light)
            check(logical[point]['a'] == driver and logical[point]['sys'] == feed, 'nominal driver '+point)
            mapped.append(point)
            a, b = traces[driver], traces[point]
            meet = next(k for k in a if k in b)
            rev, fwd = a[:a.index(meet)], b[:b.index(meet)][::-1]
            through = [k for k in (rev+[meet]+fwd)[1:-1] if '-LG-' in k]
            if rev:
                missing.append(light)
            if through:
                via.append(light)
            hops = ['逆:'+parent[k]['id']+'.1' for k in rev] + ['顺:'+parent[k]['id']+'.1' for k in fwd]
            action = ('核本组独立回程，不从树推断接线' if rev else
                      '复核过盒与检修分隔' if through else '')
            records.append(['光学参考',CN[room],light,group,feed,sw,CN[physical[sw]],driver,fmt(box['xyz']),
                            point,fmt(target['xyz']),ifc_tag(point),guid[ifc_tag(point)],'否' if rev else '是',
                            '；'.join(through),'；'.join(hops),action])
    check(Counter(mapped) == Counter(k for k,v in n.items() if v['kind']=='LIGHT'), 'optical bijection')
    check(set(missing) == {'CT-01','BN1-01','BS-01'} and len(records)==68, 'branch evidence')
    return missing,via,table('类型 服务区 L06光点 组号 馈线 控制入口 入口XY落区 预留盒 盒XYZ_mm C02光点 光点XYZ_mm IFC_Tag IFC_GUID 箱至光点树经本组盒 盒至光点经其他组盒 盒至光点载体段_顺逆指模型边向 复核',records)

# Coordination priorities, not field instructions or statutory clearance limits.
PANEL = {
    'Hall': ('A','入口在门洞投影一侧且占携篮区；先核固定门垛或柜侧净面，避开对讲与换鞋动作。'),
    'Living': ('A','客厅点位悬空，先确认可用柱、柜侧或固定墙面；避开通道。'),
    'C_Prep_Dining': ('A','原餐区门已拆，不可假定有门垛。先找固定载体，复核四／六座拉椅和餐桌照明。'),
    'Kitchen': ('B','原厨房门已拆；核实保留墙垛、烹饪操作面与水汽位置。'),
    'Bedroom_A': ('B','主卧门把手碰墙是既有条件项；先演练全开、手部空间及夜间触达。'),
    'Bedroom_B': ('B','核儿童可达性、门套、家具和防误触，不以占位中心作为安装高度。'),
    'Study': ('A','两点都进入鞋柜外包络，复核柜侧板、双扇门全开和门边操作净宽。'),
    'Bedroom_D': ('B','客房入口携篮近控制面板；核门套与箱盖突出、五金全开及手部净空。'),
    'Bath_A': ('A','主卫外侧短墙：核主卧一侧可用面宽、湿区关系和排风延时独立控制。'),
    'Bath_Public': ('A','客卫外侧：先核过厅侧上吊移门停靠、锁具、排风延时和湿区关系。'),
}


def envelope(v):
    return tuple((x-w/2,x+w/2) for x,w in zip(v['xyz'], DIM[v['kind']]))


def overlap(a,b):
    return tuple(min(hi,h)-max(lo,l) for (lo,hi),(l,h) in zip(a,b))


def nearest_wall(x,y,walls):
    def gap(box):
        a,b,w,h = box
        return math.hypot(max(a-x,0,x-a-w), max(b-y,0,y-b-h))
    distance, wall = min((gap(b),k) for k,b in walls.items())
    return wall,round(distance,1)


def conflicts(d, parent):
    n, layout = d['graph']['nodes'], d['integrated']
    tags = sorted(k for k,v in n.items() if v['kind'] in DIM)
    check(Counter(n[k]['kind'] for k in tags) == {'SW':22,'OUT':64}, 'switch/outlet counts')
    panels, others = [], []
    for a,b in combinations(tags,2):
        dims = overlap(envelope(n[a]),envelope(n[b]))
        if min(dims) <= 0:
            continue
        if n[a]['kind'] != 'SW' or n[b]['kind'] != 'SW':
            others.append(['A','末端／末端',a,b,fmt(dims),'幕布处强电、数据和信号管接口分开核样，另验盒深、插头和收卷。'])
            continue
        check(b.startswith('L') and a.startswith(('CTL-','F0')), (a,b))
        room = b.split('-SW-')[1]
        priority,action = PANEL[room]
        left,right = parent[a],parent[b]
        low,high = [],[]
        for edge in (left,right):
            start,end = edge['pts']
            check(start[:2]==end[:2] and start[2]>end[2] and edge['size']==20, edge['id'])
            low.append(end[2])
            high.append(start[2])
        coax = n[a]['xyz'][:2] == n[b]['xyz'][:2]
        common = min(high)-max(low) if coax else 0
        wall,gap = nearest_wall(*n[b]['xyz'][:2],layout['walls'])
        resolution = ('先核弱电控制与照明系统及其分隔。未确认兼容组合面板前按分盒复排，立管也须分开复核。'
                      if coax else '排风与照明独立；核组合面板的分隔与检修，或分盒复排。')
        panels.append([priority,CN[room],b,a,fmt(n[b]['xyz']),fmt(n[a]['xyz']),fmt(dims),
                       right['id']+'.1',left['id']+'.1',common,wall,gap,action,resolution])
    check(len(panels)==10 and Counter(r[9] for r in panels)=={1245:8,0:2}, 'faceplate/vertical pairs')
    check(len(others)==2, 'mixed endpoint pairs')
    furniture = {k:v for k,v in layout['furniture'].items() if k != 'table6' and not k.startswith('chair6_')}
    furniture['screen_down'] = layout['use_zones']['screen_down']
    for k in tags:
        for key,v in furniture.items():
            x,y,w,h = v['box']
            z = v['z']
            dims = overlap(envelope(n[k]),((x,x+w),(y,y+h),(z,z+v['height'])))
            if min(dims) <= 0:
                continue
            priority, note = {
                'island': ('A','冻结岛柜内备用点及贯台立管。另核餐边 P21-PT-01，不做地插或台面穿孔推定。'),
                'shoe': ('A','与面板重叠并存，先核鞋柜侧板、柜门、家庭厅双扇门。'),
                'screen': ('A','复核收卷外壳、插头和可拆检修位置。'),
                'screen_down': ('A','幕布下降态扫掠包络，非固定实体；先核线缆与帘面运动。'),
                'tower': ('A','位置靠叠机柜边；复核邻侧可拔插、柜板和检修空间。'),
                'coffee': ('A','相邻台柜内预留；复核插头、抽屉、台面下净空与可达检修。'),
                'fridge': ('A','插座横跨冰箱外包络；选定机型后核散热、开门与不抽机检修。'),
                'Bath_Public_wc': ('A','复核实物外形、湿区防护及检修；不以点位代替卫生间电气设计。'),
                'sofa': ('B','核沙发靠垫、插头及侧向可达性。'),
            }.get(key, ('B','柜内接口可能有意嵌合；核实际隔板、水电分层、抽屉或设备拉出与检修。'))
            typ = '末端／动态区' if key=='screen_down' else '末端／家具外包络'
            others.append([priority,typ,k,key,fmt(dims),note])
    check(any(r[2:4]==['P01-PT-06','island'] for r in others), 'island conflict')
    edge = parent['P01-PT-06']
    base, end = edge['pts']
    top = furniture['island']['z'] + furniture['island']['height']
    check(edge['id']=='P01-S0833' and base[:2]==end[:2] and base[2]>top>end[2], 'island drop')
    return (table('优先 受控区 照明入口 另一面板 照明XYZ_mm 另一XYZ_mm 交叠XYZ_mm 照明立段 对应立段 同轴重合长_mm 照明中心最近墙 照明中心到墙投影_mm 实测动作 方案选择', sorted(panels)),
            table('优先 类别 末端 对象 交叠XYZ_mm 处理', sorted(others)),
            dict(Counter(r[1] for r in others)),
            dict(segment=edge['id']+'.1', start_mm=base, end_mm=end, top_mm=top))


def services(d):
    # Semantic review, not a coordinate transform or electrical design.
    mapping = {
        'S01': ('P07-PT-01 P08-PT-01','蒸烤和微波分开复核；两个邻侧点都不能用原单点替代。'),
        'S02': ('P06-PT-01','复核实机右侧插头、柜板及冰箱移动。'),
        'S03': ('P09-PT-01 P09-PT-02','第二点是备用，不是已增加设备。'),
        'W01': ('CW-W-RB-R CW-W-RB SW-W-RB-EQ SW-W-RB-OUT P16-PT-01','泵排两点系统是 PW，不按 SW 前缀并入重力排水；未确认前用水箱。'),
        'W02': ('V-ISL P01-PT-06 P21-PT-01','干岛；旧槽几何不等于接驳。冻结穿台备用支线，另核餐边点，不能直接替换。'),
        'W03': ('CW-A-BAS HW-A-BAS SW-A-BAS','盆中心不是冷热出水及排水管位。'),
        'W04': ('CW-A-WC SW-A-WC SW-A-SOIL P10-PT-02','坐便器中心与排污占位同 XY 仍非实测坑距或立管。'),
        'X01': ('V-OLD','仅现场查旧淋浴管口，不能认定已有管件。'),
        'L01': ('L03-LT-AW-01','仅关联主卧 AW 光学参考；不是 L01 馈线或 IFC 楼层 L01，柜内驱动另核。'),
        'K01': ('CW-K-SK HW-K-SK SW-K-SK CW-K-RO SW-K-RO P14-PT-01','主水槽和净水条件分列，核滤芯、阀及存水弯检修。'),
        'K02': ('CW-K-DW SW-K-DW P05-PT-01','隔邻柜内检修与防回流待核。'),
        'LA01': ('CW-W-WM SW-W-WM P12-PT-01 P13-PT-01','洗烘设备分列，非休闲阳台光点 LA-01；不推定雨污相通。'),
        'L02': ('L01-LT-HS-01','仅关联鞋柜 HS 光学参考；不是 L02 馈线，不得固定在门板。'),
    }
    points = index(d['01'],'点号')
    src = index(d['integrated']['service_points'],'id')
    check(mapping.keys() == src.keys(), 'service namespace')
    result = []
    for k,(related,note) in mapping.items():
        p = src[k]
        refs = [f"{points[x]['系统']}:{x}" for x in related.split()]
        result.append(['R10.5:'+k,p['name'],fmt((p['x'],p['y'])),'；'.join(refs),note])
    return table('旧服务点 旧用途 旧XY_mm 关联C02系统与点号_非等位 复核', result)


def review(d):
    route = release(d)
    physical,crossing,matrix = coverage(d)
    parent,logical,traces = networks(d)
    missing,through,lights = lighting(d,physical,parent,logical,traces)
    panels,ends,totals,island = conflicts(d,parent)
    result = {'scope':'B01 coordination IFC + C02 graph / integrated routes, not installation guidance',
              'sha256':d['sha256'], 'functional_rooms':len(CN), 'C02_schedule_10_points':len(physical),
              'C02_room_vs_xy':crossing, 'circuit_count':len(d['03']),
              'normalized_carrier_edges':len(parent), 'normalized_carrier_nodes':len(traces),
              'optical_points':len(d['lights']), 'groups_excluding_LV':len(d['04'])-1,
              'DB_to_point_skips_own_box':sorted(missing), 'box_to_point_visits_other_box':sorted(through),
              'control_reserve':LV, 'panel_overlap_pairs':10, 'coaxial_drop_pairs':8,
              'other_overlap_pairs':totals, 'dry_island_hold':island, 'B01_integrated_only':route}
    return {'control-index.csv':lights, 'room-matrix.csv':matrix, 'panel-holds.csv':panels,
            'terminal-holds.csv':ends, 'legacy-services.csv':services(d),
            'review.json':(json.dumps(result, ensure_ascii=False, indent=2)+'\n').encode('utf-8')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path.cwd(),help='176furnish repository root')
    parser.add_argument('--ifc', action='store_true', help='inspect actual B01 geometry and ports (IfcOpenShell)')
    parser.add_argument('--candidate-ifc',type=Path, help='also probe a derivative IFC for retained control paths')
    parser.add_argument('--write',action='store_true',help='regenerate review tables here; always runs --ifc')
    args = parser.parse_args()
    data = load(args.root)
    files = review(data)
    if args.ifc or args.write or args.candidate_ifc:
        from inspect_controls import probe
        probe(data,data['ifc'])
        if args.candidate_ifc:
            probe(data,args.candidate_ifc)
    for name, content in files.items():
        if args.write:
            (HERE/name).write_bytes(content)
        else:
            check((HERE/name).read_bytes()==content, 'stale '+name)
    print('B01/C02: 67 optical references + LV, 32 groups, 35 circuits; 10 panel pairs remain on hold.')


if __name__ == '__main__':
    main()
