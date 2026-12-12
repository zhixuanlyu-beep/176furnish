"""176furnish R10.5 → IFC4 reference geometry, no edits to upstream, no RVT claim.
The two design inputs are layout.json (mm) and style3d.json (m for heights).
The fixed detail rules mirror the named R10.5 scripts documented in README.md.
"""
from pathlib import Path
from collections import defaultdict
import argparse
import hashlib
import json
import uuid

import ifcopenshell as ifc
import shapely as geom
from shapely.geometry.polygon import orient

HERE = Path(__file__).resolve().parent
SOURCE = 'b488a214c7655681e50efed061445afb90de3705'
CANONICAL = {
    'layout.json': '510abe1f86205bb0cbfde16ef0d59ffafd1b614ad829c0023bb6cc1336a77b5d',
    'style3d.json': 'a6ffeb1911e04e453bbf9150d600952fdaf9f848ddf253c01e0ba9cd32d10048',
}
LABEL = dict(Bedroom_A='主卧', Bath_A='主卫', Bedroom_B='儿童房', Study='家庭厅',
             Hall='玄关及走道', Bath_Public='客卫', Kitchen='厨房', Living='客厅',
             C_Prep_Dining='备餐及餐区', Bedroom_D='客房', Balcony_A='阳台 A', Balcony_B='洗烘阳台')


def inputs(path):
    for name, digest in CANONICAL.items():
        data = json.loads((path/name).read_bytes())
        enc = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        if hashlib.sha256(enc.encode()).hexdigest() != digest:
            raise ValueError(f'{name} is not the pinned R10.5 input. Review geometry rules first.')
        yield data


def rect(b):
    x, y, w, d = b
    assert w > 0 and d > 0
    return geom.box(x, y, x+w, y+d)


def solids(shape):
    if shape.is_empty:
        return []
    parts = [shape] if shape.geom_type == 'Polygon' else list(shape.geoms)
    assert all(p.geom_type == 'Polygon' and p.is_valid and not p.interiors for p in parts)
    return sorted(parts, key=lambda p: p.bounds)


def prism(b, z, h, mat):
    return (rect(b) if isinstance(b, (tuple, list)) else b, z, h, mat)


def guid(key):
    return ifc.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL, '176furnish/revit-ref/'+key).hex)


