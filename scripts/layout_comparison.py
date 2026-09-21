"""Independent, hash-bound alternatives. Never writes layout or the 3D model."""
import copy
import hashlib
import heapq
import itertools
import json
import math
from functools import lru_cache
from pathlib import Path

import plan2d as g
from bedroom_study import center, expand, front_zone, overlap, check_candidate
from validate_2d import handles
from wardrobe_geometry import capacity, leaves

R = Path(__file__).resolve().parents[1]
WIDTHS = (500, 600, 620, 900)

def read(path):
    return json.loads((R/path).read_text(encoding='utf-8'))

def sha(path):
    return hashlib.sha256((R/path).read_bytes()).hexdigest()

def aabb(poly):
    xs, ys = zip(*poly)
    return [min(xs), min(ys), max(xs)-min(xs), max(ys)-min(ys)]

def transform(box, origin, angle, dx, dy):
    return aabb([(round(x+dx,6), round(y+dy,6)) for x,y in
                 [g.rotate(p, origin, angle) for p in g.rectpoly(box)]])

def pull(box, facing, distance=500):
    dx,dy={'south':(0,1),'north':(0,-1),'east':(-1,0),'west':(1,0)}[facing]
    return [box[0]+dx*distance,box[1]+dy*distance,*box[2:]]

def family_zones(d):
    f=d['furniture'];x,y,w,h=f['study_shallow']['box']
    return {'shallow_south':[x+w,y,600,h/2], 'shallow_north':[x+w,y+h/2,600,h/2],
            'large_storage':front_zone(f['study_storage'],600),
            'reading':d['use_zones']['family_legs']['box'],
            'desk_pull':d['use_zones']['study_pull']['box']}

def side_search(d, step):
    f=d['furniture'];old=f['family_side_table']['box'];bounds=d['rooms']['Study'][0]
    obs=[v['box'] for n,v in f.items() if n!='family_side_table' and v.get('room')=='Study']
    obs+=list(d['walls'].values())+list(family_zones(d).values())
    obs += [v['open_box'] for v in d['doors'].values()]
    feasible=[]
    for x in range(int(bounds[0]),int(bounds[0]+bounds[2]-old[2])+1,step):
        for y in range(int(bounds[1]),int(bounds[1]+bounds[3]-old[3])+1,step):
            q=[x,y,*old[2:]]
            if any(overlap(q,b) for b in obs):continue
            # Keep the table within arm's reach of the reading chair, not across the room.
            chair=f['family_reading_chair']['box']
            gap=math.hypot(max(chair[0]-x-old[2],x-chair[0]-chair[2],0),max(chair[1]-y-old[3],y-chair[1]-chair[3],0))
            if gap<=350:feasible.append((math.dist(center(q),center(old)),q))
    if not feasible:raise ValueError('No side table placement found under declared constraints')
    return min(feasible)[1],len(feasible)

