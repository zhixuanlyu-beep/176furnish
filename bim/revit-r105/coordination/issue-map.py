"""Build the model QA map from the R10.5 millimetre coordinate source."""
import argparse, html, json
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("layout",type=Path)
p.add_argument("svg",type=Path)
a=p.parse_args()
d=json.loads(a.layout.read_text(encoding='utf-8'))
assert '10.5' in d['revision'], d['revision']
def center(b):
    return b[0]+b[2]/2,b[1]+b[3]/2
room_names = dict(Bedroom_A='主卧 A', Bath_A='主卫', Bedroom_B='儿童房 B', Study='家庭厅', Hall='过厅', Bath_Public='客卫', Kitchen='厨房', Living='客厅', C_Prep_Dining='备餐 / 餐厅', Bedroom_D='客房 D', Balcony_A='休闲阳台', Balcony_B='洗烘阳台')
points=[
    ('01',center(d['rooms']['Bath_A'][0]),'主卫净界','核净 1700 × 1400 mm；不用墙中线面积。'),
    ('02',center(d['openings']['A_door']['box']),'主卧门','检查东铰方向及实物五金，不沿用西铰假设。'),
    ('03',(-60,-60),'客／餐／过厅节点','源图有 120 × 120 mm 留白；不能自动补楼板。'),
    ('04',(4096,2784),'厨房／洗烘阳台节点','源图有 240 × 120 mm 留白；核对完成面。'),
    ('05',center(d['furniture']['fridge']['box']),'冰箱位','查把手、抽屉和机身前移后的动态净距。'),
    ('06',center(d['furniture']['tower']['box']),'蒸烤／微波高柜','检查叠放、散热、检修与热盘落台。'),
    ('07',center(d['furniture']['chair4_1']['box']),'餐椅与洗烘','拉椅状态单独验证携篮路线。'),
    ('08',center(d['openings']['bath_door']['box']),'客卫移门','查西侧停靠、门套净开及与唯一淋浴的衔接。'),
    ('09',center(d['furniture']['child_chair']['box']),'儿童椅收拢','原版椅座碰桌腿；C01 西移 20 mm。'),
]
def rect(b,f,s='none',w=0):
    x,y,a,h=b
    return f'<rect x="{x:.3f}" y="{-y-h:.3f}" width="{a:.3f}" height="{h:.3f}" fill="{f}" stroke="{s}" stroke-width="{w}"/>'
s=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1060" viewBox="0 0 1200 1060" role="img" aria-labelledby="t d">','<title id="t">176furnish · R10.5 Revit 核验定位</title><desc id="d">来自 R10.5 数值布局的二维核对点，不是施工图。</desc>','<rect width="1200" height="1060" fill="#f7f9fb"/>','<text x="36" y="48" font-size="28" font-weight="700">176furnish · R10.5 Revit 核验定位</text>','<text x="37" y="78" font-size="16" fill="#405166">布局数值投影 · X 东 / Y 北 · 概念模型，不是施工图</text>','<g transform="translate(274 637) scale(.050)" font-family="sans-serif">']
for k,boxes in d['rooms'].items():
    for b in boxes: s.append(rect(b, '#e9f0f4', '#a7b7c7',24))
for b in d['walls'].values(): s.append(rect(b,'#233b50'))
opens={'door':'#efc16f','double_glass_door':'#efc16f','window':'#79cbd6','bay_east':'#79cbd6','bay_south':'#79cbd6'}
for v in d['openings'].values():
    if v['kind'] in opens: s.append(rect(v['box'],opens[v['kind']]))
for k,v in d['furniture'].items():
    if 'box' in v and not (k.startswith('chair6') or k=='table6'): s.append(rect(v['box'],'#d5bd9d','#806b54',16))
for k,boxes in d['rooms'].items():
    for j,box in enumerate(boxes if k=='Hall' else boxes[:1]):
        x,y=center(box)
        s.append(f'<text x="{x}" y="{-y+65}" text-anchor="middle" font-size="226" fill="#18364e">{html.escape(room_names[k]+(str(j+1) if k=="Hall" else ""))}</text>')
for i,(x,y),_,_ in points:
    s.append(f'<circle cx="{x}" cy="{-y}" r="197" fill="#8c3129" stroke="white" stroke-width="32"/><text x="{x}" y="{-y+65}" text-anchor="middle" fill="white" font-weight="700" font-size="190">{i}</text>')
s+=['</g>','<g font-family="sans-serif"><text x="643" y="145" font-size="17" font-weight="700">N ↑</text><path d="M37 1025h100" stroke="#253e52" stroke-width="2"/><text x="145" y="1030" font-size="14">2 m</text>','<line x1="661" x2="661" y1="102" y2="1020" stroke="#c2ced8"/>']
for n,(i,pos,label,note) in enumerate(points):
    y=158+n*98
    s.append(f'<circle cx="709" cy="{y-6}" r="15" fill="#8c3129"/><text x="709" y="{y-1}" text-anchor="middle" fill="white" font-size="13">{i}</text><text x="739" y="{y}" font-size="20" font-weight="700">{html.escape(label)}</text><text x="739" y="{y+30}" font-size="15" fill="#405166">{html.escape(note)}</text>')
s.append('</g></svg>')
a.svg.write_text('\n'.join(s)+'\n',encoding='utf-8')
