#!/usr/bin/env python3
"""Rebuild a reversible 176furnish D01 coordination derivative from the frozen B01/C02.
Run with Python 3.11+ and ifcopenshell 0.9.0.post1. Never overwrite an input.
No inferred installation, electrical conductor or structural-opening permissions.
"""
import argparse
import collections
import copy
import hashlib
import itertools
import json
import math
from pathlib import Path
import tempfile

import ifcopenshell as ifc
import ifcopenshell.geom as geom
import ifcopenshell.validate as validator
from ifcopenshell.util.placement import get_local_placement

SOURCE = {
    'bim/bimcraft-b01/176furnish-B01-coordination.ifc':
    '7aa6b6739eb2bad0dfe8c4bc9daabaa706cec61e2e0ca6c7d6cd3a1e7cbe574a',
    'bim/bonsai-mep-c02/coordination.json':
    '42856b9347dc52a425ab663e1792833b61eae87f30bb1fd095382710fdc35cd3',
}
MODEL = '176furnish-D01-MEP.ifc'
DATA = 'coordination-D01.json'
HOLD_TAGS = ('CW-0022.1', 'L03-S0507.1', 'L03-LT-AN-01', 'family_entry_header',
             'FA-0086.1', 'EA-0098.1', 'family_entry', 'EA-0099.1')
CARRIER_KINDS = {'BEND', 'WAYPOINT', 'TEE'}
EPS = 1e-6


def require(test, *why):
    if not test:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False, allow_nan=False)
                    + '\n', encoding='utf-8')


def indexed(items, key):
    result = {}
    for item in items:
        name = key(item)
        require(name not in result, 'duplicate key', name)
        result[name] = item
    return result


def by_tag(model):
    return indexed(model.by_type('IfcElement'), lambda p: p.Tag)


def represented(model):
    return [p for p in model.by_type('IfcProduct') if p.Representation]


def source_points(data):
    return {edge[k] for edge in data['logical_edges'] for k in ('a', 'b')}


def incidence(data):
    graph = {k: [] for k in data['nodes']}
    for e in data['edges']:
        for a, b, sign in [('a', 'b', '+'), ('b', 'a', '-')]:
            require(data['nodes'][e[a]]['sys'] == e['sys'], 'edge crosses system', e['id'])
            graph[e[a]].append((e[b], sign + e['id']))
    return graph


def topology(data):
    """Use system-specific node ids, not shared physical equipment, as vertices."""
    graph = incidence(data)
    nodes = data['nodes']
    logical = data['logical_edges']
    visited, components = set(), collections.Counter()
    for start in sorted(nodes):
        if start in visited:
            continue
        sid = nodes[start]['sys']
        stack, group, edge_count = [start], {start}, 0
        while stack:
            u = stack.pop()
            edge_count += len(graph[u])
            for v, arc in graph[u]:
                if v not in group:
                    group.add(v)
                    stack.append(v)
        require(len(group) > 1 and edge_count == 2 * (len(group)-1),
                'not a tree', sid, start)
        visited.update(group)
        components[sid] += 1

    def path(a, b):
        seen, todo = {a}, [(a, [])]
        while todo:
            u, p = todo.pop()
            if u == b:
                return p
            for v, arc in graph[u]:
                if v not in seen:
                    seen.add(v)
                    todo.append((v, p + [arc]))
        raise ValueError(('disconnected', a, b))

    paths = {}
    for e in logical:
        require(e['sys'] == nodes[e['a']]['sys'] == nodes[e['b']]['sys'],
                'logical endpoint system', e['id'])
        paths[e['id']] = path(e['a'], e['b'])
    require(len(paths) == len(logical), 'logical ids not unique')
    directed_exceptions = [eid for eid, p in paths.items()
                           if any(arc.startswith('-') for arc in p)]
    # Verify every conduit endpoint from the corresponding physical root.
    roots, root_paths = {}, {}
    original = source_points(data)
    for sid, service in data['systems'].items():
        if service['shape'] != 'CONDUIT':
            continue
        members = sorted(k for k, n in nodes.items() if n['sys'] == sid)
        starts = [k for k in members if all(a.startswith('+') for _, a in graph[k])]
        require(len(starts) == 1 and starts[0].endswith(('-DB', '-ROOT')),
                'unidentified conduit root', sid, starts)
        roots[sid] = starts[0]
        for k in members:
            p = path(starts[0], k)
            require(all(a.startswith('+') for a in p), 'not root reachable', k)
            if k in original and k != starts[0]:
                root_paths[k] = p
    return dict(components=dict(sorted(components.items())),
                physical_roots=roots, root_routes=root_paths,
                logical_paths=paths, requires_reverse=directed_exceptions)


