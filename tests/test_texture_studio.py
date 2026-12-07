"""Round-trip an original two-triangle UV quad using mobile Chromium touch."""
import hashlib
import io
import json
import os
import struct
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
model = root / "tests/fixtures/uv-quad.glb"
app = os.environ.get("APP_URL") or (root / "index.html").as_uri()



def png(color):
    data = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(data, "PNG")
    return {"name": "channel.png", "mimeType": "image/png", "buffer": data.getvalue()}


with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.environ.get("CHROMIUM_PATH"),
        args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
    )
    page = browser.new_page(viewport={"width": int(os.environ.get("TEXTURE_WIDTH", "390")), "height": 820}, has_touch=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.route("https://**", lambda route: route.abort())
    original = model.read_bytes()
    page.goto(app)
    page.wait_for_function("typeof window.Foxboard !== 'undefined'")
    document_before = page.evaluate("Foxboard.doc()")
    page.locator("#tAI").tap()
    page.get_by_role("button", name="3D Texture Studio").tap()
    page.get_by_text("Open a GLB to start texturing.").wait_for()
    page.get_by_label("Open GLB").set_input_files(model)
    page.get_by_text("uv-quad · 1 material", exact=True).wait_for()
    page.get_by_label("Preview lighting").select_option("warm")
    page.get_by_label("Import texture").set_input_files(png((180, 90, 45)))
    page.get_by_text("Applied Base color").wait_for()
    page.get_by_role("button", name="Bake relief normal").tap()
    page.get_by_text("Baked a normal map from base-color brightness.").wait_for()
    page.get_by_label("Texture map").select_option("roughnessMap")
    page.get_by_label("Import texture").set_input_files(png((100, 100, 100)))
    page.get_by_text("Applied Roughness").wait_for()
    page.get_by_label("Texture map").select_option("normalMap")
    page.get_by_label("Import texture").set_input_files(png((128, 128, 255)))
    page.get_by_text("Applied Normal").wait_for()
    page.get_by_label("Interaction").select_option("paint")
    preview = page.get_by_label("Interactive 3D model preview")
    box = preview.bounding_box()
    painted = False
    for y in (0.5, 0.35, 0.65):
        preview.tap(position={"x": box["width"] / 2, "y": box["height"] * y})
        if page.get_by_role("button", name="Undo stroke").is_enabled():
            painted = True
            break
    assert page.locator("#shBody").evaluate("e=>e.scrollWidth <= e.clientWidth")
    assert painted, "A visible surface should accept a brush stroke"

    def download(label):
        with page.expect_download() as download_event:
            page.get_by_role("button", name=label, exact=True).tap()
        return download_event.value.path().read_bytes()

    def choose_model(path):
        with page.expect_file_chooser() as picker:
            page.get_by_label("Open GLB").tap()
        picker.value.set_files(path)

    # Give the replacement distinct geometry by shrinking its positive X edge.
    replacement = bytearray(original)
    json_size = struct.unpack_from("<I", replacement, 12)[0]
    binary = 28 + json_size
    struct.pack_into("<f", replacement, binary + 12, 0.75)
    struct.pack_into("<f", replacement, binary + 24, 0.75)
    import tempfile
    temporary = tempfile.TemporaryDirectory()
    other = Path(temporary.name) / "second.glb"
    other.write_bytes(replacement)
    painted_png = download("Save base color PNG")
    choose_model(other)
    replacement_dialog = page.get_by_role("dialog", name="Replace painted working copy?")
    replacement_dialog.get_by_role("button",name="Keep editing").tap()
    assert download("Save base color PNG") == painted_png
    assert page.get_by_role("button",name="Undo stroke").is_enabled()
    choose_model(other)
    page.keyboard.press("Escape")
    assert download("Save base color PNG") == painted_png
    choose_model({"name":"broken.glb","mimeType":"model/gltf-binary","buffer":b"bad"})
    replacement_dialog.get_by_role("button",name="Discard working copy").tap()
    page.get_by_text("Choose a self-contained glTF 2.0 GLB.").wait_for()
    assert download("Save base color PNG") == painted_png
    for dismiss in ("scrim", "Done"):
        if dismiss == "scrim":
            page.touchscreen.tap(8, 8)
        else:
            page.locator("#shClose").tap()
        dialog = page.get_by_role("dialog", name="Close painted working copy?")
        assert dialog.is_visible()
        dialog.get_by_role("button", name="Keep editing").tap()
        assert download("Save base color PNG") == painted_png
    painted_glb = download("Export textured GLB")
    with Image.open(io.BytesIO(download("Save base color PNG"))) as texture:
        assert len(texture.getcolors()) > 1
    page.get_by_role("button", name="Undo stroke").tap()
    with Image.open(io.BytesIO(download("Save base color PNG"))) as texture:
        assert texture.convert("RGB").getcolors() == [(4096, (180, 90, 45))]
    with Image.open(io.BytesIO(download("Save preview PNG"))) as preview_image:
        rgb = preview_image.convert("RGB")
        assert ImageChops.difference(rgb, Image.new("RGB", rgb.size, rgb.getpixel((0, 0)))).getbbox()
    exported = download("Export textured GLB")
    assert exported[:4] == b"glTF"
    length, kind = struct.unpack_from("<II", exported, 12)
    assert kind == 0x4E4F534A
    gltf = json.loads(exported[20:20 + length])
    assert all("bufferView" in im and "uri" not in im for im in gltf["images"])
    material = gltf["materials"][0]
    assert "baseColorTexture" in material["pbrMetallicRoughness"]
    assert "metallicRoughnessTexture" in material["pbrMetallicRoughness"]
    assert "normalTexture" in material
    if os.environ.get("TEXTURE_TEST_EXPORT"):
        Path(os.environ["TEXTURE_TEST_EXPORT"]).write_bytes(exported)
    page.get_by_label("Open GLB").set_input_files(
        {"name": "round-trip.glb", "mimeType": "model/gltf-binary", "buffer": exported}
    )
    page.get_by_text("round-trip · 1 material", exact=True).wait_for()
    page.locator("#shClose").tap()
    page.evaluate("Foxboard.textureStudio()")
    page.get_by_label("Open GLB").set_input_files(
        {"name":"painted.glb","mimeType":"model/gltf-binary","buffer":painted_glb})
    page.get_by_text("painted · 1 material", exact=True).wait_for()
    with Image.open(io.BytesIO(painted_png)) as expected, Image.open(io.BytesIO(download("Save base color PNG"))) as actual:
        assert actual.convert("RGB").tobytes() == expected.convert("RGB").tobytes()
    page.get_by_label("Interaction").select_option("paint")
    preview.tap(position={"x":box["width"]/2,"y":box["height"]*y})
    choose_model(other)
    replacement_dialog.get_by_role("button",name="Discard working copy").tap()
    page.get_by_text("second · 1 material",exact=True).wait_for()
    assert page.get_by_role("button",name="Undo stroke").is_disabled()
    choose_model(model)
    page.get_by_text("uv-quad · 1 material",exact=True).wait_for()
    assert other.read_bytes() == replacement
    page.get_by_label("Interaction").select_option("paint")
    preview.tap(position={"x":box["width"]/2,"y":box["height"]*y})
    # Keep the real decoder, but control one completion to interleave actual touch edits.
    page.get_by_label("Texture map").select_option("map")
    upload = page.get_by_label("Import texture")
    before_import = download("Save base color PNG")
    with page.expect_file_chooser() as picker:
        upload.click()
    picker.value.set_files([])
    assert download("Save base color PNG") == before_import
    page.evaluate("""() => {
      const decode = window.createImageBitmap.bind(window);
      window.photoDecodes = 0;
      window.createImageBitmap = async (...args) => {
        window.photoDecodes++;
        if(window.holdPhoto) await new Promise(resolve => window.resumePhoto = resolve);
        return decode(...args);
      };
    }""")
    def photo(filename, dimensions):
        path = Path(temporary.name) / filename
        Image.new("RGB", dimensions, (35, 70, 140)).save(path, "JPEG")
        return path

    oversized = photo("camera-large.jpg", (8000, 6000))
    ordinary = photo("camera.jpg", (4032, 3024))
    paths = (oversized, ordinary, model)
    hashes = [hashlib.sha256(path.read_bytes()).digest() for path in paths]
    def measure_photo():
        # Optional Linux evidence mode. Sample the Chromium process tree only.
        import psutil, threading
        processes = psutil.Process().children(recursive=True)
        chromium = next(proc for proc in processes if proc.name() in ("chrome", "chromium")
                        and not any(arg.startswith("--type=") for arg in proc.cmdline()))
        def rss():
            total = 0
            for proc in [chromium] + chromium.children(recursive=True):
                try:
                    total += proc.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            return total
        initial = rss()
        samples = [initial]
        stop = threading.Event()
        def sample():
            while not stop.wait(0.02):
                samples.append(rss())
        thread = threading.Thread(target=sample)
        thread.start()
        def finish(label):
            stop.set()
            thread.join()
            print(label, "browser-tree RSS baseline/peak bytes", initial, max(samples + [rss()]))
        return finish
    measure = measure_photo if os.environ.get("TEXTURE_MEMORY") else lambda: lambda label: None
    def capture(label):
        if directory := os.environ.get("TEXTURE_EVIDENCE"):
            page.screenshot(path=str(Path(directory) / (label + ".png")))
    finish = measure()
    upload.set_input_files(oversized)
    page.get_by_text("Texture too large.", exact=False).wait_for()
    finish("48 MP rejected")
    capture("oversize")
    assert page.evaluate("window.photoDecodes") == 0
    assert download("Save base color PNG") == before_import
    upload.set_input_files({"name":"bad.jpg","mimeType":"image/jpeg","buffer":b"invalid"})
    page.get_by_text("The source image could not be decoded.",exact=True).wait_for()
    assert download("Save base color PNG") == before_import
    assert page.get_by_role("button",name="Undo stroke").is_enabled()
    # Valid PNG dimensions followed by a truncated payload exercises decoder failure.
    upload.set_input_files({"name":"truncated.png","mimeType":"image/png",
                            "buffer":png((1, 2, 3))["buffer"][:33]})
    page.wait_for_function("window.photoDecodes === 1 && !document.querySelector('[aria-label=\"Import texture\"]').disabled")
    assert download("Save base color PNG") == before_import
    assert page.get_by_role("button",name="Undo stroke").is_enabled()
    page.evaluate("window.holdPhoto=true")
    upload.set_input_files(ordinary)
    page.wait_for_function("typeof window.resumePhoto === 'function'")
    preview.tap(position={"x":box["width"]/2+8,"y":box["height"]*y})
    newer = download("Save base color PNG")
    assert newer != before_import
    finish = measure()
    page.evaluate("window.resumePhoto()")
    guard = page.get_by_role("dialog",name="Replace painted base color?")
    guard.wait_for()
    finish("12.2 MP decoded")
    capture("paint-guard")
    guard.get_by_role("button",name="Keep editing").tap()
    assert download("Save base color PNG") == newer
    page.get_by_role("button",name="Undo stroke").tap()
    assert download("Save base color PNG") == before_import
    page.evaluate("window.holdPhoto=false")
    upload.set_input_files(ordinary)
    guard.get_by_role("button",name="Discard working copy").tap()
    page.get_by_text("Applied Base color · 2048 × 1536",exact=True).wait_for()
    with Image.open(io.BytesIO(download("Save base color PNG"))) as imported:
        assert imported.size == (2048,1536)
    assert page.get_by_role("button",name="Undo stroke").is_disabled()
    assert hashes == [hashlib.sha256(path.read_bytes()).digest() for path in paths]
    preview.tap(position={"x":box["width"]/2,"y":box["height"]*y})
    page.locator("#shClose").tap()
    page.get_by_role("button",name="Discard working copy").tap()
    assert "open" not in page.locator("#sheet").get_attribute("class").split()
    page.evaluate("Foxboard.textureStudio()")
    page.get_by_text("Open a GLB to start texturing.").wait_for()
    assert page.get_by_role("button",name="Undo stroke").is_disabled()
    assert model.read_bytes() == original
    assert page.evaluate("Foxboard.doc()") == document_before
    assert not errors, errors
    print("PASS original UV quad import, PBR maps, paint and undo, rendered PNG, GLB round-trip")
