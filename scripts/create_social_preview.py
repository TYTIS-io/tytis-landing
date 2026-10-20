"""Create the share card from original brand artwork and the actual app preview."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[1]
canvas = Image.new('RGB', (1200, 630), '#080f1a')
draw = ImageDraw.Draw(canvas)
for y in range(630):
    t = y / 629
    draw.line((0,y,1200,y), fill=(8+int(5*t),15+int(8*t),26+int(12*t)))
font = '/System/Library/Fonts/Supplemental/Arial.ttf'
bold = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'
def label(x,y,text,size,color='#eaf1f7',weight=False):
    draw.text((x,y),text,font=ImageFont.truetype(bold if weight else font,size),fill=color)
logo = Image.open(ROOT/'public/brand/tytis-full-dark.png').convert('RGBA')
logo = logo.crop(logo.getbbox())
logo.thumbnail((220,65),Image.Resampling.LANCZOS)
canvas.paste(logo,(64,48),logo)
label(64,188,'Your cameras.',53,weight=True)
label(64,252,'A clearer case.',53,'#b9d9f3',True)
label(64,345,'Local processing.',25,'#aab9c8')
label(64,383,'Your team verifies matches.',25,'#aab9c8')
preview = Image.open(ROOT/'public/media/tytis-app-preview.jpg').convert('RGB')
preview = ImageOps.contain(preview,(560,340),Image.Resampling.LANCZOS)
x,y=602,168
# Keep the app screenshot intact, including its original aspect ratio.
draw.rounded_rectangle((x-9,y-9,x+preview.width+9,y+preview.height+9),radius=18,fill='#152335',outline='#34475b',width=2)
canvas.paste(preview,(x,y))
draw.line((64,530,1136,530),fill='#29394a',width=1)
label(64,563,'CAMERA ALERTS  /  FOOTAGE SEARCH  /  CASE EVIDENCE',19,'#b9cbdc')
label(1040,563,'tytis.io',19,'#b9cbdc')
output=ROOT/'public/social/tytis-preview.jpg'
output.parent.mkdir(parents=True,exist_ok=True)
canvas.save(output,quality=93,optimize=True)
print(output)