def apply_candidate(base, spec):
    d=copy.deepcopy(base);meta={'transforms':{},'search':None};f=d['furniture']
    for action in spec['actions']:
        t=action['type']
        if t=='side_search':
            box,count=side_search(d,action['step_mm']);f['family_side_table']['box']=box
            meta['search']={'step_mm':action['step_mm'],'feasible_count':count,'selected_box':box,'selection':'距离原边几最近且距阅读椅边沿≤350；非全空间最优证明'}
        elif t=='wardrobe':
            f['entry_wardrobe'].update(box=action['box'],front=action['front']);del f[action['remove']]
        elif t=='dining':
            for seats in (4,6):
                origin=center(f['table'+str(seats)]['box'])
                for n,v in f.items():
                    if v['room']!=f'Dining_{seats}':continue
                    v['box']=transform(v['box'],origin,action['angle'],action['dx'],action['dy'])
                    if 'facing' in v and action['angle']==90:
                        v['facing']={'north':'west','west':'south','south':'east','east':'north'}[v['facing']]
                meta['transforms']['table'+str(seats)]={**action,'origin':origin}
        elif t=='basin_out':
            f['Bath_Public_basin'].update(box=action['box'],front=action['front'],room='Hall')
            d['use_zones']['public_basin_use'].update(box=front_zone(f['Bath_Public_basin'],600),room='Hall')
        elif t=='bath_expand':
            delta=action['mm'];d['walls']['wall_bath_east_0'][0]+=delta
            d['walls']['wall_bath_south2_0'][2]+=delta
            d['rooms']['Bath_Public'][0][2]+=delta
            # Only the partition's north segment moves; preserve the open southern kitchen footprint.
            kx,ky,kw,kh=d['rooms']['Kitchen'][0]
            d['rooms']['Kitchen']=[[kx,ky,kw,1250-ky],[kx+delta,1250,kw-delta,ky+kh-1250],*d['rooms']['Kitchen'][1:]]
            f['Bath_Public_basin']['box'][0]+=delta
            d['use_zones']['public_basin_use']['box'][0]+=delta
            f['hob']['box'][0]+=delta;f['prep']['box'][0]+=delta;f['prep']['box'][2]-=delta
            # The 600-wide dishwasher no longer fits when prep is 500 wide; retain it and report the failure.
        elif t=='child_adjust':
            desk,chair=f['child_desk'],f['child_chair']
            desk['height_adjustment_range_mm']=action['desk_range'];chair['seat_adjustment_range_mm']=action['seat_range']
            desk['height'],chair['seat_height_mm']=action['study_setting']
            desk['under_table_clear_height_mm']=desk['height']-45
            meta['child_storage']='现有柜内低位玩具书包分区；不增加占地或宣称新增容量；防夹防倾倒待产品'
    if any(a['type']=='reroute' for a in spec['actions']):
        old=d['workflow_routes']['洗烘归柜']['points']
        end=center(front_zone(f['entry_wardrobe'],620)) if f['entry_wardrobe']['box']!=base['furniture']['entry_wardrobe']['box'] else old[-1]
        found=search(d,obstacles(d),old[0],end,620)
        if found:d['workflow_routes']['洗烘归柜']['points']=found
        meta['reroute_status']='620重新寻径成功，完整坐标见显式变动' if found else '620未找到替代；原线保留'
    changes=[]
    for section in ('furniture','walls','rooms','use_zones','workflow_routes'):
        for n in sorted(set(base[section])|set(d[section])):
            if base[section].get(n)!=d[section].get(n):
                changes.append({'section':section,'object':n,'before':base[section].get(n),'after':d[section].get(n)})
    meta['changes']=changes
    return d,meta

def obstacles(d, seats=4, pulled=(), extra=None, omit=()):
    obs={n:list(v['box']) for n,v in d['furniture'].items() if v['room']!=f'Dining_{10-seats}' and v.get('z',0)<600 and n not in ('screen',*omit)}
    for n in pulled:obs[n]=pull(obs[n],d['furniture'][n]['facing'])
    obs.update(d['walls'])
    for n,v in d['doors'].items():
        obs[n]=v['open_box']
        for i,p in enumerate(handles(v)[90]):obs[n+'_handle'+str(i)]=aabb(p)
    for n,v in d['openings'].items():
        if n not in {x['opening'] for x in d['doors'].values()}:continue
        x,y,w,h=v['box']
        for i,b in enumerate(([x,y,45,h],[x+w-45,y,45,h]) if w>h else ([x,y,w,45],[x,y+h-45,w,45])):obs[n+'_jamb'+str(i)]=b
    if extra:obs.update(extra)
    return obs

def sweep_hits(points,width,obs):
    hits=set()
    for a,b in zip(points,points[1:]):
        # AABB sweep is conservative for any diagonal input; searched paths are orthogonal.
        q=[min(a[0],b[0])-width/2,min(a[1],b[1])-width/2,abs(a[0]-b[0])+width,abs(a[1]-b[1])+width]
        hits.update(n for n,r in obs.items() if overlap(q,r))
    return sorted(hits)

def length(points):
    return round(sum(math.dist(a,b) for a,b in zip(points,points[1:])),1) if points else None

