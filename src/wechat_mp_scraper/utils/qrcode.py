from io import BytesIO
import shutil

from PIL import Image

DEFAULT_MAX_WIDTH = 72
MIN_MAX_WIDTH = 16


def render_qrcode_ascii(image_bytes: bytes, *, max_width: int | None = None) -> str:
    image = Image.open(BytesIO(image_bytes)).convert("L")
    image = _scale_for_terminal(image, max_width=max_width)
    width, height = image.size
    pixels = image.load()

    rows: list[str] = []
    for y in range(0, height, 2):
        row_chars: list[str] = []
        for x in range(width):
            top = pixels[x, y] < 128
            bottom = False
            if y + 1 < height:
                bottom = pixels[x, y + 1] < 128

            if top and bottom:
                row_chars.append("█")
            elif top:
                row_chars.append("▀")
            elif bottom:
                row_chars.append("▄")
            else:
                row_chars.append(" ")
        rows.append("".join(row_chars).rstrip())

    return "\n".join(rows) + "\n"


def _scale_for_terminal(image: Image.Image, *, max_width: int | None) -> Image.Image:
    terminal_width = shutil.get_terminal_size(fallback=(80, 24)).columns
    effective_max_width = max_width if max_width is not None else min(
        DEFAULT_MAX_WIDTH,
        max(MIN_MAX_WIDTH, terminal_width - 2),
    )
    effective_max_width = max(MIN_MAX_WIDTH, effective_max_width)

    if image.width <= effective_max_width:
        return image

    scale = effective_max_width / image.width
    target_height = max(1, round(image.height * scale))
    return image.resize(
        (effective_max_width, target_height),
        resample=Image.Resampling.BOX,
    )
