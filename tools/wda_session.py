"""One bound USB device per role. No automatic choice by enumeration order."""
from pathlib import Path
import json, os, sys, time, subprocess as sp, socket, urllib.request, signal, re
from lab import B, R, P, db
from wired import wired,environment

def norm(s):
    v=s.lower().strip().replace('-','')
    if not re.fullmatch('[a-f0-9]{24}|[a-f0-9]{40}',v):
        raise RuntimeError('Invalid device binding')
    return v

def bound(role):
    if role not in ('A','B'):raise ValueError('Role')
    a=norm((P/'phone').read_text())
    if role=='A':return a
    b=norm((P/'phone-b').read_text())
    if a==b:raise RuntimeError('A and B must be distinct')
    return b

def device(role='A'):
    expected=bound(role)
    ids=sp.check_output([R/'ios/bin/idevice_id','-l'],text=True).splitlines()
    matches=[u for u in ids if norm(u)==expected]
    if not matches:return wired(expected)[0]
    if len(matches)!=1:raise RuntimeError('Connect the bound iPhone '+role)
    return matches[0]

def mine(pid,name):
    cmd=sp.run(['ps','-ww','-p',str(pid),'-o','command='],capture_output=True,text=True).stdout
    return str(B) in cmd and name in cmd

def paths(role):
    if role not in ('A','B'):raise ValueError('Role')
    suf='' if role=='A' else '-b'
    return (19847 if role=='A' else 19848,R/'pids'/('test-wda'+suf),
            R/'pids'/('companion-proxy'+suf),R/'logs'/('wda'+suf+'.log'),R/('derived'+suf))

def pid(f,match):
    if f.exists():
        p=int(f.read_text())
        if mine(p,match):return p

def runner(role='A'):
    p=pid(paths(role)[1],'test-without-building')
    return p if p and mine(p,'xcodebuild') else None

def stop(role='A'):
    _,task,proxy,_,_=paths(role)
    for f,match in [(task,'test-without-building'),(proxy,'iproxy'),(proxy,'wired.py')]:
        p=pid(f,match)
        if p:
            os.kill(p,signal.SIGTERM)
            for _ in range(25):
                if not mine(p,match):break
                time.sleep(.12)

def ready(role='A'):
    port,_,proxy,_,_=paths(role)
    try:
        p=runner(role)
        q=pid(proxy,'iproxy') or pid(proxy,'wired.py')
        u=device(role)
        if not (p and q and mine(p,'id='+u)):return False
        if mine(q,'wired.py'):
            if not mine(q,' '+role+' '+u+' '+wired(bound(role))[1]):return False
        elif not mine(q,'-u '+u+' '):return False
        url='http://127.0.0.1:%s/status'%port
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url,timeout=3) as res:
            return json.load(res)['value'].get('ready') is True
    except Exception:return False

def boot(role='A', *, prepared=None):
    if ready(role):return
    udid=device(role)
    if db("select count(*) from results where status=0")!='0' or db("select count(*) from devices where status in ('DEBUGGING','TESTING','OCCUPY')")!='0':
        raise RuntimeError('Finish the running session first')
    stop(role)
    port,taskpid,proxypid,log,derived=paths(role)
    if not (derived/'Build/Products').is_dir():raise RuntimeError('Build and sign WebDriverAgentRunner for '+role+' first')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('127.0.0.1',port))
    env=environment()
    print(role,'正在启动真机驱动，请保持解锁。如果 iPhone 提示启用 UI 自动化，请本人确认。',flush=True)
    ids=sp.check_output([R/'ios/bin/idevice_id','-l'],text=True).splitlines()
    bundles=list((derived/'Build/Products').glob('WebDriverAgentRunner_iphoneos*-arm64.xctestrun'))
    if prepared is None:
        prepared=False
        if (P/('prefer-prepared-'+role)).exists() and len(bundles)==1:
            try:prepared=wired(bound(role))[0]==udid
            except (OSError,RuntimeError,sp.SubprocessError):pass
    proxycmd=[R/'ios/bin/iproxy','-u',udid,'-s','127.0.0.1',str(port)+':8100']
    if prepared or udid not in ids:
        proxycmd=[sys.executable,B/'submission/tools/wired.py',role,udid,wired(bound(role))[1]]
    launch=['/usr/bin/xcodebuild','-derivedDataPath',derived,'-project',B/'src/sonic-ios-wda/WebDriverAgent.xcodeproj','-scheme','WebDriverAgentRunner']
    if prepared:
        # A stale usbmux route or a stalled scheme lookup can survive a cable change.
        # Use the same signed runner and the wired tunnel verified by CoreDevice.
        if len(bundles)!=1:raise RuntimeError('Check prepared test bundle')
        launch=['/usr/bin/xcodebuild','-xctestrun',bundles[0]]
    with log.with_suffix('.proxy.log').open('wb') as out:
        p=sp.Popen(proxycmd,stdin=sp.DEVNULL,stdout=out,stderr=out,start_new_session=True)
        proxypid.write_text(str(p.pid))
    with log.open('wb') as out:
        task=sp.Popen(launch+['-destination','id='+udid,'test-without-building'],stdin=sp.DEVNULL,stdout=out,stderr=out,env=env,start_new_session=True)
        taskpid.write_text(str(task.pid))
    for _ in range(90):
        if task.poll() is not None or p.poll() is not None:break
        if ready(role):
            if prepared:(P/('prefer-prepared-'+role)).touch()
            return
        time.sleep(1)
    stop(role)
    detail=log.read_text(errors='replace')[-16000:]
    if 'enabling automation mode' in detail:
        raise RuntimeError(role+' 启用 UI 自动化超时。请检查「设置 → 开发者 → 启用 UI 自动化」，解锁后重新打开同屏。')
    raise RuntimeError(role+' 驱动未就绪，请检查设备信任、签名和 '+log.name)

def bridge(args):
    targets=[x[3:] for x in args if x.startswith('id=')]
    if len(targets)!=1:raise RuntimeError('Expected a unique USB destination')
    role='A' if norm(targets[0])==bound('A') else 'B'
    if device(role)!=targets[0]:raise RuntimeError('Wrong device for this driver')
    p=runner(role)
    if not p or not ready(role):raise RuntimeError('No healthy lab runner')
    with paths(role)[3].open(errors='ignore') as source:
        for line in source:
            if 'ServerURLHere->' in line:
                print(line.strip(),flush=True)
                break
        else:raise RuntimeError('Runner did not announce its URL')
    while os.getppid()!=1 and runner(role)==p:time.sleep(2)

if __name__=='__main__':
    if sys.argv[1]=='bridge':bridge(sys.argv[2:])
    else:
        role=sys.argv[2] if len(sys.argv)>2 else 'A'
        if sys.argv[1]=='boot':boot(role,prepared=True if '--prepared' in sys.argv[3:] else None)
        elif sys.argv[1]=='stop':stop(role)
        elif sys.argv[1]=='status':print('Lab WDA', role,'ready',ready(role))
