"""Independent layout study, rectilinear clearance routing and 3D direct-sun rays.

No current furniture mutation, no current projection reused for alternatives.
Solar coordinates: NOAA fractional-year approximation, azimuth clockwise from north.
Path search uses obstacle-expanded visibility grids, axis-aligned square body (no
rotation). Widths are lower bounds sampled in 25 mm steps, not code compliance.
"""
import copy, datetime, hashlib, html, json, math
from collections import deque
from pathlib import Path
from bed_geometry import parts
from wardrobe_geometry import capacity
R=Path(__file__).resolve().parents[1]
def read(p): return json.loads((R/p).read_text(encoding='utf-8'))
def sha(p): return hashlib.sha256((R/p).read_bytes()).hexdigest()
def inside(p,b): return b[0]<=p[0]<=b[0]+b[2] and b[1]<=p[1]<=b[1]+b[3]
def overlap(a,b): return min(a[0]+a[2],b[0]+b[2])>max(a[0],b[0])+1e-6 and min(a[1]+a[3],b[1]+b[3])>max(a[1],b[1])+1e-6
def expand(b,e): return [b[0]-e,b[1]-e,b[2]+2*e,b[3]+2*e]
def center(b): return [b[0]+b[2]/2,b[1]+b[3]/2]
def solar(date,h,a):
    dt=datetime.date.fromisoformat(date);n=dt.timetuple().tm_yday
    g=2*math.pi/365*(n-1+(h-12)/24)
    eq=229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
    dec=.006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g)-.002697*math.cos(3*g)+.00148*math.sin(3*g)
    solar_minutes=h*60+eq+4*a['longitude_deg']-60*a['utc_offset_hours']
    ha=math.radians(solar_minutes/4-180);lat=math.radians(a['latitude_deg'])
    east=-math.cos(dec)*math.sin(ha)
    north=math.cos(lat)*math.sin(dec)-math.sin(lat)*math.cos(dec)*math.cos(ha)
    up=math.sin(lat)*math.sin(dec)+math.cos(lat)*math.cos(dec)*math.cos(ha)
    return {'altitude_deg':math.degrees(math.asin(up)), 'azimuth_deg':math.degrees(math.atan2(east,north))%360,'solar_minutes':solar_minutes,'direction':[east,north,up]}

def ray_box(p,v,b):
    """Positive-ray slab intersection with [x,y,z,w,d,h]."""
    lo,hi=1e-5,float('inf')
    for i in range(3):
        if abs(v[i])<1e-12:
            if not b[i]<=p[i]<=b[i]+b[i+3]: return None
        else:
            t1=(b[i]-p[i])/v[i];t2=(b[i]+b[i+3]-p[i])/v[i]
            lo=max(lo,min(t1,t2));hi=min(hi,max(t1,t2))
    return lo if hi>lo else None

def architecture(d,s):
    H=s['defaults']['wall_height']*1000; solids=[]; portals={}
    def box(b,z,h):
        if h>0:solids.append([b[0],b[1],z,b[2],b[3],h])
    def frame(b,z,h):
        x,y,w,t=b;horizontal=w>t;length=w if horizontal else t
        slim=[x,y+(t-40)/2,w,40] if horizontal else [x+(w-40)/2,y,40,t]
        box(slim,z,35);box(slim,z+h-35,35)
        for pos in (0,length/2,length-35):
            q=[slim[0]+pos,slim[1],35,40] if horizontal else [slim[0],slim[1]+pos,40,35]
            box(q,z,h)
    for b in d['walls'].values():box(b,0,H)
    for n,o in d['openings'].items():
        b=o['box'];x,y,w,t=b;k=o['kind']
        if k=='window' or k.startswith('bay'):
            bay=k.startswith('bay');z=s['defaults']['bay_sill' if bay else 'window_sill']*1000;h=s['defaults']['bay_height' if bay else 'window_height']*1000
            box(b,0,z);box(b,z+h,H-z-h)
            faces=([([x+w-50,y,50,t],[1,0]),([x,y,w,50],[0,-1]),([x,y+t-50,w,50],[0,1])] if k=='bay_east' else
                   [([x,y,w,50],[0,-1]),([x,y,50,t],[-1,0]),([x+w-50,y,50,t],[1,0])] if k=='bay_south' else [(b,[0,-1] if w>t else [1,0])])
            portals[n]=[]
            for q,normal in faces:
                frame(q,z,h);axis=0 if normal[0] else 1
                portals[n].append((axis,q[axis]+q[axis+2]/2,q,z,h,normal))
        elif k in ('door','glass_door','double_glass_door'):box(b,2100,H-2100)
        elif n=='balconyA_connection':box(b,2100,H-2100)
    return solids,portals

