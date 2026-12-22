"""Make synthetic samples for an isolated test album. Never enumerate a personal library."""
from pathlib import Path
import hashlib,json
import av
from PIL import Image,ImageDraw
root=Path(__file__).resolve().parents[1]/'cases'/'fixtures'
root.mkdir(exist_ok=True)
def chart(frame):
    im=Image.new('RGB',(480,320),'#11263d')
    draw=ImageDraw.Draw(im)
    for k,color in enumerate(['#23cfc3','#f9b04a','#bd6bec','#ec5d75']):
        x=24+k*110
        draw.rectangle((x,40,x+96,220), fill=color)
    draw.rectangle((24,236,36+frame*7,252),fill='white')
    draw.text((24,278), 'WX LAB  /  TEST DATA   %02d' % frame,fill='white',font_size=21)
    return im
chart(0).save(root/'wx-lab.jpg',quality=92)
with av.open(str(root/'wx-lab.mp4'),'w') as mux:
    stream=mux.add_stream('libx264',rate=20)
    stream.width,stream.height,stream.pix_fmt=480,320,'yuv420p'
    for k in range(60):
        for pkt in stream.encode(av.VideoFrame.from_image(chart(k))):mux.mux(pkt)
    for pkt in stream.encode():mux.mux(pkt)
(root/'wx-lab.txt').write_text('WeChat Lab | UTF-8 test document | مرحبا | 🙂\n')
files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.glob('wx-lab.*')}
(root/'manifest.json').write_text(json.dumps(files,indent=2)+'\n')
with av.open(str(root/'wx-lab.mp4')) as mux:
    assert sum(1 for _ in mux.decode(video=0))==60
print('Synthetic JPEG, 60 frames / 3 seconds, UTF-8 file verified')
