"""One supervised call per type after receipt on the bound second phone. No redial."""
from roundtrip import Phone, idle, demand, P, time, mark
import re
from copy import copy
from concurrent.futures import ThreadPoolExecutor
from call_result import report,call_anchor,TARGET_SECONDS
DURATION=TARGET_SECONDS
WORDS={'voice':'语音','video':'视频'}
END=('挂断','挂断电话','结束通话','挂断通话','挂断语音通话','挂断视频通话')
END_CONTROL=("type == 'XCUIElementTypeButton' AND (label BEGINSWITH '挂断' OR "
             "label BEGINSWITH '结束通话') AND rect.y > 290 AND visible == 1 AND enabled == 1")
PICK=('接听','接听语音通话','接听视频通话','接受','接听电话')
REFUSE=('拒绝','拒接','拒绝接听','不接听')
MEDIA=('麦克风','摄像头','扬声器','切换摄像头','切到语音通话','切换为语音通话','免提','静音','麦克风已开','摄像头已开','扬声器已开','麦克风已开启','扬声器已开启','扬声器已关闭')
def enabled(p):
    p.req('/appium/settings',{'settings':{'elementResponseAttributes':'type,rect,label'}})

class _ReadBudget:
    """Share one short timeout across the guard and snapshot, never the clicks."""
    def __init__(self,http,seconds=2.5):
        self.http=http
        self.until=time.monotonic()+seconds

    def open(self,request,timeout):
        left=self.until-time.monotonic()
        if left<=0:raise TimeoutError('Call snapshot timed out')
        return self.http.open(request,timeout=min(left,timeout))

def read(p,budget=2.5):
    # Return only call controls, authorized peer identity, invitation labels and a running timer.
    # A stalled USB read must not consume the entire connection-confirmation window.
    if isinstance(p,Phone):
        p=copy(p)
        p.http=_ReadBudget(p.http,budget)
    p.guard()
    sample=[*END,*PICK,*REFUSE,*MEDIA,'表情','取消',p.peer,
            '语音通话','视频通话','等待对方接受邀请','正在等待对方接受邀请']
    terms="label IN {"+','.join("'"+k+"'" for k in sample)+"}"
    terms+=" OR (type == 'XCUIElementTypeButton' AND (label BEGINSWITH '挂断' OR label BEGINSWITH '结束通话' OR label BEGINSWITH '接听视频通话'))"
    terms+=" OR (type == 'XCUIElementTypeButton' AND (label CONTAINS '麦克风' OR label CONTAINS '扬声器' OR label CONTAINS '摄像头'))"
    terms+=" OR label MATCHES '([0-9]{2}:)?[0-9]{2}:[0-9]{2}'"
    for word in ('语音','视频'):
        terms+=" OR label CONTAINS '邀请你进行"+word+"通话' OR label CONTAINS '邀请你"+word+"通话'"
    rows=p.find('('+terms+') AND visible == 1 AND rect.y > 30 AND rect.y < '+str(p.h))
    return [('挂断' if (e.get('label') or '').startswith(('挂断','结束通话')) else e.get('label') or '',e) for e in rows]
def in_call(rows):
    return bool(matches(rows,END) or matches(rows,MEDIA) or any(
        any(k in label for k in ('麦克风','摄像头','扬声器')) and e['type']=='XCUIElementTypeButton'
        for label,e in rows))
def matches(rows,names):
    return [e for k,e in rows if k in names and e['type']=='XCUIElementTypeButton' and e['rect']['y']>290]
def peer(rows,p):
    return any(k==p.peer and 60<e['rect']['y']<p.h*.73 and e['rect']['x']>=0 for k,e in rows)
