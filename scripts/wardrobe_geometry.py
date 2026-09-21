"""Shared cabinet-local geometry. Input and output use the caller's units."""
import math

def point(f, u, v):
    x,y,w,d=f['box']
    return {'south':(x+u,y+v),'east':(x+w-v,y+u),
            'north':(x+w-u,y+d-v),'west':(x+v,y+d-u)}[f['front']]

def rect(f, q):
    u,v,w,d=q
    pts=[point(f,a,b) for a,b in [(u,v),(u+w,v),(u+w,v+d),(u,v+d)]]
    return [min(p[0] for p in pts),min(p[1] for p in pts),
            max(p[0] for p in pts)-min(p[0] for p in pts),max(p[1] for p in pts)-min(p[1] for p in pts)]

def modules(f):
    offset=0
    for i,m in enumerate(f['modules']):
        yield i,offset,m
        offset+=m['width']
    expected=f['box'][2 if f['front'] in ('north','south') else 3]
    assert abs(offset-expected)<1e-6, 'Module widths must fill cabinet'

def leaves(f):
    for i,u,m in modules(f):
        for side in range(2):
            width=m['width']/2;left=u+side*width
            yield i,side,rect(f,[left,0,width,f['side_panel']]),point(f,left if side==0 else left+width,0),(-1 if side==0 else 1)

def capacity(furniture):
    rows=[]
    for n,f in furniture.items():
        if not isinstance(f.get('modules'),list):continue
        for i,u,m in modules(f):
            net=m['width']-2*f['side_panel'];rails={'double_short':2,'long':1,'drawers':0}[m['function']]
            rows.append(dict(cabinet=n,module=i+1,front=f['front'],function=m['function'],label=m['label'],external_mm=m['width'],net_mm=net,hanging_mm=net if rails else 0,rail_mm=net*rails,drawers=3 if m['function']=='drawers' else 0))
    return rows
