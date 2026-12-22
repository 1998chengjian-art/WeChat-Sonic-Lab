"""One supervised WeChat exercise. Each irreversible step is consumed before tapping."""
import fcntl,json,os,re,sys,time,tempfile
from contextlib import contextmanager
from pathlib import Path
import calls,roundtrip
from call_result import read_receipt
from preview import P,Phone,demand,idle,db
from display_event import show,bubble_zone
from message_debug import bindings
from paired_check import confirm_agent,require_clear
from wda_session import bound

TICKET=P/'paired-once'
TITLE='04 · 实发实拨 | 文字、语音、视频 · 需本机确认'

@contextmanager
def permit(folder, *, active=None):
    if active is None:
        idle()
    else:
        from native_calls import current
        demand(current()[:2]==active and (folder/'report').read_text()==active[0],'Wrong active report')
    demand(folder.parent==P/'manual-rounds' and re.fullmatch('pair-[a-zA-Z0-9_-]+',folder.name),'Invalid directory')
    with (P/'duo.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        peers=bindings()
        demand(active is None or peers==active[1],'Contact changed before run')
        with TICKET.open('x') as out:
            try:
                fcntl.flock(out,fcntl.LOCK_EX|fcntl.LOCK_NB)
                json.dump(dict(folder=folder.name,until=time.time()+360,peers=peers,allowed=['text','voice','video']),out)
                out.flush()
                yield
            finally:TICKET.unlink(missing_ok=True)

def authorize():
    demand(TICKET.is_file(),'04 requires explicit local approval, no action.')
    with TICKET.open() as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:pass
        else:raise RuntimeError('No local operator')
        data=json.load(f)
    demand(0<data['until']-time.time()<=360 and data['peers']==bindings(),'Expired or changed peers')
    demand(data['allowed']==['text','voice','video'] and re.fullmatch('pair-[a-zA-Z0-9_-]+',data['folder']),'Invalid scope')
    d=P/'manual-rounds'/data['folder']
    demand(d.is_dir() and not d.is_symlink(),'Missing exercise')
    rid=db("select id from results where suite_id=4 and project_id=1 and status=0")
    demand(rid.isdecimal() and db("select name from test_suites where id=4 and project_id=1")==TITLE,'Unexpected suite')
    for _ in range(25):
        if (d/'report').exists():break
        time.sleep(.2)
    demand((d/'report').read_text()==rid,'Different exercise')
    return d

def tested_rows(a,b,body,receipt=False):
    zones={}
    for p in (a,b):
        p.chat()
        rows=roundtrip.bubbles(p,body)
        demand(len(rows)==1,'Missing or ambiguous test message')
        zones[p.role]=bubble_zone(p,rows[0])
    return zones

def display(kind,action,*args):
    word='语音' if kind=='voice' else '视频'
    label='Voice' if kind=='voice' else 'Video'
    if action=='menu':show(word+' · 选择通话方式',label+'  /  The sender opens the call menu.',A=['menu'],B=['chat'])
    if action=='dial':show(word+' · A 发起邀请',label+'  /  One outgoing invitation. No redial.',A=['calling'],B=['chat'])
    if action=='invite':show(word+' · B 核对邀请',label+'  /  Check caller, call type and both action buttons.',B=['invite'])
    if action=='pick':show(word+' · B 点击接听',label+'  /  Answer on B and verify both devices before starting the timer.',B=['invite'] if args[0]<230 else ['calling'])
    if action=='connected':show(word+' · 双端确认接通',label+'  /  Both phones are in the call. Target duration is 15 seconds.',A=['active'],B=['active'])
    if action=='end':show(word+' · 收到 A 挂断指令回执',label+'  /  Hangup command acknowledged at %.2f seconds. Verify both call records.'%args[0],A=['chat'],B=['chat'])
    if action=='chat':show(word+' · 核对通话记录',label+'  /  The two phones are back in the chat.',A=['chat'],B=['chat'])

def run(driver):
    confirm_agent()
    d=authorize()
    with (d/'started').open('x') as flag:flag.write(str(time.time()))
    driver.front()
    roundtrip.P=calls.P=d
    a,b=Phone('A',session=driver.sid),Phone('B',new=True)
    for p in (a,b):
        require_clear(p)
        show(p.role+' · 通讯录查找',p.role+'  /  Search for one exact match in Contacts. Private rows are hidden.',**{p.role:['search']})
        time.sleep(.4)
        p.enter_by_name()
        p.chat()
        demand(not roundtrip.value(p),'Existing text in chat')
        show(p.role+' · 单聊已核对',p.role+'  /  Correct chat title and empty input field.',**{p.role:['chat']})
        print(p.role,'verified by Contacts search',flush=True)
    def recheck(*args):
        demand(authorize()==d,'Exercise changed')
        confirm_agent()
        if not args:
            require_clear(a);require_clear(b)
    recheck()
    show('A · 输入混合文字','English, Arabic, an emoji and a unique test marker.',A=['chat'])
    roundtrip.prepare((a,b))
    show('A · 核对输入内容','Check the draft and the new marker before sending once.',A=['edit'])
    time.sleep(.8)
    roundtrip.send((a,b),precommit=recheck)
    body=roundtrip.text()
    zones=tested_rows(a,b,body)
    tip=P/'latest-paired'
    tmp=d/'pointer'
    tmp.write_text(d.name)
    tmp.replace(tip)
    show('双方已匹配本次新消息','The new mixed text appears once on A and once on B. The sender field is empty.',**zones)
    time.sleep(3)
    outcomes=[]
    for kind in ('voice','video'):
        recheck()
        a.chat();b.chat()
        require_clear(a);require_clear(b)
        demand(not roundtrip.value(a) and not roundtrip.value(b),'Unexpected draft')
        try:
            calls.run(kind,phones=(a,b),event=lambda *args:display(kind,*args),before_dial=recheck)
            outcomes.append('passed')
        except RuntimeError as err:
            print(kind,'stopped',str(err)[:135],flush=True)
            show('本次通话未通过','No automatic redial. Check both records.',A=['chat'],B=['chat'])
            outcomes.append('failed')
            # Proceed to the other, distinct approved call only after verified teardown.
            if kind!='voice' or not (d/'round-voice').exists():break
            time.sleep(2)
            a.chat();b.chat()
            if any(read_receipt(p,'voice')[0] not in ('connected','not-connected') for p in (a,b)):break
        time.sleep(2)
    print('Voice and video outcomes',outcomes,flush=True)
    demand(outcomes==['passed','passed'],'Check incomplete call evidence. No redial.')
    show('文字、语音和视频均已核对','Both incoming calls were answered. Two matching call records were verified.',A=['chat'],B=['chat'])
