from playwright.sync_api import sync_playwright
import pathlib, sys
base = pathlib.Path(".").resolve()
files = ["01_architecture.html", "02_lifecycle.html", "03_sequence.html"]
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1560, "height": 1200}, device_scale_factor=2)
    for f in files:
        pg.goto((base / f).as_uri())
        pg.wait_for_timeout(900)
        # 检查 SVG 内是否有文字超出自己的父盒边界（粗检：取所有 text 的 bbox）
        info = pg.evaluate("""() => {
          const svg = document.querySelector('svg');
          const vb = svg.viewBox.baseVal;
          const texts = [...svg.querySelectorAll('text')];
          let over = [];
          for (const t of texts) {
            const bb = t.getBBox();
            if (bb.width === 0) continue;
            if (bb.x < vb.x - 1 || bb.x + bb.width > vb.x + vb.width + 1) {
              over.push({txt: t.textContent.slice(0,40), x: Math.round(bb.x), r: Math.round(bb.x+bb.width)});
            }
          }
          return {w: vb.width, h: vb.height, n: texts.length, over: over.slice(0,8)};
        }""")
        print(f, info)
        pg.screenshot(path=f.replace(".html", ".png"), full_page=True)
    b.close()
print("shots done")