class Model:
    def __init__(self, style, seats):
        self.f = f = ifc.file(schema='IFC4')
        self.make = make = f.create_entity
        self.filename = f'176furnish-R105-{seats}p.ifc'
        hdr = f.header.file_name
        hdr.name = self.filename
        hdr.time_stamp = '2026-12-13T00:00:00+08:00'  # fixed release marker, not execution time
        hdr.author = ('176furnish',)
        hdr.organization = ('176furnish',)
        hdr.originating_system = '176furnish R10.5 concept coordination'
        f.header.file_description.description = ('176furnish design reference, not for construction',)
        self.up = make('IfcDirection', (0., 0., 1.))
        self.east = make('IfcDirection', (1., 0., 0.))
        self.ctx = make('IfcGeometricRepresentationContext', ContextType='Model',
                        CoordinateSpaceDimension=3, Precision=1.e-5,
                        WorldCoordinateSystem=self.axis(0, 0, 0))
        self.body = make('IfcGeometricRepresentationSubContext', 'Body', 'Model',
                         None, None, None, None, self.ctx, None, 'MODEL_VIEW', None)
        units = make('IfcUnitAssignment', [
            make('IfcSIUnit', None, t+'UNIT', p, n)
            for t, p, n in (('LENGTH','MILLI','METRE'), ('AREA',None,'SQUARE_METRE'),
                            ('VOLUME',None,'CUBIC_METRE'), ('PLANEANGLE',None,'RADIAN'))])
        parent = make('IfcProject', GlobalId=guid('project'), Name=f'176furnish R10.5 | {seats}p',
                      Description='Concept only. X east, Y north. No survey reference.',
                      RepresentationContexts=[self.ctx], UnitsInContext=units)
        placement = None
        for entity, title in [('IfcSite','Local origin'), ('IfcBuilding','176furnish'),
                              ('IfcBuildingStorey','L01')]:
            placement = make('IfcLocalPlacement', placement, self.axis(0, 0, 0))
            obj = make(entity, GlobalId=guid(entity), Name=title,
                       ObjectPlacement=placement, CompositionType='ELEMENT')
            self.aggregate(parent, [obj])
            parent = obj
        self.storey = parent
        self.storey.Elevation = 0.
        self.elements = []
        self.spaces = []
        self.styles = {}
        self.materials = defaultdict(list)
        self.names = set()
        self.metrics = {}
        self.colours = dict(style['materials'], zone=[.74,.87,.91,.07])

    def aggregate(self, owner, children):
        self.make('IfcRelAggregates', GlobalId=guid('parts/'+owner.GlobalId),
                  RelatingObject=owner, RelatedObjects=children)

    def pt(self, *coords):
        return self.make('IfcCartesianPoint', tuple(map(float,coords)))

    def axis(self, x, y, z):
        return self.make('IfcAxis2Placement3D',self.pt(x,y,z),self.up,self.east)

    def style(self, name):
        if name not in self.styles:
            r,g,b,a = self.colours[name]
            col = self.make('IfcColourRgb', name, float(r), float(g), float(b))
            sh = self.make('IfcSurfaceStyleShading',col,float(1-a))
            self.styles[name] = self.make('IfcSurfaceStyle',name,'BOTH',[sh])
        return self.styles[name]

    def sweep(self, part, base):
        shape,z,h,mat = part
        x0,y0,z0 = base
        shape = orient(shape.simplify(0), sign=1.)
        assert shape.area > 0 and shape.is_valid and not shape.interiors and h > 0
        points = [self.pt(x-x0, y-y0) for x,y in list(shape.exterior.coords)[:-1]]
        curve = self.make('IfcPolyline', points + [points[0]])
        profile = self.make('IfcArbitraryClosedProfileDef','AREA',None,curve)
        obj = self.make('IfcExtrudedAreaSolid',profile,self.axis(0,0,z-z0),self.up,float(h))
        self.make('IfcStyledItem',obj,[self.style(mat)],mat)
        return obj

    def product(self, cls, name, kind, parts, path, *, props=None, note='', **kwargs):
        assert name not in self.names and parts
        self.names.add(name)
        base = (min(p.bounds[0] for p,*_ in parts),min(p.bounds[1] for p,*_ in parts),
                min(z for _,z,*_ in parts))
        rep = self.make('IfcShapeRepresentation',self.body,'Body','SweptSolid',
                        [self.sweep(p,base) for p in parts])
        shape = self.make('IfcProductDefinitionShape',None,None,[rep])
        loc = self.make('IfcLocalPlacement',self.storey.ObjectPlacement,self.axis(*base))
        if cls != 'IfcSpace':
            kwargs['Tag'] = name
        obj = self.make(cls,GlobalId=guid('obj/'+name),Name=name,ObjectType=kind,
                        Description=note or 'Concept reference only; not surveyed or fabrication-ready.',
                        ObjectPlacement=loc,Representation=shape,**kwargs)
        if cls == 'IfcSpace':
            self.spaces.append(obj)
        else:
            self.elements.append(obj)
            by_volume = defaultdict(float)
            for p,z,h,mat in parts:
                by_volume[mat] += p.area*h
            self.materials[max(by_volume,key=by_volume.get)].append(obj)
        values = dict(Source=path, Revision='R10.5', Status='Concept / verify on site', **(props or {}))
        properties = []
        for key,value in values.items():
            if isinstance(value,str):
                attr = self.make('IfcText',value)
            elif key.endswith('_m2'):
                attr = self.make('IfcAreaMeasure',float(value))
            elif key.endswith('_mm'):
                attr = self.make('IfcLengthMeasure',float(value))
            else:
                attr = self.make('IfcReal',float(value))
            properties.append(self.make('IfcPropertySingleValue',key,None,attr,None))
        pset = self.make('IfcPropertySet', GlobalId=guid('pset/'+name),
                         Name='R105_Reference', HasProperties=properties)
        self.make('IfcRelDefinesByProperties', GlobalId=guid('rel/'+name),
                  RelatedObjects=[obj], RelatingPropertyDefinition=pset)
        return obj

    def write(self, out):
        self.aggregate(self.storey, self.spaces)
        self.make('IfcRelContainedInSpatialStructure', GlobalId=guid('containment'),
                  RelatedElements=self.elements, RelatingStructure=self.storey)
        for name, items in self.materials.items():
            mat = self.make('IfcMaterial',Name='R105_'+name,Description='Concept colour group only')
            self.make('IfcRelAssociatesMaterial',GlobalId=guid('mat/'+name),
                      RelatedObjects=items,RelatingMaterial=mat)
        self.f.write(str(out/self.filename))


