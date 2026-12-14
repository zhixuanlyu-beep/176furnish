import collections,csv,json,math,sys
from pathlib import Path
from hashlib import sha256
D=Path(sys.argv[1]);J=json.loads((D/'coordination.json').read_text());A=json.loads((D/'verification.json').read_text())
n=J['nodes']; ed=J['edges'];sy=J['systems'];cir=J['circuits'];S=J['segments']
room={'Hall':'玄关／过厅','Study':'家庭厅','Bedroom_A':'主卧','Bedroom_B':'儿童房','Bedroom_D':'客房','Bath_A':'主卫','Bath_Public':'客卫','Kitchen':'厨房','C_Prep_Dining':'餐区／西厨','Living':'客厅','Balcony_A':'休闲阳台','Balcony_B':'洗烘阳台'}
kind={'OUT':'插座或信息端','SW':'开关或场景面板','FIX':'设备／洁具接口','BOUND':'未知接驳','AIR':'风口','AC':'空调接口','FAN':'设备','NETCAB':'弱电箱','CLEAN':'清扫口','VALVE':'阀','TRAP':'水封接口','LIGHT':'光学点','J':'分支盒','BOARDPORT':'配电端子','BEND':'转向'}
def write(fn,headers,rows):
    with (D/fn).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(headers);w.writerows(rows)
write('01-逐点定位.csv',['点号','系统','房间','类别','用途','X_mm','Y_mm','Z_mm','状态','宿主参考','照明控制组'],[
    [p['id'],p['sys'],room.get(p['room'],p['room']),kind[p['kind']],p['name'],*p['xyz'],p['status'],p['host'],p.get('lighting_group','')]
    for p in n.values() if p['kind'] not in ('J','BEND')]+[[tag,'SITE',room[r],'核验标记',desc,*xyz,'不是安装设备','',''] for tag,r,xyz,desc in J['special']])
bylen=collections.Counter()
for s in S:bylen[s['sys']]+=s['length']
write('02-管段分段与中心线.csv',['分段ID','系统','路线ID','起X','起Y','起Z','终X','终Y','终Z','模型包络mm（不是公称直径）','设计状态','中心线mm','IFC_GUID'],
      ([s['id'],s['sys'],s['edge'],*s['a'],*s['b'],s['d'],s['status'],s['length'],s['ifc_guid']] for s in S))
write('03-配电回路表.csv',['回路','标签','用途','终端房间','末端点号','已知示例输入W 非实际安装值','中心线m（不含余量）','能力/设计取值状态','需确认的保护与验收'],[
 [s,name,('照明' if grp=='L' else '强电'), '；'.join(sorted({room.get(p['room'],p['room']) for p in n.values() if p['sys']==s and p['room'] and p['kind'] not in ('J','BEND','BOARDPORT')})),
  '；'.join(p['id'] for p in n.values() if p['sys']==s and p['kind'] in ('OUT','LIGHT','SW')),
  w if w is not None else '',round(bylen[s]/1000,2),'未定：现场相数／电流、设备铭牌、线路敷设与压降',
  '核 PE 连续性、绝缘、极性、故障保护和回路标记；湿区泄漏保护与接地由专业复核']
    for s,(name,w,grp) in cir.items()])
write('04-照明控制映射.csv',['房间','控制组（不是强电回路）','馈线','灯参考点ID','实体控制入口','实施说明'],[
    [room[r],g,ss,'；'.join(p['id'].split('-LT-')[-1] for p in n.values() if p['room']==r and p.get('lighting_group')==g),f'{ss}-SW-{r}',
     '门口实体开关位置参考；单组、双控与场景用实际驱动接线图深化。光学点不等于灯具外壳或数量。']
    for r,g,ss in sorted({(p['room'],p['lighting_group'],p['sys']) for p in n.values() if 'lighting_group' in p})]+[
       ['客厅','LV（独立预留，不在 L06 32 组）','L01','L01-LV-CT','L01-SW-Living','只留观影控制，不增加发光模型。']])
