#!/usr/bin/env python3
"""Check R10.5 source plan topology, independently of any BIM conversion; stdlib only.

Usage: python audit_architecture.py path/to/data/layout.json --out arch_results
Inputs are read-only. Areas are 2-D zoning controls, not legal area or as-built survey.
"""
from collections import Counter
from decimal import Decimal
from pathlib import Path
from itertools import combinations, product
import argparse
import csv
import hashlib
import json

PIN = "43d05041bb114d46940afd5bd437956f020de4da9d7da26662963cc46629ba45"
NAMES = {"Bedroom_A":"主卧 A","Bath_A":"主卫","Bedroom_B":"儿童房 B","Study":"家庭厅",
         "Hall":"玄关／走道","Bath_Public":"客卫","Kitchen":"厨房","Living":"客厅",
         "C_Prep_Dining":"餐区","Bedroom_D":"客房 D","Balcony_A":"阳台 A","Balcony_B":"洗烘阳台 B"}

def um(x):
    v = Decimal(str(x))*1000
    if v != v.to_integral_value():
        raise ValueError("源坐标超过千分之一毫米精度")
    return int(v)

def bounds(b):
    x,y,w,h = map(um,b)
    if min(w,h) <= 0:
        raise ValueError("无效尺寸")
    return x,y,x+w,y+h

def address(b):
    x,y,X,Y = b
    return [v/1000 for v in (x,y,X-x,Y-y)]

def components(cells):
    todo = set(cells)
    while todo:
        seed = min(todo)
        todo.remove(seed)
        found, stack = {seed}, [seed]
        while stack:
            i,j = stack.pop()
            for adj in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)):
                if adj in todo:
                    todo.remove(adj)
                    stack.append(adj)
                    found.add(adj)
        yield found

