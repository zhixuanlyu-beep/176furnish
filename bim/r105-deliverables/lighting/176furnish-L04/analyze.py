from pathlib import Path
import csv,statistics as stats
from collections import defaultdict
p=Path('results')
v=defaultdict(list)
for a in csv.DictReader((p/'02_points.csv').open(encoding='utf-8-sig')):
 v[a['case'],a['plane']].append((tuple(a[k] for k in ('x_mm','y_mm','z_mm')),float(a['lux'])))
def scaled(full,off,plane,frac):
 a,b=v[full,plane],v[off,plane]
 assert [x for x,_ in a]==[x for x,_ in b]
 return [z+(y-z)*frac for (_,y),(_,z) in zip(a,b)]
def q(a,f):
 a=sorted(a);k=(len(a)-1)*f;i=int(k)
 return a[i]+(a[min(i+1,len(a)-1)]-a[i])*(k-i)
def metric(x): return (stats.mean(x),q(x,.10),min(x),max(x))
def fmt(x):return ' / '.join(f'{a:.1f}' for a in x)
for scene in ('normal','low_dark'):
 for plane in ('mirror_A_dense','mirror_P_dense'):
  low=scaled('M_rated_'+scene,'M_off_'+scene,plane,780/1430)
  eq=[x for _,x in v['M_eq_'+scene,plane]]
  rated=[x for _,x in v['M_rated_'+scene,plane]]
  off=[x for _,x in v['M_off_'+scene,plane]]
  fraction=(.60 if plane.startswith('mirror_A') else .65)*210/1429.3954
  est=scaled('M_rated_'+scene,'M_off_'+scene,plane,fraction)
  error=max(abs(x-y) for x,y in zip(est,eq))
  print('Mirror',scene,plane,'780 lm * same shape',fmt(metric(low)),'max linear check disagreement',round(error,2))
for scene in ('normal','dual'):
 for plane in ('island_dense','island_sink_dense'):
  for fraction in (.50,.54,.58,.62,.66,.70,1):
   a=scaled('I_rated_'+scene,'I_off_'+scene,plane,fraction)
   print('Island',scene,plane,fraction,fmt(metric(a)))
  estimate=scaled('I_rated_'+scene,'I_off_'+scene,plane,1026/1899.6711)
  eq=[x for _,x in v['I_eq_'+scene,plane]]
  print('Island',scene,plane,'max linear check disagreement',round(max(abs(x-y) for x,y in zip(eq,estimate)),2))
