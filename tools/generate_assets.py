import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.gui import artwork 

OUT = ROOT / "assets"


def main() -> None:
    (OUT / "icons").mkdir(parents=True, exist_ok=True)
    (OUT / "news").mkdir(parents=True, exist_ok=True)
    logo = artwork.make_logo(512)
    logo.save(OUT / "logo.png")
    logo.resize((256, 256), artwork.LANCZOS).save(OUT / "icon.png")
    logo.save(OUT / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    artwork.make_banner(1600, 520).save(OUT / "banner.png", optimize=True)
    for i, seed in enumerate((3, 11, 19), start=1):
        artwork.make_news_art(seed, 640, 360).save(OUT / "news" / f"news_{i}.png", optimize=True)
    for name in artwork.ICONS:
        artwork.draw_icon(name, 64, "#ffffff").save(OUT / "icons" / f"{name}.png")
    print(f"Assets generados en {OUT}")


if __name__ == "__main__":
    main()