def plan(data):
    """Only a generated, single-port leaf absent from every requested path can go."""
    n = data['nodes']
    g = incidence(data)
    required = source_points(data)
    generated = set(n) - required
    require(generated == {k for k, node in n.items() if node['kind'] == 'BEND'},
            'unexpected nonlogical device')
    edges = indexed(data['edges'], lambda e: e['id'])
    drops = []
    for k in sorted(generated):
        if len(g[k]) != 1:
            continue
        parent, arc = g[k][0]
        e = edges[arc[1:]]
        require(arc.startswith('-') and e['b'] == k and e['a'] == parent
                and data['systems'][e['sys']]['shape'] == 'CONDUIT'
                and len(e['pts']) == 2 and not n[k]['host']
                and not n[k]['room'] and not n[k].get('lighting_group'),
                'unproven candidate', k)
        drops.append(dict(node=k, edge=e['id'], parent=parent, segment=e['id']+'.1',
                          length_mm=math.dist(*e['pts']), xyz=n[k]['xyz']))
    require(len(drops) == 7 and sum(d['length_mm'] for d in drops) == 794, 'drift')
    lost_nodes, lost_edges = ({d[x] for d in drops} for x in ('node', 'edge'))
    out = copy.deepcopy(data)
    out['nodes'] = {k: v for k, v in out['nodes'].items() if k not in lost_nodes}
    out['edges'] = [e for e in out['edges'] if e['id'] not in lost_edges]
    out['segments'] = [s for s in out['segments'] if s['edge'] not in lost_edges]
    c = out['counts']
    c.update(nodes=len(out['nodes']), edges=len(out['edges']), segments=len(out['segments']),
             new_elements=c['new_elements'] - 2*len(drops),
             ports=c['ports']-4*len(drops), connections=c['connections']-2*len(drops))
    # A degree alone cannot distinguish a straight or Tee. Check all signed rays.
    after = incidence(out)
    changes = collections.defaultdict(list)
    transitions = []
    for k in sorted(generated - lost_nodes):
        rays = set()
        for dest, arc in after[k]:
            a, b = n[k]['xyz'], n[dest]['xyz']
            ray = tuple((x > y) - (x < y) for x, y in zip(b, a))
            require(sum(map(abs, ray)) == 1, 'non-axis carrier', k)
            rays.add(ray)
        require(len(rays) == len(after[k]), 'duplicate fitting direction', k)
        opposite = sum(tuple(-x for x in ray) in rays for ray in rays) // 2
        if len(rays) == 3 and opposite == 1:
            new = 'TEE'
        elif len(rays) == 2 and opposite == 1:
            new = 'WAYPOINT'
        else:
            require(len(rays) == 2 and opposite == 0, 'unknown fitting', k, rays)
            new = 'BEND'
        if new != n[k]['kind']:
            changes[new].append(k)
            out['nodes'][k]['kind'] = new
        if len({edges[a[1:]]['size'] for _, a in after[k]}) > 1:
            transitions.append(k)
    require(len(changes['TEE']) == 90 and len(changes['WAYPOINT']) == 79,
            'classification drift')
    require(all(out['nodes'][k] == n[k] for k in required), 'service point changed')
    require(all(out[k] == data[k] for k in ('systems', 'circuits', 'special', 'logical_edges')),
            'service schedule changed')
    return out, drops, dict(changes), transitions


