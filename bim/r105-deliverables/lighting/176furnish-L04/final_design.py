#!/usr/bin/env python3
from optimize import *
from copy import deepcopy
# Design targets, not GB/T compliance thresholds. Mean minimum, P10 minimum (both lx).
targets=[
 ('Living','general',100,65),('C_Prep_Dining','general',100,65),('Bedroom_A','general',100,50),
 ('Bedroom_B','general',100,65),('Bedroom_D','general',100,50),('Study','general',150,75),
 ('Hall','general',75,50),('Kitchen','general',150,90),('Bath_A','general',100,65),
 ('Bath_Public','general',100,65),('Balcony_A','general',75,45),('Balcony_B','general',90,40),
 ('C_Prep_Dining','desk_dining4',200,150),('C_Prep_Dining','desk_island',300,240),
 ('C_Prep_Dining','island_edge_N',275,200),('C_Prep_Dining','island_edge_S',275,200),
 ('Kitchen','desk_kitchen',300,240),('Kitchen','desk_sink',300,220),
 ('C_Prep_Dining','desk_coffee',300,215),('Bedroom_B','desk_child',500,400),
 ('Study','desk_study',500,400),('Bath_A','mirror_A',200,145),('Bath_Public','mirror_P',200,145)]
nom={ (r,p):(avg,qp) for r,p,avg,qp in targets}
opts={'A_grid':grid,'B_edge':edge,'C_task':layered}
theory=json.load(open('work/abc.json'))
pref=['C_task','A_grid','B_edge']
sel={}
for room in base_quality:
 def score(k):
  avg,m,q,mx=metric(theory[k],room,'general')
  tar,pt=nom[room,'general']
  return round(45*min(q/(pt*1.20),1)+30*min(avg/(tar*1.15),1)+15*(q/max(avg,1)) - 4*max(0,avg/(tar*1.6)-1),2)
 sel[room]=max(pref,key=lambda k:(score(k),-pref.index(k)))
positions={g:opts[sel[room]][g] for room,g,*_ in S['spec'] if room in sel and g in opts[sel[room]]}
chosen=base_lamps(positions)
assert not any(a['g']=='CT' and a['z']<2650 for a in chosen)
# Tune dimmers independently; align front-edge wash across island, not with dining axis.
def swap(group,records):
 global chosen
 chosen=[a for a in chosen if a['g']!=group]
 room=records[0]['room']
 for i,r in enumerate(records,1):
  g=group
  chosen.append(dict(id=f'{g}-{i:02}',g=g,**r))
def item(room,x,y,z,lm,k,kind='diffuse',cone=86,r=.095,note=''):
 return dict(room=room,x=x,y=y,z=z,lm=lm,k=k,r=r,kind=kind,cone=cone,note=note)
swap('CI',[
 item('C_Prep_Dining',2550,-570,2700,720,3500,'spot',84,note='岛台左段，独立调光'),
 item('C_Prep_Dining',3110,-570,2700,720,3500,'spot',84,note='岛台中段，独立调光'),
 item('C_Prep_Dining',3660,-565,2700,720,3500,'spot',84,note='水槽端，避开单侧背光')])
# Dark laundry strip behind tower is a service zone, still include in low-percentile result.
swap('LB',[
 item('Balcony_B',4550,810,2700,610,3500,note='折叠台一侧基础灯'),
 item('Balcony_B',4620,1490,2700,610,3500,note='叠机前沿；不占检修口'),
 item('Balcony_B',4960,2440,2700,500,3500,note='东侧服务灯；查窗梁和柜门')])
