# 176furnish · Revit 打开与验收

本交付为 R10.5 交换模型、灯位参考和核验资料。没有运行 Revit；没有生成或验收原生 RVT。基线来源为 [176furnish b488a21](https://github.com/zhixuanlyu-beep/176furnish/tree/b488a214c7655681e50efed061445afb90de3705)，未改其布局和默认方案。不是施工、结构、设备选型或电气图纸。

## 建宿主、定位
1. 新建空公制建筑 RVT，坐标不手动平移。X 向东、Y 向北、Z 向上；局部 Z=0 为方案完成地面参考，不是测绘点。IFC 与灯位对照分别链接，确认单位为 mm。
2. 检查 File → Open → IFC Options 的导入模板与类别映射。主方案用 Insert → Link IFC。Revit 2026 选 Auto - Origin to Origin，2027 选 Auto - IFC Origin to Internal Origin。模型未设置测绘共享坐标，先不用 By Shared Coordinates。四人、六人若都提供，则是互斥方案，不能在同一统计中叠加。
3. 保存宿主、IFC 和相对路径约定。检查 IFC 日志及告警，保留 .ifc.log.html。不编辑链接生成的 .ifc.RVT。Open IFC 可另存做独立转换试验，不保证生成可编辑原生门窗或完整原生族；直接把原生门窗插入链接墙不可行。
4. 灯位单独链接或按 CSV 点位放置项目族，使用与 IFC 相同的局部原点。只把灯光对位层当参考，不把光学代理点逐个当采购灯具。先在平面和立面同时检查。不要导入成熟的回路、型号、功率或 IES 数据，除非产品及施工输入已验收。

## 签收点
| 检查 | 合格依据 | 现场状态 |
|---|---|---|
| 尺度与坐标 | 主卫完成面宽 1700、深 1400 mm；岛台 1600×750 mm；东窗朝东、南窗朝南，原点未偏移或镜像 | 待 Revit 实测 |
| 层高和切洞 | 参考墙高 2800 mm 为概念；主卧门东铰内开；剖面单看门洞高 2100 与门叶，核对窗台和顶过梁 | 待 Revit 实测 |
| 房间边界 | 在链接 Type Properties 打开 Room Bounding 后于宿主放 Rooms；主卫完成面 2.38 m²，不用墙中线 2.9704；开敞区分割需人工确认 | 待 Revit 实测 |
| 明细表 | View → Schedules → Schedule/Quantities；选择类别，Fields → Include elements in links，按 RVT Links 分来源，看项目标识、数量与丢失字段 | 待 Revit 实测 |
| 重载 | 保存关闭再重开、重载，确认主要校验尺寸、标注、类型映射、日志与 GUID 无异常 | 待 Revit 实测 |
| 结构、施工 | 两处未定地面节点到现场核查；梁柱与墙体性质、真实完成面及相关机电安装条件未验证 | 不能签发施工 |

Autodesk 参考：[Revit 2026 Link IFC](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-Model/files/GUID-DE8B322A-A507-4E03-93EC-AA21F354E43B.htm) · [Revit 2027 Link IFC](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-Model/files/GUID-DE8B322A-A507-4E03-93EC-AA21F354E43B.htm) · [IFC 限制](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-Model/files/GUID-C61C2E42-0561-48C9-8459-3EAC10EC8E16.htm) · [Room Bounding](https://help.autodesk.com/cloudhelp/2027/ENU/Revit-ArchDesign/files/GUID-64AF3A48-C121-4F26-B0BF-CDF93B389F75.htm)
