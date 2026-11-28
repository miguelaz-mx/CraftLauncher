from __future__ import annotations

import colorsys
import hashlib
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from . import theme

_RES = getattr(Image, "Resampling", Image)
LANCZOS, NEAREST = _RES.LANCZOS, _RES.NEAREST
_SS = 8  
WHITE = (255, 255, 255, 255)


_NAMED = {"white": "ffffff", "black": "000000"}


def hex_rgb(color: str) -> tuple[int, int, int]:
    color = _NAMED.get(color.lower(), color.lstrip("#"))
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))


def _shade(rgb, k):
    return tuple(max(0, min(255, int(c * k))) for c in rgb)


def _line(d, pts, lw, s):
    points = [(x * s, y * s) for x, y in pts]
    d.line(points, fill=WHITE, width=lw, joint="curve")
    r = lw / 2
    for x, y in (points[0], points[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=WHITE)


def _ic_home(d, s, lw):
    _line(d, [(0.12, 0.5), (0.5, 0.16), (0.88, 0.5)], lw, s)
    _line(d, [(0.22, 0.44), (0.22, 0.84), (0.78, 0.84), (0.78, 0.44)], lw, s)
    _line(d, [(0.42, 0.84), (0.42, 0.6), (0.58, 0.6), (0.58, 0.84)], lw, s)


def _ic_layers(d, s, lw):
    _line(d, [(0.5, 0.14), (0.88, 0.34), (0.5, 0.54), (0.12, 0.34), (0.5, 0.14)], lw, s)
    _line(d, [(0.12, 0.52), (0.5, 0.72), (0.88, 0.52)], lw, s)
    _line(d, [(0.12, 0.7), (0.5, 0.9), (0.88, 0.7)], lw, s)


def _ic_cube(d, s, lw):
    _line(d, [(0.5, 0.1), (0.86, 0.3), (0.86, 0.7), (0.5, 0.9), (0.14, 0.7), (0.14, 0.3), (0.5, 0.1)], lw, s)
    _line(d, [(0.14, 0.3), (0.5, 0.5), (0.86, 0.3)], lw, s)
    _line(d, [(0.5, 0.5), (0.5, 0.9)], lw, s)


def _ic_user(d, s, lw):
    d.ellipse((0.32 * s, 0.14 * s, 0.68 * s, 0.5 * s), outline=WHITE, width=lw)
    d.arc((0.14 * s, 0.58 * s, 0.86 * s, 1.3 * s), 180, 360, fill=WHITE, width=lw)


def _ic_gear(d, s, lw):
    cx = cy = s / 2
    ring = 0.26 * s
    d.ellipse((cx - ring, cy - ring, cx + ring, cy + ring), outline=WHITE, width=lw)
    for k in range(8):
        a = k * math.pi / 4
        ux, uy = math.cos(a), math.sin(a)
        vx, vy = -uy, ux
        r1, r2, w1, w2 = 0.29 * s, 0.44 * s, 0.07 * s, 0.055 * s
        d.polygon(
            [
                (cx + ux * r1 + vx * w1, cy + uy * r1 + vy * w1),
                (cx + ux * r2 + vx * w2, cy + uy * r2 + vy * w2),
                (cx + ux * r2 - vx * w2, cy + uy * r2 - vy * w2),
                (cx + ux * r1 - vx * w1, cy + uy * r1 - vy * w1),
            ],
            fill=WHITE,
        )


def _ic_folder(d, s, lw):
    _line(d, [(0.1, 0.24), (0.4, 0.24), (0.48, 0.36), (0.9, 0.36), (0.9, 0.8), (0.1, 0.8), (0.1, 0.24)], lw, s)


def _ic_search(d, s, lw):
    d.ellipse((0.14 * s, 0.14 * s, 0.62 * s, 0.62 * s), outline=WHITE, width=lw)
    _line(d, [(0.56, 0.56), (0.87, 0.87)], lw, s)


def _ic_play(d, s, lw):
    d.polygon([(0.3 * s, 0.16 * s), (0.3 * s, 0.84 * s), (0.86 * s, 0.5 * s)], fill=WHITE)


def _ic_download(d, s, lw):
    _line(d, [(0.5, 0.12), (0.5, 0.62)], lw, s)
    _line(d, [(0.3, 0.44), (0.5, 0.64), (0.7, 0.44)], lw, s)
    _line(d, [(0.16, 0.68), (0.16, 0.86), (0.84, 0.86), (0.84, 0.68)], lw, s)


def _ic_plus(d, s, lw):
    _line(d, [(0.5, 0.18), (0.5, 0.82)], lw, s)
    _line(d, [(0.18, 0.5), (0.82, 0.5)], lw, s)


def _ic_refresh(d, s, lw):
    box = (0.16 * s, 0.16 * s, 0.84 * s, 0.84 * s)
    d.arc(box, 40, 320, fill=WHITE, width=lw)
    ang = math.radians(320)
    cx = cy = s / 2
    r = 0.34 * s
    px, py = cx + r * math.cos(ang), cy + r * math.sin(ang)
    tx, ty = -math.sin(ang), math.cos(ang) 
    nx, ny = math.cos(ang), math.sin(ang)
    k = 0.15 * s
    d.polygon(
        [(px + tx * k * 0.9, py + ty * k * 0.9), (px + nx * k * 0.8, py + ny * k * 0.8), (px - nx * k * 0.8, py - ny * k * 0.8)],
        fill=WHITE,
    )


def _ic_trash(d, s, lw):
    _line(d, [(0.14, 0.26), (0.86, 0.26)], lw, s)
    _line(d, [(0.38, 0.26), (0.38, 0.13), (0.62, 0.13), (0.62, 0.26)], lw, s)
    _line(d, [(0.24, 0.26), (0.29, 0.88), (0.71, 0.88), (0.76, 0.26)], lw, s)
    _line(d, [(0.5, 0.42), (0.5, 0.72)], lw, s)


def _ic_check(d, s, lw):
    _line(d, [(0.16, 0.54), (0.42, 0.78), (0.86, 0.26)], lw, s)


def _ic_alert(d, s, lw):
    _line(d, [(0.5, 0.12), (0.92, 0.84), (0.08, 0.84), (0.5, 0.12)], lw, s)
    _line(d, [(0.5, 0.42), (0.5, 0.62)], lw, s)
    d.ellipse((0.47 * s, 0.7 * s, 0.53 * s, 0.76 * s), fill=WHITE)


def _ic_news(d, s, lw):
    d.rounded_rectangle((0.12 * s, 0.16 * s, 0.88 * s, 0.84 * s), radius=0.06 * s, outline=WHITE, width=lw)
    _line(d, [(0.26, 0.34), (0.74, 0.34)], lw, s)
    _line(d, [(0.26, 0.5), (0.74, 0.5)], lw, s)
    _line(d, [(0.26, 0.66), (0.54, 0.66)], lw, s)


def _ic_terminal(d, s, lw):
    d.rounded_rectangle((0.1 * s, 0.18 * s, 0.9 * s, 0.82 * s), radius=0.08 * s, outline=WHITE, width=lw)
    _line(d, [(0.26, 0.4), (0.42, 0.5), (0.26, 0.6)], lw, s)
    _line(d, [(0.5, 0.64), (0.72, 0.64)], lw, s)


def _ic_chevron(d, s, lw):
    _line(d, [(0.2, 0.36), (0.5, 0.66), (0.8, 0.36)], lw, s)


def _ic_close(d, s, lw):
    _line(d, [(0.2, 0.2), (0.8, 0.8)], lw, s)
    _line(d, [(0.8, 0.2), (0.2, 0.8)], lw, s)


def _ic_shirt(d, s, lw):
    _line(d, [(0.34, 0.14), (0.12, 0.28), (0.22, 0.46), (0.3, 0.42), (0.3, 0.86), (0.7, 0.86), (0.7, 0.42),
              (0.78, 0.46), (0.88, 0.28), (0.66, 0.14)], lw, s)
    d.arc((0.36 * s, 0.04 * s, 0.64 * s, 0.32 * s), 0, 180, fill=WHITE, width=lw)


def _ic_logout(d, s, lw):
    _line(d, [(0.42, 0.16), (0.16, 0.16), (0.16, 0.84), (0.42, 0.84)], lw, s)
    _line(d, [(0.36, 0.5), (0.86, 0.5)], lw, s)
    _line(d, [(0.68, 0.32), (0.86, 0.5), (0.68, 0.68)], lw, s)


ICONS = {
    "home": _ic_home, "layers": _ic_layers, "cube": _ic_cube, "user": _ic_user, "gear": _ic_gear,
    "folder": _ic_folder, "search": _ic_search, "play": _ic_play, "download": _ic_download,
    "plus": _ic_plus, "refresh": _ic_refresh, "trash": _ic_trash, "check": _ic_check,
    "alert": _ic_alert, "news": _ic_news, "terminal": _ic_terminal, "chevron": _ic_chevron,
    "close": _ic_close, "shirt": _ic_shirt, "logout": _ic_logout,
}


def draw_icon(name: str, size: int = 64, color=(255, 255, 255)) -> Image.Image:
    """Icono vectorial dibujado con supersampling; devuelve RGBA del color pedido."""
    painter = ICONS.get(name, _ic_cube)
    big = size * _SS
    canvas = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    painter(ImageDraw.Draw(canvas), big, max(2, round(big * 0.085)))
    alpha = canvas.resize((size, size), LANCZOS).getchannel("A")
    if isinstance(color, str):
        color = hex_rgb(color)
    out = Image.new("RGBA", (size, size), tuple(color[:3]) + (255,))
    out.putalpha(alpha)
    return out


def _inset(poly, k):
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    return [(cx + (x - cx) * (1 - k), cy + (y - cy) * (1 - k)) for x, y in poly]


def _cube_polys(cx, cy, r):
    dx, dy = 0.866 * r, 0.5 * r
    top = [(cx, cy - r), (cx + dx, cy - dy), (cx, cy), (cx - dx, cy - dy)]
    left = [(cx - dx, cy - dy), (cx, cy), (cx, cy + r), (cx - dx, cy + dy)]
    right = [(cx + dx, cy - dy), (cx, cy), (cx, cy + r), (cx + dx, cy + dy)]
    return top, left, right


def _round_mask(size: int, radius: int) -> Image.Image:
    big = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=radius * 4, fill=255)
    return big.resize((size, size), LANCZOS)


