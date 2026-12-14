from matrix import *
from assess import scaled
import solve
v=json.load(open('results/retained.json')); win=v['winner']; bb=v['data'][win]
solve.build('L04'); base=dict(zip(solve.order,solve.baseline('L04')))
# Entire guest measurement plane, both alternatives, second solver and different ray settings.
# Use two bounces and more samples to compare with the screening matrix at the same bounce depth.
ids=[i for i,s in enumerate(samples) if s['room']=='Bedroom_D' and s['plane']=='general']
def f(item):
 k,code,w=item
 rd,mo,lm=physical(code,2.65)
 out=sim('spotD_'+k,'stress',scaled(rd,mo,w),[],ids,settings={},ab='2',ad='256')
 return [k,code,len(out),stats.mean(out),stats.mean(sorted(out)[:math.ceil(len(out)*.1)]),min(out),quant(out,.1),max(out)]
with ThreadPoolExecutor(max_workers=2) as pool:
 rr=list(pool.map(f,[('base','L04',base),('optimized',win,bb['groups'])]))
write_csv('05_guest_direct.csv',['profile','branch','n','mean','tail','min','p10','max'],rr)
print(rr)