def sunlit(p,v,portals,solids):
    if v[2]<=0:return False
    through=False
    for axis,plane,b,z,h,n in portals:
        if v[0]*n[0]+v[1]*n[1]<=1e-9:continue
        t=(plane-p[axis])/v[axis]
        if t<=0:continue
        q=[p[i]+t*v[i] for i in range(3)]
        other=1-axis
        if b[other]<=q[other]<=b[other]+b[other+2] and z<q[2]<z+h:through=True;break
    if not through:return False
    return not any(ray_box(p,v,b) is not None for b in solids)

def samples(b,step):
    nx=max(1,math.ceil(b[2]/step));ny=max(1,math.ceil(b[3]/step))
    return [(b[0]+(i+.5)*b[2]/nx,b[1]+(j+.5)*b[3]/ny) for i in range(nx) for j in range(ny)]

def state(d,c):
    f=copy.deepcopy(d['bedroom_study']['before_furniture'] if c.get('basis')=='before' else d['furniture'])
    for n,v in c.get('overrides',{}).items():f[n].update(v)
    room=c['room'];bed=f['bed'+room];b=bed['box'];head=bed['head_direction']
    # Bedside functions follow the candidate head; shelves replace floor tables in
    # studies, preserving charging/light/storage function without assuming floor clearance.
    for n in list(f):
        if n.startswith(room+'_bedside'): del f[n]
    for i,p in enumerate([parts(b,head)['pillow0'],parts(b,head)['pillow1']]):
        f[f'{room}_study_shelf{i}']={'box':p,'z':1100,'height':40,'room':'Bedroom_'+room,'kind':'shelf'}
    if not c.get('overrides') or c.get('reference'):
        for n in list(f):
            if '_study_shelf' in n:del f[n]
        for n,v in (d['bedroom_study']['before_furniture'] if c.get('basis')=='before' else d['furniture']).items():
            if n.startswith(room+'_bedside'):f[n]=copy.deepcopy(v)
    if c.get('basis')!='before':
        for n,v in d['accessories'].items():f['accessory_'+n]={**copy.deepcopy(v),'kind':'shelf'}
    return f

def route(bounds,obstacles,start,end,width):
    """Exact axis-aligned visibility grid for a fixed-width square; room union."""
    obstacles=[b for b in obstacles if any(overlap(b,expand(q,.001)) for q in bounds)]
    e=width/2;obs=[expand(b,e) for b in obstacles]
    xs={start[0],end[0]};ys={start[1],end[1]}
    for b in bounds:
        xs.update([b[0]+e,b[0]+b[2]-e]);ys.update([b[1]+e,b[1]+b[3]-e])
    for b in obs:xs.update([b[0],b[0]+b[2]]);ys.update([b[1],b[1]+b[3]])
    xs=sorted(xs);ys=sorted(ys)
    def free(p):
        # Split the square by all room boundaries: checks union, not just corners.
        q=[p[0]-e,p[1]-e,width,width]
        xx=sorted({q[0],q[0]+width,*[v for b in bounds for v in (b[0],b[0]+b[2]) if q[0]<v<q[0]+width]})
        yy=sorted({q[1],q[1]+width,*[v for b in bounds for v in (b[1],b[1]+b[3]) if q[1]<v<q[1]+width]})
        return all(any(inside(((a+b)/2,(c+d)/2),r) for r in bounds) for a,b in zip(xx,xx[1:]) for c,d in zip(yy,yy[1:])) and not any(overlap(q,b) for b in obstacles)
    valid={(i,j) for i,x in enumerate(xs) for j,y in enumerate(ys) if free((x,y))}
    a=(xs.index(start[0]),ys.index(start[1]));z=(xs.index(end[0]),ys.index(end[1]))
    if a not in valid or z not in valid:return None
    queue=deque([a]);prev={a:None}
    while queue:
        p=queue.popleft()
        if p==z:
            out=[]
            while p is not None:out.append([xs[p[0]],ys[p[1]]]);p=prev[p]
            return out[::-1]
        for q in ((p[0]+1,p[1]),(p[0]-1,p[1]),(p[0],p[1]+1),(p[0],p[1]-1)):
            if q not in valid or q in prev:continue
            if not free(((xs[p[0]]+xs[q[0]])/2,(ys[p[1]]+ys[q[1]])/2)):continue
            prev[q]=p;queue.append(q)
    return None

def front_zone(f,depth):
    x,y,w,h=f['box'];side=f['front']
    return {'south':[x,y-depth,w,depth],'north':[x,y+h,w,depth],'west':[x-depth,y,depth,h],'east':[x+w,y,depth,h]}[side]

def states_for(room,furniture=None):
    return (['收拢','就座','拉出'] if room=='B' else ['关闭'])+['柜门开启','抽屉取物','取衣站人']+(['窄柜门开启','窄柜抽屉','窄柜取衣'] if room=='A' and furniture and 'master_narrow' in furniture else [])