@lru_cache(maxsize=4096)
def search_cached(bounds_json,obs_json,start,end,width):
    """Manhattan A* on obstacle-edge visibility coordinates, full-square room-union containment."""
    bounds=json.loads(bounds_json);obstacles_list=json.loads(obs_json);half=width/2
    xs={start[0],end[0]};ys={start[1],end[1]}
    for b in bounds:
        xs.update((b[0]+half,b[0]+b[2]-half));ys.update((b[1]+half,b[1]+b[3]-half))
    for b in obstacles_list:
        x,y,w,h=expand(b,half);xs.update((x,x+w));ys.update((y,y+h))
    xs=sorted(xs);ys=sorted(ys)
    @lru_cache(None)
    def free(x,y):
        q=[x-half,y-half,width,width]
        if any(overlap(q,b) for b in obstacles_list):return False
        xx=sorted({q[0],q[0]+width,*[v for b in bounds for v in (b[0],b[0]+b[2]) if q[0]<v<q[0]+width]})
        yy=sorted({q[1],q[1]+width,*[v for b in bounds for v in (b[1],b[1]+b[3]) if q[1]<v<q[1]+width]})
        return all(any(r[0]-1e-7<=(a+b)/2<=r[0]+r[2]+1e-7 and r[1]-1e-7<=(c+e)/2<=r[1]+r[3]+1e-7 for r in bounds) for a,b in zip(xx,xx[1:]) for c,e in zip(yy,yy[1:]))
    if not free(*start) or not free(*end):return None
    source=(xs.index(start[0]),ys.index(start[1]));target=(xs.index(end[0]),ys.index(end[1]))
    dist={source:0};prev={source:None};queue=[(0,0,source)]
    while queue:
        _,cost,p=heapq.heappop(queue)
        if cost!=dist[p]:continue
        if p==target:
            path=[]
            while p is not None:path.append([xs[p[0]],ys[p[1]]]);p=prev[p]
            path.reverse();out=[]
            for p in path:
                if len(out)>1 and (out[-2][0]==out[-1][0]==p[0] or out[-2][1]==out[-1][1]==p[1]):out.pop()
                out.append(p)
            return out
        for q in ((p[0]+1,p[1]),(p[0]-1,p[1]),(p[0],p[1]+1),(p[0],p[1]-1)):
            if not (0<=q[0]<len(xs) and 0<=q[1]<len(ys)):continue
            if not free(xs[q[0]],ys[q[1]]) or not free((xs[p[0]]+xs[q[0]])/2,(ys[p[1]]+ys[q[1]])/2):continue
            nc=cost+abs(xs[q[0]]-xs[p[0]])+abs(ys[q[1]]-ys[p[1]])
            if nc>=dist.get(q,float('inf')):continue
            dist[q]=nc;prev[q]=p;heapq.heappush(queue,(nc+abs(xs[q[0]]-end[0])+abs(ys[q[1]]-end[1]),nc,q))
    return None

def search(d,obs,start,end,width):
    bounds=[b for bs in d['rooms'].values() for b in bs]
    bounds += [v['box'] for v in d['openings'].values() if v['kind'] not in ('window','bay_east','bay_south')]
    return search_cached(json.dumps(bounds),json.dumps(sorted(obs.values())),tuple(start),tuple(end),width)

def route_check(d,points,obs,width):
    hit=sweep_hits(points,width,obs)
    alternative=search(d,obs,points[0],points[-1],width) if hit else points
    assert not alternative or not sweep_hits(alternative,width,obs)
    return {'width_mm':width,'specified_hits':hit,'specified_length_mm':length(points),'path':alternative,
            'alternative_length_mm':length(alternative),'status':'指定线无命中' if not hit else '找到替代路径' if alternative else '未找到；限固定方形与当前端点，不代表任意人体不可达'}

def motion_check(d):
    fixed={**{n:g.rectpoly(v['box']) for n,v in d['furniture'].items() if v['room']!='Dining_6' and v.get('z',0)<2000 and n!='screen'},**{n:g.rectpoly(b) for n,b in d['walls'].items()}}
    result=[]
    for n,v in d['doors'].items():
        for kind,frames in [('门板',[[p] for p in g.door_motion(v)[2]]),('假设50把手',handles(v))]:
            hits={}
            for a,polys in enumerate(frames):
                for k,p in fixed.items():
                    if any(g.collision(poly,p) for poly in polys):hits.setdefault(k,[]).append(a)
            result.append({'owner':n,'kind':kind,'hits':{k:[min(v),max(v)] for k,v in hits.items()}})
    for n,f in d['furniture'].items():
        if not isinstance(f.get('modules'),list):continue
        for module,side,box,pivot,sign in leaves(f):
            hits={}
            for a in range(91):
                p=[g.rotate(q,pivot,sign*a) for q in g.rectpoly(box)]
                for k,other in fixed.items():
                    if k!=n and g.collision(p,other):hits.setdefault(k,[]).append(a)
            result.append({'owner':n,'kind':f'柜门{module+1}/{side+1}','hits':{k:[min(v),max(v)] for k,v in hits.items()}})
    return result

def supports(meta):
    result=[]
    for component in read('model/projection_snapshot.json')['components']:
        if component['owner'] not in ('table4','table6') or component['category']!='internal_support':continue
        v=copy.deepcopy(component);t=meta['transforms'].get(v['owner'])
        if t:v['polygon_mm']=[list(g.rotate(p,t['origin'],t['angle'])) for p in v['polygon_mm']];v['polygon_mm']=[[p[0]+t['dx'],p[1]+t['dy']] for p in v['polygon_mm']]
        result.append({k:v[k] for k in ('name','owner','polygon_mm','z_min_mm','z_max_mm')})
    return result

