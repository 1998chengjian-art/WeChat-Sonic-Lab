"""Local reverse proxy for the native Run button only. Never replay a launch."""
import fcntl
import json
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

from lab import db,P
from registered import registered
from wda_session import ready,boot,paths
from pair import get,online

MUTEX=threading.Lock()
ROUTE='/api/controller/testSuites/runSuite'
LABELS={'A':'A（15 Pro）','B':'B（12 Pro）'}
SCREEN_WAIT=30

def gateway(path,token):
    conn=HTTPConnection('127.0.0.1',19841,timeout=12)
    try:
        conn.request('GET',path,headers={'SonicToken':token,'Accept-Language':'zh_CN',
                                         'Host':'127.0.0.1:19840','Connection':'close'})
        response=conn.getresponse()
        if response.status!=200:raise OSError('Gateway unavailable')
        return json.loads(response.read())
    finally:
        conn.close()

def idle():
    running=db('select id from results where status=0 order by id desc limit 1')
    if running:raise RuntimeError('报告 #'+running+' 正在运行，请查看测试报告，结束后再点运行。')
    if db("select count(*) from devices where status in ('TESTING','OCCUPY','DEBUGGING')")!='0':
        raise RuntimeError('设备被占用，请结束远程调试或等设备空闲。')

def confirmed(number=2):
    import message_suite as ms
    try:
        with ms.ACTIVE.open() as f:
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:pass
            else:return False
            ticket=json.load(f)
        d=P/'manual-rounds'/ticket['folder']
        return (number in (2,4,5) and ticket.get('number',2)==number and
                ticket['peer']==ms.bindings() and 0<ticket['until']-time.time()<=ms.WINDOW and
                ticket['actions']==ms.allowed(number) and d.is_dir() and not d.is_symlink() and
                (number!=4 or (ticket.get('options')=={} and (d/'confirmed-recording').is_file())) and
                (number!=5 or ((d/'confirmed-recording').is_file() and len(ticket['actions'])==15
                               and ticket['actions'][-1]=='review' and 'transfer' not in str(ticket['actions']))) and
                not (d/'stopped').exists() and not (d/'report').exists())
    except (OSError,ValueError,KeyError,TypeError):
        return False

def locked(role):
    value=get(role,'/wda/locked')
    if type(value) is not bool:
        raise RuntimeError(LABELS[role]+' 无法确认锁屏状态，未运行。')
    return value

def wake_once(role):
    # WDA's non-session unlock only presses Home. Never enter a passcode.
    conn=HTTPConnection('127.0.0.1',paths(role)[0],timeout=8)
    try:
        conn.request('POST','/wda/unlock',body=b'{}',headers={'Content-Type':'application/json'})
        conn.getresponse().read()
    except OSError:
        # WDA may time out while iOS waits for Face ID. Only read back the lock flag.
        pass
    finally:
        conn.close()

def notify_unlock(roles):
    labels='、'.join(LABELS[r] for r in roles)
    msg=labels+' 已锁屏。需要时请本人验证，回到微信「我」。30 秒内就绪会自动继续。'
    print(msg,flush=True)
    try:
        subprocess.run(['/usr/bin/osascript','-e','display notification "'+msg+'" with title "Sonic"'],
                       capture_output=True,timeout=2)
    except (OSError,subprocess.TimeoutExpired):
        pass

def await_screens(roles,asleep,needs_wechat):
    idle()
    notify_unlock(asleep)
    deadline=time.monotonic()+SCREEN_WAIT
    with ThreadPoolExecutor(max_workers=len(asleep)) as pool:
        list(pool.map(wake_once,asleep))
    while True:
        pending=[]
        for role in roles:
            if locked(role):
                pending.append(LABELS[role]+' 仍在锁屏')
            elif role in needs_wechat and get(role,'/wda/activeAppInfo')['bundleId']!='com.tencent.xin':
                pending.append(LABELS[role]+' 未回到微信')
        remaining=deadline-time.monotonic()
        if remaining<=0:
            raise RuntimeError(('、'.join(pending) or '等待超时')+'。请本人解锁并回到微信「我」，本次未运行。')
        if not pending:
            break
        time.sleep(min(.6,remaining))
    idle()
    for role in roles:
        if not online(role) or not registered(role) or not ready(role):
            raise RuntimeError(LABELS[role]+' 唤醒后连接变化，未运行。')

def devices(suite,*,wake=False):
    if (P/'messages-once').exists() and not confirmed(suite):
        raise RuntimeError('已有其他确认窗口、范围不符或报告已绑定，请先检查当前任务。')
    roles='A' if suite==1 else 'AB'
    # Do not wake one driver if its partner is missing from this Agent.
    needs_wechat={role for role in roles if role=='B' or suite in (2,4,5)}
    for role in roles:
        if not online(role) or not registered(role):
            raise RuntimeError(LABELS[role]+' 未在 Agent 上线，请接好 USB 并解锁，等待设备中心显示在线。')
    for role in roles:
        if not ready(role):
            try:boot(role)
            except Exception:
                raise RuntimeError(LABELS[role]+' 驱动未就绪，请保持解锁并运行「13 启动原生 Sonic 和独立投屏」。') from None
    asleep=[role for role in roles if locked(role)]
    if asleep and wake:
        await_screens(roles,asleep,needs_wechat)
        asleep=[role for role in roles if locked(role)]
    if asleep:
        raise RuntimeError('、'.join(LABELS[r] for r in asleep)+' 已锁屏，请解锁并回到微信「我」。')
    for role in roles:
        if role in needs_wechat and get(role,'/wda/activeAppInfo')['bundleId']!='com.tencent.xin':
            raise RuntimeError('请把 '+LABELS[role]+' 切回微信「我」，保持亮屏。')

def launch(suite,token):
    if not MUTEX.acquire(blocking=False):
        raise RuntimeError('上一轮正在检查设备，请勿重复点击。')
    try:
        response=gateway('/api/controller/testSuites/list?projectId=1&name=&page=1&pageSize=10',token)
        if response.get('code')!=2000:return response
        idle()
        if suite in (1,2,3,4,5):devices(suite,wake=True)
        idle()
        if suite in (2,4,5) and not (P/'messages-once').exists():
            from native_messages import launch_once
            def recheck():
                idle()
                devices(suite)
            return launch_once(lambda:gateway(ROUTE+'?id='+str(suite),token),recheck,number=suite)
        if suite in (2,4,5) and not confirmed(suite):
            raise RuntimeError('单次确认已过期，或范围与当前套件不符。')
        # Submit exactly once. A missing reply is never a reason to submit again.
        return gateway(ROUTE+'?id='+str(suite),token)
    finally:
        MUTEX.release()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        token=self.headers.get('SonicToken','')
        match=re.fullmatch(re.escape(ROUTE)+r'\?id=([1-9][0-9]{0,8})',self.path)
        if not match or not token:
            self.send_error(403)
            return
        try:
            result=launch(int(match[1]),token)
        except RuntimeError as err:
            result=dict(code=4001,message=str(err))
        except Exception:
            result=dict(code=4001,message='未能确认设备或运行状态。请先查看最新报告，不要重复运行。')
        data=json.dumps(result).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',19852),Handler).serve_forever()
