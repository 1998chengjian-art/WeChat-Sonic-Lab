"""Positive recognition of the compact WeChat invitation, never a generic banner."""
from io import BytesIO
import base64

def clear_buttons(p,answer,decline):
    # Confirm the centers still show a visible green/red pair. The floating
    # AssistiveTouch circle need not be present in the accessibility tree.
    try:
        from PIL import Image
        p.guard()
        with Image.open(BytesIO(base64.b64decode(p.request('/screenshot')))) as im:
            def coverage(button,green):
                r=button['rect']
                if not (24<=r['width']<p.w*.34 and 24<=r['height']<96):return False
                cx,cy=r['x']+r['width']/2,r['y']+r['height']/2
                good=0
                for i in range(-8,9):
                    for j in range(-8,9):
                        x=int((cx+i*r['width']/22)*im.width/p.w)
                        y=int((cy+j*r['height']/22)*im.height/p.h)
                        red,g,b=im.getpixel((x,y))[:3]
                        good+=((g>112 and g-red>40 and g-b>12) if green else
                               (red>140 and red-g>45 and red-b>38))
                return good>68
            return coverage(answer,True) and coverage(decline,False)
    except Exception:return False
