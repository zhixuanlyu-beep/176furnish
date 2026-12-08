# 176furnish · R10.5

当前分支仅保留 R10.5 全套成果。旧版本可从 Git 历史查阅，工作树不再保留旧版目录或旧效果图。

**二维和三维模型已同步；本轮未生成三维渲染图。** 本方案仍有现场与五金待核条件，不是施工或柜体下单图。

先下载仓库，用浏览器打开 [离线方案册](docs/方案册.html)。GitHub 页面可直接浏览 [二维 PNG](drawings/png)；编辑图纸使用 [SVG](drawings/svg)。

| 目录 | 用途 |
| --- | --- |
| [data/layout.json](data/layout.json) | 唯一布局数据源：毫米，X 向东、Y 向北 |
| [data/style3d.json](data/style3d.json) | 三维材质、概念高度及七个相机；米制 |
| [data/schedules](data/schedules) | 设备、专业条件等人工维护输入表 |
| [scripts](scripts) | 独立重建、核验工具；不依赖旧版本 |
| [drawings](drawings) | 116 组可编辑 SVG 与对应二维 PNG（含21张卧室研究、20张构件细节和家庭厅门立面；另含14张独立候选对照） |
| [tables](tables) | 35 张当前家具、面积、设备与状态核验 CSV |
| [model](model) | R10.5 可编辑 Blender、GLB 与派生配置 |
| [reports](reports) | [二维核验](reports/verification_2d.json)、[三维 82 项检查](reports/verification_3d.json)、[交付一致性](reports/delivery.json)与文件校验值 |
| [docs](docs) | 离线方案册、接手说明及待核条件 |

三维包含850初选岛台（基站开孔已取消）、缩卫及入口衣柜、蒸烤／微波高柜、嵌入鞋柜与家庭厅移门浅柜；餐区旧开口不再自动生成顶层残墙。默认四人组，六人组与检查包络隐藏。

**需要后续解决：** 原西铰主卧 A 门50mm把手在87–90°碰西墙的记录保留；当前东铰内开复算无该命中，实际门框、开关及五金仍待核。北排餐椅拉出会阻断洗烘携篮候选路线；鞋柜取物、浅柜南段操作与部分设备操作需错时。参见 [条件清单](docs/constraints.md)。

接手请先读 [AGENTS.md](AGENTS.md) 和 [重建说明](docs/handoff.md)。交付范围和验收结果详见 [检查说明](docs/检查说明.md)。

[三间卧室床柜与日照研究](docs/bedroom-study.md)：已采用儿童床转90°＋衣柜南墙、主卧分段柜，客房保持；比较调整前与失败候选；含床架外伸、操作状态和无遮挡条件下的枕部直晒分析。当前布局已同步模型，调整前参考与候选明确标注。儿童床尾 553 mm（原控制体）及床架外伸 50 mm 后 503 mm 均为调整前数据；当前床头朝西，床尾与照护判断以[床位转向后的核验报告](reports/bedroom_study.json)为准。

本轮新增[尺寸、Cleanup与新风深化](docs/design-review.md)、[逐室新风表](tables/逐室新风风量.csv)及[床架外伸复算](tables/床架外伸复算.csv)。Cleanup模块与真实家具设备安装图未锁定；新风结论为条件不足，保留独立新风预留。

[绘图历史差异](docs/drawing-history.md) · [构件细节覆盖与图纸索引](docs/detail-coverage.md)：总图保留识别细节，局部图与内视立面补充内部结构；门窗类型与运动分列，当前布局保持。

[全屋独立候选比较](docs/layout-comparison.md)：当前布局保持；候选单项与组合比较，含500/600/620/900路线、操作重叠及现场代价。浅柜北段取物被边几占用，使用检查未通过；交付一致性不代表使用或施工通过。
