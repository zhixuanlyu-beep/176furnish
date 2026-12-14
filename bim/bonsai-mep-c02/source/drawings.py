import json,csv,sys,collections,math
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle, Polygon
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib import font_manager
from fontTools.ttLib import TTCollection
O=Path(sys.argv[1]);L=json.loads(Path('layout.json').read_text()); D=json.loads((O/'coordination.json').read_text())
fontpath=Path('.font-sc.otf')
if not fontpath.exists():
    coll=TTCollection('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
    ff=next(f for f in coll.fonts if ' SC' in (f['name'].getDebugName(1) or ''))
    ff.save(fontpath)
font_manager.fontManager.addfont(str(fontpath));mpl.rcParams.update({'font.family':font_manager.FontProperties(fname=str(fontpath)).get_name(),'axes.unicode_minus':False,'pdf.fonttype':42})
N=D['nodes']; S=D['systems']; E=D['edges']
base='#153147'; soft='#587184'; green='#007b6e'; warn='#ad422c'
room_cn={'Hall':'玄关／过厅','Study':'家庭厅','Bedroom_A':'主卧','Bedroom_B':'儿童房','Bedroom_D':'客房','Bath_A':'主卫','Bath_Public':'客卫','Kitchen':'厨房','C_Prep_Dining':'餐区／西厨','Living':'客厅','Balcony_A':'休闲阳台','Balcony_B':'洗烘阳台'}
panel={'Hall':(-3150,1440)}
cols={'SW':'#83502a','CW':'#006daa','HW':'#e03752','CD':'#6255b8'}
water={'CW','HW'}; waste={'SW','PW','CD'}; hvac={'FA','EA','KE','EXA','EXB','REF','CD'}; low={'NET','CTL','EQ'}
lights={x for x,y in D['circuits'].items() if y[2]=='L'}; power=set(D['circuits'])-lights
allfield=dict((key,(xyz,msg)) for key,_,xyz,msg in D['special'])
def frame(code,title,sub):
    f=plt.figure(figsize=(16.54,11.69),facecolor='#f8fbfb')
    f.text(.035,.95,'176furnish  /  R10.5 C01  /  MEP-C02',color=green,fontsize=12)
    f.text(.035,.912,title,color=base,fontsize=25)
    f.text(.036,.881,sub,color=soft,fontsize=10)
    f.text(.93,.935,code,ha='right',color=base,fontsize=19)
    f.text(.035,.035,'北京·朝阳  |  X 东 / Y 北 / Z 向上  |  毫米；Z=0 为模型完成面  |  协调用，非施工图',color=soft,fontsize=9)
    f.text(.965,.035,'2026-12-14   /   C02',ha='right',color=soft,fontsize=9)
    return f
def floor(ax,lim):
    ax.set_aspect('equal'); ax.set_facecolor('#fff')
    for name,rr in L['rooms'].items():
        for x,y,w,h in rr: ax.add_patch(Rectangle((x,y),w,h,fc='#f0f3f3',ec='none',zorder=0))
    for _,(x,y,w,h) in L['walls'].items():
        ax.add_patch(Rectangle((x,y),w,h,fc='#a4b4bc',ec='none',zorder=1))
    for k,v in L['openings'].items():
        x,y,w,h=v['box']
        if v['kind'] in ('bay_south','bay_east','window'):
            ax.add_patch(Rectangle((x,y),w,h,fc='#d8eaf0',ec='#87adbc',lw=.55,zorder=1))
        if 'door' in v['kind']:
            ax.add_patch(Rectangle((x,y),w,h,fill=False,ec='#8d9aa0',ls=':',lw=.55,zorder=1))
    for k,g in L['furniture'].items():
        if g['room']=='Dining_6': continue
        x,y,w,h=g['box'];x=3356 if k=='child_chair' else x
        ax.add_patch(Rectangle((x,y),w,h,fc='#e4e7e7',ec='#bac5c5',lw=.55,zorder=1.3))
    for r,rr in L['rooms'].items():
        x,y,w,h=rr[0]; p=(x+w*.12,y+h*.88)
        if lim[0]<p[0]<lim[1] and lim[2]<p[1]<lim[3]:
            ax.text(*p,room_cn[r],c='#526b70',fontsize=8.0,zorder=2,alpha=.88)
    ax.set_xlim(lim[:2]);ax.set_ylim(lim[2:]);ax.tick_params(labelsize=8,labelcolor=soft,length=2)
    for spine in ax.spines.values():spine.set_color('#c6d2d5')
    ax.grid(c='#eaf0f1',lw=.45,zorder=0)
def draw(ax,ss,lim,labels=False,marks=None,quiet=False):
    floor(ax,lim)
    for k in sorted(ss):
        rr=[x for x in E if x['sys']==k]
        if not rr:continue
        col=S[k]['color']
        for style, alpha, select in [('solid',1,lambda x:'条件' not in x['status'] and '备选' not in x['status']),('dashed',.82,lambda x:'条件' in x['status'] or '备选' in x['status'])]:
            ar=[[p[:2] for p in x['pts']] for x in rr if select(x)]
            if ar: ax.add_collection(LineCollection(ar,colors=col,linewidths=(1.20 if k not in power|lights|low else .63),linestyles=style,alpha=alpha*(.7 if quiet else 1),zorder=3))
    glyph={'OUT':'s','SW':'D','LIGHT':'o','AIR':'v','FIX':'o','BOUND':'X','VALVE':'v','CLEAN':'s','TRAP':'P','FAN':'h','AC':'h','NETCAB':'H'}
    raw=[p for p in N.values() if p['sys'] in ss and p['kind'] in glyph and (p['room'] in room_cn or p['kind']=='BOUND')]
    xs=collections.defaultdict(list)
    for p in raw:
        x,y,z=p['xyz']; k=p['sys'];
        if not(lim[0] < x < lim[1] and lim[2]<y<lim[3]):continue
        idx=p['id']
        ax.scatter(x,y,s=14 if p['kind'] not in ('BOUND','LIGHT') else (30 if p['kind']=='BOUND' else 10),c=S[k]['color'],marker=glyph[p['kind']],edgecolors='white',linewidths=.25,zorder=4)
        if not labels:continue
        if k in power and p['kind']=='OUT':txt=idx.replace('-PT-','·')
        elif k in lights and p['kind']=='LIGHT':txt=idx.split('-LT-')[-1]
        elif p['kind'] in ('FIX','BOUND','FAN','AIR','AC','NETCAB','VALVE','CLEAN') and p['kind']!='LIGHT':txt=idx
        else: continue
        if len(txt)>18:continue
        if any(math.dist((x,y),other)<130 for other in xs[k]):continue
        xs[k].append((x,y))
        ax.annotate(txt,(x,y),xytext=(3,3 if len(xs[k])%2 else -7),textcoords='offset points',fontsize=5.7,color=base,
            bbox=dict(fc='white',alpha=.68,pad=.14,ec='none'),zorder=5,clip_on=True)
    for i,k in enumerate(marks or []):
        (x,y,z),txt=allfield[k]
        ax.scatter(x,y,s=48,c=warn,marker='*',edgecolor='white',lw=.6,zorder=7)
        ax.annotate(k,(x,y),xytext=(5,6),textcoords='offset points',c=warn,fontsize=6.3,zorder=7)
    ax.text(.015,.977,'↑ 北',transform=ax.transAxes,color=base,fontsize=9,va='top',ha='left',
      bbox=dict(fc='white',ec='none',alpha=.85,pad=1.2))
    l,r=lim[:2]; yy=lim[2]+(lim[3]-lim[2])*.038; x=l+(r-l)*.05
    d=1000 if (r-l)>5500 else 500
    ax.plot((x,x+d),(yy,yy),color=base,lw=1.5,zorder=6)
    ax.text(x+d/2,yy+.012*(lim[3]-lim[2]),str(d)+' mm',ha='center',c=base,fontsize=6.5,zorder=6,
            bbox=dict(fc='white',ec='none',alpha=.85,pad=.5))
def aside(f, ss, facts, extra=None):
    ax=f.add_axes([.739,.13,.223,.697]);ax.axis('off')
    ax.add_patch(Rectangle((0,0),1,1,fc='#edf3f4',ec='none'))
    ax.text(.06,.956,'读图说明',fontsize=13,c=base,va='top')
    y=.895
    for v in facts:
        for j,line in enumerate(v.split('\n')):
            ax.text(.063,y,line,fontsize=10 if j==0 else 8.7,c=base if j==0 else soft,va='top')
            y-=.043 if j==0 else .032
        y-=.023
    if extra:
        ax.text(.063,y,extra,fontsize=8.5,c=warn,va='top',linespacing=1.5);y-=.10
    if ss:
        ax.text(.063,y,'系统线色，虚线＝条件或备选路线',fontsize=9,c=base,va='top');y-=.049
        for code,label in ss:
            color=S[code]['color'];ax.plot([.06,.18],[y,y],c=color,lw=2)
            ax.text(.22,y,label,fontsize=8.4,c=soft,va='center');y-=.039
    ax.set_xlim(0,1);ax.set_ylim(0,1)
lim=(-4600,7200,-7270,10580)
def plot_page(pdf,code,title,sub,ss,legend,facts,marks=None,labels=False,save=False,extra=None,lim0=lim):
    f=frame(code,title,sub);ax=f.add_axes([.045,.086,.67,.765])
    draw(ax,ss,lim0,labels,marks)
    aside(f,legend,facts,extra)
    pdf.savefig(f)
    if save:f.savefig(O/'176furnish-MEP-总览.png',dpi=120)
    plt.close(f)
with PdfPages(O/'176furnish-MEP-深化图册.pdf') as pdf:
    plot_page(pdf,'M-00','全屋机电深化总览','R10.5 四人 C01 保留原房间、洞口和家具定位；高密度区域请查各专业分图。',water|waste|hvac|low,
        [('CW','冷水'),('HW','热水'),('SW','生活污废水'),('FA','独立新风送风'),('EA','独立新风回／排风'),('NET','网络数据')],
        ['从哪张开始｜M-01 至 M-07\n水、强电、照明、弱电、暖通分别出图。','图形不是已建成状态\n× 是接驳候选，星形是现场核验事项。','干岛台为基础方案\n保留原槽位的几何占位，不接水电到地面。','先锁定四类边界\n污废水支管、入户箱、门楣梁底、外墙风口。'],
        ['V-ISL','V-STR','V-FIRE','V-GAS','V-HEAT'],save=True)
    plot_page(pdf,'M-01','给水分配｜冷水、热水、阀门','虚线示意统一配水备选：现有合法就近支管够用时，不为走新干线改动既有墙体。',water,
        [('CW','冷水与独立关断'),('HW','热水与分区关断')],
        ['主卫｜马桶仅冷水，盆冷热\n原淋浴口先查证，不画成已发现的实管。','客卫｜淋浴＋洗手盆＋马桶\n厕用及淋浴关断独立核验，阀门必须可达。','厨房｜主槽、洗碗机、净水\n阀门、电源和存水弯错层，右柜留检修。','洗烘阳台｜洗衣、基站备选\n接点、防冻和止回未验证。'],
        ['V-OLD','V-LEAK-A','V-LEAK-W'],labels=True)
    plot_page(pdf,'M-02','排水分配｜标高、坡向、清扫','图中 Z 是中心线候选值。支管未实测，负 Z 不等于存在可用敷管空间。',waste,
        [('SW','生活污废水（虚线条件段）'),('CD','空调冷凝（不接雨水）'),('PW','基站泵排备用')],
        ['坐便器｜主客卫分列\n机体中心不是坑距，不从图纸移坑。','客卫地漏与防水\n确认原板面、排水层和地漏水封后再定。','洗烘阳台｜雨污分流是前提\n洗衣机不接阳台雨水口。','基站｜预留独立受水界面\n不以基站扬程证明岛台可排水。'],
        ['V-ISL','V-WP','V-FDA','V-FDW'],labels=True)
    plot_page(pdf,'E-01','强电｜配电箱、插座及独立设备馈线','端点编号与配电、点位 CSV 对读。双线或重叠投影不等于安装通道已协调。',power,
        [('P01','普通及设备供电中心线')],
        ['蒸烤与微波分别配电\n3,100 W 与 1,270 W 是两个参考样例铭牌；\n不是实购型号或全屋负荷。','洗、烘及五个空调分别标路\n空调电源端按厂家确认室内机或室外机。','湿区和接地\n电工按实际分区、保护和等电位复核；\n不确定面板、线径、空开或漏保整定。','现场箱体先核\n入户容量、分断能力、压降和可检修前距。'],labels=True,
        extra='图中编号为协调路号，不是对现有配电箱的编号。')
    plot_page(pdf,'E-02','照明｜L06 光学点与五条照明馈线','复用既有 L06 光学位置，不改光轴或将光点当成灯具套数。',lights,
        [('L01','照明馈线和端点')],
        ['67 个参考点、32 个光学分组\n控制组不等同于强电馈线；不按组订灯。','开关与调光\n门口手动、场景接口和可达驱动独立核。\n客厅观影、夜灯与灯带显示分列。','主卫与客卫\n门外控制为先；防护等级按实际湿区与\n安装高度确认。','吊顶影响照明\n变更灯体高度、饰面及 IES/LDT 后须重算。'],
        ['V-L06','V-ACD'],labels=True)
    plot_page(pdf,'E-03','弱电与接地接口｜数据、场景、等电位','数据用弱电箱星形布线；图上共有走廊仅是束线包络，分线盒不作串联。',low,
        [('NET','数据／光纤／投影信号'),('CTL','调光与场景控制'),('EQ','保护接地接口，仅路由预留')],
        ['弱电箱｜有电源、散热和维护面\n入户光纤点位依现场；预留穿引绳。','桌面、顶 AP、幕布和投影\n数据与可换信号线双端检修，带宽另选。','灯控不依赖网络\n网络故障时手动照明可用，控制协议待选。','PE ＋ 等电位\n由电气专业确认原接地型式；禁接水管。'],
        labels=True)
    plot_page(pdf,'H-01','暖通｜独立新风、厨卫排气、空调','新风、油烟、两个卫生间排风、五个冷媒／冷凝支路分开建模。',hvac,
        [('FA','新风送风'),('EA','干区回／排风'),('KE','油烟独立排气'),('REF','冷媒双管保温包络')],
        ['先核关门夜间工况\n白天三人 90、夜间访客 150 m³/h 为\n项目比较风量，不代表已装设备。','排气不能混接\n厨烟、卫生间与新风回风不共管。','层高和管径先现场锁定\n门楣、梁、窗帘盒、净高、滤芯和软接\n均可能改线；不开结构孔。','外挂设备接口\n朝阳冬季防冻、室内外机落位需厂家。'],
        ['V-TR-A','V-TR-B','V-TR-D','V-ACCESS'],labels=True)
    f=frame('M-07','湿区四处放大｜管线、台柜与地漏','放大图侧重位置关系；管件、阀体、接口高度以坐标表和复测为准。')
    for i,(t,ab) in enumerate([('主卫',(-740,1500,8260,10100)),('客卫',(-1040,1830,1150,2870)),('厨房 D/W 与主槽',(1680,4070,1850,2870)),('洗烘阳台',(4010,5240,-60,2840))]):
        ax=f.add_axes([.055+(i%2)*.468,.485-(i//2)*.376,.419,.337])
        draw(ax,water|waste,ab,True);ax.set_title(t,fontsize=11,c=base,loc='left')
    pdf.savefig(f);plt.close(f)
    f=frame('M-08','综合剖面预留｜只用于现场协商','下图为包络层序示意，不是节点大样，也不把候选标高当作实际梁底。')
    ax=f.add_axes([.065,.36,.89,.44]);ax.set_xlim(0,13);ax.set_ylim(2100,2870);ax.set_yticks([2200,2350,2450,2550,2650,2750,2800]);ax.set_xticks([])
    ax.grid(axis='y',c='#d5e0e2',lw=.6);ax.set_ylabel('Z / mm',c=base)
    for i,(x,y,w,h,c,lab) in enumerate([(1,2682,2.15,70,'#00559a','普通强电顶侧分层'),(3.77,2510,1.4,185,'#728e35','干区排风包络'),
            (5.65,2457,1.55,185,'#13885e','新风包络'),(7.75,2390,1.6,70,'#ac2a93','弱电独立侧带'),(10.14,2288,1.5,118,'#006daa','冷／热水条件线')]):
        ax.add_patch(Rectangle((x,y),w,h,fc=c,ec='none',alpha=.74));ax.text(x+w/2,y+h/2,lab,ha='center',va='center',color='white',fontsize=8.0)
    ax.axhline(2800,c=base,ls='--',lw=1);ax.text(.1,2813,'2800：原模型层高参数，不是梁底实测值',fontsize=9,c=base)
    ax.axhline(2350,c=warn,ls=':',lw=1);ax.text(.13,2310,'下部标高只作清空比对，不设定可施工净高。图上的左右分隔不代表现场已有空间。',fontsize=8.4,c=warn)
    subtitles=[('01 门楣优先','家庭厅、主卧、主卫、阳台 B 的门户上方不得画成可钻孔节点。\n没有既有合规通道时，调整吊顶路径或比较分散式新风。'),
      ('02 潮湿和噪声','主风道保温、防结露、检修；真实噪声和阻力计算须有设备曲线。\n卧室门关闭工况另核有效过流与串音，不能把门缝假设当验收。'),
      ('03 配电与水管','配电箱和弱电柜不能作为水阀检修区；给水不得压住电位或设备。\n清单间距仅用于优先筛问题；执行以专业复核及施工标准为准。')]
    for i,(a,b) in enumerate(subtitles):
        x=.055+.31*i;f.text(x,.277,a,fontsize=14,c=base);f.text(x,.196,b,fontsize=8.4,c=soft,linespacing=1.6)
    pdf.savefig(f);plt.close(f)