def revise(model, drops, changes):
    """Detach exact deleted ports. Prune only exclusively owned STEP dependencies."""
    by = by_tag(model)
    products = set()
    ports = set()
    links = set()
    for d in drops:
        end, run = by[d['node']], by[d['segment']]
        require(end.is_a('IfcCableCarrierFitting') and end.PredefinedType == 'BEND'
                and run.is_a('IfcCableCarrierSegment'), 'unexpected class', d)
        products.update([end, run])
        d.update(node_guid=end.GlobalId, segment_guid=run.GlobalId)
        inner = {p for obj in [end, run] for rel in obj.IsNestedBy for p in rel.RelatedObjects}
        cn = {r for p in inner for r in model.get_inverse(p) if r.is_a('IfcRelConnectsPorts')}
        pn = {p for r in cn for p in [r.RelatingPort, r.RelatedPort]}
        require(len(inner) == 3 and len(cn) == 2 and len(pn) == 4 and inner < pn, 'drop ports')
        upstream, = pn-inner
        require(upstream.Nests[0].RelatingObject == by[d['parent']]
                and upstream.Name == d['edge'] + '-out', 'wrong upstream port', d)
        d.update(port_guids=sorted(p.GlobalId for p in pn),
                 relation_guids=sorted(r.GlobalId for r in cn))
        ports.update(pn)
        links.update(cn)
    require((len(products), len(ports), len(links)) == (14, 28, 14), 'drop sets')
    doomed = products | ports | links
    for obj in products:
        doomed.update(obj.IsNestedBy)
        doomed.update(obj.IsDefinedBy)
        for rep in obj.Representation.Representations:
            for item in rep.Items:
                doomed.update(item.StyledByItem)
    retained_changes = set()
    for obj in products | ports:
        for r in model.get_inverse(obj):
            if r in doomed:
                continue
            require(r.is_a() in ('IfcRelContainedInSpatialStructure',
                                 'IfcRelAssignsToGroup', 'IfcRelNests'), 'foreign reference', r.id())
            attr = 'RelatedElements' if r.is_a('IfcRelContainedInSpatialStructure') else 'RelatedObjects'
            kept = tuple(x for x in getattr(r, attr) if x not in doomed)
            require(kept, 'would orphan relation', r.id())
            setattr(r, attr, kept)
            retained_changes.add(r.id())
    # Contexts, materials, parent placements and shared axes must survive.
    reachable = {o for root in doomed for o in model.traverse(root) if o.id()}
    shared = {o for o in reachable if any(r not in reachable for r in model.get_inverse(o))}
    protected = {o for obj in shared for o in model.traverse(obj) if o.id()}
    erase = reachable - protected
    require(doomed <= erase, 'shared target')
    require({r for r in erase if r.is_a('IfcRoot')} ==
            {r for r in doomed if r.is_a('IfcRoot')} |
            {v.RelatingPropertyDefinition for v in doomed if v.is_a('IfcRelDefinesByProperties')},
            'unexpected IFC roots')
    erased_ids = {e.id() for e in erase}
    for ident in sorted(erased_ids, reverse=True):
        model.remove(model.by_id(ident))
    for kind, keys in changes.items():
        for k in keys:
            obj = by[k]
            require(obj.is_a('IfcCableCarrierFitting') and obj.PredefinedType == 'BEND',
                    'wrong fitting class', k)
            obj.PredefinedType = 'TEE' if kind == 'TEE' else 'USERDEFINED'
            if kind == 'WAYPOINT':
                # IFC4 supplies no STRAIGHT waypoint enum. Do not invent a physical coupler.
                obj.ObjectType = 'Straight coordination waypoint - not a specified fitting'
            retained_changes.add(obj.id())
    model.header.file_name.name = MODEL
    model.header.file_name.originating_system = '176furnish D01 / B01 coordination derivative'
    model.header.file_description.description = (
        'D01 conceptual coordination only. Electrical carriers are not wiring. Not for construction.',)
    return erased_ids, retained_changes


