"""Bound WeChat contacts preview. Only search, open exact match and inspect controls."""
from lab import B, R, P, db
from wda_session import paths, ready, bound
import base64, json, re, subprocess as sp, sys, time, urllib.request, urllib.error, xml.etree.ElementTree as ET
from http.client import IncompleteRead, RemoteDisconnected
import socket

class WeChatNotForeground(RuntimeError):
    """Distinguish a foreground transition from a lock, wrong chat or alert."""
    def __init__(self,role):
        self.role=role
        super().__init__(role+' put WeChat in front')

class DriverUnavailable(RuntimeError):
    """Loss of a WDA response. The caller must not replay a device action."""
    def __init__(self, message='driver unavailable', *, transient=False):
        super().__init__(message)
        self.transient=transient

def demand(ok,msg):
    if not ok:raise RuntimeError(msg)

def exact(s):
    demand(bool(re.fullmatch(r'[一-龥a-zA-Z0-9 _.-]{1,32}',s)),'Unsupported alias')
    return "(label == '"+s+"' OR name == '"+s+"')"

def contact_rows(tree,peer):
    matches=[]
    for c in tree.iter('XCUIElementTypeCell'):
        names=[a.get('label') or a.get('name') for a in c.iter()]
        if peer in names and '联系人' in names and '群聊' not in names and '聊天记录' not in names:
            matches.append(c)
    if not matches:
        # Some builds put each section title into a separate short cell.
        in_contacts=False
        for c in tree.iter('XCUIElementTypeCell'):
            values=[a.get('label') or a.get('name') for a in c.iter('XCUIElementTypeStaticText')]
            if int(c.get('height','0'))<=45:
                in_contacts=values==['联系人']
                continue
            if in_contacts and peer in values and not {'群聊','聊天记录'}.intersection(values):
                matches.append(c)
    demand(len(matches)==1,'Expected one exact contact, excluding history and groups')
    return matches[0]