issues=[
 ('01','停工条件','物业＋给排水','两个坐便器坑距与原支管、污废水立管归属、楼板关系','分别量实管内底、接口 X/Y/Z、可动范围和检修边界。无结构确认不得下穿。','确认原支管与合法排水后重新建模；不成立则保留坑位并缩减移位。'),
 ('02','停工条件','结构／物业＋暖通','家庭厅、A门、主卫门、洗烘门上部门楣和吊顶净空','逐个记录梁底、结构材质、现有合法孔洞、实际吊顶底和净高。','无可用路径就调整走廊及局部吊顶，或用分散新风替代；不打梁。'),
 ('03','停工条件','电气','入户配电箱及接地','拍箱内回路标识、总保护与进线证据；查相数、接地型式、现有供电额度。','选型前复算同时使用、压降、载流量、短路、故障保护及漏电选择性。'),
 ('04','停工条件','物业＋暖通','外机位、进排风口、原油烟及两卫竖井','独立识别竖井用途、逆止条件、油烟补风和近邻污染源。','未许可不打外墙、不改共用竖井、不将自然通风模拟当设计风量。'),
 ('05','停工条件','给排水＋防水','洗烘阳台是否有合法生活污废水支管','区分雨水和污废水，确认保温、防冻、净水、防溢流和可维护关断。','没有合法排污点，停止基站上下水选型；改手动水箱或评估其他合法位置。'),
 ('06','设备落位','柜体＋给排水','厨房主槽柜、洗碗机、净水器的维修面','同一侧取滤芯、拆存水弯、关阀及拖出机身；拿厂家寸图复核。','先做柜内样板；水与电错层，避免接口压住柜腿或抽屉。'),
 ('07','设备落位','电气＋柜体','微波、蒸烤、冰箱及咖啡区','复核隔邻检修、插头弯曲半径、插座高度、开门取托盘及散热。','两台大功率烹饪设备的两个参考负荷不当作实际选型；冷态托盘演练。'),
 ('08','设备落位','暖通＋灯光','D-03 与 AC04、主卫生间及客卫排风风口','锁定设备维修包络、管道保温、冷凝水重力坡向和真实灯体。','低吊顶时重新做配光、检查进深、净高和客房主要眩光视角。'),
 ('09','设备落位','给排水＋防水','主卫旧淋浴候选与客卫干湿地漏','确认有无旧管、存水弯、地漏、面层与防水节点；无实证不假设现状。','完成必要规定试验和联验后才能隐蔽；施工方案另出。'),
 ('10','设备落位','电气＋洁具','主客卫插座、智能马桶、电源等电位','测淋浴真实位置、端子箱、完成面和已存在保护线；采用具资质人员现场核。','湿区不按图直接插座定位；核插座防护和漏电保护。'),
 ('11','调试条件','暖通','夜间关门实际送风、回风、噪声和压差','实测三人关门和访客工况；核卧室过流消声和气流路径，先完成排风轴的风量平衡。','型号、风压和净高不足时重排，不用标称 m³/h 或自然风模拟代替。'),
 ('12','保留待核','物业＋相关专业','燃气、整栋供暖、公用消防','取得物业图和书面条件；现场标记现状，保留既有设施。','不迁改燃气、暖气、公共消防；电灶仅是独立回路的条件预留。'),
 ('13','方案保留','业主＋厨柜','岛台原槽位与干岛台定位','复测管线出点及如何保证结构、防水、污水坡度、检修时再讨论湿岛台。','本版干岛台，不新增穿梁、凿板、地插、供排水接驳。'),
 ('14','设备落位','照明＋柜体','BM2-01 镜灯窄位','这处旧参考光学面越墙 6 mm；实测墙内饰面、镜柜边、支架和门扇。','试薄样件；S14 光具落定后复算，不用光学圆盘外包做实体套料。'),
 ('15','验收预留','各专业','复核门窗、柜子和家具动作','房门全开、检修盖开启、设备前移、风口拆洗、停电手动灯控均现场演练。','预留穿线管、盖板与临时保护；更新回路图、阀号与竣工资料后再移交。')]
write('05-现场核验及停工条件.csv',['排序','阶段','负责专业','事项','首次核验','处理原则'],issues)
write('09-系统长度与边界.csv',['系统','系统名称','段数','绘图中心线长度m（不含施工余量）','IFC 系统 GUID','边界'],[
    [s,v['name'],sum(a['sys']==s for a in S),round(bylen[s]/1000,2),v['ifc_guid'],'协调模型，非采购量、施工长度或系统已打通声明'] for s,v in sy.items()])
write('10-房间覆盖清单.csv',['区域','服务系统','点号（不含转角）','下一步'],[
    [p, '、'.join(sorted({v['sys'] for v in n.values() if v['room']==r})), '；'.join(v['id'] for v in n.values() if v['room']==r and v['kind'] not in ('J','BEND','BOARDPORT')),
       '用点位表复核完成面、家具、门扇及厂家尺寸'] for r,p in room.items()])
