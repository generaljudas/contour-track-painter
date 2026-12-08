"""Draw Contour's multi-resolution Windows icon using the app's brand colors."""
import math
from pathlib import Path
from PIL import Image, ImageDraw

size = 1024
image = Image.new('RGBA', (size, size))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((24, 24, 1000, 1000), radius=230, fill='#203b32')
draw.rounded_rectangle((125, 125, 899, 899), radius=160, fill='#ec9b63')
for center in (350, 512, 674):
    points = [(x, center + 58 * math.sin((x - 220) * math.pi / 292)) for x in range(220, 805, 2)]
    draw.line(points, fill='#203b32', width=62, joint='curve')
    for x, y in (points[0], points[-1]):
        draw.ellipse((x-31, y-31, x+31, y+31), fill='#203b32')
image.save(Path(__file__).resolve().parents[1] / 'app/Contour.ico', sizes=[(n,n) for n in (16,20,24,32,40,48,64,128,256)])