class Phone:
    def __init__(self,role,new=False,session=None,endpoint=None):
        if endpoint:
            from wda_session import norm,device
            demand(role=='A' and session and not new and len(sys.argv)>=5 and
                   sys.argv[1]==session and sys.argv[4].rstrip('/')==endpoint and
                   norm(sys.argv[2])==bound(role)==norm(device(role)) and
                   re.fullmatch(r'http://(?:localhost|127\.0\.0\.1):\d{1,5}',endpoint),
                   'Check the Sonic USB session')
        else:
            demand(role in ('A','B') and ready(role),'Check bound USB driver')
        self.role=role
        self.peer=(P/('preview-contact' if role=='A' else 'peer-b')).read_text().strip()
        exact(self.peer)
        self.http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.url=endpoint or 'http://127.0.0.1:'+str(paths(role)[0])
        self.prefix=''
        # A fresh XCTest session may briefly foreground the runner on either phone.
        # Only poll reads at entry. Once interacting, guard() still fails immediately.
        delays=(.25, .5, .8, 1, 1.5, 2) if new or session else ()
        for delay in delays:
            demand(not self.request('/wda/locked'),self.role+' unlock first')
            if self.request('/wda/activeAppInfo')['bundleId']=='com.tencent.xin':break
            time.sleep(delay)
        else:
            self.guard()
        # /window/size asks XCTest for the app frame and can crash a runner on
        # a long Contacts list. Both bound iPhones use a 3x portrait display.
        from PIL import Image
        import io
        with Image.open(io.BytesIO(base64.b64decode(self.request('/screenshot')))) as frame:
            self.w,self.h=(round(v/3) for v in frame.size)
        demand((self.w,self.h)=={'A':(393,852),'B':(390,844)}[role],
               'Check bound iPhone model, zoom and portrait orientation')
        f=P/('preview-session-'+role)
        if session is not None:
            demand(not new and re.fullmatch('[a-zA-Z0-9-]{8,80}',session),'Invalid Agent session')
        elif new:
            s=self.request('/session',{'capabilities':{'alwaysMatch':{'shouldWaitForQuiescence':False}}},full=True)
            f.write_text(s['sessionId'])
        self.prefix='/session/'+(session or f.read_text())
        self.req('/appium/settings',{'settings':{'waitForIdleTimeout':0,'animationCoolOffTimeout':.1,
                 'snapshotMaxDepth':12,'shouldUseCompactResponses':False,'elementResponseAttributes':'type,rect'}})
    def request(self,path,payload=None,full=False):
        req=urllib.request.Request(self.url+path,data=None if payload is None else json.dumps(payload).encode(),
                                   headers={'Content-Type':'application/json'})
        # A busy map can leave WDA temporarily unable to service a status GET.
        # Bound the total wait and never retry a POST, including a click.
        status_read=payload is None and path in ('/wda/locked','/wda/activeAppInfo')
        # Report 48 showed a 17.5s gap during a snapshot. A predicate lookup
        # can wait for its original answer. Never reissue a POST. The call
        # reader still caps the entire sample with its shorter deadline.
        lookup=(path.endswith('/elements') and isinstance(payload,dict)
                and payload.get('using')=='predicate string')
        timeouts=(4,5,8) if status_read else (20,) if lookup else (12,)
        for attempt,timeout in enumerate(timeouts):
            try:
                with self.http.open(req,timeout=timeout) as res:result=json.load(res)
                if status_read and (not isinstance(result,dict) or
                        (path=='/wda/locked' and type(result.get('value')) is not bool) or
                        (path=='/wda/activeAppInfo' and not isinstance(result.get('value'),dict))):
                    raise ValueError('Invalid status')
                return result if full else result['value']
            except (OSError,ValueError,IncompleteRead) as exc:
                reason=getattr(exc,'reason',exc)
                if isinstance(exc,urllib.error.HTTPError):
                    detail='HTTP '+str(exc.code)
                    transient=exc.code in (502,503,504)
                    exc.close()
                else:
                    detail=type(reason).__name__
                    transient=isinstance(reason,(TimeoutError,socket.timeout,ConnectionResetError,ConnectionAbortedError,
                                                RemoteDisconnected,IncompleteRead))
                if transient and attempt+1<len(timeouts):
                    print(self.role,path,detail,'仅重查设备状态',attempt+1,flush=True)
                    time.sleep((.25,.65)[attempt])
                    continue
                # Never print a session, device identifier, URL or request body.
                op=path if status_read else ('element lookup' if path.endswith('/elements') else req.get_method())
                raise DriverUnavailable(f'{self.role} driver unavailable, no action replayed ({op}, {detail}, {attempt+1})',
                                        transient=transient) from None
    def req(self,path,payload=None):
        return self.request(self.prefix+path,payload)
    def guard(self):
        demand(not self.request('/wda/locked'),self.role+' unlock first')
        if self.request('/wda/activeAppInfo')['bundleId']!='com.tencent.xin':
            raise WeChatNotForeground(self.role)
    def find(self,pred):
        return self.req('/elements',dict(using='predicate string',value=pred))
    def receipt_elements(self,pred):
        """Fetch labels with matching rows only. Keep other Sonic lookups compact."""
        def attributes(names):
            self.req('/appium/settings',{'settings':{'elementResponseAttributes':names}})
        try:
            attributes('type,rect,label')
            return self.find(pred)
        finally:
            attributes('type,rect')
    def one(self,pred):
        found=self.find(pred)
        demand(len(found)==1,self.role+' ambiguous or missing control')
        return found[0]
    def path(self,el):
        key=el.get('ELEMENT') or el.get('element-6066-11e4-a52e-4f735466cecf')
        demand(bool(key),'Missing WDA element reference')
        return '/element/'+key
    def hittable(self,el):
        self.guard()
        return self.req(self.path(el)+'/attribute/hittable') is True
    def click(self,el):
        self.guard()
        self.req(self.path(el)+'/click',{})
    def region(self,allowed,scope):
        self.guard()
        data=base64.b64decode(self.request('/screenshot'))
        cmd=[R/'bin/locate',*map(str,scope),*allowed]
        rows=sp.check_output(cmd,input=data,timeout=9).decode().splitlines()
        return [(allowed[int(i)],round(float(x)*self.w),round(float(y)*self.h)) for i,x,y in (r.split() for r in rows)]
    def chat(self):
        self.guard()
        # Validate the peer and toolbar on the same frame, even during transitions.
        header="type == 'XCUIElementTypeOther' AND "+exact(self.peer)+" AND rect.y < 110 AND rect.y > 18 AND rect.width > 0"
        toolbar="type == 'XCUIElementTypeButton' AND label == '表情' AND rect.x > 260 AND rect.y > 320"
        rows=self.find(f"(({header}) OR ({toolbar})) AND visible == 1")
        demand(len(rows)==2 and {r.get('type') for r in rows}==
               {'XCUIElementTypeOther','XCUIElementTypeButton'},self.role+' ambiguous or missing chat title or toolbar')
    def field(self):
        return self.one("type == 'XCUIElementTypeTextView' AND rect.y > 320 AND rect.x > 28 AND visible == 1")
    def text_mode(self):
        """Only toggle a verified voice toolbar in the bound single chat."""
        self.chat()
        fields="type == 'XCUIElementTypeTextView' AND rect.y > 320 AND rect.x > 28 AND visible == 1"
        if not self.find(fields):
            self.one("label IN {'按住 说话','按住说话'} AND rect.width > 145 AND rect.y > 320 AND visible == 1")
            toggle=self.one("type == 'XCUIElementTypeButton' AND label IN {'文本','键盘','切换到键盘'} AND rect.y > 320 AND rect.x < 38 AND rect.width < 48 AND visible == 1")
            demand(self.hittable(toggle),'Voice toolbar covered')
            self.chat()
            self.click(toggle)
            time.sleep(.65)
        self.chat()
        demand(not self.req(self.path(self.field())+'/attribute/value'),'Existing draft. No edits.')
    def enter_by_name(self):
        """If the paired chat is still open, leave it safely and repeat the name search."""
        title=exact(self.peer)+" AND type == 'XCUIElementTypeOther' AND rect.y < 110 AND rect.y > 18 AND rect.width > 0 AND visible == 1"
        if self.find(title):
            self.text_mode()
            self.back()
        self.enter(must_search=True)
        self.text_mode()
    def more(self):
        return self.one("type == 'XCUIElementTypeButton' AND label == '更多' AND rect.x > 310 AND rect.y > 320 AND visible == 1")
    def enter(self,must_search=False):
        # Large address books can kill XCTest snapshots. Only inspect the small header with Vision.
        tabs=self.region(['通讯录','发现','我','微信'],(0,.88,1,.12))
        if not {'通讯录','我','发现'}.issubset({t for t,x,y in tabs}):
            demand(not must_search,'Start from Me to search the contact by name')
            self.chat()
            return
        top=self.region(['通讯录','搜索'],(0,.044,1,.16))
        if any(t=='通讯录' and y<95 for t,x,y in top) or self.search_bar(top):
            return self.search_contacts()
        me=self.region(['设置','服务'],(0,.18,.6,.70))
        demand({t for t,x,y in me}=={'设置','服务'},'Start from Me')
        self.click(self.one("type == 'XCUIElementTypeButton' AND label == '通讯录' AND rect.y > 690 AND visible == 1"))
        time.sleep(1)
        self.search_contacts()
    def search_contacts(self):
        self.open_search()
        self.req('/wda/keys',{'value':list(self.peer)})
        time.sleep(1.4)
        self.select_result()
    def search_bar(self,header):
        bars=[(x,y) for t,x,y in header if t=='搜索' and .32*self.w<x<.68*self.w and 78<y<185]
        return bars[0] if len(bars)==1 else None
    def from_chats_tab(self):
        # Both Contacts and Chats show a search bar. On the wrong tab we
        # can safely switch only after checking the actual selected tab.
        self.guard()
        pred="type == 'XCUIElementTypeButton' AND rect.y > 690 AND visible == 1 AND "
        chats=self.find(pred+"label == '微信' AND selected == 1")
        if len(chats)!=1:return False
        tabs=self.region(['微信','通讯录','发现','我'],(0,.88,1,.12))
        if [t for t,x,y in sorted(tabs,key=lambda t:t[1])]!=['微信','通讯录','发现','我']:return False
        btn=self.one(pred+"label == '通讯录' AND selected == 0")
        x,y=next((x,y) for t,x,y in tabs if t=='通讯录')
        r=btn['rect']
        if not (r['x']<x<r['x']+r['width'] and r['y']<y<r['y']+r['height']
                and .3*self.w<x<.44*self.w and y>.89*self.h and self.hittable(btn)):return False
        if self.find("type == 'XCUIElementTypeAlert' AND visible == 1"):return False
        self.guard()
        self.req('/wda/tap',{'x':x,'y':y})
        print(self.role,'已从微信列表切到通讯录，重新确认搜索框。',flush=True)
        return True
    def stable_search_bar(self):
        previous=None
        switched=False
        for delay in (0,.25,.5,.75,.9,.5):
            if delay:time.sleep(delay)
            header=self.region(['通讯录','搜索'],(0,.044,1,.16))
            bar=self.search_bar(header)
            titles=[(x,y) for t,x,y in header if t=='通讯录' and .25*self.w<x<.75*self.w and 37<y<95]
            if not bar or len(titles)!=1:
                previous=None
                if bar and not switched and not titles and self.from_chats_tab():
                    switched=True
                    time.sleep(.6)
                continue
            if previous and all(abs(x-y)<4 for x,y in zip(previous,bar)):return bar
            previous=bar
        raise RuntimeError(self.role+' No unobscured search bar in Contacts')
    def open_search(self):
        x,y=self.stable_search_bar()
        self.guard()
        self.req('/wda/tap',{'x':x,'y':y})
        time.sleep(.8)
        entry=self.one("type == 'XCUIElementTypeTextView' AND rect.y > 30 AND rect.y < 119 AND visible == 1")
        self.one("type == 'XCUIElementTypeKeyboard'")
        self.one("label == '语音输入' AND rect.y < 123")
        v=self.req(self.path(entry)+'/attribute/value')
        demand(v in (None,'','搜索','搜索联系人','搜索微信联系人') or str(v).startswith('搜索'),'Search field not empty')
        self.guard()
    def contacts_to_me(self):
        """Recover only a visually confirmed Contacts tab, without an accessibility snapshot."""
        for _ in range(2):
            top=self.region(['通讯录','搜索'],(0,.044,1,.16))
            demand(any(k=='通讯录' and y<95 for k,x,y in top),'Not the Contacts tab')
            tabs=self.region(['通讯录','发现','我','微信'],(0,.88,1,.12))
            demand({k for k,x,y in tabs}=={'通讯录','发现','我','微信'},'Incomplete tab bar')
            hits=[(x,y) for k,x,y in tabs if k=='我' and x>.77*self.w and y>.89*self.h]
            demand(len(hits)==1,'Me is not visible')
        x,y=hits[0]
        self.guard()
        self.req('/wda/tap',{'x':x,'y':y})
        time.sleep(.8)
        demand({k for k,x,y in self.region(['设置','服务'],(0,.18,.6,.70))}=={'设置','服务'},'Check Me')
    def select_result(self):
        entry=self.one("type == 'XCUIElementTypeTextView' AND rect.y > 30 AND rect.y < 119 AND visible == 1")
        demand(self.req(self.path(entry)+'/attribute/value')==self.peer,'Check exact contact name')
        match=self.stable_contact()
        self.click(match)
        time.sleep(.9)
        self.chat()
        self.text_mode()
    def stable_contact(self):
        # Search can insert new sections while the keyboard is animating.
        # Only accept a unique hit at the same geometry in two fresh snapshots.
        previous=None
        for _ in range(7):
            self.guard()
            root=ET.fromstring(self.req('/source?excluded_attributes=visible,accessible,focused,index'))
            try:
                row=contact_rows(root,self.peer)
            except RuntimeError:
                previous=None
                time.sleep(.45)
                continue
            y=int(row.get('y'))
            bottom=y+int(row.get('height'))
            demand(y>90 and bottom<=self.h,'Contact not fully visible')
            found=self.find("type == 'XCUIElementTypeStaticText' AND label == '"+self.peer+
                "' AND rect.y >= "+str(y)+" AND rect.y < "+str(bottom)+" AND rect.x > 0 AND visible == 1")
            if len(found)>1:raise RuntimeError('Several contacts under one label')
            key=(y,bottom,found[0]['rect']) if found else None
            if key and key==previous and self.hittable(found[0]):return found[0]
            previous=key
            time.sleep(.42)
        raise RuntimeError(self.role+' no stable, unique contact match in Contacts')

    def panel(self):
        self.chat()
        self.click(self.more())
        time.sleep(.7)
        self.chat()
        return self.one("type == 'XCUIElementTypeButton' AND label == '视频通话' AND rect.y > 470 AND visible == 1")
    def preview(self):
        self.enter()
        self.field()
        print(self.role,'已核对单聊和输入栏',flush=True)
        self.panel()
        self.click(self.more())
        time.sleep(.7)
        self.chat()
        self.field()
        print(self.role,'已定位通话入口，菜单已收起。未发消息或拨号。',flush=True)
    def back(self):
        self.chat()
        t=self.region([self.peer],(.14,.04,.72,.08))
        demand(len(t)==1,'Chat header obscured')
        self.click(self.one("type == 'XCUIElementTypeButton' AND label == '返回' AND rect.x < 76 AND rect.y < 124 AND visible == 1"))
        self.exit_search()
    def exit_search(self):
        # A slow transition can leave the chat before the search field exists.
        # Poll only the read, never repeat Back or leave an unrelated search.
        for delay in (.7,.45,.6,.7,.9,1):
            time.sleep(delay)
            self.guard()
            fields=self.find("type == 'XCUIElementTypeTextView' AND rect.y < 120 AND visible == 1")
            demand(len(fields)<=1,'Ambiguous contact search')
            if fields and self.req(self.path(fields[0])+'/attribute/value')==self.peer:break
        else:raise RuntimeError(self.role+' cannot confirm previous contact search')
        demand(not self.find("type == 'XCUIElementTypeAlert' AND visible == 1"),'Prompt above search')
        self.click(self.one("type == 'XCUIElementTypeButton' AND (label == '返回' OR label == '取消') AND rect.x < 76 AND rect.y < 120 AND visible == 1"))
        for pause in (.85,.65,1.0,1.1):
            time.sleep(pause)
            tabs=self.region(['通讯录','发现','我'],(0,.88,1,.12))
            if {t for t,x,y in tabs}=={'通讯录','我','发现'}:break
        demand({t for t,x,y in tabs}=={'通讯录','我','发现'},'Home tabs missing')
        hits=[(x,y) for t,x,y in tabs if t=='我' and x>.77*self.w and y>.89*self.h]
        demand(len(hits)==1,'Me is not visible')
        self.guard()
        x,y=hits[0]
        self.req('/wda/tap',{'x':x,'y':y})
        for pause in (.85,.6,1.0):
            time.sleep(pause)
            if self.request('/wda/activeAppInfo')['bundleId']!='com.tencent.xin':continue
            landmarks=self.region(['服务','设置'],(0,.18,.6,.70))
            if {k for k,x,y in landmarks}=={'服务','设置'}:return
        raise RuntimeError('Me not restored. No further tap.')

def idle():
    demand(db('select count(*) from results where status=0')=='0','Sonic suite running')
    demand(db("select count(*) from devices where status not in ('ONLINE','OFFLINE','DISCONNECTED')")=='0','Device in use')

if __name__=='__main__':
    idle()
    for role in sys.argv[1:] or ['A']:
        phone=Phone(role,True)
        phone.preview()
        phone.back()