def compare_step(before, after, erased, allowed):
    """Check serialization, not the in-memory edit. No expansion of the change allowlist."""
    require(before.schema == after.schema == 'IFC4', 'schema')
    was = {q.id(): str(q) for q in before}
    now = {q.id(): str(q) for q in after}
    changed = {k for k in was.keys() & now.keys() if was[k] != now[k]}
    require(was.keys() - now.keys() == erased and not now.keys() - was.keys(),
            'unexpected additions/removals')
    require(changed == allowed and min(changed | erased) > 5881,
            'out-of-scope change', sorted(changed ^ allowed)[:10])
    for k in changed:
        x, y = before.by_id(k), after.by_id(k)
        require(x.is_a() == y.is_a() and x.GlobalId == y.GlobalId, 'identity changed')
        if x.is_a('IfcCableCarrierFitting'):
            require(all(str(a) == str(b) for i, (a,b) in enumerate(zip(x,y))
                        if x.attribute_name(i) not in {'PredefinedType', 'ObjectType'}),
                    'fitting geometry/metadata changed', k)
        else:
            require(x.is_a() in ('IfcRelContainedInSpatialStructure',
                                 'IfcRelAssignsToGroup', 'IfcRelNests'),
                    'unexpected changed class', x.is_a())
            for a, b in zip(x, y):
                if isinstance(a, tuple):
                    require([o.id() for o in a if o.id() not in erased] == [o.id() for o in b],
                            'retained group member changed', k)
                elif isinstance(a, ifc.entity_instance):
                    require(a.id() == b.id(), 'relation target changed', k)
                else:
                    require(a == b, 'relation attribute changed', k)
    require(all(not any(x.id() in erased for x in before.traverse(p.Representation))
                for p in represented(before) if p.id() not in erased), 'lost geometry')
    return dict(before=len(was), after=len(now), deleted=len(erased),
                unchanged=len(now)-len(changed), changed_by_class=dict(sorted(
                    collections.Counter(after.by_id(k).is_a() for k in changed).items())),
                frozen_b01_prefix_equal=5881)


def port_owner(node_id, data, by):
    if node_id in by:
        return node_id
    if node_id in ('FA-HRV', 'EA-HRV'):
        return 'HRV1'
    if node_id == 'L01-LT-LR-01':
        return 'floor_lamp'
    return data['nodes'][node_id]['host']


