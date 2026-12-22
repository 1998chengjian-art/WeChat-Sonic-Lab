"""Locate only the generated robots, including when a WeChat cell has no accessible label.

All frames stay in memory. An unrecognised or ambiguous picker is never a tap target.
"""
from functools import lru_cache
import base64,io,re,time
import xml.etree.ElementTree as ET
from PIL import Image,ImageChops,ImageStat
from preview import demand
from sticker_fixtures import LABELS,PALETTES,frame

def screen(p,checked=False):
    if not checked:p.guard()
    with Image.open(io.BytesIO(base64.b64decode(p.request('/screenshot')))) as im:
        return im.convert('RGB').resize((p.w,p.h))

@lru_cache(maxsize=2)
def references(kind):
    return [frame(kind,n).resize((32,32)) for n in range(8 if kind=='gif' else 1)]

def diff(crop,kind):
    crop=crop.resize((32,32))
    return min((sum(ImageStat.Stat(ImageChops.difference(crop,im)).mean)/3,k)
               for k,im in enumerate(references(kind)))

def locate(im,kind,minimum=34,maximum=190):
    """Match the full square content, independent of gallery order, theme and frame."""
    im=im.convert('RGB')
    channels=[plane.point([255 if abs(i-color)<36 else 0 for i in range(256)])
              for plane,color in zip(im.split(),PALETTES[kind][0])]
    pixels=ImageChops.darker(ImageChops.darker(*channels[:2]),channels[2]).tobytes()
    width,height=im.size
    spans=re.compile(b'\xff{%d,}' % minimum)
    found=[]
    # The first uninterrupted stripe of the border determines a candidate square.
    # Check plausible insets for iOS rounded corners and scaled thumbnails.
    seen=set()
    for y in range(0,height-minimum+1,2):
        for run in spans.finditer(pixels[y*width:(y+1)*width]):
            x=run.start()
            size=run.end()-x
            if size>maximum or y+size>height+5:continue
            if any((x,yy,size) in seen for yy in range(y-4,y,2)):
                seen.add((x,y,size))
                continue
            seen.add((x,y,size))
            if any(abs(x+size/2-cx)<side*.4 and abs(y+size/2-cy)<side*.4
                   for cx,cy,side,_ in found):continue
            trials=[]
            for off in (0,-2,-round(size*.045),-round(size*.08)):
                top=max(0,y+off)
                if top+size>height:continue
                crop=im.crop((x,top,x+size,top+size))
                score,phase=diff(crop,kind)
                trials.append((score,top,phase))
            if not trials:continue
            score,top,phase=min(trials)
            if score<18:
                found.append((x+size//2,top+size//2,size,phase))
    return found

def match_chat(p,rect,bottom,kind):
    """Match only the direction-checked newest bubble. For a GIF prove movement."""
    left,top=max(0,rect['x']),max(93,rect['y'])
    right=min(p.w,rect['x']+rect['width'])
    end=min(bottom,rect['y']+rect['height'])
    if min(right-left,end-top)<34:return False
    phases=set()
    origin=None
    waits=(0,.06,.22,.33,.13,.26) if kind=='gif' else (0,)
    for delay in waits:
        time.sleep(delay)
        hits=locate(screen(p,checked=delay>0).crop((left,top,right,end)),kind,minimum=40)
        if len(hits)!=1:return False
        x,y,size,index=hits[0]
        if origin is not None and (x,y,size)!=origin:return False
        origin=x,y,size
        phases.add(index)
        if kind=='sticker' or len(phases)>1:return True
    return False

def heart(im):
    """Only the unobscured, outline heart on the bound 15 Pro's emoji tab strip."""
    i=im.convert('L')
    marks=[(128,484),(140,484),(134,487),(124,489),(143,489),
           (126,494),(141,494),(130,498),(137,498),(134,501)]
    empty=[(128,489),(134,492),(140,489),(125,498),(142,498)]
    def dark(x,y):
        return min(i.crop((x-1,y-1,x+2,y+2)).getdata())<140
    return all(dark(x,y) for x,y in marks) and all(not dark(x,y) for x,y in empty)

def panel(p):
    # Querying all visible cells with XCTest can time out on large sticker packs.
    # Use a shallow snapshot for just the header and toolbar. Do not retain the XML.
    demand(p.role=='A' and (p.w,p.h)==(393,852),'先校准 A 端表情面板。')
    p.guard()
    root=ET.fromstring(p.req('/source?excluded_attributes=visible,accessible,focused,index'))
    nodes=list(root.iter())
    def at(q,x,y):
        return abs(int(q.get('x','-100'))-x)<5 and abs(int(q.get('y','-100'))-y)<5
    demand(not any(q.tag.endswith('Alert') for q in nodes),'表情面板有弹窗。')
    demand(sum(q.tag.endswith('Other') and q.get('label')==p.peer and 20<int(q.get('y',0))<110
               for q in nodes)==1,'单聊联系人已变化。')
    for label,x in [('键盘',309),('更多',353)]:
        demand(sum(q.tag.endswith('Button') and q.get('label')==label and at(q,x,422)
                   for q in nodes)==1,'微信表情工具栏未就绪。')
    demand(sum(q.tag.endswith('TextView') and at(q,54,423) and not q.get('value') for q in nodes)==1,
           '输入栏有草稿或已切换。')
    im=screen(p)
    demand(heart(im),'收藏页签被遮挡或布局已改变。')
    return im

def favorites(p):
    im=panel(p)
    def selected():
        return len(p.region(['添加的单个表情'],(0,.61,.72,.10)))==1
    if not selected():
        # This point is on the heart tab only, never on a sticker.
        panel(p)
        p.req('/wda/tap',dict(x=134,y=492))
        time.sleep(.65)
        demand(selected(),'找不到添加的单个表情。')
        im=panel(p)
    return im

def candidates(im):
    # Use the first fully visible row in this calibrated panel. Never select by index.
    output={}
    for kind in LABELS:
        hits=locate(im.crop((0,570,393,807)),kind,minimum=52,maximum=74)
        demand(len(hits)==1,'测试表情缺失、被遮挡或重复。')
        x,y,size,_=hits[0]
        demand(30<x<363 and 32<=y<=197,'测试表情不完整。')
        output[kind]=(x,y+570)
    a,b=output.values()
    demand(abs(a[0]-b[0])+abs(a[1]-b[1])>75,'测试表情位置重叠。')
    return output

def choose(ui,kind):
    from paired_check import require_clear
    p=ui.p
    first=candidates(favorites(p))
    def send():
        require_clear(p)
        latest=candidates(panel(p))
        demand(first==latest,'表情面板已移动，停止。')
        x,y=latest[kind]
        p.req('/wda/tap',dict(x=x,y=y))
        time.sleep(.6)
    ui.once(send)
