from matrix import *
ss=json.load(open('results/retained.json')); c=ss['winner']; g=ss['data'][c]
u=[]
for a in lampbank(c):
 v=g['groups'][a['g']]
 u.append([a['id'],a['room'],a['g'],a['x'],a['y'],a['z'],a['lm'],a['lm']*v,a['note']])
for i,x in enumerate([2690,3510],1):
 u.append([f'CI-{i:02d}','C_Prep_Dining','CI',x,-575,2700,g['nominal']['CI']/2,g['nominal']['CI']/2*g['groups']['CI'],'厂家 IES 光学参考，不指定此灯具；坐标指下出光面'])
for k,pts,r in [('BM1',[(490,9810),(1190,9810)],'Bath_A'),('BM2',[(1515,1400),(1515,2030)],'Bath_Public')]:
 for i,(x,y) in enumerate(pts,1):
  u.append([f'{k}-{i:02d}',r,k,x,y,1630,'未定采购额定值',g['nominal'][k]/2*g['groups'][k],'实际低输出型号未定'])
write_csv('04_scene_schedule.csv',['id','room','group','x_mm','y_mm','z_mm','proxy_nominal_lm','optimized_output_lm','note'],u)
