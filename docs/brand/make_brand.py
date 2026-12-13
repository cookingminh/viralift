"""Regenerate the ViraLift logo files in this folder.

    pip install fonttools brotli
    python docs/brand/make_brand.py                    # SVGs in this folder
    python docs/brand/make_brand.py --desktop-icons    # also the Tauri icon set

The mark: start/stop brackets around a double helix (one orange strand, one grey).
The wordmark is JetBrains Mono SemiBold, converted to outlines.
"""
import math
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FONT = REPO / "frontend/node_modules/@fontsource/jetbrains-mono/files/jetbrains-mono-latin-600-normal.woff2"

LIGHT = dict(ink="#111111", acc="#e5480b", grey="#9a9a9a", bg="#ffffff")
DARK = dict(ink="#f2f2f2", acc="#ff6a2b", grey="#5e5e5e", bg="#111111")

# ---- mark geometry (viewBox 0 0 80 64) -------------------------------------
BRACKETS = "M0 0h16v8H8v48h8v8H0zM80 0H64v8h8v48h-8v8h16z"
SW, AMP, Y0, Y1, CX = 6, 14, 6, 58, 40
L = Y1 - Y0


def _x(sign, y):
    return CX + sign * AMP * math.cos(2 * math.pi * (y - Y0) / L)


def _curve(sign, a, b, steps):
    """Smooth path along one strand from y=a to y=b (Catmull-Rom → cubic)."""
    ys = [a + (b - a) * i / steps for i in range(-1, steps + 2)]
    p = [(_x(sign, y), y) for y in ys]
    f = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")
    d = f"M{f(p[1][0])} {f(p[1][1])}"
    for i in range(1, steps + 1):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f"C{f(c1[0])} {f(c1[1])} {f(c2[0])} {f(c2[1])} {f(p2[0])} {f(p2[1])}"
    return d


Q1, Q3 = Y0 + L / 4, Y0 + 3 * L / 4
PATHS = {
    "grey": _curve(-1, Y0, Y1, 12),
    "acc": _curve(+1, Y0, Y1, 12),
    # where one strand passes over the other, the one behind gets a gap
    "cut1": _curve(+1, Q1 - 4, Q1 + 4, 2),   # orange in front
    "cut2": _curve(-1, Q3 - 4, Q3 + 4, 2),   # grey in front
}


def mark_body(c, uid="vl"):
    """c maps ink/acc/grey to colours (or to CSS class markers)."""
    def mask(i, cut):
        return (f'<mask id="{uid}-cut{i}" maskUnits="userSpaceOnUse" x="0" y="0" width="80" height="64">'
                f'<rect width="80" height="64" fill="#fff"/>'
                f'<path d="{cut}" fill="none" stroke="#000" stroke-width="{SW + 3.2:g}"/></mask>')
    s = lambda d, col, m: f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{SW}" mask="url(#{uid}-cut{m})"/>'
    return (
        f'<defs>{mask(1, PATHS["cut1"])}{mask(2, PATHS["cut2"])}</defs>'
        f'<path d="{BRACKETS}" fill="{c["ink"]}"/>'
        + s(PATHS["grey"], c["grey"], 1) + s(PATHS["acc"], c["acc"], 2)
    )


def placed(c, tx, ty, s):
    return f'<g transform="translate({tx:g} {ty:g}) scale({s:g})">{mark_body(c)}</g>'


def svg(w, h, body, label="ViraLift"):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}" height="{h:g}" '
            f'viewBox="0 0 {w:g} {h:g}" role="img" aria-label="{label}">{body}</svg>\n')


# ---- wordmark ---------------------------------------------------------------
font = TTFont(FONT)
GS, CMAP = font.getGlyphSet(), font.getBestCmap()
UPM, CAP = font["head"].unitsPerEm, font["OS/2"].sCapHeight


def text_path(text, x, baseline, size, color):
    s = size / UPM
    pen, cx = SVGPathPen(GS), 0
    for ch in text:
        g = CMAP[ord(ch)]
        GS[g].draw(TransformPen(pen, (s, 0, 0, -s, x + cx * s, baseline)))
        cx += GS[g].width
    return f'<path d="{pen.getCommands()}" fill="{color}"/>', cx * s