def architecture(model, layout, style):
    H = style['defaults']['wall_height']*1000
    DH = style['defaults']['door_height']*1000
    P = model.product
    proxy = 'IfcBuildingElementProxy'
    white = 'warm_white'
    walls = geom.Polygon()
    for name,b in sorted(layout['walls'].items(),key=lambda kv:(-max(kv[1][2:]),kv[0])):
        raw = rect(b)
        shape = raw - walls
        walls = walls | raw
        P('IfcWall',name,'ConceptWall',[prism(p,0,H,white) for p in solids(shape)],'walls/'+name,
          props=dict(SourceBoxXYWD=json.dumps(b), ClippedJoin_m2=(raw.area-shape.area)/1e6,
                     PlanArea_m2=shape.area/1e6, Height_mm=H), PredefinedType='NOTDEFINED')
    blocked = walls
    thresholds = []
    for name,op in layout['openings'].items():
        kind,b = op['kind'],op['box']
        x,y,w,d = b
        path = 'openings/'+name
        if kind in ('door','double_glass_door','connected','removed_door'):
            thresholds.append(rect(b))
            # R10.5 scripts/model_config.py: only this connected opening has a specified head.
            if kind not in ('connected','removed_door') or name=='balconyA_connection':
                P(proxy,name+'_header','DoorHeadConcept',[prism(b,DH,H-DH,white)],path,
                  props=dict(Bottom_mm=DH,Top_mm=H),PredefinedType='ELEMENT')
            if kind in ('connected','removed_door'):
                continue
            leaves = {k:v for k,v in layout['doors'].items() if v['opening']==name}
            mat = 'glass' if kind=='double_glass_door' else 'oak'
            # Per model_config.py the rough head is 2100; leaves 2000 above 15 mm.
            parts = [prism(leaf['closed_box'],15,2000,mat) for leaf in leaves.values()]
            props = dict(RoughWidth_mm=max(w,d),RoughHeight_mm=DH,RoughXYWD=json.dumps(b),
                         LeafIds=' / '.join(leaves),LeafHeight_mm=2000,LeafBase_mm=15,
                         Motion='closed; open bounds stored, not simultaneous',
                         OpenXYWD=json.dumps([o['open_box'] for o in leaves.values()]))
            if name=='A_door':
                props['Handing']='East hinge; hardware and frame need field verification'
            if name=='bath_door':
                props['Handing']='Surface-mounted slider; parks west'
            P('IfcDoor',name,kind,parts,path,props=props,PredefinedType='DOOR',
              note='Closed leaves only. Rough opening dimensions are not clear widths.')
            continue
        bay = kind.startswith('bay')
        assert bay or kind=='window'
        blocked = blocked | rect(b)
        sill = 1000*style['defaults']['bay_sill' if bay else 'window_sill']
        h = 1000*style['defaults']['bay_height' if bay else 'window_height']
        P(proxy,name+'_sill','WindowSillConcept',[prism(b,0,sill,'stone' if bay else white)],
          path,props=dict(Height_mm=sill),PredefinedType='ELEMENT')
        P(proxy,name+'_header','WindowHeadConcept',[prism(b,sill+h,H-sill-h,white)],path,
          props=dict(Bottom_mm=sill+h),PredefinedType='ELEMENT')
        # 40 mm frame envelopes on the same centrelines as build_3d.py. Union bay corners.
        faces = ([x+w-50,y,50,d],[x,y,w,50],[x,y+d-50,w,50]) if kind=='bay_east' else (
                 ([x,y,w,50],[x,y,50,d],[x+w-50,y,50,d]) if kind=='bay_south' else (b,))
        panes = []
        for a,c,u,v in faces:
            panes.append(rect([a,c+(v-40)/2,u,40] if u>v else [a+(u-40)/2,c,40,v]))
        shape = geom.union_all(panes)
        P('IfcWindow',name,kind,[prism(p,sill,h,'glass') for p in solids(shape)],path,
          props=dict(Sill_mm=sill,WindowHeight_mm=h,SourceXYWD=json.dumps(b),Faces=len(panes)),
          PredefinedType='WINDOW',OverallHeight=float(h),OverallWidth=float(max(w,d)),
          note='Concept frame and glass envelope, not a measured aperture or product.')
    # Physical concept plates reproduce model per-room geometry. Unlike room areas they can
    # extend under a sill or wall. They are not structural floor or finish quantities.
    plates = []
    for name, boxes in layout['rooms'].items():
        raw = geom.union_all([rect(b) for b in boxes])
        plates.append(raw)
        for i,shape in enumerate(solids(raw),start=1):
            name_p = f'{name}_{i}' if name=='Hall' else name
            path = 'rooms/'+name
            mat = 'stone' if name.startswith(('Bath','Kitchen','Balcony')) else 'oak'
            P('IfcSlab',name_p+'_floor','ReferenceFloor',[prism(shape,-120,120,mat)],
              path,PredefinedType='FLOOR')
            P('IfcCovering',name_p+'_ceiling','ReferenceCeiling',[prism(shape,H,120,white)],
              path,PredefinedType='CEILING')
            zone = shape - blocked
            assert len(solids(zone))==1
            P('IfcSpace',name_p,'ProgramZone',[prism(zone,0,H,'zone')],path,
              LongName=LABEL[name]+(f' {i}' if name=='Hall' else ''),CompositionType='ELEMENT',
              PredefinedType='SPACE',ElevationWithFlooring=0.,
              props=dict(SourceRoom=name,RawArea_m2=shape.area/1e6,
                         ConceptArea_m2=zone.area/1e6, Deduct_m2=(shape.area-zone.area)/1e6),
              note='Source room mask less wall and sill footprints. Not a survey or legal area.')
    # details_3d.py family_continuous_floor. Include the strip once, removing overlaps.
    thresholds.append(rect([-3410,2724,3930,120]))
    extras = geom.union_all(thresholds) - geom.union_all(plates)
    for i,shape in enumerate(solids(extras),start=1):
        P('IfcSlab',f'Threshold_{i:02d}','ThresholdInfill',[prism(shape,-120,120,'oak')],
          'openings + details_3d.py',PredefinedType='FLOOR')
    # Top infill above the shoe cabinet is not part of the 2400 mm of storage.
    top,end = layout['shoe_storage']['ceiling_infill']
    P(proxy,'shoe_infill','CabinetInfill',[prism(layout['furniture']['shoe']['box'],top,end-top,white)],
      'shoe_storage/ceiling_infill',PredefinedType='ELEMENT')


