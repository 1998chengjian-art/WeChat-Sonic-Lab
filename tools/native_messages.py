"""Mac confirmation for the native 02 and 05 buttons. No HTTP client and no device actions."""
from contextlib import ExitStack
from threading import Thread
import json
import subprocess
import time
from authorize_messages import FIELDS, scope, current_report, single_device
import message_suite as suite
from preview import demand

PROMPT="""
on run argv
    set msg to item 1 of argv
    if item 2 of argv is "field" then
        set r to display dialog msg with title "Sonic · 测试素材" default answer "" buttons {"取消", "下一项"} default button 2 cancel button 1 giving up after 90
        if gave up of r then return ""
        return text returned of r
    end if
    set r to display dialog msg with title "Sonic · 双机实发" buttons {"取消", "双方同意，仅本轮"} default button 1 cancel button 1 giving up after 60
    if gave up of r then return ""
    if button returned of r is "双方同意，仅本轮" then return "approved"
    return ""
end run
"""

def ask(msg,kind):
    result=subprocess.run(['/usr/bin/osascript','-e',PROMPT,msg,kind],
                          capture_output=True,text=True,timeout=98)
    demand(result.returncode==0 and result.stdout.strip(),'本轮已取消或超时，未启动套件。')
    return result.stdout.strip()

def review(number=2):
    pair,recipient,caller=scope()
    if number==4:
        suite.preflight({},4)
        single_device(4)
        answer=ask(f'04 · A 只发给「{recipient}」，B 核对来自「{caller}」的内容。\n'
                   '本轮将真实发送一条带编号的混合文字和一张测试色卡，随后语音和视频各拨一次。'
                   'B 自动接听，A 接通满 15 秒主动挂断。不付款、不重拨。'
                   '请将两机停在微信「我」页并移开悬浮球，镜头对准测试画面。','approve')
        demand(answer=='approved' and pair==scope()[0],'本轮已取消。')
        return pair,{}
    local=suite.P/'demo-media.json'
    if local.is_file():
        try:
            options=suite.check_config(json.loads(local.read_text()))
        except (ValueError,OSError) as exc:
            raise RuntimeError('本机演示素材清单无效，请先核对。') from exc
        suite.approved_card(options,recipient)
    else:
        options={}
        for i,(key,label) in enumerate(FIELDS,1):
            options[key]=ask(f'{i}/4　{label}\n请输入微信中显示的准确名称。只读演示请取消并改用 03。','field')
    suite.preflight(options,number)
    single_device(number)
    tail='不拨号、不付款、不重发。'
    if number==5:
        tail=('\n\n05 发完 12 类消息后，依次拨打语音、视频各一次，B 自动接听，A 接通满 15 秒后挂断。'
              '最后核对两台手机上的本轮消息和工具栏，回到「我」。一共 15 条，无付款，不重发、不重拨。'
              '请移开悬浮球，镜头对准测试画面。')
    demo='\n'.join(label+'　'+options[key] for key,label in FIELDS)
    if 'card_title' in options:
        demo+='\n名片显示名　'+options['card_title']
    answer=ask(f'套件 {number:02}　A 只发给「{recipient}」，B 核对来自「{caller}」的内容。\n'
               '以下 12 项将真实发送，每项最多一次。\n'+'、'.join(suite.LABELS)+'\n\n'+demo+
               '\n\n使用测试色卡、3 秒视频及 wx-lab.txt。会拍照并录制周围声音，请先对准测试素材。'
               '可能允许相机、麦克风和一次性定位。只发约定地标和名片。'+tail,'approve')
    demand(answer=='approved' and pair==scope()[0],'授权取消或联系人变化，未运行。')
    return pair,options

def monitor(resources,folder,pair,before,rid,number=2):
    with resources:
        try:
            end=time.monotonic()+suite.WINDOW
            while time.monotonic()<end:
                report=current_report(before,number)
                if (not report or report[0]!=rid or scope()[0]!=pair or
                        (folder/'stopped').exists() or (folder/'report').read_text()!=rid):
                    break
                if report[1]!='0':
                    return
                time.sleep(1)
        except Exception:
            pass
        (folder/'stopped').touch()

def launch_once(submit,check,number=2):
    pair,opts=review(number)
    check()
    # Run the same two-phone start check as the recorder and the three-pass
    # launcher. Refuse stale chats, obstructed screens and wrong tabs before
    # creating a report, starting a call or composing a message.
    from three_messages import at_me
    located=suite.dual('A','B',at_me)
    missing='、'.join(role for role,ok in zip('AB',located) if not ok)
    demand(not missing,missing+' 未确认微信「我」页，请移开遮挡并回到该页。未启动。')
    check()
    before=int(suite.db('select coalesce(max(id),0) from results'))
    with ExitStack() as stack:
        folder=stack.enter_context(suite.permit(opts,number))
        demand(pair==scope()[0],'联系人变化，未启动套件。')
        result=submit()
        if result.get('code')!=2000:return result
        rid=str(result.get('data'))
        demand(rid.isdecimal() and current_report(before,number)==(rid,'0','0'),
               '新报告不唯一或已运行，未授权发送。请核对测试报告。')
        suite.check_catalog(number)
        single_device(number)
        demand(pair==scope()[0] and current_report(before,number)==(rid,'0','0'),'请检查本轮报告和双方账号。')
        suite.once(folder/'report',rid)
        resources=stack.pop_all()
        try:
            Thread(target=monitor,args=(resources,folder,pair,before,rid,number),daemon=True).start()
        except BaseException:
            resources.close()
            raise
        return result