# Local supplementary lighting near master wardrobe landing, separate from bed and night.
chosen.append(dict(id='AW-01',g='AW',**item('Bedroom_A',850,7450,2700,680,3000,note='入主卧和衣柜前的独立备用补光，避免把整房提亮')))
# Dim settings denote relative photometric output rather than wall switch percentages.
finalw={**units,'CT':.57,'CI':.95,'AW':.75,'H':.52,'L':.67,'F':.88,'A':.84,'B':.82,'D':.88,'KT':.54,'FT':.98,'BT':1,'LB':.92}
nightw={'H':.045,'A':.019,'AW':.030,'BA':.026,'BP':.026}
cinw={'LV':1}
# Room front door and apartment path night estimates retain doors closed; local paths only.
st=Path('work/stress.rad').read_text()
def body(n,x,y,w,d,h):
 corners=[((x-w/2)*.001,(y-d/2)*.001),((x+w/2)*.001,(y-d/2)*.001),((x+w/2)*.001,(y+d/2)*.001),((x-w/2)*.001,(y+d/2)*.001)]
 verts=[[(a,b,z) for a,b in corners] for z in (0,h)]
 quads=[verts[1],*[ [verts[0][i],verts[0][(i+1)%4],verts[1][(i+1)%4],verts[1][i]] for i in range(4)]]
 return ''.join(f'furn polygon {n}{i}\n0\n0\n12 '+' '.join(str(c) for p in ps for c in p)+'\n' for i,ps in enumerate(quads))
Path('work/stress_body.rad').write_text(st+body('cook',3430,-70,430,260,1.65))
# Six-seat simulation moves tabletop along its plan variant. Chairs not modeled in either variant.
q=Path('work/standard.rad').read_text();ll=q.splitlines()
furn_order=[k for k in L['furniture']];t_idx=furn_order.index('table4')
box4=L['furniture']['table4']['box'];box6=L['furniture']['table6']['box']
hits=0
for i,l in enumerate(ll[:-3]):
 if l.startswith(f'furn polygon obj{t_idx}') and len(l.split()[2])==len(f'obj{t_idx}b'):
  ar=ll[i+3].split()
  for j in (1,4,7,10):
   x=float(ar[j])*1000
   if abs(x-box4[0])<.001:ar[j]=str(box6[0]/1000)
   elif abs(x-box4[0]-box4[2])<.001:ar[j]=str((box6[0]+box6[2])/1000)
  ll[i+3]=' '.join(ar);hits+=1
assert hits==6,hits
Path('work/six.rad').write_text('\n'.join(ll)+'\n')
# Additional dining measurements for the larger tabletop.
i6=[]
for i in range(8):
 for j in range(4):
  i6.append(len(samples));p('C_Prep_Dining','desk_dining6',box6[0]+(i+.5)*box6[2]/8,box6[1]+(j+.5)*box6[3]/4,765)
def subset(tags):return [i for i,s in enumerate(samples) if (s['room'],s['plane']) in tags or s['plane'] in tags]
i_n=subset({'night_path','night_master','night_public'})
i_c=subset({'screen_off','upward_eye_proxy'})
i_b=subset({'desk_island','island_edge_N','island_edge_S'})
base_n=len(samples)-len(i6)
def pad(d,inds=None):
 if inds is None: return d+[None]*len(i6)
 v=[None]*len(samples)
 for i,a in zip(inds,d):v[i]=a
 return v