def invitation(rows,who,word):
    # WeChat may present its own compact invitation above the existing chat.
    # Require the verified caller and invitation on one line with both action buttons below.
    others=[k for k,e in rows if ('邀请你' in k or k in PICK) and
            any(opposite+'通话' in k for opposite in WORDS.values() if opposite!=word)]
    if others:return None
    answer=[e for k,e in rows if k in PICK and e['type']=='XCUIElementTypeButton']
    decline=[e for k,e in rows if k in REFUSE and e['type']=='XCUIElementTypeButton']
    if len(answer)!=1 or len(decline)!=1:return None
    a,d=answer[0]['rect'],decline[0]['rect']
    if 'width' in a and 'width' in d:
        if not (a['x']>=d['x']+d['width'] or d['x']>=a['x']+a['width']):return None
        if any(r['x']<0 or r['x']+r['width']>who.w or r['y']+r['height']>who.h for r in (a,d)):return None
    if min(a['y'],d['y'])>290:
        names=[e for k,e in rows if k==who.peer and 60<e['rect']['y']<min(a['y'],d['y'])]
        if len(names)==1 and not chat(rows,who) and peer(rows,who) and any(word+'通话' in k and ('邀请你' in k or k==word+'通话') for k,e in rows):
            return answer[0]
        return None
    if not (95<a['y']<230 and abs(a['y']-d['y'])<8 and a['x']>d['x']>who.w*.5):return None
    names=[e['rect'] for k,e in rows if k==who.peer and e['type']=='XCUIElementTypeStaticText' and 55<e['rect']['y']<a['y']]
    invite=[e['rect'] for k,e in rows if '邀请你' in k and word+'通话' in k and e['type']=='XCUIElementTypeStaticText']
    if len(names)==len(invite)==1 and abs(names[0]['y']-invite[0]['y'])<8 and names[0]['x']<invite[0]['x']:
        return answer[0]
    return None

def invited(rows,who,word):
    return invitation(rows,who,word) is not None

def outgoing_wait(rows,a):
    return (peer(rows,a) and not chat(rows,a) and not buttons(rows,PICK+REFUSE)
            and not any('邀请你' in k for k,e in rows)
            and bool(matches(rows,('取消',)) or any('等待对方' in k for k,e in rows)))

def verified_answer(a,b,word,compact_check=None):
    # A system overlay may intercept a visible WeChat button even when XCTest calls it hittable.
    # Small invites additionally require matching live pixels. Otherwise expand the invite.
    sender,receiver=read_both(a,b)
    answer=invitation(receiver,b,word)
    if answer is None or not outgoing_wait(sender,a):return None
    alert="type == 'XCUIElementTypeAlert' AND visible == 1"
    if b.find(alert):return None
    clear=False
    if answer['rect']['y']<230 and compact_check:
        clear=compact_check(b,answer,buttons(receiver,REFUSE)[0])
        if not clear:
            # A banner can still be sliding into place. Allow one fresh,
            # read-only sample before deciding to expand a covered invitation.
            time.sleep(.3)
            sender,receiver=read_both(a,b)
            answer=invitation(receiver,b,word)
            if not answer or not outgoing_wait(sender,a) or b.find(alert):return None
            if answer['rect']['y']<230:
                clear=compact_check(b,answer,buttons(receiver,REFUSE)[0])
    if clear:
        fresh_sender,fresh_receiver=read_both(a,b)
        target=invitation(fresh_receiver,b,word)
        if not (target and target['rect']==answer['rect'] and outgoing_wait(fresh_sender,a)):return None
        if b.find(alert) or not b.hittable(target):return None
        if not compact_check(b,target,buttons(fresh_receiver,REFUSE)[0]):return None
        return target
    if answer['rect']['y']<230:
        labels=[e for k,e in receiver if '邀请你' in k and word+'通话' in k and e['type']=='XCUIElementTypeStaticText']
        if len(labels)!=1 or not b.hittable(labels[0]):return None
        b.click(labels[0])
        for delay in (.55,.65,.85):
            time.sleep(delay)
            fresh=read(b)
            answer=invitation(fresh,b,word)
            if answer is not None and answer['rect']['y']>290:break
            if in_call(fresh) or b.find(alert):return None
        else:
            print('小窗未展开或身份不匹配，未点击接听。请检查悬浮按钮。',flush=True)
            return None
    if not b.hittable(answer) or b.find(alert):return None
    fresh_sender,fresh_receiver=read_both(a,b)
    if not outgoing_wait(fresh_sender,a) or b.find(alert):return None
    latest=invitation(fresh_receiver,b,word)
    if latest is None or latest['rect']!=answer['rect'] or latest['rect']['y']<=290:return None
    return latest if b.hittable(latest) else None

