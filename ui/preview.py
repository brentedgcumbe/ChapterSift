"""Generate the self-contained, credential-free sample from the built UI."""

import base64
import re
from pathlib import Path

root = Path(__file__).resolve().parent.parent
assets = root / "finder" / "static" / "assets"
ui = root / "ui" / "node_modules"


def read(file):
    return file.read_text(encoding="utf-8")


licenses = []
for name in (
    "react",
    "react-dom",
    "lucide-react",
    "@fontsource-variable/source-serif-4",
    "@fontsource-variable/source-sans-3",
):
    licenses.append(name + "\n" + read(ui / name / "LICENSE"))
licenses.append(
    "scheduler\n" + read(next(ui.glob(".pnpm/scheduler@*/node_modules/scheduler/LICENSE")))
)
notices = "\n\n".join(licenses)
(root / "THIRD-PARTY.txt").write_text(notices, encoding="utf8")
css = read(next(assets.glob("*.css")))
for font in assets.glob("*.woff2"):
    css = css.replace(
        "/assets/" + font.name,
        "data:font/woff2;base64," + base64.b64encode(font.read_bytes()).decode(),
    )
js = read(next(assets.glob("*.js")))
assert "</script" not in js.lower()
content = read(assets.parent / "index.html").replace(
    '<html lang="en">', '<html lang="en" data-preview>'
)
content = re.sub(r' *<script type="module".*?</script>', "", content)
content = re.sub(r'<link rel="stylesheet".*?>', lambda m: "<style>" + css + "</style>", content)
content = content.replace(
    '<meta charset="UTF-8" />',
    """<meta charset="UTF-8" />
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; img-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'">""",
)
content = content.replace("</body>", '<script type="module">' + js + "</script></body>")
content += "\n<!--\n" + notices.replace("--", "- -") + "\n-->\n"
(root / "Preview.html").write_text(content, encoding="utf8")
