"""Render the editor's inline logo as a multi-resolution Windows icon."""
from io import BytesIO
from pathlib import Path
import re
from xml.etree import ElementTree

from PIL import Image
from resvg_py import svg_to_bytes

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def main():
    editor = (ROOT / 'app/ui/index.html').read_text(encoding='utf-8')
    mark = re.search(r'<svg class="mark".*?</svg>', editor, re.DOTALL)
    if not mark:
        raise ValueError('Missing Contour logo in the editor header')
    # Set the icon layout independently of the header's display size.
    logo = ElementTree.fromstring(mark[0])
    logo.attrib.update(x='4', y='6.5', width='36', height='33')
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 44 44">
        <rect width="44" height="44" rx="10" fill="#123c31"/>
        {ElementTree.tostring(logo, encoding='unicode')}
    </svg>"""
    png = svg_to_bytes(svg_string=svg, width=1024, height=1024)
    with Image.open(BytesIO(png)) as image:
        image.save(ROOT / 'app/Contour.ico', sizes=[(n, n) for n in SIZES])


if __name__ == '__main__':
    main()
