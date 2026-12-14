#!/usr/bin/env python3
"""Same-sensor artificial illumination comparison and sensitivity, 176furnish L02."""
from pathlib import Path
import csv, math, json, re, subprocess as sp, statistics as st
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
R=Path('results'); W=Path('work')
R.mkdir(exist_ok=True);W.mkdir(exist_ok=True)
L=json.load(open('layout.json')); S=json.load(open('scheme.json'))
src=list(csv.DictReader(open('input/01_luminaires.csv',encoding='utf-8-sig')))
samples=list(csv.DictReader(open('input/02_grid_lux.csv',encoding='utf-8-sig')))
fields=['room','plane','x_mm','y_mm','z_mm','nx','ny','nz']
samples=[{k:(v if k in fields[:2] else float(v)) for k,v in a.items() if k in fields} for a in samples if a['room']!='external']
def p(room,plane,x,y,z,n=(0,0,1)):
 samples.append(dict(zip(fields,(room,plane,x,y,z,*n))))
# Near working surfaces, wallwash planes and bed / sofa viewing directions.
for i in range(8):
 x=2375+(i+.5)*1425/8
 p('C_Prep_Dining','island_edge_N',x,-340,865)
 p('C_Prep_Dining','island_edge_S',x,-850,865)
for j in range(7):
 p('Living','wall_vertical',-4010,-4100+j*650,1500,(1,0,0))
for x,y in [(3200,8200),(3200,8475),(3200,8800),(2840,8800),(2480,8800),(2120,8800),(1800,9080),(1510,9080)]:
 p('Bedroom_A','night_master',x,y,50)
for i in range(5):
 p('Bath_A','night_master',1180-i*245,9090,50)
for i in range(4):
 p('Bath_Public','night_public',360+i*245,1710,50)
for x,y,room in [(-3500,-1350,'Living'),(-3500,-2250,'Living'),(4300,9180,'Bedroom_A'),(5200,9180,'Bedroom_A'),(1050,5450,'Bedroom_B'),(1720,-3650,'Bedroom_D')]:
 p(room,'upward_eye_proxy',x,y,1150 if room=='Living' else 830,(0,0,1))
def inside(x,y,box):
 a,b,w,h=box;return a<=x<=a+w and b<=y<=b+h
def points(data):
 return ''.join(' '.join(str(a[k]*.001 if k in ('x_mm','y_mm','z_mm') else a[k]) for k in fields[2:])+'\n' for a in data)
(W/'points.pts').write_text(points(samples))
# For fair A/B/C: hold all counts, dimming, modeled emitted lumens, geometry, task source types and sensor values constant.
grid={
 'A':[(2550,7080),(5310,7080),(2550,8970),(5310,8970),(3910,8030)],
 'B':[(1550,3830),(3050,3830),(2300,5310)],
 'F':[(-2425,3670),(-460,3670),(-2425,5315),(-460,5315)],
 'L':[(-3220,-4040),(-1330,-4040),(-3220,-2130),(-1330,-2130),(-3220,-260),(-1330,-260)],
 'C':[(860,-1000),(3090,-1000),(1940,-2200)],
 'D':[(950,-4140),(2980,-4140),(1990,-5380)],
}
edge={
 'A':[(2020,6660),(5930,6640),(2010,9230),(6080,9230),(3440,9330)],
 'B':[(1100,3730),(3460,3750),(3150,5500)],
 'F':[(-2680,3410),(-220,3410),(-2650,5550),(-180,5550)],
 'L':[(-3620,-4520),(-675,-4490),(-3650,-2150),(-545,-2090),(-3600,540),(-580,-610)],
 'C':[(590,-2510),(3540,-2420),(3570,-420)],
 'D':[(640,-3680),(3350,-3660),(2880,-5670)],
}
layered={
 'A':[(2580,7020),(4600,6840),(5930,7580),(5980,9160),(2650,9070)],
 'B':[(1380,4010),(2960,4410),(2510,5320)],
 'F':[(-2450,3590),(-860,3660),(-2570,4910),(-910,5130)],
 'L':[(-2670,-4620),(-2720,-2930),(-2670,-1100),(-2340,580),(-915,-4100),(-1030,-1670)],
 'C':[(710,-1530),(1690,-1510),(3140,-1770)],
 'D':[(650,-3920),(2850,-4080),(1890,-5620)],
}
for opts in [grid,edge,layered]:
 for g,ps in opts.items():
  key=next(x[0] for x in S['spec'] if x[1]==g)
  assert all(any(inside(x,y,b) for b in L['rooms'][key]) for x,y in ps),(g,ps)
basegroups={a[1] for a in S['spec']}
# L02 baseline task source excludes any dominant pendant: two shielded ceiling spots, independently dimmable.
def base_lamps(opts):
 out=[]; cnt=defaultdict(int)
 for row in src:
  g=row['group']; cnt[g]+=1
  x,y,z,lm,kelvin,r=map(float,[row['x_mm'],row['y_mm'],row['z_mm'],row['nominal_lm'],row['nominal_CCT_K'],row['disc_radius_m_model_only']])
  if g=='CT':continue
  if g in opts:x,y=opts[g][cnt[g]-1]
  kind='diffuse'
  if g in ('AR1','AR2','BR','DR'):kind='spot'
  out.append(dict(id=row['id'],room=row['room'],g=g,x=x,y=y,z=z,lm=lm,k=kelvin,r=r,kind=kind,note=row['note']))
 for i,x in enumerate((980,1940),1):
  out.append(dict(id=f'CT-{i:02}',room='C_Prep_Dining',g='CT',x=x,y=-525,z=2700,lm=650,k=3000,r=.085,kind='spot',note='低眩光中宽束，餐桌独控；两灯非吊灯'))
 return out
