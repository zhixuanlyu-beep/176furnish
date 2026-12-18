# 176furnish｜BIM 文件索引

**当前交付是 D01 设计协调版，不是施工图。** 先看 [D01 交付索引](d01/README.md)。不要把不同阶段的全屋 IFC 同时叠加。

## 当前文件

| 要做的事 | 取用 |
| --- | --- |
| 跨专业交换或会审 | [D01 协调 IFC](d01/mep/176furnish-D01-MEP.ifc) · [系统数据和变更证据](d01/mep/README.md) |
| 编辑家具布局 | [B01 BIMCraft 原生文件](bimcraft-b01/176furnish-B01.bimc)。D01 未改变家具位置，此原生文件及其直接导出的 IFC 都不是当前机电交换件。 |
| 看系统和局部动线 | [V02 六张图及 PDF](d01/visual/README.md) · [客房入口复核](d01/layout/README.md) |
| 工程深化与专业交接 | [E01 工程补充](e01/README.md)：专业详表、证据与现场停止点。当前 IFC 仍为 D01。 |
| 商业设计协调会审 | [F01 交付与现场记录表](f01/README.md)：四专业复核、签认与停止点；不替代 D01 IFC，不是施工放行。 |
| 准备现场会审 | [12 区放样表和现场卡](d01/field/README.md) · [开关与端点待核](d01/qa/README.md) · [照明与通风](d01/comfort/README.md) |
| 查文件校验与复跑 | [D01 SHA256 清单](d01/SHA256SUMS.txt) · [主交付检查入口](verify_main.py) |

## 保留的参考版本

- [B01 综合阶段](integrated/README.md)：D01 的直接基线；当时的 IFC、路线和 A3 图用于对照。
- [C02 机电阶段](bonsai-mep-c02/00-%E5%85%88%E8%AF%BB%E8%BF%99%E4%B8%AA.md)：原系统来源和 IFC/BLEND 配对。旧 BLEND 不与 D01 IFC 混用。
- [Revit IFC4 交换研究](revit-r105/README.md)：三份互斥参考模型，不是 RVT；用于四座、六座及 C01 对照。
- [R10.5 交付与研究](r105-deliverables/README.md)：历史 Bonsai、自然风压、早期照明和预览。根目录 R10.5 图册和原坐标数据不被 D01 覆盖。

从仓库根执行：

- `python3 -B bim/verify_main.py`：标准库，核对交付链接、根校验清单、B01 冻结来源和 D01 证据清单。
- `python3 -B bim/verify_main.py --full`：另重放 IFC4、机电根到末端路径、客房同端点路线、控制映射和照明通风模型。需 IfcOpenShell 0.9.0.post1、Shapely 2.2.0 和 NumPy。输出进入临时目录，不覆盖模型。

洗烘归柜、家庭厅门楣和强弱电共轴预留均需继续核实。合并版本不等于解除实测或施工限制。
