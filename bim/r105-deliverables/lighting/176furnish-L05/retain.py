from pathlib import Path
import sys,json,csv,numpy as np
import solve
from solve import D,R,achieved,optimize
choices=sys.argv[1:] or solve.choices
data={}
anchors={('low','desk_child'):(480,385),('low','desk_study'):(480,385),('low','desk_kitchen'):(300,230),
('low','desk_sink'):(300,200),('dual','island_dense'):(315,238),('dual','island_sink_dense'):(260,235),
('low','mirror_A_dense'):(200,160),('low','mirror_P_dense'):(200,160)}
def model(c,goal=.0):
 a,t,u=solve.build(c)
 for name,M,_,__ in t:
  sc,r,p=name.split('/')
  if (sc,p) in anchors:
   m,mi=anchors[sc,p]
   u.append(('fixed_mean/'+name,-M.mean(0),-m*(1+goal)))
   u.extend(('fixed_min/'+name,-v,-mi*(1+goal)) for v in M)
 return a,t,u
for code in choices:
 a,t,u=model(code); z=optimize(t,u,'max')
 if z:
  label=z['cert']['labels']; active=[label[i] for i in np.where(np.abs(z['cert']['ym'])>1e-7)[0]]
  np.savez_compressed(R/f'alpha_certificate_{code}.npz',**z['cert'])
  level=min(1,z['alpha'])
  a,t,u=model(code)
  w=optimize(t,u,'min',level-1e-6)
  data[code]=dict(alpha=level,limiting_constraints=active,lumen=float(w['x']@solve.lum),groups=dict(zip(solve.order,w['x'])),nominal=dict(zip(solve.order,solve.lum)),weakest=sorted(achieved(t,w['x']),key=lambda x:x[-1])[:5],gap=abs(w['fun']-w['dual'])*10000)
  np.savez_compressed(R/f'retain_certificate_{code}.npz',**w['cert'])
 print(code,data.get(code,'no feasibility'),flush=True)
if not data:raise SystemExit('no feasible candidate')
win=sorted(data,key=lambda c:(-round(data[c]['alpha'],6),data[c]['lumen']))[0]
json.dump({'winner':win,'data':data,'anchors':{'/'.join(k):v for k,v in anchors.items()}},open(R/'retained.json','w'),indent=2)
print('WIN',win,flush=True)