def audit(model, data):
    """Exhaustively match both directed port ends, containment, system, owner and world XYZ."""
    require(model.schema == 'IFC4', 'unexpected schema')
    by = by_tag(model)
    indexed(model.by_type('IfcRoot'), lambda x: x.GlobalId)
    circuits = model.by_type('IfcDistributionCircuit')
    groups = indexed(model.by_type('IfcDistributionSystem'), lambda x: x.GlobalId)
    require(set(groups) == {s['ifc_guid'] for s in data['systems'].values()}, 'unknown system')
    require({x.GlobalId for x in circuits} ==
            {data['systems'][sid]['ifc_guid'] for sid in data['circuits']}, 'circuit ids')
    segments = indexed(data['segments'], lambda s: s['id'])
    expected = {}
    members = collections.defaultdict(set)

    def link(a, b, xyz, sid):
        require((a, b) not in expected, 'duplicate pair')
        expected[a, b] = (xyz, sid)
        members[sid].update((a[0], b[0]))

    observed_segments = set()
    for e in data['edges']:
        sid, eid = e['sys'], e['id']
        a = (port_owner(e['a'], data, by), eid+'-out')
        b = (port_owner(e['b'], data, by), eid+'-in')
        require(e['pts'][0] == data['nodes'][e['a']]['xyz'] and
                e['pts'][-1] == data['nodes'][e['b']]['xyz'], 'edge endpoints', eid)
        for i, (p, q) in enumerate(itertools.pairwise(e['pts']), 1):
            key = f'{eid}.{i}'
            s = segments[key]
            observed_segments.add(key)
            require(by[key].GlobalId == s['ifc_guid'] and s['edge'] == eid and s['i'] == i
                    and s['a'] == p and s['b'] == q and s['sys'] == sid and s['d'] == e['size']
                    and abs(s['length'] - math.dist(p, q)) <= 0.000501, 'segment mismatch', key)
            link(a, (key, 'IN'), p, sid)
            if i == len(e['pts']) - 1:
                link((key, 'OUT'), b, q, sid)
            else:
                bend = f'{eid}-B{i}'
                link((key, 'OUT'), (bend, 'IN'), q, sid)
                a = (bend, 'OUT')
    require(observed_segments == set(segments), 'unreferenced segment')
    for sid, sys in data['systems'].items():
        group = groups[sys['ifc_guid']]
        require(group.PredefinedType == sys['type'] and group.Name.split(' ',1)[0] == sid,
                'system mismatch', sid)
        assigned = [o.Tag for r in group.IsGroupedBy for o in r.RelatedObjects]
        require(len(assigned) == len(set(assigned)) and set(assigned) == members[sid],
                'service membership', sid, set(assigned) ^ members[sid])
    owners = {}
    for nest in model.by_type('IfcRelNests'):
        for port in nest.RelatedObjects:
            require(port.is_a('IfcDistributionPort') and port.id() not in owners,
                    'not uniquely nested', port.id())
            owners[port.id()] = (nest.RelatingObject.Tag, port.Name)
    ports = model.by_type('IfcDistributionPort')
    connections = model.by_type('IfcRelConnectsPorts')
    require(set(owners) == {p.id() for p in ports}, 'orphan port')
    seen = set()
    worst_pair, worst_world = 0.0, 0.0
    for rel in connections:
        a, b = rel.RelatingPort, rel.RelatedPort
        require(a.id() != b.id() and a.id() not in seen and b.id() not in seen, 'reused port')
        seen.update((a.id(), b.id()))
        xyz, sid = expected.pop((owners[a.id()], owners[b.id()]))
        require((a.FlowDirection, b.FlowDirection) == ('SOURCE', 'SINK')
                and a.SystemType == b.SystemType == data['systems'][sid]['type'],
                'port role/type', rel.id())
        u, v = [get_local_placement(p.ObjectPlacement)[:3, 3] for p in (a,b)]
        worst_pair = max(worst_pair, math.dist(u,v))
        worst_world = max(worst_world, math.dist(u,xyz), math.dist(v,xyz))
    require(not expected and seen == set(owners) and max(worst_pair, worst_world) <= EPS,
            'missing/misplaced port', len(expected), worst_pair, worst_world)
    for key, point in data['nodes'].items():
        if point['kind'] in CARRIER_KINDS:
            typ = {'TEE':'TEE', 'WAYPOINT':'USERDEFINED', 'BEND':'BEND'}[point['kind']]
            require(by[key].PredefinedType == typ, 'fitting mismatch', key)
    counts = data['counts']
    require((len(ports),len(connections),len(data['nodes']),len(data['edges']),len(segments)) ==
            tuple(counts[key] for key in ('ports','connections','nodes','edges','segments')),
            'counts mismatch')
    return dict(represented_products=len(represented(model)), systems=len(groups),
                circuits=len(circuits), nodes=len(data['nodes']), edges=len(data['edges']),
                segments=len(segments), ports=len(ports), connections=len(connections),
                logical_edges=len(data['logical_edges']), original_points=len(source_points(data)),
                lights=sum(n['kind']=='LIGHT' for n in data['nodes'].values()),
                carrier_segments=len(model.by_type('IfcCableCarrierSegment')),
                worst_pair_error_mm=round(worst_pair, 9),
                worst_expected_xyz_error_mm=round(worst_world, 9))


