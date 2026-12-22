"""Operator-supervised M01. No unattended suite, calls, media, or retries."""
import contextlib
import fcntl
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import time

from lab import P, db
from paired_check import confirm_agent, require_clear
from preview import Phone, idle, demand
from wda_session import bound, device
import roundtrip

ACTIVE=P/'m01-active'

def bindings():
    fields=[bound('A'),bound('B')]+[(P/k).read_text().strip() for k in ('preview-contact','peer-b')]
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()

def validate(meta,session,action,prior,now):
    demand(action in ('gate','contact','text'),'Unsupported operation')
    demand(0<meta['until']-now<=180,'Confirmation expired')
    demand(meta['bindings']==bindings(),'Device or peer changed')
    demand(meta['action']=='text' and meta['limit']==1,'Only a single text is allowed')
    demand(re.fullmatch('[a-zA-Z0-9-]{8,80}',session),'Invalid session')
    demand(prior=={'gate':[], 'contact':['gate'], 'text':['gate','contact']}[action],
           'Invalid step order or duplicate request')

def check_ticket(sid,action,claim):
    # The interactive process owns the lock until the isolated debug run ends.
    with ACTIVE.open('r') as src:
        try:fcntl.flock(src,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:pass
        else:raise RuntimeError('No operator present')
        meta=json.load(src)
    demand(re.fullmatch('m01-[A-Za-z0-9_-]+',meta['folder']),'Invalid round')
    d=P/'manual-rounds'/meta['folder']
    previous=[name for name in ('gate','contact','text') if (d/name).exists()]
    if not claim:
        demand(action=='text' and previous==['gate','contact','text'],'No active attempt')
        previous=previous[:2]
    validate(meta,sid,action,previous,time.time())
    if previous:
        demand((d/'gate').read_text()==sid,'Different driver session')
    if claim:
        with (d/action).open('x') as stamp:stamp.write(sid)
    return d

def check_device():
    confirm_agent()
    demand(db('select count(*) from results where status=0')=='0','Suite is running')
    demand(db("select status from devices where agent_id=1 and lower(replace(ud_id,'-',''))='"+bound("A")+"'")=='DEBUGGING',
           'Only the dedicated M01 debug run is eligible')

def step(action,driver):
    check_device()
    d=check_ticket(driver.sid,action,True)
    if action=='gate':
        print('M01  One text, dedicated debug session. No calls.')
        return
    driver.front()
    a=Phone('A',session=driver.sid,endpoint=driver.host)
    b=Phone('B',new=action=='contact')
    for p in (a,b):
        require_clear(p)
        if action=='contact' and p.role=='B':p.enter_by_name()
        p.chat()
        if p.role=='B' or action=='contact':demand(not roundtrip.value(p),'Existing draft. No edits.')
    if action=='contact':
        print('M01  Both peers verified by name in Contacts.')
        return
    def before_send():
        check_device()
        demand(check_ticket(driver.sid,action,False)==d,'Session changed')
        for p in (a,b):require_clear(p)
    before_send()
    # Agent runs each script in a new interpreter. Keep all attempt flags in this round.
    roundtrip.P=d
    roundtrip.native_draft(a,b)
    if roundtrip.send((a,b),precommit=before_send):
        tmp=d/'pointer'
        tmp.write_text(d.name)
        tmp.replace(P/'latest-paired')

@contextlib.contextmanager
def permit():
    demand(sys.stdin.isatty(),'Use an interactive terminal')
    with (P/'duo.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        idle()
        stamp=bindings()
        print('本次只发 1 条 Hello مرحبا 🙂 和随机测试编号。无通话或付款。请勿共享确认窗口。')
        print('请确认 A 的收件人和 B 的对方备注分别为',*( (P/name).read_text().strip() for name in ('preview-contact','peer-b')))
        start=time.monotonic()
        answer=input('双方均同意且两机均在微信「我」时，输入「仅发一条文字」确认。其他输入取消。 ')
        demand(answer=='仅发一条文字' and time.monotonic()-start<90,'Cancelled, nothing sent')
        idle()
        demand(stamp==bindings(),'Bindings changed')
        root=P/'manual-rounds'
        root.mkdir(mode=0o700,exist_ok=True)
        folder=Path(tempfile.mkdtemp(dir=root,prefix='m01-'))
        with ACTIVE.open('x') as f:
            try:
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
                json.dump(dict(until=time.time()+180,bindings=stamp,action='text',limit=1,folder=folder.name),f)
                f.flush()
                yield folder
            finally:
                ACTIVE.unlink(missing_ok=True)

def launch():
    # Keep network and web socket dependencies out of the Agent's Python environment.
    import websocket
    import platform_api as svc
    from registered import wait
    from pair import check
    idle()
    wait('AB')
    demand(check('A') and check('B'),'Both phones must be ready')
    svc.connect()
    from sonic_catalog import verify
    verify(2)
    cid=db("select id from test_cases where project_id=1 and name like 'M01 · %'")
    demand(cid.isdecimal(),'Missing M01')
    agents=svc.api('agents/list')
    demand(len(agents)==1 and agents[0]['port']==19845,'Wrong Agent')
    with permit() as folder:
        url='ws://127.0.0.1:19845/websockets/ios/'+agents[0]['secretKey']+'/'+device()+'/'+svc.token
        sock=websocket.create_connection(url,timeout=100,http_no_proxy=['127.0.0.1'])
        try:
            requested=False
            for _ in range(120):
                msg=json.loads(sock.recv())
                if msg.get('msg')=='openDriver' and not requested:
                    demand(msg['status']=='success','Driver unavailable')
                    requested=True
                    sock.send(json.dumps(dict(type='debug',detail='runStep',caseId=int(cid))))
                if msg.get('msg')=='status':
                    demand(requested and msg['status']==1 and (folder/'round-delivered').exists(),'No confirmed receipt')
                    print('M01  本轮新文字已在两机确认。')
                    return
            raise RuntimeError('Debug did not finish')
        finally:sock.close()

if __name__=='__main__':
    if sys.argv[1:]!=['--live'] or not sys.stdin.isatty():
        raise SystemExit('实发未启用。只读演示请在 Sonic 运行 03。')
    try:launch()
    except Exception:
        raise SystemExit('未完成，不会重发。请检查双机及本轮记录，若有草稿请本人核对。')
