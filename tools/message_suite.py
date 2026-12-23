"""Sonic 02 or the message portion of 05. One approval and one attempt per type.

The browser owns the live permission file. The Agent launches a fresh Python
process for each step, so the step cursor and send claims must live on disk.
"""
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile
import time

from lab import B, P, R, db
from message_debug import bindings
from paired_check import confirm_agent, require_clear
from preview import Phone, demand, idle, exact, WeChatNotForeground
from display_event import show
from wda_session import bound
import roundtrip

ACTIVE = P/'messages-once'
CASES = B/'submission/cases'
TITLE = '02 · 微信消息 | 受控实发·待验证'
from suite_plan import MESSAGE_ORDER, ORDER
MESSAGES={
    'M01':('text','混合文字'), 'M02':('sticker','贴纸'), 'M03':('gif','GIF'),
    'M04':('photo','相册图片'), 'M05':('video','相册视频'), 'M06':('camera','相机拍照'),
    'M07':('voice','语音留言'), 'M08':('file','文档'), 'M09':('location','指定公共地点'),
    'M10':('card','测试名片'), 'M11':('reply','引用回复'), 'M12':('forward','转发给同一人'),
}
TYPES,LABELS=zip(*(MESSAGES[c] for c in MESSAGE_ORDER))
FIELDS=('sticker_label','gif_label','public_location','test_card')
WINDOW=1800
EXTENDED={'L01':'voice_call','L02':'video_call','P01':'review'}

def allowed(number):
    demand(number in (2,4,5),'Unknown live suite')
    return [MESSAGES[c][0] if c in MESSAGES else EXTENDED[c] for c in ORDER[number]]

def check_config(options):
    from message_actions import _check_config
    demand(isinstance(options,dict) and set(options) in (set(FIELDS),set(FIELDS)|{'card_title'}),
           'Prepare four exact fixture names')
    for kind in ('sticker','gif','location','card'):
        _check_config(kind,options)
    exact(options['test_card'])
    if 'card_title' in options:
        _check_config('card',dict(options,test_card=options['card_title']))
        exact(options['card_title'])
    demand(options['test_card'] not in ('我','文件传输助手') and
           not re.search(r'[\d]{7,}',options['public_location']),'Only test data is allowed')
    return dict(options)

def approved_card(options,recipient):
    """Card identity is a fixture. The chat is always the bound recipient."""
    name = options['test_card']
    demand(name!=recipient,'当前微信在名片列表排除了收件人本人。请先配置已同意的专用名片，避免发送到一半才停止。')
    approval=P/'approved-card.json'
    demand(approval.is_file() and not approval.is_symlink(),
           '未配置经同意的测试名片。请先核对名片和收件人。')
    approved=json.loads(approval.read_text())
    demand(approved==dict(recipient=recipient,alias=name,title=options.get('card_title',name)),
           '测试名片、昵称或收件人已变化，未运行。')

def check_catalog(number=2):
    from sonic_catalog import verify
    return verify(number)

def preflight(options,number=2):
    from prepare_assets import check_device_assets
    if number==4:demand(options=={},'04 allows only text, test photo and two calls')
    else:check_config(options)
    idle()
    if number in (2,5):
        approved_card(options,(P/'preview-contact').read_text().strip())
    check_catalog(number)
    check_device_assets()
    if number in (2,5):
        from sticker_fixtures import LABELS
        if any(options[k+'_label']==v for k,v in LABELS.items()):
            from prepare_assets import check_stickers
            check_stickers()

def once(file, value='1'):
    with file.open('x') as out:
        out.write(str(value))
        out.flush()
        os.fsync(out.fileno())

