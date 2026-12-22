"""Two deterministic, original WeChat test fixtures. No phone or personal album is read."""
from pathlib import Path
import json
from hashlib import sha256
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]/'cases'/'stickers'
NAMES={'sticker':'WX-S.png','gif':'WX-G.gif'}
LABELS={'sticker':'WX-S','gif':'WX-G'}
# High-contrast outline, ear pads, display, antenna light. Only the GIF blinks.
INK=(14,32,55)
WHITE=(249,251,240)
PALETTES={'sticker':((0,173,149),(249,183,48)), 'gif':((113,71,219),(255,135,81))}

def frame(kind,k=0):
    outer,accent=PALETTES[kind]
    image=Image.new('RGB',(240,240),outer)
    d=ImageDraw.Draw(image)
    d.rectangle((116,38,124,70),fill=INK)
    d.ellipse((106,20,134,48),fill=accent,outline=INK,width=4)
    d.rounded_rectangle((13,91,226,149),16,fill=INK)
    d.rounded_rectangle((19,97,220,143),10,fill=accent)
    d.rounded_rectangle((36,56,204,192),39,fill=INK)
    d.rounded_rectangle((43,63,197,185),33,fill=WHITE)
    d.rounded_rectangle((56,79,184,147),24,fill=INK)
    dx=[0,5,10,5,0,-5,-10,-5][k]
    for x in (92,148):
        if k not in (2,6):
            d.ellipse((x-10+dx,96,x+10+dx,130),fill=accent)
        else:
            d.rounded_rectangle((x-11,110,x+11,116),3,fill=accent)
    d.arc((99,141,141,171),10,170,fill=INK,width=5)
    d.rounded_rectangle((68,202,172,221),9,fill=INK)
    if kind=='gif':
        x=80+20*[0,1,2,3,4,3,2,1][k]
        d.ellipse((x-7,204,x+7,218),fill=accent)
    else:
        d.rounded_rectangle((76,207,164,216),4,fill=accent)
    return image

def make():
    ROOT.mkdir(exist_ok=True)
    frame('sticker').save(ROOT/NAMES['sticker'])
    frames=[frame('gif',k) for k in range(8)]
    frames[0].save(ROOT/NAMES['gif'],save_all=True,append_images=frames[1:],
                   loop=0,duration=170,optimize=False,disposal=2)
    manifest={name:sha256((ROOT/name).read_bytes()).hexdigest() for name in NAMES.values()}
    (ROOT/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    validate()

def validate(folder=ROOT):
    manifest=json.loads((folder/'manifest.json').read_text())
    if set(manifest)!=set(NAMES.values()):raise ValueError('Unexpected fixture manifest')
    for kind,name in NAMES.items():
        p=folder/name
        if p.is_symlink() or p.stat().st_size>400000 or sha256(p.read_bytes()).hexdigest()!=manifest[name]:
            raise ValueError('Sticker file changed')
        with Image.open(p) as im:
            if im.size!=(240,240) or im.n_frames!=(8 if kind=='gif' else 1):
                raise ValueError('Sticker dimensions or duration changed')
            for n in range(im.n_frames):
                im.seek(n)
                # Compare decoded frames, not just file names, on the host.
                if im.convert('RGB').tobytes()!=frame(kind,n).tobytes():
                    raise ValueError('Unexpected sticker pixels')
    return manifest

if __name__=='__main__':
    make()
    print('WX-S PNG and WX-G looping GIF verified.')
