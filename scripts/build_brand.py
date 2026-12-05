"""Render the original vector-style printer mark to the required PNG sizes."""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "custom_components" / "print_cost" / "brand"


def render(size, dark=False):
    image = Image.new("RGBA", (1024, 1024))
    draw = ImageDraw.Draw(image)
    ink = "#D7FAF3" if dark else "#16383B"
    accent = "#54DBC1" if dark else "#087F75"
    draw.rounded_rectangle((24, 24, 1000, 1000), radius=105, outline=ink, width=48)
    draw.line((140, 230, 884, 230), fill=ink, width=40)
    draw.rounded_rectangle((420, 160, 604, 300), radius=24, fill=accent)
    draw.polygon(((470, 300), (554, 300), (512, 374)), fill=accent)
    draw.line((140, 780, 884, 780), fill=ink, width=48)
    # A print block and its growing layers, instead of a currency-specific symbol.
    for y in range(510, 750, 60):
        draw.rounded_rectangle((280, y, 744, y + 34), radius=12, fill=accent)
    draw.line((512, 400, 512, 472), fill=accent, width=24)
    draw.ellipse((140, 856, 194, 910), fill=accent)
    draw.rounded_rectangle((700, 852, 884, 914), radius=16, fill=ink)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main():
    BRAND.mkdir(parents=True, exist_ok=True)
    for dark in (False, True):
        for size in (256, 512):
            name = ("dark_" if dark else "") + "icon" + ("@2x" if size == 512 else "")
            render(size, dark).save(BRAND / f"{name}.png", optimize=True)
    print("Rendered original Print Cost icons at 256 and 512 px, light and dark.")


if __name__ == "__main__":
    main()
