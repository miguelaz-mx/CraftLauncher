from __future__ import annotations

from pathlib import Path

import customtkinter as ctk
from PIL import Image

from ..constants import assets_dir
from ..skins import get_skin_for
from . import artwork, theme


def _open(path: Path) -> Image.Image | None:
    try:
        if path.is_file():
            with Image.open(path) as im:
                return im.convert("RGBA").copy()
    except Exception:  
        pass
    return None


def _tint(im: Image.Image, color: str) -> Image.Image:
    out = Image.new("RGBA", im.size, artwork.hex_rgb(color) + (255,))
    out.putalpha(im.getchannel("A"))
    return out


class ImageStore:
    def __init__(self):
        self._cache: dict = {}
        self._banner_src: Image.Image | None = None

    def _ctk(self, pil: Image.Image, size: tuple[int, int]):
        return ctk.CTkImage(light_image=pil, dark_image=pil, size=size)

    def icon(self, name: str, size: int = 20, color: str = theme.TEXT):
        key = ("icon", name, size, color)
        if key not in self._cache:
            px = size * 2  # 2x para pantallas HiDPI
            custom = _open(assets_dir() / "icons" / f"{name}.png")
            if custom is not None:
                pil = _tint(custom.resize((px, px), artwork.LANCZOS), color)
            else:
                pil = artwork.draw_icon(name, px, color)
            self._cache[key] = self._ctk(pil, (size, size))
        return self._cache[key]

    def logo_pil(self, size: int = 256) -> Image.Image:
        custom = _open(assets_dir() / "logo.png")
        if custom is not None:
            return custom.resize((size, size), artwork.LANCZOS)
        return artwork.make_logo(size)

    def logo(self, size: int = 44):
        key = ("logo", size)
        if key not in self._cache:
            self._cache[key] = self._ctk(self.logo_pil(size * 2), (size, size))
        return self._cache[key]

    def banner(self, width: int, height: int, radius: int = 15):
        key = ("banner", width, height)
        if key not in self._cache:
            if self._banner_src is None:
                self._banner_src = _open(assets_dir() / "banner.png") or artwork.make_banner()
            pil = artwork.fit_banner(self._banner_src, width, height, theme.PANEL, radius)
            self._cache = {k: v for k, v in self._cache.items() if k[0] != "banner"}  # evita crecer sin límite
            self._cache[key] = self._ctk(pil, (width, height))
        return self._cache[key]

    def news(self, item: dict, width: int, height: int):
        path = item.get("image")
        key = ("news", path or f"seed{item.get('seed', 0)}", item.get("title"), width, height)
        if key not in self._cache:
            pil = None
            if path:
                pil = _open(Path(path))
            if pil is None:
                pil = _open(assets_dir() / "news" / f"news_{item.get('seed', 0) % 3 + 1}.png")
            if pil is None:
                pil = artwork.make_news_art(int(item.get("seed", 0)))
            self._cache[key] = self._ctk(artwork.fit_cover(pil, width * 2, height * 2, theme.PANEL, 24), (width, height))
        return self._cache[key]

    def avatar(self, username: str, size: int = 36):
        skin = get_skin_for(username) or {}
        path = skin.get("path")
        try:
            stamp = Path(path).stat().st_mtime if path else 0
        except OSError:
            stamp = 0
        key = ("avatar", username, size, stamp)
        if key not in self._cache:
            pil = artwork.make_avatar(username, size * 2, path)
            self._cache[key] = self._ctk(pil, (size, size))
        return self._cache[key]
