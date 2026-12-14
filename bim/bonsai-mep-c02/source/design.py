from pathlib import Path
import json, math, csv, collections
HERE=Path(__file__).resolve().parent
layout=json.loads((HERE/'layout.json').read_text())
systems={}; nodes={}; edges=[]
def sys(id, cn, typ, col, shape='PIPE', size=25):
    systems[id]=dict(id=id,name=cn,type=typ,color=col,shape=shape,size=size)
sys('CW','生活冷水','DOMESTICCOLDWATER','#006daa',size=25)
sys('HW','生活热水','DOMESTICHOTWATER','#e03752',size=20)
sys('SW','生活污废水','SEWAGE','#85502a',size=50)
sys('CD','空调冷凝水','DRAINAGE','#6255b8',size=25)
sys('REF','空调冷媒双管包络','REFRIGERATION','#337f92',size=45)
sys('FA','独立新风送风','VENTILATION','#13885e','DUCT',185)
sys('EA','独立新风回／排风','VENTILATION','#728e35','DUCT',185)
sys('EXA','主卫排风','EXHAUST','#9f6730','DUCT',100)
sys('EXB','客卫排风','EXHAUST','#bb8423','DUCT',100)
sys('KE','厨房油烟','EXHAUST','#bf5820','DUCT',150)
sys('NET','网络／光纤与数据','DATA','#ac2a93','CONDUIT',25)
sys('CTL','调光／控制弱电预留','CONTROL','#7851b1','CONDUIT',20)
sys('EQ','保护接地与局部等电位接口','EARTHING','#557534','CONDUIT',20)
circs={}
def circ(id,name,w,grp='P'):
    sys(id,name,'LIGHTING' if grp=='L' else 'ELECTRICAL', '#ca8100' if grp=='L' else '#00559a','CONDUIT',14)
    circs[id]=(name,w,grp)
for item in [
('P01','客餐厅普通插座／影音',None),('P02','主卧及客房插座',None),('P03','儿童房及家庭厅插座',None),('P04','厨房台面小电器',None),
('P05','洗碗机',None),('P06','冰箱',None),('P07','蒸烤一体机',3100),('P08','嵌入式微波炉',1270),('P09','咖啡区台面',None),
('P10','主卫插座及洁具预留',None),('P11','客卫插座及洁具预留',None),('P12','洗衣机',None),('P13','干衣机',None),
('P14','净水与洗涤设备',None),('P15','油烟机及电灶设备接口（分别待定）',None),('P16','阳台基站（备用）',None),
('P17','独立新风机及检修断电',None),('P18','弱电柜及网络设备',None),('P19','制热水设备备用接口',None),
('AC1','空调客厅设备电源',None),('AC2','空调主卧设备电源',None),('AC3','空调儿童房设备电源',None),('AC4','空调客房设备电源',None),('AC5','空调家庭厅设备电源',None),
('L01','玄关／客厅照明',None,'L'),('L02','餐区／厨房照明',None,'L'),('L03','主卧／主卫照明',None,'L'),('L04','家庭厅／儿童房照明',None,'L'),('L05','客房／客卫／阳台照明',None,'L'),
('F01','主卫排风电源（独立控制）',None),('F02','客卫排风电源（独立控制）',None),('P20','电灶专用预留，非燃气改造',None),('P21','餐边备用（非地插）',None),('P22','幕布／窗帘及备用控制电源',None),('P23','玄关／大件柜可达备用',None)]:
    circ(*item)
# Direction for pressure pipes/air/electric is source → sink; gravity edges are already upstream → downstream.
def n(id,s,p,cls='J',room='',label='',status='设计预留',size=None,host=''):
    assert id not in nodes and s in systems,id
    nodes[id]=dict(id=id,sys=s,xyz=list(p),kind=cls,room=room,name=label or id,status=status,size=size,host=host)
    return id
def e(a,b,*via,size=None,status='设计预留',note=''):
    s=nodes[a]['sys']; assert nodes[b]['sys']==s,(a,b)
    pts=[nodes[a]['xyz'],*map(list,via),nodes[b]['xyz']]
    pts=[p for i,p in enumerate(pts) if i==0 or p!=pts[i-1]]
    assert len(pts)>1,(a,b)
    edges.append(dict(id=f'{s}-{len(edges)+1:04}',sys=s,a=a,b=b,pts=pts,size=size or systems[s]['size'],status=status,note=note))
def fixture(id,s,p,room,name,host=''):
    return n(id,s,p,'FIX',room,name,'洁具实际接管位置待选型',host=host)
