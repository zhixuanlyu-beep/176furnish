"""Regenerate the local coordinates DXF and its 1:50 A3 review sheet."""
import math,os
from light import DX,SV,layer,xyz,require
import ezdxf
from ezdxf.enums import TextEntityAlignment
from xml.sax.saxutils import escape

def draw(d,rs):
    doc=ezdxf.new('R2010',units=4)
    m=doc.modelspace()
    for name,col in [('R105-WALL',8),('R105-FIT',9),('R105-AC',6),('L06-TOP',4),('L06-MIR',5),('L06-LOCAL',3),('L06-CHECK',1),('L06-ID-TOP',7),('L06-ID-LOCAL',7),('L06-ID-MIR',7)]:
        doc.layers.add(name,color=col)
    doc.header['$INSBASE']=(0,0,0)
    doc.header['$MEASUREMENT']=1
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="420mm" viewBox="0 0 1485 2100">','<rect x="0" y="0" width="1485" height="2100" fill="#fff"/>']
    add=svg.append
    def rect(x,y,w,h,c,st="none",s=1,r=0):
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}" stroke="{st}" stroke-width="{s}"/>')
    def line(x,y,u,v,col,w=1):
        add(f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="{col}" stroke-width="{w}"/>')
    def text(x,y,t,size=15,col='#193248',wt=400,anchor='start'):
        add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{col}" font-family="DejaVu Sans, Noto Sans CJK SC, sans-serif" font-weight="{wt}" text-anchor="{anchor}">{escape(t)}</text>')
    def circ(x,y,r,c,st='none',sw=1):
        add(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}" stroke="{st}" stroke-width="{sw}"/>')
    def sx(x):return round(620+x/10,4)
    def sy(y):return round(1180-y/10,4)
    def cad_rect(box,layer):
        x,y,w,h=box
        m.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={'layer':layer})
    dark='#18354a'; faded='#526c77';orange='#be4b1a';teal='#006760';navy='#174f8f'
    colors={'TOP':navy,'MIR':'#7e4899','LOCAL':teal}
    text(64,47,'176FURNISH    /    R10.5   +   L06',18,teal,700)
    text(62,98,'无主灯点位校核图',39,dark,700)
    text(1422,48,'灯光对位   /   EL–01',18,dark,700,'end')
    text(1422,87,'12 区   ·   32 个调光组   ·   67 个光学参考点',20,dark,400,'end')
    line(64,121,1421,121,'#b1c3c8',2)
    for name,blocks in d['rooms'].items():
        for x,y,w,h in blocks:rect(sx(x),sy(y+h),w/10,h/10,'#f8fafb')
    for box in d['fit_xy'].values():
        cad_rect(box,'R105-FIT');x,y,w,h=box
        rect(sx(x),sy(y+h),w/10,h/10,'#eef2f4','#cfdbdf',1.2)
    for box in d['walls'].values():
        cad_rect(box,'R105-WALL');x,y,w,h=box
        rect(sx(x),sy(y+h),w/10,h/10,'#80929b')
    for name,box in d['ac_xy'].items():
        x,y,w,h=box; cad_rect(box,'R105-AC')
        rect(sx(x),sy(y+h),w/10,h/10,'#f7e8da','#cf8959',1.3)
    cad_rect(d['cabinet_xy'],'R105-FIT')
    x,y,w,h=d['cabinet_xy'];rect(sx(x),sy(y+h),w/10,h/10,'#bacbd2')
    for i,(lay,ln) in enumerate([('TOP','44   顶侧参考点'),('LOCAL','19   局部参考点'),('MIR','4   镜前参考点')]):
        x=72;y=231+37*i
        circ(x+3,y-6,7,colors[lay]);text(x+24,y,ln,18,dark,600)
    circ(75,336,7,'#fff',faded,2.2);text(96,342,'空心：本场景关闭',17,faded)
    circ(75,374,10,'none',orange,2);text(96,380,'橙圈：需联合复核',17,faded)
    rect(65,404,20,15,'#f7e8da','#cf8959',1.2);text(96,418,'空调平面投影',17,faded)
    text(75,503,'N',18,dark,700,'middle')
    line(75,521,75,606,dark,2)
    add('<path d="M 75 513 L 65 542 L 75 536 L 85 542 Z" fill="#18354a"/>')
    text(116,598,'北',17,dark)
    for k,v in [('BM2-01',95),('D-03',125),('BT-02',110),('FT-02',110)]:
        x,y,z=xyz(rs[k])
        a,b=95,95
        m.add_lwpolyline([(x-a,y),(x,y+b),(x+a,y),(x,y-b)],close=True,dxfattribs={'layer':'L06-CHECK'})
        circ(sx(x),sy(y),11.7,'none',orange,2.1)
    # Coordinate tags are chosen to avoid overprinting neighbours. Symbol sizes
    # and ID text are for annotation only, not cut-out or luminous aperture sizes.
    centers={k:(sx(xyz(q)[0]),sy(xyz(q)[1])) for k,q in rs.items()}
    labels=[]
    anchor_override={'A-05':'b','AR1-01':'r','AR2-01':'l','BR-01':'r','BM2-01':'b','BN2-01':'b','BP-02':'t','BM2-02':'r','BP-01':'l','BT-02':'l','BT-01':'t','LR-01':'r','L-01':'l','LB-02':'r','LT-01':'l','CI-02':'t','CI-01':'t','C-02':'b','C-01':'b','CT-01':'t','CT-02':'t','D-03':'t','F-04':'t','FT-02':'l','AN-01':'r','BM1-01':'l','BM1-02':'r','D-02':'b','DR-01':'t','BS-01':'l'}
    for k in sorted(rs,key=lambda k:(k not in anchor_override,-len(k),k)):
        q=rs[k];x,y,z=xyz(q);u,v=centers[k];group=layer(k,q)
        col=colors[group]
        layer_name='L06-'+group;tag_layer='L06-ID-'+group
        m.add_circle((x,y),38,dxfattribs={'layer':layer_name})
        live=float(q['L06_逐灯模型场景lm'])>0
        if live:
            for i,j in [(1,0),(0,1)]:
                m.add_line((x-23*i,y-23*j),(x+23*i,y+23*j),dxfattribs={'layer':layer_name})
        add(f'<g data-key="{k}">')
        circ(u,v,3.6 if k in ("LR-01","L-01","LT-01","LB-02") else 5.4,col if live else '#fff',col,2.15)
        w=len(k)*8.55+5;h=19
        gap=15 if k in ('BM2-01','D-03','BT-02','FT-02') else 9
        offsets={'t':(0,-gap-h/2),'b':(0,gap+h/2),'l':(-w/2-gap,0),'r':(w/2+gap,0),'tr':(w/2+2,-gap-h/2),'bl':(-w/2-2,gap+h/2),'br':(w/2+2,gap+h/2),'tl':(-w/2-2,-gap-h/2)}
        selected=None
        for name in [anchor_override.get(k,'t'),*offsets]:
            i,j=offsets[name]
            tx,ty=u+i,v+j
            if any(abs(tx-a)<(w+r)/2+3 and abs(ty-b)<h+2 for a,b,r in labels):continue
            if any(abs(tx-a)<w/2+8 and abs(ty-b)<h/2+8 for s,(a,b) in centers.items() if s!=k):continue
            selected=tx,ty;break
        require(selected,'Cannot place '+k)
        tx,ty=selected;labels.append((tx,ty,w))
        m.add_text(k,dxfattribs={'layer':tag_layer,'height':99.0,'width':.86}).set_placement(((tx-620)*10,(1180-ty)*10),align=TextEntityAlignment.MIDDLE_CENTER)
        rect(tx-w/2,ty-h/2,w,h,'#fff',r=3)
        text(tx,ty+4.8,k,14.3,col,700,'middle');add('</g>')
    line(65,1867,1420,1867,'#b1c3c8',2)
    text(65,1905,'01   公卫南侧镜灯  /  BM2-01',21,orange,700)
    text(65,1941,'72 mm 参考发光面越过南墙 6 mm。保留中心线，',17,dark)
    text(65,1970,'先核总宽 40 mm 的样件，两侧投影名义各余 10 mm。',17,dark)
    text(748,1905,'02   先查高度，再判定碰撞',21,orange,700)
    text(748,1941,'D-03、BT-02、FT-02 的光学圆盘与空调投影重叠。',17,dark)
    text(748,1970,'需核实际机身、检修口、灯体和安装标高，不能据此移灯。',17,dark)
    text(65,2045,'A3 原尺寸 1:50   ·   坐标 mm   ·   示意符号不代表灯体尺寸、开孔或采购数量',16,faded)
    for i in range(4):rect(1165+i*50,2027,50,8,dark if i%2==0 else '#cad5da')
    text(1165,2058,'0',14,faded,400,'middle');text(1265,2058,'1',14,faded,400,'middle');text(1365,2058,'2 m',14,faded,400,'middle')
    svg.append('</svg>');SV.write_text('\n'.join(svg),encoding='utf8')
    doc.set_modelspace_vport(17750,center=(1150,1810))
    doc.saveas(DX)
    a=ezdxf.readfile(DX).audit()
    require(not a.errors and not a.fixes,'DXF parse or audit error')
