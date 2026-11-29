"""Build pages per region: build/<region>/index.html (+ doppler_index.html) and offline single files in dist/."""
from pathlib import Path
root = Path(__file__).resolve().parent.parent
tpl = (root / "web/template.html").read_text()
dtpl = (root / "web/doppler_template.html").read_text()
(root / "dist").mkdir(exist_ok=True)
for d in sorted((root / "build").iterdir()):
    if not d.is_dir() or not (d / "scenario.json").exists():
        continue
    en = d.name.endswith("_en")
    tpl = (root / ("web/template_en.html" if en else "web/template.html")).read_text()
    dtpl = (root / ("web/doppler_template_en.html" if en else "web/doppler_template.html")).read_text()
    data = (d / "scenario.json").read_text().replace("</", "<\\/")
    (d / "index.html").write_text(tpl.replace("<!--DATA-->", ""))
    (root / "dist" / f"falco_wings_demo_{d.name}.html").write_text(tpl.replace("<!--DATA-->", f'<script id="data" type="application/json">{data}</script>'))
    if (d / "doppler.json").exists():
        dd = (d / "doppler.json").read_text().replace("</", "<\\/")
        (d / "doppler_index.html").write_text(dtpl.replace("<!--DATA-->", ""))
        (root / "dist" / f"falco_wings_doppler_{d.name}.html").write_text(dtpl.replace("<!--DATA-->", f'<script id="data" type="application/json">{dd}</script>'))
    print("built", d.name)
