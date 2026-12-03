"""Mobile inspector, malformed file rejection and legacy canvas regression."""
import hashlib, json, os, pathlib, struct, tempfile, zlib
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]
def fixture():
    # Original generic textured triangle, one joint, and a one-second translation.
    j={"asset":{"version":"2.0"},"bufferViews":[],"accessors":[]}
    b=bytearray()
    def view(data):
        b.extend(bytes(-len(b)%4))
        j["bufferViews"].append({"buffer":0,"byteOffset":len(b),"byteLength":len(data)})
        b.extend(data)
        return len(j["bufferViews"])-1
    def accessor(data,component,count,kind,**extra):
        j["accessors"].append({"bufferView":view(data),"componentType":component,"count":count,"type":kind,**extra})
        return len(j["accessors"])-1
    pos=accessor(struct.pack('<9f',0,0,0,1,0,0,0,1,0),5126,3,"VEC3",min=[0,0,0],max=[1,1,0])
    uv=accessor(struct.pack('<6f',0,0,1,0,0,1),5126,3,"VEC2")
    joints=accessor(bytes(12),5121,3,"VEC4")
    weights=accessor(struct.pack('<12f',*([1,0,0,0]*3)),5126,3,"VEC4")
    bind=accessor(struct.pack('<16f',*[int(i%5==0) for i in range(16)]),5126,1,"MAT4")
    time=accessor(struct.pack('<2f',0,1),5126,2,"SCALAR",min=[0],max=[1])
    move=accessor(struct.pack('<6f',0,0,0,0,1,0),5126,2,"VEC3")
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',2048,1024,8,6,0,0,0))
    png+=chunk(b'IDAT',zlib.compress((b'\0'+b'\x28\x90\xb0\xff'*2048)*1024))+chunk(b'IEND',b'')
    j.update(meshes=[{"primitives":[{"attributes":{"POSITION":pos,"TEXCOORD_0":uv,"JOINTS_0":joints,"WEIGHTS_0":weights},"material":0}]}],
        materials=[{"pbrMetallicRoughness":{"baseColorTexture":{"index":0}}}],textures=[{"source":0}],
        images=[{"bufferView":view(png),"mimeType":"image/png"}],nodes=[{"mesh":0,"skin":0},{"name":"Generic joint"}],
        skins=[{"name":"Generic rig","joints":[1],"skeleton":1,"inverseBindMatrices":bind}],
        animations=[{"name":"Generic move","channels":[{"sampler":0,"target":{"node":1,"path":"translation"}}],"samplers":[{"input":time,"output":move}]}],
        scenes=[{"nodes":[0,1]}],scene=0)
    b.extend(bytes(-len(b)%4))
    j["buffers"]=[{"byteLength":len(b)}]
    data=json.dumps(j).encode(); data+=b' '*(-len(data)%4)
    return struct.pack('<III',0x46546c67,2,28+len(data)+len(b))+struct.pack('<II',len(data),0x4e4f534a)+data+struct.pack('<II',len(b),0x004e4942)+b

engine=os.environ.get('BROWSER','chromium')
def shot(page,state):
    if os.environ.get('SHOT_DIR'):
        directory=pathlib.Path(os.environ['SHOT_DIR']); directory.mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(directory/f'glb-{engine}-{state}.png'),animations='disabled')

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    model=pathlib.Path(tmp)/'generic-rig.glb'; model.write_bytes(fixture())
    bad=pathlib.Path(tmp)/'bad.glb'; bad.write_bytes(b'wrong')
    digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    original=[digest(model),digest(bad)]
    browser=getattr(p,engine).launch(**({'executable_path':os.environ['BROWSER_EXECUTABLE']} if os.environ.get('BROWSER_EXECUTABLE') else {}))
    page=browser.new_page(viewport={'width':390,'height':820},has_touch=True)
    page.route('https://fonts.googleapis.com/**', lambda route:route.abort())
    page.goto(os.environ.get('FOXBOARD_TEST_URL',(ROOT/'index.html').as_uri()))
    before=page.evaluate('Foxboard.doc()')
    page.click('#bMenu')
    page.get_by_role('button',name='GLB inspector').click()
    field=page.get_by_label('Choose GLB file')
    field.set_input_files(str(model))
    page.get_by_text('1 triangles',exact=False).first.wait_for()
    assert page.get_by_text('1 skins · 1 unique joints · 1 animations · 1 channels').is_visible()
    assert page.get_by_text('Generic move: 1 channels · 1.00 s (metadata)').is_visible()
    assert page.get_by_text('Mobile optimization preview (estimate only)').is_visible()
    assert field.bounding_box()['height']>=44
    assert field.evaluate("e=>parseFloat(getComputedStyle(e,'::file-selector-button').minHeight)")>=44
    page.get_by_label('Texture size target').select_option('512')
    assert page.get_by_text('Image 1: 2048 × 1024 → 512 × 256').count()==1
    assert page.evaluate('Foxboard.doc()')==before
    assert page.evaluate('document.querySelector("#shBody").scrollWidth <= document.querySelector("#shBody").clientWidth')
    page.locator('#shBody').evaluate('e=>e.scrollTop=0')
    shot(page,'top')
    assert page.locator('#shBody').evaluate('e=>e.scrollHeight>e.clientHeight')
    page.locator('#shBody').evaluate('e=>e.scrollTop=e.scrollHeight')
    shot(page,'bottom')
    field.set_input_files(str(bad))
    page.get_by_text('GLB: truncated header').wait_for()
    shot(page,'malformed')
    assert [digest(model),digest(bad)]==original
    assert page.evaluate('Foxboard.doc()')==before
    page.click('#shClose')
    page.evaluate("Foxboard.add('rect',{x:0,y:0,w:20,h:20})")
    assert len(page.evaluate('Foxboard.list()'))==1
    page.click('#bExport')
    assert page.get_by_text('Save image',exact=False).first.is_visible()
    browser.close()
print('GLB PHONE PASS')
