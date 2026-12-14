# 176furnish · Revit 协调包

**从 R10.5 继续，不重做原户型。** 本包的目的，是把现有布局带入 Revit 做复核，补齐坐标、洞口、分区、家具和灯位之间的证据链。模型为概念方案。它不能代替实测、施工放线或原生 Revit 验收。

- **revit/**：先读《Revit验收步骤》。使用公制空白宿主，通过 Revit 的 Link IFC 以相同局部原点链接；打开前请解压整包。
- **ifc/**：四人默认版、六人备选版和生成脚本。墙竖向分段、门窗及家具按概念体表达；没有原生 Revit 族宿主关系。
- **lighting/**：L06 灯位 DXF、PDF、CSV 及可重跑的对位检查。
- **architecture/**、**fitout/**、**qa/**：分区面积、家具设备问题与独立复核。
- **coordination/**：九个需要核对的位置，PNG 可直接看，SVG 可缩放编辑，生成程序读取统一坐标源。
- **options/**：C01 儿童椅收拢候选及客房 D 床位可独立对比，不改变正式 R10.5。600/620 方篮与鞋柜、餐椅、门扇等运动状态须分开核对。
- **上游数据**：复用仓库根目录的 `data/layout.json`、`data/style3d.json` 和 `model/scene_config.json`，不重复提交源文件。R10.5 源文件没有变更。
- 新增灯位、候选和核对图供项目本人协调使用；未证明可直接用于灯具报价、电气或施工。

坐标约定：X 东，Y 北，Z 上；毫米；Z=0 为方案地面参考。非测绘共享坐标。主卫净面积 2.38 m² 是左下角 (−420,8557) 的 1700×1400 mm 完成面平面，不是墙中线面积。总体面积应读核验口径，不能当房产登记或现场面积。

源提交：[b488a214c7655681e50efed061445afb90de3705](https://github.com/zhixuanlyu-beep/176furnish/tree/b488a214c7655681e50efed061445afb90de3705)。原仓库既有 Python 测试 29 项通过；新交换成果的核验分列。不在 Linux 上声称启动 Revit，不把 IFC 改名为 RVT。

## 开始与重跑

日常只需阅读验收说明和核验定位图；打开 IFC / DXF 不需要 Python。四人版是默认；六人版是互斥备选，不与四人版同时链接计数。灯位 DXF 不随 IFC 自动加载，链接时保持同原点并检查毫米。

从本目录（`bim/revit-r105`）安装依赖后可重建、对比：
```sh
python -m pip install -r ifc/requirements.txt
python ifc/export_ifc.py --source ../../data --out check-replay
python qa/verify_176.py --source ../.. check-replay/176furnish-R105-4p.ifc check-replay/176furnish-R105-6p.ifc --candidate check-replay/176furnish-R105-4p-C01.ifc --out check-replay/independent-qa.json
python options/guest-bed-test.py ../../data/layout.json
```

本目录独立于主布局制品，不覆写布局或现有渲染。包内的方案位置和候选不等于采购、安装许可。
