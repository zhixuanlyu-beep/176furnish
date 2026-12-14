#!/usr/bin/env python3
"""Targeted L03 comparison, same volume/config as 176furnish L02."""
from final_design import *
import itertools
from pathlib import Path
import statistics as stats
# Common grid at countertop concepts; trim samples 65 mm inward from edges.
start=len(samples)
def add(room,plane,xx,yy,z,n=(0,0,1)):
 for x,y in itertools.product(xx,yy):p(room,plane,x,y,z,n)
add('C_Prep_Dining','island_dense',range(2370,3861,125),range(-905,-281,100),865)
add('C_Prep_Dining','island_sink_dense',range(3470,3791,80),range(-685,-346,80),865)
add('Bath_A','mirror_A_dense',range(690,1091,100),[9440,9495,9550],0,(0,1,0))
add('Bath_Public','mirror_P_dense',[1020,1075,1130],range(1475,1926,90),0,(1,0,0))
vpts=[x for x in samples[start:] if x['plane'].startswith('mirror')]
samples[:]=[x for x in samples if not (x in vpts)]
for q in vpts:
 for z in (1510,1600,1690,1780):samples.append({**q,'z_mm':z})
def mkcase(n,people):
 file=Path('work/'+n+'.rad')
 if n.startswith('stress'):s=Path('work/stress.rad').read_text()
 else:s=Path('work/standard.rad').read_text()
 s+=''.join(body(f'person{i}',*b) for i,b in enumerate(people))
 file.write_text(s)
 return n
cases=[
 ('normal','standard'),
 ('low_dark','stress'),
 ('north_sink',mkcase('stress_north_sink',[(3570,-60,430,250,1.65)])),
 ('south_prep',mkcase('stress_south_prep',[(2780,-1130,430,250,1.78)])),
 ('dual',mkcase('stress_dual',[(3570,-60,430,250,1.65),(2780,-1130,430,250,1.78)])),
 ('north_mid',mkcase('stress_north_mid',[(3100,-60,430,250,1.78)])),
]
def new(g, coords, total, room, kelvin, kind='spot', cone=84, radius=.095):
 return [dict(id=f'{g}-{i+1:02d}',room=room,g=g,x=x,y=y,z=z,lm=total*frac,k=kelvin,kind=kind,cone=cone,r=radius,note=note)
   for i,(x,y,z,frac,note) in enumerate(coords)]
t0=2160
island={'L02_3': [x for x in chosen if x['g']=='CI'],
 'I2_center':new('CI',[(2660,-580,2700,.5,'west'),(3530,-580,2700,.5,'east')],t0,'C_Prep_Dining',3500,'spot',84),
 'I2_stagger':new('CI',[(2560,-780,2700,.5,'south-west'),(3635,-360,2700,.5,'north-east')],t0,'C_Prep_Dining',3500,'spot',84),
 'I3_edges':new('CI',[(2390,-570,2700,.34,'west end'),(3080,-570,2700,.29,'centre'),(3820,-570,2700,.37,'sink end')],t0,'C_Prep_Dining',3500,'spot',84),
 'I2_linear':new('CI',[(2430,-575,2550,.20,'model subsegment of west linear lamp'),(2710,-575,2550,.15,'model subsegment of west linear lamp'),(2950,-575,2550,.15,'model subsegment of west linear lamp'),(3260,-575,2550,.10,'model subsegment of east linear lamp'),(3510,-575,2550,.16,'model subsegment of east linear lamp'),(3760,-575,2550,.24,'model subsegment of east linear lamp')],t0,'C_Prep_Dining',3500,'diffuse',radius=.105)}
m0=420
mirror=[a for a in chosen if a['g'] in ('BM1','BM2')]
mirrors={'L02_high':mirror,
 'M2_sides':new('BM1',[(540,9810,1630,.5,'left'),(1220,9810,1630,.5,'right')],m0,'Bath_A',3500,'diffuse',radius=.11)+new('BM2',[(1515,1430,1630,.5,'left'),(1515,1990,1630,.5,'right')],m0,'Bath_Public',3500,'diffuse',radius=.11),
 'M1_vertical':new('BM1',[(1220,9810,1480,.35,'same fixture low segment'),(1220,9810,1640,.35,'same fixture middle segment'),(1220,9810,1800,.3,'same fixture high segment')],m0,'Bath_A',3500,'diffuse',radius=.07)+new('BM2',[(1515,1950,1480,.35,'same fixture low segment'),(1515,1950,1640,.35,'same fixture middle segment'),(1515,1950,1800,.3,'same fixture high segment')],m0,'Bath_Public',3500,'diffuse',radius=.07)}
def relevant(k):return [i for i,q in enumerate(samples) if q['plane'].startswith(k) and (q['plane'].endswith('dense'))]
iI=relevant('island');iM=relevant('mirror')
def calc(entry,strict=False):
 key,case,variant,ids,gr,w0=entry
 if strict:key=key+'_check'
 a=[x for x in chosen if x['g'] not in gr]+variant
 return key,trace(key,a,w0,case,strict,ids)
def write_csv(fname,head,rows):
 with open(R/fname,'w',encoding='utf-8-sig',newline='') as fp:
  w=csv.writer(fp);w.writerow(head);w.writerows(rows)
if __name__=='__main__':
 jobs=[]
 for k,v in island.items():
  for cname,case in cases:jobs.append((k+'_'+cname,case,v,iI,{'CI'},finalw))
 for k,v in mirrors.items():
  for cname,case in cases[:2]:jobs.append((k+'_'+cname,case,v,iM,{'BM1','BM2'},finalw))
 with ThreadPoolExecutor(max_workers=4) as pool:
  raw=dict(pool.map(calc,jobs))
 packs={}
 for k,case,variant,ids,gr,w in jobs:
  packs[k]=[(samples[i],v) for i,v in zip(ids,raw[k])]
 def metrics(p):
  return [len(p),stats.mean(p),quant(p,.10),min(p),quant(p,.90),max(p)]
 def compare(packs):
  m=[]
  for k,p0 in packs.items():
   for plane in sorted(set(x['plane'] for x,_ in p0)):
    vals=[v for x,v in p0 if x['plane']==plane]
    m.append([k,plane,*metrics(vals)])
  return m
 table=compare(packs)
 write_csv('01_case_stats.csv',['case','plane','n','mean','p10','min','p90','max'],table)
 write_csv('02_case_points.csv',['case']+fields+['lux'],[[k,*(x[f] for f in fields),v] for k,p0 in packs.items() for x,v in p0])
 for d in table:print(d[0],d[1],*map(lambda x:round(x,1),d[2:]),flush=True)
 json.dump({'island':island,'mirrors':mirrors,'cases':cases,'packs':packs},open('work/pack.json','w'),ensure_ascii=False)
