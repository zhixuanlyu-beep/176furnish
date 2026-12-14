#!/usr/bin/env python3
"""176furnish R10.5: independent isothermal, mean-wind-only pressure network.
Run: python3 simulate.py [data/layout.json] .  No third-party packages.
If full layout is not supplied, use the extracted geometric subset geometry.json.
The unit of all arrows and ingress columns is m3/h. Positive = as named.
This is a conditional comparison, not a measurement or indoor velocity CFD.
"""
import sys,json,math,hashlib,csv
from pathlib import Path
from functools import lru_cache
OUT=Path(__file__).resolve().parent
GEOM=OUT/'geometry.json'
# (window source name, facade, width index in original [x,y,w,h] box)
W={'A':('A_window','S',2),'B':('B_bay','E',3),'C':('C_bay','E',3),
   'D':('D_bay','S',2),'AS':('balconyA_south','S',2),
   'BN':('balconyB_north','N',2),'BE':('balconyB_east','E',3),'BS':('balconyB_south','S',2)}
if len(sys.argv)>1:
    b=Path(sys.argv[1]).read_bytes(); d=json.loads(b)
    assert d['revision']=='R10.5' and d['household']['bedroom_doors_closed_at_night']
    assert d['axes'].startswith('X向东，Y向北')
    op=d['openings']
    names=[v[0] for v in W.values()]+['A_door','B_door','D_door','family_entry',
            'balconyB_door','balconyA_connection','C_west_opening']
    g={'source':'zhixuanlyu-beep/176furnish@b488a214c7655681e50efed061445afb90de3705:data/layout.json',
       'revision':d['revision'],'local_sha256':hashlib.sha256(b).hexdigest(),
       'openings_mm':{k:op[k]['box'] for k in names},
       'room_rectangles_m2':{k:sum(w*h for x,y,w,h in v)/1e6 for k,v in d['rooms'].items()},
       'hall_living_widths_mm':[2510,1130],
       'bedroom_doors_closed_at_night':d['household']['bedroom_doors_closed_at_night']}
    assert d['rooms']['Hall']==[[-3410,1130,2510,1594],[-780,0,2380,1250]]
    assert d['rooms']['Living'][0]==[-4172,-5140,3392,6270]
    GEOM.write_text(json.dumps(g,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
g=json.loads(GEOM.read_text(encoding='utf8'))
box=g['openings_mm']
width={k:box[n][j]/1000 for k,(n,f,j) in W.items()}
assert width==dict(A=1.510,B=1.55,C=1.65,D=1.64,AS=3.005,BN=.877,BE=2.544,BS=.877)
assert [max(box[x+'_door'][2:]) for x in 'ABD']==[900]*3
# Deduct structural intrusion and A-window sill from nominal R10.5 rectangles.
room=g['room_rectangles_m2'].copy()
room['Bedroom_A']-=.4452+.1812
room['Balcony_A']-=.0486
H=2.80
Vmain=(sum(room.values())-room['Balcony_B'])*H
assert abs(sum(room.values())-121.446272)<1e-8
CD=.60
RHO=1.20
CP=[.60,.48,.04,-.56,-.56,-.42,-.37] # assumed square tall block, NOT site-specific
# EnergyPlus v26.2.0 Solver.cpp, lines 6978-6992. No claim of running EnergyPlus.
def cp(theta,facade):
    delta=abs((theta-{'N':0,'E':90,'S':180}[facade]+180)%360-180)
    i=min(int(delta//30),5)
    return CP[i]+(CP[i+1]-CP[i])*(delta/30-i)
def sroot(x): return math.copysign(math.sqrt(abs(x)),x)
def series(*areas):
    return 1/math.sqrt(sum(a**-2 for a in areas)) if min(areas)>0 else 0.
def zero(f,lo,hi):
    """Monotonically decreasing balance. All connected pressures are bracketed."""
    if lo==hi:return lo
    for _ in range(53):
        m=(lo+hi)/2
        if m==lo or m==hi:return m
        y=f(m)
        if y==0:return m
        if y>0:lo=m
        else:hi=m
    return (lo+hi)/2
def branch(inlets,down,p0):
    """Interior node fed by outside paths and one connecting door to p0.
    Same-Cp parallel paths combine exactly. Returns normalized node pressure."""
    if not inlets:return p0
    if len(inlets)==1:
        p,a=next(iter(inlets.items()))
        return p0+(p-p0)*a*a/(a*a+down*down)
    return zero(lambda x:sum(a*sroot(p-x) for p,a in inlets.items())-down*sroot(x-p0),
                min(p0,min(inlets)),max(p0,max(inlets)))
ALL=tuple(W)
def run(id,theta,station,windows=ALL,bed='open',patio='open',family='open',
        exposure=.5,ap=.10,cp_shift=None,bedgap=.008,cd=CD):
    wind=exposure*station
    scale=3600*cd*wind
    pressure_factor=RHO*wind**2/2
    aw={k:width[k]*ap if k in windows else 0. for k in W}
    ext={k:cp(theta,f)+(cp_shift or {}).get(k,0.) for k,(n,f,j) in W.items()}
    # Dry-room doors 0.80 x 2.00 m assumed open; 0.8 x 0.01 m when shut,
    # except in dedicated tests. No entry airflow. Bath cells are single-port
    # dead ends (zero net); no existing fans, shafts or fresh-air vents assumed.
    da={k:(min(box[k+'_door'][2:][0] if k=='A' else box[k+'_door'][3],900)-100)*.002
        if bed=='open' else bedgap for k in 'ABD'}
    db=(box['balconyB_door'][3]-100)*.002 if patio=='open' else .0075
    df=(box['family_entry'][2]-100)*.002 if family=='open' else .014
    fh=g['hall_living_widths_mm'][0]*.002
    # M = C dining + kitchen + east hall (former doors removed); both
    # C-west and east-hall openings in parallel to Living. No room-to-room
    # level details inside the M control volume.
    mlink=(box['C_west_opening'][3]+g['hall_living_widths_mm'][1])*.002
    alink=box['balconyA_connection'][2]*.002
    eff={k:series(aw[k],da[k]) for k in 'ABD'}
    eff.update(AS=series(aw['AS'],alink),C=aw['C'],BN=aw['BN'],BE=aw['BE'],BS=aw['BS'])
    def group(keys):
        h={}
        for k in keys:
            if eff[k]:h[ext[k]]=h.get(ext[k],0.)+eff[k]
        return h
    fgroup=group(('A','B'))
    bgroup=group(('BN','BE','BS'))
    ff=series(df,fh)
    def q(k,p):return eff[k]*sroot(ext[k]-p)
    def qbb(p):return sum(q(k,p) for k in ('BN','BE','BS'))
    def pm_and_pb(pl):
        if not bgroup and not aw['C']:return pl,pl
        if not bgroup:
            pm=branch(group(('C',)),mlink,pl); return pm,pm
        if not aw['C']:
            pb=branch(bgroup,series(db,mlink),pl)
            qq=qbb(pb)
            return pl+qq*abs(qq)/mlink**2,pb
        def residual(pm):
            pb=branch(bgroup,db,pm)
            return q('C',pm)+qbb(pb)-mlink*sroot(pm-pl)
        pm=zero(residual,min(pl,min(bgroup),ext['C']),max(pl,max(bgroup),ext['C']))
        return pm,branch(bgroup,db,pm)
    def state(pl):
        pf=branch(fgroup,ff,pl)
        pm,pb=pm_and_pb(pl)
        qs={k:q(k,pf if k in ('A','B') else pl if k in ('D','AS') else pm if k=='C' else pb) for k in W}
        return qs,pf,pm,pb
    active=[ext[k] for k in windows]
    pl=zero(lambda p:sum(state(p)[0].values()),min(active),max(active)) if active else 0.
    q0,pf,pm,pb=state(pl)
    # Positive sign: outdoors -> zone; BB door: balcony B -> M.
    qs={k:q0[k]*scale for k in W}
    bdoor=sum(qs[k] for k in ('BN','BE','BS'))
    fdoor=qs['A']+qs['B']
    mdoor=bdoor+qs['C']
    def back(p,q,a):return p+q*abs(q)/(a*a)
    ph=back(pl,q0['A']+q0['B'],fh)
    p={'Living':pl,'Family':pf,'Hall_W':ph,'M':pm,'Balcony_B':pb}
    for k in 'ABD':p[k]=back(pf if k in 'AB' else pl,q0[k],da[k])
    p['AS']=back(pl,q0['AS'],alink)
    pto={'A':'A','B':'B','C':'M','D':'D','AS':'AS','BN':'Balcony_B','BE':'Balcony_B','BS':'Balcony_B'}
    # Re-evaluate all fluxes from reconstructed pressures independently.
    edges=[]
    for k,(n,f,j) in W.items():
        edges.append((n,'out_'+f,pto[k],aw[k],ext[k],p[pto[k]],qs[k]))
    for k in 'ABD':
        to='Family' if k in 'AB' else 'Living'
        edges.append((k+'_door',k,to,da[k],p[k],p[to],qs[k]))
    edges.extend([('balconyA_connection','AS','Living',alink,p['AS'],pl,qs['AS']),
                  ('family_entry','Family','Hall_W',df,pf,ph,fdoor),
                  ('Hall_W_open','Hall_W','Living',fh,ph,pl,fdoor),
                  ('balconyB_door','Balcony_B','M',db,pb,pm,bdoor),
                  ('C_west_plus_Hall_E','M','Living',mlink,pm,pl,mdoor)])
    res={k:0. for k in p}
    links=[]
    for name,frm,to,a,p1,p2,flux in edges:
        chk=scale*a*sroot(p1-p2)
        if frm in p:res[frm]-=chk
        res[to]+=chk
        links.append(dict(case=id,edge=name,from_node=frm,to_node=to,area_m2=a,
                     p1_Pa=p1*pressure_factor,p2_Pa=p2*pressure_factor,flow_m3h=flux,
                     recheck_abs_error_m3h=abs(flux-chk)))
    resid=max(abs(x) for x in res.values())
    assert resid<.005 and abs(sum(qs.values()))<.005,(id,resid,res)
    building=sum(max(0,z) for z in qs.values())
    main=sum(max(0,qs[k]) for k in ('A','B','C','D','AS'))+max(0,bdoor)
    row=dict(case=id,from_deg=theta,station_ms=station,exposure=exposure,local_ms=wind,
        aperture_m=ap,cd=cd,bedroom_doors=bed,bed_gap_m2=bedgap if bed!='open' else 0,
        balconyB_door=patio,family_door=family,windows=' '.join(windows),
        cp_shift=json.dumps(cp_shift or {},sort_keys=True),
        main_in_m3h=main,main_volume_m3=Vmain,main_ACH=main/Vmain,
        total_in_m3h=building,BB_local_bypass_m3h=building-main,
        BB_to_M_m3h=bdoor,family_to_hall_m3h=fdoor,M_to_living_m3h=mdoor,
        **{'out_to_'+k+'_m3h':qs[k] for k in W},
        node_max_error_m3h=resid,net_ext_error_m3h=abs(sum(qs.values())))
    return row,links

def cases():
    out=[]
    def add(tag,theta,v,**kw):out.append(run(tag,theta,v,**kw))
    wind={'S':(90,1.6),'W':(315,3.9)}
    for h,(theta,v) in wind.items():
        for tag,k in [('all',{}),('BB_shut',dict(patio='shut')),('beds_shut',dict(bed='shut')),
                      ('beds_BB_shut',dict(bed='shut',patio='shut')),
                      ('family_shut',dict(family='shut')),
                      ('no_bays',dict(windows=('A','AS','BN','BE','BS'))),
                      ('no_bays_BB_shut',dict(windows=('A','AS','BN','BE','BS'),patio='shut')),
                      ('sheltered',dict(exposure=.25)),('exposed',dict(exposure=1.0)),
                      ('small',dict(ap=.05)),('large',dict(ap=.20)),
                      ('beds_shut_gap_half',dict(bed='shut',bedgap=.004)),
                      ('beds_shut_gap_double',dict(bed='shut',bedgap=.016)),
                      ('A_recess',dict(cp_shift={'A':.25})),
                      ('BN_shelter',dict(cp_shift={'BN':-.30}))]:
            add(h+'_'+tag,theta,v,**k)
    # A few useful operating pairs. All other windows are sealed idealizations.
    for tag,h,names,opts in [
        ('S_pair_C_AS','S',('C','AS'),{}),
        ('S_pair_BE_AS','S',('BE','AS'),{}),
        ('S_pair_BE_AS_shut','S',('BE','AS'),dict(patio='shut')),
        ('S_pair_B_A','S',('A','B'),{}),
        ('S_pair_B_A_shut','S',('A','B'),dict(bed='shut')),
        ('S_pair_B_A_family_shut','S',('A','B'),dict(family='shut')),
        ('S_pair_B_AS','S',('B','AS'),{}),
        ('S_pair_B_AS_family_shut','S',('B','AS'),dict(family='shut')),
        ('S_pair_B_AS_B_shut','S',('B','AS'),dict(bed='shut')),
        ('S_pair_C_B','S',('B','C'),{}),
        ('S_pair_south','S',('A','AS'),{}),
        ('S_BB_only','S',('BN','BE','BS'),{}),
        ('S_single_A','S',('A',),{}),
        ('S_none','S',(),{}),
        ('W_pair_BN_AS','W',('BN','AS'),{}),
        ('W_pair_BN_AS_shut','W',('BN','AS'),dict(patio='shut')),
        ('W_pair_BN_AS_small','W',('BN','AS'),dict(ap=.025)),
        ('W_pair_BN_AS_shut_small','W',('BN','AS'),dict(patio='shut',ap=.025)),
        ('W_no_BN','W',tuple(k for k in W if k!='BN'),{}),
        ('W_BB_only','W',('BN','BE','BS'),{})]:
        add(tag,*wind[h],windows=names,**opts)
    for theta in range(0,360,45):add('dir_%03d'%theta,theta,1.6)
    return out
def check(rows):
    s={row['case']:row for row in rows}
    for c in ['S_pair_south','S_pair_C_B','S_single_A','S_none','W_no_BN','S_BB_only','W_BB_only']:
        assert abs(s[c]['main_in_m3h'])<1e-3,(c,s[c])
    for c,areas in [('S_pair_C_AS',[.165,7.656,4,.3005]),
                    ('W_pair_BN_AS',[.0877,1.5,7.656,4,.3005]),
                    ('W_pair_BN_AS_shut',[.0877,.0075,7.656,4,.3005]),
                    ('S_pair_B_A',[.155,1.6,1.6,.151])]:
        r=s[c]; dp=1.16 if c.startswith('S') else .75
        expect=3600*CD*series(*areas)*r['local_ms']*math.sqrt(dp)
        assert abs(expect-r['main_in_m3h'])<1e-4,(c,expect,r['main_in_m3h'])
    assert abs(s['S_pair_B_A_family_shut']['main_in_m3h']-s['S_pair_B_A']['main_in_m3h'])<1e-4
    for h in 'SW':
        assert abs(s[h+'_all']['main_in_m3h']*2-s[h+'_exposed']['main_in_m3h'])<1e-4
        assert abs(s[h+'_all']['main_in_m3h']*.5-s[h+'_sheltered']['main_in_m3h'])<1e-4
    # Standalone mathematical benchmark: two 0.1 m2 openings in series at 1.5 m/s, delta Cp=.8.
    assert abs(3600*CD*1.5*series(.1,.1)*math.sqrt(.8)-204.915592378911)<1e-8
def write_csv(name,rows):
    with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader()
        for r in rows:w.writerow({k:round(v,10) if isinstance(v,float) else v for k,v in r.items()})
if __name__=='__main__':
    data=cases(); rows=[r for r,ll in data]
    check(rows)
    write_csv('summary.csv',rows)
    write_csv('flows.csv',[edge for r,ll in data for edge in ll])
    print('cases:',len(rows),'max node residual [m3/h]:',max(r['node_max_error_m3h'] for r in rows))
    print('Case | Main | Main ACH | Total | BB->M | A | B | C | D | AS | BN | BE | BS')
    for r in rows:print(r['case'], *(round(r[k],3) for k in ['main_in_m3h','main_ACH','total_in_m3h','BB_to_M_m3h']+['out_to_'+k+'_m3h' for k in W]))

