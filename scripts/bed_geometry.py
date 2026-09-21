"""Cardinal bed parts in layout units; shared by study and Blender."""
def local_box(b, head, q):
    x,y,w,d=b
    u,v,a,c=q
    if head=='north': return [x+u,y+v,a,c]
    if head=='south': return [x+w-u-a,y+d-v-c,a,c]
    if head=='east': return [x+v,y+d-u-a,c,a]
    if head=='west': return [x+w-v-c,y+u,c,a]
    raise ValueError(head)

def parts(b, head='north'):
    w,d=b[2:] if head in ('north','south') else b[2:][::-1]
    return { 'headboard':local_box(b,head,[0,d-80,w,80]),
             'cover':local_box(b,head,[0,0,w,d*.65]),
             'pillow0':local_box(b,head,[80,d-480,w/2-120,360]),
             'pillow1':local_box(b,head,[80+w/2,d-480,w/2-120,360]) }
