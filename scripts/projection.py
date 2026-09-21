"""Deterministic component orthographic snapshot of the current Blender scene.

No raster sampling and no rendering. Uses evaluated mesh silhouettes per component,
not a hidden-line architectural cut. Hashes bind the snapshot to geometry sources.
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ('data/layout.json', 'data/style3d.json', 'scripts/build_3d.py',
           'scripts/model_config.py', 'scripts/cabinetry.py', 'scripts/details_3d.py',
           'scripts/projection.py', 'scripts/bed_geometry.py', 'scripts/wardrobe_geometry.py')


def classify(name, owner, collections, config, z_min):
    """One exhaustive semantic rule set; unknown meshes remain visible in details.

    Suffixes here are the builders' component vocabulary, not a drawing whitelist.
    Every mesh receives a disposition, including non-plan architectural meshes.
    """
    group = set(collections)
    reason = ''
    if group & {'Clearance_Envelopes', 'Candidate_Equipment'}:
        category, level, reason = 'verification', 'verification', '核验包络／未采用候选，不作为当前实体'
    elif group & {'Floors', 'Floor_Finish', 'Thresholds', 'Walls', 'Ceilings', 'Architecture'} or re.fullmatch(r'.+_floor_\d+', name):
        category, level, reason = 'architecture', 'verification', '墙体由layout平面表达；地面与顶棚仅供模型核验'
    elif name in config['doors']:
        category, level = 'door_leaf', 'general'
    elif owner in config['doors'] or group & {'Door_Frames', 'Openings', 'Headers_Concept'}:
        category, level = 'opening_frame', 'general'
        if z_min >= 2000:
            level = 'overhead'
    elif name.startswith('accessory_'):
        category, level = 'accessory', 'detail'
    elif name in {'hood','hood_flue','kitchen_upper0','kitchen_upper1','kitchen_upper2','kitchen_upper3'}:
        category, level = 'overhead', 'overhead'
    elif name=='purifier':
        category, level = 'hardware_fixture', 'detail'
    elif group & {'HVAC', 'Lighting'} or z_min >= 2000:
        category, level = 'overhead', 'overhead'
    elif owner in config['furniture']:
        # Exact component tokens issued by the current generators.
        suffix = name[len(owner)+1:] if name.startswith(owner+'_') else name
        tokens = re.sub(r'\d+(?:\.\d+)?', '', suffix).split('_')
        if set(tokens) & {'leg', 'support', 'beam', 'shelf', 'rail', 'divider', 'backing', 'side'}:
            category, level = 'internal_support', 'detail'
        elif set(tokens) & {'drawer', 'pull', 'recess', 'tap', 'spout', 'rim', 'bowl', 'wall', 'vent'}:
            category, level = 'hardware_fixture', 'detail'
        else:
            category, level = 'furniture_surface', 'general'
    else:
        category, level = 'equipment', 'general'
    if owner in config['furniture'] and config['furniture'][owner]['room']=='Candidate_Equipment':
        category, level, reason = 'verification', 'verification', '未采用设备候选，仅供核验'
    return {'category': category, 'level': level, 'reason': reason,
            'line_style': 'dashed' if level in ('detail', 'overhead') else 'solid'}


def source_hashes():
    return {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in SOURCES}


def hull(points):
    points = sorted(set(points))
    def cross(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    if len(points) < 3:
        return points
    lower, upper = [], []
    for p in points:
        while len(lower) > 1 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(points):
        while len(upper) > 1 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def export_snapshot(config, write=True):
    import bpy
    scene = bpy.context.scene
    original_frame = scene.frame_current
    scene.frame_set(1)
    hidden = {c.name: c.hide_viewport for c in bpy.data.collections}
    for c in bpy.data.collections:
        c.hide_viewport = False
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    items = []
    for obj in sorted(scene.objects, key=lambda o: o.name):
        if obj.type != 'MESH':
            continue
        owner = obj
        while owner.parent:
            owner = owner.parent
        eo = obj.evaluated_get(dg)
        mesh = eo.to_mesh()
        points = [eo.matrix_world @ v.co for v in mesh.vertices]
        polygon = [list(p) for p in hull([(round(p.x*1000, 3), round(p.y*1000, 3)) for p in points])]
        if len(polygon) >= 3:
            collections = sorted(c.name for c in obj.users_collection)
            z_min = round(min(p.z for p in points)*1000, 3)
            semantic = classify(obj.name, owner.name, collections, config, z_min)
            # Associate unparented opening parts with their declared opening.
            assembly = owner.name
            if owner.name in config['doors']:
                assembly = config['doors'][owner.name]['opening']
            for key in sorted(config['openings'], key=len, reverse=True):
                if obj.name.startswith(key+'_') and owner.name not in config['doors'] and owner.name not in config['furniture']:
                    assembly = key
                    break
            items.append({'name': obj.name, 'owner': owner.name, 'assembly': assembly,
                          'collections': collections, **semantic, 'polygon_mm': polygon,
                          'elevation_xz_mm': [list(p) for p in hull([(round(p.x*1000,3),round(p.z*1000,3)) for p in points])],
                          'elevation_yz_mm': [list(p) for p in hull([(round(p.y*1000,3),round(p.z*1000,3)) for p in points])],
                          'z_min_mm': round(min(p.z for p in points)*1000, 3),
                          'z_max_mm': round(max(p.z for p in points)*1000, 3),
                          'material': obj.data.materials[0].name if obj.data.materials else ''})
        eo.to_mesh_clear()
    scene.frame_set(90)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    for item in items:
        eo = bpy.data.objects[item['name']].evaluated_get(dg)
        mesh = eo.to_mesh()
        points = [eo.matrix_world @ v.co for v in mesh.vertices]
        item['open_polygon_mm'] = [list(p) for p in hull([(round(p.x*1000,3),round(p.y*1000,3)) for p in points])]
        item['moving'] = item['open_polygon_mm'] != item['polygon_mm']
        eo.to_mesh_clear()
    scene.frame_set(original_frame)
    for name, value in hidden.items():
        bpy.data.collections[name].hide_viewport = value
    result = {'revision': config['revision'], 'layout_sha256': config['layout_sha256'],
              'sources': source_hashes(), 'frame': 1, 'open_frame': 90, 'schema': 2, 'units': 'mm',
              'method': 'Evaluated per-component XY convex silhouettes; internal components included; not hidden-line removal or construction drawing.',
              'components': items}
    if write:
        (ROOT/'model/projection_snapshot.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return result


def load_snapshot():
    path = ROOT/'model/projection_snapshot.json'
    if not path.exists():
        raise RuntimeError('先运行 build_3d.py 生成当前模型投影快照；不允许使用旧模型。')
    snapshot = json.loads(path.read_text(encoding='utf-8'))
    if snapshot['sources'] != source_hashes():
        raise RuntimeError('模型投影已过期：布局或三维生成工具改变，须先重建三维。')
    return snapshot
