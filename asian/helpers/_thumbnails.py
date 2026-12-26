# AsianXMusic "Now Playing" card
import asyncio
import colorsys
import os
import unicodedata

import aiohttp
from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from asian import app, config
from asian.helpers import Track

WHITE, GREY = (255, 255, 255), (190, 190, 205)


def palette(art: Image.Image, theme: str = "") -> tuple[tuple, tuple]:
    """Do accent rang: THEME_COLOR se, warna gaane ke cover se."""
    try:
        base = ImageColor.getrgb(theme)[:3]
    except ValueError:
        base = art.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in base))
    if not theme:
        s, v = max(s, 0.55), 1.0  # dull cover par bhi chamakdaar
    return tuple(
        tuple(int(c * 255) for c in colorsys.hsv_to_rgb((h + shift) % 1, s, v)) for shift in (0, 0.14)
    )


class Thumbnail:
    def __init__(self):
        bold, light = "asian/helpers/Raleway-Bold.ttf", "asian/helpers/Inter-Light.ttf"
        self.title = ImageFont.truetype(bold, 42)
        self.brand = ImageFont.truetype(bold, 26)
        self.small = ImageFont.truetype(light, 28)
        self.session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))

    async def close(self) -> None:
        if self.session:
            await self.session.close()

    async def generate(self, song: Track) -> str:
        output = f"cache/{song.id}.png"
        if os.path.exists(output):
            return output
        temp = f"cache/temp_{song.id}.jpg"
        try:
            async with self.session.get(song.thumbnail) as resp:
                resp.raise_for_status()
                with open(temp, "wb") as f:
                    f.write(await resp.read())
            # image ka kaam alag thread mein, taaki bot atke nahi
            await asyncio.to_thread(self._draw, song, temp, output)
            return output
        except Exception:
            return config.DEFAULT_THUMB
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    def _fit(self, draw, text: str, font, width: int) -> str:
        if draw.textlength(text, font=font) <= width:
            return text
        while text and draw.textlength(text + "…", font=font) > width:
            text = text[:-1]
        return text + "…"

    def _draw(self, song: Track, source: str, output: str) -> None:
        art = Image.open(source).convert("RGB")
        accent, accent2 = palette(art, config.THEME_COLOR)
        base = ImageOps.fit(art, (1280, 720)).filter(ImageFilter.GaussianBlur(30))
        base = ImageEnhance.Brightness(base).enhance(0.35).convert("RGBA")

        cover = ImageOps.fit(art, (880, 460), Image.Resampling.LANCZOS)
        mask = Image.new("L", cover.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 879, 459), radius=28, fill=255)
        draw = ImageDraw.Draw(base)
        draw.rounded_rectangle((195, 25, 1085, 495), radius=33, fill=accent)
        base.paste(cover, (200, 30), mask)

        draw.text((80, 525), self._fit(draw, song.title or "", self.title, 1120), font=self.title, fill=WHITE)
        info = " • ".join(x for x in (song.channel_name, song.view_count) if x)
        draw.text((80, 580), self._fit(draw, info, self.small, 850), font=self.small, fill=GREY)
        draw.text((1200, 580), unicodedata.normalize("NFKC", app.name), font=self.brand, fill=accent, anchor="ra")

        for x in range(80, 1200, 4):
            t = (x - 80) / 1120
            color = tuple(int(a + (b - a) * t) for a, b in zip(accent, accent2))
            draw.line([(x, 645), (x + 4, 645)], fill=color, width=8)
        draw.ellipse((370, 633, 394, 657), fill=WHITE)
        draw.text((80, 668), "0:00", font=self.small, fill=GREY)
        draw.text((1200, 668), song.duration or "LIVE", font=self.small, fill=GREY, anchor="ra")
        base.convert("RGB").save(output)
