"""Handle an iOS-owned permission sheet after a native Sonic tap.

Only the already-bound A-side Sonic session can enter this branch. Normal
WeChat dialogs continue to use the action-specific handler in message_actions.
"""
from message_permissions import handle
from preview import demand
from time import sleep

APP='com.tencent.xin'
OS='com.apple.springboard'
PERMISSIONS={'preview_photo':'photos','preview_video':'photos',
             'camera':'camera','voice':'microphone','location':'location','card':'contacts'}

class PromptSession:
    role='A'
    def __init__(self,driver):
        self.driver=driver
    def app(self):
        demand(not self.driver.cmd('/wda/locked',session=False),'A 已锁屏，请本人解锁。')
        return self.driver.cmd('/wda/activeAppInfo',session=False)['bundleId']
    def req(self,path,payload=None):
        demand(path in ('/wda/alert/buttons','/alert/text','/alert/accept'),'Only system prompt commands')
        demand(self.app() in (APP,OS),'不是微信权限提示。')
        return self.driver.cmd(path,payload)
    def guard(self):
        demand(self.app()==APP,'请本人处理系统弹窗后回到微信。')
    def find(self,pred):
        return self.driver.cmd('/elements',dict(using='predicate string',value=pred))

def resolve(driver,action,authorize):
    if action not in PERMISSIONS:return
    p=PromptSession(driver)
    requested=PERMISSIONS[action]
    if p.app()!=OS:return
    allowed={requested,'microphone'} if requested=='camera' else {requested}
    # Camera and microphone can be presented back to back in either order.
    seen=set()
    for _ in range(len(allowed)):
        authorize()
        kind=handle(p,requested,authorize,permitted=allowed-seen)
        if kind is None:break
        seen.add(kind)
        sleep(.45)
        if p.app()==APP:break
    p.guard()
