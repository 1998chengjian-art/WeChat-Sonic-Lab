"""Keep a local launcher open until both phones show the chosen app. No app switching."""
import time
from pair import get

def wait_for_wechat(timeout=180):
    stop=time.monotonic()+timeout
    previous=None
    while True:
        ready=[]
        for role in 'AB':
            try:
                if not get(role,'/wda/locked') and get(role,'/wda/activeAppInfo')['bundleId']=='com.tencent.xin':
                    ready.append(role)
            except (OSError,ValueError,KeyError,TypeError):
                pass
        if ready==['A','B']:return
        if time.monotonic()>=stop:raise SystemExit('等待超时。两台都进入微信后请重新打开同屏演示。')
        if ready!=previous:
            missing='、'.join(role for role in 'AB' if role not in ready)
            print('正在等待 '+missing+'。请解锁，回到微信「我」页。三分钟内会自动继续，无需重新点击。',flush=True)
            previous=ready
        time.sleep(2)

if __name__=='__main__':wait_for_wechat()