# Plumbing: distributed wet-zone drops, with conditional feed at each unverified interface, no invented building riser.
wet=[
('A','Bath_A',(65,9875),[( 'BAS', (880,9755),'主卫盆','Bath_A_basin'),('WC',(-80,9760),'主卫坐便器','Bath_A_wc')]),
('B','Bath_Public',(330,2640),[('BAS',(1490,1730),'客卫盆','Bath_Public_basin'),('WC',(660,2570),'客卫坐便器','Bath_Public_wc'),('SH',(-670,2545),'客卫淋浴','shower_public')]),
('K','Kitchen',(3810,2640),[('SK',(3590,2500),'主水槽','sink'),('DW',(3050,2480),'洗碗机',''),('RO',(3300,2490),'净水器','')]),
('W','Balcony_B',(4920,2420),[('WM',(4830,2260),'洗衣机',''),('RB',(4870,420),'扫拖基站备用','')])]
for s,zbase,yoffset in [('CW',550,0),('HW',650,-105)]:
    for key,room,(x,y), fs0 in wet:
        fs=[t for t in fs0 if s=='CW' or t[0] in ('BAS','SH','SK')]
        if not fs: continue
        adj=-175 if s=='HW' and key=='A' else yoffset
        src=n(f'{s}-{key}-IN',s,(x,y+adj,1050 if s=='CW' else 1150),'BOUND',room,'分区冷热给水接驳待查','未经验证；不可接驳')
        valve=n(f'{s}-{key}-V',s,(x,y+adj,zbase),'VALVE',room,'分区可达关断阀','柜内／服务带，检修面待核')
        e(src,valve)
        ordered=sorted(fs,key=lambda f:abs(f[1][0]-x))
        last=valve
        for ident,(u,v),name,host in ordered:
            # Offset hot/cold ports horizontally and distinguish shutoff valves from equipment interfaces.
            u += 55 if s=='HW' else 0
            if key=='W' and ident=='RB': u=4800
            tee=n(f'{s}-{key}-{ident}-T',s,(u,y+adj,zbase),'J',room,'墙侧或柜后给水分支')
            if nodes[last]['xyz']!=nodes[tee]['xyz']: e(last,tee,note='仅户内服务带，不认定穿墙或已有供水')
            last=tee
            yy=v+(55 if s=='HW' else 0)
            takeoff=last
            if key=='W' and ident=='RB':
                tee2=n('CW-W-RB-R',s,(u,500,zbase),'VALVE',room,'基站独立阀及防回流预留','备用；防冻／厂家核查后再设')
                e(last,tee2,note='阳台侧服务带；不穿门槛，防冻未验证'); takeoff=tee2
            ep=fixture(f'{s}-{key}-{ident}',s,(u,yy,1020 if ident=='SH' else (750 if ident=='WM' else (420 if ident=='WC' else 720))),room,name+' '+s,host)
            e(takeoff,ep,(u,yy,zbase),note='末端独立关断／设备防回流按厂家复核')
# Gravity drainage: measured outlet is required. Sample pipe center elevations represent a scenario, not existing slab void.
def dr(key,room,end,header,fixtures):
    out=n('SW-'+key+'-OUT','SW',end,'BOUND',room,'污废水接驳／流向待测','未验证，禁止按此开孔或接驳')
    hub=n('SW-'+key+'-CO','SW',header,'CLEAN',room,'可达清扫口／汇流点','饰面、检修口及反臭复核')
    e(hub,out,size=75 if key in ('B','K','W') else 50,status='条件排水',note='下游为假定接驳，不代表有实管或能接入')
    for j,(id,xy,z,host,name) in enumerate(fixtures):
        dx,dy=xy
        up=(dx,dy,header[2]+max(18,round((abs(dx-header[0])+abs(dy-header[1]))*.021)))
        trap=n('SW-'+key+'-'+id+'-TR','SW',up,'TRAP',room,name+'存水弯／适配器','地漏检查水封；设备按制造商防回流；不重复设水封')
        f=fixture('SW-'+key+'-'+id,'SW',(dx,dy,z),room,name,host)
        e(f,trap,status='条件排水',note='入口中心为协调点，不是排水口现场坐标')
        dist=abs(dx-header[0])+abs(dy-header[1])
        mid=(header[0],dy,round(header[2]+(up[2]-header[2])*abs(dy-header[1])/dist,3))
        e(trap,hub,mid,status='条件排水',note='设计方案坡向与排水层均须校核，不能穿切楼板')
dr('A','Bath_A',(100,9870,105),(200,9850,125),[('BAS',(880,9805),480,'Bath_A_basin','主卫盆')])
dr('B','Bath_Public',(322,2624,-100),(260,2520,-78),[('BAS',(1510,1890),470,'Bath_Public_basin','客卫盆'),('SH',(-560,2480),0,'shower_public','淋浴地漏'),('FD',(1050,2545),0,'','客卫干区地漏')])
dr('K','Kitchen',(3810,2640,89),(3680,2590,102),[('SK',(3590,2520),450,'sink','主水槽'),('DW',(2930,2500),520,'','洗碗机间接排水（是否接主槽组件按厂家）'),('RO',(3300,2500),440,'','净水浓水排水接口')])
dr('W','Balcony_B',(4910,2510,63),(4790,2440,80),[('WM',(4710,2250),710,'','洗衣机立管／带水封专用接口')])
for k, room, x, y, oy, host in [
    ('A','Bath_A',-80,9525,9900,'Bath_A_wc'),('B','Bath_Public',645,2515,2700,'Bath_Public_wc')]:
    a=fixture('SW-'+k+'-WC','SW',(x,y,0),room,'排污口示意，不是坑距',host)
    b=n('SW-'+k+'-SOIL','SW',(x,oy,-180),'BOUND',room,'坐便器排污立管接口待核','禁止切板，不移动坑位直至实测')
    e(a,b,(x,y,-148),size=110,status='条件排水',note='独立排污示意；坑位／原支管及板厚未知')