if __name__=='__main__':
 csvout=lambda filename,cols,rows: _csv(filename,cols,rows)
 if not Path('work/final.json').exists():
  with ThreadPoolExecutor(max_workers=3) as pool:
   futures={
    'L02_nominal':(pool.submit(trace,'L02_nominal',chosen,finalw,'standard',True,list(range(base_n))),None),
    'L02_dark_low':(pool.submit(trace,'L02_dark_low',chosen,finalw,'stress',True,list(range(base_n))),None),
    'L02_cook_shadow':(pool.submit(trace,'L02_cook_shadow',chosen,finalw,'stress_body',True,i_b),i_b),
    'L02_night':(pool.submit(trace,'L02_night',chosen,nightw,'standard',True,i_n),i_n),
    'L02_cinema':(pool.submit(trace,'L02_cinema',chosen,cinw,'standard',True,i_c),i_c),
    'L02_six_seats':(pool.submit(trace,'L02_six_seats',chosen,finalw,'six',True,i6),i6)}
   a={k:pad(v.result(),inds) for k,(v,inds) in futures.items()}
  json.dump(a,open('work/final.json','w'))
 else:a=json.load(open('work/final.json'))
 for k,n in [('L02_cook_shadow','shadow_fixed'),('L02_night','night_fixed')]:
  if Path(f'work/{n}.json').exists():a[k]=json.load(open(f'work/{n}.json'))
  if k=='L02_night':
   nf=Path('work/night_fixed_patch.json')
   if nf.exists():
    b=json.load(nf.open());a[k]=pad(b['values'],b['indices'])
 for k,v in theory.items():a[k]=pad(v)
 for k,name in [('L02_nominal','master_nominal'),('L02_dark_low','master_dark'),*((k,k+'_master') for k in theory)]:
  f=W/(name+'_patch.json')
  if f.exists():
   z=json.load(f.open());
   for i,v in zip(z['indices'],z['values']):a[k][i]=v
 for k in ('dark_reserve','normal_D'):
  f=W/(k+'_patch.json')
  if f.exists():
   z=json.load(f.open());a[k]=pad(z['values'],z['indices'])
 source_rows=[]
 for ent in chosen:
  if not any(w.get(ent['g'],0) for w in (finalw,nightw,cinw)):continue
  source_rows.append([*(ent.get(k,'') for k in ('id','room','g','x','y','z','lm','k','r','kind','cone')),finalw.get(ent['g'],0),nightw.get(ent['g'],0),cinw.get(ent['g'],0),ent['note']])
 with open(R/'01_luminaire_schedule.csv','w',encoding='utf-8-sig',newline='') as fp:
  w=csv.writer(fp);w.writerow(['id','room','group','x_mm','y_mm','z_mm','nominal_lm','CCT_K','radius_m_proxy','photometric_proxy','cone_deg','daily_fraction','night_fraction','cinema_fraction','note']);w.writerows(source_rows)
 with open(R/'02_points_lux.csv','w',encoding='utf-8-sig',newline='') as fp:
  w=csv.writer(fp);w.writerow(fields+list(a))
  w.writerows([[*(s[k] for k in fields),*(round(v[i],3) if v[i] is not None else '' for v in a.values())] for i,s in enumerate(samples)])
 s=[]
 for k,d in a.items():
  for r,p in sorted({(q['room'],q['plane']) for q in samples}):
   v=values(d,r,p)
   if not v:continue
   avg,m,q,mx=metric(d,r,p)
   requirements=nom.get((r,p),('',''))
   s.append([k,r,p,len(v),*[round(x,2) for x in (avg,m,q,mx,m/max(avg,.001))],*requirements])
 with open(R/'03_metrics.csv','w',encoding='utf-8-sig',newline='') as fp:
  w=csv.writer(fp);w.writerow(['scene','room','plane','n','mean_lx','min_lx','p10_lx','max_lx','min_over_mean','target_mean','target_p10']);w.writerows(s)
 json.dump({'base_selection':sel,'A_B_C_equal_modeled_lm':details(base_lamps(grid),units),'L02_daily_modeled_lm':details(chosen,finalw),
 'n_shared_A_B_C':base_n,'n_six_seat_extra':len(i6),'nominal_ceiling_mm':2800,'stress_ceiling_mm':2650,'nominal_wall_reflectance':.60,
 'stress_wall_reflectance':.45,'design_active_sources':sum(finalw.get(q['g'],0)>0 for q in chosen),'nominal_proxy_sources_including_night':len(source_rows)},open(R/'04_comparison.json','w'),ensure_ascii=False,indent=2)
 for k in ('L02_nominal','L02_dark_low'):
  print(k)
  for r,p,g1,g2 in targets:
   avg,m,q,mx=metric(a[k],r,p);print(r,p,round(avg),round(q),round(m),'OK' if avg>=g1 and q>=g2 else 'CHECK')
 print('base',sel)
 for k,inds in [('L02_night',i_n),('L02_cinema',i_c),('L02_cook_shadow',i_b),('L02_six_seats',i6)]:
  for r,p in sorted({(samples[i]['room'],samples[i]['plane']) for i in inds}): print(k,r,p,metric(a[k],r,p))