def make_logo(size: int = 512) -> Image.Image:
    top = hex_rgb("#3df08a")
    bottom = hex_rgb("#0c8f4d")
    base = Image.new("RGB", (size, size), bottom)
    grad = Image.linear_gradient("L").resize((size, size))
    base = Image.composite(Image.new("RGB", (size, size), top), base, ImageOps.invert(grad))
    draw = ImageDraw.Draw(base)
    r = size * 0.31
    t, l, rt = _cube_polys(size / 2, size * 0.5 - r * 0.1, r)
    for poly, tone in ((t, "#0a3a22"), (l, "#06281a"), (rt, "#041c12")):
        draw.polygon(_inset(poly, 0.05), fill=hex_rgb(tone))
    # reflejo sutil en la cara superior
    draw.polygon(_inset(t, 0.55), fill=hex_rgb("#12583a"))
    out = base.convert("RGBA")
    out.putalpha(_round_mask(size, int(size * 0.24)))
    return out


def make_banner(w: int = 1600, h: int = 520, seed: int = 7) -> Image.Image:
    rnd = random.Random(seed)
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_lerp((5, 24, 18), (9, 12, 15), y / h))
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse((w * 0.42, -h * 0.35, w * 1.05, h * 0.85), fill=(14, 96, 56))
    img = ImageChops.add(img, glow.filter(ImageFilter.GaussianBlur(max(w, h) // 8)))
    d = ImageDraw.Draw(img)
    for _ in range(140):  # estrellas
        x, y = rnd.randrange(w), rnd.randrange(int(h * 0.38))
        v = rnd.randint(90, 200)
        d.point((x, y), fill=(v, min(255, v + 30), v))

    tw, th, zh = 76, 38, 34
    x0, y0 = w * 0.60, -h * 0.22
    phase = (rnd.random() * 6, rnd.random() * 6, rnd.random() * 6)
    cells = []
    for i in range(-6, 52):
        for j in range(-6, 52):
            hgt = 3.2 + 2.0 * math.sin(0.46 * i + phase[0]) + 1.7 * math.cos(0.39 * j + phase[1]) \
                + 1.3 * math.sin(0.21 * (i + j) + phase[2]) + rnd.random() * 0.9
            hgt = max(1, int(hgt))
            sx = x0 + (i - j) * tw / 2
            sy = y0 + (i + j) * th / 2 - hgt * zh
            if sx < -tw or sx > w + tw or sy < h * 0.34 or sy > h + zh * 3:
                continue
            cells.append((i + j, i, j, hgt, sx, sy))
    cells.sort()
    for _s, _i, _j, hgt, sx, sy in cells:
        if hgt <= 2:
            base = (16, 120, 132)
        elif hgt <= 5:
            base = (48, 186, 108)
        else:
            base = (108, 126, 120)
        base = _shade(base, rnd.uniform(0.88, 1.08) * (0.5 + 0.5 * min(1, sy / h)))
        if rnd.random() < 0.012:
            base = (70, 255, 150)
        drop = zh * (hgt + 1)
        d.polygon([(sx - tw / 2, sy), (sx, sy + th / 2), (sx, sy + th / 2 + drop), (sx - tw / 2, sy + drop)], fill=_shade(base, 0.7))
        d.polygon([(sx + tw / 2, sy), (sx, sy + th / 2), (sx, sy + th / 2 + drop), (sx + tw / 2, sy + drop)], fill=_shade(base, 0.5))
        d.polygon([(sx, sy - th / 2), (sx + tw / 2, sy), (sx, sy + th / 2), (sx - tw / 2, sy)], fill=base)

    vignette = Image.new("L", (w, h), 0)
    ImageDraw.Draw(vignette).ellipse((-w * 0.2, -h * 0.5, w * 1.2, h * 1.5), fill=255)
    vignette = vignette.filter(ImageFilter.GaussianBlur(max(w, h) // 6))
    return Image.composite(img, Image.new("RGB", (w, h), (4, 6, 8)), vignette)


def fit_banner(banner: Image.Image, w: int, h: int, card: str = theme.PANEL, radius: int = 16, fade: float = 0.5) -> Image.Image:
    w, h = max(8, int(w)), max(8, int(h))
    im = ImageOps.fit(banner.convert("RGB"), (w, h), LANCZOS, centering=(0.5, 0.4))
    solid = Image.new("RGB", (w, h), hex_rgb(card))
    ramp = Image.linear_gradient("L").resize((w, h))
    start = 1.0 - fade
    mask = ramp.point(lambda v: max(0, min(255, int((v / 255 - start) / fade * 255))))
    im = Image.composite(solid, im, mask)
    corners = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(corners).rounded_rectangle((0, 0, w * 4 - 1, (h + radius) * 4), radius=radius * 4, fill=255)
    return Image.composite(im, solid, corners.resize((w, h), LANCZOS))


_PALETTES = [
    ("#0f5c3a", "#052a1c", "#3df08a"),
    ("#0e5a6e", "#04222c", "#38d0f0"),
    ("#4a3a8c", "#150f33", "#a78bfa"),
    ("#7a4a12", "#2a1604", "#f5a524"),
]


def make_news_art(seed: int = 0, w: int = 640, h: int = 360) -> Image.Image:
    rnd = random.Random(seed)
    c1, c2, accent = (hex_rgb(c) for c in _PALETTES[seed % len(_PALETTES)])
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.line([(0, y), (w, y)], fill=_lerp(c1, c2, y / h))
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    ImageDraw.Draw(glow).ellipse((w * 0.5, h * 0.1, w * 1.1, h * 1.0), fill=_shade(accent, 0.35))
    img = ImageChops.add(img, glow.filter(ImageFilter.GaussianBlur(h // 4)))
    d = ImageDraw.Draw(img)
    for _ in range(5):
        r = rnd.randint(int(h * 0.1), int(h * 0.26))
        cx, cy = rnd.randint(int(w * 0.35), int(w * 0.95)), rnd.randint(int(h * 0.2), int(h * 0.85))
        base = _lerp(c1, accent, rnd.uniform(0.25, 0.8))
        top, left, right = _cube_polys(cx, cy, r)
        d.polygon(left, fill=_shade(base, 0.62))
        d.polygon(right, fill=_shade(base, 0.42))
        d.polygon(top, fill=base)
    return img


def fit_cover(img: Image.Image, w: int, h: int, card: str = theme.PANEL, radius: int = 12, bottom_round: bool = False) -> Image.Image:
    w, h = max(8, int(w)), max(8, int(h))
    im = ImageOps.fit(img.convert("RGB"), (w, h), LANCZOS)
    solid = Image.new("RGB", (w, h), hex_rgb(card))
    mask = Image.new("L", (w * 4, h * 4), 0)
    extra = 0 if bottom_round else radius
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 4 - 1, (h + extra) * 4), radius=radius * 4, fill=255)
    return Image.composite(im, solid, mask.resize((w, h), LANCZOS))


def _skin_head(skin: Image.Image) -> Image.Image | None:
    skin = skin.convert("RGBA")
    f = skin.width // 64 or 1
    if skin.width < 64 or skin.height < 32:
        return None
    head = skin.crop((8 * f, 8 * f, 16 * f, 16 * f))
    hat = skin.crop((40 * f, 8 * f, 48 * f, 16 * f))
    head.alpha_composite(hat)
    return head


def make_avatar(username: str, size: int = 64, skin_path: str | None = None, radius_ratio: float = 0.22) -> Image.Image:
    head = None
    if skin_path:
        try:
            with Image.open(skin_path) as skin:
                head = _skin_head(skin)
        except Exception:  
            head = None
    if head is None:
        seed = int(hashlib.sha1((username or "Steve").lower().encode()).hexdigest()[:8], 16)
        rnd = random.Random(seed)
        tone = rnd.choice(["#c58c5d", "#e0ac84", "#8d5a3b", "#f0c8a0", "#a6704a"])
        hair = colorsys.hsv_to_rgb(rnd.random(), rnd.uniform(0.3, 0.7), rnd.uniform(0.25, 0.6))
        hair = tuple(int(c * 255) for c in hair)
        eyes = colorsys.hsv_to_rgb(rnd.choice([0.55, 0.3, 0.08]), 0.7, 0.8)
        eyes = tuple(int(c * 255) for c in eyes)
        head = Image.new("RGBA", (8, 8), hex_rgb(tone) + (255,))
        px = head.load()
        for x in range(8):
            px[x, 0] = px[x, 1] = hair + (255,)
        for y in range(2, 4):
            px[0, y] = px[7, y] = hair + (255,)
        for x in (1, 2, 5, 6):
            px[x, 3] = _shade(hex_rgb(tone), 0.9) + (255,)
        px[1, 4] = px[6, 4] = (255, 255, 255, 255)
        px[2, 4] = px[5, 4] = eyes + (255,)
        for x in (3, 4):
            px[x, 6] = _shade(hex_rgb(tone), 0.6) + (255,)
    avatar = head.resize((size, size), NEAREST)
    mask = _round_mask(size, int(size * radius_ratio))
    avatar.putalpha(ImageChops.multiply(avatar.getchannel("A"), mask))
    return avatar
