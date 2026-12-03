"""Mobile inspector, malformed file rejection and legacy canvas regression."""
import json, os, pathlib, struct
from playwright.sync_api import sync_playwright
ROOT=pathlib.Path(__file__).resolve().parents[1]
def fixture():
    j=json.dumps({"asset":{"version":"2.0"},"buffers":[{"byteLength":36}],"bufferViews":[{"buffer":0,"byteLength":36}],"accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","min":[0,0,0],"max":[1,1,0]}],"meshes":[{"primitives":[{"attributes":{"POSITION":0}}]}],"nodes":[{"mesh":0}],"scenes":[{"nodes":[0]}],"scene":0}).encode()
    j+=b' '*(-len(j)%4)
    b=struct.pack('<9f',0,0,0,1,0,0,0,1,0)
    return struct.pack('<III',0x46546c67,2,28+len(j)+len(b))+struct.pack('<II',len(j),0x4e4f534a)+j+struct.pack('<II',len(b),0x004e4942)+b
with sync_playwright() as p:
    browser=getattr(p,os.environ.get('BROWSER','chromium')).launch()
    page=browser.new_page(viewport={'width':390,'height':820},has_touch=True)
    page.route('https://fonts.googleapis.com/**', lambda route:route.abort())
    page.goto((ROOT/'index.html').as_uri())
    before=page.evaluate('Foxboard.doc()')
    page.click('#bMenu')
    page.get_by_role('button',name='GLB inspector').click()
    field=page.get_by_label('Choose GLB file')
    field.set_input_files({'name':'triangle.glb','mimeType':'model/gltf-binary','buffer':fixture()})
    page.get_by_text('1 triangles',exact=False).first.wait_for()
    assert page.get_by_text('Mobile optimization preview (estimate only)').is_visible()
    page.get_by_label('Texture size target').select_option('512')
    assert page.evaluate('Foxboard.doc()')==before
    assert page.evaluate('document.querySelector("#shBody").scrollWidth <= document.querySelector("#shBody").clientWidth')
    if os.environ.get('SHOT_DIR'):
        pathlib.Path(os.environ['SHOT_DIR']).mkdir(parents=True,exist_ok=True)
        page.screenshot(path=str(pathlib.Path(os.environ['SHOT_DIR'])/('glb-'+os.environ.get('BROWSER','chromium')+'.png')))
    field.set_input_files({'name':'bad.glb','mimeType':'model/gltf-binary','buffer':b'wrong'})
    page.get_by_text('GLB: truncated header').wait_for()
    page.click('#shClose')
    page.evaluate("Foxboard.add('rect',{x:0,y:0,w:20,h:20})")
    assert len(page.evaluate('Foxboard.list()'))==1
    page.click('#bExport')
    assert page.get_by_text('Save image',exact=False).first.is_visible()
    browser.close()
print('GLB PHONE PASS')