def furniture(model, layout, style, seats, c01=False):
    types = {
        'chair':('IfcFurniture','CHAIR'), 'table':('IfcFurniture','TABLE'),
        'bed':('IfcFurniture','BED'), 'sofa':('IfcFurniture','SOFA'),
        'shelf':('IfcFurniture','SHELF'), 'basin':('IfcSanitaryTerminal','WASHHANDBASIN'),
        'wc':('IfcSanitaryTerminal','TOILETPAN'), 'shower':('IfcSanitaryTerminal','SHOWER'),
        'fridge':('IfcElectricAppliance','REFRIGERATOR'), 'laundry':('IfcElectricAppliance','USERDEFINED'),
        'screen':('IfcAudioVisualAppliance','USERDEFINED'), 'floor_lamp':('IfcLightFixture','USERDEFINED'),
    }
    for name, obj in layout['furniture'].items():
        room,kind,b = obj['room'],obj['kind'],obj['box']
        if room.startswith('Dining_') and room != f'Dining_{seats}':
            continue
        assert not obj.get('rotation_degrees')
        entity,pre = types.get(kind,('IfcFurniture','USERDEFINED'))
        if name in ('desk','child_desk'):
            pre = 'DESK'
        mat = style['furniture_materials'].get(name,'oak')
        x,y,w,d = b
        z,h = obj['z'],obj['height']
        parts = []
        def put(box,low,height,material=mat):
            parts.append(prism(box,low,height,material))
        def legs(top):
            for xx in (x+70,x+w-110):
                for yy in (y+70,y+d-110):
                    put([xx,yy,40,40],30,top-30,'walnut')
        props = dict(SourceRoom=room,SourceKind=kind,SourceX_mm=x,SourceY_mm=y,
                     SourceWidth_mm=w,SourceDepth_mm=d,SourceZ_mm=z,SourceHeight_mm=h)
        for k in ('head_direction','front','facing','status','entry_gap_mm','under_table_clear_height_mm',
                  'seat_height_mm','mattress_top_mm'):
            if k in obj:
                props['Reference_'+k]=obj[k]
        if c01 and name=='child_chair':
            # C01 changes the stored pose only. Never write through to layout.json.
            assert [x,y,w,d]==[3376,2994,500,500] and room=='Bedroom_B'
            x -= 20
            b = [x,y,w,d]
            props.update(Option='C01', TuckedOffsetX_mm=-20, TuckedX_mm=x,
                         TuckedCentreX_mm=x+w/2, TuckedCentreY_mm=y+d/2,
                         Coordination='Stored pose only; operating poses not amended or cleared.')
        if kind == 'table':
            put(b,h-45,45)
            if name.startswith('table'):
                # Centre cross-beam; butt the two posts to its underside.
                for xx in (x+15,x+w-85):
                    put([xx,y+d/2-60,70,120],30,650)
                put([x+15,y+d/2-60,w-30,120],680,25)
            else:
                legs(h-45)
        elif kind == 'chair':
            level,thick = obj['seat_height_mm'],obj['seat_thickness_mm']
            put(b,level-thick,thick)
            legs(level-thick)
            s = obj['back_thickness_mm']
            back = {'north':[x,y,w,s], 'south':[x,y+d-s,w,s],
                    'west':[x+w-s,y,s,d], 'east':[x,y,s,d]}[obj['facing']]
            put(back,obj['back_bottom_mm'],h-obj['back_bottom_mm'],'walnut')
        elif kind == 'bed':
            # Keep the envelope and orientation; avoid a second solid through the mattress.
            level = obj['mattress_top_mm']
            put(b,100,200,'walnut')
            put(b,300,level-300,'linen')
            head = {'north':[x,y+d-80,w,80], 'west':[x,y,80,d]}[obj['head_direction']]
            put(head,level,h-level,'walnut')
        elif kind=='sofa':
            put(b,120,220)
            put([x,y,200,d],340,h-340)
            for yy in (y,y+d-220):
                put([x+200,yy,w-200,220],340,340)
            for j in range(3):
                put([x+200,y+240+j*(d-480)/3,w-240,(d-480)/3-25],340,160)
        elif name=='shoe':
            # Recess at the actual niche levels, not a full solid.
            spec = layout['shoe_storage']
            a,c = spec['niche']
            t = spec['side_panel_mm']
            back = spec['backing_allowance_mm']
            put(b,0,a)
            put(b,c,h-c)
            for xx in (x,x+w-t):
                put([xx,y,t,d],a,c-a)
            put([x+t,y+d-back,w-2*t,back],a,c-a)
        elif name=='tower':
            # Split the mass around the two concept appliance control volumes. No cutout claim.
            zz = 0
            for key,ty in [('combi_steam_oven','ELECTRICCOOKER'),('built_in_microwave','MICROWAVE')]:
                appliance = layout['appliances'][key]
                put(b,zz,appliance['z']-zz)
                model.product('IfcElectricAppliance',key,'EquipmentReservation',
                              [prism(appliance['box'],appliance['z'],appliance['height'],'black')],
                              'appliances/'+key,PredefinedType=ty,props={'SourceRoom':room,'Parent':name},
                              note='Reservation only; not a confirmed appliance body or cutout.')
                zz = appliance['z']+appliance['height']
            put(b,zz,h-zz)
        elif name in ('island','sink'):
            # R10.5 details_3d.py concept bowl; all four ribs butt without volume overlap.
            ib = layout['appliances']['island_sink']['box'] if name=='island' else [3340,2240,480,360]
            l,t,ww,dd = ib
            l += 18; t += 18; ww -= 36; dd -= 36
            put(b,0,h-180)
            surround = [[x,y,w,t-y],[x,t+dd,w,y+d-t-dd],[x,t,l-x,dd],[l+ww,t,x+w-l-ww,dd]]
            for patch in surround:
                put(patch,h-180,150)
                put(patch,h-30,30,'stone')
            bowl = [prism([l,t,ww,dd],h-175,10,'metal')]
            for q in ([l,t,ww,8],[l,t+dd-8,ww,8],[l,t+8,8,dd-16],[l+ww-8,t+8,8,dd-16]):
                bowl.append(prism(q,h-165,169,'metal'))
            sink = 'island_sink' if name=='island' else 'kitchen_sink'
            model.product('IfcSanitaryTerminal',sink,'SinkConcept',bowl,
                          'appliances/island_sink' if name=='island' else 'details_3d.py/kitchen_sink',
                          PredefinedType='SINK',props={'SourceRoom':room,'Parent':name},
                          note='Bowl geometry study only; no drain or structural penetration assumed.')
        elif kind=='shower':
            gap = obj['entry_gap_mm']
            put(b,10,40,'stone')
            put([x+w-25,y+gap,25,d-gap],50,h-50,'glass')
            props['EntrySide']='East edge, south end'
        elif kind=='basin':
            put(b,100,670,'oak')
            for q in ([x,y,w,40],[x,y+d-40,w,40],[x,y+40,40,d-80],[x+w-40,y+40,40,d-80]):
                put(q,770,h-770,'warm_white')
        elif kind=='wc':
            put([x,y,w,d-150],75,495,'warm_white')
            put([x,y+d-150,w,150],400,h-400,'warm_white')
        elif kind=='floor_lamp':
            put(b,10,50,'black')
            put([x+w/2-12,y+d/2-12,24,24],60,h-360,'metal')
            put(b,h-300,280,'linen')
            props['LightingReference']='Existing movable fixture only; not a photometric model'
        elif kind=='screen':
            put(b,z,h,'black')
            props['State']='Housing only, fabric retracted'
        elif kind=='laundry':
            for zz in (60,920):
                put(b,zz,840,'warm_white')
        else:
            put(b,z,h)
        model.product(entity,name,kind,parts,'furniture/'+name,
                      PredefinedType=pre,props=props,
                      note='Simplified reference. Source dimensions are control envelopes only.')


