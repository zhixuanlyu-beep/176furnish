# D01 现场核验：模型问题变成可以量的点

- [12 区放样核验 CSV](12区放样核验.csv)：从 C02 的分区与点号表出发，逐区补充应量尺寸、适用状态和不通过时的处理；空白是待核，不是接受。
- [三处放样核验 PDF](D01-三处放样核验.pdf)：洗烘固定取篮点、主卧归柜段、家庭厅门楣。与最新协调 IFC 并排使用，不按纸面去猜真实管线位置。
- [几何见证](witnesses.json)：依 B01 原始 IFC、已核公开路线和真实模型网格重放。D01 拓扑精修不迁移这六个对象；没有现场测量或隐藏施工条件的假设。
- 复跑见证：有 IfcOpenShell、NumPy 和 Shapely 的环境运行 `python3 -B bim/d01/field/witnesses.py --output /tmp/176-witnesses.json`，再与已存 JSON 比对。
- 重新写表：`python3 -B bim/d01/field/make_checklist.py /tmp/176-field.csv`。放样卡可用 Matplotlib 与 Noto Sans CJK SC 字体运行 `python3 bim/d01/field/draw_field.py FONT_FILE --out /tmp/176-field.pdf`。

同一基准：坐标 X 东、Y 北、Z 向上，以同一完成面为参照；记录篮体、机器门、门把手、柜门和真实管罩最外边界。对给排水、通风穿越、供配电及墙体条件，不将图纸、模型建议或未核点位视为施工许可。
