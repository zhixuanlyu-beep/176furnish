"""SVG geometry and semantic regression checks, including negative-test support."""
import json
import xml.etree.ElementTree as ET
from collections import defaultdict


def check_drawings(root, layout, snapshot, figures):
    errors=[];seen=defaultdict(set);count=0;maximum=0
    components={c['name']:c for c in snapshot['components']}
    def require(ok,message):
        if not ok:errors.append(message)
    for filename,_ in figures:
        tree=ET.parse(root/'drawings/svg'/filename).getroot()
        for el in tree.iter():
            if el.get('data-motion'):
                door=layout['doors'][el.get('data-door')]
                expected='translation' if door.get('kind')=='sliding' else 'rotation'
                require(el.get('data-motion')==expected,filename+' wrong door motion')
        for group in tree.iter():
            if group.get('data-plan')!='true' and group.get('data-detail')!='true':continue
            x,y,w,h=json.loads(group.get('data-world'));u,v,fw,fh=json.loads(group.get('data-frame'))
            scale=min(fw/w,fh/h);ox=u+(fw-w*scale)/2;oy=v+(fh-h*scale)/2
            for el in group:
                name=el.get('data-component')
                if not name:continue
                require(name in components,filename+' unknown component '+name)
                if name not in components:continue
                c=components[name];seen[name].add(filename);count+=1
                require(el.get('data-layer')==c['level'] and el.get('data-category')==c['category'] and el.get('data-material')==c['material'],filename+' semantic mismatch '+name)
                state=el.get('data-state');view=el.get('data-view')
                require(state in ('closed','open') and view in ('xy','xz','yz'),filename+' invalid state/view '+name)
                key=('open_polygon_mm' if state=='open' else 'polygon_mm') if view=='xy' else 'elevation_'+view+'_mm'
                expected=c[key];shift=float(el.get('data-shift-y','0'))
                actual=[[x+(px-ox)/scale,y+h-(py-oy)/scale] for px,py in [map(float,p.split(',')) for p in el.get('points').split()]]
                require(len(actual)==len(expected),filename+' vertex count '+name)
                error=max((abs(a-b-(shift if i==1 else 0)) for ap,ep in zip(actual,expected) for i,(a,b) in enumerate(zip(ap,ep))),default=0)
                maximum=max(maximum,error);require(error<=1,filename+' component geometry '+name)
                if c['level'] in ('detail','overhead'):require(el.get('stroke-dasharray') is not None,filename+' hidden detail solid '+name)
                if c['category']=='opening_frame' and view=='xy':require(el.get('fill')=='none',filename+' frame obscures glass '+name)
        if filename=='01-furniture.svg':
            names={e.get('data-component'):e for e in tree.iter() if e.get('data-component')}
            for n,width in [('family_entry_main_leaf',875),('family_entry_secondary_leaf',580)]:
                require(n in names,filename+' missing glass leaf '+n)
                if n in names:require(names[n].get('data-material')=='glass' and names[n].get('fill')=='#dceef4',filename+' glass symbol '+n)
                c=components[n];require(abs(max(p[0] for p in c['polygon_mm'])-min(p[0] for p in c['polygon_mm'])-width)<1,'family leaf width '+n)
            motions={e.get('data-door'):e.get('data-motion') for e in tree.iter() if e.get('data-motion')}
            require(set(motions)==set(layout['doors']),'general plan missing door motion')
        if filename.startswith('state-'):
            state_id=filename[6:-4]
            require(any(e.get('data-state-source')==state_id and e.get('data-layer')=='operator' for e in tree.iter()),filename+' missing verified state source')
            for e in tree.iter():
                c=components.get(e.get('data-component'))
                if c and c['owner'] in layout['doors']:require(e.get('data-state')=='open',filename+' door differs from open-door verification')
                if c and state_id=='A_narrow_access' and c['owner']=='master_narrow' and c['moving']:
                    require(e.get('data-state')=='open',filename+' drawer differs from access state')
    for c in components.values():
        require(bool(seen[c['name']]) or (c['level']=='verification' and bool(c['reason'])),'unaccounted '+c['name'])
        if c['level']!='verification':require(any(n.startswith('70-detail-') for n in seen[c['name']]),'missing atlas detail '+c['name'])
    return {'errors':errors,'checked_component_polygons':count,'max_error_mm':maximum,
            'destinations':{k:sorted(v) for k,v in sorted(seen.items())}}
