#!/usr/bin/env python3
"""Recheck B01/C02 optical coordinates, air terminals, two datums and night flow.

Run from repository root: python3 -B path/to/comfort.py [--write].
Requires IfcOpenShell for IFC geometry. network.py uses just the standard library.
"""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
from ifcopenshell.util.element import get_psets
from ifcopenshell.util.unit import calculate_unit_scale
from ifcopenshell.util.placement import get_axis2placement, get_local_placement

from network import solve, RHO

HERE = Path(__file__).resolve().parent
PIN = {
    'data/layout.json': '43d05041bb114d46940afd5bd437956f020de4da9d7da26662963cc46629ba45',
    'data/schedules/ventilation.json': 'be1d8c5fc6904d5862d90baf0a01cd4bbeba9fcd95b5102cd64e72f9d6616961',
    'tables/逐室新风风量.csv': 'd9aacc2ccead91374b34d22e0d82b6fb61a3c221fb99b6bddc1c787942ee5352',
    'bim/integrated/layout-integrated.json': '0b344c5c5907d8b307c92e3b46cbf289d60dd6dcb0210f8da53253241e5e3074',
    'bim/revit-r105/lighting/L06.csv': 'cfe9c3d7e9b7dcec5ea05ee27c5d731b28e7fe97912815e4c45b2ee5f312991f',
    'bim/revit-r105/lighting/evidence.json': '2e6d1bb37b5efcd6d6ce4053767de84c577108162bc589f91924c7a710cb4e0c',
    'bim/bonsai-mep-c02/coordination.json': '42856b9347dc52a425ab663e1792833b61eae87f30bb1fd095382710fdc35cd3',
    'bim/bonsai-mep-c02/04-照明控制映射.csv': '8da2cbb1bd3550b987094f702450e1278c6c79db79c7f9e1521fb581ed1c01d6',
    'bim/bonsai-mep-c02/176furnish-R105-C01-MEP-C02.ifc': '8b1bd468cc5d48e7ae808d6c4a8d8ac744d866966c3fd33bf773f225c4e981c9',
    'bim/bimcraft-b01/176furnish-B01-coordination.ifc': '7aa6b6739eb2bad0dfe8c4bc9daabaa706cec61e2e0ca6c7d6cd3a1e7cbe574a',
    'bim/r105-deliverables/ventilation/geometry.json': '88404659fc48fba029cf13effdac78af71e7497ec4b8b4c5052fba08f5786dbc',
    'bim/r105-deliverables/ventilation/summary.csv': '57e6609e4d548b9941d292a13d23b1569cea6f7b058f83f291528584062f37dd',
    'bim/r105-deliverables/ventilation/flows.csv': '0fb1de283ba63591697c9dc335530ac3a311e84e2ec5c0a7be92c00ca921b7ae',
}
AIR_SYSTEMS = ('FA', 'EA', 'EXA', 'EXB', 'KE')
ROOM_TO_ZONE = {
    'Bedroom_A': 'A', 'Bedroom_B': 'B', 'Bedroom_D': 'D', 'Study': 'Family',
    'Living': 'Living', 'C_Prep_Dining': 'M', 'Kitchen': 'M',
    'Hall': 'Hall_W + M', 'Balcony_A': 'AS', 'Balcony_B': 'Balcony_B',
    'Bath_A': None, 'Bath_Public': None,
}
WINDOWS = {'A': 'A_window', 'B': 'B_bay', 'D': 'D_bay'}
SLOT = '控制组（不是强电回路）'


def load(p):
    return json.loads(p.read_text(encoding='utf-8'))


