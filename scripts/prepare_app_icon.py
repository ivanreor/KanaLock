from pathlib import Path

from PIL import Image


ICON_SOURCE = Path("assets/kanalock_on.ico")
ICON_OUTPUT = Path("build/kanalock_app.ico")
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def main() -> None:
    ICON_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(ICON_SOURCE) as img:
        rgba = img.convert("RGBA")
        # Force BMP-backed multi-size ICO entries for better Windows shell/taskbar compatibility.
        rgba.save(ICON_OUTPUT, format="ICO", sizes=ICON_SIZES, bitmap_format="bmp")
    print(str(ICON_OUTPUT))


if __name__ == "__main__":
    main()