# Unified option: retained existing legal tie points override trunk routing after survey.
for s,z,dy in [('CW',2370,0),('HW',2305,-80)]:
    b=n(s+'-SOURCE',s,(3840,1650+dy,1150),'BOUND','Kitchen','入户冷水／热源统一接驳候选','现有总阀、热源型式及楼栋系统未核；不是现状')
    m=n(s+'-METER',s,(3770,1650+dy,1100),'VALVE','Kitchen','总关断与分区供水服务位' if s=='CW' else '热水接口关断和泄压条件待核','入户压力、热源服务说明和维修空间待查')
    e(b,m,status='备选路由',note='有原合法接口时以原接口为先；未确定热源、计量和阀件尺寸')
    mc=n(s+'-MN',s,(3700,1640+dy,z),'J','Kitchen','净／热水主线条件配水点')
    e(m,mc,(3770,1650+dy,z),(3700,1650+dy,z),status='备选路由')
    j1=n(s+'-JH',s,(645+dy,870+dy,z),'J','Hall','中部吊顶条件节点')
    e(mc,j1,(3700,870+dy,z),status='备选路由',note='冷热保温分开，交叉须核电气及室内标高')
    j2=n(s+'-JF',s,(-1830+dy,3650+dy,z),'J','Study','家庭厅门户条件节点')
    e(j1,j2,(-2050+dy,870+dy,z),(-2050+dy,2360+dy,z),(-1830+dy,2360+dy,z),status='备选路由',note='不可绕穿承重墙；核家庭厅门楣与净高')
    for k,root,way in [('K',mc,[(3810,2200)]),('B',j1,[(645,1530),(330,1560)]),
             ('A',j2,[(-60,3740),(-60,6870),(1600,6870),(1600,9040),(990,9040)]),
             ('W',mc,[(3700,890),(4430,890),(4860,1460)])]:
        if s+'-'+k+'-IN' not in nodes: continue
        t=s+'-'+k+'-IN'; q=nodes[t]['xyz']; x,y,_=nodes[root]['xyz']
        path=[]
        for u,v in way+[(q[0],q[1]-dy)]:
            v+=dy
            if x!=u and y!=v: path.append((u,y,z))
            path.append((u,v,z));x,y=u,v
        e(root,t,*path,status='备选路由',note='假设顶部可走；若现有分区接点可用，取消相应跨区新线；先复核结构、横梁与湿区防水')
# Unselected island/pumped drain remains a hold; balcony robot is a metered optional connection only.
r=n('SW-W-RB-OUT','SW',(4850,590,480),'BOUND','Balcony_B','基站泵排空气间隙／合法受水点暂留','与洗衣机接点及阳台雨污分流均未核；不接雨水')
rs=n('SW-W-RB-EQ','SW',(4780,450,285),'FIX','Balcony_B','基站废水备选接口','设备是否自泵、扬程及防回流按型号确认')
# Model pumped routing as a separate system without gravity claims.
sys('PW','基站泵排（仅备用）','WASTEWATER','#9c553a',size=20)
nodes[r]['sys']='PW';nodes[rs]['sys']='PW'
e(rs,r,(4780,450,500),(4850,450,500),(4850,590,500),status='备选路由',note='只作为候选；泵扬程、介质、受水器未核，不计入重力校核')
# Island intentionally dry; no fabricated island drain or route through the slab.
# Kitchen hood stays independent; bath ducts go to separate unverified interfaces, not the fresh-air circuit.
for s,room,head,fan,end,desc in [
 ('EXA','Bath_A',(840,9040,2520),(850,9380,2590),(70,9830,2590),'止回及检修；确认不是烟道或新风管'),
 ('EXB','Bath_Public',(760,2220,2500),(420,2320,2580),(220,2630,2580),'止回及检修；无窗湿区独排'),
 ('KE','Kitchen',(2060,2430,1980),(2190,2550,2460),(2450,2630,2460),'核实原烟道、止回与拆洗；不得接卫生间或新风')]:
    a=n(s+'-INT',s,head,'AIR',room,'吸入口／罩口')
    b=n(s+'-FAN',s,fan,'FAN',room,'排风设备检修接口','未确定型号、静压和风量')
    c=n(s+'-SHAFT',s,end,'BOUND',room,'排气竖井接驳待实测','不确认竖井存在，不开孔')
    e(a,b,(head[0],head[1],fan[2]),(fan[0],head[1],fan[2]),note=desc)
    e(b,c,(end[0],fan[1],fan[2]),note=desc)