def read_csv(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def inside(x, y, box):
    a, b, w, h = box
    return a <= x <= a+w and b <= y <= b+h


def gap(x, y, box):
    a, b, w, h = box
    return math.hypot(max(0, a-x, x-a-w), max(0, b-y, y-b-h))


def in_floor_union(x, y, r, boxes):
    # Floor rectangles in this source are interior-disjoint. Check the whole
    # bounding square, including points that straddle *artificial* box seams.
    area = sum(max(0,min(x+r,a+w)-max(x-r,a))*max(0,min(y+r,b+h)-max(y-r,b))
               for a,b,w,h in boxes)
    return abs(area-4*r*r) < 1e-6


def bbox(settings, o):
    shape = ifcopenshell.geom.create_shape(settings, o)
    vertices = shape.geometry.verts  # IfcOpenShell world geometry is in SI metres.
    return [(round(min(vertices[j::3])*1000, 4), round(max(vertices[j::3])*1000, 4))
            for j in range(3)]


def profile(obj, mesh_bounds):
    """Read the primitive in world mm; preserve azimuth for oblique runs.

    This release has vertical cylinders and rectangular extrusions with either
    the y or z local axis vertical. Refuse anything else; tessellated bounds
    can slightly underestimate a cylinder at an unsampled cardinal angle.
    """
    rep, = obj.Representation.Representations
    solid, = rep.Items
    assert solid.is_a() == 'IfcExtrudedAreaSolid'
    assert tuple(solid.ExtrudedDirection.DirectionRatios) == (0., 0., 1.)
    face = solid.SweptArea
    assert face.Position is None
    tr = get_local_placement(obj.ObjectPlacement) @ get_axis2placement(solid.Position)
    centre = [float(tr[i,3]+tr[i,2]*solid.Depth/2) for i in range(3)]
    z_axis = [i for i in range(3) if abs(abs(tr[2,i])-1.)<1e-10]
    assert z_axis in ([1],[2])
    vertical, = z_axis
    axes = [(float(tr[0,i]),float(tr[1,i])) for i in range(3) if i!=vertical]
    if face.is_a() == 'IfcRectangleProfileDef':
        half = [face.XDim/2,face.YDim/2,solid.Depth/2]
        hz = half.pop(vertical)
        ext = [sum(abs(a[j])*b for a,b in zip(axes,half)) for j in (0,1)]+[hz]
        radius = None
    else:
        assert face.is_a() == 'IfcCircleProfileDef' and vertical == 2
        radius = face.Radius
        ext = [radius,radius,solid.Depth/2]
        half = None
    bounds = [(round(t-r,5),round(t+r,5)) for t,r in zip(centre,ext)]
    assert all(abs(a-b)<0.6 for p,q in zip(bounds,mesh_bounds) for a,b in zip(p,q))
    return bounds, (centre, axes, half, radius)


def disk_clearance(x, y, radius, profile_data):
    """Signed XY gap to an IFC envelope section that crosses the optical Z."""
    centre, axes, half, body_radius = profile_data
    dx,dy = x-centre[0], y-centre[1]
    if body_radius is not None:
        return math.hypot(dx,dy)-body_radius-radius
    return math.hypot(*(max(0,abs(dx*a+dy*b)-h) for (a,b),h in zip(axes,half)))-radius


def inventory(f, d, layout, lights, mapping):
    """Trace actual IFC assignments and nominal centres, not just object counts."""
    assert f.schema == 'IFC4' and calculate_unit_scale(f) == 0.001
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    nodes = d['nodes']
    groups = {}
    for key in AIR_SYSTEMS + ('L01', 'L02', 'L03', 'L04', 'L05'):
        sys = f.by_guid(d['systems'][key]['ifc_guid'])
        assert sys.Name.split()[0] == key
        members = [o for g in sys.IsGroupedBy for o in g.RelatedObjects]
        groups[key] = {o.Tag: o for o in members}
        assert len(groups[key]) == len(members)

    tags = {}
    def check(tag, cls):
        n = nodes[tag]
        actual = 'floor_lamp' if tag == 'L01-LT-LR-01' else tag
        o = groups[n['sys']][actual]
        assert o.is_a() == cls, tag
        tags[tag] = o.GlobalId
        if actual == 'floor_lamp':
            assert 'L01-LT-LR-01' not in groups['L01']
            ref = get_psets(o)['R105_Reference']
            box = [ref['Source'+s+'_mm'] for s in ('X', 'Y', 'Width', 'Depth')]
            assert box == layout['furniture']['floor_lamp']['box']
            assert [box[0]+box[2]/2, box[1]+box[3]/2] == n['xyz'][:2]
            assert ref['SourceZ_mm'] <= n['xyz'][2] <= ref['SourceHeight_mm']
            return
        prop = get_psets(o)['MEP_Coordination']
        assert prop['PointId'] == tag and prop['Room'] == n['room'] and prop['System'] == n['sys']
        assert [prop['Nominal'+i+'_mm'] for i in 'XYZ'] == n['xyz'], tag
        if cls == 'IfcLightFixture':
            assert prop['LightingControlGroup'] == n['lighting_group']
        if cls in ('IfcLightFixture', 'IfcAirTerminal', 'IfcSwitchingDevice'):
            assert all(abs((a+b)/2-c) < .01 for (a,b), c in zip(bbox(settings, o), n['xyz'])), tag

    rooms = {k: {'wind_node': v, 'groups': {}, 'scene_off_groups': [], 'air_mm': {}}
             for k, v in ROOM_TO_ZONE.items()}
    assert set(rooms) == set(layout['rooms'])
    links = {(x['a'], x['b']) for x in d['logical_edges']}
    points = {x['灯位编号']: x for x in lights}
    checked = []
    for row in mapping:
        field, group, feed, sw = row['灯参考点ID'], row[SLOT], row['馈线'], row['实体控制入口']
        if field == 'L01-LV-CT':
            check(field, 'IfcJunctionBox')
            continue
        check(sw, 'IfcSwitchingDevice')
        room = sw.split('-SW-')[1]
        r = rooms[room]
        x, y, _ = nodes[sw]['xyz']
        overlap = [k for k, boxes in layout['rooms'].items() if any(inside(x,y,b) for b in boxes)]
        assert len(overlap) == 1
        r.update(label=row['房间'], feed=feed, switch=sw, switch_xy_zone=overlap[0],
                 switch_C02_room=nodes[sw]['room'])
        j = feed+'-J-'+room
        driver = feed+'-LG-'+group+'-'+room
        assert (j, sw) in links and (j, driver) in links
        check(driver, 'IfcJunctionBox')
        ids = field.split('；')
        r['groups'][group] = ids
        if all(float(points[t]['L06_逐灯模型场景lm']) == 0 for t in ids):
            r['scene_off_groups'].append(group)
        for t in ids:
            tag = feed+'-LT-'+t
            check(tag, 'IfcLightFixture')
            assert (driver, tag) in links
            assert points[t]['原房间'] == nodes[tag]['room'] == room
            assert points[t]['原回路'] == nodes[tag]['lighting_group'] == group
            assert [float(points[t][k]) for k in ('X_mm', 'Y_mm', '原参考层高坐标Z_mm')] == nodes[tag]['xyz']
            checked.append(t)
    assert len(points) == len(checked) == len(set(checked)) == len(f.by_type('IfcLightFixture')) == 67
    assert len({k for r in rooms.values() for k in r['groups']}) == 32
    assert sum(len(r['scene_off_groups']) for r in rooms.values()) == 8
    assert sum(float(r['L06_逐灯模型场景lm']) > 0 for r in lights) == 58
    terminals = [n for n in nodes.values() if n['kind'] == 'AIR']
    assert Counter(n['sys'] for n in terminals) == {'FA': 5, 'EA': 3, 'KE': 1, 'EXA': 1, 'EXB': 1}
    assert len(f.by_type('IfcAirTerminal')) == len(terminals)
    for n in terminals:
        check(n['id'], 'IfcAirTerminal')
        rooms[n['room']]['air_mm'][n['id']] = n['xyz']
    for room, old in layout['hvac_paths'].items():
        r = rooms[room]
        tag, = [t for t in r['air_mm'] if t.startswith('FA-T-')]
        xy = r['air_mm'][tag][:2]
        assert old['exhaust_point'] is None and old['supply_point'] != xy
        r['R105_reference_only'] = dict(old_supply_mm=old['supply_point'],
                                         old_transfer_mm=old['transfer_point'],
                                         different_supply_xy_mm=round(math.dist(old['supply_point'], xy), 1))
    assert len(layout['hvac_paths']) == 5 and len(layout['service_points']) == 13
    assert len(tags) == 67+32+12+1+11
    assert len({o.GlobalId for o in (groups['FA']['HRV1'], groups['EA']['HRV1'])}) == 1
    ducts = {o.Tag:o for k in AIR_SYSTEMS for o in groups[k].values()}
    assert len(ducts) == 148
    profiles = {tag:profile(obj,bbox(settings,obj)) for tag,obj in sorted(ducts.items())}
    return rooms, tags, profiles


def lighting(layout, evidence, profiles, rooms):
    bounds = {tag:value[0] for tag,value in profiles.items()}
    optical = evidence['optical_geometry_mm']
    top = {k:a for k,a in optical.items() if a['xyz'][2] == 2700}
    assert len(top) == 44 and all(a['low_z_mm'] == 2550 for a in top.values())
    # Optical disk/rectangle vs air-system axis-aligned bounds. Contact counts.
    def flagged(p, z, dx=0, dy=0, margin=0):
        x, y, _ = p['xyz']
        faces = p.get('face_bounds_mm', [[x,x],[y,y]])
        ext = [(a+shift,b+shift) for (a,b), shift in zip(faces,(dx,dy))]
        for tag,box in bounds.items():
            if not box[2][0] <= z <= box[2][1]:
                continue
            dist = math.hypot(*(max(a-d,c-b,0.) for (a,b),(c,d) in zip(ext,box)))
            if dist <= p.get('radius_mm',0.)+margin:
                yield tag

    def screen(z):
        return {t:hit for t,p in top.items() if (hit := list(flagged(p,z)))}
    high, low = screen(2700), screen(2550)
    assert not high and low
    # All broad hits here have disk references, so exact primitive checks need
    # no rectangle-rectangle approximation for the two island lights.
    narrow = {}
    dismissed = {}
    for t,hits in low.items():
        p = top[t]
        for tag in hits:
            distance = disk_clearance(*p['xyz'][:2],p['radius_mm'],profiles[tag][1])
            if distance <= 0:
                narrow.setdefault(t,[]).append(tag)
            else:
                dismissed.setdefault(t,{})[tag] = round(distance,2)
    # Local trial only: same room union, no opening/structure edits, same
    # optical disk, minimum L2 offset on a 10 mm lattice after 20 mm XY reserve.
    # Independent offsets are not a reissued plan or a replacement photometry.
    shifts = sorted((i*i+j*j,i,j) for i in range(-400,401,10) for j in range(-400,401,10)
                    if i*i+j*j <= 400**2)
    def section_hits(t, dx=0, dy=0, reserve=0.):
        p = top[t]
        x, y, _ = p['xyz']
        for tag in flagged(p,2550,dx,dy,reserve):
            if disk_clearance(x+dx,y+dy,p['radius_mm'],profiles[tag][1]) <= reserve:
                yield tag

    trials = {}
    for t in narrow:
        p = top[t]
        x,y,z = p['xyz']
        room = evidence['L05_point_info'][t]['room']
        r = p['radius_mm']
        trials[t] = None
        for ss,i,j in shifts:
            xx,yy = x+i,y+j
            if not in_floor_union(xx,yy,r,layout['rooms'][room]):
                continue
            if any(gap(xx,yy,box) <= r for box in evidence['walls'].values()):
                continue
            if any(gap(xx,yy,box) <= r for box in evidence['ac_xy'].values()):
                continue
            if any(section_hits(t,i,j,20)):
                continue
            trials[t] = dict(delta_xy_mm=[i,j], trial_xyz_mm=[xx,yy,2550], move_mm=round(math.sqrt(ss),1))
            break
    assert all(trials.values())
    # Reapply all offsets together, not one at a time. No new mutual top
    # optical-face contacts (circle-circle and circle-rectangle).
    candidate = {t:trials[t]['trial_xyz_mm'] if t in trials else p['xyz'][:2]+[2550] for t,p in top.items()}
    for t,v in trials.items():
        x,y,_ = candidate[t]
        r = top[t]['radius_mm']
        for u,b in top.items():
            if u == t:
                continue
            if 'radius_mm' in b:
                assert math.dist([x,y],candidate[u][:2]) > r+b['radius_mm'], (t,u)
            else:
                (a,c),(d,e),_ = b['face_bounds_mm']
                assert gap(x,y,[a,d,c-a,e-d]) > r, (t,u)
    broad_after = {}
    for t,p in top.items():
        dx,dy = trials[t]['delta_xy_mm'] if t in trials else (0,0)
        hit = list(flagged(p,2550,dx,dy))
        if hit:
            broad_after[t] = hit
        assert not list(section_hits(t,dx,dy))
        if t in trials:
            assert not list(section_hits(t,dx,dy,20))
            x,y,_ = candidate[t]
            minimum = min(disk_clearance(x,y,p['radius_mm'],body)
                          for bounds0,body in profiles.values() if bounds0[2][0] <= 2550 <= bounds0[2][1])
            trials[t]['min_XY_to_air_section_mm'] = round(minimum,2)
    assert len(narrow)==11 and sum(map(len,narrow.values()))==22
    assert set(low)-set(narrow)=={'F-04'} and broad_after.get('F-04')==['FA-0088.1']

    m = optical['BM2-01']
    wall_y = layout['rooms']['Bath_Public'][0][1]
    cab_y = layout['accessories']['public_mirror']['box'][1]
    center = m['xyz'][1]
    assert [wall_y,cab_y,center] == [1370,1430,1400]
    ac = {}
    for name, device in [('D-03','AC04'), ('BT-02','AC03'), ('FT-02','AC05')]:
        p = optical[name]
        ac[name] = dict(device=device, xy_to_box_mm=gap(*p['xyz'][:2],evidence['ac_xy'][device]),
                        reference_radius_mm=p['radius_mm'], optical_z_mm=p['xyz'][2])
    bed = layout['furniture']['bedD']['box']
    outlet = rooms['Bedroom_D']['air_mm']['FA-T-D']
    assert inside(*outlet[:2],bed)
    return dict(
        top_faces=44, air_IFC_bounds=len(bounds), normal_2700=high, lower_2550=low,
        lower_pairs=sum(map(len,low.values())), lower_points=len(low),
        lower_section_hits=narrow, lower_section_pairs=sum(map(len,narrow.values())),
        lower_section_points=len(narrow), rejected_broad_hit_XY_gap_mm=dismissed,
        conditional_xy_study_not_active=trials, lower_section_pairs_after_joint_xy_trial=0,
        residual_AABB_only_after_trial=broad_after,
        scope='Optical faces vs air AABBs and primitive sections only; NO new routing, photometry, penetration or product selection.',
        mirror_BM2_01_y_mm={'optical':m['face_bounds_mm'][1], 'south_wall':wall_y,'cabinet':cab_y,
                 'wall_intrusion':wall_y-m['face_bounds_mm'][1][0],
                 'mockup_width_for_10_each_side':2*(min(center-wall_y,cab_y-center)-10)},
        AC_plan_only=ac,
        D_bed={'supply_xy_in_nominal_bed':True, 'xy_offset_from_centre_mm':
               [outlet[0]-bed[0]-bed[2]/2, outlet[1]-bed[1]-bed[3]/2],
               'DR_01_mm':optical['DR-01']['xyz'],
               'DR_east_of_bed_mm':optical['DR-01']['xyz'][0]-bed[0]-bed[2]})


def ventilation(root, layout, rooms):
    v = root/'bim/r105-deliverables/ventilation'
    geom = load(v/'geometry.json')
    assert all(layout['openings'][k]['box'] == box for k,box in geom['openings_mm'].items())
    assert layout['household']['bedroom_doors_closed_at_night']
    cfg = load(root/'data/schedules/ventilation.json')
    schedule = read_csv(root/'tables/逐室新风风量.csv')
    night = {}
    for row in cfg['scenarios']:
        if row['id'] not in ('night', 'guest_night'):
            continue
        by_zone = {}
        for room, n in Counter(row['occupants'].values()).items():
            zone = rooms[room]['wind_node']
            assert list(rooms[room]['air_mm']) == ['FA-T-'+zone]
            rate = n * cfg['per_person_m3h']
            net = rate/3600/cfg['transfer_velocity_ms']
            r, = [r for r in schedule if r['工况'] == row['label'] and int(r['人数']) == n
                  and r['房间'].endswith(' '+zone)]
            assert int(r['比较风量m3h']) == rate and round(net*10000,1) == float(r['过风净面积cm2'])
            by_zone[zone] = rate
        night[row['id']] = by_zone
    assert night == {'night':dict(A=60,B=30), 'guest_night':dict(A=60,B=30,D=60)}
    for tag, n in [('EA-T-F','Family'),('EA-T-L','Living'),('EA-T-C','M')]:
        assert any(r['wind_node']==n and tag in r['air_mm'] for r in rooms.values())

    cases = defaultdict(list)
    for r in read_csv(v/'flows.csv'):
        cases[r['case']].append(r)
    summary = {r['case']:r for r in read_csv(v/'summary.csv')}
    assert set(cases) == set(summary) and len(summary) == 58
    assert all(float(r['cd']) == .60 for r in summary.values())
    cd = .60
    errors = []
    def run(c, supply=None, areas=None):
        q,dp,m,p = solve(cases[c], cd, supply, areas)
        errors.append((m,p))
        return q,dp

    # No baseline flow or indoor pressure is fed into solve(); compare afterwards.
    max_edge, max_main = 0.,0.
    natural = {}
    for c, rows in cases.items():
        q,_ = run(c)
        natural[c] = q
        max_edge = max(max_edge,*(abs(q[r['edge']]-float(r['flow_m3h'])) for r in rows))
        main = sum(max(0,q[k]) for k in ('A_window','B_bay','D_bay','C_bay','balconyA_south','balconyB_door'))
        max_main = max(max_main,abs(main-float(summary[c]['main_in_m3h'])))
    assert max_edge < 1e-6 and max_main < 1e-6
    replay = dict(cases=len(cases), directional_edges=sum(map(len,cases.values())),
                  max_edge_delta_m3h_lt=1e-6, max_main_delta_m3h_lt=1e-6)
    assert replay['directional_edges'] == 928

    def inject(s, weights):
        assert abs(sum(weights)-1.) < 1e-10 and min(weights) >= 0
        return {**s, **{k:-sum(s.values())*a for k,a in zip(('Family','Living','M'), weights)}}
    split = {'equal': (1/3,)*3, 'all_F':(1,0,0), 'all_L':(0,1,0), 'all_C':(0,0,1)}
    bedrooms = {t:float(summary['S_beds_shut'+s]['bed_gap_m2'])
                for t,s in [('half','_gap_half'),('base',''),('twice','_gap_double')]}
    family_closed, = [float(r['area_m2']) for r in cases['S_family_shut'] if r['edge']=='family_entry']
    assert family_closed == .014 and bedrooms == dict(half=.004,base=.008,twice=.016)
    closed = {}
    for case, s in night.items():
        test = {}
        for label, a in list(bedrooms.items())+[('schedule',None)]:
            areas = {k+'_door':a or s.get(k,0)/3600/cfg['transfer_velocity_ms'] or bedrooms['base']
                     for k in WINDOWS}
            q, dp = run('S_none',inject(s,split['equal']),areas)
            test[label] = {}
            for k,rate in s.items():
                tag = k+'_door'
                assert abs(q[tag]-rate) < 1e-8
                test[label][k] = dict(net_cm2=round(areas[tag]*1e4,2), m3h=rate,
                    q_over_area_ms=round(rate/3600/areas[tag],3), dp_Pa=round(dp[tag],4))
        areas.update(family_entry=family_closed)
        family = {}
        for label,weights in split.items():
            q,dp = run('S_none',inject(s,weights),areas)
            family[label] = dict(family_to_hall_m3h=round(q['family_entry'],4),
                                  signed_dp_Pa=round(dp['family_entry'],4))
        closed[case] = dict(door_only=test, extra_family_door_closed=family)

    def sample(q):
        return {k:dict(window_in_m3h=round(q[e],4), door_out_m3h=round(q[k+'_door'],4))
                for k,e in WINDOWS.items()}
    coupled = {}
    for case in ('S_beds_shut','W_beds_shut'):
        results = {'off':sample(natural[case])}
        for load_case, s in night.items():
            for label, weights in split.items():
                q,_ = run(case,inject(s,weights))
                results[load_case+'_'+label] = sample(q)
                for n,window in WINDOWS.items():
                    assert abs(q[window]+s.get(n,0)-q[n+'_door']) < 1e-8
        coupled[case] = results
    summer = coupled['S_beds_shut']
    assert summer['off']['B']['window_in_m3h'] > 0
    assert all(v['B']['window_in_m3h'] < 0 for k,v in summer.items() if k != 'off')
    # Sensitivity: at what fraction of the imposed fixed supply/return does the
    # east window in the child room change sign? Never a device setting.
    crossing = {}
    for label,weights in split.items():
        s = inject(night['guest_night'],weights)
        lo,hi = 0.,1.
        for _ in range(27):
            mid = (lo+hi)/2
            q,_ = run('S_beds_shut',{n:mid*a for n,a in s.items()})
            if q['B_bay'] > 0:
                lo = mid
            else:
                hi = mid
        crossing[label] = dict(bracket_FATB_m3h=[math.floor(lo*30*1000)/1000,
                                                  math.ceil(hi*30*1000)/1000])
    assert max(m for m,p in errors)<1e-8 and max(p for m,p in errors)<1e-9
    return dict(wind_replay=replay, density_kg_m3=RHO, Cd=cd, input_m3h=night,
        imposed_returns_F_L_C_fractions=split, family_closed_area_m2=family_closed,
        sealed_window_tests=closed, same_wind_and_openings_tests=coupled,
        summer_B_zero_crossing_guest_night_scaled_together=crossing,
        all_runs_balance=dict(max_node_m3h_lt=1e-8, max_loop_pa_lt=1e-9),
        scope='Steady isothermal ideal pressure network. Fixed balanced terminal flows only; no fan curve, stack, leakage, HVAC mixing, delivered outdoor air or noise guarantee.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--write', action='store_true', help='Regenerate only comfort.json next to this script.')
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit('Run without -O: checks are required.')
    root = args.root.resolve()
    for path,digest in PIN.items():
        assert hashlib.sha256((root/path).read_bytes()).hexdigest() == digest, path
    layout = load(root/'bim/integrated/layout-integrated.json')
    orig = load(root/'data/layout.json')
    assert all(orig[k] == layout[k] for k in ('walls','rooms','openings','hvac_paths','service_points'))
    mep = root/'bim/bonsai-mep-c02'
    opt = root/'bim/revit-r105/lighting'
    assert (opt/'L06.csv').read_bytes() == (mep/'source/L06.csv').read_bytes()
    args0 = load(mep/'coordination.json'),layout,read_csv(opt/'L06.csv'),read_csv(mep/'04-照明控制映射.csv')
    b01 = root/'bim/bimcraft-b01/176furnish-B01-coordination.ifc'
    c02 = mep/'176furnish-R105-C01-MEP-C02.ifc'
    rooms, tags, bounds = inventory(ifcopenshell.open(str(b01)),*args0)
    assert inventory(ifcopenshell.open(str(c02)),*args0) == (rooms, tags, bounds)
    d01 = HERE.parent/'mep/176furnish-D01-MEP.ifc'
    assert inventory(ifcopenshell.open(str(d01)),*args0) == (rooms, tags, bounds)
    obj = dict(scope='C02, B01 and D01 shared bindings and air geometry. Design review only.',
        checked_IFCs=[c02.name,b01.name,d01.name],
        sources_sha256=PIN, IFC_bindings_checked=len(tags), rooms=rooms,
        lighting_review=lighting(layout,load(opt/'evidence.json'),bounds,rooms),
        ventilation=ventilation(root,layout,rooms))
    result = HERE/'comfort.json'
    text = json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    if args.write:
        result.write_bytes(text.encode('utf-8'))
    assert result.read_text(encoding='utf-8') == text, 'comfort.json drift'
    print('Pass: D01/B01/C02 IFC bindings, 44 optical faces, 148 air bounds, 58 wind cases, night tests.')


if __name__ == '__main__':
    main()
