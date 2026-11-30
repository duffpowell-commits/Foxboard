"""Generate a tiny original animated oven GLB for offline regression tests."""
import io
import json
import struct
from pathlib import Path
from PIL import Image

blob = bytearray()
gltf = dict(asset={'version': '2.0', 'generator': 'Foxboard synthetic oven fixture'}, scene=0,
            scenes=[{'nodes': [0]}], nodes=[], meshes=[], materials=[], textures=[], images=[],
            bufferViews=[], accessors=[], animations=[])


def view(data):
    offset = len(blob)
    blob.extend(data)
    blob.extend(b'\0' * (-len(blob) % 4))
    gltf['bufferViews'].append(dict(buffer=0, byteOffset=offset, byteLength=len(data)))
    return len(gltf['bufferViews']) - 1


def accessor(rows, kind, fmt='f', bounds=False):
    rows = [tuple(row) for row in rows]
    a = dict(bufferView=view(struct.pack('<' + fmt * sum(map(len, rows)), *(x for row in rows for x in row))),
             componentType=5126 if fmt == 'f' else 5123, count=len(rows), type=kind)
    if bounds:
        a.update(min=[min(col) for col in zip(*rows)], max=[max(col) for col in zip(*rows)])
    gltf['accessors'].append(a)
    return len(gltf['accessors']) - 1


for name, color in [('Enamel', (70, 78, 88)), ('Door glass', (36, 51, 68))]:
    stream = io.BytesIO()
    Image.new('RGB', (16, 8), color).save(stream, format='PNG')
    i = len(gltf['images'])
    gltf['images'].append(dict(bufferView=view(stream.getvalue()), mimeType='image/png'))
    gltf['textures'].append(dict(source=i))
    gltf['materials'].append(dict(name=name, pbrMetallicRoughness=dict(baseColorTexture={'index': i}, metallicFactor=.2, roughnessFactor=.75)))


def box(name, dims, mat):
    x, y, z = [d / 2 for d in dims]
    corners = [(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    faces = [(0,3,2,1),(4,5,6,7),(0,4,7,3),(1,2,6,5),(0,1,5,4),(3,7,6,2)]
    verts = [corners[i] for face in faces for i in face]
    uv = [(0,0),(1,0),(1,1),(0,1)] * 6
    indices = [(i+j,) for i in range(0,24,4) for j in (0,1,2,0,2,3)]
    gltf['meshes'].append(dict(name=name, primitives=[dict(attributes={'POSITION':accessor(verts,'VEC3',bounds=True),'TEXCOORD_0':accessor(uv,'VEC2')}, indices=accessor(indices,'SCALAR','H'), material=mat)]))


box('Oven cabinet', (1.4, 1.5, .9), 0)
box('Oven door', (1.25, .8, .12), 1)
gltf['nodes'] = [dict(name='Oven',children=[1,2]),dict(name='Cabinet',mesh=0),dict(name='Door hinge',translation=[0,-.65,.52],children=[3]),dict(name='Door',mesh=1,translation=[0,.4,0])]
times = accessor([(0,), (1,), (2,)],'SCALAR',bounds=True)
rot = accessor([(0,0,0,1),(.70710678,0,0,.70710678),(0,0,0,1)],'VEC4')
gltf['animations'] = [dict(name='Open and close', samplers=[dict(input=times,output=rot,interpolation='LINEAR')],channels=[dict(sampler=0,target=dict(node=2,path='rotation'))])]
gltf['buffers'] = [dict(byteLength=len(blob))]
meta = json.dumps(gltf,separators=(',',':')).encode()
meta += b' ' * (-len(meta)%4)
result = struct.pack('<III',0x46546c67,2,28+len(meta)+len(blob))+struct.pack('<II',len(meta),0x4e4f534a)+meta+struct.pack('<II',len(blob),0x004e4942)+blob
Path(__file__).with_name('animated-oven.glb').write_bytes(result)
