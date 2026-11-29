"""GIF of the demo: map + context panel. python3 tools/gif_flow.py northsea_en"""
import asyncio, io, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
from PIL import Image, ImageDraw, ImageFont
from playwright.async_api import async_playwright
REG = sys.argv[1] if len(sys.argv) > 1 else "northsea_en"
MW, PW, GAP = 760, 360, 10
FONT_B, FONT_R = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "/usr/share/fonts/opentype/inter/Inter-Regular.otf"
def _font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()
F_B = _font(FONT_B, 17)
F_R = _font(FONT_R, 14)
STEPS = ["Satellite navigation", "Signals from below", "Onboard classification", "Geolocation", "Downlink"]
BG = (13, 17, 23)

def compose(map_png, panel_png, step, clock, note):
    m = Image.open(io.BytesIO(map_png)).convert("RGB"); m = m.resize((MW, round(m.height * MW / m.width)), Image.LANCZOS)
    pn = Image.open(io.BytesIO(panel_png)).convert("RGB"); pn = pn.resize((PW, round(pn.height * PW / pn.width)), Image.LANCZOS)
    bar = 50; H = m.height
    out = Image.new("RGB", (MW + GAP + PW + 2 * GAP, H + bar + GAP), BG)
    out.paste(m, (GAP, bar))
    pc = pn.crop((0, 0, PW, min(pn.height, H)))
    out.paste(pc, (GAP + MW + GAP, bar))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((GAP, 11, GAP + 28, 39), 14, fill=(217, 161, 59))
    d.text((GAP + 14, 25), str(step + 1), font=F_B, fill="white", anchor="mm")
    d.text((GAP + 38, 14), f"FALCO WINGS · on board {step + 1} · {STEPS[step]}", font=F_B, fill=(215, 222, 232))
    d.text((out.width - GAP, 16), f"{clock} UTC", font=F_B, fill=(215, 222, 232), anchor="ra")
    if note:
        d.text((GAP + MW - 10, bar + 10), note, font=F_R, fill=(215, 222, 232), anchor="ra", stroke_width=3, stroke_fill=(13, 17, 23))
    return out

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        pg = await b.new_page(viewport={"width": 1500, "height": 1100}, device_scale_factor=1.4)
        await pg.goto((ROOT / "dist" / f"falco_wings_demo_{REG}.html").as_uri())
        await pg.evaluate("document.documentElement.dataset.theme='light'")
        await pg.add_style_tag(content=".panel .lead,.panel .note{display:none!important}.panel{gap:9px!important}")
        await pg.wait_for_timeout(900)
        nf = await pg.evaluate("FW_CAPTURE.nf")
        starts = await pg.evaluate("""()=>[...document.querySelectorAll('#scrub .mk')].map(e=>parseFloat(e.style.left))""")
        starts = [0] + [round(s / 100 * nf) for s in starts]
        frames, durs = [], []
        async def grab(f, dur, view=None, note=""):
            step = await pg.evaluate(f"FW_CAPTURE.go({f},{'null' if view is None else view})")
            await pg.wait_for_timeout(25)
            mp = await pg.locator("#map").screenshot()
            pp = await pg.locator("#panel").screenshot()
            clock = await pg.inner_text("#kClock")
            frames.append(compose(mp, pp, step if view is None else view, clock, note)); durs.append(dur)
        f = 0
        while f < nf:
            step = max(i for i, s in enumerate(starts) if f >= s)
            fast = f < starts[1] - 6
            # during the pass after classification starts, show the localization panel (Doppler curve + zoom inset)
            v = 3 if (step in (2, 3) and f >= starts[2] + 20) else None
            await grab(f, 70, v)
            nxt = starts[step + 1] if step + 1 < len(starts) else None
            if nxt is not None and f < nxt <= f + (6 if fast else 3):
                f = nxt
                await grab(f, 1500)
            f += 6 if fast else 3
        await grab(nf - 1, 1500)
        await pg.click("#tTruth"); await pg.wait_for_timeout(100)
        await grab(nf - 1, 1200, 3, "ground truth on")
        await grab(nf - 1, 2600, 3, "ground truth on")
        await b.close()
    pal = [fr.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for fr in frames]
    out = str(ROOT / "dist" / f"falco_wings_flow_{REG}.gif")
    pal[0].save(out, save_all=True, append_images=pal[1:], duration=durs, loop=0, optimize=True, disposal=1)
    print(out, len(frames), "frames", round(sum(durs) / 1000, 1), "s", pal[0].size)
asyncio.run(main())
