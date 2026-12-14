import numpy as np,json,csv,sys
from pathlib import Path
from scipy.optimize import linprog
D=Path('work');R=Path('results')
samples=json.load(open(D/'samples.json'))
cases=['normal','low','dual','six']
choices=['L04','grid','edge','task','spot','islandShift','mix','mixD','mixWide','Dends']
targets=[
('Living','general',100,65),('C_Prep_Dining','general',100,65),('Bedroom_A','general',100,50),
('Bedroom_B','general',100,65),('Bedroom_D','general',100,50),('Study','general',150,75),
('Hall','general',75,50),('Kitchen','general',150,90),('Bath_A','general',100,65),('Bath_Public','general',100,65),
('Balcony_A','general',75,45),('Balcony_B','general',90,40),
('Kitchen','desk_kitchen',300,240),('Kitchen','desk_sink',300,220),('C_Prep_Dining','desk_coffee',300,215),
('C_Prep_Dining','desk_dining4',200,150),('Bedroom_B','desk_child',500,400),('Study','desk_study',500,400),
('C_Prep_Dining','island_dense',300,250),('C_Prep_Dining','island_sink_dense',250,225),
('Bath_A','mirror_A_dense',200,160),('Bath_Public','mirror_P_dense',200,160)]
# Set one all-on artificial-light profile; night, work/dining scenes may still use separate switches.
# Worst-decile mean is more conservative than P10; use continuous ratios, no new standalone light group.
def build(code):
 global order,lum
 arr={};tar=[];upper=[]
 caps={'mirror_A_dense':550,'mirror_P_dense':420,'upward_eye_proxy':165}
 for sc in cases:
  a=np.load(D/(code+'_'+sc+'.npz'))
  if not arr:order=list(a['groups']);lum=a['lum']
  assert list(a['groups'])==order and np.allclose(a['lum'],lum)
  M=a['mat']; rows=[samples[i] for i in a['ids']]
  arr[sc]=(M,rows)
  orders=targets if sc in ('normal','low') else ([x for x in targets if x[1].startswith('island_')] if sc=='dual' else [('C_Prep_Dining','desk_dining6',200,150)])
  for r,p,m,t in orders:
   ids=[i for i,v in enumerate(rows) if (v['room'],v['plane'])==(r,p)]
   if r=='Balcony_B':
    # Scope operating light to the 24 points in front of the washer.
    # Rear/edge service gaps remain reported, but are not a required walking/working plane.
    ids=[i for i in ids if rows[i]['y_mm']<1840]
    assert len(ids)==24
   assert ids,(sc,r,p)
   tar.append((f'{sc}/{r}/{p}',M[ids],m,t))
  if sc in ('normal','low'):
   for p,uu in caps.items():
    ids=[i for i,v in enumerate(rows) if v['plane']==p and (p!='upward_eye_proxy' or v['room']=='Living')]
    upper.extend((f'{sc}/{p}/{k}',M[k],uu) for k in ids)
 return arr,tar,upper
def optimize(tar,upper,mode='min',level=1):
 n=len(lum); alpha=mode=='max'; low=[];tail=[];cutkeys=set(); cuts=0
 for name,M,m,t in tar:
  low.append((name+'/mean',M.mean(0),m))
  tail.append((name+'/tail',M,int(np.ceil(len(M)/10)),t))
 if alpha: bounds=[(0,1)]*n+[(0,1)]
 else:bounds=[(0,1)]*n
 for i,g in enumerate(order):
  if g in ('BM1','BM2'):bounds[i]=(0,.24) # output envelope, not the non-dimmable IES test SKU
 c=np.r_[np.zeros(n),-1] if alpha else lum/10000.
 for it in range(120):
  if alpha:
   A=np.array([np.r_[-v,t] for _,v,t in low]+[np.r_[v,0] for _,v,_ in upper])
   b=np.array([0.]*len(low)+[u for _,_,u in upper])
  else:
   A=np.array([-v for _,v,t in low]+[v for _,v,_ in upper]);b=np.array([-t*level for _,_,t in low]+[u for _,_,u in upper])
  opt=linprog(c,A_ub=A,b_ub=b,bounds=bounds,method='highs',options={'dual_feasibility_tolerance':1e-8,'primal_feasibility_tolerance':1e-8})
  if not opt.success:return None
  x=opt.x[:n];lam=opt.x[-1] if alpha else level
  old=len(low)
  for name,M,k,t in tail:
   vv=M@x; ii=tuple(sorted(np.argsort(vv,kind='stable')[:k]))
   if vv[list(ii)].mean()+2e-6<t*lam:
    assert (name,ii) not in cutkeys;cutkeys.add((name,ii));low.append((name,M[list(ii)].mean(0),t));cuts+=1
  if old==len(low):
   dual=float(b@opt.ineqlin.marginals+sum(lo*gg+hi*hh for (lo,hi),gg,hh in zip(bounds,opt.lower.marginals,opt.upper.marginals)))
   assert abs(dual-opt.fun)<2e-6
   return dict(x=x,alpha=lam,fun=opt.fun,dual=dual,cuts=cuts,iterations=it+1,cert=dict(A=A,b=b,c=c,bounds=bounds,labels=np.array([k for k,_,_ in low]+[k for k,_,_ in upper]),ym=opt.ineqlin.marginals,yl=opt.lower.marginals,yu=opt.upper.marginals,z=opt.x))
 raise RuntimeError('cut loop')
