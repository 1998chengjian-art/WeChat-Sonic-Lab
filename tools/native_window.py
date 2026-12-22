"""Open the unmodified local Sonic web client in an isolated Chrome session."""
import argparse
import json
import subprocess
from playwright.sync_api import Error, sync_playwright
from lab import P, db
import platform_api as svc

ORIGIN = 'http://127.0.0.1:19840'


def target():
    config = P/'active-project'
    raw = config.read_text().strip() if config.exists() else '1'
    if not raw.isdecimal() or not db('select project_name from projects where id='+raw):
        raise SystemExit('演示项目未找到，请检查本机 19840 实例。')
    return raw


def layout():
    try:
        # Stage Manager and manually moved windows can shift the preview from
        # the nominal 56/44 split. Read only the bounds of our preview.
        expr = ('ObjC.import("AppKit"); ObjC.import("CoreGraphics"); '
                'var f=$.NSScreen.mainScreen.visibleFrame; '
                'var wins=ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1,0))); '
                'var panes=wins.filter(w=>w.kCGWindowLayer===0 && w.kCGWindowOwnerName==="WeChat Lab USB"); '
                'var left=panes.length?panes[0].kCGWindowBounds.X:0; '
                'JSON.stringify([f.origin.x,f.origin.y,f.size.width,f.size.height,$.NSScreen.mainScreen.frame.size.height,left])')
        raw = subprocess.check_output(['/usr/bin/osascript','-l','JavaScript','-e',expr],timeout=5)
        x,y,w,h,top,left = json.loads(raw)
        available = left-x-14 if x+560<left<x+w else w*.56-6
        return int(x+3), int(top-h-y+2), int(available), int(h-6)
    except (OSError,ValueError,subprocess.SubprocessError):
        return 0,28,990,840


def login():
    svc.connect()
    return {'cookies':[], 'origins':[{'origin':ORIGIN,'localStorage':[
        {'name':'SonicToken','value':svc.token},
        {'name':'__LOCALE__','value':json.dumps({'locale':'zh_CN'})}]}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--learn',action='store_true')
    args=parser.parse_args()
    project=target()
    url=ORIGIN+'/Home/'+project+('/IOSTestCase' if args.learn else '/TestSuites')
    x,y,width,height=layout()
    state=login()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=args.check,
            args=[f'--window-position={x},{y}',f'--window-size={width},{height}','--lang=zh-CN'])
        options={'viewport':{'width':width,'height':height-118}} if args.check else {'no_viewport':True}
        ctx=browser.new_context(storage_state=state,locale='zh-CN',**options)
        page=ctx.new_page()
        page.goto(url,wait_until='domcontentloaded',timeout=20000)
        page.get_by_text('添加用例' if args.learn else '添加测试套件',exact=True).first.wait_for(timeout=16000)
        if page.url!=url:raise RuntimeError('Check the local Sonic address')
        print('已打开原生 Sonic',url,flush=True)
        if args.check:
            page.wait_for_timeout(900)
            print('检查通过。屏幕布局',width,height,'，未运行任何用例。')
            browser.close()
            return
        print('保留此终端窗口，可最小化。关闭全部演示浏览器窗口后自动退出。',flush=True)
        try:
            while browser.is_connected() and ctx.pages:
                try:
                    ctx.pages[0].wait_for_timeout(500)
                except Error:
                    if not browser.is_connected() or not ctx.pages:
                        break
                    if not ctx.pages[0].is_closed():
                        raise
        except KeyboardInterrupt:
            pass
        finally:
            if browser.is_connected():browser.close()


if __name__=='__main__':
    main()
