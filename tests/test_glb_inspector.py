"""Mobile Chromium: inspect Forge and synthetic animated oven, export a copy."""
import hashlib
import json
import os
import struct
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
oven = root / 'tests/fixtures/animated-oven.glb'
forge = root / 'forge/mesh-results/forge-3d-smoke-e2d419f/model.glb'
original = hashlib.sha256(oven.read_bytes()).hexdigest()
forge_original = hashlib.sha256(forge.read_bytes()).hexdigest()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'), args=['--enable-unsafe-swiftshader','--use-angle=swiftshader'])
    page = browser.new_page(viewport={'width':390,'height':820},has_touch=True)
    local = os.environ.get('THREE_TEST_ROOT')
    if local:
        prefix = 'https://cdn.jsdelivr.net/npm/three@0.180.0/'
        page.route(prefix+'**',lambda r:r.fulfill(path=Path(local)/r.request.url.removeprefix(prefix),content_type='text/javascript',headers={'Access-Control-Allow-Origin':'*'}))
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(os.environ.get('APP_URL') or (root/'index.html').as_uri())
    page.locator('#tAI').click()
    page.get_by_role('button',name='3D Texture Studio').click()
    page.get_by_label('Open GLB').set_input_files(forge)
    page.get_by_text('model · 1 material',exact=True).wait_for()
    page.get_by_text('GLB inspector',exact=True).tap()
    snapshot=page.evaluate('Foxboard.inspectGLB()')
    assert snapshot['triangleCount'] > 0 and snapshot['materials'] and not snapshot['animations'], snapshot
    if os.environ.get('FORGE_INSPECTOR_SCREENSHOT'):
        page.locator('details:has(summary:text-is("GLB inspector"))').scroll_into_view_if_needed()
        page.screenshot(path=os.environ['FORGE_INSPECTOR_SCREENSHOT'])
    page.get_by_label('Open GLB').set_input_files(oven)
    page.get_by_text('animated-oven · 2 materials',exact=True).wait_for()
    snapshot=page.evaluate('Foxboard.inspectGLB()')
    assert snapshot['triangleCount']==24, snapshot
    assert {m['name'] for m in snapshot['meshes']}=={'Cabinet','Door'}, snapshot
    assert {m['name'] for m in snapshot['materials']}=={'Enamel','Door glass'}, snapshot
    assert all(m['textures'][0]['width']==16 and m['textures'][0]['height']==8 for m in snapshot['materials']), snapshot
    assert snapshot['animations']==[{'name':'Open and close','duration':2,'tracks':1}], snapshot
    page.get_by_text('Open and close',exact=False).wait_for()
    if os.environ.get('INSPECTOR_SCREENSHOT'):
        page.locator('details:has(summary:text-is("GLB inspector"))').scroll_into_view_if_needed()
        page.screenshot(path=os.environ['INSPECTOR_SCREENSHOT'])
    with page.expect_download() as event:
        page.get_by_role('button',name='Export textured GLB').click()
    data=event.value.path().read_bytes()
    out=json.loads(data[20:20+struct.unpack_from('<I',data,12)[0]])
    assert out['animations'][0]['name']=='Open and close'
    nodes={n.get('name'):n for n in out['nodes']}
    assert {'Oven','Cabinet','Door_hinge','Door'}.issubset(nodes),nodes
    assert all('TEXCOORD_0' in prim['attributes'] for mesh in out['meshes'] for prim in mesh['primitives'])
    assert len(out['materials'])==2
    source_data=oven.read_bytes()
    source=json.loads(source_data[20:20+struct.unpack_from('<I',source_data,12)[0]])
    def values(raw, doc, idx):
        a=doc['accessors'][idx]; v=doc['bufferViews'][a['bufferView']]
        start=28+struct.unpack_from('<I',raw,12)[0]+v.get('byteOffset',0)+a.get('byteOffset',0)
        width={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
        fmt={5123:'H',5125:'I',5126:'f'}[a['componentType']]
        stride=v.get('byteStride',struct.calcsize('<'+fmt*width))
        return [tuple(round(x,5) for x in struct.unpack_from('<'+fmt*width, raw,start+i*stride)) for i in range(a['count'])]
    for before, after in zip(source['meshes'],out['meshes']):
        for attr in ['POSITION','TEXCOORD_0']:
            assert values(source_data,source,before['primitives'][0]['attributes'][attr])==values(data,out,after['primitives'][0]['attributes'][attr]),attr
    assert out['animations'][0]['channels'][0]['target']['path']=='rotation'
    assert nodes['Door_hinge']['children']==[next(i for i,n in enumerate(out['nodes']) if n.get('name')=='Door')]
    assert {m['name'] for m in out['materials']}=={'Enamel','Door glass'}
    if os.environ.get('OVEN_EXPORT'):
        Path(os.environ['OVEN_EXPORT']).write_bytes(data)
    assert hashlib.sha256(oven.read_bytes()).hexdigest()==original
    assert hashlib.sha256(forge.read_bytes()).hexdigest()==forge_original
    assert not errors,errors
    browser.close()
print('PASS read-only GLB inspection, Forge and animated oven roundtrip')