def check_candidate(d,c,a):
    f=state(d,c);room=c['room'];rn='Bedroom_'+room;b=f['bed'+room]['box'];head=f['bed'+room]['head_direction']
    wardrobe=f[{'A':'entry_wardrobe','B':'wardrobeB','D':'wardrobeD'}[room]]
    bounds=d['rooms'][rn];obs={n:v['box'] for n,v in f.items() if v['room']==rn and v.get('z',0)<600 and n!='child_chair' and (not n.startswith('accessory_') or n in ('accessory_B_desk_filler','accessory_A_bath_finish'))}
    fixed=[]
    names=list(obs)
    for i,n in enumerate(names):
        for m in names[i+1:]:
            if overlap(obs[n],obs[m]):fixed.append(n+' / '+m)
        for m,q in d['walls'].items():
            if overlap(obs[n],q):fixed.append(n+' / '+m)
    door=d['doors'][room+'_door_leaf'];obs['房门全开']=door['open_box']
    # Full angular sweep of leaf, computed as oriented rectangle SAT against furniture.
    door_hits=[]
    # Existing helper API is intentionally not assumed below; local SAT handles sweep.
    cb,ob=door['closed_box'],door['open_box']
    def polyhit(poly,bx):
        rect=[(bx[0],bx[1]),(bx[0]+bx[2],bx[1]),(bx[0]+bx[2],bx[1]+bx[3]),(bx[0],bx[1]+bx[3])]
        axes=[(1,0),(0,1)]+[(poly[(i+1)%4][1]-poly[i][1],poly[i][0]-poly[(i+1)%4][0]) for i in range(4)]
        return all(min(max(x*u+y*v for x,y in poly),max(x*u+y*v for x,y in rect))>max(min(x*u+y*v for x,y in poly),min(x*u+y*v for x,y in rect))+1e-7 for u,v in axes)
    cc=center(cb);oc=center(ob);candidates=[]
    for sign in [1,-1]:
        dx,dy=oc[0]+sign*cc[1],oc[1]-sign*cc[0];p=((dx-sign*dy)/2,(sign*dx+dy)/2)
        candidates.append((min(math.dist(p,q) for q in [(cb[0],cb[1]),(cb[0]+cb[2],cb[1]),(cb[0],cb[1]+cb[3]),(cb[0]+cb[2],cb[1]+cb[3])]),sign,p))
    _,sign,pivot=min(candidates)
    for n,bx in obs.items():
        if n=='房门全开':continue
        for angle in range(91):
            t=math.radians(sign*angle);co,si=math.cos(t),math.sin(t)
            poly=[(pivot[0]+(x-pivot[0])*co-(y-pivot[1])*si,pivot[1]+(x-pivot[0])*si+(y-pivot[1])*co) for x,y in [(cb[0],cb[1]),(cb[0]+cb[2],cb[1]),(cb[0]+cb[2],cb[1]+cb[3]),(cb[0],cb[1]+cb[3])]]
            if polyhit(poly,bx):door_hits.append(n+f' @{angle}°');break
    results=[];paths={}
    for ext in (0,25,50,100):
        solids=dict(obs);solids['bed'+room]=expand(b,ext)
        frame=solids['bed'+room];frame_hits=[n for n,q in solids.items() if n!='bed'+room and overlap(frame,q)]
        frame_hits += [n for n,q in d['walls'].items() if overlap(frame,q)]
        for st in states_for(room,f):
            obstacles=list(solids.values())+list(d['walls'].values())
            operation=None
            operating=f.get('master_narrow',wardrobe) if st.startswith('窄柜') else wardrobe
            if st in ('收拢','就座','拉出'): operation=d['furniture']['child_chair']['box'] if st=='收拢' else d['use_zones']['child_seated' if st=='就座' else 'child_pull']['box']
            elif st!='关闭':
                depth=(operating.get('door_leaf_width',0) if st in ('柜门开启','窄柜门开启') else operating.get('drawer_travel',a['sliding_drawer_assumption_mm']) if st in ('抽屉取物','窄柜抽屉') else a['operator_depth_mm'])
                operation=front_zone(operating,depth)
                if room=='B':obstacles.append(d['furniture']['child_chair']['box'])
            if operation and operation[2]*operation[3]>0:obstacles.append(operation)
            targets=['窗帘','取衣']+(['西侧如厕','东侧如厕','西侧上下床','东侧上下床','窄柜取衣'] if room=='A' else ['照护'] if room=='B' else ['一侧上下床','另一侧上下床','行李取放'])
            if 'master_narrow' not in f:targets=[v for v in targets if v!='窄柜取衣']
            for target in targets:
                def endpoints(width):
                    r=width/2
                    opening=d['openings'][room+'_door']['box']
                    if room=='A':
                        entry=[[xx,opening[1]+opening[3]+r] for xx in (opening[0]+opening[2]/2,opening[0]+r,opening[0]+opening[2]-r)] if width<=opening[2] else []
                    else:
                        entry=[[opening[0]+opening[2]+r,yy] for yy in (opening[1]+opening[3]/2,opening[1]+r,opening[1]+opening[3]-r)] if width<=opening[3] else []
                    win=d['openings'][{'A':'A_window','B':'B_bay','D':'D_bay'}[room]]['box']
                    window=[win[0]-r,win[1]+win[3]/2] if room=='B' else [win[0]+win[2]/2,win[1]+win[3]+r]
                    x,y,w,h=frame
                    sides=([x-r,y+h/2],[x+w+r,y+h/2]) if head in ('north','south') else ([x+w/2,y-r],[x+w/2,y+h+r])
                    if target=='窗帘':return entry,window
                    if target in ('取衣','窄柜取衣'):return entry,center(front_zone(f.get('master_narrow',wardrobe) if target=='窄柜取衣' else wardrobe,width))
                    if target in ('西侧上下床','东侧上下床'):return entry,sides[0 if target.startswith('西') else 1]
                    if target=='行李取放':
                        q=front_zone(wardrobe,width);p=center(q)
                        if wardrobe['front'] in ('east','west'):p[1]=q[1]+q[3]*.75
                        else:p[0]=q[0]+q[2]*.75
                        return entry,p
                    if target.endswith('如厕'):
                        bath=d['openings']['master_bath_door']['box']
                        return [sides[0 if target.startswith('西') else 1]],[bath[0]+bath[2]+r,bath[1]+bath[3]/2]
                    return entry,sides[0 if target=='一侧上下床' or (target=='照护' and head in ('east','west')) else 1]
                low=0;high=1225;best=None
                while high-low>25:
                    width=((low+high)//50)*25
                    starts,end=endpoints(width);p=None
                    for start in starts:
                        p=route(bounds,obstacles,start,end,width)
                        if p:break
                    if p:low=width;best=p
                    else:high=width
                result={'frame_mm':ext,'state':st,'target':target,'width_lower_mm':low,'width_upper_exclusive_mm':high,'frame_hits':frame_hits,'operation_fixed_hits':[n for n,q in solids.items() if operation and overlap(operation,q)],'path':best or []}
                results.append(result)
                if ext==0:paths[st+' / '+target]=best or []
    rb=bounds[0];wb=wardrobe['box']
    gaps={'西墙':b[0]-rb[0],'东墙':rb[0]+rb[2]-b[0]-b[2],'南墙':b[1]-rb[1],'北墙':rb[1]+rb[3]-b[1]-b[3]}
    gaps['柜床轴向']={'east':b[0]-wb[0]-wb[2],'west':wb[0]-b[0]-b[2],'south':wb[1]-b[1]-b[3],'north':b[1]-wb[1]-wb[3]}[wardrobe['front']]
    if room=='B':gaps['床南沿至收椅北沿（轴向参考）']=b[1]-sum(d['furniture']['child_chair']['box'][i] for i in (1,3))
    return {'id':c['id'],'room':room,'label':c['label'],'furniture':f,'fixed_hits':fixed,'door_sweep_hits':door_hits,'routes':results,'paths':paths,'bed_head':head,'wardrobe_front':wardrobe['front'],'nominal_gaps_mm':gaps}

def candidate_solids(f,architecture_solids,room):
    out=list(architecture_solids)
    for n,v in f.items():
        if v['room'] in ('Dining_6',):continue
        b=v['box'];z=v.get('z',0);h=v['height']
        if v['kind']=='bed':
            out.append([b[0],b[1],100,b[2],b[3],450])
            p=parts(b,v['head_direction'])['headboard'];out.append([p[0],p[1],200,p[2],p[3],h-200])
        else:out.append([b[0],b[1],z,b[2],b[3],h])
    return out

def analyze_sun(d,s,a,c,arch,portals):
    f=c['furniture'];room=c['room'];bed=f['bed'+room];b=bed['box'];solid=candidate_solids(f,arch,room)
    window={'A':'A_window','B':'B_bay','D':'D_bay'}[room];rows=[];maps={}
    planes=[('地面',0,d['rooms']['Bedroom_'+room][0],a['floor_grid_mm']),('床垫',bed['mattress_top_mm']+1,b,a['bed_grid_mm'])]
    pillows=parts(b,bed['head_direction']);ps=samples(pillows['pillow0'],a['bed_grid_mm'])+samples(pillows['pillow1'],a['bed_grid_mm'])
    for season,date in a['dates'].items():
        for hour in a['hours_beijing']:
            sun=solar(date,hour,a);v=sun['direction']
            pcount=sum(sunlit([*p,a['pillow_plane_mm']],v,portals[window],solid) for p in ps)
            row={'candidate':c['id'],'season':season,'date':date,'hour':hour,**sun,'pillow_samples':pcount,'pillow_total':len(ps)}
            if season in ('夏至','冬至') and hour in (8,12,16):
                maps[f'{season} {hour:02}:00']={}
                for label,z,rect,step in planes:
                    pts=[p for p in samples(rect,step) if sunlit([*p,z],v,portals[window],solid)]
                    maps[f'{season} {hour:02}:00'][label]={'z':z,'step':step,'points':pts}
                maps[f'{season} {hour:02}:00']['枕部']={'z':a['pillow_plane_mm'],'step':a['bed_grid_mm'],'points':[p for p in ps if sunlit([*p,a['pillow_plane_mm']],v,portals[window],solid)]}
            rows.append(row)
    return rows,maps

def publish(table):
    d=read('data/layout.json');s=read('data/style3d.json');a=read('data/schedules/bedroom_solar.json')
    assert all(d['furniture'][n]['box']==b for n,b in d['bedroom_study']['baseline_furniture'].items()),'Current furniture moved'
    configs=[{'id':r+'_current','room':r,'label':'当前已采用'} for r in 'ABD']
    configs += [{'id':r+'_before','room':r,'label':'调整前参考','basis':'before','reference':True} for r in 'AB']
    configs += [dict(v,id=k) for k,v in d['bedroom_study']['candidates'].items()]
    candidates=[]
    for c in configs:
        print('Bedroom study:',c['id'],flush=True)
        candidates.append(check_candidate(d,c,a))
    byid={c['id']:c for c in candidates}
    selected={'A':['A_current','A_before','A_rotate'],'B':['B_current','B_before','B_shift'],'D':['D_current','D_rotate','D_wardrobe']}
    arch,portals=architecture(d,s);sunrows=[];maps={}
    for ids in selected.values():
        for cid in ids:
            print('Solar study:',cid,flush=True)
            rows,m=analyze_sun(d,s,a,byid[cid],arch,portals);sunrows+=rows;maps[cid]=m
    sources=['data/layout.json','data/style3d.json','data/schedules/bedroom_solar.json','scripts/bedroom_study.py','scripts/bed_geometry.py','scripts/wardrobe_geometry.py']
    report={'revision':d['revision'],'layout_sha256':sha('data/layout.json'),'sources':{p:sha(p) for p in sources},'assumptions':a,'selected':selected,'candidates':candidates,'solar':sunrows,'solar_maps':maps,
            'method':'路径：膨胀障碍物后的正交可见网格，方形人体不旋转，宽度25mm分档下界（最大1200）；绕床替代路线参与搜索，端点及房门状态见图。太阳：NOAA年角近似，BJT转地方真太阳时；有限窗玻璃和返回面、窗框、墙厚、窗台顶板及全屋家具AABB射线遮挡；地面100/床枕50mm点采样，不是连续精确边界。',
            'conditions':['原西铰A门50mm把手87–90°碰墙历史保留；真实五金、门框待核。','A到主卫只核验至门前；跨门保守净宽585mm沿用原报告，不能将门前路径宽度当成跨门净宽。','当前南柜无抽屉，南柜抽屉状态不产生开启包络；实际三抽屉见窄柜状态。柜门状态为前方最大开启包络；移门不向外伸，抽屉按450mm假设；儿童及客房柜内部功能保持；主卧按两个850挂衣模块和540抽屉模块另表计算。','家具遮挡采用控制盒，书桌按实体盒保守处理，地面桌下阴影可能偏大；玻璃透射、漫射、外部楼栋未知。','候选床头置物改为床头上方1100mm概念浅层板，充电与壁灯随床头转向；固定与防坠待核。']}
    table('卧室候选路线.csv',['方案','状态','床架各侧外伸mm','目的','宽度下界mm','上界不含mm','床架实体命中','操作实体命中','路径坐标mm'],[[c['id'],v['state'],v['frame_mm'],v['target'],v['width_lower_mm'],v['width_upper_exclusive_mm'],'；'.join(v['frame_hits']),'；'.join(v['operation_fixed_hits']),json.dumps(v['path'])] for c in candidates for v in c['routes']])
    table('卧室太阳逐时.csv',['方案','节气','日期','北京时间','太阳高度角','方位角北起顺时针','真太阳分钟','枕部直射样点','枕部总样点'],[[v['candidate'],v['season'],v['date'],v['hour'],round(v['altitude_deg'],3),round(v['azimuth_deg'],3),round(v['solar_minutes'],3),v['pillow_samples'],v['pillow_total']] for v in sunrows])
    table('卧室关键净距.csv',['方案','指标','床垫基准mm','外伸25后mm','外伸50后mm','外伸100后mm','口径'],[[c['id'],n,v,v-25,v-50,v-100,'轴向参考值；柜床须检查投影关系，不能替代转弯路线或认定负值为碰撞'] for c in candidates for n,v in c['nominal_gaps_mm'].items()])
    items=[]
    def esc(t):return html.escape(str(t))
    def text(x,y,t,size=18):return f'<text x="{x}" y="{y}" font-size="{size}">{esc(t)}</text>'
    def plan(c,ox,oy,overlay=None,path=None):
        room=c['room'];bounds=d['rooms']['Bedroom_'+room];x0=min(b[0] for b in bounds)-150;y0=min(b[1] for b in bounds)-850
        ymax=max(b[1]+b[3] for b in bounds)+150;scale=.085
        visible=bounds+[d['openings'][{'A':'A_window','B':'B_bay','D':'D_bay'}[room]]['box']]
        bottom=min(q[1] for q in visible)-150;right=max(q[0]+q[2] for q in visible)+150
        clip=f'clip_{int(ox)}_{int(oy)}'
        out=[f'<defs><clipPath id="{clip}"><rect x="{ox}" y="{oy}" width="{(right-x0)*scale}" height="{(ymax-bottom)*scale}"/></clipPath></defs><g clip-path="url(#{clip})">']
        def rect(b,fill,stroke='#40564e',opacity=1):
            x,y,w,h=b;return f'<rect x="{ox+(x-x0)*scale:.3f}" y="{oy+(ymax-y-h)*scale:.3f}" width="{w*scale:.3f}" height="{h*scale:.3f}" fill="{fill}" stroke="{stroke}" opacity="{opacity}"/>'
        for b in bounds:out.append(rect(b,'#fffdf8'))
        for n,b in d['walls'].items():
            if overlap(b,[x0,y0,8500,ymax-y0]):
                if any(overlap(expand(q,260),b) for q in bounds):out.append(rect(b,'#78807b'))
        for n,o in d['openings'].items():
            if n in ({'A':'A_window','B':'B_bay','D':'D_bay'}[room],room+'_door'):
                out.append(rect(o['box'],'#c5e7ea'))
        for n,f in c['furniture'].items():
            if f['room']!='Bedroom_'+room:continue
            if n=='child_chair' and overlay and overlay.get('state') in ('就座','拉出'):continue
            b=f['box'];out.append(rect(b,'none' if '_study_shelf' in n else '#d4dcca' if f['kind']=='bed' else '#d7c4a5'))
            if f['kind']=='bed':
                for q in parts(b,f['head_direction']).values():out.append(rect(q,'#a3b7a0'))
            if f.get('z',0)<600 and n!='child_chair' and not n.startswith('accessory_'):
                cx,cy=center(b)
                if n=='child_desk':cx=b[0]+b[2]*.25;cy=b[1]+b[3]*.25
                label='床' if f['kind']=='bed' else '衣柜' if 'wardrobe' in n or n=='master_narrow' else '收口' if n=='master_filler' else '书桌' if n=='child_desk' else '床头几'
                out.append(text(ox+(cx-x0)*scale-12,oy+(ymax-cy)*scale,label,12))
        out.append(rect(d['doors'][room+'_door_leaf']['open_box'],'#7c8b9c'))
        if overlay:
            if 'points' in overlay:
                edge=overlay['step']*scale;commands=[]
                for x,y in overlay['points']:
                    px=ox+(x-overlay['step']/2-x0)*scale;py=oy+(ymax-y-overlay['step']/2)*scale
                    commands.append(f'M{px:.3f},{py:.3f}h{edge:.3f}v{edge:.3f}h{-edge:.3f}z')
                out.append('<path d="'+''.join(commands)+'" fill="#f2ad28" opacity=".6"/>')
            elif overlay['state'] in ('收拢','就座','拉出'):
                box=d['furniture']['child_chair']['box'] if overlay['state']=='收拢' else d['use_zones']['child_seated' if overlay['state']=='就座' else 'child_pull']['box']
                out.append(rect(box,'#d97866',opacity=.65))
            elif overlay['state']!='关闭':
                ward=c['furniture'][{'A':'entry_wardrobe','B':'wardrobeB','D':'wardrobeD'}[room]]
                if overlay['state'].startswith('窄柜'):ward=c['furniture'].get('master_narrow',ward)
                dep=ward.get('door_leaf_width',0) if overlay['state'] in ('柜门开启','窄柜门开启') else ward.get('drawer_travel',450) if overlay['state'] in ('抽屉取物','窄柜抽屉') else 600
                out.append(rect(front_zone(ward,dep),'#d97866',opacity=.65))
        if path:
            points=' '.join(f'{ox+(x-x0)*scale:.2f},{oy+(ymax-y)*scale:.2f}' for x,y in path)
            out.append(f'<polyline points="{points}" fill="none" stroke="#237db3" stroke-width="3"/>')
        out.append('</g>')
        sill=s['defaults']['window_sill' if room=='A' else 'bay_sill']*1000
        wh=s['defaults']['window_height' if room=='A' else 'bay_height']*1000
        out.append(text(ox,oy+395,f'概念窗台{int(sill)} / 窗高{int(wh)}mm（未实测）',15))
        out.append(text(ox,oy+417,'床头方向：'+{'north':'北','south':'南','east':'东','west':'西'}[c['bed_head']],15))
        out.append(text(ox,oy+440,'↑ 北   0 ━━━━━ 1000mm（同尺度）',15))
        out.append(f'<line x1="{ox}" y1="{oy+452}" x2="{ox+85}" y2="{oy+452}" stroke="#234238" stroke-width="3"/>')
        return ''.join(out)
    def save(name,title,body,w,h):
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" data-study="bedroom" data-layout-sha256="{report["layout_sha256"]}"><rect width="100%" height="100%" fill="#f7f5ee"/><g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="#234238">'+text(30,38,'R10.5 · '+title,25)+text(30,70,'布局对照｜当前、调整前与候选分列｜尺寸mm、概念未实测｜900为舒适目标，非强制标准',18)+body+'</g></svg>'
        (R/'drawings/svg'/name).write_text(svg,encoding='utf-8');items.append((name,title))
    notes={
      'A':'当前分段柜：1700南柜＋门北窄柜；床头几外移120，床架外伸100余20；主卫门口585另列。',
      'B':'已采用床转90度＋柜南墙；西向床头、南侧照护。外伸50后三种书椅状态到窗／照护复算。',
      'D':'建议保持现状。旋转后北侧仅600mm，外伸50后550mm；北墙柜方案压缩床尾窗帘区。'}
    for room,ids in selected.items():
        body=''
        for i,cid in enumerate(ids):
            c=byid[cid];ox=30+i*650;body+=text(ox,108,c['label'],22)+plan(c,ox,130)
            relevant=[v for v in c['routes'] if v['frame_mm']==0 and v['state'] in ('关闭','收拢')]
            for j,v in enumerate(relevant):body+=text(ox,625+j*25,f'{v["target"]}：{v["width_lower_mm"]}–<{v["width_upper_exclusive_mm"]}mm',17)
        body+=text(30,865,notes[room],20)
        save(f'60-study-{room}-comparison.svg',room+'床柜同尺度对照',body,1980,910)
        for cid in ids:
            c=byid[cid];states=states_for(room,c['furniture']);body=''
            for i,st in enumerate(states):
                ox=30+i*650;target='窗帘';v=next(v for v in c['routes'] if v['frame_mm']==50 and v['state']==st and v['target']==target)
                body+=text(ox,110,st+'（床架外伸50核算）',21)+plan(c,ox,135,{'state':st},v['path'])
                body+=text(ox,625,f'到窗：{v["width_lower_mm"]}–<{v["width_upper_exclusive_mm"]}mm',18)
                body+=text(ox,655,'蓝线为该宽度的绕行中心线；红色为操作区。',16)
                body+=text(ox,683,'操作命中：'+('、'.join(v['operation_fixed_hits']) or '无'),16)
                body+=text(ox,709,'床架实体命中：'+('、'.join(v['frame_hits']) or '无'),16)
            body+=text(30,751,'先排除床架实体命中再读路线。状态分列，不表示同时使用；图示床垫轮廓，柜门真实五金待核。',18)
            save(f'61-study-{cid}-states.svg',c['label']+' · '+cid+' 单独操作状态',body,650*len(states)+30,800)
            body=''
            for row,(time,planes) in enumerate(maps[cid].items()):
                for col,(label,m) in enumerate(planes.items()):
                    ox=30+col*650;oy=130+row*545
                    body+=text(ox,oy-20,f'{time} · {label} Z={m["z"]}mm',21)+plan(c,ox,oy,m)
            body+=text(30,3420,'黄色=采样直射；北京40°N / 116.5°E，北京时间。夏至6月21日 / 冬至12月22日；非漫射、照度或过热结论。',18)
            save(f'62-study-{cid}-sun.svg',c['label']+' · '+cid+' 冬夏入射（无遮挡条件分析）',body,1980,3460)
    current_checks={}
    for room in 'AB':
        c=byid[room+'_current']
        current_checks[room+'_fixed_and_door_clear']=not c['fixed_hits'] and not c['door_sweep_hits']
        current_checks[room+'_frame_0_25_50_100_clear']=all(not v['frame_hits'] for v in c['routes'])
    child=[v for v in byid['B_current']['routes'] if v['frame_mm']==50 and v['state'] in ('收拢','就座','拉出') and v['target'] in ('窗帘','照护')]
    current_checks['child_three_chair_states_window_and_care_650']=len(child)==6 and all(v['width_lower_mm']>=650 for v in child)
    report['current_checks']=current_checks
    report['current_checks_passed']=all(current_checks.values())
    report['capacity_comparison']={'before':{'net_mm':3056,'hanging_mm':2292,'rail_mm':3820},'current':{k:sum(v[k] for v in capacity(d['furniture'])) for k in ('net_mm','hanging_mm','rail_mm')},'status':'收纳减少；非等容量替换，收口及饰面不计容量'}
    report['drawings']=[n for n,t in items]
    (R/'reports/bedroom_study.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    md=['# 三间卧室床柜与日照研究（R10.5）','当前采用儿童床转向和主卧分段柜；调整前参考与失败候选保留，研究图不是当前模型投影。',report['method'],'## 推荐']
    md += [r+'：'+notes[r] for r in 'ABD']
    md += ['主卧取衣与通过需错时：房门90°全开、南柜整段门前425开启包络时，从入口到南窗及床侧的保守路线约400mm；再按600站人包络时约225mm，不能称同时可通行。窄柜关闭取衣端点受540柜宽及北墙约束，方形人体路线下界525mm；门前路径不等于跨主卫门585净宽。南柜本身无抽屉，表中的南柜抽屉状态不增加包络；三抽屉仅在窄柜状态核验。']
    md += ['儿童房同向西移600只把收椅到窗通路从550提高至600，却把柜前900压至300；不推荐。西实墙床＋北墙柜也不推荐：门北实墙仅2030，真实床架两端各25外伸即需2050。床转90度＋南墙衣柜保留原1500×600柜、1200×2000床垫和南侧书桌，儿童从南侧照护、北侧不作通路；柜与桌之间36mm概念缝须封闭处理。外伸50后收椅/就座/拉出均有约650mm到窗路线，仍低于900舒适目标；抽屉开启或站人时约600mm，只宜顺序操作。本组已成为当前概念方案；柜桌收口、防夹、窗防坠及真实床架仍须实物核验。']
    md += ['儿童照护：单侧照护可接受，但靠墙侧铺床需拉床，墙缝需按产品防夹要求处理，不能靠填缝尺寸推定安全；床、书桌及飘窗可形成攀爬条件，须实测窗锁、防坠和家具固定。',
           '主卧入口取衣仍与睡眠区分离；西侧如厕较直接，东侧须绕床。床头现状离北墙380mm，北移后100mm；现场应核验床头固定与背后清洁。调整前两侧床头几贴床的失败记录保留；当前分别外移120，外伸100仍有20mm概念间隔。主卧柜净宽由3056减至2132，挂衣净宽由2292减至1628，挂杆由3820减至2442；三抽屉单列净宽504，非等容量替换。',
           '客房现状床西976、柜前900、床尾到南墙1000mm；东柜北半挂衣、南半床品与行李内部功能不变。旋转床后北侧600mm，外伸50后550mm，仍存在绕行路径但舒适性下降；北墙柜取衣进入开门视线，床尾到南窗仅300mm。',
           '## 筛选记录（含未展示方案）','|方案|固定家具/墙命中|门扇1°扫描命中|','|---|---|---|']
    for c in candidates:md.append(f'|{c["id"]} {c["label"]}|'+('；'.join(c['fixed_hits']) or '无')+'|'+('；'.join(c['door_sweep_hits']) or '无')+'|')
    md+=['## 路径关键宽度（下界mm）','完整状态、0/25/50/100外伸、转弯路径坐标与失败记录见[路线表](../tables/卧室候选路线.csv)。0表示指定端点与状态下未找到25mm及以上通路，不是整个房间不可达。所有结果均须先排除床架实体命中。','|方案|状态|目的|外伸0|25|50|100|','|---|---|---|---:|---:|---:|---:|']
    for c in candidates:
        for v in c['routes']:
            if v['frame_mm']!=0:continue
            vals=[next(q['width_lower_mm'] for q in c['routes'] if q['state']==v['state'] and q['target']==v['target'] and q['frame_mm']==e) for e in (0,25,50,100)]
            md.append('|'+ '|'.join(map(str,[c['id'],v['state'],v['target'],*vals]))+'|')
    md+=['## 枕部可能直晒（北京时间离散采样）','逐小时06–18计算；列表表示该时刻至少一个枕部样点有直射，不能当作连续时段起止。无命中也不能排除小时之间或样点之间的直晒。','|方案|春分|夏至|秋分|冬至|','|---|---|---|---|---|']
    for ids in selected.values():
        for cid in ids:md.append('|'+cid+'|'+'|'.join('、'.join(f'{v["hour"]:02}:00' for v in sunrows if v['candidate']==cid and v['season']==season and v['pillow_samples']) or '采样未命中' for season in a['dates'])+'|')
    md+=['## 方法边界与实测清单',*report['conditions'],a['external_obstructions'],a['limits'],'需实测：真北方位、经纬度、窗洞净宽/高/窗台、墙厚、飘窗进深/侧面玻璃与开启扇、外楼栋与阳台遮挡、真实床架四侧外伸、枕高、柜门抽屉五金、窗帘轨道及人站位。','## 图纸']
    md += [f'- [{t}](../drawings/svg/{n}) · [PNG](../drawings/png/{n[:-4]}.png)' for n,t in items]
    lines=[]
    for line in md:
        if lines and not (line.startswith('|') and lines[-1].startswith('|')) and not (line.startswith('- ') and lines[-1].startswith('- ')):lines.append('')
        lines.append(line)
    (R/'docs/bedroom-study.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    assert report['current_checks_passed'],current_checks
    return items
