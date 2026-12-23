"""Verify the known four-band fixtures on WeChat's custom iOS picker without listing the user's photos."""
import io
import itertools
import subprocess
import time
from PIL import Image
from lab import R
from prepare_assets import CHART_COLORS, is_chart
from preview import demand

def tiles(frame,width,height):
    im=frame.convert('RGB').resize((width,height))
    pitch=(width+2)/4
    out=[]
    for col in range(4):
        x=round(col*pitch)
        side=round(pitch-2)
        def band(y):
            return all(max(abs(a-b) for a,b in zip(im.getpixel((x+int(fr*side),y)),color))<55
                       for fr,color in zip((.1,.33,.65,.9),CHART_COLORS))
        ys=[y for y in range(90,height-66) if band(y)]
        for _,group in itertools.groupby(enumerate(ys),lambda pair:pair[1]-pair[0]):
            rows=[y for i,y in group]
            if not side*.3<=len(rows)<=side*.62:continue
            y=rows[-1]-round(side*.62)
            if y<100 or y+side>height-64:continue
            sx,sy=frame.width/width,frame.height/height
            crop=frame.crop((round(x*sx),round(y*sy),round((x+side)*sx),round((y+side)*sy)))
            if is_chart(crop):out.append(((x,y,side),crop))
    return out

def duration(crop):
    # A full thumbnail OCR joins the custom 0:03 badge to the test chart footer.
    # Limit the text recognizer to the lower-left badge itself.
    binary=io.BytesIO()
    crop.save(binary,format='PNG')
    labels=['0:03','00:03','0：03','00：03']
    for roi in [(.059,.735,.334,.152),(.074,.745,.312,.13),(.035,.70,.41,.182)]:
        data=subprocess.check_output([R/'bin/locate',*map(str,roi),*labels],
                                     input=binary.getvalue(),timeout=5).decode().splitlines()
        if len(data)==1:return True
    return False

class _IncompleteTiles(RuntimeError):
    """Only an unselected picker with too few loaded fixtures may be re-read."""

def picker(phone,frame):
    anchors=phone.region(['最近项目','所有照片','预览','原图','发送','发送(1)','发送（1）'],(0,.1,1,.9))
    words={s for s,x,y in anchors}
    demand({'预览','原图','发送'}<=words and words & {'最近项目','所有照片'} and
           not words & {'发送(1)','发送（1）'},'相册未打开或已有勾选，不发送。')
    tiles_found=tiles(frame,phone.w,phone.h)
    count=len(tiles_found)
    if count<2:
        raise _IncompleteTiles(f'相册仅识别到 {count}/2 张测试素材，未点击。')
    demand(count==2,f'识别到 {count} 张测试素材，目标不唯一，未点击。')
    selected={}
    for pos,crop in tiles_found:
        key='video' if duration(crop) else 'photo'
        demand(key not in selected,'无法区分图片与 3 秒视频。')
        selected[key]=pos
    return selected

def open_preview(ui,action):
    p=ui.p
    demand(p.role=='A' and action in ('photo','video'),'只能从 A 机选择测试素材。')
    def check_peer():
        demand(len(p.region([p.peer],(.12,.04,.76,.10)))==1,'相册上方不是本轮单聊，停止。')
    # Thumbnails can load after the controls. Retry reads only until the
    # first complete pair, never a changed pair, a tap, or an outgoing send.
    for attempt in range(3):
        check_peer()
        try:
            first=picker(p,ui.shot())
            break
        except _IncompleteTiles as exc:
            if attempt==2:
                raise
            print(exc,'只重新读取相册。',flush=True)
            time.sleep(.35)
    check_peer()
    again=picker(p,ui.shot())
    demand(again==first,'相册顺序变化。')
    frame=ui.shot()
    positions=[r for r,c in tiles(frame,p.w,p.h)]
    demand(len(positions)==2 and set(positions)==set(first.values()),'预览素材位置已变化。')
    x,y,side=first[action]
    p.guard()
    p.req('/wda/tap',{'x':int(x+.5*side),'y':int(y+.42*side)})

def verify_preview(ui,action):
    p=ui.p
    shot=ui.shot()
    w,h=shot.size
    crop=shot.crop((0,(h-w*2//3)//2,w,(h+w*2//3)//2))
    demand(is_chart(crop),'预览不是本轮测试色卡，停止。')
    p.one("type == 'XCUIElementTypeButton' AND label == '编辑' AND visible == 1 AND rect.y > 450")
    p.one("type == 'XCUIElementTypeButton' AND label IN {'发送','发送(1)','发送（1）','发送 (1)'} AND enabled == 1 AND visible == 1 AND rect.y > 450")
    player=p.find("type == 'XCUIElementTypeButton' AND label IN {'播放','暂停','播放视频','暂停播放'} AND visible == 1")
    if action=='photo':
        demand(not player,'图片预览出现了视频播放控件。')
        p.one("type == 'XCUIElementTypeButton' AND label == '原图' AND visible == 1")
    elif action=='video':
        demand(len(player)==1,'测试视频预览缺少唯一播放控件，未发送。')
    else:
        raise RuntimeError('Unexpected gallery action')