def analyze(d,spec,meta):
    f=d['furniture'];fixed=obstacles(d);states=[];route_rows=[];components=supports(meta)
    ops=copy.deepcopy(g.OPS)
    ops['dishwasher_open']=[d['parts']['dishwasher'][0],1474,600,650]
    laundry=d['workflow_routes']['洗烘归柜']['points']
    # For moved cabinet the endpoint follows its new frontage, not its obsolete position.
    points=copy.deepcopy(laundry)
    if f['entry_wardrobe']['box']!=g.F['entry_wardrobe']['box']:points[-1]=center(front_zone(f['entry_wardrobe'],620))
    for seats in (4,6):
        chairs=[n for n in f if n.startswith(f'chair{seats}_')]
        for label,pulled in [('正常',[]),*[(n,[n]) for n in chairs],('全部拉出',chairs)]:
            obs=obstacles(d,seats,pulled);physical=[];equipment=[];shared=[];support_hits=[]
            for n in chairs:
                q=obs[n];original=f[n]['box'];travel=aabb(g.rectpoly(q)+g.rectpoly(original))
                for k,b in obs.items():
                    if k==n or k=='table'+str(seats):continue
                    if overlap(travel,b):physical.append([n,k])
                for k,b in ops.items():
                    if k.startswith(('fridge','tower','coffee','microwave','dishwasher','island')) and overlap(q,b):
                        (equipment if k.endswith('_open') else shared).append([n,k])
                for c in components:
                    if c['owner']=='table'+str(seats) and c['z_min_mm']<f[n]['seat_height_mm'] and g.collision(g.rectpoly(travel),c['polygon_mm']):support_hits.append([n,c['name']])
            states.append({'seats':seats,'state':label,'fixed_and_continuous_pull_hits':physical,'equipment_open_hits':equipment,'operator_overlaps':shared,'support_hits':support_hits})
            for width in WIDTHS:
                row=route_check(d,points,obs,width)
                row.update(seats=seats,state=label,workflow='洗烘归柜')
                row['operation_overlaps']=sweep_hits(row['path'],width,{n:v['box'] for n,v in d['use_zones'].items()}) if row['path'] else []
                route_rows.append(row)
    # Explicit complete food sequence, with approach points derived from the actual surfaces/chair.
    food=[]
    for seats in (4,6):
        for width in WIDTHS:
            half=width/2;chair=f[f'chair{seats}_0'];end=center(front_zone({'box':chair['box'],'front':{'south':'north','north':'south','east':'west','west':'east'}[chair['facing']]},width))
            waypoints=[center(front_zone(f['fridge'],width)),center(front_zone(f['sink'],width)),center(front_zone(f['prep'],width)),center(front_zone(f['hob'],width)),center(front_zone(f['island'],width)),end]
            steps=[];obs=obstacles(d,seats)
            for title,a,b in zip(('冰箱到洗菜','洗菜到备菜','备菜到灶台','烹饪到岛台','端餐到实际餐椅后入座点'),waypoints,waypoints[1:]):
                row=route_check(d,[a,b],obs,width);row['step']=title;steps.append(row)
            food.append({'seats':seats,'width_mm':width,'steps':steps,'all_transfers_reachable':all(x['path'] for x in steps),'scope':'移动时关闭设备；取物开门及装卸单列；入座须本人拉椅，非端着方篮直接坐下'})
    zones={n:copy.deepcopy(v) for n,v in d['use_zones'].items()}
    for n,b in family_zones(d).items():zones[n]={'box':b,'room':'Study'}
    zones['bath_caregiver']={'box':[150,2024,600,600],'room':'Bath_Public','state':'陪护600方形试位，非已验证人体工学'}
    zonehits=[]
    for n,v in zones.items():
        exclude={v.get('owner'),'shower_public' if n=='shower_entry' else None}
        if n=='desk_pull':exclude.add('study_chair')
        hit=[k for k,b in fixed.items() if k not in exclude and overlap(v['box'],b)]
        zonehits.append({'state':n,'box':v['box'],'hits':hit})
    overlaps=[{'states':[a,b],'classification':'互斥状态' if {a,b} in ({'child_seated','child_pull'},{'shoe_seat_folded','shoe_seat_open'},{'laundry_folded','laundry_table_open'}) else '操作时间重叠'} for a,b in itertools.combinations(zones,2) if overlap(zones[a]['box'],zones[b]['box'])]
    family=[x for x in zonehits if x['state'] in family_zones(d)]
    bath=[x for x in overlaps if all(n.startswith(('public_','shower_','bath_')) for n in x['states'])]
    storage={k:sum(v[k] for v in capacity(f)) for k in ('net_mm','hanging_mm','rail_mm','drawers')}
    fixed_hits=[]
    active=[(n,v) for n,v in f.items() if v['room']!='Dining_6']
    for n,v in active:
        for k,b in d['walls'].items():
            if overlap(v['box'],b):fixed_hits.append([n,k])
    for (n,v),(k,w) in itertools.combinations(active,2):
        if min(v.get('z',0)+v['height'],w.get('z',0)+w['height'])<=max(v.get('z',0),w.get('z',0)):continue
        nesting={frozenset(('study_chair','desk')),frozenset(('child_chair','child_desk'))}
        nesting.update(frozenset((chair,'table'+chair[5])) for chair in f if chair.startswith('chair'))
        if frozenset((n,k)) in nesting:continue
        if overlap(v['box'],w['box']):fixed_hits.append([n,k])
    kitchen={'prep_width_mm':f['prep']['box'][2],'north_run_mm':sum(f[n]['box'][2] for n in ('hob','prep','sink')),'east_west_clear_width_mm':3976-(d['walls']['wall_bath_east_0'][0]+120),'dishwasher_600_fits_prep':f['prep']['box'][2]>=600,'dishwasher_position_retained_mm':d['parts']['dishwasher'],'status':'安装模块、燃气与排污待核；柜缩窄不代表设备可缩窄'}
    px,py,pw,ph=f['prep']['box'];dx,dy,dw,dh=d['parts']['dishwasher']
    kitchen['dishwasher_retained_position_within_prep']=px<=dx and dx+dw<=px+pw
    kitchen['dishwasher_relocation_required']=not kitchen['dishwasher_retained_position_within_prep']
    south_gap={str(seats):min(pull(f[n]['box'],f[n]['facing'])[1]-(f['coffee']['box'][1]+f['coffee']['box'][3]) for n in f if n.startswith(f'chair{seats}_')) for seats in (4,6)}
    return {'id':spec['id'],'label':spec['label'],'cost':spec['cost'],**meta,'fixed_hits':fixed_hits,'dining_states':states,'routes':route_rows,'food_workflow':food,'use_states':zonehits,'operation_overlaps':overlaps,'family_states':family,'bath_overlap_pairs':bath,'capacity':storage,'table_supports':components,'motions':motion_check(d),'kitchen':kitchen,'south_pulled_chair_to_coffee_y_gap_mm':south_gap,'bath_area_m2':sum(b[2]*b[3]/1e6 for b in d['rooms']['Bath_Public'])}

