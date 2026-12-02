from playwright.sync_api import sync_playwright
import pathlib, struct, tempfile, shutil
base = pathlib.Path(".").resolve()
files = ["01_architecture.html", "02_lifecycle.html", "03_sequence.html"]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
prof = tempfile.mkdtemp(prefix="hive_shot2x_")
try:
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            prof, executable_path=CHROME, headless=True,
            viewport={"width": 1560, "height": 1200}, device_scale_factor=2,
            args=["--no-first-run", "--disable-extensions", "--hide-scrollbars"],
        )
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        for f in files:
            pg.goto((base / f).as_uri())
            pg.wait_for_timeout(900)
            out = f.replace(".html", "_2x.png")
            pg.screenshot(path=out, full_page=True, scale="device")
            d = open(out, "rb").read(33)
            w, h = struct.unpack(">II", d[16:24])
            print(out, w, "x", h, pathlib.Path(out).stat().st_size, "bytes")
        ctx.close()
finally:
    shutil.rmtree(prof, ignore_errors=True)
