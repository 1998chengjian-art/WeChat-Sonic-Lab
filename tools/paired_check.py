"""Non-sending inspection of the bound test pair. Reuse A's Sonic session if present."""
import fcntl
import re
import sys
import time
from preview import P, Phone, demand, idle, db
from registered import registered
from wda_session import bound, norm
from roundtrip import bubbles, value

TITLE='03 · 双机核对 | 已有文字与消息入口'
BLOCKERS="(type == 'XCUIElementTypeAlert' OR label IN {'接听','拒接','拒绝接听','挂断'} OR label CONTAINS '邀请你进行视频通话' OR label CONTAINS '邀请你进行语音通话') AND visible == 1"

def current_folder(root):
    # Pin to the newest positively verified receipt. Do not silently fall back after a mismatch.
    tip=root/'latest-paired'
    if tip.is_file():
        name=tip.read_text().strip()
        demand(re.fullmatch('(?:pair|m01|messages)-[a-zA-Z0-9_-]+',name),'Invalid evidence pointer')
        root=root/'manual-rounds'/name
        demand(root.is_dir() and not root.is_symlink(),'Missing evidence directory')
    return root

def current_body(root):
    root=current_folder(root)
    demand(all((root/f'round-{k}').is_file() for k in ('token','send','delivered')),
           'No delivered test record')
    token=(root/'round-token').read_text().strip()
    demand(re.fullmatch(r'LAB-(?:[0-9A-F]{6}|[0-9]{13})',token),'Invalid test marker')
    return 'Hello مرحبا 🙂 '+token

def review_body(root):
    folder=current_folder(root)
    body=current_body(folder)
    # M11 quotes M01. M12 repeats just the reply, carrying the same round ID
    # near the bottom of a long chat. Never fall back to a previous round.
    return 'Reply '+body.split()[-1] if (folder/'forward-confirmed').is_file() else body

def forwarded_row(phone,body,visible=True):
    """Find the one plain copy, even when the quoted reply is also visible."""
    from message_evidence import _matches
    demand(re.fullmatch(r'Reply LAB-(?:[0-9A-F]{6}|[0-9]{13})',body),'Unexpected forward ID')
    hits=(bubbles(phone,body) if visible else phone.find(
        "type == 'XCUIElementTypeOther' AND label CONTAINS '"+body+"' AND rect.y > 92"))
    demand(len(hits)<=2,'Too many copies of this message')
    matches=[]
    for el in hits:
        label=el.get('label') or phone.req(phone.path(el)+'/attribute/label') or ''
        fields=re.split(r'[,，:：]',label,1)
        demand(len(fields)==2 and fields[0].strip()==('我' if phone.role=='A' else phone.peer),
               '消息收发方向异常。')
        if _matches('forward',(body,''),fields[1])[0]:
            matches.append(el)
        else:
            demand(any(word in fields[1] for word in ('引用','回复')),'无法识别本轮转发。')
    demand(len(matches)<=1,'本轮存在重复转发。')
    if not matches:return None
    demand(all(el is matches[0] or el['rect']['y']<matches[0]['rect']['y'] for el in hits),
           '转发与引用顺序异常。')
    return matches[0]

def require_clear(phone):
    phone.guard()
    demand(not phone.find(BLOCKERS),phone.role+' detected a call or system prompt')

def verify_existing(phone, body):
    phone.chat()
    demand(not value(phone),phone.role+' has an existing draft. No edits made.')
    # A freshly opened chat can draw the toolbar before it populates the bubbles.
    # Only retry reads. Reject duplicates immediately, even during transitions.
    deadline=time.monotonic()+8
    seen=False
    while True:
        if body.startswith('Reply '):
            found=forwarded_row(phone,body) is not None
        else:
            hits=bubbles(phone,body)
            demand(len(hits)<=1,phone.role+' duplicate test markers')
            found=bool(hits)
        if found and seen:break
        seen=found
        demand(time.monotonic()<deadline,phone.role+' needs one stable visible original test message. Check scroll position.')
        time.sleep(.45)
        phone.chat()
    print(phone.role,'  1 visible match  /  单聊、空输入栏和已有测试文字匹配',flush=True)

