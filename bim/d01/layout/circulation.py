"""Replay D01 travel and door witnesses, from a checkout. No hidden geometry cache."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from itertools import product
import json
import math
import sys

import ifcopenshell as ifc
import ifcopenshell.geom as geom
from shapely.geometry import box, Polygon, Point
from shapely.ops import unary_union

LAYOUT = 'bim/integrated/layout-integrated.json'
REFERENCE = 'bim/bimcraft-b01/176furnish-B01-coordination.ifc'
BASE = 'bim/bonsai-mep-c02/source/baseline.ifc'
PIN = {
    LAYOUT: '0b344c5c5907d8b307c92e3b46cbf289d60dd6dcb0210f8da53253241e5e3074',
    REFERENCE: '7aa6b6739eb2bad0dfe8c4bc9daabaa706cec61e2e0ca6c7d6cd3a1e7cbe574a',
    BASE: '0a43db5f4bbc0cc2a8d1c073ec1ad1913e61be889894834b8b8a7d18f0bd0e5f',
    'scripts/layout_comparison.py': '86196cd7c59e4a4891186b784a252a0b7250b51fdf6fc6a8e891c436ea52e0c6',
    'scripts/plan2d.py': 'ea8b9dd2c3b1e1488c8bec0a59ff8cf1425b0790d5d59f4bf5135d25948c6e95',
    'scripts/validate_2d.py': '2a3e0341fe681e35cb5e1ba695961342a2ed261c2c75e616cd3d94347c2b69fe',
}
GUEST = [[-2650,-3560],[-2650,-3544],[-365,-3544],[-365,-3585],[500,-3585],[500,-4200]]
DEEP = GUEST + [[600,-4200],[600,-5800],[2930,-5800],[2930,-4550]]
SLIM = [[4500,875],[-1510,875],[-1510,1860],[-1510,3800],[-100,3800],[-100,6554],
        [-225,6554],[-225,7300],[850,7300]]
PIPE = 'L03-S0507.1'
MARK = 'L03-LT-AN-01'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def rect(q):
    x,y,w,h = q
    return box(x,y,x+w,y+h)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read_screen(path, originals):
    """Match C02 additions by GUID; IFC geometry engine returns world metres."""
    model = ifc.open(str(path))
    opts = geom.settings()
    opts.set('use-world-coords', True)
    walk = geom.iterator(opts, model, 4)
    require(walk.initialize(), 'IFC tessellation failed')
    boxes, prisms = {}, {}
    while True:
        shape = walk.get()
        obj = model.by_id(shape.id)
        key = obj.Name.split()[0] if obj.Name else obj.GlobalId
        if shape.guid not in originals or key == 'A_door':
            xyz = [round(1000*x,6) for x in shape.geometry.verts]
            axes = [xyz[i::3] for i in range(3)]
            bounds = [min(v) for v in axes] + [max(v) for v in axes]
            if key in ('A_door', PIPE):
                # Stronger than an AABB test: a single extruded, 8-corner solid.
                solids = [item for rep in obj.Representation.Representations for item in rep.Items]
                corners = set(product(*[(v,w) for v,w in zip(bounds[:3],bounds[3:])]))
                require(len(solids)==1 and solids[0].is_a('IfcExtrudedAreaSolid')
                        and len(corners)==8 and set(zip(*axes))==corners, key+' must be a box')
                prisms[key] = {'guid':obj.GlobalId, 'bounds_xyzxyz_mm':bounds}
            if shape.guid not in originals and bounds[5] > 0 and bounds[2] < 2000:
                require(key not in boxes, 'Duplicate product code '+key)
                boxes[key] = bounds
        if not walk.next():
            break
    return boxes, prisms


def sweep(points, width=620, depth=None, turn=None):
    """Continuous translation; any pivot angle covered by the circumcircle's AABB."""
    depth = width if depth is None else depth
    pieces = []
    for i, ((x,y),(xx,yy)) in enumerate(zip(points,points[1:])):
        require(x==xx or y==yy, 'Orthogonal sweep required')
        if i == turn:
            radius = math.hypot(width,depth)/2
            pieces.append(box(x-radius,y-radius,x+radius,y+radius))
            width,depth = depth,width
        pieces.append(box(min(x,xx)-width/2, min(y,yy)-depth/2,
                          max(x,xx)+width/2, max(y,yy)+depth/2))
    return unary_union(pieces)


def gaps(shape, obs):
    distances = [(shape.distance(p),name) for name,p in obs.items()]
    minimum = min(distances)[0]
    overlaps = {}
    for distance, name in sorted(distances):
        if distance < 1e-6:
            area = shape.intersection(obs[name]).area
            if area > 1e-6:
                overlaps[name] = round(area,4)
    return {'gap_mm':round(minimum,4),
            'nearest':sorted(n for gap,n in distances if gap <= minimum+1e-6),
            'overlap_mm2':overlaps}