def build(data, out, seats, c01=False):
    layout,style = inputs(data)
    m = Model(style,seats)
    if c01:
        assert seats==4
        m.filename='176furnish-R105-4p-C01.ifc'
        m.f.header.file_name.name=m.filename
        m.f.by_type('IfcProject')[0].Name='176furnish R10.5 | 4p | C01 tucked chair -20 mm X'
    architecture(m,layout,style)
    furniture(m,layout,style,seats,c01)
    out.mkdir(parents=True,exist_ok=True)
    m.write(out)
    print(f'{m.filename}: {len(m.elements)} elements + {len(m.spaces)} spaces')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source',type=Path,default=HERE/'data',help='directory with layout.json and style3d.json')
    ap.add_argument('--out',type=Path,default=HERE)
    ap.add_argument('--seats',type=int,choices=[4,6],help='default: emit both baselines plus 4p-C01 separately')
    ap.add_argument('--c01',action='store_true',help='emit only 4p + tucked chair X minus 20 mm')
    args = ap.parse_args()
    if args.c01 and args.seats:
        ap.error('Specify either --c01 or --seats, not both.')
    if args.c01:
        build(args.source,args.out,4,c01=True)
        raise SystemExit(0)
    for n in ([args.seats] if args.seats else [4,6]):
        build(args.source,args.out,n)
    if args.seats is None:
        build(args.source,args.out,4,c01=True)
