#!/usr/bin/env python3
"""Read-only source witness for the R10.5 desk / chair clash using native GLB triangle positions."""
import argparse
from pathlib import Path
from hashlib import sha256
import json
import struct
import math

import numpy as np
import shapely as g

GLB_SHA='618912acdd721b10758a8fad1fe5aef0563ad6e55ac78f46f5b3726138760350'
SNAP_SHA='d954fcc776f8794b56881b5de83d9da89f7b5ad35b36633b2d6dc8c21b6bb878'
NAMES=('child_desk_leg3','child_chair_seat')
# One witness near the mid-plane of the seat, not an estimate of contact volume.
POINT=np.array([3871.,3354.,350.])


def triangles(blob):
    version,length,chunk_n,tag=struct.unpack_from('<3I4s',blob,4)
    if blob[:4]!=b'glTF' or version!=2 or length!=len(blob) or tag!=b'JSON':
        raise ValueError("unexpected GLB")
    j=json.loads(blob[20:20+chunk_n])
    if blob[24+chunk_n:28+chunk_n]!=b'BIN\0':raise ValueError('missing binary chunk')
    offsets=28+chunk_n
    def values(idx):
        a=j['accessors'][idx]; v=j['bufferViews'][a['bufferView']]
        if v['buffer']!=0 or 'byteStride' in v or 'sparse' in a:raise ValueError('unexpected strided layout')
        k={'SCALAR':1,'VEC3':3}[a['type']]
        dtype={5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']]
        pos=offsets+v.get('byteOffset',0)+a.get('byteOffset',0)
        return np.frombuffer(blob,dtype=dtype,count=a['count']*k,offset=pos).reshape(-1,k)
    for i,n in enumerate(j['nodes']):
        if n.get('name') not in NAMES: continue
        if i not in j['scenes'][j['scene']]['nodes'] or any(k in n for k in ['matrix','scale','rotation','skin']):
            raise ValueError('unexpected parent or transform')
        p, = j['meshes'][n['mesh']]['primitives']
        if p.get('mode',4)!=4:raise ValueError('expected triangles')
        verts=values(p['attributes']['POSITION']).astype(float)+np.asarray(n['translation'])
        # GLB Y-up, Z towards south; layout uses north +Y and up +Z. Units mm.
        verts=verts[:,[0,2,1]] * [1000,-1000,1000]
        indices=values(p['indices']).reshape(-1,3)
        yield n['name'], verts[indices]


def witness(tris):
    """Solid-angle winding number (unitless), plus minimum face-plane slack for convex meshes."""
    q=tris-POINT
    a,b,c=q.transpose(1,0,2)
    la,lb,lc=np.linalg.norm(q,axis=2).T
    dot=lambda u,v:np.einsum('ij,ij->i',u,v)
    num=dot(a,np.cross(b,c))
    den=la*lb*lc+dot(a,b)*lc+dot(b,c)*la+dot(c,a)*lb
    w=(2*np.arctan2(num,den)).sum()/(4*math.pi)
    normals=np.cross(b-a,c-a)
    length=np.linalg.norm(normals,axis=1)
    if min(length)<=1e-10:raise ValueError('degenerate face')
    outward=normals/length[:,None]
    plane=dot(a,outward)
    # Positive slack at *every* outward-oriented triangle plane is a second witness.
    return dict(triangles=len(tris),winding=round(float(w),8),
                min_face_plane_slack_mm=round(float(plane.min()),4),
                interior=bool(abs(abs(w)-1)<1e-6 and plane.min()>0.001))


def run(root):
    glb=(root/'model/whole_home_R10.5.glb').read_bytes()
    if sha256(glb).hexdigest()!=GLB_SHA: raise ValueError('unexpected GLB; check pinned revision')
    raw=(root/'model/projection_snapshot.json').read_bytes()
    candidates=(raw,raw.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'))
    if SNAP_SHA not in [sha256(b).hexdigest() for b in candidates]:
        raise ValueError('unexpected source projection snapshot')
    records={o['name']:o for o in json.loads(raw)['components'] if o['name'] in NAMES}
    areas={}
    for key in ['polygon_mm','elevation_xz_mm','elevation_yz_mm']:
        a,b=[g.Polygon(records[k][key]) for k in NAMES]
        areas[key]=round(a.intersection(b).area,6)
    details={k:witness(tris) for k,tris in triangles(glb)}
    return dict(glb_sha256=GLB_SHA,projection_sha256=SNAP_SHA,
                projected_intersection_mm2=areas,world_point_mm=POINT.tolist(),
                original_member_tests=details,
                shared_interior_point_found=set(details)==set(NAMES) and all(v['interior'] for v in details.values()),
                note='The GLB has rounded geometry. The IFC rectangular intersection volume must not be assigned to this GLB.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    data=run(parser.parse_args().source)
    print(json.dumps(data,ensure_ascii=False,indent=2))
    raise SystemExit(0 if data['shared_interior_point_found'] else 1)