def door_screen(d, lc, boxes, prisms):
    # Physical leaf only. The 50 mm handle assumption is used in final open positions.
    require(prisms['A_door']['bounds_xyzxyz_mm']==[-375,6189.5,15,435,6224.5,2015],
            'Unexpected closed bedroom leaf')
    require(prisms[PIPE]['bounds_xyzxyz_mm']==[-30,6840,280,-10,6860,2673],
            'Unexpected lighting reservation')
    items = {n:box(x,y,X,Y) for n,(x,y,z,X,Y,Z) in boxes.items() if Z>15 and z<2015}
    sampled = {}
    for key,door in d['doors'].items():
        _,_,frames = lc.g.door_motion(door)
        polys = [Polygon(row) for row in frames]
        bounds = unary_union([p.envelope for p in polys]).envelope
        areas = {}
        for name,shape in sorted(items.items()):
            if not shape.intersects(bounds):
                continue
            samples = [(a,round(p.intersection(shape).area,5)) for a,p in enumerate(polys)]
            hits = [[a,v] for a,v in samples if v>0]
            if hits:
                areas[name]=hits
        if areas:
            sampled[key]=areas
    leaf = d['doors']['A_door_leaf']
    pivot, sign, faces = lc.g.door_motion(leaf)
    require(leaf.get('hinge')=='east' and pivot==(435,6189.5) and sign==-1, 'Changed hinge')
    require(Polygon(faces[0]).equals(rect(leaf['closed_box']))
            and Polygon(faces[90]).symmetric_difference(rect(leaf['open_box'])).area<1e-6,
            'Open endpoints do not agree')
    require([a for a,_ in sampled['A_door_leaf'][PIPE]]==list(range(52,57)), 'Lost collision')
    point = (-20,6850,1000)
    local = lc.g.rotate(point[:2],pivot,54)
    closed = rect(leaf['closed_box'])
    require(closed.contains(Point(local)) and 15<point[2]<2015
            and items[PIPE].contains(Point(point[:2])) and 280<point[2]<2673,
            'Interior witness failed')
    return {
        'screen_only':'9 leaves, 0..90 samples; slider uses index/90 of travel. Assumed slab Z 15..2015; open-state handles checked separately. Absence at samples is not continuous clearance.',
        'sample_count_per_leaf':91, 'leaves_checked':len(d['doors']),
        'hits_sample_index_and_area_mm2':sampled,
        'master_hold':{'status':'HOLD','solids':prisms,'east_hinge_xy_mm':list(pivot),
                       'rotation_degrees':-54,'world_witness_xyz_mm':list(point),
                       'closed_leaf_inverse_xy_mm':[round(v,6) for v in local],
                       'inside_leaf_edge_mm':round(closed.boundary.distance(Point(local)),6),
                       'overlap_z_mm':[280,2015],
                       'note':'AN-01 optical marker is not a second physical pipe. The conduit reservation itself intersects the door solid in the model.'}}