# Fresh-air trunk in dry zones. Geometry is independent of the wind-simulation estimates.
for s, y, z in [('FA',1620,2550),('EA',1860,2580)]:
    inx=4700 if s=='FA' else 4350
    wh=n(s+'-EXT',s,(inx,210 if s=='FA' else 2600,z),'BOUND','Balcony_B','室外进/排气候选界面','不指定外墙孔；间距、污染源、消防与物业均待核')
    h=n(s+'-HRV',s,(3650,900 if s=='FA' else 1100,z),'FAN','Kitchen','独立新风换气机接口','仅机位与检修候选；不与厨卫风管混用')
    if s=='FA': e(wh,h,(inx,900,z),(4070,900,z),note='路径需复核阳台门上部、外墙条件及过滤维护')
    else: e(h,wh,(4000,1100,z),(inx,1100,z),note='排气与进气防短路；厂家与物业核验')
    past=h
    for nm,u,v in [
        ('K',2500,900 if s=='FA' else 1100),('H',1300,800 if s=='FA' else 1010),('CORE',-450,800 if s=='FA' else 1010),
        ('WEST',-1850,y),('F',-1850,3840 if s=='FA' else 4080),('N',-270,3840 if s=='FA' else 4080)]:
        b=n(s+'-TR-'+nm,s,(u,v,z),'J',label='走廊／门户上部条件风管节点')
        p=nodes[past]['xyz']; e(past,b,(p[0],v,z),note='过墙点未批准；实测梁底／门楣后重排') if s=='FA' else e(b,past,(p[0],v,z),note='独立回风，不连接湿区排气')
        past=b
    defs = [('A','Bedroom_A',(2730,7280,2490),'N',[( -150,6050),(-150,6980),(2730,6980)]),
            ('B','Bedroom_B',(2890,4140,2490),'N',[(580,3750),(1160,3750),(1160,4140)]),
            ('F','Study',(-2750,4910,2480),'F',[(-2300,4650),(-2750,4650)]),
            ('L','Living',(-3050,-2600,2480),'WEST',[(-2250,1380),(-2250,-2150),(-3050,-2150)]),
            ('D','Bedroom_D',(1660,-4450,2490),'CORE',[(-440,-3380),(830,-3380),(830,-4450)])]
    if s=='EA':
        defs=[('F','Study',(-1500,4660,2490),'F',[(-1500,4310)]),('L','Living',(-2100,-1280,2500),'WEST',[(-1720,1440),(-1720,-1280)]),('C','C_Prep_Dining',(1950,-980,2490),'H',[(1510,1030),(1510,-980)])]
    for k,room,xyz,source,via in defs:
        a=s+'-TR-'+source; b=n(s+'-T-'+k,s,xyz,'AIR',room,'干区送风口' if s=='FA' else '干区回风口','布点预留；噪声、风量、门关闭工况和过流均待核')
        path=[(*p,z) for p in via]+[(xyz[0],xyz[1],z)]
        if s=='FA': e(a,b,*path,size=(150 if k in ('L','F','C') else 125),note='新风支管，关闭卧室门须另验过流／噪声')
        else: e(b,a,*reversed(path),size=(150 if k in ('L','F','C') else 125),note='干区回/排风；不以门缝模型证明性能')
# Five existing AC location envelopes. Refrigerant lines stop at facade-side interfaces; condensate never tied to rainwater.
ac=[
 ('1','Living',(-2820,-4840,2540),(-3760,-5010,2470),(-3250,-5450,2420),[(-3580,-5010)]),
 ('2','Bedroom_A',(6430,6650,2450),(6300,6370,2370),(6340,6470,2310),[(6380,6530)]),
 ('3','Bedroom_B',(3760,3190,2450),(3870,3620,2350),(3860,3410,2300),[(3820,3350)]),
 ('4','Bedroom_D',(3320,-6150,2415),(3080,-6150,2340),(3720,-6060,2290),[(3450,-6090)]),
 ('5','Study',(-1010,5980,2450),(-3230,5910,2340),(-2920,5790,2290),[(-2500,5750)])]
for k,room,p,b,q,via in ac:
    a=n('REF-'+k+'-UNIT','REF',p,'AC',room,'空调室内机冷媒接口')
    t=n('REF-'+k+'-EXT','REF',b,'BOUND',room,'冷媒双管外挂机候选交界','不代表外机位置获批；管长、高差、回油与厂家待核')
    e(a,t,*[(*v,p[2]) for v in via],(b[0],b[1],p[2]),note='双冷媒管＋保温包络，液／气管径和品牌均待选')
    d=n('CD-'+k+'-UNIT','CD',(p[0]+40,p[1]-20,p[2]-120),'J',room,'室内机冷凝水出水候选标高')
    start=nodes[d]['xyz']; end=(q[0],q[1],round(start[2]-max(30,(abs(start[0]-q[0])+abs(start[1]-q[1]))*.022),2))
    dt=n('CD-'+k+'-OUT','CD',end,'BOUND',room,'冷凝水合法排放接点未测','须核防臭／间接排放，不直接接雨水或立面滴水')
    mid=(end[0],start[1],round(start[2]-(start[2]-end[2])*abs(end[0]-start[0])/(abs(end[0]-start[0])+abs(end[1]-start[1])),3))
    e(d,dt,mid,status='条件排水',note='不封顶，先实测接点标高并通水验证')
# Per-room ceiling landing + switch points. Room drops are risers/raceway envelopes, not assumed embedded in bearing walls.
hubs={
 'Hall':(-2800,2210), 'Study':(-1570,3940), 'Bedroom_A':(1700,7160),'Bedroom_B':(1070,3770),
 'Bath_A':(1010,9030),'Bath_Public':(800,1650),'Kitchen':(2510,1120),'C_Prep_Dining':(1590,-1110),
 'Living':(-2440,-2670),'Bedroom_D':(840,-3650),'Balcony_A':(-2560,-5620),'Balcony_B':(4490,1060)}
