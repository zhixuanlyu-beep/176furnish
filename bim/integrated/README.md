# 176furnish｜B01 综合设计协调（历史阶段）

**当前交付请转到 [D01](../d01/README.md)。本页保留 B01 阶段的几何、界面和结果，不作为 D01 的 IFC、动线或施工说明。B01 原生 .bimc 仍是可编辑的家具布局源。**

## B01 阶段文件
| 需要做什么 | 打开什么 | 适用范围 |
|---|---|---|
| 修改家具布局 | [BIMCraft 原生模型](../bimcraft-b01/176furnish-B01.bimc) | IPedrax/BIMCraft 1.0.0-pre.1 或兼容版本；建筑和家具编辑视图。 |
| BIM 多专业协调 | [B01 协调 IFC](../bimcraft-b01/176furnish-B01-coordination.ifc) | B01 阶段 IFC，现仅作对照。使用 C02 原 IFC，并写入 BIMCraft 复开核实的三处家具平移；不使用 BIMCraft 直接导出的 IFC。 |
| 纸面审阅和坐标 | [综合 A3 图册](176furnish-B01-integrated-layout.pdf) · [综合布局 JSON](layout-integrated.json) | 三处坐标和三条指定路径；其它历史候选另列为参考。D01 洗烘归柜暂缓，客房入口请看 D01 同端点改良。根目录 data/layout.json 仍是原 R10.5 图纸、模型及仿真的冻结坐标源。 |
| 查给排水、配电、弱电和暖通 | [C02 机电图册](../bonsai-mep-c02/176furnish-MEP-%E6%B7%B1%E5%8C%96%E5%9B%BE%E5%86%8C.pdf) · [C02 回路和路径](../bonsai-mep-c02) | 固定机电与其 IFC 系统沿用 C02；其图册、原同名 IFC/BLEND 均为家具移动前的阶段文件。 |
| 查灯位与控制 | [L06 灯位表](../revit-r105/lighting/L06.csv) · [C02 控制映射](../bonsai-mep-c02/04-%E7%85%A7%E6%98%8E%E6%8E%A7%E5%88%B6%E6%98%A0%E5%B0%84.csv) | 67 个参考点逐个映射到 32 个控制组；另 1 个独立观影控制预留不发光。不是采购表、实测照度或 35 条强电回路的同义词。 |
| 查自然通风 | [北京朝阳 58 个工况](../r105-deliverables/ventilation/README.md) | 开口几何已核与当前模型相同；稳态风压比较不包含热压和 C02 机械送排风，不能直接用来选机或证明夜间换气。 |
| 查 Revit 接手或六座对照 | [Revit / IFC 交流说明](../revit-r105/ifc/README.md) · [历史交付](../r105-deliverables/README.md) | Revit 包只有 IFC，不是 RVT；C01 四座、原四座、六座是互斥方案，不要彼此叠加。早期 L04/L05 和效果图仅供比较。 |

## 整合了哪些有效改进
- **Revit C01 → Bonsai C02 → BIMCraft B01**：C01 儿童椅收起位西移 20 mm 的修正沿用（不涵盖其它状态）；C02 完整保留机电对象、回路和连接；B01 使用原生 BIMCraft 改家庭厅边几、客床及床头搁板，不重写墙、门窗或设备点。协调 IFC 相对 C02 的 DATA 只改三个坐标点。
- **家具和动线统一**：边几不再占浅柜北段取物区，留 40 mm；客床两侧名义各 938 mm，床框每侧外伸 50 mm 后各 888 mm。B01 单包中留存的旧路线不会再被误当当前，综合 JSON 的 workflow_routes 仅列已核验三条。旧路线归入 reference_only 项，不能直接复用。
- **不把不同检查混成“通过”**：620 mm 方篮模型中，入户、洗烘、客房入口均通过列明状态下的建筑家具检查；加入 0–2000 mm 高 C02 包围盒筛查仍分别有 **7、3、0** 项交叠提示。洗烘沿新的折线绕行，同一取篮和归柜端点，长度 14,775 → 15,295 mm，建筑/家具最小余量 10 → 20 mm，机电提示 16 → 3。余下为冷水候选 CW-0022.1、光学参考点 L03-LT-AN-01（不是灯具外形）和线管 L03-S0507.1。入户 7 项也含 1 个非实体核验标记。其余对象均是设计预留，不能当作已安装管线。这些是候选路径交叠提示，不是等量施工冲突。客房核验止于 Y=−4200，最小包围盒余量 18 mm，床旁深处清洁插座未放行。洗烘椅子状态仅 7/14 通过。现场按 [放行条件](../bonsai-mep-c02/05-%E7%8E%B0%E5%9C%BA%E6%A0%B8%E9%AA%8C%E5%8F%8A%E5%81%9C%E5%B7%A5%E6%9D%A1%E4%BB%B6.csv) 核对门楣、固定接点、合法排污、配电和真实床框后再出施工设计。

## 复验
- 在仓库根运行 `python3 -B bim/integrated/verify_release.py`，检查分支包校验值及跨包来源、IFC 数据差异、照明回路映射、开口几何和三条路线。生成数据见 [综合核验 JSON](verification-integrated.json)。
- 要重放综合路线，从仓库根运行 `PYTHONPATH=scripts python3 -B bim/integrated/routes.py bim/bimcraft-b01/layout-B01.json /tmp/176-routes.json`。机电包围盒脚本在 B01 的 source/route_mep.py。历史 B01 图册不改，洗烘路线以综合 A3 图册和综合 JSON 为准。
- 要重放 BIMCraft、IFC4 EXPRESS 及几何筛查，按 [B01 原生重放说明](../bimcraft-b01/00-%E5%85%88%E8%AF%BB.md)；原位坐标用本仓库的 data/layout.json，勿将综合 JSON 喂给只接受 R10.5 的历史重建脚本。BIMCraft 直接导 IFC 会丢失机电端口/回路和门窗类别，不能覆盖 B01 协调 IFC。
- 历史包内“未推送”的措辞指当时出件。各阶段原文件保留校验值，不用事后改写来表示集成状态。