def icon_svg(size=1024, pad=64, radius=200, with_text=True, scale=None):
    """Dark rounded-square app icon; with_text puts the name under the mark."""
    inner = size - 2 * pad
    body = f'<rect x="{pad}" y="{pad}" width="{inner}" height="{inner}" rx="{radius}" fill="#111111"/>'
    if not with_text:
        s = scale or 7.0 * size / 1024
        return svg(size, size, body + placed(DARK, size / 2 - 40 * s, size / 2 - 32 * s, s))
    k = size / 1024
    s, ts, gap = 4.8 * k, 80 * k, 40 * k
    cap = CAP * ts / UPM
    top = (size - (64 * s + gap + cap)) / 2
    tw = text_path("ViraLift", 0, 0, ts, DARK["ink"])[1]
    path, _ = text_path("ViraLift", (size - tw) / 2, top + 64 * s + gap + cap, ts, DARK["ink"])
    return svg(size, size, body + placed(DARK, size / 2 - 40 * s, top, s) + path)


# Below this size the name would be a few pixels tall, so the icon is the mark alone.
TEXT_MIN = 128


def desktop_icons(out=REPO / "desktop/src-tauri/icons"):
    """Render the Tauri icon set (needs rsvg-convert and Pillow)."""
    import io
    import subprocess

    from PIL import Image

    srcs = {True: icon_svg(with_text=True), False: icon_svg(with_text=False)}

    def render(n):
        svgtext = srcs[n >= TEXT_MIN]
        png = subprocess.run(["rsvg-convert", "-w", str(n), "-h", str(n)],
                             input=svgtext.encode(), capture_output=True, check=True).stdout
        return Image.open(io.BytesIO(png)).convert("RGBA")

    files = {"32x32.png": 32, "64x64.png": 64, "128x128.png": 128, "128x128@2x.png": 256,
             "icon.png": 512, "icon-source.png": 1024, "StoreLogo.png": 50}
    for n in (30, 44, 71, 89, 107, 142, 150, 284, 310):
        files[f"Square{n}x{n}Logo.png"] = n
    for name, n in files.items():
        render(n).save(out / name)

    ico = [render(n) for n in (16, 24, 32, 48, 64, 256)]
    ico[-1].save(out / "icon.ico", sizes=[i.size for i in ico], append_images=ico[:-1])
    icns = [render(n) for n in (16, 32, 64, 128, 256, 512, 1024)]
    icns[-1].save(out / "icon.icns", append_images=icns[:-1])


def main():
    for name, p in (("mark", LIGHT), ("mark-dark", DARK)):
        (HERE / f"{name}.svg").write_text(svg(80, 64, mark_body(p)))

    (HERE / "icon.svg").write_text(icon_svg(with_text=True))
    (HERE / "icon-mark.svg").write_text(icon_svg(with_text=False))
    (HERE / "favicon.svg").write_text(icon_svg(64, 0, 14, with_text=False, scale=0.62))

    def stacked(p, size=27):
        s, gap = 2.0, 18
        tw = text_path("ViraLift", 0, 0, size, p["ink"])[1]
        W = max(160, tw)
        cap = CAP * size / UPM
        path, _ = text_path("ViraLift", (W - tw) / 2, 64 * s + gap + cap, size, p["ink"])
        return svg(W, 64 * s + gap + cap, placed(p, (W - 160) / 2, 0, s) + path)

    def horizontal(p, size=56):
        cap, gap = CAP * size / UPM, 22
        path, tw = text_path("ViraLift", 80 + gap, 32 + cap / 2, size, p["ink"])
        return svg(80 + gap + tw, 64, placed(p, 0, 0, 1) + path)

    (HERE / "logo-stacked.svg").write_text(stacked(LIGHT))
    (HERE / "logo-stacked-dark.svg").write_text(stacked(DARK))
    (HERE / "logo.svg").write_text(horizontal(LIGHT))
    (HERE / "logo-dark.svg").write_text(horizontal(DARK))

    # inline markup for the app, coloured by CSS classes
    cls = dict(ink="X_INK", acc="X_ACC", grey="X_GREY")
    inline = mark_body(cls)
    for k, v in (("fill=\"X_INK\"", 'class="b"'), ("stroke=\"X_ACC\"", 'class="a"'),
                 ("stroke=\"X_GREY\"", 'class="g"')):
        inline = inline.replace(k, v)
    (HERE / "mark-inline.txt").write_text(inline + "\n")


if __name__ == "__main__":
    import sys

    main()
    if "--desktop-icons" in sys.argv:
        desktop_icons()