def mesh_data(model):
    """Tessellate all represented products; the clash proof uses prismatic duct vertices."""
    settings = geom.settings()
    settings.set('use-world-coords', True)
    out = {}
    for p in represented(model):
        shape = geom.create_shape(settings, p)
        vals = tuple(shape.geometry.verts)
        require(vals and len(vals) % 3 == 0 and all(math.isfinite(v) for v in vals),
                'no finite geometry', p.id())
        xyz = [tuple(round(v*1000, 6) for v in point) for point in zip(*[iter(vals)]*3)]
        low, high = (list(map(func, zip(*xyz))) for func in (min,max))
        out[p.GlobalId] = dict(vertices=xyz, bounds=[low,high])
    return out


def box_overlap(a, b):
    return [round(min(hi, hi2) - max(lo, lo2), 6)
            for lo, hi, lo2, hi2 in zip(a[0], a[1], b[0], b[1])]


def interfaces(model, data, meshes, removed):
    from shapely.geometry import MultiPoint
    by = by_tag(model)
    byid = indexed(data['segments'], lambda x: x['id'])
    bounds = {k: meshes[v.GlobalId]['bounds'] for k, v in by.items() if v.Representation}
    header = 'family_entry_header'
    fa, ea = 'FA-0086.1', 'EA-0098.1'
    hosts = sorted(k for k in by if k.endswith('_header'))

    def prism(key):
        obj = by[key]
        items = [item for rep in obj.Representation.Representations for item in rep.Items]
        vertices = meshes[obj.GlobalId]['vertices']
        xy = {p[:2] for p in vertices}
        zz = sorted({p[2] for p in vertices})
        require(len(items) == 1 and items[0].is_a('IfcExtrudedAreaSolid')
                and not obj.HasOpenings and len(vertices) == 8 and len(xy) == 4 and len(zz) == 2
                and set(vertices) == {(*p, z) for p in xy for z in zz}, 'not simple prism', key)
        return MultiPoint(sorted(xy)).convex_hull, zz

    ducts = sorted(k for k, p in by.items() if p.is_a('IfcDuctSegment'))
    solids = {k: prism(k) for k in ducts + hosts}
    pairs = [(i,k) for i,k in itertools.combinations(ducts,2) if byid[i]['sys'] != byid[k]['sys']]
    inter = []
    for a, b in pairs + list(itertools.product(ducts, hosts)):
        (poly, (low, high)), (other, (lo, hi)) = solids[a], solids[b]
        bottom, top = max(lo,low), min(hi,high)
        if bottom >= top:
            continue
        clipped = poly.intersection(other)
        if clipped.area <= 1e-6:
            continue
        inter.append(dict(tags=[a,b], guids=[by[a].GlobalId, by[b].GlobalId],
                          volume_mm3=round(clipped.area * (top-bottom), 1),
                          centroid_mm=[round(clipped.centroid.x, 2),
                                       round(clipped.centroid.y, 2), (bottom+top)/2],
                          overlap_z_mm=[bottom, top],
                          kind='duct_header' if b in hosts else 'different_duct_systems'))
    inter.sort(key=lambda r: (r['kind'], -r['volume_mm3'], r['tags']))
    for index, issue in enumerate(inter, 1):
        issue['id'] = f'V{index:02d}'
    core = [r for r in inter if r['kind'] == 'different_duct_systems']
    require(len(core) == 13 and set(core[0]['tags']) == {fa,ea}, 'air clash drift')
    require(all({byid[k]['sys'] for k in issue['tags']} == {'FA','EA'} for issue in core),
            'unexpected other duct systems')
    require(all(set(meshes[by[k].GlobalId]['vertices']) == set(itertools.product(*zip(*bounds[k])))
                for k in (header,fa,ea)), 'axis-aligned boxes required')
    hits = sorted(k for k in byid if min(box_overlap(bounds[k], bounds[header])) >= 1)
    removed_at_header = sorted(d['segment'] for d in removed
                               if min(box_overlap(d['bounds_mm'], bounds[header])) >= 1)
    pair = box_overlap(bounds[fa], bounds[ea])
    require(pair == [185,1980,155] and math.prod(pair) == core[0]['volume_mm3'], 'pair')
    soffit = bounds[header][0][2]
    door_top = bounds['family_entry'][1][2]
    room_top = bounds[header][1][2]
    duct_width = byid[fa]['d']
    require(duct_width == byid[ea]['d'] == 185 and (soffit, door_top, room_top) ==
            (2100,2015,2800), 'section basis')
    reserve = [e for e in data['logical_edges'] if e['a']=='EA-TR-N' or e['b']=='EA-TR-N']
    require(len(reserve) == 1 and reserve[0]['id'] == 'EA-0099'
            and data['nodes']['EA-TR-N']['kind'] == 'J', 'EA hold changed')
    return dict(
        scope='IFC extruded vertical prisms; 1e-6 mm vertex rounding. Positive solid overlap only. '
              'Headers are model proxies. No fittings, insulation, installation tolerance or clearances.',
        ducts=len(ducts), headers=len(hosts), different_system_pairs_checked=len(pairs),
        duct_header_pairs_checked=len(ducts)*len(hosts),
        inter_system_duct_hits=len(core), duct_header_hits=len(inter)-len(core),
        clashes=inter,
        family_entry=dict(host=header, header_mm=bounds[header], door_leaf_top_mm=door_top,
                          segment_aabb_rule='all 3 overlap extents >= 1 mm; may include partial runs',
                          pre_cleanup_segment_hits=len(hits)+len(removed_at_header),
                          removed_segment_hits=removed_at_header, remaining_segment_hits=hits,
                          duct_intersection_xyz_mm=pair, duct_intersection_mm3=math.prod(pair),
                          overlap_in_header_xyz_mm=[pair[0], box_overlap(bounds[fa], bounds[header])[1],
                                                    pair[2]],
                          available_over_leaf_mm=soffit-door_top,
                          straight_same_section_shortfall_mm=duct_width-(soffit-door_top),
                          minimum_underside_if_touching_header_mm=soffit-duct_width,
                          width_with_internal_30mm_only_mm=2*duct_width+30,
                          no_structural_opening_assumed=True,
                          release='HOLD: no straight 185 mm route in the unmodified above-leaf band.'),
        ea_hold=dict(id='EA-0099.1', length_mm=byid['EA-0099.1']['length'],
                     status='Kept: EA-TR-N is a requested junction, not an identified air terminal. '
                            'Verify intent; no independent extract flow assigned.'))