def calculate(repo, candidate):
    for name,pin in PIN.items():
        require(digest(repo/name)==pin, 'Source hash mismatch: '+name)
    sys.path.insert(0, str(repo/'scripts'))
    import layout_comparison as lc
    d = json.loads((repo/LAYOUT).read_text(encoding='utf-8'))
    routes = d['workflow_routes']
    old,entry,wash = [routes[k]['points'] for k in ('客房入口','入户收纳','洗烘归柜')]
    require(old[::len(old)-1]==[GUEST[0],GUEST[-1]] and
            [wash[0],wash[-1]]==[SLIM[0],SLIM[-1]], 'Changed endpoints')
    original = {e.GlobalId for e in ifc.open(str(repo/BASE)).by_type('IfcRoot')}
    boxes,prisms = read_screen(repo/REFERENCE, original)
    require(len(boxes)==393,'Unexpected B01 geometry count')
    if candidate:
        other,other_prisms = read_screen(candidate,original)
        require(other==boxes and other_prisms==prisms,
                'Candidate geometry changed: rerun full spatial coordination before reusing results')
    mep = {key:box(x,y,X,Y) for key,(x,y,z,X,Y,Z) in boxes.items()}
    floor = unary_union([rect(row) for room in d['rooms'].values() for row in room] +
                        [rect(v['box']) for v in d['openings'].values()
                         if v['kind'] not in ('window','bay_east','bay_south')])
    # Extend B01 screening upward to encompass furniture/accessory projections < 2 m.
    fixed = {s:{k:rect(v) for k,v in lc.obstacles(d,seats=s).items()} for s in (4,6)}
    for obs in fixed.values():
        for table in ('furniture','accessories','appliances'):
            for key,v in d[table].items():
                if v.get('z',0)<2000 and key!='robot_station' and (
                        table!='furniture' or v.get('z',0)>=600):
                    obs[key]=rect(v['box'])
        obs.update({key:rect(d['use_zones'][key]['box']) for key in
                    ('screen_down','lounge_legs','laundry_folded','shoe_seat_folded')})
    def evaluate(points, width=620, depth=None, turn=None, frame=0, screen=True):
        shape = sweep(points,width,depth,turn)
        arch = {}
        for s,base in fixed.items():
            obs=base.copy()
            if not screen:
                obs.pop('screen_down')
            if frame:
                obs['bedD'] = obs['bedD'].buffer(frame,join_style=2)
            arch[str(s)] = gaps(shape,obs)
        return {'points':points,'initial_xy_mm':[width,depth or width],
                'turn_at_index_90_degrees':turn,'bedD_overhang_each_side_mm':frame,
                'screen_down':screen,'length_mm':lc.length(points),
                'floor_excess_mm2':round(shape.difference(floor).area,4),
                'floor_boundary_gap_mm':round(shape.distance(floor.boundary),4),
                'architecture':arch,'MEP':gaps(shape,mep)}
    def verify(record,a,b):
        require(record['floor_excess_mm2']==0 and record['MEP']['gap_mm']==b and
                all(v['gap_mm']==a for v in record['architecture'].values()), str(record))
    b01 = evaluate(old)
    new = evaluate(GUEST)
    verify(b01,18,18)
    verify(new,34,43)
    require(new['length_mm']==3822,'Guest route length changed')
    wide = evaluate(GUEST,650,frame=50)
    verify(wide,19,28)
    deep = evaluate(DEEP,520,frame=50)
    verify(deep,28,29)
    raised = evaluate([[-2650,-3560],[-2650,-3535],[-365,-3535],[-365,-3585],
                       [500,-3585],[500,-4200]],680,frame=50,screen=False)
    verify(raised,13,13)
    large = evaluate(wash)
    compact = evaluate(SLIM,520,350,2)
    verify(large,20,0)
    verify(compact,20,20)
    station = rect(d['appliances']['robot_station']['box'])
    chair_data = {}
    for s in (4,6):
        names=[f'chair{s}_{i}' for i in range(s)]
        pulled={n:rect(lc.pull(d['furniture'][n]['box'],d['furniture'][n]['facing'])) for n in names}
        chair_data[str(s)]={}
        for label,shape in [('square620',sweep(wash)),('slim520x350',sweep(SLIM,520,350,2))]:
            obs=fixed[s].copy()
            full={k:obs[k].union(pulled[k]).envelope for k in names}
            rows=[]
            for bits in product((0,1),repeat=s):
                moved=[name for name,flag in zip(names,bits) if flag]
                conflicts=[n for n in names if shape.intersection(pulled[n] if n in moved else obs[n]).area>1e-6]
                rows.append((moved,conflicts))
            legacy=[{'pulled':m,'chair_hits':h} for m,h in rows if len(m) in (0,1,s)]
            hits=sum(not h for _,h in rows)
            chair_data[str(s)][label]={
                'B01_states':legacy,'B01_chair_clear_count':sum(not v['chair_hits'] for v in legacy),
                'binary_clear':hits,'binary_total':len(rows),
                'continuous_0_to_500_mm_chair_envelopes':gaps(shape,full),
                'candidate_robot_body_overlap_if_present_mm2':round(shape.intersection(station).area,4)}
            require(hits==(2**s if label.startswith('slim') else 2**(s//2)),'Chair state regression')
            if label.startswith('slim'):
                require(gaps(shape,full)['gap_mm']==50,'Chair travel changed')
    entry_record=evaluate(entry)
    verify(entry_record,51,0)
    require(len(entry_record['MEP']['overlap_mm2'])==7 and
            set(large['MEP']['overlap_mm2'])=={PIPE,MARK,'CW-0022.1'},'Unexpected MEP gates')
    return {
        'source_sha256':PIN,'candidate_ifc_sha256':digest(candidate) if candidate else None,
        'mep_0_2000_product_count':len(boxes),'mep_equal_to_B01_at_1e_6_mm':True if candidate else None,
        'adopted':{'客房入口':{**routes['客房入口'],'points':GUEST,
                           'building_furniture_min_gap_mm':34,'MEP_min_gap_mm':43,'length_mm':3822}},
        'guest':{'previous':b01,'adopted':new,'650_with_50_frame':wide,
                 '680_screen_raised_only':raised,'520_to_closed_wardrobe_with_50_frame':deep,
                 '620_same_deep_route_rejected':evaluate(DEEP,620,frame=50),
                 'west_pinch_mm':{'nominal':938-311,'with_50_frame':938-50-311}},
        'entry':entry_record,
        'laundry':{'release':'HOLD','square620':large,'slim520x350_conditional_object_only':compact,
                   'chairs':chair_data,
                   'rotation_clearance_square_side_mm':round(math.hypot(520,350),6),
                   'limiting_section_mm':{'CW_edge_minus_start_center':boxes['CW-0022.1'][0]-wash[0][0],
                                          'west_of_AN':boxes[PIPE][0]-fixed[4]['wall_A_west_0'].bounds[2],
                                          'east_of_AN_to_open_leaf':fixed[4]['A_door_leaf'].bounds[0]-boxes[PIPE][3]}},
        'doors':door_screen(d,lc,boxes,prisms)}


def main():
    parser=ArgumentParser()
    parser.add_argument('--root',type=Path,default=Path.cwd())
    parser.add_argument('--ifc',type=Path,help='D01 counterpart; optional B01-only replay if omitted')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=calculate(args.root.resolve(),args.ifc)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('D01 guest 3822 / 34 / 43 mm; laundry HOLD; candidate',result['candidate_ifc_sha256'])


if __name__=='__main__':
    main()
