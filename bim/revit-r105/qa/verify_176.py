#!/usr/bin/env python3
"""Independent, read-only R10.5 -> IFC4 coordination audit. No exporter import.
Usage: python verify_176.py --source PATH/TO/176furnish four.ifc six.ifc --out qa.json
Needs ifcopenshell, numpy, pytest and shapely>=2; JSON output is optional. No Revit runtime.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

import ifcopenshell as ifc
import ifcopenshell.geom
import ifcopenshell.util.unit
import ifcopenshell.util.element
import pytest
import ifcopenshell.validate
import numpy as np
import shapely as g
from shapely.affinity import translate

PIN = "b488a214c7655681e50efed061445afb90de3705"
LAYOUT_SHA = "43d05041bb114d46940afd5bd437956f020de4da9d7da26662963cc46629ba45"
SCENE_SHA = "4b61ac92a15d2954530977e2cd924010a1081bc8cbe4d98d9b30bb08fe083d08"
MM = 0.01                 # Digital coordinate tolerance, never an as-built tolerance
MM2 = 1.0                 # Plan symmetric difference tolerance (mm²)
R = lambda x: round(float(x), 6)


def rect(b):
    x, y, w, d = b
    return g.box(x, y, x+w, y+d)


def union(polys):
    return g.union_all(list(polys))


def read_pinned(path, digest):
    raw = path.read_bytes()
    lf = raw.replace(b'\r\n', b'\n').rstrip(b'\n')
    crlf = lf.replace(b'\n', b'\r\n')
    if digest not in {sha256(crlf+tail).hexdigest() for tail in [b'', b'\r\n']}:
        raise ValueError(f"{path.name}: not the pinned source {PIN} (apart from line endings)")
    return json.loads(raw)


class Expected:
    def __init__(self, root):
        self.d = d = read_pinned(root/'data/layout.json', LAYOUT_SHA)
        self.s = s = read_pinned(root/'model/scene_config.json', SCENE_SHA)
        if d['units'] != 'mm' or d['revision'] != 'R10.5' or s['layout_sha256'] != LAYOUT_SHA:
            raise ValueError('Source unit/revision or 3D baseline mismatch')
        self.h = h = 1000*s['defaults']['wall_height']
        self.walls = {k:rect(v) for k,v in d['walls'].items()}
        self.wall = union(self.walls.values())
        self.doors = defaultdict(list)
        for name, v in d['doors'].items():
            self.doors[v['opening']].append((name, rect(v['closed_box'])))
        self.windows = {}
        self.header = {}
        self.sill = {}
        self.no_fill = {}
        for name, o in d['openings'].items():
            kind, b = o['kind'], o['box']
            if kind == 'window' or kind.startswith('bay'):
                key = 'window' if kind=='window' else 'bay'
                lo = 1000*s['defaults'][key+'_sill']
                hi = lo + 1000*s['defaults'][key+'_height']
                self.sill[name] = (rect(b), 0, lo)
                self.header[name] = (rect(b), hi, h)
                # Reference: scripts/build_3d.py: 40 mm frame centered in each
                # 50 mm return or main opening. Clip the returns at their join.
                x,y,w,d_ = b
                if kind=='window':
                    panel = [[x,y+(d_-40)/2,w,40]] if w>d_ else [[x+(w-40)/2,y,40,d_]]
                elif kind=='bay_east':
                    panel = [[x+w-45,y,40,d_],[x,y+5,w,40],[x,y+d_-45,w,40]]
                else:
                    panel = [[x,y+5,w,40],[x+5,y,40,d_],[x+w-45,y,40,d_]]
                self.windows[name] = (union(map(rect, panel)), lo, hi)
            elif name in self.doors:
                self.header[name] = (rect(b), 1000*s['defaults']['door_height'],h)
            elif 'upper_solid' in s['openings'][name]:
                span = s['openings'][name]['upper_solid']
                self.header[name] = (rect(b),1000*span['bottom'],1000*span['top'])
            else:
                self.no_fill[name] = rect(b)
        self.raw = {k:union(map(rect, bs)) for k,bs in d['rooms'].items()}
        self.ceilings = union(self.raw.values())
        # Separate reference plate scope, per scripts/details_3d.py:48-60, not net room area.
        self.slabs = union([self.ceilings, rect([-3410,2724,3930,120]),
                            *(rect(o['box']) for o in d['openings'].values()
                              if o['kind'] in ('door','double_glass_door','removed_door','connected'))])
        self.rooms = {}
        trim = union([self.wall, *(o[0] for o in self.sill.values())])
        for name, p in self.raw.items():
            q = p - trim
            if name == 'Hall':
                for i, part in enumerate(sorted(q.geoms, key=lambda p:p.bounds[0]),1):
                    self.rooms['Hall_'+str(i)] = part
            else:
                self.rooms[name] = q
        self.clear = union(self.rooms.values())
        envelope = union([self.wall, *self.raw.values(),
                          *(rect(o['box']) for o in d['openings'].values()),
                          rect(d['furniture']['shoe']['box'])])
        self.site_voids = sorted(tuple(R(c) for c in r.bounds) for r in envelope.interiors)

    def facts(self):
        return {
            "revision":"R10.5", "commit":PIN, "layout_sha256":LAYOUT_SHA, "scene_sha256":SCENE_SHA,
            "axes_mm":"+X east / +Y north / +Z up; project origin, not a surveyed grid",
            "raw_room_rectangles":sum(map(len, self.d['rooms'].values())),
            "raw_zone_count":len(self.raw),
            "source_zones_raw_m2":R(sum(p.area for p in self.raw.values())/1e6),
            "trimmed_space_count":len(self.rooms),
            "trimmed_zones_m2":R(self.clear.area/1e6),
            "trimmed_by_zone_m2":{k:R(p.area/1e6) for k,p in self.rooms.items()},
            "wall_records":len(self.walls),
            "wall_union_m2":R(self.wall.area/1e6),
            "deduplicated_wall_overlap_m2":round((sum(p.area for p in self.walls.values())-self.wall.area)/1e6,8),
            "door_openings":len(self.doors), "door_leaves":sum(map(len,self.doors.values())),
            "windows_including_bays":len(self.windows), "sills":len(self.sill), "upper_solids":len(self.header),
            "unassigned_source_plan_patches_xyxy_mm":self.site_voids,
            "open_boundaries_without_upper_solids":sorted(self.no_fill),
        }


class Mesh:
    """Read final world-coordinate triangles, not exporter metadata or local profiles."""
    def __init__(self, settings, product):
        shape = ifc.geom.create_shape(settings, product)
        xyz = np.array(shape.geometry.verts, dtype=float).reshape((-1,3))*1000
        tri = np.array(shape.geometry.faces, dtype=int).reshape((-1,3))
        if not np.isfinite(xyz).all() or not len(tri):
            raise ValueError("empty/non-finite mesh")
        xyz = np.round(xyz, 6)
        verts = xyz[tri]
        delta = verts - xyz[0]
        self.volume = float((np.cross(delta[:,1], delta[:,2])*delta[:,0]).sum()/6)
        self.lo, self.hi = float(xyz[:,2].min()), float(xyz[:,2].max())
        faces = g.polygons(verts[:,:,:2])
        self.xy = union(faces[g.area(faces)>1e-8])
        if self.xy.is_empty or not self.xy.is_valid:
            raise ValueError("invalid projected geometry")
        edges=Counter((int(t[i]),int(t[(i+1)%3])) for t in tri for i in range(3))
        # Independent cross-section reconstruction for vertical prisms. Occupancy
        # changes at horizontal caps. Remove top faces before adding bottoms at the
        # same level, thereby counting solid-to-solid contact as zero penetration.
        normals = np.cross(verts[:,1]-verts[:,0],verts[:,2]-verts[:,0])
        self.orthogonal = bool(np.all((np.abs(normals)>1e-7).sum(axis=1)==1))
        self.layers = []
        levels=sorted(set(xyz[:,2]))
        active = g.GeometryCollection()
        for h,top in zip(levels,levels[1:]):
            at_height=verts[:,0,2]==h
            close=union(faces[at_height & (normals[:,2]>0)])
            start=union(faces[at_height & (normals[:,2]<0)])
            active=(active-close)|start
            if not active.is_empty and active.area>0:
                self.layers.append((float(h),float(top),active))
        self.layer_volume=sum((top-lo)*q.area for lo,top,q in self.layers)
        self.watertight = all(a!=b and n==1 and edges[b,a]==1 for (a,b),n in edges.items())


class Audit:
    def __init__(self, expected, filename, candidate=False):
        self.candidate=candidate
        self.ref = expected
        self.filename=filename
        self.model = ifc.open(str(filename))
        self.errors, self.notes, self.results = [], [], {}
        self.body = {}
        self.entities = {}
        self.ids = {}
        self.checked = 0
        self.hit = set()

    def check(self, ok, label):
        self.checked+=1
        if not ok: self.errors.append(label)

    def footprint(self, name, want, got):
        diff=want.symmetric_difference(got).area
        self.check(diff<=MM2, f"{name}: footprint differs by {diff:.4f} mm²")
        if not got.is_empty and not want.is_empty:
            err=max(abs(a-b) for a,b in zip(got.bounds,want.bounds))
            self.check(err<=MM, f"{name}: XY extent differs by {err:.4f} mm")

    def match(self, name, xy, lo, hi, full=True):
        if name not in self.body:
            self.check(False, f"{name}: missing body")
            return
        self.hit.add(name)
        b=self.body[name]
        self.footprint(name,xy,b.xy)
        self.check(abs(b.lo-lo)<=MM and abs(b.hi-hi)<=MM,
                   f"{name}: z {b.lo:g}..{b.hi:g} instead of {lo:g}..{hi:g} mm")
        if full:
            self.check(abs(b.volume-xy.area*(hi-lo))<=max(1e-7*xy.area*(hi-lo),1.),
                       f"{name}: volume mismatch against expected prism(s)")

    def category(self, target, keys):
        actual = {p.Name for p in self.model.by_type(target)}
        self.check(actual==set(keys),f"{target}: missing {sorted(set(keys)-actual)}, extra {sorted(actual-set(keys))}")

    def mechanics(self):
        m=self.model
        self.check(m.schema=='IFC4', f"schema {m.schema}, need IFC4")
        audit = ifc.validate.json_logger()
        ifc.validate.validate(str(self.filename),audit,express_rules=True)
        self.results["ifcopenshell_validation_messages"]=len(audit.statements)
        if audit.statements:
            self.errors.extend(str(e.get('message',e))[:300] for e in audit.statements[:8])
        for cls in ('IfcProject','IfcSite','IfcBuilding','IfcBuildingStorey'):
            self.check(len(m.by_type(cls))==1, f"expected one {cls}")
        scale=ifc.util.unit.calculate_unit_scale(m)
        self.results["metres_per_model_unit"]=scale
        self.check(abs(scale-0.001)<1e-12, f"length scale {scale}, expected millimetres")
        gids=[p.GlobalId for p in m.by_type("IfcRoot")]
        self.results['unique_global_ids']=len(set(gids))
        self.check(all(not ifc.validate.validate_guid(k) for k in gids) and len(gids)==len(set(gids)), "invalid or repeated GlobalId")
        settings=ifc.geom.settings()
        settings.set("use-world-coords",True)
        stats=Counter()
        for p in m.by_type("IfcProduct"):
            if p.is_a() in {'IfcSite','IfcBuilding','IfcBuildingStorey'}:continue
            stats[p.is_a()]+=1
            key=p.Name
            self.check(bool(key) and key not in self.entities, f"missing/duplicate product Name {key}")
            self.entities[key]=p
            self.ids[key]=p.GlobalId
            if p.is_a('IfcSpace'):
                links=[a.RelatingObject for a in p.Decomposes]
            else:
                links=[a.RelatingStructure for a in p.ContainedInStructure]
            self.check(len(links)==1 and links[0].is_a('IfcBuildingStorey'),f"{key}: storey relationship")
            try: b=Mesh(settings,p)
            except Exception as e:
                self.check(False,f"{key}: cannot resolve Body ({e})"); continue
            self.body[key]=b
            self.check(b.volume>0 and b.hi>b.lo, f"{key}: nonpositive oriented volume/height")
            self.check(b.orthogonal and abs(b.layer_volume-b.volume)<=max(1.,b.volume*1e-7),
                       f"{key}: cap integration and triangulated volume disagree or non-axis-aligned faces")
            self.check(b.watertight, f"{key}: mesh edge not oppositely paired exactly once")
        self.results['body_counts']=dict(sorted(stats.items()))
        self.results['bodies_read']=len(self.body)
        self.results['mesh_oriented_edge_checks']=sum(b.watertight for b in self.body.values())

    def zone(self, label, names, expected):
        footprints=[self.body[k].xy for k in names if k in self.body]
        u=union(footprints)
        overlap=sum(p.area for p in footprints)-u.area
        self.check(abs(overlap)<=MM2,f"{label}: double-counted {overlap:.6f} mm²")
        self.footprint(label,expected,u)
        self.results[label+'_union_m2']=R(u.area/1e6)
        self.results[label+'_overlap_mm2']=R(overlap)

    def architecture(self):
        ref=self.ref
        self.category('IfcWall',ref.walls)
        for k,orig in ref.walls.items():
            if k not in self.body:continue
            b=self.body[k]; self.hit.add(k)
            self.check((b.xy-orig).area<=MM2,f"{k}: beyond source wall bounding rectangle")
            self.check(abs(b.lo)<=MM and abs(b.hi-ref.h)<=MM,f"{k}: wall base/top")
            self.check(abs(b.volume-b.xy.area*ref.h)<=max(1.,1e-7*b.volume),f"{k}: inconsistent wall prism volume")
        self.zone('walls',ref.walls,ref.wall)
        self.category('IfcSpace',ref.rooms)
        for k,p in ref.rooms.items():self.match(k,p,0,ref.h)
        self.zone('space',ref.rooms,ref.clear)
        for cls, lo, hi in [('IfcSlab',-120,0),('IfcCovering',ref.h,ref.h+120)]:
            keys=[p.Name for p in self.model.by_type(cls)]
            for key in keys:
                if key not in self.body: continue
                b=self.body[key]; self.hit.add(key)
                self.check(abs(b.lo-lo)<=MM and abs(b.hi-hi)<=MM, f"{key}: floor/ceiling z")
                self.check(abs(b.volume-b.xy.area*(hi-lo))<=max(1.,1e-7*b.volume),f"{key}: floor/ceiling volume")
            self.zone(cls,keys,ref.slabs if cls=='IfcSlab' else ref.ceilings)
        self.match('shoe_infill',rect(ref.d['furniture']['shoe']['box']),*ref.d['shoe_storage']['ceiling_infill'])
        for key,q in ref.rooms.items():
            if key not in self.entities:continue
            orig = ref.raw[key] if key in ref.raw else rect(ref.d['rooms']['Hall'][int(key[-1])-1])
            vals=ifc.util.element.get_pset(self.entities[key],'R105_Reference') or {}
            for field,val in [('ConceptArea_m2',q.area),('RawArea_m2',orig.area),('Deduct_m2',orig.area-q.area)]:
                self.check(abs(vals.get(field,-999)*1.e6-val)<=MM2,f"{key}: wrong {field}")
        self.category('IfcDoor',ref.doors)
        for name, parts in ref.doors.items():
            v=ref.s['doors'][parts[0][0]]
            self.match(name,union(p for _,p in parts),v['z']*1000,(v['z']+v['height'])*1000)
            if name not in self.entities: continue
            data=ifc.util.element.get_pset(self.entities[name],'R105_Reference') or {}
            boxes=[ref.d['doors'][leaf]['open_box'] for leaf,_ in parts]
            rough=ref.d['openings'][name]['box']
            self.check(json.loads(data.get('OpenXYWD','null'))==boxes,f"{name}: open endpoint metadata")
            self.check(json.loads(data.get('RoughXYWD','null'))==rough,f"{name}: rough footprint metadata")
            self.check(data.get('RoughWidth_mm')==max(rough[2:]) and data.get('RoughHeight_mm')==2100,
                       f"{name}: rough opening size metadata")
            if name in ('A_door','bath_door'):
                token='east' if name=='A_door' else 'west'
                self.check(token in data.get('Handing','').lower(),f"{name}: handing attribute")
        self.category('IfcWindow',ref.windows)
        for k,v in ref.windows.items(): self.match(k,*v)
        # Identify every proxy by final spatial geometry, not a naming convention.
        proxies=[p.Name for p in self.model.by_type('IfcBuildingElementProxy') if p.Name in self.body]
        for kind,group in [('upper',ref.header), ('sill',ref.sill)]:
            for name,(xy,lo,hi) in group.items():
                found=[k for k in proxies if abs(self.body[k].lo-lo)<=MM
                       and abs(self.body[k].hi-hi)<=MM and self.body[k].xy.symmetric_difference(xy).area<=MM2]
                self.check(len(found)==1, f"{name}: expected one {kind}, found {found}")
                if len(found)==1: self.match(found[0],xy,lo,hi)
        for k,p in ref.no_fill.items():
            block=[key for key in proxies if self.body[key].xy.intersection(p).area>MM2]
            self.check(not block, f"{k}: spurious infill proxy {block}")
        self.results["reference_Bath_A_width_depth_mm"]=[1700,1400]
        self.results["door_leaves_geometry"]="closed; rotation/hinge dynamics not inferred"
        self.results["native_host_voids"]=len(self.model.by_type("IfcRelVoidsElement"))

    def furniture(self):
        items=self.ref.d['furniture']
        have4='table4' in self.entities
        have6='table6' in self.entities
        self.check(have4!=have6,"exactly one dining variant required")
        self.seats=4 if have4 else 6
        self.results["dining_seats"]=self.seats
        excluded=10-self.seats
        keep={k:v for k,v in items.items() if not k.startswith((f'table{excluded}',f'chair{excluded}_'))}
        self.check(not set(self.entities).intersection(set(items)-set(keep)),'inactive dining geometry present')
        for k,o in keep.items():
            if k not in self.body:
                self.check(False,f"{k}: missing furnishing");continue
            cls=self.entities[k].is_a()
            expected={'fridge':'IfcElectricAppliance','laundry':'IfcElectricAppliance',
                      'screen':'IfcAudioVisualAppliance','floor_lamp':'IfcLightFixture','basin':'IfcSanitaryTerminal','wc':'IfcSanitaryTerminal',
                      'shower':'IfcSanitaryTerminal'}.get(o['kind'],'IfcFurniture')
            self.check(cls==expected,f"{k}: {cls}, expected {expected}")
            # Layout dimensions describe design envelopes; not all solids extend to the floor.
            bottom={'bed':100,'table':30,'chair':30,'sofa':120,'basin':100,'wc':75,'shower':10,
                    'laundry':60,'floor_lamp':10}.get(o['kind'],o['z'])
            top={'laundry':1760,'floor_lamp':1580}.get(o['kind'],o['z']+o['height'])
            footprint=rect(o['box'])
            if self.candidate and k=='child_chair':
                footprint=translate(footprint,xoff=-20)
                c01=ifc.util.element.get_pset(self.entities[k],'R105_Reference') or {}
                self.check(c01.get('Option')=='C01' and c01.get('TuckedOffsetX_mm')==-20
                           and c01.get('TuckedX_mm')==3356,'C01 proposal is not labelled correctly')
            self.match(k,footprint,bottom,top,full=False)
            data=ifc.util.element.get_pset(self.entities[k],'R105_Reference') or {}
            dim=[data.get('Source'+ax+'_mm') for ax in ('X','Y','Width','Depth','Z','Height')]
            self.check(dim==o['box']+[o['z'],o['height']],f"{k}: declared control envelope mismatch")
            self.check(data.get('SourceRoom')==o['room'] and data.get('SourceKind')==o['kind'],
                       f"{k}: room/kind mismatch")
            if o['kind']=='bed':
                b=self.body[k]
                x,y,w,d=o['box']
                head=union(p for lo,hi,p in b.layers if hi>o['mattress_top_mm']+MM)
                target=rect([x,y,80,d]) if o['head_direction']=='west' else rect([x,y+d-80,w,80])
                self.footprint(k+' headboard',target,head)
        for key in ('combi_steam_oven','built_in_microwave'):
            o=self.ref.d['appliances'][key]
            self.match(key,rect(o['box']),o['z'],o['z']+o['height'])
            self.check(key in self.entities and self.entities[key].is_a('IfcElectricAppliance'),f"{key}: class")
        for key,mask in [('kitchen_sink',[3340,2240,480,360]),
                         ('island_sink',self.ref.d['appliances']['island_sink']['box'])]:
            self.match(key,rect(mask).buffer(-18,join_style='mitre'),675,854,full=False)
            self.check(key in self.entities and self.entities[key].is_a('IfcSanitaryTerminal'),f"{key}: class")
        self.results['active_source_furnishings']=len(keep)
        self.results['unmatched_bodies']=sorted(set(self.body)-self.hit)
        self.check(not self.results['unmatched_bodies'],f"unmatched bodies: {self.results['unmatched_bodies']}")
        # Bounding envelopes are not solids: identify known table/chair plan overlaps, not physical collisions.
        self.results['table_chair_plan_overlap_mm2']={
            a+'/'+b:R(self.body[a].xy.intersection(self.body[b].xy).area)
            for a in keep if a in self.body and keep[a]['kind']=='table'
            for b in keep if b in self.body and keep[b]['kind']=='chair'
            and self.body[a].xy.intersection(self.body[b].xy).area>MM2}

    def intersections(self):
        # Exclude nonphysical program zones. Calculate penetration of the *modeled*
        # closed state; not a check of hardware, omitted objects or swept motions.
        physical=[k for k in self.body if not self.entities[k].is_a('IfcSpace')]
        pairs=0
        hits={}
        for i,k in enumerate(physical):
            a=self.body[k]
            for other in physical[i+1:]:
                b=self.body[other]
                pairs+=1
                if b.lo>=a.hi or a.lo>=b.hi or not a.xy.intersects(b.xy):continue
                v=sum(max(0,min(top,t)-max(lo,z))*q.intersection(r).area
                      for lo,top,q in a.layers for z,t,r in b.layers if lo<t and z<top)
                if v>1.0:hits[k+' / '+other]=R(v)
        self.results['closed_state_physical_pairs']=pairs
        self.results['closed_state_positive_intersections_mm3']=hits
        self.results['physical_overlap_test_passed']=not hits
        benchmark={} if self.candidate else {'child_desk / child_chair':24000.0}
        self.results['reproduces_expected_clash_pattern']=hits==benchmark
        self.check(hits==benchmark, 'Unexpected modeled intersection result: '+str(hits))
        if 'child_desk' not in self.body or 'child_chair' not in self.body:return
        desk,chair=self.body['child_desk'],self.body['child_chair']
        legs=union(poly for lo,hi,poly in desk.layers if lo<350<hi)
        seat=union(poly for lo,hi,poly in chair.layers if lo<350<hi)
        northeast=max(g.get_parts(legs), key=lambda p: p.centroid.x+p.centroid.y)
        back=union(poly for lo,hi,poly in chair.layers if lo<725<hi)
        top=union(poly for lo,hi,poly in desk.layers if lo<725<hi)
        gap=R(northeast.bounds[0]-seat.bounds[2])
        self.results['seat_to_NE_desk_leg_signed_x_gap_mm']=gap
        self.results['back_to_desktop_horizontal_gap_mm']=R(back.distance(top))
        self.check(abs(gap-(10 if self.candidate else -10))<=MM,'seat to NE leg X gap')
        if not self.candidate:return
        self.check(self.seats==4,'C01 applies to 4p')
        # Rigid, axis-aligned candidate chair only: test an explicit two-stage pull
        # (not body/leg clearance). Sweeping each rectangular cap layer includes
        # the full translation between endpoints, not just snapshots.
        obstacles=[(k,self.body[k]) for k in physical if k!='child_chair']
        waypoints=[(0,0),(0,500),(20,500)]
        result=[]
        for (x0,y0),(x1,y1) in zip(waypoints,waypoints[1:]):
            swept=[]
            for lo,hi,poly in chair.layers:
                total=union(g.union(p,translate(p,xoff=x1-x0,yoff=y1-y0)).convex_hull
                            for p in g.get_parts(translate(poly,xoff=x0,yoff=y0)))
                swept.append((lo,hi,total))
            bad={}
            for name,obstacle in obstacles:
                if not obstacle.xy.intersects(union(p for a,b,p in swept)):continue
                v=sum(max(0,min(hi,z1)-max(lo,z0))*p.intersection(q).area
                      for lo,hi,p in swept for z0,z1,q in obstacle.layers if lo<z1 and z0<hi)
                if v>1.0:bad[name]=R(v)
            result.append(dict(displacement_mm=[x1-x0,y1-y0],positive_intersections_mm3=bad))
            self.check(not bad,'C01 staged chair pull: '+str(bad))
        final=translate(chair.xy,xoff=20,yoff=500)
        self.footprint('C01 pull endpoint',rect(self.ref.d['use_zones']['child_pull']['box']),final)
        self.results['staged_rigid_chair_pull']=result

    def run(self):
        self.mechanics()
        self.architecture()
        self.furniture()
        self.results['geometry_and_mapping_passed']=not self.errors
        self.intersections()
        return self.results | dict(file=self.filename.name,sha256=sha256(self.filename.read_bytes()).hexdigest(),
                                   checks=self.checked,errors=self.errors,
                                   passed=not self.errors and self.results['physical_overlap_test_passed'])


def run(root,paths,candidate=None):
    ref = Expected(root)
    audits=[Audit(ref,p) for p in paths]
    models=[a.run() for a in audits]
    cross={}
    if len(audits)==2:
        a,b=audits
        same=a.body.keys() & b.body.keys()
        id_changes=sorted(k for k in same if a.ids[k]!=b.ids[k])
        changed=sorted(k for k in same if a.body[k].xy.symmetric_difference(b.body[k].xy).area>MM2
                       or abs(a.body[k].lo-b.body[k].lo)>MM or abs(a.body[k].hi-b.body[k].hi)>MM
                       or abs(a.body[k].volume-b.body[k].volume)>max(1,1e-7*a.body[k].volume)
                       or a.entities[k].is_a()!=b.entities[k].is_a())
        cross=dict(common_bodies=len(same),changed_product_guids=id_changes,changed_envelopes_or_volumes=changed,
                   passed={a.seats,b.seats}=={4,6} and not id_changes and not changed)
    extra={}
    if candidate:
        base=next((a for a in audits if a.seats==4),None)
        if base is None: raise ValueError('C01 audit requires the original 4p IFC')
        c=Audit(ref,candidate,True)
        report=c.run()
        keys=base.body.keys() & c.body.keys()
        changed=[]
        for k in sorted(keys):
            a,b=base.body[k],c.body[k]
            if len(a.layers)!=len(b.layers) or any(
                    abs(z0-u0)>MM or abs(z1-u1)>MM or p.symmetric_difference(q).area>MM2
                    for (z0,z1,p),(u0,u1,q) in zip(a.layers,b.layers)):
                changed.append(k)
        chair=base.body['child_chair']; correction=c.body['child_chair']
        shifted=(len(chair.layers)==len(correction.layers) and all(
                  abs(z0-u0)<=MM and abs(z1-u1)<=MM and translate(p,xoff=-20).symmetric_difference(q).area<=MM2
                  for (z0,z1,p),(u0,u1,q) in zip(chair.layers,correction.layers)))
        proposal_ok=(base.ids==c.ids and changed==['child_chair'] and shifted and report['passed'])
        extra={'C01':report,'baseline_4p_vs_C01':dict(changed_geometry=changed,
                identical_product_guid_map=base.ids==c.ids,all_chair_layers_shifted_west_20_mm=shifted,passed=proposal_ok)}
    # Deliberately keep source-fidelity status distinct from the uncorrected clash.
    return dict(reproduction_passed=all(not m['errors'] for m in models) and cross.get('passed',True)
                and extra.get('baseline_4p_vs_C01',{}).get('passed',True),
                all_models_collision_free=all(m['physical_overlap_test_passed'] for m in models)
                and extra.get('C01',{}).get('physical_overlap_test_passed',True),
                scope="Independent IFC4 checks of simplified orthogonal bodies only. No Autodesk Revit, as-built, full user-operation or code-compliance validation.",
                **extra,
                versions=dict(python=sys.version.split()[0],ifcopenshell=ifc.version,shapely=g.__version__,numpy=np.__version__,pytest=pytest.__version__),
                tolerance=dict(coordinates_mm=MM,footprint_difference_mm2=MM2,positive_intersection_mm3=1.0),
                source=ref.facts(),models=models,alternative_comparison=cross)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True,type=Path,help='Pinned repository root (data/layout.json, model/scene_config.json)')
    parser.add_argument('files',nargs='+',type=Path,help='One R10.5 IFC or both dining alternatives')
    parser.add_argument('--candidate',type=Path,help='Proposed four-seat C01: tucked child chair west by 20 mm')
    parser.add_argument('--require-clear',action='store_true',help='Exit nonzero even for faithfully reproduced baseline clashes')
    parser.add_argument('--out', type=Path,help='Optional report path (.json)')
    args=parser.parse_args()
    if len(args.files)>2:parser.error("Please supply one or both options, not additional models")
    if args.out and args.out.suffix.lower()!='.json':parser.error("Report output must end in .json")
    if args.out and args.out.resolve() in [(args.source/p).resolve() for p in ('data/layout.json','model/scene_config.json')]:
        parser.error("Report cannot overwrite either input")
    result=run(args.source,args.files,args.candidate)
    value=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    if args.out:args.out.write_text(value,encoding='utf-8')
    print(value,end='')
    return 0 if result['reproduction_passed'] and (not args.require_clear or result['all_models_collision_free']) else 1


if __name__=='__main__':
    raise SystemExit(main())