def diagram(d,record,baseline,filename,bounds,states=False,seats=4):
    """Same numeric scale in both panels; no current-model projection applied to candidates."""
    x,y,w,h=bounds;scale=min(640/w,650/h);svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="930" viewBox="0 0 1440 930" data-comparison="layout" data-layout-sha256="{sha("data/layout.json")}">', '<rect width="1440" height="930" fill="#fbfaf5"/>']
    def text(px,py,s,size=17):svg.append(f'<text x="{px}" y="{py}" font-family="Microsoft YaHei,sans-serif" font-size="{size}" fill="#233e38">{g.esc(s)}</text>')
    text(30,40,'R10.5 候选比较 · '+record['label']+f' · {seats}人组',25)
    for index,layout in enumerate((baseline,d)):
        ox=30+index*710;oy=115
        text(ox,85,'当前正式基线' if index==0 else '独立候选 · 未采用',20)
        svg.append(f'<defs><clipPath id="panel{index}"><rect x="{ox}" y="{oy}" width="{w*scale}" height="{h*scale}"/></clipPath></defs><g clip-path="url(#panel{index})">')
        def pt(px,py):return ox+(px-x)*scale,oy+(y+h-py)*scale
        def box(b,fill,stroke,label=None,dash=False):
            if not overlap(b,bounds):return
            px,py=pt(b[0],b[1]+b[3]);bw,bh=b[2]*scale,b[3]*scale
            svg.append(f'<rect x="{px}" y="{py}" width="{bw}" height="{bh}" fill="{fill}" fill-opacity="0.6" stroke="{stroke}" stroke-dasharray="{4 if dash else 0}"/>')
            if label and bw>26 and bh>15:text(px+3,py+min(bh-2,15),label,12)
        for n,b in layout['walls'].items():box(b,'#8b928c','#626962')
        for n,v in layout['furniture'].items():
            if v['room']==f'Dining_{10-seats}' or n=='screen':continue
            changed=n not in baseline['furniture'] or v!=baseline['furniture'][n]
            box(v['box'],'#ecc098' if changed else '#c8ddd0','#a15b2e' if changed else '#34735e',g.name(n))
        for v in layout['doors'].values():box(v['open_box'],'#f5d3ad','#b36b36')
        if states:
            for n,z in layout['use_zones'].items():
                if z['room'] in ('Study','Bath_Public','Bedroom_B','Balcony_B'):box(z['box'],'none','#b6473b',None,True)
            for n,b in family_zones(layout).items():box(b,'none','#b6473b',None,True)
            for n in ('entry_wardrobe','master_narrow'):box(front_zone(layout['furniture'][n],600),'none','#b6473b','取衣600',True)
            for n,v in layout['furniture'].items():
                if n.startswith(f'chair{seats}_'):box(pull(v['box'],v['facing']),'none','#b6473b','拉椅',True)
            for n,b in g.OPS.items():
                if n.endswith('_open'):box(b,'none','#467896',None,True)
        for c in record['table_supports'] if index else supports({'transforms':{}}):
            if c['owner']=='table'+str(seats):box(aabb(c['polygon_mm']),'#6c705d','#535b48')
        # Always show the supplied route as well as a searched route, so failures remain visible.
        route=layout['workflow_routes']['洗烘归柜']['points'] if index==0 else next(v['path'] for v in record['routes'] if v['seats']==seats and v['state']=='正常' and v['width_mm']==620)
        if route:
            points=' '.join(f'{a},{b}' for a,b in [pt(*p) for p in route])
            svg.append(f'<polyline points="{points}" fill="none" stroke="#467896" stroke-width="2"/>')
        svg.append('</g>')
        px,py=pt(x,y);svg.append(f'<path d="M {px} {py+24} h {1000*scale}" stroke="#233e38" stroke-width="3"/>');text(px,py+46,'1000 mm · X东 / Y北',13)
    text(30,850,'橙色为候选变动；红虚线为操作包络；蓝线为620路线。两栏同尺度；未通过项见报告。',16)
    text(30,880,'门板/把手按1°采样；现场结构、设备、排水及新风未知。概念比较不等于施工通过。',16)
    svg.append('</svg>');(R/'drawings/svg'/filename).write_text('\n'.join(svg),encoding='utf-8')