def seconds(rows):
    readings=set()
    for k,e in rows:
        if e['type']!='XCUIElementTypeButton' and re.fullmatch('([0-9]{2}:)?[0-5][0-9]:[0-5][0-9]',k):
            readings.add(sum(int(part)*60**i for i,part in enumerate(k.split(':')[::-1])))
    if len(readings)==1:return readings.pop()
def chat(rows,p):
    return any(k==p.peer and e['rect']['y']<112 for k,e in rows) and any(k=='表情' and e['rect']['y']>300 for k,e in rows)
def describe(rows,p):
    return dict(peer=peer(rows,p),answer=len(buttons(rows,PICK)),decline=len(buttons(rows,REFUSE)),
                end=len(matches(rows,END)),clock=seconds(rows),media=len(matches(rows,MEDIA)),
                voice=any('语音通话' in k for k,e in rows),video=any('视频通话' in k for k,e in rows),chat=chat(rows,p))
def buttons(rows,names):
    return [e for k,e in rows if k in names and e['type']=='XCUIElementTypeButton']

def ringing(rows,p):
    return bool(buttons(rows,PICK) or buttons(rows,REFUSE) or matches(rows,('取消',)) or
                any('等待对方' in k or '邀请你' in k for k,e in rows))

def active(p,rows):
    if chat(rows,p) or ringing(rows,p):return False
    clock=seconds(rows)
    if clock is not None and clock>30:return False
    return bool((matches(rows,END) and (peer(rows,p) or matches(rows,MEDIA))) or
                (clock is not None and (peer(rows,p) or in_call(rows))))

def connected(a,ra,b,rb):
    if not active(a,ra) or not active(b,rb):return False
    clocks=[seconds(r) for r in (ra,rb) if seconds(r) is not None]
    # Both screens must have left the invitation. Do not start a timer from a tap.
    return not clocks or max(clocks)-min(clocks)<=2

def observe(p):
    """A first snapshot during the incoming animation timed out in report 33.
    Retry the observation only. Never replay a tap or reuse the earlier UI.
    """
    try:
        if isinstance(p,Phone) and p.role=='B':
            return read(p,budget=5.0)
        return read(p)
    except RuntimeError as err:
        if 'driver unavailable' not in str(err):raise
        print(p.role,'通话界面切换时读取超时，重新读取控件，不重复操作。',flush=True)
        return read(p,budget=5.0)

def read_both(a,b):
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(observe,[a,b]))

def hangup_target(p,rows):
    if chat(rows,p) or ringing(rows,p):return None
    ends=matches(rows,END)
    if len(ends)!=1 or not (peer(rows,p) or matches(rows,MEDIA) or seconds(rows) is not None):
        return None
    if p.find("type == 'XCUIElementTypeAlert' AND visible == 1"):return None
    return ends[0] if p.hittable(ends[0]) else None

def tile_visible(phone,rows):
    # Both observed on the bound iPhones. A has a 99 x 213 button, B has 98 x 211.
    if rows or phone.find("type == 'XCUIElementTypeAlert' AND visible == 1"):return False
    controls=phone.find("type == 'XCUIElementTypeButton' AND visible == 1")
    if len(controls)!=1:return False
    r=controls[0]['rect']
    return (.70<r['x']/phone.w<.76 and .11<r['y']/phone.h<.16 and
            .23<r['width']/phone.w<.27 and .23<r['height']/phone.h<.27)

def reveal_video(phone,rows):
    if not tile_visible(phone,rows):return False
    phone.guard()
    phone.req('/wda/tap',{'x':int(phone.w*.44),'y':int(phone.h*.48)})
    time.sleep(.28)
    return True

def wake_video(phone,rows):
    return read(phone) if reveal_video(phone,rows) else rows

def watch_video_end(a,rows,deadline):
    # The toolbar can still be visible at 9 s and disappear at 10 s.
    # Sample only the end button. Discard its ID after every observation.
    ends=matches(rows,END)
    if len(ends)!=1 or not active(a,rows):return False
    expected=ends[0]['rect']
    alert="type == 'XCUIElementTypeAlert' AND visible == 1"
    for lead in (5.8,4.6,3.8,2.95,2.15):
        if time.monotonic()>=deadline-1.85:break
        time.sleep(max(0,deadline-lead-time.monotonic()))
        a.guard()
        found=a.find('('+END_CONTROL+') OR ('+alert+')')
        if not found:
            print('视频工具栏已收起，核对小窗后唤回。',flush=True)
            return reveal_video(a,[])
        if len(found)!=1 or found[0].get('type')!='XCUIElementTypeButton' or found[0]['rect']!=expected:
            return False
    return True