def achieved(tar,x):
 rr=[]
 for name,M,m,t in tar:
  v=M@x;w=np.sort(v)[:int(np.ceil(len(v)/10))].mean()
  rr.append([name,len(v),float(v.mean()),float(w),float(v.min()),float(np.quantile(v,.10)),float(v.max()),m,t,float(min(v.mean()/m,w/t))])
 return rr
weights={}
l02=Path('input/l02_schedule.csv')
if l02.exists():
 with l02.open(encoding='utf-8-sig') as f:
  for r in csv.DictReader(f):weights[r['group']]=float(r['daily_fraction'])
def baseline(code):
 x=np.array([weights.get(g,.65) for g in order])
 if code!='spot':x[order.index('CI')]=.58
 for g,lm in [('BM1',252),('BM2',273)]:x[order.index(g)]=lm/lum[order.index(g)]
 return x
if __name__=='__main__':
 choices=sys.argv[1:] or choices
 ab={}; records=[]
 for code in choices:
  arr,t,u=build(code);best=optimize(t,u,'max');assert best
  print(code,'maximum target coverage',best['alpha'],flush=True)
  ab[code]=best['alpha']
 best_level=min(1,max(ab.values()))
 # Tie threshold only to avoid rounding a solver-computed alpha at the feasible boundary.
 level=best_level if best_level==1 else best_level-1e-6
 out={};rr=[]
 for code in choices:
  arr,t,u=build(code);best=optimize(t,u,'min',level)
  x0=baseline(code);r0=achieved(t,x0);ref=float(x0@lum)
  if best is None:
   print(code,'infeasible at shared level',level);out[code]={'max_alpha':ab[code], 'baseline':ref,'baseline_min':min(a[-1] for a in r0)};continue
  x=best['x'];ach=achieved(t,x)
  assert min(z[-1] for z in ach)>=level-2e-6
  gap=abs(best['dual']-best['fun'])*10000
  out[code]=dict(max_alpha=ab[code],solution_lm=float(x@lum),baseline=ref,baseline_min=min(a[-1] for a in r0),dual_gap_lm=gap,cut_count=best['cuts'],groups=dict(zip(order,x)),nominal_lm=dict(zip(order,lum)),baseline_groups=dict(zip(order,x0)))
  np.savez_compressed(R/f'certificate_{code}.npz',**best['cert'])
  rr.extend([code,'optimized',*a] for a in ach)
  rr.extend([code,'baseline',*a] for a in r0)
  print(code,'baseline',ref,'optimized',x@lum,'min ratio',min(z[-1] for z in ach),'cuts',best['cuts'],'gap',gap,flush=True)
 win=min((k for k,v in out.items() if 'solution_lm' in v),key=lambda k:out[k]['solution_lm'])
 print('WIN',win,level,out[win],flush=True)
 (R/'solution.json').write_text(json.dumps({'winner':win,'target_level':level,'branches':out},ensure_ascii=False,indent=2))
 with (R/'01_group_metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['branch','profile','scenario/room/plane','n','mean','tail_10pct_mean','min','p10','max','target_mean','target_tail','ratio']);w.writerows(rr)
