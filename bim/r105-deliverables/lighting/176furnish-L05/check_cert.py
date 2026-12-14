import numpy as np
from pathlib import Path
n=0
for p in sorted(Path('results').glob('*certificate_*.npz')):
 a=np.load(p); z,m,l,u=[a[k] for k in ('z','ym','yl','yu')]
 A,b,c,bnd=[a[k] for k in ('A','b','c','bounds')]
 tol=2e-6
 eq=np.max(np.abs(c-A.T@m-l-u))
 gap=abs(c@z-(b@m+bnd[:,0]@l+bnd[:,1]@u))
 assert eq<tol and gap<tol and np.max(A@z-b)<tol,p
 assert np.max(bnd[:,0]-z)<tol and np.max(z-bnd[:,1])<tol,p
 assert np.max(m)<tol and np.min(l)>-tol and np.max(u)<tol,p
 print(p.name,'stationarity',eq,'gap',gap);n+=1
assert n>=20,n
