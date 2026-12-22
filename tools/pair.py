"""Check both known iPhones and prepare independent XCTest targets. No WeChat input."""
from lab import R, B, P, db
from wired import wired,environment
from wda_session import device, bound, ready, paths, boot
from pathlib import Path
import urllib.request, subprocess as sp, json, os, sys, time, plistlib, datetime

def certificate(role):
    profile=paths(role)[4]/'Build/Products/Debug-iphoneos/WebDriverAgentRunner-Runner.app/embedded.mobileprovision'
    if not profile.is_file():
        print(role,'没有本地签名描述文件')
        return False
    data=plistlib.loads(sp.check_output(['/usr/bin/security','cms','-D','-i',profile],stderr=sp.DEVNULL))
    expiry=data['ExpirationDate'].replace(tzinfo=datetime.timezone.utc)
    remaining=expiry-datetime.datetime.now(datetime.timezone.utc)
    local=expiry.astimezone().strftime('%Y-%m-%d %H:%M %Z')
    if bound(role) not in [u.lower().replace('-','') for u in data.get('ProvisionedDevices',[])]:
        print(role,'本机不在当前描述文件中')
        return False
    print(role,'驱动签名到期时间',local)
    if remaining.total_seconds()<48*3600:print(role,'请在演示前更新签名')
    return remaining.total_seconds()>0

def online(role):
    return db("select status from devices where agent_id=1 and platform=2 and lower(replace(ud_id,'-',''))='"+bound(role)+"'")=='ONLINE'

def inspect(role):
    u=device(role)
    val=sp.run([R/'ios/bin/idevicepair','-u',u,'validate'],capture_output=True,timeout=8)
    if val.returncode and wired(bound(role))[0]!=u:raise RuntimeError('请解锁 '+role+' 并在手机上信任 Mac')
    return u

def get(role,path):
    api='http://127.0.0.1:'+str(paths(role)[0])
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(api+path,timeout=5) as res:
        return json.load(res)['value']

def check(role):
    try:
        inspect(role)
        print(role,'USB 已配对','Sonic 在线' if online(role) else 'Sonic 未就绪',flush=True)
        if not ready(role):print(role,'驱动待启动');return False
        if get(role,'/wda/locked'):print(role,'请解锁');return False
        wechat=get(role,'/wda/activeAppInfo')['bundleId']=='com.tencent.xin'
        print(role,'驱动正常，已解锁','微信在前台' if wechat else '请打开微信')
        return wechat and (role=="B" or online(role))
    except Exception:
        print(role,'请检查 USB 线、解锁、信任及驱动')
        return False

def build(role):
    dest=inspect(role)
    if db("select count(*) from results where status=0")!='0' or (role=='A' and not online(role)):
        raise RuntimeError('在设备中心确认手机空闲且在线')
    if ready(role):return
    derived=paths(role)[4]
    env=environment()
    path=R/'logs'/('build-'+role+'.log')
    print(role,'为已绑定真机编译独立驱动，签名信息仅保存在本机',flush=True)
    with path.open('wb') as out:
        r=sp.run(['/Applications/Xcode.app/Contents/Developer/usr/bin/xcodebuild','-derivedDataPath',derived,'-allowProvisioningUpdates',
            '-allowProvisioningDeviceRegistration','-project',B/'src/sonic-ios-wda/WebDriverAgent.xcodeproj',
            '-scheme','WebDriverAgentRunner','-destination','id='+dest,'build-for-testing',
            'COMPILER_INDEX_STORE_ENABLE=NO','RUN_CLANG_STATIC_ANALYZER=NO','CPATH=','LIBRARY_PATH='],
            stdout=out,stderr=out,env=env,timeout=220)
    if r.returncode:raise RuntimeError('驱动签名或编译失败，请检查 '+str(path))
    print(role,'驱动编译完成',flush=True)

def setup():
    require_both=[inspect(role) for role in 'AB']
    if len(set(require_both))!=2:raise RuntimeError('两台手机需要分别绑定')
    if not online('A'):raise RuntimeError('请等 A 机在 Sonic 中上线')
    for role in 'AB':
        if not (paths(role)[4]/"Build/Products/Debug-iphoneos/WebDriverAgentRunner-Runner.app").is_dir():
            build(role)
        if not certificate(role):
            raise RuntimeError(role+" 签名缺失、失效或设备不匹配，请重新签名")
        boot(role)
if __name__=='__main__':
    if 'setup' in sys.argv:setup()
    if not all([check('A'),check('B')]):sys.exit(2)