def entry(p,library,name,bottom):
    strategy,locator=library[name]
    demand(strategy=='accessibilityId' and re.fullmatch('[一-龥]{1,14}',locator),'Unexpected locator')
    return p.one("type == 'XCUIElementTypeButton' AND label == '"+locator+"' AND rect.y > "+
                 str(bottom)+" AND rect.y < "+str(p.h-30)+" AND visible == 1")

def inspect_menu(p,library):
    # The only chat toolbar button we tap here is More. Never open a picker, camera or call.
    require_clear(p)
    p.chat()
    demand(not value(p),'Existing draft')
    entry(p,library,'表情入口',320)
    entry(p,library,'切换到语音',320)
    panel="type == 'XCUIElementTypeButton' AND label == '视频通话' AND rect.y > 470 AND visible == 1"
    was_open=bool(p.find(panel))
    if not was_open:
        p.panel()
    try:
        for key in ('相册','拍摄','位置','通话入口'):
            entry(p,library,key,470)
        print('A  照片、拍摄、位置、通话入口可见，语音和表情按钮可见。未调用这些功能。',flush=True)
    finally:
        if not was_open:
            p.chat()
            require_clear(p)
            demand(len(p.find(panel))==1 and not value(p),'Menu changed. No cleanup tap.')
            p.click(p.more())
            time.sleep(.65)
            p.chat()
            demand(not p.find(panel),'Menu did not close')

def check_pair(sid=None, navigate=True, menu=True, root=P, library=None):
    body=review_body(root)
    a=Phone('A',new=sid is None,session=sid)
    b=Phone('B',new=True)
    for p in (a,b):
        require_clear(p)
        if navigate:
            from display_event import show
            show(p.role+' · 核对单聊','Check the exact contact. Other contacts are hidden.',**{p.role:['search']})
            time.sleep(.35)
            p.enter()
            show(p.role+' · 核对已有文字','Check the previous message, with no new send.',**{p.role:['chat']})
        verify_existing(p,body)
    if menu:
        from display_event import show
        show('A · 检查消息入口','Verify six controls on A, then close the menu.')
        inspect_menu(a,library)
    print('PASS  Both screens show the same earlier test message. No new send or call.',flush=True)

def await_review_pair(timeout=8):
    """P01 only. Wait for the SAME idle receiver. Never relaunch WDA or replay a tap."""
    from wda_session import ready
    ids = (bound('A'), bound('B'))
    deadline = time.monotonic() + timeout
    announced = False
    while True:
        demand(ids == (bound('A'), bound('B')), 'P01 device binding changed')
        status = db("select status from devices where agent_id=1 and platform=2 "
                    "and lower(replace(ud_id,'-',''))='"+ids[1]+"'")
        demand(status in ('ONLINE','OFFLINE','DISCONNECTED'), 'P01 B missing or busy')
        if status=='ONLINE' and registered('AB') and ready('B'):
            demand(ids == (bound('A'), bound('B')), 'P01 device binding changed')
            if announced:print('P01 双机状态已恢复，继续核对原编号。',flush=True)
            return
        left = deadline - time.monotonic()
        demand(left>0, 'P01 pair unavailable. Check USB, iOS registrations and B driver. No action replayed.')
        if not announced:
            print('P01 等待双机注册和 B 驱动恢复，仅重查连接。',flush=True)
            announced=True
        time.sleep(min(.6,left))

def confirm_agent(*,review=False):
    demand(len(sys.argv)>=5 and norm(sys.argv[2])==bound('A'),'Only bound A can host this check')
    demand(db("select project_name from projects where id=1")=='WeChat iOS Lab','Wrong lab')
    if review:
        return await_review_pair()
    demand(registered('AB'),'Wait for both iOS registrations')
    demand(db("select status from devices where agent_id=1 and lower(replace(ud_id,'-',''))='"+bound("B")+"'")=='ONLINE',
           'B must be online and idle')

def from_agent(driver):
    with (P/'duo.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        confirm_agent()
        driver.front()
        check_pair(driver.sid,library=driver.library)

def manual():
    with (P/'duo.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        idle()
        check_pair(navigate=False,menu=False)

if __name__=='__main__':
    try:manual()
    except (RuntimeError,OSError) as exc:
        print('未完成复核，请确认两个单聊中的原测试消息都在屏幕内。')
        print(str(exc) if isinstance(exc,RuntimeError) else 'Please finish other checks first.')
        sys.exit(2)
