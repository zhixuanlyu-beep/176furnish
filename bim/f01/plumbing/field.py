"""F01 wet services: generate field cards, locate D01 hazards and screen site records.

This is a design-coordination tool. It never announces authorization to build.
Source and independent project-relative path selection are pinned to E01.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from itertools import pairwise
from io import StringIO
import json
from math import dist, sqrt
from pathlib import Path
from urllib.parse import unquote, urlsplit
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
E01 = ROOT / "bim/e01"
D01 = ROOT / "bim/d01/mep/coordination-D01.json"
D01_IFC = D01.with_name("176furnish-D01-MEP.ifc")
D01_SHA = "6ce77c80f4def7fb17c88d7c520ea0ba313051c841e177b6a1abf36785c9a520"
IFC_SHA = "86d94a3130c0d08dc5106f37f11985327c868571daec8fd2d5c021de6b17fc66"
W01_SHA = "6f1156cb1f0daf588cf855135fff6e2a1297ffad7a0f84398d2c5396e5a79b04"
E01_TIP = "58d150c9b6c3ba4275ef45ae5cd4a3c2de9403e6"
HOLD = "HOLD"
REVIEW = "READY_FOR_REVIEW"


@dataclass(frozen=True)
class Gate:
    id: str
    e01: str
    stage: str
    owner: str
    locus: str
    collect: str
    stop: str
    requires: tuple[str, ...] = ()


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    unit: str
    rule: str
    method: str


GATES = (
    Gate("FW-00", "C-01", "G0", "项目统筹＋测量", "完成面基准／原管井",
         "建立现场 Z 基准、项目侧证据索引和非破坏测量边界，并记录给排水承接专业",
         "基准或管井归属未知；停止将概念坐标用于放样"),
    Gate("FW-10", "W-01", "G1", "给排水＋物业", "CW-SOURCE / HW-SOURCE / CW/HW-METER",
         "实际入户连接、已允许热源、动态压力、检修、泄压排放及防烫",
         "未厘清热源/水源/断水权限，或压力达不到签认方案，不定管径与热水设备", ("FW-00",)),
    Gate("FW-11", "W-01", "G2", "给排水＋业主代表", "HW-A-BAS（远）／HW-K-SK（近）",
         "同热源正常模式；近远点单开与并用，分别三次；证据包含容器、温度/时间序列和负荷。",
         "主卫热水等待/弃水/动压/防烫门槛任一失守，或没有可比较试验，先保留接口不封板", ("FW-10", "FW-X02", "FW-X03")),
    Gate("FW-DA", "W-02", "G1", "给排水＋建筑", "SW-A-OUT / SW-A-SOIL / V-OLD / V-FDA",
         "量确认井的接口内底、坐便器原坑距及实际最高点、盆柜检修，标旧口/原地漏",
         "无合法接点或剖面只能凿板时，保留旧坑和旧接驳，不自封未知旧口", ("FW-00",)),
    Gate("FW-DB", "W-02", "G1", "给排水＋建筑", "SW-B-SH / SW-B-FD / SW-B-OUT / SW-B-SOIL",
         "按等基准剖面量排水层、三支汇流、防倒坡、干区至 WC 检修余隙",
         "若靠切板、排水层不足、接点未明，客卫原状保留；唯一淋浴不得提前拆", ("FW-00",)),
    Gate("FW-DK", "W-02", "G2", "给排水＋柜体＋电气", "SW-K-OUT / SW-K-CO / P05 / P14",
         "汇流和管内底实测，设备安装图核间接排水/防回流；抽屉全开并演示检修",
         "并用排量、空气间隙、水封或检修未成立，不开背板、不锁定汇流线", ("FW-00", "FW-10")),
    Gate("FW-DW", "W-03", "G2", "给排水＋设备＋物业", "SW-W-OUT / V-FDW / PW-0074 / CW-W-RB-R",
         "雨污属性、独立接驳、洗烘断电/可达、防冻；基站选择手动水箱或经审的受水器",
         "排放性质未经物业确认不接；基站泵排条件缺项就选手动水箱，不借洗衣机立管", ("FW-00", "FW-10")),
    Gate("FW-X01", "V-03 + E-01", "G2", "暖通＋电气＋给排水", "CD-0104.1 / AC1-S0125.1",
         "客厅室内机接口、冷凝排水包络与独立电源引下同剖面复测",
         "净距、防滴水、排水连续坡度、保温或接点未关闭，不封顶", ("FW-00",)),
    Gate("FW-X02", "ARC-01 + W-01", "G2", "建筑＋给排水＋电气", "CW-0065.4 / L03-S0507.1",
         "主卧经过门区的水管与照明引下同剖面；含门扇/把手、保温、接头与可拆面",
         "门全开及有载归柜路线与排管不能同时成立，不固定管盒或封门套", ("FW-00",)),
    Gate("FW-X03", "W-01 + E-01", "G2", "给排水＋电气＋设备", "HW-0071.2 / P19-S1158.1",
         "厨房热源候选检修带，热水与备用电源分装，厂家包络和泄压去向同核",
         "尚未定热源/泄压或与电源净距无法保证，保持两候选均不接", ("FW-00", "FW-10")),
    Gate("FW-X04", "W-02 + E-01", "G2", "给排水＋电气＋建筑", "CW-0011.1 / P11-S1055.1",
         "客卫北侧逐项量套管、干湿分区、盆柜检修、冷热水与防溅配电引下",
         "防溅区、净距、检修，或一次渗漏避开电气未证实，不封湿区墙板", ("FW-DB",)),
    Gate("FW-X05", "V-03 + E-01", "G2", "暖通＋电气＋给排水", "CD-0112.1 / AC5-S0179.1",
         "家庭厅末端冷凝坡向、合法去向与挂机电源引下同剖面，联动吊顶检修",
         "末端落差/合法接口、冷凝保温与电气保护未关闭，不封顶", ("FW-00",)),
    Gate("FW-IP", "C-01 + W-01", "G3", "给排水＋监理", "各已批准给水分区",
         "记录经审压力/时长及压降，按已签方案隔离试压、复核检修关阀；冲洗另留记录",
         "供水试验未完成、渗漏或未留原始数据，不覆盖任何接头", ("FW-10",)),
    Gate("FW-WA", "C-01 + W-02", "G3", "建筑防水＋给排水＋监理", "主卫门口、V-FDA、原管根",
         "样板节点先检；按批准方法做蓄/淋水与保护层后复验，留相邻与下层观察记录",
         "体系、覆盖、边缘、门槛连贯性、试验或下层观察缺一不覆盖", ("FW-DA",)),
    Gate("FW-WB", "C-01 + W-02", "G3", "建筑防水＋给排水＋监理", "客卫 V-WP / SW-B-FD / SW-B-SH",
         "含干湿地漏包件、移门停靠和挡水；分做蓄淋水、并发排水和成品保护后复验",
         "渗漏、返水、异味、门外跑水或湿电交叉仍未核，先修复/复试", ("FW-DB", "FW-X04")),
)


def metric(key, label, unit, rule, method):
    return Metric(key, label, unit, rule, method)


def yes(key, label, method):
    return metric(key, label, "YES/NO", "YES", method)


def observed(key, label, unit, method, signed=False):
    return metric(key, label, unit, "SIGNED" if signed else "NONNEG", method)


def positive(key, label, unit, method):
    return metric(key, label, unit, "POSITIVE", method)


def bound(key, label, unit, rule, method):
    return metric(key, label, unit, rule, method)


def ref(key, label, method):
    return metric(key, label, "编号/说明", "REF", method)


def sign():
    return yes("responsible_review", "责任专业认可记录完整",
               "责任专业以本期证据确认记录齐全；证据索引须能追到姓名、岗位、日期及签认文件")


def hot_metrics():
    out = [
        yes("plan_signed", "等待、弃水、压温和并用工况预签",
            "业主代表确认使用目标；给排水确认限值依据、同一目标温度、初始/复位控制、流量及安全措施"),
        ref("manifest", "试验总记录、热源模式和冷却/复位条件", "记录预热/循环开关、端点限流件、仪表与采样；不得按模型填入"),
    ]
    for kind in ("A-solo", "A-peak", "K-solo", "K-peak"):
        for repeat in range(1, 4):
            p = f"{kind}-{repeat}"
            state = "客卫淋浴作为经审并发负荷" if kind.endswith("peak") else "其他出水关闭"
            target = "主卫远端用户目标" if kind.startswith("A") else "厨房基准，只对照不借用主卫门槛"
            out.extend([
                ref(p+".trace", f"{p} 同步原始记录", f"{state}；记录起止时间、共同目标温度、热源模式、流量、压力与视频/日志编号"),
                bound(p+".flow", f"{p} 平均取水流量", "L/min", "RANGE", "由实取体积/历时或已校验流量计得出；核预签流量区间，多段压温波动保留原始记录"),
                bound(p+".temp_min", f"{p} 达稳窗口最低端点温度", "°C", "GE", "输入实际最低温；门槛用预签共同目标，不能把最高瞬态当成功"),
                bound(p+".temp_max", f"{p} 运行最高端点温度", "°C", "LE", "输入试验观测最高温；上限按责任专业批准防烫方案"),
                bound(p+".p_dyn", f"{p} 运行最低端点动压", "kPa", "GE", "最不利时刻、同一测压口；门槛来自配件与责任专业签认方案"),
                (bound if kind.startswith("A") else observed)(
                    p+".wait", f"{p} 达到并维持目标温度的等候", "s",
                    *(("LE",) if kind.startswith("A") else ()), f"自开启到达预签持续条件，{target}"),
                (bound if kind.startswith("A") else observed)(
                    p+".purge", f"{p} 达温前总弃水量", "L",
                    *(("LE",) if kind.startswith("A") else ()), f"量容器体积而非仅凭管径换算，{target}"),
            ])
    return tuple(out)


def drain_common(zone):
    return (
        yes("outlet_verified", f"{zone} 合法排放、流向和通气有据",
            "留现场可追溯走查、当地主管/物业资料和专业签认；不得默认雨水可接"),
        observed("outlet_invert", f"{zone} 原有接驳实测内底 Z", "mm", "指接头内底，不是轴线；采用 FW-00 基准", signed=True),
        bound("min_grade", f"{zone} 各段实测最小坡度", "%", "GE", "保留分段起止内底与水平长度表；所填为全部水路最不利值，门槛由专业签认"),
        bound("available", f"{zone} 净空或地坪储备（最小值）", "mm", "GE",
              "从实测截面扣除全部装配和完成层后的余量；列出套管、承口、卷边及误差，不从 D01 Z 推断"),
    )


def cross_common():
    return (
        ref("section", "会审剖面、部件表和版本", "同一基准；详列两侧外形、保温、接头、吊架、防滴及真穿越方向"),
        bound("clearance", "关键面实测最小净距", "mm", "GE", "用完成最外包络，不用中心线；有符号值，重叠报负值，按样件/方案签认所需余量"),
        yes("wet_elec_separation", "防湿、防凝露、独立配线及检修成立", "现场把潜在滴水路径和断电检修路线一起验；规范及产品依据由两专业核准"),
        yes("workplan", "不改结构的重排或保留路径获会审", "原管/梁用途、合法路径及批准剖面，不许把模型穿越视为现成孔"),
    )


def wp():
    return (
        ref("system", "防水体系及相容节点版号", "记录基层、管根、门槛、地漏法兰、增强层和成品保护责任"),
        bound("duration", "批准检测方法下实际历时", "h", "GE", "含起止时间、测点与批准方法；数值不是本包给的法定值"),
        bound("level_delta", "最大水位下降", "mm", "LE", "按批准的蓄水/淋水分项方法记录；非积水检测另记液位量测工序"),
        yes("no_leak", "沿边、接头、邻室和下层无渗漏", "记录每个观察面与重复检测证据；无法观察不能写合格"),
        yes("after_protection", "后续保护/可能受损后完成复检", "记录照片及先后顺序，勿把首检直接复制为复检"),
    )


METRICS = {
    "FW-00": (ref("datum", "项目基准、户内完成面和标高转换", "保留定位照片、平面落点和正负方向"),
              ref("survey", "测量单位、仪器、记录人和允许范围", "记录具体日期、仪器标识、校验状态与精度"),
              yes("rights", "允许非破坏测量并已确认产权/共用边界", "留物业、业主及承接专业证据，不授权拆除")),
    "FW-10": (ref("boundary", "真实冷热水接口、热源型式及服务区版本", "记录原有效图纸、设备铭牌、热源模式、阀与泄压节点"),
              ref("fixture_basis", "实际用水器具额定入口压力和保护条件", "专业选择合适工况和测量仪表"),
              positive("p_static", "冷水入户静压", "kPa", "记录测口、时间和无流状态"),
              bound("p_dyn", "签认并用工况入户最低动压", "kPa", "GE", "留同点压表/时间曲线及并用流量"),
              yes("safe_service", "隔离、泄压、防烫和可达性获专业核准", "指可实际操作，不据 P19 备用位推断热源")),
    "FW-11": hot_metrics(),
    "FW-DA": drain_common("主卫") + (observed("soil_invert", "坐便器接口实测内底 Z", "mm", "以原接驳实测；不从坐便器外壳中心反推", signed=True),
              positive("rough_in", "完成墙至原排污中心坑距", "mm", "双方向记录实测到型号的接口图"),
              yes("old_caps", "旧管与原地漏去留分别确认", "没有管也应记录经批准的调查证据，不凭概念封堵")),
    "FW-DB": drain_common("客卫") + (observed("soil_invert", "坐便器接口实测内底 Z", "mm", "单独记录及可排放证据", signed=True),
              positive("rough_in", "完成墙至原排污中心坑距", "mm", "坐便器型号未定时只记录，不下单"),
              bound("fd_clearance", "干区地漏支管至马桶排污的最小外缘净距", "mm", "GE", "按实装包络计含接箍，W01 模型 +35 mm 不是门槛"),
              yes("fixture_pause", "唯一淋浴保留或合法替代方案确认", "标记拆旧次序及临时使用说明")),
    "FW-DK": drain_common("厨房") + (yes("backflow", "三支流路、防回流和承载并用经审", "同量各支排水、清扫、满载条件、补气和已准接口"),
              yes("cabinet_mockup", "盆柜三支点与电气实样检修验证", "抽出滤芯／存水弯、关阀、拔插并操作抽屉；检修不以搬设备为前提")),
    "FW-DW": drain_common("洗烘阳台") + (ref("mode", "基站选定模式及审核证据", "仅允许 MANUAL 或 FIXED；记录选型条件，不录报价或购买指令"),
              yes("wash_service", "洗烘独立排放、防冻、关断及检修已核", "机器门全开与篮、阀、电源及窗一并实样")),
    "FW-X01": cross_common() + (bound("cd_grade", "冷凝最小实测坡度", "%", "GE", "含机盘出水口、接头内底、配件与合法去向"),
              yes("cd_discharge", "冷凝终点用途、保温与防臭经核", "不能滴外墙或默认接雨水系统")),
    "FW-X02": cross_common() + (bound("door_clearance", "门全开至实际装配外缘最小余隙", "mm", "GE", "按实门把手及开合路径量，不能只量固定 90°"),
              yes("carry", "实际带载归柜路线按 ARC-01 通过", "执行同起终点、门态、工具空间和约定携带物")),
    "FW-X03": cross_common() + (yes("relief", "热源原厂检修净空与过压泄放均可达", "设备未定不能放行热源接口；保留电源但不接"),
              bound("access", "热源可拆最小安装余量", "mm", "GE", "按已签设备条件实量，核真实开门与停靠")),
    "FW-X04": cross_common() + (yes("zone", "客卫防溅配电与实际淋浴边界经审批", "用现场门槛、挡水与花洒位置，排除一次渗漏沿管到达电盒"),),
    "FW-X05": cross_common() + (bound("cd_grade", "冷凝最小实测坡度", "%", "GE", "特别看吊顶区的保温厚度与可拆口"),
               yes("cd_discharge", "冷凝终点用途、保温与防臭经核", "家庭厅独立记录，不复用客厅照片")),
    "FW-IP": (bound("pressure", "分区试验时实际压力", "kPa", "GE", "按批准试验方案；取适用最不利区并附全部分区记录"),
              bound("pressure_max", "试验过程最高实际压力", "kPa", "LE", "按材料、设备和技术方案限值；不用未获批通用数值"),
              bound("duration", "保压实测时长", "min", "GE", "按保压段起止读数；不得把升压段加进去"),
              bound("drop", "保压段最大压降", "kPa", "LE", "含已批准方法的温度变化影响和仪器分度"),
              yes("no_leak", "所有承接点无可见渗漏且已冲洗", "保留证据、原压表数据及各阀分区记录")),
    "FW-WA": wp(),
    "FW-WB": wp() + (yes("sim_drain", "客卫盆、地漏、淋浴并用无返水/外泄", "按经审的最不利并用工况与各接口逐点检查"),),
}

MODE = (
    Metric("pump_head_margin", "基站实测提升、损失与厂家曲线的最不利扬程余量", "mm", "GE", "按已签设备条件核算，不能用 W01 轴线总高代替"),
    Metric("air_gap", "受水器空气间隙最小实测值", "mm", "GE", "厂商与责任专业明确方法，不能默认接洗衣管"),
    Metric("overflow", "断电、阀关闭和满载溢流处理通过", "YES/NO", "YES", "记录单独受水、防回流、防漏水关阀和处置演示"),
)
NONE_MODE = (
    Metric("manual_isolation", "手动机型固定上下水均隔离或无接驳", "YES/NO", "YES", "记录干侧电源、独立清洗动作和备用水路无连接"),
)



EDIT = ("observation", "uncertainty", "evidence_ref", "approved_limit", "requirement_ref", "notes")
EXPECTED = ("gate", "field", "label", "unit", "rule", "method", *EDIT)
MODEL_FILES = ("coordination-D01.json", "176furnish-D01-MEP.ifc", "plumbing-W01-candidate.json")


def require(test, message):
    if not test:
        raise ValueError(message)


def specs():
    for g in GATES:
        for m in (*METRICS[g.id], sign()):
            yield g.id, m
        if g.id == "FW-DW":
            yield g.id, NONE_MODE[0]
            for m in MODE:
                yield g.id, m


def csv_text(headers, rows):
    out = StringIO(newline="")
    w = csv.DictWriter(out, fieldnames=headers, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return "\ufeff" + out.getvalue()  # spreadsheet-safe UTF-8 BOM; data cells start blank


def data_rows():
    for g, m in specs():
        row = {"gate": g, "field": m.key, "label": m.label, "unit": m.unit, "rule": m.rule, "method": m.method}
        row.update(dict.fromkeys(EDIT, ""))
        yield row


def register():
    names = ("gate", "E01_refs", "stage", "responsible_role", "locus", "collect",
             "hold_when", "dependencies", "initial")
    return csv_text(names, (dict(zip(names, (g.id, g.e01, g.stage, g.owner, g.locus, g.collect,
                                             g.stop, ";".join(g.requires), HOLD))) for g in GATES))


CROSS = (
    ("FW-X01", "Living", "CD-0104.1", "AC1-S0125.1"),
    ("FW-X02", "Bedroom_A doorway", "CW-0065.4", "L03-S0507.1"),
    ("FW-X03", "Kitchen", "HW-0071.2", "P19-S1158.1"),
    ("FW-X04", "Bath_Public", "CW-0011.1", "P11-S1055.1"),
    ("FW-X05", "Study", "CD-0112.1", "AC5-S0179.1"),
)


def closest(a, b, c, d):
    """Closest endpoints on finite lines, including the parallel and endcap cases."""
    def delta(x, y):
        return tuple(i-j for i, j in zip(x, y))

    def dot(x, y):
        return sum(i*j for i, j in zip(x, y))

    def clip(k):
        return max(0, min(k, 1))

    u, v, w = delta(b, a), delta(d, c), delta(a, c)
    uu, uv, vv, uw, vw = dot(u, u), dot(u, v), dot(v, v), dot(u, w), dot(v, w)
    determinant = uu*vv-uv*uv
    candidates = [(0, clip(vw/vv)), (1, clip((uv+vw)/vv)), (clip(-uw/uu), 0), (clip((uv-uw)/uu), 1)]
    if determinant > 1e-7:
        s, t = (uv*vw-vv*uw)/determinant, (uu*vw-uv*uw)/determinant
        if 0 <= s <= 1 and 0 <= t <= 1:
            candidates.append((s, t))
    points = [(tuple(x+s*y for x, y in zip(a, u)), tuple(x+t*y for x, y in zip(c, v))) for s, t in candidates]
    return min(points, key=lambda p: (dist(*p), p))


def check_sources():
    path_hash = [(D01, D01_SHA), (D01_IFC, IFC_SHA), (E01 / MODEL_FILES[2], W01_SHA)]
    for path, expected in path_hash:
        require(sha256(path.read_bytes()).hexdigest() == expected, f"Pinned input changed: {path.name}")
    replay = subprocess.check_output([sys.executable, "-B", str(E01 / "plumbing.py"), "--json"], cwd=ROOT)
    baseline = json.loads(D01.read_text(encoding="utf-8"))
    result = json.loads(replay)
    candidate = json.loads((E01 / MODEL_FILES[2]).read_text(encoding="utf-8"))
    require(candidate == {k: result[k] for k in candidate}, "W01 candidate doesn't match E01 replay")
    return baseline, result


def cross_cards(model, result):
    seen = {tuple(x["pair"]): x["gap_mm"] for x in result["W01"]["contact"]["between_systems"]}
    baseline = {x["id"]: x for x in model["segments"]}
    candidate = {f"{key}.{n}": (a, b, edge["size"]) for key, edge in result["candidate_edges"].items()
                 for n, (a, b) in enumerate(pairwise(edge["pts"]), 1)}
    require(set(seen) == {(p, q) for _, _, p, q in CROSS}, "W01 conflict set drift")
    old = {tuple(x["pair"]): x["gap_mm"] for x in result["D01"]["contact"]["between_systems"]}
    require(seen == old, "Unexpected change between D01 and W01 clash pairs")
    for gate, loc, wet, dry in CROSS:
        a, b, dim = candidate[wet]
        e = baseline[dry]
        p, q = closest(a, b, e["a"], e["b"])
        axis = dist(p, q)
        dry_type = model["systems"][e["sys"]]["shape"]
        radius = dim/2 + e["d"]/2*(1 if dry_type == "PIPE" else sqrt(2))
        gap = round(axis-radius, 3)
        require(gap == seen[wet, dry], f"screen disagrees: {gate}")
        yield dict(gate=gate, area=loc, wet_segment=wet, other_segment=dry,
                   D01_wet_ifc_guid=baseline[wet]["ifc_guid"], D01_other_ifc_guid=e["ifc_guid"],
                   W01_wet_xyz="/".join(f"{v:.3f}" for v in p), D01_other_xyz="/".join(f"{v:.3f}" for v in q),
                   axis_mm=f"{axis:.3f}", D01_gap_mm=f"{old[wet, dry]:.3f}", W01_gap_mm=f"{gap:.3f}",
                   STATUS=HOLD)


def sensitivity(result):
    for pt in ("HW-A-BAS", "HW-K-SK", "HW-B-SH", "HW-B-BAS"):
        mm = result["W01"]["routes"][pt]["mm"]
        before = result["D01"]["routes"][pt]["mm"]
        for bore in (10, 12, 15, 16):
            # Use Decimal for stable rounded expressions; pi rounded at 15 places.
            liters = Decimal("3.141592653589793")*(bore**2)*Decimal(str(mm))/4/1_000_000
            for q in (4, 6, 8):
                yield dict(node=pt, D01_mm=f"{before:.3f}", W01_mm=f"{mm:.3f}",
                           assumed_inside_d_mm=bore, assumed_flow_L_min=q, pure_displacement_L=f"{liters:.3f}",
                           pure_displacement_s=f"{liters*60/q:.2f}", scope="THEORY_ONLY")



ROOM_NAMES = {
    "Bedroom_A": ("主卧", 4700, 8110), "Bath_A": ("主卫", 630, 9150),
    "Bedroom_B": ("儿童房", 2520, 4860), "Study": ("家庭厅", -1820, 4930),
    "Hall": ("玄关", -2470, 1730), "Bath_Public": ("客卫", 80, 1890),
    "Kitchen": ("厨房", 2780, 1380), "Living": ("客厅", -2570, -2590),
    "C_Prep_Dining": ("备餐 / 餐厅", 1900, -1900), "Bedroom_D": ("客房", 1800, -4870),
    "Balcony_A": ("休闲阳台", -2640, -5900), "Balcony_B": ("洗烘", 4600, 1080),
}
ZONE_LABELS = {"Living": "客厅", "Bedroom_A doorway": "主卧门区", "Kitchen": "厨房",
               "Bath_Public": "客卫", "Study": "家庭厅"}
LAYOUT_SHA = "138a20c3a98020c6750c9c7aa54c471f490d141953058d3d56e60425aebad7b1"


def locator(model, result, cross):
    """Single A3 locator page: D01 rooms and only the W01 hot-water path."""
    layout_path = ROOT / "bim/d01/layout-D01.json"
    raw = layout_path.read_bytes()
    require(sha256(raw).hexdigest() == LAYOUT_SHA, "D01 layout changed; re-issue locator")
    layout = json.loads(raw)
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 1188 840" role="img" aria-labelledby="title desc">',
             '<title id="title">176furnish F01 给排水现场定位</title>',
             '<desc id="desc">示意显示 D01 参考墙体和 W01 主卫热水路径。标出五个待联合复测的水电冲突。全部 HOLD。</desc>',
             '<style>text{font-family:"Noto Sans CJK SC",sans-serif;fill:#19363a}.mono{font-family:"DejaVu Sans Mono",monospace}</style>',
             '<rect width="1188" height="840" fill="#f3f6f4"/>',
             '<rect width="1188" height="94" fill="#173f42"/>']
    from xml.sax.saxutils import escape

    def txt(x, y, value, size=14, fill="", weight=400, css="", anchor="start"):
        style = f'style="fill:{fill}"' if fill else ""
        lines.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" class="{css}" {style}>{escape(str(value))}</text>')

    def rect(x, y, w, h, color, radius=0, stroke=None):
        ext = "" if stroke is None else f' stroke="{stroke}"'
        lines.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{color}" rx="{radius}"{ext}/>')

    def path(pts, width, color, dash=False):
        coords = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        ext = ' stroke-dasharray="4 4"' if dash else ""
        lines.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="{width}" '
                     f'stroke-linecap="round" stroke-linejoin="round"{ext}/>')

    def circle(x, y, r, color, stroke="#fff"):
        lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{color}" stroke="{stroke}" stroke-width="2"/>')

    def mappt(x, y, *_):
        return 51+(x+4460)*.037, 151+(10250-y)*.037

    def box(bounds, fill, stroke=None):
        x, y, u, v = bounds
        a, b = mappt(x, y+v)
        rect(a, b, u*.037, v*.037, fill, stroke=stroke)

    txt(32, 34, "176FURNISH / F01 / PLUMBING", 14, "#bbdcce", 700, "mono")
    txt(32, 72, "给排水现场定位与会审", 31, "#fff", 700)
    rect(914, 28, 242, 38, "#b54d3e", 6)
    txt(1035, 53, "全部 HOLD · 非施工图", 16, "#fff", 700, anchor="middle")
    rect(26, 107, 494, 684, "#fff", 12)
    txt(43, 135, "01  平面定位 / D01 模型环境", 16, weight=700)
    for key, bounds in sorted(layout["rooms"].items()):
        c = "#d9eee7" if key.startswith("Bath") or key in ("Kitchen", "Balcony_B") else "#eef3ee"
        for b in bounds:
            box(b, c)
    for key, bounds in sorted(layout["walls"].items()):
        box(bounds, "#97aaa7")
    for key, (label, x, y) in ROOM_NAMES.items():
        require(key in layout["rooms"], f"missing label host: {key}")
        txt(*mappt(x, y), label, 12, "#37585c", anchor="middle")
    route = result["W01"]["routes"]["HW-A-BAS"]
    edges = result["candidate_edges"]
    pts = [mappt(*p) for gate in route["path"] for p in edges[gate]["pts"]]
    path(pts, 6, "#fff")
    path(pts, 3.25, "#db762b")
    for key, label, offset in (("HW-A-BAS", "主卫盆", (46, 13)),
                                ("HW-SOURCE", "热源候选", (50, 30)), ("HW-K-SK", "厨房对照", (47, -23))):
        x, y = mappt(*model["nodes"][key]["xyz"])
        dx, dy = offset
        path([(x, y), (x+dx, y+dy-4)], 1.2, "#98400f", True)
        circle(x, y, 4.5, "#db762b" if key != "HW-K-SK" else "#226b63")
        txt(x+dx+4, y+dy, label, 11, "#7b3813", 700)

    shifts = {"FW-X01": (-42, -18), "FW-X02": (52, 6), "FW-X03": (58, -16), "FW-X04": (-41, -12), "FW-X05": (-64, -19)}
    for item in cross:
        x, y = mappt(*map(float, item["W01_wet_xyz"].split("/")))
        dx, dy = shifts[item["gate"]]
        u, v = x+dx, y+dy
        path([(x, y), (u, v)], 1.2, "#a3392b", True)
        circle(x, y, 4.5, "#a3392b")
        rect(u-20, v-10, 40, 20, "#a3392b", 4)
        txt(u, v+4, item["gate"][-3:], 11, "#fff", 700, "mono", "middle")
    path([(478, 190), (478, 157), (472, 169), (478, 157), (484, 169)], 1.5, "#173f42")
    txt(478, 153, "N", 12, "#173f42", 700, "mono", "middle")
    path([(376, 771), (450, 771)], 2, "#173f42")
    txt(459, 776, "2 m", 12, "#173f42", css="mono")
    txt(43, 777, "X 东、Y 北 | Z 为概念完成面坐标", 11.5, "#37585c")

    rect(534, 107, 628, 684, "#fff", 12)
    txt(556, 135, "02  五处必须联合复测", 18, weight=700)
    txt(556, 158, "位置为模型最近点；负值是外接包络提示，不是现场净距。", 13, "#577376")
    for i, item in enumerate(cross):
        y = 177 + i*76
        rect(553, y, 590, 69, "#f3f7f6" if i%2 == 0 else "#f9faf8", 5)
        txt(566, y+20, item["gate"]+" / "+ZONE_LABELS[item["area"]], 14, weight=700)
        txt(1129, y+20, item["W01_gap_mm"]+" mm", 13, "#a3392b", 700, "mono", "end")
        txt(566, y+40, item["wet_segment"]+"    ×    "+item["other_segment"], 12, "#37585c", css="mono")
        loc = " / ".join(f"{float(v):g}" for v in item["W01_wet_xyz"].split("/"))
        txt(566, y+58, "涉水侧最近点 XYZ (mm)："+loc, 11.5, "#577376")
    rect(553, 563, 590, 200, "#e3efe8", 9)
    txt(569, 591, "03  主卫热水先测，不把 W01 当缩短方案", 18, weight=700)
    txt(569, 620, f'{route["mm"]/1000:.3f} m    热源候选至主卫盆的热水轴长（W01 与 D01 相同）', 14, "#173f42", 700)
    txt(569, 648, "主卫远端与厨房近端：各做单开、同一并用负荷，各三次。", 13)
    txt(569, 674, "记达温时间、弃水量、实测流量、末端动压和最高温。", 13)
    txt(569, 700, "签认阈值未确定、冷启动不可复现、夹具无法安全接入：均 HOLD。", 13)
    txt(569, 734, "索引：FW-10 / FW-11 / FW-X02 / FW-X03   |   原始户型与 D01 IFC 不改", 11.5, "#37585c")
    txt(33, 819, "F01 / D01–W01 模型定位与现场交接 · 设计协调 · 禁止用于套管开孔、安装或采购", 12.5, "#37585c", 700)
    txt(1156, 819, "01 / 01", 11, "#37585c", 700, "mono", "end")
    lines.append("</svg>")
    return "\n".join(lines)+"\n"


def products(model, result):
    cross = tuple(cross_cards(model, result))
    hot = tuple(sensitivity(result))
    return {"issue-register.csv": register(), "field-template.csv": csv_text(EXPECTED, data_rows()),
            "cross-trade-cards.csv": csv_text(tuple(cross[0]), cross),
            "hot-water-sensitivity.csv": csv_text(tuple(hot[0]), hot), "field-locator.svg": locator(model, result, cross)}


def meaningful(value):
    return bool(value and value.strip().casefold() not in {
        "n/a", "na", "tbd", "none", "null", "待定", "待核", "待测", "缺失", "无", "—", "-", "未测", "未知",
    })


def get_decimal(value):
    if len(value) > 32 or not re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)", value):
        raise ValueError("use ordinary finite decimal")
    try:
        d = Decimal(value)
    except InvalidOperation as e:
        raise ValueError("not finite decimal") from e
    if not d.is_finite():
        raise ValueError("not finite decimal")
    return d


def read_records(text):
    r = csv.DictReader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    require(tuple(r.fieldnames or ()) == EXPECTED, "Unexpected input columns")
    rows = {}
    wanted = {(r["gate"], r["field"]): r for r in data_rows()}
    for row in r:
        require(None not in row and all(v is not None for v in row.values()), "Malformed CSV row")
        key = row["gate"], row["field"]
        require(key in wanted and key not in rows, f"Unknown or duplicate row: {key}")
        require(all(row[k] == wanted[key][k] for k in EXPECTED if k not in EDIT), f"Definition changed: {key}")
        rows[key] = {k: row[k].strip() for k in EDIT}
    require(set(rows) == set(wanted), "Missing input rows; use complete template, including conditional fields")
    return rows


def one_metric(m, record):
    raw = record["observation"]
    evid = record["evidence_ref"]
    if not meaningful(raw) or not meaningful(evid):
        return "measured value and traceable evidence are both required"
    if m.rule in ("REF", "YES"):
        return "requires YES with evidence" if m.rule == "YES" and raw != "YES" else None
    try:
        v = get_decimal(raw)
        if m.rule in ("GE", "LE", "RANGE"):
            if not meaningful(record["approved_limit"]) or not meaningful(record["requirement_ref"]):
                return "requires independently approved limit and its reference"
            u = get_decimal(record["uncertainty"])
            if u < 0:
                return "negative measurement uncertainty"
            if m.rule == "RANGE":
                ends = record["approved_limit"].split("..")
                if len(ends) != 2:
                    return "range syntax: minimum..maximum"
                lo, hi = map(get_decimal, ends)
                if not 0 < lo <= hi:
                    return "flow range requires 0 < lower <= upper"
                if v-u < lo or v+u > hi:
                    return f"uncertainty-adjusted flow {v-u}..{v+u} outside {lo}..{hi}"
                return None
            lim = get_decimal(record["approved_limit"])
            if m.unit not in ("°C", "mm", "%") and (min(v, lim) < 0):
                return "negative quantities not accepted"
            if m.rule == "GE" and v-u < lim:
                return f"lower uncertainty-adjusted value {v-u} < approved minimum {lim}"
            if m.rule == "LE" and v+u > lim:
                return f"upper uncertainty-adjusted value {v+u} > approved maximum {lim}"
        if m.rule == "POSITIVE" and v <= 0:
            return "positive observed value required"
        if m.rule == "NONNEG" and v < 0:
            return "signature doesn't permit negative value"
    except ValueError as e:
        return str(e)
    return None


def survey_review(rows):
    problems = {g.id: [] for g in GATES}
    peak_refs = []
    temp_targets = set()
    mode = rows["FW-DW", "mode"]["observation"]
    for gid, m in specs():
        r = rows[gid, m.key]
        if m in MODE and mode != "FIXED" or m in NONE_MODE and mode != "MANUAL":
            continue
        message = one_metric(m, r)
        if message:
            problems[gid].append(f"{m.key}: {message}")
        elif gid == "FW-11":
            if m.key.endswith(".trace"):
                peak_refs.append(r["evidence_ref"])
            if m.key.endswith(".temp_min"):
                temp_targets.add(get_decimal(r["approved_limit"]))
    for r in (m.key.removesuffix(".trace") for m in METRICS["FW-11"] if m.key.endswith(".trace")):
        try:
            t_min = get_decimal(rows["FW-11", r+".temp_min"]["observation"])
            t_max = get_decimal(rows["FW-11", r+".temp_max"]["observation"])
        except ValueError:
            continue  # recorded as incomplete or invalid by one_metric
        if t_min > t_max:
            problems["FW-11"].append(f"{r}: observed minimum is higher than observed maximum")
    if len(temp_targets) > 1:
        problems["FW-11"].append("comparison uses different target temperatures")
    if len(peak_refs) != len(set(peak_refs)):
        problems["FW-11"].append("each repeated trial needs independently identifiable raw record (same file with distinct slices is allowed)")
    if mode not in {"MANUAL", "FIXED"}:
        problems["FW-DW"].append("choose and evidence MANUAL or FIXED; omitted branches do not imply approval")
    gates = {g.id: g for g in GATES}
    result = {}
    def visit(k, todo=()):
        if k in result:
            return
        require(k not in todo, "cyclic gate dependency")
        deps = []
        for child in gates[k].requires:
            visit(child, (*todo, k))
            if result[child]["state"] == HOLD:
                deps.append(child)
        issues = problems[k]
        result[k] = {"state": HOLD if issues or deps else REVIEW,
                     "incomplete_or_outside_allowance": issues, "requires_reviewable_first": deps}
    for g in gates:
        visit(g)
    return {k: result[k] for k in gates}


def verify_local_links():
    for file in HERE.glob("*.md"):
        for destination in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf-8")):
            link = urlsplit(destination)
            if not link.scheme and link.path:
                target = (file.parent / unquote(link.path)).resolve()
                require(target.is_relative_to(ROOT) and target.is_file(), f"broken link: {target.name}")


def self_test():
    src = list(data_rows())
    hold = survey_review(read_records(csv_text(EXPECTED, src)))
    require(len(hold) == len(GATES) and all(r["state"] == HOLD for r in hold.values()), "blank rows promoted")
    # Intentionally fictitious values, only for deterministic checker tests; never exported.
    def filled(mode):
        result = []
        for (gid, m), row in zip(specs(), src, strict=True):
            r = dict(row, observation="20", evidence_ref=f"SYNTHETIC::{gid}:{m.key}",
                     uncertainty="0.1", approved_limit={"GE": "0", "RANGE": "10..30"}.get(m.rule, "40"), requirement_ref="SYNTHETIC")
            if m.rule == "YES":
                r["observation"] = "YES"
            if m.key == "mode":
                r["observation"] = mode
            if (m in MODE and mode == "MANUAL") or (m in NONE_MODE and mode == "FIXED"):
                r.update(dict.fromkeys(EDIT, ""))
            result.append(r)
        return result

    def review(records):
        return survey_review(read_records(csv_text(EXPECTED, records)))

    for mode in ("MANUAL", "FIXED"):
        trial = filled(mode)
        require(all(r["state"] == REVIEW for r in review(trial).values()), f"{mode} test rejected")
    for gate, key, field, val, impacted in (
        ("FW-00", "rights", "observation", "NO", ("FW-00", "FW-11", "FW-WB")),
        ("FW-11", "A-solo-2.wait", "observation", "40", ("FW-11",)),
        ("FW-11", "K-peak-3.temp_min", "approved_limit", "2", ("FW-11",)),
        ("FW-11", "A-solo-2.flow", "observation", "30", ("FW-11",)),
        ("FW-11", "K-peak-3.temp_max", "observation", "15", ("FW-11",)),
        ("FW-DB", "fd_clearance", "observation", "-35", ("FW-DB", "FW-WB")),
        ("FW-DW", "pump_head_margin", "uncertainty", "-1", ("FW-DW",)),
        ("FW-X01", "clearance", "evidence_ref", "待测", ("FW-X01",)),
        ("FW-IP", "drop", "observation", "NaN", ("FW-IP",)),
    ):
        trial = filled("FIXED")
        r = next(x for x in trial if (x["gate"], x["field"]) == (gate, key))
        r[field] = val
        reduced = review(trial)
        require(all(reduced[k]["state"] == HOLD for k in impacted), f"regression did not hold: {gate}:{key}")
    for mode in ("missing", "duplicate", "mutated"):
        trial = filled("MANUAL")
        if mode == "missing":
            trial.pop()
        elif mode == "duplicate":
            trial.append(trial[0])
        else:
            trial[0]["unit"] = "mm"
        try:
            review(trial)
        except ValueError:
            continue
        raise ValueError(f"bad input accepted: {mode}")
    p, q = closest((0, 0, 0), (100, 0, 0), (50, -10, 19), (50, 10, 19))
    require(p == (50, 0, 0) and q == (50, 0, 19), "axis-interior-distance test failed")
    p, q = closest((0, 0, 0), (10, 0, 0), (3, 3, 0), (7, 3, 0))
    require(dist(p, q) == 3, "axis-parallel-distance test failed")
    print("F01 wet-service tests: 2 valid dry-run branches, blank HOLD, 9 hold controls, 3 malformed controls, 2 geometry controls.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="Replay/cross-check pinned sources and committed rows")
    mode.add_argument("--emit", type=Path, metavar="EMPTY_DIRECTORY", help="Write blank/model CSVs and the locator drawing to a new location")
    mode.add_argument("--self-test", action="store_true", help="Run in-memory controls; no fixture data are written")
    mode.add_argument("--check", type=Path, metavar="FIELD_RECORD", help="Read an edited copy; exit 2 on HOLD")
    parser.add_argument("--json", action="store_true", help="Detailed machine-readable report for --check")
    args = parser.parse_args()
    require(not args.json or args.check, "--json requires --check")
    if args.self_test:
        self_test()
        return 0
    if args.check:
        reviewed = survey_review(read_records(args.check.read_text(encoding="utf-8")))
        if args.json:
            print(json.dumps({"scope": "field data readiness only, no construction or procurement approval",
                              "gates": reviewed}, indent=2, ensure_ascii=False))
        else:
            for k, v in reviewed.items():
                print(f"{k}: {v['state']} "
                      f"({len(v['incomplete_or_outside_allowance'])} observations to verify; "
                      f"dependencies: {', '.join(v['requires_reviewable_first']) or 'none'})")
        return 2 if any(v["state"] == HOLD for v in reviewed.values()) else 0
    model, replay = check_sources()
    files = products(model, replay)
    if args.emit:
        args.emit.mkdir(parents=True, exist_ok=True)
        require(not any(args.emit.iterdir()), "--emit needs an empty directory")
        for name, contents in files.items():
            (args.emit / name).write_bytes(contents.encode("utf-8"))
    else:
        for name, contents in files.items():
            require((HERE / name).read_bytes() == contents.encode("utf-8"), f"F01 replay drift: {name}")
        verify_local_links()
        print(f"F01: {len(GATES)} HOLD gates, {len(list(specs()))} blank inputs, 5 model locator cards; pinned D01/W01 verified.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, csv.Error) as error:
        print(f"field: {error}", file=sys.stderr)
        raise SystemExit(3) from None
