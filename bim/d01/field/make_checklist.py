"""Emit a room-specific field checklist; empty measurements must never imply acceptance."""
import csv,json,sys
from pathlib import Path
here=Path(__file__).resolve().parent
bim=here.parents[1]
r=bim/'bonsai-mep-c02'
with (r/'10-房间覆盖清单.csv').open(encoding='utf-8-sig',newline='') as f:
    coverage={x['区域']:x for x in csv.DictReader(f)}
nodes=json.loads((r/'coordination.json').read_text())['nodes']
specs=[
('01','玄关／过厅','入户门与开关/弱电盒是否共占携篮路线；配电箱是否可检修','NET-PT-09；CTL-PT-00；L01-SW-Hall','实门套、把手、盒盖出完成面、箱盖开合范围；核原供电和接地','若与实际通行相交，先定盒体/门套，不准按预留线直接施工'),
('02','家庭厅','门楣送回风路线与浅柜取物','FA-T-F；EA-T-F；L04-SW-Study','测结构梁底和拟吊顶底；柜门、阅读椅与边几做纸板放样','服务带未获确认不得穿梁；浅柜操作空间不以闭柜静态角代替'),
('03','主卧','归柜路线后段、夜灯与衣柜可达','L03-LT-AN-01；L03-SW-Bedroom_A','记录实际低位灯/竖管、开门把手和柜门突出量；逐步开门并复核约 52–56° 模型相交区；量有载篮宽高','先判明光学点是否对应实体；不可据方案默认竖管藏进墙体'),
('04','儿童房','桌椅收起/拉出与窗侧照护动线','P03-PT-01；NET-PT-01；L04-LT-BT-01','量椅脚与桌腿、拉椅行程、床框外凸、线缆防绊与到窗路线','C01 只改收起椅位；真实桌腿与脚轮不符时重做动作复核'),
('05','客房','入口走行、床框与床头固定点','P02-PT-04；P02-PT-05；CTL-PT-07','测成品床框四侧外凸及插座盖；用实体开门状态复核客房西侧深处','入口段通过不等于床旁深处；未实测不得移强电点或以 938 mm 下单'),
('06','主卫','WC 排污与盆柜同侧检修','SW-A-OUT；SW-A-SOIL；CW-A-V；EXA-SHAFT','查现坑距、排污接口底标高、阀件/存水弯检修空间及排风归属','不得凭概念标高下穿楼板；无合法接点时保留现状'),
('07','客卫','唯一淋浴、排水和镜前灯','SW-B-FD；SW-B-SH；EXB-SHAFT；L05-LT-BM2-01','量地漏坡向、移门开净和更衣空间；实样测镜灯厚度及眩光','未明确排污与防水前不动湿区；避免令唯一室内淋浴同时停用'),
('08','厨房','油烟、主槽柜和电器检修','CW-K-V；SW-K-OUT；KE-SHAFT；P17-PT-01','找原烟道/接点；量排水高度、关阀与拆抽屉余量、产品通风口','油烟不得并到卫浴或新风；负荷和设备间距依拟选型号核对'),
('09','餐区／西厨','四/六座拉椅、热托盘与干岛台','P01-PT-06；P21-PT-01；P06-PT-01；P07-PT-01；P08-PT-01；L02-LT-CC-01','纸板放样北排拉椅、设备开门、热托盘落台与侧行；核电源及散热','保持干岛台；P01-PT-06 的下引预留暂停，不将餐边 P21 当成已替代；所有就座/拉椅组合不作通过'),
('10','客厅','幕布下放、单椅就坐与入客房','P01-PT-01；NET-PT-04；NET-PT-10；P01-PT-02；L01-LT-LR-01','核幕布端点、实际投影轴线和单椅/坐人占用；关灯检查干扰光','影音盒体有叠位，先查设备端口、分区隔离和完成面；不可把家具包络等同视野'),
('11','休闲阳台','门槛、真实开窗和冷凝水边界','L05-SW-Balcony_A；L05-LT-LA-01','量南窗净开面积、门扇角度与室内外高差；查防水/排水性质','自然通风工况不代表实测；不让冷凝水直接滴落外立面'),
('12','洗烘阳台','固定取篮、冷水、合法排放及外窗','CW-W-IN；CW-W-WM；SW-W-OUT；FA-EXT；EA-EXT','记录有载篮/机器开门包络，冷水突出，防水和雨污归属，以及北窗净开面积','先核取篮点与竖管；未确认合法受水点前不接基站泵排或另打外墙孔'),
]
assert {item[1] for item in specs}==set(coverage) and len(specs)==12
assert all(all(t in nodes for t in v[3].split('；')) for v in specs)
row_names=['序号','区域','当前易错位置','坐标追踪点号','现场测量或见证','未确认时的动作','实测或证据编号（空白＝待核）','复核人或日期（空白＝待核）']
dst=Path(sys.argv[1]) if len(sys.argv)>1 else here/'12区放样核验.csv'
with dst.open('w',encoding='utf-8-sig',newline='') as fp:
    w=csv.writer(fp,lineterminator='\n');w.writerow(row_names)
    for item in specs:w.writerow([*item,'',''])
print('12 rooms, candidate interface IDs in C02, all field cells empty.')