def verify_geometry(before, after, drops):
    # All retained STEP placements, profiles, solids and shape references were checked above.
    # Independently retessellate all retained products and compare every vertex to 1e-6 mm.
    prior = mesh_data(before)
    now = mesh_data(after)
    dropped = {d[k] for d in drops for k in ('node_guid','segment_guid')}
    require(prior.keys() - now.keys() == dropped and not now.keys() - prior.keys(),
            'unexpected product loss/addition')
    require(all(prior[k] == row for k, row in now.items()), 'retained mesh changed')
    for d in drops:
        d['bounds_mm'] = prior[d['segment_guid']]['bounds']
    tags = by_tag(after)
    protected = {k: dict(guid=tags[k].GlobalId, bounds_mm=now[tags[k].GlobalId]['bounds'])
                 for k in HOLD_TAGS}
    return now, protected


def build(repo, dest):
    sources = [repo/k for k in SOURCE]
    for p, digest in zip(sources, SOURCE.values()):
        require(sha(p.read_bytes()) == digest, 'frozen source changed', p)
    raw = json.loads(sources[1].read_text(encoding='utf-8'))
    data, drops, changes, mixed = plan(raw)
    old_paths, paths = topology(raw), topology(data)
    require(old_paths == paths, 'a logical/physical path changed')
    used = {arc[1:] for p in paths['logical_paths'].values() for arc in p}
    require(used == {e['id'] for e in data['edges']}, 'unused edge remains or missing edge')
    require(not used.intersection(d['edge'] for d in drops), 'logical route traverses cut')
    model = ifc.open(sources[0])
    erased, allowed = revise(model, drops, changes)
    model.write(str(dest/MODEL))
    dump(dest/DATA, data)
    del model
    raw2 = json.loads((dest/DATA).read_text(encoding='utf-8'))
    require(raw2 == data, 'coordination JSON round trip')
    before, after = ifc.open(sources[0]), ifc.open(dest/MODEL)
    delta = compare_step(before, after, erased, allowed)
    old, new = audit(before, raw), audit(after, raw2)
    print('Verified STEP, attributed routes and all ports.', flush=True)
    mesh, protected = verify_geometry(before, after, drops)
    checks = interfaces(after, raw2, mesh, drops)
    print('Retained geometry unchanged; running IFC4 EXPRESS.', flush=True)
    log = validator.json_logger()
    validator.validate(after, log, express_rules=True)
    require(not log.statements, 'IFC4 EXPRESS', log.statements[:2])
    # Store compact signed mapping for every requested point-to-point path.
    external = dict(inputs=SOURCE, outputs={k:sha((dest/k).read_bytes()) for k in (MODEL,DATA)},
                    status='D01 coordination derivative only. HOLD for installation.',
                    schema=after.schema, express_findings=len(log.statements),
                    before=old, after=new, step_delta=delta, retained_meshes_equal=len(mesh),
                    protected=protected, removed=drops, removed_total_mm=sum(d['length_mm'] for d in drops),
                    reclassified=changes, mixed_carrier_envelopes_to_verify=mixed,
                    same_logical_and_root_paths=True, physical_carrier_roots=len(paths['physical_roots']),
                    root_to_requested_carrier_destinations=len(paths['root_routes']),
                    directed_logical_count=len(paths['logical_paths'])-len(paths['requires_reverse']),
                    logical_reverse_steps_required=paths['requires_reverse'],
                    signed_path_key='+ follows the carrier reference; - traverses it backwards. '
                                    'This is not a conductor path, control assignment or flow result.',
                    signed_physical_edges_by_logical_id=paths['logical_paths'],
                    connected_components_per_system=paths['components'],
                    hvac=checks,
                    field_holds=[
                        'Do not cut door heads, slabs, walls or the facade. Verify as-built openings.',
                        'Physical carriers are not wiring: no wire pull, no shared power/control '
                        'box or conduit by default. Verify co-located risers, bypassed control '
                        'group boxes, reserve interfaces, separation and point-to-point wiring.',
                        'Mixed carrier envelopes are not reducer selections. Confirm actual fittings, '
                        'turning radii, capacity and maintenance access.',
                        'Do not size equipment, claim airflow, select breakers or issue this as construction data.'])
    dump(dest/'review.json', external)
    return external


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path('.'))
    parser.add_argument('--out', type=Path, help='write a verified new set; otherwise compare in place')
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    if args.out:
        args.out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent if args.out else None) as td:
        staging = Path(td)
        result = build(args.repo.resolve(), staging)
        for filename in (MODEL, DATA, 'review.json'):
            if args.out:
                (args.out/filename).write_bytes((staging/filename).read_bytes())
            else:
                require((here/filename).read_bytes() == (staging/filename).read_bytes(),
                        'replay mismatch', filename)
    print('D01 verified:', result['outputs'], flush=True)


if __name__ == '__main__':
    main()