def recover_connection(a,b,kind,picked):
    # Read-only retries tolerate a lost response at the point WeChat opens its camera.
    # Never click Answer a second time. A pending USB read is not proof of connection.
    seen_after=None
    for _ in range(10):
        if time.monotonic()-picked>12:break
        try:
            rows,other=read_both(a,b)
            if chat(rows,a) and chat(other,b) and not ringing(other,b):break
            if ringing(rows,a) or ringing(other,b):
                seen_after=None
            elif kind=='video' and (not rows or not other):
                # The two phones hide video controls independently. Never tap a chat,
                # a new invite or a blank screen without the known picture-in-picture tile.
                if ((active(a,rows) if rows else tile_visible(a,rows)) and
                    (active(b,other) if other else tile_visible(b,other))):
                    if seen_after is None:seen_after=time.monotonic()
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        rows,other=pool.map(lambda q:read(q[0]) if q[1] else wake_video(*q),[(a,rows),(b,other)])
            if connected(a,rows,b,other):
                stamps=[seconds(q) for q in (rows,other) if seconds(q) is not None]
                observed=time.monotonic()-min(stamps,default=0)
                if not stamps and seen_after is not None:observed=seen_after
                return max(picked,observed)
        except RuntimeError as err:
            if 'driver unavailable' not in str(err):raise
            print('Reading both screens again after a temporary driver error.',flush=True)
        time.sleep(.2)
    return None

def video_end_seen(a):
    """Sample the transition without looking up the disappearing caller button.

    Only keep the time and geometry. This cannot start a timer by itself and
    the element reference must never be reused for a click.
    """
    probe=copy(a)
    if isinstance(probe,Phone):
        probe.http=_ReadBudget(probe.http,1.8)
    query="("+END_CONTROL+") OR (type == 'XCUIElementTypeAlert' AND visible == 1)"
    for pause in (0,.12,.18):
        if pause:time.sleep(pause)
        try:
            probe.guard()
            hits=probe.find(query)
        except RuntimeError as err:
            if 'driver unavailable' in str(err):return None
            raise
        if not hits:continue
        if len(hits)!=1 or hits[0]['type']!='XCUIElementTypeButton':return None
        return time.monotonic(),dict(hits[0]['rect'])
    return None

def sender_connection(a,kind,picked):
    """After B answered once, time A's live UI independently of the USB feed on B.
    Final pass still requires the two on-device receipts and A's hangup.
    """
    seen=video_end_seen(a) if kind=='video' else None
    while time.monotonic()-picked<10:
        try:
            sample_start=time.monotonic()
            rows=observe(a)
            if kind=='video' and not rows:rows=wake_video(a,rows)
            if chat(rows,a):return None
            if ringing(rows,a):seen=None
            if active(a,rows) and not ringing(rows,a):
                duration=seconds(rows)
                ends=matches(rows,END)
                if duration is not None or (ends and matches(rows,MEDIA)):
                    observed=time.monotonic()
                    if duration is None and seen and len(ends)==1 and ends[0]['rect']==seen[1]:
                        # #43. A full WDA read retried an expired element for 5 s.
                        # The successful scoped read already saw this same button.
                        stamp=max(picked,seen[0])
                        print('A 视频挂断键首次可见，已复核通话中控件。复核耗时 %.2f 秒'%(observed-stamp),flush=True)
                    else:
                        stamp=max(picked,(sample_start+observed)/2-(duration or 0))
                    print('A 接通界面已确认，计时器读数',duration,'采样耗时 %.2f 秒'%(observed-sample_start),flush=True)
                    return stamp
            time.sleep(.15)
        except RuntimeError as err:
            if 'driver unavailable' not in str(err):raise
    return None

