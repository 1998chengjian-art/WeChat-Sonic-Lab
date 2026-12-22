"""Executed by a Sonic Python step. Never print XML, contact, credentials or message history."""
import json,sys,time,urllib.request,urllib.parse,urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
APP='com.tencent.xin'
LOCAL=Path(__file__).resolve().parents[2]/'private'
def require(ok,why):
    if not ok: raise RuntimeError(why)
def label(n):return n.get('label') or n.get('name') or ''
def kind(n):return n.tag.replace('XCUIElementType','')
def visible(n):return n.get('visible','true')=='true' and 0<=int(n.get('y','-1'))<852 and int(n.get('height','0'))>0
def matches(root,text,t=None):
    return [n for n in root.iter() if visible(n) and (not t or kind(n) in t)
            and text in (n.get('label'),n.get('name'))]
def nav(r):
    return [label(x) for x in r.iter() if kind(x)=='NavigationBar' and visible(x)]
def has(r,s):return bool(matches(r,s))
def page(r):
    if has(r,'设置') and has(r,'我') and has(r,'发现') and not has(r,'通用'):return 'me'
    if has(r,'界面与显示') and has(r,'聊天') and has(r,'账号安全'):return 'settings'
    return 'other'
class Driver:
    def __init__(self):
        self.sid=sys.argv[1]
        self.host=sys.argv[4].rstrip('/')
        parsed=urllib.parse.urlsplit(self.host)
        require(parsed.hostname in ('localhost','127.0.0.1') and parsed.scheme=='http','Invalid WDA endpoint')
        self.http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.library=json.loads(Path(__file__).with_name('sonic.json').read_text())['elements']
    def cmd(self,path,data=None,session=True):
        url=self.host+('/session/'+self.sid if session else '')+path
        req=urllib.request.Request(url,headers={'Content-Type':'application/json'},data=None if data is None else json.dumps(data).encode())
        for attempt in range(2):
            try:
                with self.http.open(req,timeout=20) as res:return json.load(res)['value']
            except urllib.error.HTTPError as ex:raise RuntimeError('WDA '+str(ex.code)+' '+path.split('/')[1]) from None
            except (OSError,ValueError):
                if data is not None or attempt:raise RuntimeError('WDA connection interrupted, no action replayed') from None
                time.sleep(.25)
    def front(self):
        require(not self.cmd('/wda/locked',session=False),'Unlock iPhone')
        require(self.cmd('/wda/activeAppInfo',session=False)['bundleId']==APP,'WeChat is not in front')
    def tree(self):
        self.front()
        r=ET.fromstring(self.cmd('/source?excluded_attributes=visible,accessible,focused,index'))
        alerts=[x for x in r.iter() if visible(x) and kind(x)=='Alert']
        if alerts:
            a=alerts[0]
            contents=' '.join(label(n) for n in a.iter())
            if any(k in contents for k in ('评分','评价微信','给微信打分')) and has(a,'以后再说'):
                self.cmd('/alert/accept',{'name':'以后再说'})
                print('Dismissed rating prompt')
                time.sleep(.5)
                return ET.fromstring(self.cmd('/source?excluded_attributes=visible,accessible,focused,index'))
            raise RuntimeError('Unexpected dialog. No permission or destructive action accepted.')
        return r
    def wait(self,test,message,seconds=8):
        end=time.monotonic()+seconds
        while True:
            r=self.tree()
            if test(r):return r
            if time.monotonic()>end:raise RuntimeError(message)
            time.sleep(.25)
    def select(self,name):
        typ,path=self.library[name]
        return self.element(path,{'accessibilityId':'accessibility id','nsPredicate':'predicate string'}[typ])
    def element(self,value,using='accessibility id'):
        found=self.cmd('/elements',dict(using=using,value=value))
        require(len(found)==1,'Expected one matching control')
        ref=next(iter(found[0].values()))
        return '/element/'+ref
    def click(self,path):
        self.front()
        require(self.cmd(path+'/displayed') is True,'Hidden control')
        self.cmd(path+'/click',{})
    def back(self):
        r=self.tree()
        require(page(r)!='me','Already on Me')
        require(has(r,'返回'),'Back control missing')
        self.click(self.element("type == 'XCUIElementTypeButton' AND label == '返回' AND rect.x < 76 AND rect.y < 120",'predicate string'))
    def enter(self):
        self.cmd('/appium/settings',{'settings':{'waitForIdleTimeout':0,'animationCoolOffTimeout':0.15,'snapshotMaxDepth':20}})
        r=self.tree()
        if page(r)=='other' and has(r,'我') and has(r,'发现'):
            self.click(self.element('我'))
            r=self.wait(lambda r:page(r)=='me','Me tab unavailable')
        if page(r)=='me':
            self.click(self.select('我页·设置'))
        elif page(r)!='settings':
            require(any(has(r,k) for k in ('聊天背景','多语言','微信密码','系统消息通知','添加我的方式','授权管理','系统权限','使用移动网络改善通话语音质量')),'Please return to Me')
            self.back()
        self.wait(lambda r:page(r)=='settings','Settings main sections not found')
        print('Settings landmark verified')
    def leave(self):
        self.back()
        self.wait(lambda r:page(r)=='me','Expected Me after cleanup')
        print('Returned to Me')
def run(action):
    if action=='paired_live':
        require(len(sys.argv)>=5,'04 must run from Sonic on the bound iPhone')
        sys.path.insert(0,str(LOCAL.parent/'submission/tools'))
        if not (LOCAL/'paired-once').is_file():
            import native_calls
            return native_calls.execute(Driver())
        import paired_live
        return paired_live.run(Driver())
    if action=='paired_check':
        sys.path.insert(0,str(LOCAL.parent/'submission/tools'))
        import paired_check
        return paired_check.from_agent(Driver())
    if action=='gate' or action=='contact' or action not in ('settings','back','restore'):
        import wx_messages
        return wx_messages.dispatch(action)
    d=Driver()
    if action=='settings':d.enter()
    elif action=='back':
        d.back()
        d.wait(lambda r:page(r)=='settings','Did not return to Settings')
        print('Returned to Settings')
    else:d.leave()
