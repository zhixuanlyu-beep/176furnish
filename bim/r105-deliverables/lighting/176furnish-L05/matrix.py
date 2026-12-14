from pathlib import Path
exec(Path("l04.py").read_text().split("jobs=[]",1)[0])
import numpy as np
# Four complete coordinated design choices. Preserve task circuits, night circuits and furniture.
# Choice codes indicate ambient preset, island family and revised two-side mirror placement.
codes=['L04','grid','edge','task','spot','islandShift','mix','mixD','mixWide','Dends']
# night/cinema have separate controls and are not mixed into the all-on comparison
night={'H','A','AW','BA','BP','LV'} # available pre-existing circuits, not a common switch
daily=[g for g,t in finalw.items() if t>0 and g!='LV']
dense=list(dict.fromkeys([*range(len(samples))]))
def lampbank(code):
 a=[]
 centers={'grid':grid,'edge':edge,'task':layered}.get(code, {})
 if code in ('mix','mixD','mixWide','Dends'):
  centers={'D':layered['D'],'F':grid['F']}
  if code!='mix':
   centers['D']=[(730,-4330),(3060,-3470),(3060,-5920)]
  if code=='Dends':centers['D']=[(860,-4620),(3540,-3285),(3540,-6020)]
 for q in chosen:
  g=q['g']
  if g in ('BM1','BM2','CI','LV'):continue
  if g in centers:
   i=int(q['id'].split('-')[-1])-1
   q=dict(q,x=centers[g][i][0],y=centers[g][i][1])
  if code=='mixWide':
   # Nominal flux envelopes for procurement, not change in shape or an existing driver setting.
   q=dict(q,lm=q['lm']*{'D':1.16,'BT':1.25,'FT':1.25,'F':1.12,'B':1.12,'LA':1.22,'A':1.12,'AW':1.10,'K':1.12,'KT':1.12,'BP':1.13}.get(g,1))
  a.append(q)
 if code=='spot':a+=island['L02_3']
 return a
def physical(code,h):
 a=lampbank(code)
 rad=lights(a,dict.fromkeys(daily,1),h)
 names={}
 nominal={}
 for q in a:
  names['s'+q['id'].replace('-','_')]=q['g']
  nominal[q['g']]=nominal.get(q['g'],0)+q['lm']
 if code!='spot':
  rad+=islandies(h,(2.69,3.51),'rated',-.47 if code=='islandShift' else -.575)
  for j in range(2):names[f'i{j}_light']='CI'
  nominal['CI']=2*defs['island'][0]
 # Reference mirror profile in both bathrooms used only as optic template, not purchase/installation approval.
 mir=mirrories('rated')
 rot=('-rx','-90','-ry','-90','-rz','-90')
 a0=transform('mirror','BM20',1,rot,(1.525,1.420,1.630))
 a1=transform('mirror','BM20',1,rot,(1.525,1.400,1.630))
 assert mir.count(a0)==1
 rad+=mir.replace(a0,a1)
 for g in ('BM1','BM2'):
  nominal[g]=2*defs['mirror'][0]
  for j in range(2):names[g+str(j)+'_light']=g
 return rad,names,nominal
def compute(code,sc,scene,split=False):
 h=2.65 if scene.startswith('stress') else 2.8
 a,names,nom=physical(code,h)
 key=code+'_'+sc; out=D/(key+'.npz')
 if out.exists():return key
 rr=D/(key+'.rad');rr.write_text(a)
 oo=D/(key+'.oct')
 with oo.open('wb') as f:sp.run(['oconv','-f',str(D/(scene+'.rad')),str(rr)],stdout=f,check=True)
 # dual scene only consumes island points. Six-seat dining variant receives only dining points.
 ids=iI if sc=='dual' else i6 if sc=='six' else dense
 md=D/(key+'.mods');md.write_text('\n'.join(names)+'\n')
 cmd=['rcontrib','-n','2','-I+','-V+','-h','-faa','-u-','-ab','2','-ad','128','-aa','0','-lw','.0001','-dj','0','-dt','0','-dc','1','-M',str(md),str(oo)]
 raw=sp.check_output(cmd,input=points([samples[i] for i in ids]),text=True)
 m=np.fromstring(raw,sep=' ').reshape(len(ids),len(names),3)@np.array([.265,.670,.065])*179
 assert np.isfinite(m).all() and (m>=0).all()
 groups=sorted(nom)
 mat=np.column_stack([m[:,[j for j,g in enumerate(names.values()) if g==k]].sum(1) for k in groups])
 np.savez_compressed(out,mat=mat,ids=ids,groups=groups,lum=[nom[g] for g in groups])
 print(key,mat.shape,float(np.max(mat)),flush=True)
 return key
if __name__=='__main__':
 import sys
 cc=sys.argv[1:] or codes
 targets5=[(c,s,k) for s,k in [('normal','standard'),('low','stress'),('dual','stress_dual'),('six','six')] for c in cc]
 with ThreadPoolExecutor(max_workers=3) as p:
  for z in p.map(lambda x:compute(*x),targets5):print('done',z,flush=True)
 json.dump(samples,open('work/samples.json','w'),ensure_ascii=False)