def report(d):
    if d['units'] != 'mm' or d['revision']!='R10.5':
        raise ValueError('仅适用于 R10.5 毫米源')
    walls={k:bounds(v) for k,v in d['walls'].items()}
    zones={(k,i):bounds(b) for k,boxes in d['rooms'].items() for i,b in enumerate(boxes)}
    active={k:bounds(v['box']) for k,v in d['openings'].items() if v['kind']!='removed_door'}
    windows={k:v for k,v in active.items() if d['openings'][k]['kind'].startswith(('bay','window'))}
    masses={**walls,**windows}
    boxes={**walls,**zones,**active,'shoe':bounds(d['furniture']['shoe']['box'])}
    xs=sorted({q for x,y,X,Y in boxes.values() for q in (x,X)})
    ys=sorted({q for x,y,X,Y in boxes.values() for q in (y,Y)})
    nx,ny=len(xs)-1,len(ys)-1
    xx,yy={x:i for i,x in enumerate(xs)},{y:i for i,y in enumerate(ys)}
    cells={k:set(product(range(xx[x],xx[X]),range(yy[y],yy[Y]))) for k,(x,y,X,Y) in boxes.items()}
    def measure(g):
        return sum((xs[i+1]-xs[i])*(ys[j+1]-ys[j]) for i,j in g)
    def area(g):
        return measure(g)/1e12
    def bbox(g):
        return (min(xs[i] for i,j in g), min(ys[j] for i,j in g),
                max(xs[i+1] for i,j in g),max(ys[j+1] for i,j in g))
    def describe(g):
        x,y,X,Y=bbox(g)
        return dict(bbox_mm=address((x,y,X,Y)),area_m2=area(g),rectangular=measure(g)==(X-x)*(Y-y))
    def room_loop(g):
        # Counter-clockwise boundary; this input has no internal room holes.
        links={}
        for i,j in g:
            a,b,c,d=(xs[i],ys[j]),(xs[i+1],ys[j]),(xs[i+1],ys[j+1]),(xs[i],ys[j+1])
            for adj,start,end in (((i,j-1),a,b),((i+1,j),b,c),((i,j+1),c,d),((i-1,j),d,a)):
                if adj not in g:
                    if start in links:
                        raise ValueError("自交或点接触，需人工拆分")
                    links[start]=end
        first=min(links)
        loop=[first]
        while True:
            nxt=links.pop(loop[-1])
            if nxt==first:
                break
            loop.append(nxt)
        if links:
            raise ValueError("此版本不支持具有内环的分区")
        def twice(a,b,c):
            return (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])
        keep=[b for i,b in enumerate(loop) if twice(loop[i-1],b,loop[(i+1)%len(loop)])]
        if sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(keep,keep[1:]+keep[:1]))!=2*measure(g):
            raise ValueError("分区面积与边界不符")
        return [[x/1000,y/1000] for x,y in keep+[keep[0]]]
    def by_names(keys):
        return set().union(*(cells[k] for k in keys))
    areas,interferences=[],[]
    raw=by_names(zones)
    if sum(measure(cells[k]) for k in zones)!=measure(raw):
        raise ValueError("源分区间占地重叠，需重新分配")
    masked=by_names(masses)
    for r,blocks in d['rooms'].items():
        before=by_names([(r,i) for i in range(len(blocks))])
        after=before-masked
        areas.append(dict(room=r,name=NAMES[r],source_m2=area(before),deduct_m2=area(before & masked),
                          control_m2=area(after),components=[dict(**describe(g),loop_mm=room_loop(g)) for g in components(after)]))
        for k in masses:
            hit=before & cells[k]
            if hit:
                interferences.append(dict(zone=r,element=k,**describe(hit)))
    # Candidate separator lines where two labeled room cells share an edge
    # without an intervening source wall. Door thresholds are not new rooms.
    zone_grid={}
    for r,blocks in d['rooms'].items():
        for i in range(len(blocks)):
            for cell in cells[r,i]-masked:
                zone_grid[cell]=r
    edges={}
    for (i,j),r in zone_grid.items():
        for nxt,axis,constant,start,end in (
            ((i+1,j),'Y',xs[i+1],ys[j],ys[j+1]),
            ((i,j+1),'X',ys[j+1],xs[i],xs[i+1])):
            second=zone_grid.get(nxt)
            if second and r!=second:
                edges.setdefault((r,second,axis,constant),[]).append((start,end))
    lines=[]
    for (a,b,axis,c), spans in sorted(edges.items()):
        runs=[]
        for x,y in sorted(spans):
            if runs and runs[-1][1]==x:
                runs[-1][1]=y
            else:
                runs.append([x,y])
        for x,y in runs:
            start,end=((x,c),(y,c)) if axis=='X' else ((c,x),(c,y))
            lines.append(dict(a=a,b=b,from_mm=[v/1000 for v in start],
                              to_mm=[v/1000 for v in end],length_mm=(y-x)/1000))
    joint=[]
    for a,b in combinations(walls,2):
        hit=cells[a]&cells[b]
        if hit:
            joint.append(dict(first=a,second=b,**describe(hit)))
    voids=[]
    for g in components(set(product(range(nx),range(ny)))-by_names(boxes)):
        if all(i not in (0,nx-1) and j not in (0,ny-1) for i,j in g):
            voids.append(describe(g))
    return dict(revision=d['revision'],coordinate_unit="mm",rect="x_min,y_min,dx,dy",
                zone_count=len(areas),component_count=sum(len(r["components"]) for r in areas),
                source_m2=area(raw),deduct_m2=area(raw & masked),control_m2=area(raw-masked),
                rooms=areas,zone_intersections=interferences,wall_joins=joint,
                wall_sum_m2=sum(measure(cells[k]) for k in walls)/1e12,
                wall_union_m2=area(by_names(walls)),unassigned_inner_patches=voids,
                shared_program_edges=lines,opening_categories=dict(Counter(v['kind'] for v in d['openings'].values())))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('layout',type=Path)
    p.add_argument('--out',type=Path,default=Path("arch_results"))
    args=p.parse_args()
    source=args.layout.read_bytes()
    result=report(json.loads(source))
    result['source_sha256']=hashlib.sha256(source).hexdigest()
    result['exact_bytes']=result['source_sha256']==PIN
    expected=(12,13,122.121272,0.675,121.446272,6,2)
    current=(result['zone_count'],result['component_count'],result['source_m2'],result['deduct_m2'],
             result['control_m2'],len(result['wall_joins']),len(result['unassigned_inner_patches']))
    if current!=expected:
        raise ValueError(f"与 R10.5 校准值不同，需重新复核：{current}")
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'architecture.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    with (args.out/'zone_areas.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.writer(fp)
        w.writerow(['分区ID','名称','原始区域_m²','墙窗占区_m²','校核分区_m²','连通块数','连通块面积_m²（按最小X再Y排序）'])
        fmt=lambda n:f"{n:.6f}"
        for r in result['rooms']:
            w.writerow([r['room'],r['name'],fmt(r['source_m2']),fmt(r['deduct_m2']),fmt(r['control_m2']),
                        len(r['components']),' + '.join(fmt(m['area_m2']) for m in r['components'])])
        w.writerow(['TOTAL','合计（含阳台）',fmt(result['source_m2']),fmt(result['deduct_m2']),
                    fmt(result['control_m2']),result['component_count'],'非产权或实测面积'])
    with (args.out/'zone_loops.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.writer(fp)
        w.writerow(['分区ID','连通块','顺序','X_mm','Y_mm','口径'])
        for room in result['rooms']:
            for n,g in enumerate(room['components'],1):
                for i,(x,y) in enumerate(g['loop_mm'],1):
                    w.writerow([room['room'],n,i,x,y,'首末点相同；功能分区，非墙体轮廓'])
    with (args.out/'zone_edges.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        w=csv.writer(fp)
        w.writerow(['分区A','分区B','起点X_mm','起点Y_mm','终点X_mm','终点Y_mm','长度_mm','口径'])
        for s in result['shared_program_edges']:
            w.writerow([NAMES[s['a']],NAMES[s['b']],*s['from_mm'],*s['to_mm'],s['length_mm'],'共享边；非墙，非完整边界'])
    print('R10.5:' ,current,'exact bytes:',result['exact_bytes'])
if __name__=='__main__':
    main()
