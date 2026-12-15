"""Render a viewer UI preview from the actual HTML, CSS and bundled OG14 sample.

Requires Python, NumPy, OpenCV and Microsoft Edge on Windows.
"""
from pathlib import Path
import base64
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fast

edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
if not edge.exists():
    raise SystemExit("Microsoft Edge was not found at the expected path.")

pixels = fast.decode((ROOT / "viewer/samples/cracked-concrete-normal.og14").read_bytes())
rgb = ((pixels.astype(np.uint32) * 255 + 32767) // 65535).astype(np.uint8)
rgb = cv2.resize(rgb, (640, 640), interpolation=cv2.INTER_AREA)
ok, png = cv2.imencode(".png", rgb[..., ::-1])
if not ok:
    raise SystemExit("Could not encode preview image.")
image_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
html = (ROOT / "viewer/index.html").read_text(encoding="utf-8")
css = (ROOT / "viewer/src/style.css").read_text(encoding="utf-8")
html = html.replace('<script type="module" src="/src/main.ts"></script>', "")
html = html.replace('id="viewer" aria-label', 'id="viewer" class="toolbar-visible" aria-label')
html = html.replace('class="viewport"', 'class="viewport has-image"')
html = html.replace('<canvas id="canvas" hidden></canvas>',
                    f'<img class="preview-image" src="{image_url}" alt="Normal map" />')
html = html.replace('id="empty" class="empty"', 'id="empty" class="empty" hidden')
html = html.replace('id="status" class="status" hidden', 'id="status" class="status"')
html = html.replace('<span id="details"></span><span id="pixel"></span>',
                    '<span id="details">2048 × 2048 · 16 bit · 3 ch · OG14 research</span><span id="pixel">1024, 768</span>')
html = html.replace('id="filename">Viewer', 'id="filename">cracked-concrete-normal.og14')
html = html.replace('id="zoom-label" class="zoom-label" hidden>100%', 'id="zoom-label" class="zoom-label">Fit')
html = html.replace("</head>", f"""<style>{css}
.preview-image {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }}
</style></head>""")
output = ROOT / "website/assets/viewer-preview.png"
output.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as temp:
    page = Path(temp) / "preview.html"
    page.write_text(html, encoding="utf-8")
    subprocess.run([
        str(edge), "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--no-first-run", "--force-device-scale-factor=1",
        f"--user-data-dir={temp}/profile", "--window-size=1000,700",
        f"--screenshot={output}", page.as_uri(),
    ], check=True, capture_output=True, timeout=90)
if not output.exists():
    raise SystemExit("Edge did not create the screenshot.")
print(output)
