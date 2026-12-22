"""One browser surface for Sonic and the two bound WDA streams."""
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from contextlib import contextmanager,ExitStack
import time,os,json,sys,fcntl
from playwright.sync_api import sync_playwright
from lab import P,B,db
import platform_api as svc
from preview import Phone,demand,idle
from registered import wait
from display_event import STATE
from video_feed import feeds
from wda_session import bound
BASE='http://127.0.0.1:19840/'
HOME=BASE+'Home/1/'
TITLES={1:'01   /   微信设置   ·   Settings',2:'02   /   消息类型   ·   Messages',3:'03   /   双端复核   ·   Read-only check',4:'04   /   消息与通话   ·   Live handoff',5:'05   /   双机全流程   ·   15 cases'}
S01=['Settings overview','Account security','Notifications','Chats','Display and language','Privacy','Permissions','System permissions','Audio and video calls']
NAMES=['设置首页','账号安全','通知','聊天','界面与显示','朋友权限','个人信息与权限','更多','音视频通话']

def wait_for_report(page,suite,before):
    """The native guard may still be waiting for Face ID. Never click again."""
    from run_guard import SCREEN_WAIT
    deadline=time.monotonic()+SCREEN_WAIT+15
    while time.monotonic()<deadline:
        page.wait_for_timeout(320)
        rid=db(f'select id from results where project_id=1 and suite_id={int(suite)} and id>{int(before)}')
        if rid:
            demand(rid.isdecimal(),'出现多份报告，请先核对，不能重新点击。')
            return rid
    raise RuntimeError('未能确认新报告。请检查设备状态和测试结果，勿重复运行。')

def verify_suite(suite):
    if suite==3:
        from run_paired_check import preflight
        demand(preflight()=='3','Verify the paired suite')
    owner=db(f"select lower(replace(ud_id,'-','')) from devices join test_suites_devices on id=devices_id where test_suites_id={suite}")
    demand(owner==bound('A'),'Unexpected primary device')
    config=json.loads((B/'submission/cases/sonic.json').read_text())
    name=db('select name from test_suites where project_id=1 and id='+str(suite))
    from suite_plan import ordered_cases
    group=next(s for s in config['suites'] if s['name']==name)
    rows=db(f"select id,name from test_cases join test_suites_test_cases t on id=t.test_cases_id where t.test_suites_id={suite} order by t.sort").splitlines()
    demand([s.split('\t')[1] for s in rows]==[x['name'] for x in ordered_cases(config,group)],'Check suite definition')
    from sonic_catalog import verify
    verify(suite)
    return name

