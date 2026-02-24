from pathlib import Path
import argparse

from PIL import Image


ICON_SIZES = [
    (16, 16),
    (20, 20),
    (24, 24),
    (32, 32),
    (40, 40),
    (48, 48),
    (64, 64),
    (96, 96),
    (128, 128),
    (256, 256),
]


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare a Windows app icon for PyInstaller.")
    parser.add_argument("--source", default="assets/kanalock_on.ico")
    parser.add_argument("--output", default="build/kanalock_app.ico")
    return parser.parse_args()


def _best_frame_rgba(icon_source: Path) -> Image.Image:
    with Image.open(icon_source) as img:
        frame_count = getattr(img, "n_frames", 1)
        best_frame: Image.Image | None = None
        best_area = -1

        for index in range(frame_count):
            img.seek(index)
            candidate = img.copy().convert("RGBA")
            area = candidate.width * candidate.height
            if area > best_area:
                best_area = area
                best_frame = candidate

        if best_frame is None:
            raise RuntimeError(f"No icon frame found in {icon_source}")

        return best_frame


def main() -> None:
    args = _parse_args()
    icon_source = Path(args.source)
    icon_output = Path(args.output)

    icon_output.parent.mkdir(parents=True, exist_ok=True)
    rgba = _best_frame_rgba(icon_source)
    with rgba:
        # Keep 256px explorer-friendly icon frames available for large/extra-large views.
        rgba.save(icon_output, format="ICO", sizes=ICON_SIZES)
    print(str(icon_output))


if __name__ == "__main__":
    main()
