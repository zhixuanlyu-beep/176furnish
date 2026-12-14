from l03 import *
from pathlib import Path
from hashlib import sha256
from os import environ
from functools import lru_cache
from math import pi, sin, radians
D=Path('work').resolve()
environ['RAYPATH']=str(D)+':'+environ['RAYPATH']
def ies_flux(code):
 a=list(map(float,Path(f'input/{code}.ies').read_text().split('TILT=NONE')[1].split()))
 n,m=map(int,a[3:5]); va=a[13:13+n]; ha=a[13+n:13+n+m]
 assert ha[0]==0 and ha[-1]==90 and va[0]==0 and va[-1]==180
 assert len(a)==13+n+m+n*m and a[5:7]==[1,2]
 rows=[a[13+n+m+i*n:13+n+m+(i+1)*n] for i in range(m)]
 k=[sum((d[j]*sin(radians(va[j]))+d[j+1]*sin(radians(va[j+1])))/2*radians(va[j+1]-va[j]) for j in range(n-1)) for d in rows]
 flux=sum((k[j]+k[j+1])/2*radians(ha[j+1]-ha[j])*4 for j in range(m-1))*a[2]*a[10]
 print(code,'file_lm',a[1],'integrated_lm',round(flux,4),'nadir_cd',rows[0][0],'sha256',sha256(Path(f'input/{code}.ies').read_bytes()).hexdigest(),flush=True)
 return flux,rows[0][0]
defs={}
for code in ['island','mirror']:
 pfile=Path(f'input/{code}.ies').resolve()
 defs[code]=ies_flux(code)
 sp.run(['ies2rad','-o',code,str(pfile)],cwd=D,check=True)
@lru_cache(None)
def transform(code,tag,scale,angles,xyz):
 a=sp.check_output(['xform','-n',tag,*angles,'-t',*map(str,xyz),code+'.rad'],cwd=D,text=True)
 a,n=re.subn(r'(?m)^3[ \t]+1[ \t]+1[ \t]+1[ \t]*$', '3 '+(' '.join([str(scale)]*3)),a)
 assert n==1,a[:1800]
 return a.replace(code+'_dist',tag+'_dist').replace(code+'_light',tag+'_light')
def islandies(h,xs,mode,y=-.575):
 return ''.join(transform('island',f'i{i}',1 if mode=='rated' else 1026/defs['island'][0],(),(x,y,h-.100+.018)) for i,x in enumerate(xs))
def mirrories(mode):
 material=[]
 for g,aa,delta,pts in [('BM1',('-rx','-90','-ry','-90'),(0,.010,0),[(.490,9.810,1.630),(1.190,9.810,1.630)]),('BM2',('-rx','-90','-ry','-90','-rz','-90'),(.010,0,0),[(1.515,1.420,1.630),(1.515,2.030,1.630)])]:
  for i,p0 in enumerate(pts):
   ctr=tuple(u+v for u,v in zip(delta,p0))
   material.append(transform('mirror',g+str(i),1 if mode=='rated' else 210*finalw[g]/defs['mirror'][0],aa,ctr))
 return ''.join(material)
def sim(key,case,rads,lamps,ids,settings=finalw,ab='3',ad='768'):
 rad=D/(key+'.rad'); rad.write_text(lights(lamps,settings,2.65 if case.startswith('stress') else 2.8)+rads)
 octf=D/(key+'.oct')
 with octf.open('wb') as f:sp.run(['oconv','-f',str(D/(case+'.rad')),str(rad)],stdout=f,check=True)
 return trace_o(octf,points([samples[i] for i in ids]),ab,ad)
def trace_o(path,pts,ab,ad):
 raw=sp.check_output(['rtrace','-n','2','-I+','-h','-ov','-u-','-ab',ab,'-ad',ad,'-aa','.12','-as','96','-dt','0','-dc','1','-lw','.00003',str(path)],input=pts,text=True)
 return [179*sum(x*y for x,y in zip((.265,.670,.065),map(float,line.split()))) for line in raw.splitlines()]
# Relative-axis tests at 10 m independently confirm xform orientation and near-nadir cd.
for code,rot,pos in [('island',(),(0,0,-10)),('mirror',('-rx','-90','-ry','-90'),(0,-10,0)),('mirror',('-rx','-90','-ry','-90','-rz','-90'),(-10,0,0))]:
 rr=D/'test.rad';rr.write_text(transform(code,'test',1,rot,(0,0,0)))
 oo=D/'test.oct'
 with oo.open('wb') as f:sp.run(['oconv','-f',str(rr)],stdout=f,check=True)
 v,=trace_o(oo,' '.join(map(str,(*pos,*[-x/10 for x in pos])))+'\n','0','768')
 expected=defs[code][1]/100
 print(code,rot,'lux_10m',v,'expected',expected,flush=True)
 assert abs(v/expected-1)<.035,(v,expected)
lin=[dict(a,z=2700) for a in island['I2_linear']]
sides=new('BM1',[(490,9810,1630,.5,'left'),(1190,9810,1630,.5,'right')],420,'Bath_A',3500,'diffuse',radius=.045)+new('BM2',[(1420,0,0,.5,'left'),(2030,0,0,.5,'right')],420,'Bath_Public',3500,'diffuse',radius=.045)
for a in sides:
 if a['g']=='BM2':a['x'],a['y'],a['z']=1515,a['x'],1630
ib=[x for x in chosen if x['g']!='CI']
mb=[x for x in chosen if x['g'] not in ('BM1','BM2')]
jobs=[]
for name,c in (cases[0],cases[4]):
 h=2.8 if name=='normal' else 2.65
 for tag,rads,ls in [
   ('I_off','',ib),('I_L02','',ib+island['L02_3']),('I_L03','',ib+lin),
   ('I_eq',islandies(h,(2.69,3.51),'eq'),ib),('I_rated',islandies(h,(2.69,3.51),'rated'),ib),
   ('I_eq_shiftN',islandies(h,(2.69,3.51),'eq',-.47),ib),
   ('I_eq_shiftS',islandies(h,(2.69,3.51),'eq',-.68),ib),
 ]:jobs.append((tag+'_'+name,c,rads,ls,iI))
for name,c in cases[:2]:
 for tag,rads,ls in [('M_off','',mb),('M_L02','',mb+mirror),('M_L03','',mb+sides),('M_eq',mirrories('eq'),mb),('M_rated',mirrories('rated'),mb)]:
  jobs.append((tag+'_'+name,c,rads,ls,iM))
with ThreadPoolExecutor(max_workers=4) as pool:
 vals=list(pool.map(lambda args:sim(*args),jobs))
rows=[];raw=[]
for (key,_,_,_,ids), vv in zip(jobs,vals):
 assert len(ids)==len(vv) and all(v>=0 and math.isfinite(v) for v in vv)
 for plane in sorted(set(samples[i]['plane'] for i in ids)):
  arr=[v for i,v in zip(ids,vv) if samples[i]['plane']==plane]
  row=[key,plane,len(arr),stats.mean(arr),quant(arr,.1),min(arr),max(arr)]
  print(*row[:3],*(round(k,2) for k in row[3:]),flush=True); rows.append(row)
 raw.extend([key,*[samples[i][f] for f in fields],v] for i,v in zip(ids,vv))
write_csv('01_metrics.csv',['case','plane','n','mean','p10','min','max'],rows)
write_csv('02_points.csv',['case']+fields+['lux'],raw)