# Primary route at ceiling level; exact transition over an opening (headroom unverified) rather than through an arbitrary partition.
routes={
 'Hall':[(-3040,2290)],'Study':[(-1950,2290),(-1950,3840)],
 'Bedroom_A':[(-1950,2290),(-1950,3840),(-110,3840),(-110,7180)],
 'Bedroom_B':[(-1950,2290),(-1950,3840),(110,3760),(785,3760)],
 'Bath_A':[(-1950,2290),(-1950,3840),(-110,3840),(-110,7510),(1680,7510),(1680,9000),(1420,9000),(1130,9000)],
 'Bath_Public':[(-2450,2250),(-2440,900),(595,900),(595,1500)],
 'Kitchen':[(-2450,2250),(-2440,900),(1900,900)],
 'C_Prep_Dining':[(-2450,2250),(-2440,900),(-430,900),(-380,-1000),(420,-1000)],
 'Living':[(-2450,2250),(-2520,850),(-2520,-2450)],
 'Bedroom_D':[(-2450,2250),(-2520,850),(-2520,-2470),(-520,-2500),(-520,-3568),(450,-3568)],
 'Balcony_A':[(-2450,2250),(-2520,850),(-2520,-5330)],
 'Balcony_B':[(-2450,2250),(-2440,900),(4130,883)]}
power={
 'P01':[('Living','影音及幕布预留',-1175,-1490,2180),('Living','投影吊装供电',-2980,-1980,2460),('Living','沙发侧双口',-4100,-3020,350),('Living','窗边落地灯',-4090,-4500,350),('Living','备用清洁插座',-4030,-296,350),('C_Prep_Dining','餐区备用',3800,-350,360)],
 'P02':[('Bedroom_A','主卧西床头插座',3400,9855,690),('Bedroom_A','主卧东床头插座',5820,9855,690),('Bedroom_A','主卧清洁备用',6380,7180,350),('Bedroom_D','客房床头插座',2640,-3155,690),('Bedroom_D','客房清洁备用',270,-4580,350)],
 'P03':[('Bedroom_B','儿童书桌插座',3090,2880,980),('Bedroom_B','儿童房有保护门床头插座',664,5247,1290),('Study','北桌左插座',-2130,6080,990),('Study','北桌右插座',-740,6080,990),('Study','阅读／清洁备用',-3260,5530,360),('Hall','玄关清洁备用',-3310,1380,360)],
 'P04':[('Kitchen','备餐台面一',2540,2680,1130),('Kitchen','备餐台面二',2940,2680,1130)],
 'P05':[('Kitchen','洗碗机隔邻柜检修口',3190,2570,440)],
 'P06':[('C_Prep_Dining','冰箱右侧检修插座 S02',3488,-2890,2070)],
 'P07':[('C_Prep_Dining','蒸烤机邻侧检修电源 S01a',1875,-2880,860)],
 'P08':[('C_Prep_Dining','微波炉邻侧检修电源 S01b',1875,-2802,1300)],
 'P09':[('C_Prep_Dining','咖啡机／磨豆机 S03',1000,-2970,1100),('C_Prep_Dining','咖啡备餐备用',1530,-2970,1100)],
 'P10':[('Bath_A','主卫镜柜旁防护点位',1140,9905,1130),('Bath_A','智能坐便器电源预留',-350,9650,450)],
 'P11':[('Bath_Public','客卫盆侧、防溅配电预留',1510,2070,1180),('Bath_Public','智能坐便器电源预留',850,2630,450)],
 'P12':[('Balcony_B','洗衣机侧面检修电源',4875,1820,1130)],
 'P13':[('Balcony_B','干衣机侧面检修电源',4950,1820,1570)],
 'P14':[('Kitchen','净水检修电源与管阀分层',3350,2580,565)],
 'P15':[('Kitchen','油烟机可达检修电源',1930,2675,2150)],
 'P16':[('Balcony_B','扫拖基站备用，留在干侧',4950,405,1280)],
 'P17':[('Kitchen','新风机旁检修断电',3650,1270,2320)],
 'P18':[('Hall','弱电柜专用插座与散热',-1160,2650,1280)],
 'P19':[('Kitchen','热水设备备用（不假设热源类型）',3820,1610,1800)],
 'P20':[('Kitchen','电灶专用接口，待选型',2290,2625,620)],
 'P22':[('Bedroom_A','主卧窗帘电源预留',6080,6300,2420),('Bedroom_B','儿童房窗帘电源预留',3950,4740,2410),('Bedroom_D','客房窗帘电源预留',2750,-6160,2400),('Living','休闲阳台窗帘预留，干侧',-3650,-4920,2420)],
 'P23':[('Hall','玄关柜格旁备用',-2490,2690,1080),('Study','大件柜外侧充电，勿在柜内封死',-2690,5070,1020)],
 'P21':[('C_Prep_Dining','岛台替代供电：餐边靠墙，不跨地面',3900,-2770,420)],
 'F01':[('Bath_A','主卫排风检修断电',920,9380,2400)],
 'F02':[('Bath_Public','客卫排风检修断电',420,2410,2390)]}