def hangup_at_deadline(a,b,started,attempt,event=lambda *args:None,kind='voice'):
    # After connection is proven, A's hangup must not depend on B's USB connection.
    deadline=started+DURATION
    # #46. A full video snapshot may need a second read over USB. Start the
    # read early, but wake the toolbar late enough for it to stay visible.
    lead=9.5 if kind=='video' else 2.8
    time.sleep(max(0,deadline-lead-time.monotonic()))
    rows=observe(a)
    demand(not (chat(rows,a) or ringing(rows,a)),'通话已结束或有其他来电。')
    if kind=='video':
        if matches(rows,END):
            if not watch_video_end(a,rows,deadline):return None,None
        else:
            time.sleep(max(0,deadline-5.8-time.monotonic()))
        if rows and not matches(rows,END) and active(a,rows) and seconds(rows) is not None:
            rows=observe(a)
            demand(not (chat(rows,a) or ringing(rows,a)),'通话已结束或有其他来电。')
    if kind=='video' and not rows:
        rows=wake_video(a,rows)
    elif kind=='video' and not matches(rows,END) and active(a,rows) and seconds(rows) is not None:
        if not a.find("type == 'XCUIElementTypeAlert' AND visible == 1"):
            a.guard()
            a.req('/wda/tap',{'x':int(a.w*.44),'y':int(a.h*.48)})
            time.sleep(.28)
            rows=observe(a)
    if not active(a,rows):return None,None
    # Query only the verified hang-up button. Its WDA identity is specific to this call.
    # An expired element must fail without falling back to an old coordinate.
    time.sleep(max(0,deadline-1.85-time.monotonic()))
    a.guard()
    targets=a.find(END_CONTROL)
    if len(targets)!=1 or a.find("type == 'XCUIElementTypeAlert' AND visible == 1"):return None,None
    target=targets[0]
    original=matches(rows,END)
    if len(original)!=1 or original[0]['rect']!=target['rect']:return None,None
    time.sleep(max(0,deadline-.55-time.monotonic()))
    if not a.hittable(target):return None,None
    time.sleep(max(0,deadline-time.monotonic()))
    attempt.append('A')
    print('A 开始挂断 %.2f 秒'%(time.monotonic()-started),flush=True)
    a.click(target)
    elapsed=time.monotonic()-started
    event('end',elapsed)
    return 'A',elapsed

def cancel_waiting(a,rows):
    # A has a centered Cancel control only while ringing. Never cancel a generic dialog.
    controls=matches(rows,('取消',))
    if chat(rows,a) or not peer(rows,a) or len(controls)!=1 or matches(rows,END):return False
    rect=controls[0]['rect']
    if not (.4*a.w<rect['x']+rect['width']/2<.6*a.w and rect['y']>.65*a.h):return False
    if len(matches(rows,MEDIA))<2 or a.find("type == 'XCUIElementTypeAlert' AND visible == 1"):return False
    a.click(controls[0])
    return True

def sheet(p,word):
    p.guard()
    p.one("type == 'XCUIElementTypeOther' AND "+ "label == '"+p.peer+"' AND rect.y < 110")
    call_anchor(p,visible=False)
    choices={}
    for s in ('语音通话','视频通话','取消'):
        choices[s]=p.one("type == 'XCUIElementTypeButton' AND label == '"+s+"' AND rect.y > 450 AND rect.width > 300 AND visible == 1")
    return choices[word+'通话']

def stop_call(a,b,attempt,allow_cancel=False):
    # Only use a unique in-call control, never a coordinate or notification.
    if attempt:return None
    for p in ((a,) if allow_cancel else (a,b)):
        try:
            rows=observe(p)
            if chat(rows,p):continue
            if p is a and allow_cancel and cancel_waiting(a,rows):
                print('Cancelled unconnected outgoing invite',flush=True)
                return 'cancelled'
            if allow_cancel and not peer(rows,a):continue
            end=hangup_target(p,rows)
            if end is not None:
                attempt.append(p.role)
                p.click(end)
                print('End button pressed on',p.role,flush=True)
                return p.role
        except RuntimeError:
            if attempt:raise
            continue
    return None