units={**dict.fromkeys(basegroups,1),**dict.fromkeys(('CT','CI','CC','KT','BT','FT','LR','AR1','AR2','BR','DR','BM1','BM2','BS','HS','LT'),1),'H':.65,'L':.70,'C':.65,'CT':.64,'K':.60,'KT':.49,'CC':.65,'BM1':.60,'BM2':.65}
# Radiance spotlight cone with the same emitted lumen normalization as diffuse disk,
# truncated Lambertian irradiance at half cone angle: flux = L * area * pi * sin(theta)^2.
def lights(lamps,weights,h=2.8):
 result=''
 for a in lamps:
  g=a['g']; weight=weights.get(g,0)
  if weight<=0:continue
  x,y,z,r=(a[k] for k in ('x','y','z','r'))
  if z>=2650:z+=round((h-2.8)*1000)
  N=(0,-1,0) if g=='BM1' else (-1,0,0) if g=='BM2' else (0,0,-1)
  tilt=N
  if 'aim' in a:
   z0=a['z']; pp=a['aim'];raw=[pp[0]-x,pp[1]-y,pp[2]-z0]; dn=math.sqrt(sum(v*v for v in raw));tilt=tuple(v/dn for v in raw);N=tilt
  label=a['id'].replace('-','_')
  spot=a['kind']=='spot'; a0=a.get('cone',74); factor=math.sin(math.radians(a0/2))**2 if spot else 1
  v=a['lm']*weight/(179*math.pi**2*r*r*factor)
  if spot: result+=f'void spotlight s{label}\n0\n0\n7 {v:.10f} {v:.10f} {v:.10f} {a0} '+' '.join(map(str,tilt))+'\n'
  else: result+=f'void light s{label}\n0\n0\n3 {v:.10f} {v:.10f} {v:.10f}\n'
  result+=f's{label} ring r{label}\n0\n0\n8 {x*.001:.6f} {y*.001:.6f} {z*.001:.6f} '+' '.join(map(str,N))+f' 0 {r}\n'
 return result
shell=Path('input/shell.rad').read_text()
def shell_at(height=2.8,wall=.60):
 q=shell.replace('0.600000 0.600000 0.600000 0 0',f'{wall:.6f} {wall:.6f} {wall:.6f} 0 0',1).replace('5 0.6 0.6 0.6 0 0',f'5 {wall} {wall} {wall} 0 0',1)
 if height!=2.8:
  ll=q.splitlines()
  for i,line in enumerate(ll):
   if line.split()[:1] and len(line.split())==3 and line.split()[1]=='polygon':
    a=ll[i+3].split()
    for j in range(3,len(a),3):
     if abs(float(a[j])-2.8)<.0001:a[j]=f'{height:.6f}'
    ll[i+3]=' '.join(a)
  q='\n'.join(ll)+'\n'
 return q
(W/'standard.rad').write_text(shell)
(W/'stress.rad').write_text(shell_at(2.65,.45))
def trace(name,a,w,case='standard',strict=False,subset=None):
 rad=W/(name+'.rad'); rad.write_text(lights(a,w,2.65 if case.startswith('stress') else 2.8))
 octf=W/(name+'.oct')
 with octf.open('wb') as out:
  sp.run(['oconv','-f',str(W/(case+'.rad')),str(rad)],stdout=out,check=True)
 with (W/'points.pts').open('rb') as f:
  cmd=['rtrace','-n','2','-I+','-h','-ov','-u-','-ab','3' if strict else '2','-ad','768' if strict else '384','-aa','.12','-as','96','-dt','0','-dc','1','-lw','.00003',str(octf)]
  if subset is None: raw=sp.check_output(cmd,stdin=f,text=True)
  else:raw=sp.check_output(cmd,input=points([samples[i] for i in subset]),text=True)
 vals=[179*sum(x*y for x,y in zip((.265,.670,.065),map(float,ln.split()))) for ln in raw.splitlines()]
 assert len(vals)==(len(samples) if subset is None else len(subset))
 assert all(v>=0 and math.isfinite(v) for v in vals)
 return vals
def quant(values,p):
 v=sorted(values); pos=(len(v)-1)*p;i=int(pos);return v[i]+(v[min(i+1,len(v)-1)]-v[i])*(pos-i)
def values(data,room,plane):return [v for s,v in zip(samples,data) if v is not None and (s['room'],s['plane'])==(room,plane)]
def metric(d,r,p):
 v=values(d,r,p)
 return (st.mean(v),min(v),quant(v,.10),max(v)) if v else (0,0,0,0)
base_quality=['Living','C_Prep_Dining','Bedroom_A','Bedroom_B','Bedroom_D','Study','Hall']
def quality(d):
 return [round(metric(d,room,'general')[2],1) for room in base_quality]
def details(lamps,w):
 return round(sum(a['lm']*w.get(a['g'],0) for a in lamps),1)
if __name__=='__main__':
 comp={'A_grid':base_lamps(grid),'B_edge':base_lamps(edge),'C_task':base_lamps(layered)}
 if not Path('work/abc.json').exists():
  with ThreadPoolExecutor(max_workers=3) as pool:
   ans={k:pool.submit(trace,k,v,units) for k,v in comp.items()}
   d={k:v.result() for k,v in ans.items()}
  json.dump(d,open('work/abc.json','w'))
 else:d=json.load(open('work/abc.json'))
 for k,v in d.items():print(k,details(comp[k],units),quality(v),flush=True)