for k,room,p,b,q,via in ac: power['AC'+k]=[(room,'空调检修电源（室内／室外机供电型式待定）',p[0]-130,p[1],p[2]-130)]
switches={
 'Hall':(-3320,2310),'Study':(-2445,2930),'Bedroom_A':(620,6320),'Bedroom_B':(710,4250),
 'Bath_A':(1450,8570),'Bath_Public':(1085,1160),'Kitchen':(1810,1130),'C_Prep_Dining':(270,-184),
 'Living':(-2950,1015),'Bedroom_D':(80,-3085-130),'Balcony_A':(-3650,-5080),'Balcony_B':(4160,1260)}
light_rooms={
 'Hall':'L01','Living':'L01','C_Prep_Dining':'L02','Kitchen':'L02','Bedroom_A':'L03','Bath_A':'L03',
 'Study':'L04','Bedroom_B':'L04','Bedroom_D':'L05','Bath_Public':'L05','Balcony_A':'L05','Balcony_B':'L05'}
def panel(s): return n(s+'-DB',s,(-3190+4*list(circs).index(s),1310,1570+12*list(circs).index(s)),
              'BOARDPORT','Hall','户内强电箱回路端子','原箱／进线容量、接地与安装电缆实测',host='DB1')
def corners(start,way,end,z):
    out=[]; u,v=start[:2]
    for x,y in [*way,end[:2]]:
        if x!=u and y!=v: out.append((x,v,z))
        if (x,y)!=(u,v): out.append((x,y,z))
        u,v=x,y
    return out
