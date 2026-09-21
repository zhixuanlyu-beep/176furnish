"""Component atlas and auditable coverage, generated from the current snapshot."""
import hashlib
import json
from collections import defaultdict
import xml.etree.ElementTree as ET
import plan2d as g
from projection import load_snapshot


def bounds(points, pad=80):
    xs, ys = zip(*points)
    return [min(xs)-pad, min(ys)-pad, max(xs)-min(xs)+2*pad, max(ys)-min(ys)+2*pad]


def drawings():
    snapshot = load_snapshot()
    groups = defaultdict(list)
    for c in snapshot['components']:
        if c['level']=='verification':
            continue
        key = c['assembly']
        if key not in g.F and key not in g.D['openings'] and key not in g.DOORS:
            key = '独立设备与辅助设施 · '+c['collections'][0]
        groups[key].append(c)
    items = []
    ordered = sorted(groups.items())
    for page in range(0,len(ordered),4):
        page_labels=[]
        q=g.Drawing('构件细节索引 '+str(page//4+1),
                    '当前模型毫米投影 · 左：平面；右：内视立面（朝向按柜体正面） · 虚线：内部／高位',height=1250)
        for row,(key,components) in enumerate(ordered[page:page+4]):
            y=135+row*245
            label=g.name(key)
            if key in g.D['openings']:
                label=g.name(key+'_leaf') if key+'_leaf' in g.LABELS else {'family_entry':'家庭厅子母门','A_window':'主卧南窗','B_bay':'儿童房飘窗','C_bay':'餐区飘窗','D_bay':'客房飘窗'}.get(key,key)
            q.p.append(q.text(45,y,label,18))
            page_labels.append(label)
            view='yz' if g.F.get(key,{}).get('front') in ('east','west') else 'xz'
            if key in g.D['openings']:
                b=g.D['openings'][key]['box'];view='yz' if b[3]>b[2] else 'xz'
            for column,field in enumerate(('polygon_mm','elevation_'+view+'_mm')):
                frame=[45+column*680,y+12,625,195]
                world=bounds([p for c in components for p in c[field]])
                pt,_,_=q.panel(world,frame)
                q.p.append(f'<g data-detail="true" data-world="{g.esc(json.dumps(world))}" data-frame="{g.esc(json.dumps(frame))}" data-assembly="{g.esc(key)}">')
                # Internal view is deliberately transparent; it is not a hidden-line exterior elevation.
                for c in sorted(components,key=lambda c:(c['z_max_mm'],c['name'])):
                    q.component(c,pt,c[field],view='xy' if column==0 else view,internal=c['category'] in ('internal_support','hardware_fixture'))
                q.p.append('</g>')
        q.notes(['每个构件均保留当前模型几何；平面重合的层板、挂杆和抽屉请对照右侧内视立面。',
                 '内部细虚线不是同时可见的实线；柜顶、高位框料不作满填遮挡。五金、产品安装与施工仍待核。'],y=1150)
        filename=f'70-detail-{page//4+1:02d}.svg';q.save(filename);items.append((filename,'构件细节 '+str(page//4+1)+' · '+'／'.join(page_labels)))
    q=g.Drawing('家庭厅子母玻璃门 · 正立面与开启平面对照')
    components=[c for c in snapshot['components'] if c['assembly']=='family_entry' or c['owner'] in ('family_entry_main_leaf','family_entry_secondary_leaf')]
    q.p.append(q.text(55,125,'关闭正立面 · 概念门高，未实测',20))
    cs=[c for c in components if c['category']!='architecture']
    pt,_,_=q.panel(bounds([p for c in cs for p in c['elevation_xz_mm']]),[55,150,600,600])
    world=bounds([p for c in cs for p in c['elevation_xz_mm']])
    q.p.append(f'<g data-detail="true" data-world="{g.esc(json.dumps(world))}" data-frame="[55,150,600,600]">')
    for c in sorted(cs,key=lambda c:(c['material']!='glass',c['name'])):
        q.component(c,pt,c['elevation_xz_mm'],view='xz')
    q.p.append('</g>')
    for n in ('family_entry_main_leaf','family_entry_secondary_leaf'):
        x,y,w,h=g.DOORS[n]['closed_box'];q.dim(pt((x,0)),pt((x+w,0)),f'{w:g}',25)
    x,y,w,h=g.D['openings']['family_entry']['box'];q.dim(pt((x,2200)),pt((x+w,2200)),f'门洞{w:g}',-25)
    q.p.append(q.text(730,125,'开启平面 · 实线全开／虚线关闭',20))
    q.plan([-2600,2500,1950,1550],[735,180,610,540],door_state='open',labels=False,detail=True)
    q.notes(['主扇875／副扇580；铰侧圆点、各自开启弧及框料独立表达；门洞1500保持。',
             '浅蓝为玻璃，深色为框线；顶部横框在平面只画轮廓，避免遮住玻璃。',
             '全开主扇限制浅柜南段操作；关闭取物或错时。框料、密封、五金安装仍待现场与产品确认。'])
    filename='34-family-door-elevation.svg';q.save(filename);items.append((filename,'家庭厅子母玻璃门正立面与开启平面'))
    return items


def coverage(items):
    snapshot=load_snapshot();seen=defaultdict(set)
    for filename,_ in items:
        for el in ET.parse(g.ROOT/'drawings/svg'/filename).getroot().iter():
            if el.get('data-component'):seen[el.get('data-component')].add(filename)
    rows=[]
    for c in snapshot['components']:
        destinations=sorted(seen[c['name']])
        assert destinations or c['reason'], 'Unaccounted component: '+c['name']
        rows.append({k:c[k] for k in ('name','owner','assembly','category','level','reason')} | {'drawings':destinations})
    result={'revision':g.D['revision'],'layout_sha256':snapshot['layout_sha256'],
            'snapshot_sha256':hashlib.sha256((g.ROOT/'model/projection_snapshot.json').read_bytes()).hexdigest(),
            'sources':{p:g.digest(g.ROOT/p) for p in ('scripts/plan2d.py','scripts/drawing_details.py','scripts/room_drawings.py','scripts/family_drawings.py')},
            'component_count':len(rows),'drawn_count':sum(bool(r['drawings']) for r in rows),
            'undocumented_omissions':[], 'components':rows,
            'limits':['按构件凸轮廓投影，非建筑剖切或精确消隐。','内视图虚线表达内部结构，不证明外部可见。','未建模的密封条与真实五金不凭旧图补造。']}
    g.dump(g.ROOT/'reports/detail_coverage.json',result)
    text='# 当前绘图细节覆盖\n\n'+f'共 {len(rows)} 个网格构件；{result["drawn_count"]} 个有图纸去向，其余逐项说明仅供核验原因。无静默遗漏。\n\n'
    text+='[历史差异清单](drawing-history.md) · [逐构件机器报告](../reports/detail_coverage.json)\n\n'
    text+='总图显示识别细节；局部图补充内部虚线与高位轮廓。70-detail 系列对照每组构件平面和内视立面。\n\n'
    text+='|图纸|用途|\n|---|---|\n'+''.join(f'|[{n}](../drawings/svg/{n})|{title}|\n' for n,title in items if n.startswith(('70-','34-')))
    (g.ROOT/'docs/detail-coverage.md').write_text(text,encoding='utf-8')
