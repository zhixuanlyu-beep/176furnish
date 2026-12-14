"""R10.5 × L06 lighting coordination. Python 3.9+; verification uses stdlib.
Optional --source PATH refreshes the evidence snapshot from the original
176furnish-L05 and 176furnish-L06 folders; --draw rebuilds DXF and SVG.
"""
from pathlib import Path
from collections import Counter, defaultdict
import argparse,csv,hashlib,json,math,re,shutil
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
CSV=ROOT/'L06.csv'
JS=ROOT/'evidence.json'
DX=ROOT/'L06-plan.dxf'
SV=ROOT/'L06-plan.svg'
SHA='cfe9c3d7e9b7dcec5ea05ee27c5d731b28e7fe97912815e4c45b2ee5f312991f'
LAYOUT='6f829616d12784ddb3e6509442221c031b2dca5fa51ae6bd064fd5b103b23a46'
CASE='R0.9_0.2'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def read_json(p):return json.loads(p.read_text(encoding='utf8'))
def require(test,m):
    if not test:raise ValueError(m)
def xyz(q):return [int(float(q[k])) for k in ('X_mm','Y_mm','原参考层高坐标Z_mm')]
def import_sources(P):
    a=P/'176furnish-L05'; b=P/'176furnish-L06'
    inputs=[a/'layout.json', a/'results/04_scene_schedule.csv',a/'results/retained.json',
        b/'refined.json', b/'deliver/02_逐灯光通量与沿用点位.csv',
        a/f'work/L06_focus_fast_L06_low_normal_{CASE}.rad',
        a/f'work/L06_focus_fast_L06_low_low_{CASE}.rad']
    hashes={str(f.relative_to(P)):digest(f) for f in inputs}
    layout,old,nom,ref,orig,rad,stress=inputs
    require(digest(orig)==SHA and digest(layout)==LAYOUT,'Not the pinned L06 and R10.5')
    L=read_json(layout); C=read_json(ref)[CASE]
    R=read_json(nom)['data']['mixWide']['nominal']
    def optical(p):
        text=p.read_text(encoding='utf8')
        geom={}
        for k,v in re.findall(r'^s(\S+) ring .*\n0\n0\n8 (.*)',text,re.M):
            t=[round(float(h)*1000,4) for h in v.split()]
            geom[k.replace('_','-')]={'xyz':t[:3],'radius_mm':t[-1]}
        for tag,g in [('i','CI'),('BM1','BM1'),('BM2','BM2')]:
            for i in [0,1]:
                pat=rf'^{tag}{i}_light polygon \S+\.d\n0\n0\n12\n((?:[^\n]*\n){{4}})'
                v=[float(x)*1000 for x in re.search(pat,text,re.M)[1].split()]
                lim=[[round(min(v[t::3]),3),round(max(v[t::3]),3)] for t in range(3)]
                geom[f'{g}-{i+1:02}']={'xyz':[sum(k)/2 for k in lim],'face_bounds_mm':lim}
        return geom
    G=optical(rad);T=optical(stress)
    require(set(G)==set(T),'Normal/low point mismatch')
    for k in G:
        require(G[k]['xyz'][:2]==T[k]['xyz'][:2],f'XY change at {k}')
        G[k]['low_z_mm']=T[k]['xyz'][2]
    d={'source_sha256':hashes,'revision':L['revision'],'units':L['units'],'axes':L['axes'],
       'walls':L['walls'],'rooms':L['rooms'],'ac_xy':{n:x for n,x in L['parts'].items() if n.startswith('AC')},
       'fit_xy':{n:x['box'] for n,x in L['furniture'].items() if n not in ('table6',) and 'chair' not in n},
       'cabinet_xy':L['accessories']['public_mirror']['box'],
       'case':CASE,'L06_scene_lm':C['lumen'],'capacity_reserve_groups':C['groups'],
       'L05_group_lm':R,'L06_output_factor':C['output'],'L05_point_info':{},
       'optical_geometry_mm':G}
    for r in rows(old):
        name=r['id']
        base=R[r['group']]/2 if r['group'] in ('BM1','BM2') else float(r['proxy_nominal_lm'])
        d['L05_point_info'][name]={'group':r['group'],'room':r['room'],'xyz':[int(float(r[k])) for k in ('x_mm','y_mm','z_mm')],'model_reference_lm':base}
    shutil.copyfile(orig,CSV)
    JS.write_text(json.dumps(d,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
def in_box(x,y,b):
    u,v,w,h=b
    return u<=x<=u+w and v<=y<=v+h
def ac_overlap(geom,ac):
    hits={}
    for code,t in geom.items():
        if 'radius_mm' not in t:continue
        x,y,_=t['xyz']
        for key,(a,b,w,h) in ac.items():
            dist=math.hypot(max(0,a-x,x-a-w),max(0,b-y,y-b-h))
            if dist<t['radius_mm']:hits[code+'/'+key]=[dist,t['radius_mm']]
    return hits
def audit(data,rs):
    require(digest(CSV)==SHA and data['revision']=='R10.5' and data['units']=='mm','CSV or model mismatch')
    require(data['source_sha256']['176furnish-L05/layout.json']==LAYOUT,'Incorrect source')
    require(len(rs)==67 and len(set(rs))==67 and set(rs)==set(data['L05_point_info']),'IDs differ')
    require(len({q['原回路'] for q in rs.values()})==32 and len({q['原房间'] for q in rs.values()})==12,'Group/room count')
    G=data['optical_geometry_mm']
    require(set(rs)-set(G)=={'AN-01','BN1-01','BN2-01'} and not set(G)-set(rs),'Geometry mismatch')
    totals=Counter(); off=set(); n_top=0; lighting=0
    for k,q in rs.items():
        u=data['L05_point_info'][k];g=q['原回路']; name=q['原房间']
        x,y,z=xyz(q)
        require([x,y,z]==u['xyz'] and name==u['room'] and g==u['group'],f'Source schedule mismatch {k}')
        require(any(in_box(x,y,b) for b in data['rooms'][name]),'Outside room '+k)
        require(not any(in_box(x,y,b) for b in data['walls'].values()),'Center inside wall '+k)
        if z==2700:n_top+=1
        if k in G:
            require(G[k]['xyz']==[x,y,z] and G[k]['low_z_mm']==(2550 if z==2700 else z),'Radiance coordinate mismatch '+k)
        f=data['L06_output_factor'][g]; val=u['model_reference_lm']*f
        totals[g]+=u['model_reference_lm']
        lighting+=val
        if val==0:off.add(g)
        require(round(val,1)==float(q['L06_逐灯模型场景lm']) and round(.9*val,1)==float(q['L06_高低工况的低侧lm']),f'Flux mismatch {k}')
    require(n_top==44 and off=={'AN','AR1','AR2','BN1','BN2','BR','DR','K'},'Count mismatch')
    require(set(totals)==set(data['L05_group_lm']) and all(math.isclose(v,data['L05_group_lm'][k]) for k,v in totals.items()),'Grouped reference mismatch')
    require(math.isclose(lighting,data['L06_scene_lm'],abs_tol=1e-6),'Lumen reconciliation mismatch')
    m=G['BM2-01']; wall=data['walls']['wall_bath_south2_0']
    X,Y,Z=m['face_bounds_mm']; cy=m['xyz'][1]; south=wall[1]+wall[3];cab=data['cabinet_xy'][1]
    require(wall[0]<X[0]<wall[0]+wall[2] and Y[0]<south<Y[1] and [south-Y[0],cab-south,cy-south,cab-cy]==[6,60,30,30],'Mirror issue changed')
    hits=ac_overlap(G,data['ac_xy'])
    require(hits=={'D-03/AC04':[102,130],'BT-02/AC03':[21,130],'FT-02/AC05':[147,150]},'Projected HVAC overlaps changed')
    print(f'R10.5: {len(rs)} points, {len(totals)} dimming groups, {len(off)} off groups, {n_top} upper. Optical references {len(G)}; unrounded: {lighting:.4f} lm.')
    print(f'BM2-01: Y={Y}, wall Y={south}, crossing {south-Y[0]} mm. Cabinet projection starts at Y={cab}. For 40 mm: gaps {cy-20-south}/{cab-cy-20} mm.')
    print('Plan-only optical proxy / HVAC distances and radii (mm):',hits)
def layer(k,q):
    return 'TOP' if xyz(q)[2]==2700 else 'MIR' if k.startswith('BM') else 'LOCAL'
def check_dxf(rs):
    # All drawing objects are in MODELSPACE, not blocks. Verify correspondence
    # independently of ezdxf so the archive can be checked on a bare Python.
    lines=DX.read_text(encoding='ascii').splitlines()
    vals=[(int(c.strip()),v.strip()) for c,v in zip(lines[::2],lines[1::2])]
    require(vals[vals.index((9,'$INSUNITS'))+1]==(70,'4'),'DXF units are not mm')
    start=vals.index((2,'ENTITIES')); stop=vals.index((0,'ENDSEC'),start)
    ent=[]
    for n,v in vals[start+1:stop]:
        if n==0:ent.append({})
        ent[-1][n]=v
    circles=Counter((r[8],float(r[10]),float(r[20]),float(r[30])) for r in ent if r[0]=='CIRCLE')
    marks=Counter(r[1] for r in ent if r[0]=='TEXT')
    require(marks==Counter(rs.keys()),'Missing or duplicate label in DXF')
    require(circles==Counter(('L06-'+layer(k,q),*xyz(q)[:2],0) for k,q in rs.items()),'DXF layer or position mismatch')
    require(Counter(r.attrib['data-key'] for r in ET.parse(SV).iter() if 'data-key' in r.attrib)==marks,'SVG ID mismatch')
    print('DXF: verified units, 67 marker XY and layers, 67 IDs. SVG: same IDs.')
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,help='Parent of original project folders to refresh evidence')
    parser.add_argument('--draw',action='store_true')
    opts=parser.parse_args()
    if opts.source:import_sources(opts.source)
    d=read_json(JS);rr=rows(CSV)
    require(len(rr)==67,'CSV row count')
    rs={r['灯位编号']:r for r in rr}
    audit(d,rs)
    if opts.draw:
        from render import draw
        draw(d,rs)
    if not opts.source or opts.draw:check_dxf(rs)
if __name__=='__main__':main()