# A deliberately compact triage grouped by original architectural evidence, not every raw segment warning.
hits=list(csv.DictReader((D/'07-建筑交叉筛查.csv').open(encoding='utf-8-sig')))
groups=collections.defaultdict(list)
for v in hits:groups[(v['host'],v['category'])].append(v)
write('11-建筑交叉按宿主汇总.csv',['宿主','分类','提醒数（非实体碰撞数）','不同路线数','系统','标高范围_mm','处理方式'],[
    [host,g,len(vals),len({v['route'] for v in vals}),'、'.join(sorted({v['system'] for v in vals})),
     f'{min(float(v["z_mm"]) for v in vals):.1f}–{max(float(v["z_mm"]) for v in vals):.1f}',vals[0]['action']]
    for (host,g),vals in sorted(groups.items(),key=lambda a:(a[0][1] not in ('壁体','门楣／窗台','地面／楼板占位'),-len(a[1]),a[0]))])
targets=[('客厅三人对照',90,125),('主卧／双客单支路对照',60,100),('儿童房单支路对照',30,100),('全屋五人关门对照',150,160)]
def vel(q,d):return q/3600/(math.pi*(d/1000)**2/4)
write('12-仅作容量对照.csv',['工况','风量m³/h（不是实测）','比较内径mm','圆管平均速度m/s（不是末端速度）','不含参数'],
  [[k,q,d,round(vel(q,d),3),'静压、阻力、过滤器终阻、消声与低温除霜；图上矩形包络不是选定管径'] for k,q,d in targets])
