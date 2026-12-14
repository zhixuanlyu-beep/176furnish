from matrix import *
import solve
def scaled(rads,names,x):
 lines=rads.splitlines()
 for i,line in enumerate(lines):
  q=line.split()
  if len(q)==3 and q[1] in ('light','spotlight') and q[2] in names:
   a=lines[i+3].split();assert a[0] in ('3','7'),(q,a)
   for j in (1,2,3):a[j]=str(float(a[j])*x.get(names[q[2]],0))
   lines[i+3]=' '.join(a)
 return '\n'.join(lines)+'\n'
def main():
 data=json.load(open('results/retained.json'));win=data['winner']; b=data['data'][win]
 solve.build('L04'); baseline=dict(zip(solve.order,solve.baseline('L04')))
 rr=[]
 compare=[('L04','base',baseline),(win,'optimized',b['groups'])]
 sc=[('low','stress'),('dual','stress_dual'),('six','six')]
 important={'desk_child','desk_study','desk_kitchen','desk_sink','mirror_A_dense','mirror_P_dense','upward_eye_proxy'}
 def job(k):
  name,code,weights,short,scene=k
  H=2.65 if scene.startswith('stress') else 2.8
  rad,mods,nom=physical(code,H); rd=scaled(rad,mods,weights)
  ids=iI if short=='dual' else i6 if short=='six' else [i for i in dense if samples[i]['plane'] in important or (samples[i]['plane']=='general' and samples[i]['room']=='Bedroom_D')]
  val=sim('direct2_'+name+'_'+short,scene,rd,[],ids,settings={},ab='2',ad='256')
  out=[]
  for r,p in sorted({(samples[i]['room'],samples[i]['plane']) for i in ids}):
   v=np.array([x for x,i in zip(val,ids) if (samples[i]['room'],samples[i]['plane'])==(r,p)])
   out.append([name,code,short,r,p,len(v),v.mean(),np.sort(v)[:int(np.ceil(len(v)*.1))].mean(),v.min(),np.quantile(v,.1),v.max()])
  print(name,code,short,len(ids),flush=True)
  return out
 keys=[(n,c,x,p,s) for p,s in sc for c,n,x in compare]
 with ThreadPoolExecutor(max_workers=3) as pool:
  for v in pool.map(job,keys):rr+=v
 write_csv('03_direct256.csv',['profile','candidate','scenario','room','plane','n','mean','tail','min','p10','max'],rr)
if __name__=='__main__':main()