class Studio:
    def __init__(self,suite,record=True,visible=False,*,full_view=False):
        self.suite=suite
        self.record=record
        self.visible=visible
        self.full_view=full_view
        self.zones={'A':['me'],'B':['me']}
        self.active=0;self.armed=False;self.clicked=False;self.rid=None
        self.event=0;self.msg=None
        self.chapters=[]
    def mark(self,code,frames):
        if self.record and self.suite==5:
            self.chapters.append((code,round(time.monotonic()-self.started_at,2),*frames))
    def sync(self):
        try:
            t=STATE.stat().st_mtime_ns
            if t!=self.event:
                state=json.loads(STATE.read_text())
                self.event=t
                self.zones.update(state['zones'])
                self.msg=(state['zh'],state['en'])
        except (OSError,ValueError):pass
    def route(self,route):
        req=route.request;u=req.url
        if not u.startswith(BASE) or req.method!='GET':return route.abort()
        if u==BASE+'__studio':
            return route.fulfill(path=str(B/'submission/tools/board.html'),content_type='text/html; charset=utf-8')
        if u.startswith(BASE+'__lab_feed/'):
            role=u[-1]
            if role not in ('A','B'):return route.abort()
            snapshot=self.streams[role].read()
            if not snapshot:return route.fulfill(status=503,body='No image')
            count,frame=snapshot
            self.sync()
            return route.fulfill(body=frame,content_type='image/jpeg',headers={'Cache-Control':'no-store','X-Zone':json.dumps(self.zones[role]),'X-Frame':str(count)})
        if 'runsuite' in u.lower():
            part=urlparse(u)
            if (not self.armed or self.clicked or part.path!='/server/api/controller/testSuites/runSuite'
              or parse_qs(part.query).get('id')!=[str(self.suite)]):return route.abort()
            self.clicked=True
        return route.continue_()
    def say(self,zh,en):
        self.page.evaluate('(v)=>window.caption(...v)',[zh,en,'Sonic  /  Report #'+str(self.rid) if self.rid else 'Web → Agent → WebDriverAgent'])
    def goto(self,sub):
        self.page.evaluate("url=>document.getElementById('app').src=url",HOME+sub)
        self.page.wait_for_timeout(1750)
    @contextmanager
    def open(self):
        idle()
        demand(self.suite in TITLES,'Suite unavailable')
        wait('AB')
        svc.connect()
        self.title=verify_suite(self.suite)
        with ExitStack() as stack:
            lock=stack.enter_context((P/'studio.lock').open('a'))
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            STATE.unlink(missing_ok=True)
            (P/'board-running').touch()
            stack.callback((P/'board-running').unlink,missing_ok=True)
            self.streams=stack.enter_context(feeds())
            pw=stack.enter_context(sync_playwright())
            args=['--disable-background-timer-throttling','--disable-renderer-backgrounding']
            if self.record and self.visible:args.append('--force-device-scale-factor=1')
            args+=['--start-maximized','--window-size=1500,950'] if self.visible else ['--window-size=2000,1270']
            browser=pw.chromium.launch(channel='chrome',headless=not self.visible,args=args)
            stack.callback(browser.close)
            size={'width':1920,'height':1080}
            opts={'no_viewport':True} if self.visible else {'viewport':size,'screen':{'width':2000,'height':1270}}
            if self.record:
                # The native 1500px window fits this Mac without including other apps.
                output={'width':1500,'height':864} if self.visible and self.suite==5 else size
                opts.update(record_video_dir=str(P/'recordings'),record_video_size=output)
            ctx=browser.new_context(service_workers='block',**opts)
            self.started_at=time.monotonic()
            self.page=p=ctx.new_page()
            if self.full_view:
                p.add_init_script("if(location.pathname==='/__studio')window.rawUSB=true")
            p.add_init_script("if(location.origin==='http://127.0.0.1:19840' && location.pathname.startsWith('/Home/')){localStorage.setItem('SonicToken',"+json.dumps(svc.token)+");localStorage.setItem('__LOCALE__',JSON.stringify({locale:'zh_CN'}))}")
            p.route('**/*',self.route)
            try:
                p.goto(BASE+'__studio',wait_until='domcontentloaded',timeout=20000)
                p.locator('#heading').evaluate('(n,t)=>n.textContent=t',TITLES[self.suite])
                if not self.record:
                    p.locator('.note').evaluate("n=>n.textContent='USB 实时画面　·　未录制'")
                self.frame=p.frame_locator('#app')
                self.frame.get_by_text(self.title,exact=True).first.wait_for(state='attached',timeout=12000)
                p.wait_for_function('ticks.A>3 && ticks.B>3',timeout=12000)
                self.say('真机准备就绪','A runs the steps. B is the second iPhone. Both views come from live USB streams.')
                p.wait_for_timeout(2100)
                yield self
            finally:
                vid=p.video if self.record else None
                ctx.close()
                if vid:
                    name='studio-'+str(self.suite)+'-'+str(self.rid or 'check')
                    path=Path(vid.path())
                    final=P/'recordings'/(name+'.webm')
                    if final.exists():final=final.with_name(name+'-'+str(time.time_ns())+'.webm')
                    path.rename(final)
                    self.recording_path=final
                    print('Saved',final.name,flush=True)
    def run_button(self):
        row=self.frame.locator('.el-table__fixed-right tr').filter(has_text=self.title)
        key=row.get_by_role('button',name='运行',exact=True)
        if not key.count():key=self.frame.get_by_role('row').filter(has_text=self.title).get_by_role('button',name='运行',exact=True).last
        demand(key.count()==1,'Expected one Run button')
        return key
    def run(self):
        p=self.page
        before=int(db('select coalesce(max(id),0) from results'))
        key=self.run_button()
        pos=key.evaluate('n=>{let r=n.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}')
        key.hover(timeout=5000)
        p.evaluate('v=>ring(...v)',pos)
        p.wait_for_timeout(450)
        if self.suite==5:self.mark('RUN',p.evaluate('[ticks.A,ticks.B]'))
        self.armed=True
        if self.suite==1:self.zones['A']=['settings']
        try:
            key.evaluate("n=>n.__studioDispatch=true")
            key.click(timeout=3600)
            if not self.clicked:p.wait_for_timeout(300)
        finally:
            self.armed=False
        demand(self.clicked,'Run not requested')
        rid=wait_for_report(p,self.suite,before)
        self.rid=int(rid)
        if self.suite in (2,4,5):
            from authorize_messages import current_report, single_device, scope
            from message_suite import check_catalog, once
            demand(current_report(before,self.suite)==(rid,'0','0'),'请检查最新报告。')
            check_catalog(self.suite)
            single_device(self.suite)
            demand(self.pair==scope() and current_report(before,self.suite)==(rid,'0','0'),
                   '本轮设备或报告已发生变化。')
            once(self.folder/'report',rid)
        print('Started report',self.rid,flush=True)
        self.say('Sonic 已派发任务','The Agent is connecting to WebDriverAgent on iPhone A.')
        p.wait_for_timeout(900)
        self.goto('ResultDetail/'+rid)
        started=time.monotonic()
        last=0
        while time.monotonic()-started<(1800 if self.suite in (2,4,5) else 350):
            status=db('select status from results where id='+rid)
            if status!='0':break
            if self.suite in (2,4,5):
                row=db('select case_id from result_detail where result_id='+rid+' order by id desc limit 1')
                if row.isdigit() and row!=last:
                    last=row
                    name=db('select name from test_cases where project_id=1 and id='+row)
                    if name:
                        self.say(name.split('/')[0].strip(),name.split('/')[1].strip() if '/' in name else '')
                        frames=p.evaluate('[ticks.A,ticks.B]')
                        self.mark(name.split()[0],frames)
                        print('Active case',name.split()[0],frames,flush=True)
                        self.goto('ResultDetail/'+rid)
                        p.mouse.move(660,565)
                        active=self.frame.get_by_text(name,exact=False).first
                        if self.suite==5 and active.is_visible():
                            active.evaluate("""n=>{
                              const w=n.ownerDocument.defaultView, r=n.getBoundingClientRect();
                              w.scrollTo(0,w.scrollY+r.top-(w.innerHeight-r.height)/2);
                            }""")
                        else:p.mouse.wheel(0,540)
            if self.suite==1:
                cid=db('select case_id from result_detail where result_id='+rid+' order by id desc limit 1')
                if cid.isdigit() and 1<=int(cid)<=9 and cid!=last:
                    last=cid
                    self.say('S0'+cid+'   '+NAMES[int(cid)-1],S01[int(cid)-1]+'   /   Verify the on-screen control, then return to Me.')
                    print('Settings case',cid,flush=True)
                    if cid in ('2','5','8'):
                        self.goto('ResultDetail/'+rid)
                        self.frame.locator('body').evaluate('(n,i)=>n.ownerDocument.defaultView.scrollTo(0,i)',470+max(0,int(cid)-3)*60)
            self.sync()
            if self.msg:
                self.say(*self.msg)
                print(self.msg[0],flush=True)
                self.msg=None
            p.wait_for_timeout(470)
        if self.suite==5:self.mark('REPORT',p.evaluate('[ticks.A,ticks.B]'))
        self.say('核对结果','Review the final status, step logs and on-screen evidence.')
        if self.suite==1:self.zones['A']=['me']
        self.goto('ResultDetail/'+rid)
        p.wait_for_timeout(3200)
        print('Report',rid,'status',status,flush=True)
        if self.suite==5 and status=='1':
            from suite_plan import FULL_ORDER
            from acceptance import paired_history
            confirmed=paired_history()[0][5].get(rid)
            demand(confirmed==('1',set(FULL_ORDER)), '必须在同一份报告里核实全部 15 条。')
            demand(all((self.folder/f).is_file() for f in ('round-voice-done','round-video-done','calls-restored','checked','restore')),
                   '缺少通话或双机复核收尾。')
            self.say('15 / 15   ·   全部通过','12 messages delivered, both calls verified and both phones back on the Me tab.')
            p.wait_for_timeout(3200)
        if self.suite==2 and status=='1':
            from message_suite import TYPES
            demand(all((self.folder/f'{i}.ok').is_file() for i in range(len(TYPES))),
                   'Missing one or more two-phone receipts despite Sonic status')
            demand((self.folder/'messages-restored').is_file(),'02 未完成双机收尾。')
        if status=='1':
            self.say('通过   /   PASS','All checks in this run passed. See the Sonic report for details.')
            p.mouse.move(750,578);p.mouse.wheel(0,565)
            p.wait_for_timeout(4800)
        else:
            self.say('请查看失败步骤' if status!='0' else '仍在执行，请查看报告',
                     'Review the report and both screens. No automatic retry.' if self.suite!=4
                     else 'Check the report. If a call is still active, end it manually. No automatic retry.')
        return status=='1'

if __name__=='__main__':
    suite=int(sys.argv[1])
    demand(suite in (1,3),'This entry point is read-only')
    preview='--preview' in sys.argv
    with Studio(suite,not preview,'--show' in sys.argv,full_view='--full' in sys.argv).open() as view:
        if preview:view.page.screenshot(path=str(P/'studio-check.png'))
        elif not view.run():raise SystemExit(2)