c=len(cir);nl=sum(p['kind']=='LIGHT' for p in n.values());ng=len({p['lighting_group'] for p in n.values() if 'lighting_group' in p})
pwr=[r for r in n.values() if r['kind']=='OUT' and r['sys'] in cir]
bounds=sum(r['kind']=='BOUND' for r in n.values())
text=f"""# 176furnish 全屋机电协调 · MEP-C02

**结论：这是比 R10.5 Bonsai 建筑/家具版更完整的一套机电协调方案，不是施工图、选型单或合规验收。** 12 个功能区全部复核。原始户型图、墙体、洞口和家具定位不改；原 IFC 的 {A['original_instances_verified']:,} 条 DATA 实例逐条相同。没有发布到 GitHub、下单或授权开洞。

## 先看这三个文件

1. **176furnish-MEP-深化图册.pdf**：9 页，独立给水、排水、强电、照明、弱电、暖通、四处湿区及综合剖面。项目坐标 X 东、Y 北、Z 向上，毫米。Z=0 是概念完成面，不是测量标高。
2. **176furnish-R105-C01-MEP-C02.ifc**：Bonsai 的“打开 IFC 项目”，选择文件后按系统代码选择/隔离。实体、回路和端口不是图片线条。带盘的 IF C端口表示设计节点，不代表物理接通。可直接打开同名 .blend 浏览，默认隐藏贴顶线管和吊顶以减少遮挡；正式查询与编辑请开 IFC，不要把预览可见性当遗漏。
3. **05-现场核验及停工条件.csv**：按先后顺序列出谁测、测什么、不能施工时怎么退回。交换数据含 P01 等系统编号、位置表、逐段长度与标高、强电路由、调光组、坡向和原始导管交叉记录。

## 已补进模型

- **给排水**：主/客卫洁具、厨房主槽/洗碗机/净水、洗烘、基站备用、冷热水分区关断、清扫口/水封及合法排水候选。各污废水支管保留独立接驳，不与冷凝水或雨水混接。统一给水干线是备选；现有合法局部接点满足时，走既有服务带优先。热水热源、回水性能与入户压力未确定；不以图示管径代替压损和热水等待计算。
- **配电与控制**：{c} 条拟分配回路（普通插座、独立设备、五条照明馈线及排风），{len(pwr)} 个强电末端位置；P07/P08 分开。示例蒸烤 3,100 W 与微波 1,270 W 合计 4,370 W，仅代表参考设备同时输入，不是本住宅设计总负荷，不能据此选空开。插座、保护线、线径、漏电和分断能力均待实测专业确定。L06 有 {nl} 个光学点和 {ng} 个控制组，仍不是采购灯数；独立观影 LV 另保留控制接口。
- **弱电**：独立网络箱、光纤入户、桌面/影音/投影、顶 AP、门铃对讲、调光控制和等电位预留。数据逻辑为星形布线，不在中途分线盒串接；强、弱电走不同路径。双控、场景协议及实际线路图需按设备深化。
- **暖通**：一个独立换气机包络、送回/排风、厨房油烟和两卫排气、五个冷媒双管与冷凝水支路。没有把新风、厨房油烟、卫浴排气合并。冷凝水不得假定可直排雨水或滴落立面。按原项目工况，三人对照 90、五人夜间对照 150 m³/h。160 mm 圆管做 150 m³/h 比较约 2.07 m/s，只是截面速度比较，不含风机压力、阻力、噪声、保温或低温除霜。
- **明确不动**：燃气、公用消防、原楼栋采暖、结构和外墙。未知设备只放核验标记，未编造燃气、采暖或消防布管。

## 我建议的关键取舍

- **岛台暂按干岛台。** 保留原槽位在老布局里的几何占位，但不把水槽、污水或地插当作已落定。咖啡机采用手动水箱；烤箱按原方案手动加水。要保留湿岛台，先量合法排污管底标高、路径长度、地面构造、门槛和检修条件，再做坡度复算，不能凭基站泵排推导。
- **两卫先找真实排污点。** WC 坑距及客卫地漏的低标高是假定，不把它解释为“已有可用夹层”。客卫是唯一的淋浴位；不为非必需迁改让它与另一卫生间同时停用。
- **先测门楣，再定新风。** 前版楼板、梁、吊顶不是详图。家庭厅、主卧、主卫、客房及洗烘阳台的几处门户上方如果没有合法足够的服务带，不能按图走穿；先看可用既有通道或改变走廊/分散式方案，绝不凭模型改梁。配电箱容量/接地和竖井性质同等优先。

## 校核结果及其边界

- IFC4 EXPRESS：{A['express_errors']} 条错误。已重新载入 {A['product_geometries']:,} 个有几何产品；{A['port_connection_count']:,} 对端口的坐标闭合至浮点精度；模型重力段无逆坡或水平零坡。共 {bounds} 个待核接口标记；端口闭合 != 接到现场。
- **不是零碰撞**：建筑/家具包络筛查 {A['architecture_screen_rows']} 段次，机电段近距/重叠提示 {A['mep_screen_rows']:,} 对（其中负净距筛查 {A['intersystem_negative_screen_rows']:,} 对、跨专业 {A['intersystem_cross_discipline_negative_screen_rows']:,} 对）。计数包含同一走廊反复经过、终端贴合、条件排水及保守形状近似；它们不是相同数量的施工冲突，也不能作为净距通过。07 与 08 是可定位的原始筛查；11 按宿主归并。主要剩余问题是门户上部和供电/新风的共同走廊。
- 动作验收需复测：补图不能替代衣柜、门扇和电器实际开合；布线也不能证明用电/结构安全。排水方向、阀门可达、断水/通水、湿区防水、电气测试、排风与新风调试，要由适格人员按对应标准做现场验收。

## 适用规范入口（由项目专业方判定既有改造适用范围）

- [住建部 GB 55020-2021 建筑给水排水与节水通用规范](https://www.mohurd.gov.cn/gongkai/zc/wjk/art/2021/art_17339_762458.html)
- [住建部 GB 55024-2022 建筑电气与智能化通用规范](https://www.mohurd.gov.cn/gongkai/zc/wjk/art/2024/art_17339_765632.html)
- [住建部 GB 55016-2021 建筑环境通用规范](https://www.mohurd.gov.cn/gongkai/zc/wjk/art/2021/art_17339_762459.html)
- [住建部 GB 55038-2025 住宅项目规范](https://www.mohurd.gov.cn/xinwen/gzdt/art/2025/art_33f90d1d6a9a403fa4ecae459b5bf186.html)
- [住建部 GB 55036-2022 消防设施通用规范](https://www.mohurd.gov.cn/gongkai/zc/wjk/art/2024/art_17339_767704.html)

## 数据来源与复跑

- 建筑基线：R10.5 `b488a214c7655681e50efed061445afb90de3705`，Revit 协调包 `80eb279d219868b8c735a52b4d278f24b1179052` 的 C01 Bonsai 版。基线 IFC SHA256 `{J['baseline_sha256']}`。来源仅是概念几何，不含真实施工资料。
- `source/` 下为原几何基线、L06 表及生成/验证脚本。使用 Python 3.12、IfcOpenShell 0.9.0.post1、Shapely 2.x、NumPy、Matplotlib、fontTools 及 pytest。Bonsai 链接验证用官方 Blender 4.5.17 LTS/Bonsai 0.9.0-post1。
- 在 `source` 执行 `python build.py baseline.ifc /tmp/mep-replay`，然后执行 `python audit.py baseline.ifc /tmp/mep-replay`、`python docs.py /tmp/mep-replay`。若安装 Noto Sans CJK SC，可运行 `python drawings.py /tmp/mep-replay`。新输出不覆盖现有模型。
"""
(D/'00-先读这个.md').write_text(text.replace('IF C端口','IFC 端口').replace('；S14 光具','；灯具'))