def publish(table):
    base=read('data/layout.json');source=read('data/schedules/layout_comparison.json')
    assert source['baseline_sha256']==sha('data/layout.json'),'Candidate baseline changed; rebase explicitly'
    source_paths=('data/layout.json','data/schedules/layout_comparison.json','data/schedules/bedroom_solar.json','scripts/layout_comparison.py','scripts/bedroom_study.py','scripts/wardrobe_geometry.py','scripts/room_validation.py','scripts/validate_2d.py','scripts/plan2d.py','model/projection_snapshot.json')
    source_hashes={p:sha(p) for p in source_paths}
    cached=read('reports/layout_comparison.json') if (R/'reports/layout_comparison.json').exists() else {}
    if cached.get('analysis_schema')!=2 or cached.get('sources')!=source_hashes:cached={}
    records=[];drawings=[];layouts={}
    for spec in source['candidates']:
        print('Layout comparison:',spec['id'],flush=True)
        d,meta=apply_candidate(base,spec);layouts[spec['id']]=d
        record=next((v for v in cached.get('candidates',[]) if v['id']==spec['id']),None)
        if record is None:record=analyze(d,spec,meta)
        records.append(record)
        bounds=([-3650,2700,4500,3800] if spec['id']=='side' else [-800,6000,7900,4400] if spec['id']=='wardrobe' else [-3650,2700,10600,7500] if spec['id']=='minimal' else [400,2700,3850,3650] if spec['id']=='child_adjust' else [-3600,-3200,9000,6200])
        name='80-compare-'+spec['id']+'.svg';diagram(d,record,base,name,bounds,True);drawings.append((name,'候选比较：'+spec['label']))
        if spec['id'] in ('baseline','dining_south','dining_rotate'):
            name='81-dining6-'+spec['id']+'.svg';diagram(d,record,base,name,[-300,-3200,4500,4700],True,6);drawings.append((name,'六人候选：'+spec['label']))
    assumptions=read('data/schedules/bedroom_solar.json');bedrooms={}
    for cid,room in [('baseline','A'),('wardrobe','A'),('baseline','B'),('child_adjust','B'),('baseline','D')]:
        # No override helper: its reference path preserves BOTH bedside tables and accessories.
        print('Candidate bed frames:',cid,room,flush=True)
        v=cached.get('bedrooms',{}).get(cid+'_'+room)
        if v is None:v=check_candidate(layouts[cid],{'id':cid,'room':room,'label':cid},assumptions)
        bedrooms[cid+'_'+room]={k:v[k] for k in ('routes','fixed_hits','door_sweep_hits')}
        for row in bedrooms[cid+'_'+room]['routes']:
            row['width_checks']={str(width):'可达下界覆盖' if width<=row['width_lower_mm'] else '超过可达上界' if width>=row['width_upper_exclusive_mm'] else '25mm区间内未定' for width in WIDTHS}
    report={'revision':base['revision'],'baseline_sha256':source['baseline_sha256'],'sources':{p:sha(p) for p in ('data/layout.json','data/schedules/layout_comparison.json','scripts/layout_comparison.py','scripts/bedroom_study.py','scripts/wardrobe_geometry.py','scripts/room_validation.py','scripts/validate_2d.py','model/projection_snapshot.json')},'status':'候选比较完成；无方案获施工或整体使用通过；当前布局及模型保持','method':{'routing':'轴向固定方形，门90°、45门框、50把手；障碍边坐标A*，完整方形位于房间/门洞并集；斜向指定线用保守AABB','widths_mm':list(WIDTHS),'motion':'0到90每1度采样；未解析证明连续运动；柜门为现有无突出把手概念','states':'四/六人互斥，单椅及全拉出分别检查；柜门/抽屉/人和床架0/25/50/100单列；操作状态不假装同时兼容'},'site_dependencies':source['site_dependencies'],'historical_issues':base['historical_issues'],'candidates':records,'bedrooms':bedrooms,'drawings':[x[0] for x in drawings]}
    report['sources']=source_hashes
    report['analysis_schema']=2
    assert all(sha(p)==h for p,h in source_hashes.items()),'Source changed during comparison; rebuild required'
    g.dump(R/'reports/layout_comparison.json',report)
    assert read('data/layout.json')==base and sha('data/layout.json')==source['baseline_sha256'],'Formal layout changed during comparison'
    rows=[]
    for c in records:
        route=next(v for v in c['routes'] if v['width_mm']==620 and v['seats']==4 and v['state']=='正常')
        rows.append([c['id'],c['label'],route['alternative_length_mm'],len(c['fixed_hits']),len(c['bath_overlap_pairs']),c['capacity']['net_mm'],c['kitchen']['prep_width_mm'],c['kitchen']['east_west_clear_width_mm'],len(c['changes']),c['cost']])
    table('全屋候选收益代价.csv',['编号','候选','四人620替代路径mm','固定命中数','卫浴操作重叠对数','主卧柜内净宽mm','备菜宽mm','厨房东西净宽mm','显式变动项数','代价及条件'],rows)
    table('全屋候选路线.csv',['候选','人数','椅状态','宽度mm','指定命中','指定长度mm','替代长度mm','结论','路径mm'],[[c['id'],v['seats'],v['state'],v['width_mm'],';'.join(v['specified_hits']),v['specified_length_mm'],v['alternative_length_mm'],v['status'],json.dumps(v['path'])] for c in records for v in c['routes']])
    table('全屋候选操作.csv',['候选','状态','实体命中','包络mm'],[[c['id'],v['state'],';'.join(v['hits']),json.dumps(v['box'])] for c in records for v in c['use_states']])
    lines=['# 全屋布局复核与候选比较','',report['status']+'。未运行三维渲染。','',f'基线 SHA256：`{source["baseline_sha256"]}`。所有改动保存为独立输入，逐项 before/after 在[完整报告](../reports/layout_comparison.json)。','', '## 收益与代价（不设加权总分）','','|候选|四人620替代线 m|柜内净宽 mm|备菜宽 mm|厨房东西净宽 mm|卫浴重叠对|代价|','|---|---:|---:|---:|---:|---:|---|']
    for row in rows:
        lines.append('|'+ '|'.join(map(str,[row[1],round(row[2]/1000,2) if row[2] else '未找到',row[5],row[6],row[7],row[4],row[9]]))+'|')
    lines += ['', '|候选|四人全拉椅620替代线|六人全拉椅620替代线|南排拉椅到咖啡柜Y向间距 mm（四/六）|', '|---|---|---|---|']
    for c in records:
        pulls=[next(v for v in c['routes'] if v['width_mm']==620 and v['seats']==seats and v['state']=='全部拉出') for seats in (4,6)]
        lines.append('|'+ '|'.join([c['label'],*['有路径；操作仍须错时' if v['path'] else '未找到' for v in pulls],'/'.join(str(round(c['south_pulled_chair_to_coffee_y_gap_mm'][str(seats)])) for seats in (4,6))])+'|')
    lines += ['', '路线长度从洗烘阳台候选起点到柜前端点计算；迁柜后终点随柜改变，不冒充同终点寻径收益。指定失败及所有500/600/620/900结果均保留；没有路径不等于任意姿态的人不可达。正常状态路径成立不代表设备装卸、开柜或拉椅时同时可通行。','', '## 单项判断','']
    by={v['id']:v for v in records}
    for cid in ('side','wardrobe','dining_south','dining_rotate','basin_out','bath150','bath300','child_adjust','minimal'):
        c=by[cid];normal=next(v for v in c['routes'] if v['width_mm']==620 and v['seats']==4 and v['state']=='正常')
        lines.append(f'- **{c["label"]}**：固定命中{len(c["fixed_hits"])}项；正常四人620：{normal["status"]}。{c["cost"]}。')
    for cid in ('baseline','wardrobe'):
        vals=[v for v in bedrooms[cid+'_A']['routes'] if v['frame_mm']==50 and v['state']=='取衣站人' and v['target'] in ('西侧上下床','东侧上下床')]
        lines.append(f'- 主卧{cid}：床架各侧50、600取衣站人时，到床两侧路径下界分别为 '+ '/'.join(str(v['width_lower_mm']) for v in vals)+'mm；床头几和窄柜均保留。')
    lines += ['', '主卧850mm是房间内路径下界，入口起点在门洞内侧；该卧室专项不扣全屋路线中的门套与突出把手，不能宣称850mm方篮已穿过房门。门板、把手及柜门1°运动采样独立保留，进出主卧以全屋500/600/620/900路线结果为准。', '', '优先供选择的是少改动组合：它解除浅柜北段实体占用，并改善主卧取衣时穿行，收纳与床位保持；浅柜南段仍与全开门互斥。餐区方案的价值须结合四/六人拉椅、设备开启和端餐全过程判断；南移100只改善北侧名义空间，同时把南排间距由698降到598mm。旋转后的Y向间距不等同实际连续通道宽度。', '', '扩卫150的650备菜柜在当前坐标下名义容纳600设备，但左右余量、分隔板和安装仍须厂家核定；扩卫300的500备菜柜名义宽度不足，保留原设备坐标时跨入灶柜。两者均只作现场条件候选。']
    lines += ['', '儿童试坐档仅降低桌椅高度，不扩大650mm附近的平面照护通道。现有柜内低位收纳调整不新增容量；孩子身高、脚踏、肘高、腿部与防倾倒需选型试坐。床架100mm敏感性不能替代真实外尺寸。', '', '客卫外置洗手盆只分离洗手；如厕、换衣、进淋浴和陪护仍需核对。扩卫保持灶680与水槽776，优先从800备菜柜扣除150/300；300方案剩500，无法承诺容纳600洗碗机。设备保持原位以公开安装失败，未偷偷删除设备。厨房东西宽度是北段几何宽度，未扣人和设备开启。', '', '## 状态与证据', '', '[完整报告](../reports/layout_comparison.json) · [收益代价CSV](../tables/全屋候选收益代价.csv) · [路线CSV](../tables/全屋候选路线.csv) · [操作CSV](../tables/全屋候选操作.csv)', '', '冰箱→洗菜→备菜→灶台→岛台→实际餐椅后入座点逐段寻径，设备开门/抽屉另列。仅移动过程在关闭设备状态，不宣称全流程同时完成。座高与桌下净高来自输入；餐桌支撑从当前投影快照提取并与桌椅刚性变换，座面高度相交及连续拉椅另核。', '', '家庭厅浅柜北段边几命中已计入正式二维报告 usage_conflicts；usage_checks_passed 为 false。交付一致性通过仅代表文件和数据一致。原A门把手历史问题及现场未知保持公开。', '', '## 同尺度对照与操作状态图','']
    for n,title in drawings:lines.append(f'- [{title} PNG](../drawings/png/{n[:-4]}.png) · [SVG](../drawings/svg/{n})')
    (R/'docs/layout-comparison.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return drawings
