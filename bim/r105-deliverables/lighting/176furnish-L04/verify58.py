# Load the shared L04 functions, without taking the full sweep again.
from pathlib import Path
exec(Path("l04.py").read_text().split("jobs=[]",1)[0])
def job(item):
 name,case=item
 h=2.65 if case.startswith('stress') else 2.8
 r=''.join(transform('island',f'i{i}',.58,(),(x,-.575,h-.100+.018)) for i,x in enumerate((2.69,3.51)))
 vv=sim('I_58_'+name,case,r,ib,iI)
 ret=[]
 raw=[]
 for pl in sorted(set(samples[i]['plane'] for i in iI)):
  v=[x for i,x in zip(iI,vv) if samples[i]['plane']==pl]
  ret.append([name,pl,len(v),stats.mean(v),quant(v,.1),min(v),max(v)])
 for i,z in zip(iI,vv):raw.append([name,*[samples[i][f] for f in fields],z])
 return ret,raw
with ThreadPoolExecutor(max_workers=2) as pool:
 pairs=list(pool.map(job,[cases[0],cases[4]]))
write_csv('04_island_58pct_direct.csv',['case','plane','n','mean','p10','min','max'],sum([x[0] for x in pairs],[]))
write_csv('05_island_58pct_points.csv',['case']+fields+['lux'],sum([x[1] for x in pairs],[]))
