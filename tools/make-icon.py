"""Generates makemyexe/app.ico: a Fluent-blue rounded square with the white 'package' glyph. Run once; the .ico is committed."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

out = Path(__file__).resolve().parents[1] / "makemyexe" / "app.ico"
S = 256
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((8, 8, S - 8, S - 8), radius=48, fill="#0067C0")
font = ImageFont.truetype(r"C:\Windows\Fonts\SegoeIcons.ttf", 150)
d.text((S / 2, S / 2 + 4), "\uE7B8", font=font, fill="white", anchor="mm")
im.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(out)
