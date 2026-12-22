"""Publish only named views and screen-relative bounds. No screenshots, names or test text."""
import json,os,time
from lab import P
STATE=P/'display-state.json'
def show(zh,en,**zones):
    try:
        if not (P/'board-running').exists():return
        tmp=STATE.with_suffix('.'+str(os.getpid()))
        tmp.write_text(json.dumps(dict(zh=zh,en=en,zones=zones,at=time.time()),ensure_ascii=False))
        tmp.replace(STATE)
    except OSError:pass

def bubble_zone(phone,row):
    rect=row['rect']
    top=max(.1,(rect['y']+1)/phone.h)
    end=min(.91,(rect['y']+rect['height']-1)/phone.h)
    return ['bubble',top,end-top] if .025<end-top<.17 else ['chat']
