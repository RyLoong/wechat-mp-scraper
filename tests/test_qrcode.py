from io import BytesIO

from PIL import Image

from wechat_mp_scraper.utils.qrcode import render_qrcode_ascii


def test_render_qrcode_ascii_caps_output_width() -> None:
    image = Image.new("1", (120, 120), 1)

    for y in range(20, 100):
        for x in range(20, 100):
            if (x // 8 + y // 8) % 2 == 0:
                image.putpixel((x, y), 0)

    buffer = BytesIO()
    image.save(buffer, format="PNG")

    rendered = render_qrcode_ascii(buffer.getvalue(), max_width=48)
    lines = [line for line in rendered.splitlines() if line]

    assert lines
    assert max(len(line) for line in lines) <= 48