def room_hubs(s, root, rs, z, low=False):
    ix=list(circs).index(s) if s in circs else ['NET','CTL','EQ'].index(s)
    ret={}
    # Every circuit uses independent paths. Design corridors can be shared conceptually, not the same conduit.
    ox=(30*(ix%9)-120) if not low else (180+35*ix)
    oy=(27*((ix//9)%5)-40) if not low else (110+47*ix)
    p=nodes[root]['xyz']
    top=n(s+'-RISER',s,(p[0]+ox,p[1]+oy,z),'J','Hall','顶侧主分支／穿线节点')
    e(root,top,(p[0],p[1],z),(p[0]+ox,p[1],z),note='可达竖向机电带，避开门扇和鞋柜检修')
    for room in sorted(set(rs)):
        u,v=hubs[room]; q=(u+ox,v+oy,z)
        nh=n(s+'-J-'+room,s,q,'J',room,'房间分线盒／过线保留','必须可检修；不选装在隐蔽死位')
        via=[(x+ox,y+oy+(55 if low else 0)) for x,y in routes[room]]
        e(top,nh,*corners(nodes[top]['xyz'],via,q,z),note='局部开跨为条件点；不允许凭此剔凿结构墙或梁')
        ret[room]=nh
    return ret
def branch(a,b,k=0,axis='x'):
    p=nodes[a]['xyz']; q=nodes[b]['xyz']; x,y,z=p
    # Keep wall drop separate from a table/desk's operating area; clash report checks original furniture.
    elbow=(q[0],y,z) if axis=='x' else (x,q[1],z)
    e(a,b,elbow,(q[0],q[1],z),note='可达端部；成品柜／帘盒／湿区电气分区确认后下线')
for s, points in power.items():
    root=panel(s); z=2682+22*(list(circs).index(s)%4)
    extra={'F01':'Bedroom_A','F02':'Hall'}
    rs=[a[0] for a in points]+([extra[s]] if s in extra else [])
    hh=room_hubs(s,root,rs,z)
    for j,(room,desc,x,y,h) in enumerate(points,1):
        b=n(f'{s}-PT-{j:02}',s,(x,y,h),'OUT',room,desc,'点位预留；末端规格和保护待选')
        branch(hh[room],b,j,'x' if j%2 else 'y')
    if s in extra:
        rm=extra[s]; x,y=switches['Bath_A' if s=='F01' else 'Bath_Public']
        b=n(s+'-SW',s,(x+70,y,1200),'SW',rm,'排风手动／延时控制开关（湿区外）')
        branch(hh[rm],b)
# NET home runs from cabinet: seven rooms + ceiling APs. CTL is a separate pathway; never assumed shared with power.
for s,pts,z,loc in [
 ('NET',[('Study','北桌双 data',-1850,6090,970),('Bedroom_B','书桌数据',3180,2880,980),('Bedroom_A','主卧数据',6000,9850,360),
 ('Bedroom_D','客房数据',2900,-3150,380),('Living','影音区数据',-1150,-1490,2130),('Living','投影数据',-3070,-1980,2460),
 ('Hall','玄关顶 AP',-2250,1960,2550),('Study','家庭厅顶 AP',-900,3990,2560),('C_Prep_Dining','客餐区顶 AP',-30,-1500,2530),
 ('Hall','入户门铃／对讲管线交界',-3340,2280,1510),('Living','投影可换信号管入口',-1195,-1515,2090),
 ('Hall','入户光纤物业接口占位',-3370,2400,2250)],2420,(-1110,2690,1500)),
 ('CTL',[(r,'调光／场景控制面板',*p,1200) for r,p in switches.items() if r not in ('Bath_A','Bath_Public','Balcony_A','Balcony_B')],2445,(-1260,2660,1640)),
 ('EQ',[('Bath_A','主卫局部等电位待核',1200,8680,410),('Bath_Public','客卫局部等电位待核',1450,2600,430)],2730,(-3150,1380,1490))]:
    rt=n(s+'-ROOT',s,loc,'BOUND' if s=='EQ' else ('J' if s=='CTL' else 'NETCAB'),'Hall','原保护接地端子实测' if s=='EQ' else ('弱电箱及配线架' if s=='NET' else '照明控制器独立接口'))
    hh=room_hubs(s,rt,[r for r,*_ in pts],z,low=s in ('NET','CTL'))
    for j,(r,desc,x,y,h) in enumerate(pts):
        pt=n(f'{s}-PT-{j:02}',s,(x,y,h),'OUT' if s=='NET' else ('SW' if s=='CTL' else 'J'),r,desc,'保护导体路径示意；原接地系统不可擅改' if s=='EQ' else '终端预留；屏蔽、弯曲／场景协议待选')
        if s=='NET': # distinguish AP/data home runs in schedule; physical corridor segments are a single bundle envelope.
            nodes[pt]['status']+='；独立星形线缆，不按分线盒串接'
        branch(hh[r],pt,j,'x' if j%2 else 'y')
# Use archived fixture coordinates; control group ≠ branch circuit.
lighting_file=HERE/'L06.csv'
opt=[dict(id=p['灯位编号'],room=p['原房间'],group=p['原回路'],x_mm=p['X_mm'],y_mm=p['Y_mm'],z_mm=p['原参考层高坐标Z_mm'],note='L06 光学原点，非电气功率',)
    for p in csv.DictReader(lighting_file.open(encoding='utf-8-sig'))]
assert len(opt)==67 and len({p['group'] for p in opt})==32
for s in sorted(set(light_rooms.values())):
    rs=[r for r,id in light_rooms.items() if id==s]
    root=panel(s); z=2673+20*(list(circs).index(s)%4)
    hh=room_hubs(s,root,rs,z)
    for room in rs:
        lights=[p for p in opt if p['room']==room]
        side='Bedroom_A' if room=='Bath_A' else ('Hall' if room=='Bath_Public' else room)
        x,y=switches[room]
        sw=n(f'{s}-SW-{room}',s,(x,y,1180),'SW',side,'进门照明开关；二地控制仅预留')
        branch(hh[room],sw)
        if room=='Living':
            lv=n('L01-LV-CT','L01',(-3020,-2885,2565),'J',room,'观影 LV 独立控制预留','既有观影组不计入 L06 的 67 个光点；不生成新出光体')
            branch(hh[room],lv)
        gps=collections.defaultdict(list)
        for p in lights:gps[p['group']].append(p)
        if not gps:
            u,v=hubs[room]; gps['reserve'].append(dict(id=room+'-R',room=room,group='reserve',x_mm=u,y_mm=v,z_mm=2650,note='无档案灯位，协调点'))
        for j,(group,els) in enumerate(sorted(gps.items())):
            u,v=hubs[room]
            d=n(f'{s}-LG-{group}-{room}',s,(u-80+j*36,v-100,z-18 if j%2==0 else z-40),'J',room,'调光组 '+group+' 驱动或可达接线点','分组控制预留；负载及驱动位置待灯具样本')
            branch(hh[room],d)
            for p in els:
                x,y,h=[float(p[k]) for k in ('x_mm','y_mm','z_mm')]
                pt=n(f'{s}-LT-{p["id"]}',s,(x,y,h),'LIGHT',room,p["id"]+' '+p.get('note',''),'光学参考点，非灯具外形；安装高度若因吊顶调整，重新算光')
                nodes[pt]['lighting_group']=group
                branch(d,pt,len(els),'x' if (x+y)%2 else 'y')
# Check and isolation accessories are explicitly separate from physical approvals.
special=[
 ('V-ISL','C_Prep_Dining',(3630,-510,850),'岛台湿方案冻结；干岛台，无给水、废水、地插'),
 ('V-GAS','Kitchen',(1800,2320,1850),'燃气表、阀、管线现况未核；本模型不改动、不出燃气施工图'),
 ('V-HEAT','Bedroom_A',(6200,6480,450),'朝阳采暖入户与方式待物业；原供暖保留，不编造回路和分集水器'),
 ('V-FIRE','Hall',(-2920,1950,2600),'共用消防与探测原状核对；不移动喷淋、报警或防火构件'),
 ('V-STR','Hall',(-1980,2750,2540),'门户上部与梁底实测；不授权钻梁、切楼板或在承重墙开槽'),
 ('V-WP','Bath_Public',(-520,2320,80),'整片防水及地漏节点：翻边、套管、门槛、闭水为单独现场检查'),
 ('V-ACCESS','Kitchen',(3600,1240,2350),'新风、阀门、止回、滤芯和驱动检修面按设备定型校核'),
 ('V-LEAK-A','Bath_A',(970,9600,55),'盆柜底漏水探测器，手动关阀可达；自动关阀需场地评估'),
 ('V-LEAK-B','Bath_Public',(1450,1810,55),'客卫盆柜底漏水探测器预留'),
 ('V-LEAK-K','Kitchen',(3520,2500,65),'净水／洗碗机柜漏水探测器预留'),
 ('V-LEAK-W','Balcony_B',(4650,2260,60),'洗衣机漏水探测器及可达关阀预留'),
 ('V-TR-A','Bedroom_A',(220,6210,2280),'卧室门关时拟隔声过流；先验证压差、声学、私密，不得切防火门'),
 ('V-TR-B','Bedroom_B',(580,3730,2250),'儿童房拟消声过流，门关闭工况另验'),
 ('V-TR-D','Bedroom_D',(-60,-3560,2250),'客房拟消声过流，门关闭工况另验'),
 ('V-TR-F','Study',(-1560,2784,2250),'家庭厅拟消声过流，门关闭工况另验'),
 ('V-SAF','Hall',(-2970,2450,1450),'核对可燃气体及一氧化碳报警，仅在适用设备和规则明确后布置'),
 ('V-L06','Bath_Public',(1530,1400,1510),'BM2-01：保留光轴；此前 72mm 参考发光面越墙 6mm。先试窄体并复核支架，不能按光学圆盘开孔'),
 ('V-ACD','Bedroom_D',(3220,-6100,2580),'D-03 顶灯与 AC04 冷媒和检修空间同查；禁止按投影直接判定碰撞'),
 ('V-OLD','Bath_A',(825,9475,100),'主卫旧淋浴候选区：只核实是否有实管；若有，按物业及专业要求合规封堵'),
 ('V-FDA','Bath_A',(480,8800,0),'主卫无淋浴；地漏是否保留按原系统与防水核对，模型未造新地漏'),
 ('V-FDW','Balcony_B',(4850,1590,0),'不要把地漏当洗衣机废水接口；阳台雨污属性必须现场核查')]
def validate():
    assert len(set(nodes))==len(nodes)
    for a in edges:
        assert all(math.dist(x,y)>0 for x,y in zip(a['pts'],a['pts'][1:]))
        if a['sys'] in ('SW','CD'):
            assert all(p[2]>=q[2] for p,q in zip(a['pts'],a['pts'][1:])),a
    assert not any(a['kind']=='BOUND' and a['sys']=='FA' and a['id'].startswith('KE') for a in nodes.values())
validate()
# Normalize the physical electrical routes: split coincident collinear runs, model one carrier per
# interval of the same circuit, and select a minimum-length connected route if unused loops occur.
# Do not merge different circuits or services. Preserve the point-to-point proposal separately.
logical_edges=[dict(x) for x in edges]
_normalize=set(circs)|{'NET','CTL','EQ'}
_raw=[x for x in edges if x['sys'] in _normalize]
edges[:]=[x for x in edges if x['sys'] not in _normalize]
next_id=600
for _sid in sorted(_normalize):
    _ns={tuple(val['xyz']):key for key,val in nodes.items() if val['sys']==_sid}
    assert len(_ns)==sum(val['sys']==_sid for val in nodes.values()),_sid
    _axis=collections.defaultdict(set)
    for _route in _raw:
        if _route['sys']!=_sid:continue
        for _x,_y in zip(_route['pts'],_route['pts'][1:]):
            _dims=[i for i in range(3) if _x[i]!=_y[i]]
            assert len(_dims)==1,(_sid,_x,_y)
            _l=_dims[0];_c=tuple(v for i,v in enumerate(_x) if i!=_l)
            _lo,_hi=sorted((_x[_l],_y[_l]))
            _axis[(_l,_c)].add((_lo,_hi))
    _u=[]
    for (_l,_c),_run in sorted(_axis.items()):
        _temp={v for p in _run for v in p}
        cc=iter(_c);_k=[None if z==_l else next(cc) for z in range(3)]
        def mk(t):
            a=_k.copy();a[_l]=t;return tuple(a)
        for _point in _ns:
            if tuple(v for i,v in enumerate(_point) if i!=_l)==_c and any(lo<_point[_l]<hi for lo,hi in _run): _temp.add(_point[_l])
        _ranges=sorted(_temp)
        for lo,hi in zip(_ranges,_ranges[1:]):
            if any(a<=lo and hi<=b for a,b in _run):_u.append((hi-lo,mk(lo),mk(hi)))
    _parents={}
    def find(v):
        _parents.setdefault(v,v)
        while _parents[v]!=v:v=_parents[v]
        return v
    _g=collections.defaultdict(list)
    for weight,p,q in sorted(_u):
        a,b=find(p),find(q)
        if a==b:continue
        _parents[a]=b;_g[p].append(q);_g[q].append(p)
    _source_pts=[xyz for xyz,key in _ns.items() if key.endswith('-DB') or key.endswith('-ROOT')]
    assert len(_source_pts)==1,(_sid,_source_pts)
    _visited=set(_source_pts);_stack=_source_pts[:]
    while _stack:
        _p=_stack.pop()
        for _q in sorted(_g[_p]):
            if _q in _visited:continue
            _visited.add(_q);_stack.append(_q)
            for v in [_p,_q]:
                if v not in _ns:
                    next_id+=1
                    name=f'{_sid}-B-{next_id}'
                    _ns[v]=n(name,_sid,v,'BEND',label='同回路走线转接点；放样时定管件和固定方式')
            e(_ns[_p],_ns[_q],size=(20 if _p[0:2]==_q[0:2] and _sid in circs else None),note='协调中心线路径；强弱电分别预留，线缆与线管选型和容量待设计；同回路重复段已合并')
            edges[-1]['id']=f'{_sid}-S{len(edges):04}'
    assert set(_ns)<=_visited,(_sid,set(_ns)-_visited)
validate()
