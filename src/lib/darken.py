"""Recolour vanilla UI art into Dark Mode tones.

Three strategies, chosen per asset:

  panel - solid/panel/button art: hue-preserving brightness pivot into a dark
          band (saturated accents keep more brightness so red/green buttons
          still read as accents).
  icon  - small glyphs: only *neutral* pixels are re-mapped light, so a black
          gear becomes a white gear while a coloured portrait stays untouched.
          This is what keeps icons legible on a dark surface.
  none  - untouched.

Alpha is always preserved, so anti-aliased edges never get halos.

`safe_open` exists because Pillow refuses a handful of Mojang PNGs that carry
multi-kilobyte iTXt/zTXt blobs; those are rebuilt with critical chunks only.
"""
import colorsys, io, struct
from PIL import Image

PIVOT = 8.0           # black point for panels
GAIN = 0.26
ACCENT_GAIN = 0.58
NEUTRAL_S = 0.30      # saturation below this counts as "neutral"
ICON_FLOOR = 0.45     # darkest a neutral glyph pixel may get

PANEL_HINTS = ('background', 'panel', 'dialog', 'frame', 'border', 'box', 'slot',
               'cell', 'scroll', 'gutter', 'rail', 'handle', 'tab', 'button',
               'hover', 'pressed', 'selected', 'fill', 'bar', 'separator',
               'divider', 'shadow', 'fade', 'gradient', 'overlay', 'banner',
               'window', 'menu', 'row', 'column', 'grid', 'inventory',
               'tooltip', 'notification', 'popup', 'bubble', 'hint')
ICON_HINTS = ('icon', 'glyph', 'arrow', 'check', 'cross', 'plus', 'minus', 'lock',
              'eye', 'cursor', 'symbol', 'logo', 'emblem', 'mark', 'badge',
              'number', 'numeral', 'letter', 'key', 'star', 'heart', 'gauge',
              'indicator', 'dot', 'swatch', 'preview')


def _strip_png_chunks(data, keep=(b'IHDR', b'PLTE', b'tRNS', b'IDAT', b'IEND')):
    out = bytearray(data[:8])
    i = 8
    while i + 8 <= len(data):
        ln = struct.unpack('>I', data[i:i + 4])[0]
        typ = data[i + 4:i + 8]
        if typ in keep:
            out += data[i:i + 12 + ln]
        i += 12 + ln
        if typ == b'IEND':
            break
    return bytes(out)


def safe_open(path):
    try:
        return Image.open(path).copy()
    except Exception:
        return Image.open(io.BytesIO(_strip_png_chunks(open(path, 'rb').read()))).copy()


# ---------------------------------------------------------------- panels ----
def _panel_px(r, g, b, a, accent=True):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    g_eff = GAIN + ((ACCENT_GAIN - GAIN) * min(1.0, s / 0.45) if accent else 0.0)
    nv = max(0.0, min(1.0, (PIVOT + v * 255.0 * g_eff) / 255.0))
    nr, ng, nb = colorsys.hsv_to_rgb(h, s, nv)
    return (int(round(nr * 255)), int(round(ng * 255)), int(round(nb * 255)), a)


# ----------------------------------------------------------------- icons ----
def _icon_px(r, g, b, a):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if s >= NEUTRAL_S:            # coloured art keeps its own identity
        return (r, g, b, a)
    # neutral glyph: monotonic lift so the *shape* survives, everything ends up
    # comfortably lighter than any darkened panel (floor ~0.45).
    nv = ICON_FLOOR + (1.0 - ICON_FLOOR) * (v ** 0.7)
    q = int(round(nv * 255))
    return (q, q, q, a)


def set_profile(strength=1.0):
    """Scale the panel mapping. 0 = author's art untouched, 1 = our recipe."""
    global GAIN, ACCENT_GAIN, PIVOT
    GAIN = 0.26 * strength
    ACCENT_GAIN = 0.58 * strength
    PIVOT = 8.0 * strength


def darken_image(im, mode='panel'):
    im = im.convert('RGBA')
    if mode == 'none':
        return im.copy()
    # coloured accents (red/green buttons) keep their punch only on small art;
    # large backdrops are pushed all the way down so the menu goes properly dark
    accent = im.size[0] * im.size[1] <= 48 * 48
    if mode == 'icon':
        new_px = [(r, g, b, a) if a == 0 else _icon_px(r, g, b, a) for r, g, b, a in im.getdata()]
    else:
        new_px = [(r, g, b, a) if a == 0 else _panel_px(r, g, b, a, accent) for r, g, b, a in im.getdata()]
    new = Image.new('RGBA', im.size)
    new.putdata(new_px)
    return new


def opaque_ratio(im):
    px = list(im.convert('RGBA').getdata())
    if not px:
        return 0.0
    return sum(1 for *_, a in px if a > 200) / len(px)


def mode_for(name, im=None, has_nineslice=False):
    base = name.lower()
    if any(h in base for h in ICON_HINTS):
        return 'icon'
    if has_nineslice or any(h in base for h in PANEL_HINTS):
        return 'panel'
    if im is not None:
        if opaque_ratio(im) >= 0.80:
            return 'panel'
        # big, mostly-transparent images are backdrops -> darken, tiny ones are glyphs
        if im.size[0] * im.size[1] > 48 * 48:
            return 'panel'
        return 'icon'
    return 'panel'


def darken_file(src, dst, mode=None, has_nineslice=False):
    im = safe_open(src)
    if mode is None:
        mode = mode_for(src.rsplit('/', 1)[-1], im, has_nineslice)
    darken_image(im, mode).save(dst, optimize=True)
    return mode
