from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread
import hashlib,json,os,tempfile
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
out=Path(os.environ.get('REFERENCE_EVIDENCE',tempfile.mkdtemp()))
out.mkdir(parents=True,exist_ok=True)
server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(root)))
Thread(target=server.serve_forever,daemon=True).start()
files={v:root/'tests/fixtures/reference'/f'{v}.png' for v in ('Front','Side','Back')}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
original={v:digest(p) for v,p in files.items()}
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
 for width,height in [(360,640),(390,844)]:
  page=browser.new_page(viewport=dict(width=width,height=height),has_touch=True,is_mobile=True)
  page.route('https://**',lambda route:route.abort())
  route=os.environ.get('REFERENCE_ROUTE','index.html')
  page.goto(f'http://127.0.0.1:{server.server_port}/{route}')
  page.wait_for_function('typeof Foxboard !== "undefined"')
  before=page.evaluate('Foxboard.doc()')
  page.locator('#bMenu').tap();page.get_by_role('button',name='Character references').tap()
  for v,path in files.items():
   page.get_by_role('button',name=v,exact=True).tap()
   with page.expect_file_chooser() as chooser:page.get_by_label('Load '+v.lower()).tap()
   chooser.value.set_files(path)
   page.get_by_text(v+' reference loaded.').wait_for()
  page.get_by_role('button',name='Front',exact=True).tap()
  canvas=page.locator('#referenceWorkbench canvas')
  def pixels():return canvas.evaluate("el=>el.toDataURL()")
  front=pixels();page.get_by_label('Silhouette').select_option('Side');ghost=pixels();assert ghost!=front
  slider=page.locator('#referenceWorkbench').get_by_role('slider');slider.focus();slider.press('Home');assert pixels()==front
  slider.press('End');assert pixels()!=ghost
  # The flat background of the opaque side fixture must not obscure the frame.
  assert canvas.evaluate("el=>[...el.getContext('2d').getImageData(150,65,1,1).data].slice(0,3)")==[27,40,50]
  slider.press('Home');slider.press('PageUp');slider.press('PageUp');slider.press('PageUp');slider.press('PageUp')
  page.get_by_label('Guides').tap();no_guides=pixels();page.get_by_label('Guides').tap();assert pixels()!=no_guides
  assert page.evaluate('document.documentElement.scrollWidth===innerWidth')
  page.wait_for_function("performance.now()>3200 && !document.querySelector('#toast').classList.contains('show')")
  page.screenshot(path=str(out/f'overlay-{width}.png'),full_page=True)
  with page.expect_download() as ev:page.get_by_role('button',name='Export metadata').tap()
  md=json.loads(ev.value.path().read_text());assert md['schemaVersion']==1 and md['revision']>=3 and md['frame']['anchor']=='bottom-center'
  assert {v:item['sha256'] for v,item in md['views'].items()}==original
  (out/'fixture-metadata.json').write_text(json.dumps(md,indent=2))
  page.get_by_label('Silhouette').select_option('');page.get_by_role('button',name='Back',exact=True).tap()
  page.screenshot(path=str(out/f'back-{width}.png'),full_page=True)
  page.locator('#shClose').tap()
  page.evaluate('Foxboard.referenceWorkbench()')
  assert page.get_by_text('Back.png',exact=True).is_visible()
  assert page.evaluate('Foxboard.doc()')==before
  page.close();print(f'PASS {width}x{height}: three touch imports, fixed frame, alpha/background silhouette, opacity endpoints, guide toggle, metadata hashes')
 browser.close()
assert {v:digest(path) for v,path in files.items()}==original
server.shutdown()
