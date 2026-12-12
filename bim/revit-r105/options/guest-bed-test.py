"""Compare R10.5 guest-room bed coordination, optionally write an isolated design option."""
import argparse, json
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("layout",type=Path); p.add_argument("--option-output",type=Path)
a=p.parse_args()
d=json.loads(a.layout.read_text(encoding="utf-8"))
f=d["furniture"]
base=f["bedD"]["box"]
room,=d["rooms"]["Bedroom_D"]
assert base==[976,-5262,1500,2000] and room==[0,-6262,3976,3144]
shelf,wardrobe=f["D_bedside"]["box"],f["wardrobeD"]["box"]
assert shelf[:2]==[1040,-3258] and wardrobe[0]==3376
next_box=[938,-5310,base[2],base[3]]
def clear(b,e):
    x,y,w,h=b
    return dict(west_mm=x-room[0]-e,east_mm=wardrobe[0]-x-w-e,
                north_shelf_mm=shelf[1]-y-h-e,
                south_wall_mm=y-room[1]-e)
rows=[(label,e,clear(b,e)) for label,b in (("R10.5",base),("Option",next_box)) for e in (0,25,50,100)]
assert clear(base,0)==dict(west_mm=976,east_mm=900,north_shelf_mm=4,south_wall_mm=1000)
assert clear(next_box,25)==dict(west_mm=913,east_mm=913,north_shelf_mm=27,south_wall_mm=927)
print(json.dumps(rows,indent=2))
if a.option_output:
    if a.layout.resolve()==a.option_output.resolve() or a.option_output.exists():
        p.error("refusing to overwrite input or existing option")
    f["bedD"]["box"]=next_box
    d["revision"]=str(d["revision"])+" OPTION D only; NOT canonical"
    a.option_output.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