def run(kind,menu_open=False,phones=None,event=lambda *args:None,before_dial=None,*,previous=None):
    if phones is None:idle()
    word=WORDS[kind]
    demand((P/'round-delivered').exists(),'Missing cross-device receipt')
    demand(not (P/('round-'+kind)).exists(),'Already attempted. No redial.')
    a,b=phones or (Phone('A'),Phone('B'))
    b.chat()
    if not menu_open:
        a.chat()
        icon=a.panel()
        event("menu")
        time.sleep(.65)
        a.click(icon)
        time.sleep(.65)
    enabled(a)
    enabled(b)
    target=sheet(a,word)
    b.chat()
    call_anchor(b)
    target=sheet(a,word)
    if before_dial:before_dial(kind)
    event('dial')
    mark(kind)
    picked=None
    started=None
    ended=None
    elapsed=None
    prev=None
    checked=False
    attempt=[]
    try:
        # A dropped response can still mean the invite went out. Include the
        # one dial in the cleanup scope, and never retry it.
        a.click(target)
        print(kind,'single outgoing attempt',flush=True)
        t0=time.monotonic()
        while time.monotonic()-t0<22:
            try:
                rows=observe(b)
            except RuntimeError as err:
                if 'driver unavailable' not in str(err):raise
                time.sleep(.25)
                continue
            state=describe(rows,b)
            if prev!=state:print('B',state,flush=True);prev=state
            if invited(rows,b,word) and not checked and time.monotonic()-t0<22:
                checked=True
                from invite import clear_buttons
                event('invite')
                fresh=verified_answer(a,b,word,clear_buttons)
                if fresh is None:
                    print('无法确认接听控件，检查双端状态，不重复点击。',flush=True)
                    current=read(b)
                    if in_call(current) and not ringing(current,b) and not chat(current,b):
                        picked=time.monotonic()
                    break
                demand(time.monotonic()-t0<22,'来电确认超时，不点击旧接听键。')
                mark(kind+'-answer')
                picked=time.monotonic()
                event('pick',fresh['rect']['y'])
                b.click(fresh)
                picked=time.monotonic()
                print('B 已点击接听，等待 A 端接通证据。',flush=True)
                break
            time.sleep(.25)
        demand(picked is not None,'未找到可安全点击的完整来电界面，未自动接听')
        started=(sender_connection(a,kind,picked)
                 if (P/('round-'+kind+'-answer')).exists()
                 else recover_connection(a,b,kind,picked))
        demand(started is not None,'未确认接通。请检查悬浮球、权限与通话记录。')
        print('Connection verified, starting timer',flush=True)
        event('connected')
        ended,elapsed=hangup_at_deadline(a,b,started,attempt,event,kind)
        if ended is None:
            time.sleep(max(0,started+DURATION-time.monotonic()))
            ended=stop_call(a,b,attempt)
            elapsed=time.monotonic()-started
        demand(ended is not None,'Could not verify hangup control. Check the call manually.')
        print(ended,'hangup acknowledged after %.2f seconds'%elapsed,flush=True)
    finally:
        if not ended and not attempt:
            if started is not None:time.sleep(max(0,started+DURATION-time.monotonic()))
            if kind=='video' and picked is not None and (P/'round-video-answer').exists():
                # Recovery is gated by this round's answer and a verified in-call screen.
                try:
                    current=read(a)
                    if not current:current=wake_video(a,current)
                    if not chat(current,a) and not ringing(current,a) and matches(current,MEDIA):
                        ctl=hangup_target(a,current)
                        if ctl:
                            attempt.append('A')
                            a.click(ctl)
                            print('Recovery ended video. Timing remains unverified.',flush=True)
                except RuntimeError:pass
            if not attempt:print('Cleanup hangup',stop_call(a,b,attempt,allow_cancel=started is None),flush=True)
    for _ in range(6):
        time.sleep(.55)
        if chat(observe(a),a) and chat(observe(b),b):
            print('Both chats restored',flush=True)
            demand(ended=='A','B had to end instead of A')
            event('chat')
            status=report(a,b,kind,ended,elapsed,previous=previous)
            demand(status=='passed','Dual call checks failed: '+status)
            demand((P/('round-'+kind+'-answer')).exists(),'No automated answer attempt')
            mark(kind+'-done')
            return
    raise RuntimeError('Check both screens. End of call not verified.')