@contextmanager
def permit(options,number=2):
    """Called only after reviewed GUI confirmation and device preflight."""
    idle()
    if number==4:demand(options=={},'Unexpected 04 options')
    else:options=check_config(options)
    with (P/'duo.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        demand(not any((P/name).exists() for name in ('paired-once','m01-active')),'Other operation active')
        root=P/'manual-rounds'
        root.mkdir(mode=0o700,exist_ok=True)
        folder=Path(tempfile.mkdtemp(dir=root,prefix='messages-'))
        with ACTIVE.open('x') as out:
            try:
                fcntl.flock(out,fcntl.LOCK_EX|fcntl.LOCK_NB)
                json.dump(dict(folder=folder.name,until=time.time()+WINDOW,peer=bindings(),
                               options=options,number=number,actions=allowed(number)),out)
                out.flush()
                yield folder
            finally:
                ACTIVE.unlink(missing_ok=True)

def authorize(only=None):
    demand(ACTIVE.is_file(),'02 or 05 needs a fresh local confirmation before Run')
    with ACTIVE.open() as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:pass
        else:raise RuntimeError('No live operator')
        data=json.load(f)
    demand(0<data['until']-time.time()<=WINDOW and data['peer']==bindings(),'Expired or changed recipients')
    number=data.get('number',2)
    demand((only is None or only==number) and data['actions']==allowed(number) and re.fullmatch('messages-[A-Za-z0-9_-]+',data['folder']),
           'Scope changed')
    folder=P/'manual-rounds'/data['folder']
    demand(folder.is_dir() and not folder.is_symlink() and not (folder/'stopped').exists(),'Closed attempt')
    for _ in range(25):
        if (folder/'report').exists():break
        time.sleep(.2)
    rid=db(f'select id from results where suite_id={number} and project_id=1 and status=0')
    demand(rid.isdecimal() and (folder/'report').read_text()==rid,'Sonic report mismatch')
    return folder,data['options']

def cursor(d,action,sid,number=2):
    from message_actions import PANEL_TARGETS
    demand(re.fullmatch('[a-zA-Z0-9-]{8,80}',sid),'Invalid driver session')
    done=[i for i in range(len(TYPES)) if (d/f'{i}.ok').is_file()]
    i=len(done)
    demand(i<len(ORDER[number]) and ORDER[number][i] in MESSAGES and done==list(range(i)),
           'Out of order or finished')
    expected=MESSAGES[ORDER[number][i]][0]
    allowed=('gate','contact',expected)
    if expected in PANEL_TARGETS:
        allowed+=('panel',)
        if action in (expected,'preview_'+expected):
            proof=d/f'{i}.panel-ready'
            demand(proof.is_file() and proof.read_text()==sid,'Missing attachment page check')
    if expected in ('photo','video'):
        allowed+=('preview_'+expected,)
        if action==expected:
            demand((d/f'{i}.preview_{expected}.ok').is_file(),'No confirmed chart preview')
    if expected in ('reply','forward'):
        allowed+=('source_'+expected,)
        if action==expected:
            demand((d/f'{i}.source_{expected}.ok').is_file(),'No confirmed source message')
    demand(action in allowed,'Unexpected action, no further sends')
    gate=d/f'{i}.gate'
    if action=='gate':
        once(gate,sid)
    else:
        demand(gate.is_file() and gate.read_text()==sid,'New or missing driver session')
        if action!='contact':
            demand((d/f'{i}.contacted').is_file(),'No confirmed contact')
        once(d/f'{i}.{action}',sid)
    return i

def dual(a,b,fn):
    with ThreadPoolExecutor(2) as pool:
        return tuple(pool.map(fn,(a,b)))

def baseline(file, screens=None):
    """Pass only per-run salted digests through native steps, never chat text or images."""
    import message_evidence as evidence
    if screens is not None:
        rows=[[v.binding.hex(),[item.hex() for item in v.tail],v.matches,v.pending,v.seconds] for v in screens]
        once(file,json.dumps([evidence._KEY.hex(),rows]))
        return
    key,rows=json.loads(file.read_text())
    demand(len(rows)==2 and len(key)==48,'Missing baseline')
    evidence._KEY=bytes.fromhex(key)
    file.unlink()
    return tuple(evidence._Screen(bytes.fromhex(tag),tuple(map(bytes.fromhex,tail)),
                 tuple(matches),pending,seconds) for tag,tail,matches,pending,seconds in rows)

def finish_photo(driver,folder,number):
    """M04 is shared. Only standalone 02 should leave the conversations."""
    from full_run import before
    from paired_check import review_body,verify_existing
    order=ORDER[number]
    i=order.index('M04')
    before(folder,'M04',number)
    demand((folder/f'{i}.gate').read_text()==driver.sid,'图片步骤的驱动会话已变化。')
    demand(all((folder/f'{k}.attempt').is_file() and (folder/f'{k}.ok').is_file()
               for k in range(i+1)),'前序消息未确认送达。')
    if number!=4:
        demand((folder/'forward-confirmed').is_file(),'缺少本轮转发回执。')
    once(folder/'photo-finish-claim',driver.sid)
    if number in (4,5):
        demand(order[i+1]=='L01','下一项应为语音通话。')
        print('M04 已核对消息回执，保留单聊供通话用例复核。',flush=True)
        return
    demand(number==2 and i==len(order)-1,'02 消息顺序不正确。')
    body=review_body(folder)
    driver.front()
    a=Phone('A',session=driver.sid,endpoint=driver.host)
    b=Phone('B')
    def check(p):
        require_clear(p)
        verify_existing(p,body)
    dual(a,b,check)
    demand(authorize(2)[0]==folder,'本轮报告发生变化。')
    # back() checks the contact, then checks both Me landmarks after returning.
    dual(a,b,lambda p:p.back())
    once(folder/'messages-restored',driver.sid)
    print('M04 02 双机已回到微信「我」页',flush=True)

def prepare_native_navigation(driver):
    """Bound XCTest's app-idle wait on the contacts path for this session.

    A permanently animating chat list consumed five ten-second waits in #50.
    Sonic still checks each page, locator and contact before composing.
    """
    driver.cmd('/appium/settings', {'settings': {
        'waitForIdleTimeout': .75, 'animationCoolOffTimeout': .2
    }})


def ready_to_receive(phone, live):
    """#52: re-read only B before committing a send. Never tap or foreground an app."""
    demand(phone.role=='B', 'Only B may wait for a receiver check')
    delays=(.35,.65,1,1.5,2)
    deadline=time.monotonic()+7
    for attempt in range(len(delays)+1):
        try:
            require_clear(phone)
            phone.chat()
            if attempt:
                # A switch may have changed the chat or the operator's draft.
                demand(not roundtrip.value(phone),'Draft on B after foreground change')
                live()
                require_clear(phone)
                phone.chat()
                demand(time.monotonic()<=deadline,'Receiver validation timed out before send')
                print('B 微信已恢复，已再次核对本轮授权、单聊和输入框。',flush=True)
            return
        except WeChatNotForeground as error:
            if error.role!='B' or attempt==len(delays) or time.monotonic()+delays[attempt]>deadline:
                raise
            if not attempt:
                print('B 微信暂不在前台，仅等待原单聊恢复，未点击发送。',flush=True)
            time.sleep(delays[attempt])
            live()


def run_action(action, driver, folder, opts):
    from message_evidence import snapshot,verify_delivery
    from message_actions import compose,OPENED,PANEL_TARGETS
    from message_permissions import handle
    number=json.loads(ACTIVE.read_text()).get('number',2)
    if action=='finish_photo':
        return finish_photo(driver,folder,number)
    i=cursor(folder,action,driver.sid,number)
    step=ORDER[number][i]
    kind,label=MESSAGES[step]
    search=step=='M01'
    from full_run import before
    before(folder,step,number)
    if action=='gate':
        if search:
            prepare_native_navigation(driver)
        print(step,'Sonic report and bound devices verified',flush=True)
        return
    def live():
        demand(authorize()==(folder,opts),'Run scope changed')
        confirm_agent()
    try:
        driver.front()
    except RuntimeError as failure:
        # A first-use iOS sheet can already be in front following the native tap.
        # Never construct a general-purpose Phone until WeChat owns the screen.
        from initial_prompt import resolve, PERMISSIONS
        if action not in PERMISSIONS or str(failure)!='WeChat is not in front':raise
        resolve(driver,action,live)
        driver.front()
    def connect(role):
        if role=='A':
            return Phone(role,session=driver.sid,endpoint=driver.host)
        return Phone(role,new=(search and action=='contact'))
    if action=='panel':
        from message_actions import _UI
        live()
        ui=_UI(connect('A'),{'library':driver.library},None,None)
        turned=ui.prepare_panel(PANEL_TARGETS[kind])
        once(folder/f'{i}.panel-ready',driver.sid)
        print(step,'已翻页并核对入口' if turned else '当前页已核对入口',PANEL_TARGETS[kind],flush=True)
        return
    a,b=dual('A','B',connect)
    roundtrip.P=folder
    baseline_file=folder/f'{i}.baseline'
    def fixtures():
        mixed=roundtrip.text()
        return dict(opts,source_text=mixed,reply_text='Reply '+mixed.split()[-1],source_author=b.peer,library=driver.library,
                    file='wx-lab.txt',camera_ready=True,microphone_ready=True)
    if action=='contact':
        def locate(p):
            require_clear(p)
            if search and p.role=='B':
                p.enter_by_name()
            if step in ('M02','M04'):
                from paired_check import verify_existing
                body=roundtrip.text()
                if step=='M04' and number!=4:
                    demand((folder/'forward-confirmed').is_file(),'缺少本轮转发回执。')
                    body='Reply '+body.split()[-1]
                verify_existing(p,body)
            else:
                p.chat()
                demand(not roundtrip.value(p),'Existing draft, no edits')
        if search:show('按姓名查找唯一联系人','Match contacts on both phones.',A=['search'],B=['search'])
        dual(a,b,locate)
        if i:
            cfg=fixtures()
            baseline(baseline_file,dual(a,b,lambda p:snapshot(p,kind,cfg)))
        show(step+' · '+label,'Both chat titles verified. Check the baseline before composing.',A=['chat'],B=['chat'])
        once(folder/f'{i}.contacted')
        print(step,'Both chat headers and empty inputs verified',flush=True)
        return

    ready_to_receive(b,live)
    demand(not roundtrip.value(b),'Draft on B')
    if action in ('source_reply','source_forward'):
        from message_actions import hold_source
        require_clear(a)
        a.chat()
        demand(not roundtrip.value(a),'Existing draft')
        hold_source(kind,a,fixtures())
        once(folder/f'{i}.{action}.ok')
        print(step,'Current round bubble selected')
        return
    if action=='text':
        require_clear(a)
        roundtrip.native_draft(a,b)
    cfg=fixtures()
    if action in ('preview_photo','preview_video'):
        from message_actions import _UI
        from gallery import open_preview, verify_preview
        live()
        handle(a,'photos',live)
        ui=_UI(a,cfg,None,None)
        open_preview(ui,kind)
        time.sleep(1)
        verify_preview(ui,kind)
        once(folder/f'{i}.{action}.ok',driver.sid)
        print(step,'预览已校验，未发送。')
        return
    cfg['opened']=OPENED.get(action)
    cfg['panel_checked']=action in PANEL_TARGETS
    if action in ('photo','video'):
        cfg['preview_checked']=True
    before=baseline(baseline_file) if i else dual(a,b,lambda p:snapshot(p,action,cfg))
    show(step+' · '+label,'A sends once. B checks for a new incoming message.',A=['live'],B=['chat'])
    def claim():
        live()
        ready_to_receive(b,live)
        require_clear(a)
        once(folder/f'{i}.attempt')
    def send_once(fn):
        claim()
        return fn()
    live()
    if action=='text':
        roundtrip.send((a,b),precommit=claim)
    else:
        compose(action,a,cfg,send_once,lambda kind:handle(a,kind,live))
    demand((folder/f'{i}.attempt').is_file(),'No terminal action')
    demand(verify_delivery(a,b,action,cfg,*before),'Unconfirmed delivery. Never replay.')
    demand(not any(dual(a,b,roundtrip.value)),'Unexpected draft after delivery')
    if i==0:
        pointer=folder/'pointer'
        pointer.write_text(folder.name)
        pointer.replace(P/'latest-paired')
    once(folder/f'{i}.ok')
    if step=='M12':
        once(folder/'forward-confirmed')
    show(step+' · 双机确认送达','A new outgoing and B new incoming bubble match the expected type.')
    print(f'{step} {action} PASS fresh outgoing + incoming',flush=True)

def dispatch(action,driver):
    confirm_agent()
    folder,opts=authorize()
    with (folder/'action.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            run_action(action,driver,folder,opts)
        except Exception:
            (folder/'stopped').touch()
            show('本轮已停止','Check the last report and the chat. Never resend an uncertain message.')
            raise
