"""Plain map GIF: no header, no captions, no holds. python3 tools/gif_map.py northsea_en"""
import asyncio, io, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
from PIL import Image
from playwright.async_api import async_playwright
REG = sys.argv[1] if len(sys.argv) > 1 else "northsea_en"
W_OUT, STEP_F, DUR = 860, 3, 70
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        pg = await b.new_page(viewport={"width": 1500, "height": 1000}, device_scale_factor=1.5)
        await pg.goto((ROOT / "dist" / f"falco_wings_demo_{REG}.html").as_uri())
        await pg.evaluate("document.documentElement.dataset.theme='light'")
        await pg.wait_for_timeout(800)
        nf = await pg.evaluate("FW_CAPTURE.nf")
        frames = []
        for f in range(0, nf, STEP_F):
            await pg.evaluate(f"FW_CAPTURE.go({f})")
            await pg.wait_for_timeout(20)
            im = Image.open(io.BytesIO(await pg.locator("#map").screenshot())).convert("RGB")
            frames.append(im.resize((W_OUT, round(im.height * W_OUT / im.width)), Image.LANCZOS))
        await b.close()
    pal = [fr.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for fr in frames]
    out = str(ROOT / "dist" / f"falco_wings_map_plain_{REG}.gif")
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=DUR, loop=0, optimize=True, disposal=1)
    print(out, len(frames), "frames", round(len(frames) * DUR / 1000, 1), "s", pal[0].size)
asyncio.run(main())
