"""Supervised three-report acceptance using the native Sonic 02 suite only.

No scheduled runs. Every launch requires one fresh report and two idle devices.
A failed report, interrupted operator, uncertain reply or changed scope ends the batch.
"""
import json
import sys
import time
import acceptance
import authorize_messages as ticket
from lab import P,db
import message_suite as ms
import platform_api as svc
import run_guard as guard
from paired_check import require_clear
from preview import Phone,demand

def settings():
    opts=ms.check_config(json.loads((P/'demo-media.json').read_text()))
    pair=ticket.scope()
    ms.approved_card(opts,pair[1])
    return pair,opts

def at_me(role):
    p=Phone(role,new=True)
    require_clear(p)
    tabs={v for v,x,y in p.region(['微信','通讯录','发现','我'],(0,.88,1,.12))}
    landmarks={v for v,x,y in p.region(['设置','服务'],(0,.18,.6,.70))}
    return {'通讯录','发现','我'}<=tabs and landmarks=={'设置','服务'}

def restore(d):
    # The native M04 step already navigated back. Only inspect, never tap twice.
    demand((d/'messages-restored').is_file(),'未确认 02 双机收尾，停止下一轮。')
    demand(all(ms.dual('A','B',at_me)),'双机未停在微信「我」页，停止下一轮。')

def one(pair,options,previous):
    guard.idle()
    guard.devices(2,wake=True)
    ticket.single_device(2)
    ms.preflight(options,2)
    demand(settings()==(pair,options),'本轮设备或测试素材已变化。')
    demand(all(ms.dual('A','B',at_me)),'请把两台手机停在微信「我」。')
    svc.connect()
    before=int(db('select coalesce(max(id),0) from results'))
    demand(before==previous,'检测到其他报告，已停止。')
    with ms.permit(options,2) as d:
        demand(settings()==(pair,options),'执行范围变化。')
        result=guard.gateway(guard.ROUTE+'?id=2',svc.token)
        demand(result.get('code')==2000,'Sonic 未确认启动，请核对报告。')
        rid=str(result.get('data'))
        demand(rid.isdecimal() and ticket.current_report(before,2)==(rid,'0','0'),'检查最新报告，未授权发送。')
        ms.check_catalog(2)
        ticket.single_device(2)
        demand(settings()==(pair,options) and ticket.current_report(before,2)==(rid,'0','0'),'报告已变化。')
        ms.once(d/'report',rid)
        print('http://127.0.0.1:19840/Home/1/ResultDetail/'+rid,flush=True)
        previous_ok=0
        while True:
            report=ticket.current_report(before,2)
            demand(report and report[0]==rid and ticket.scope()==pair,'报告或设备已变化。')
            count=sum((d/f'{i}.ok').is_file() for i in range(12))
            if previous_ok!=count:
                print(f'#{rid} 双端已核对 {count}/12',flush=True)
                previous_ok=count
            if report[1]!='0':break
            demand(time.time()<json.loads(ms.ACTIVE.read_text())['until'],'本轮超时。')
            demand(not (d/'stopped').exists(),'用例已停止，请检查首个异常。')
            time.sleep(2)
        demand(report[1:]==('1','12') and count==12 and
               all((d/f'{i}.attempt').is_file() for i in range(12)) and
               acceptance.runs(2)[-1]==(rid,12,True),'未满足本轮 12 条要求，停止。')
        guard.idle()
        restore(d)
        return int(rid)

def batch():
    guard.idle()
    pair,options=settings()
    previous=int(db('select coalesce(max(id),0) from results'))
    print(f'A →「{pair[1]}」，B 只核对来自「{pair[2]}」的消息。')
    print('连续运行 02 三轮，每轮 12 次，最多实发 36 项。含手机镜头画面和周围声音。')
    print('、'.join(ms.LABELS))
    print('素材',options['sticker_label'],options['gif_label'],options['public_location'],options['test_card'])
    if 'card_title' in options:print('名片显示名',options['card_title'])
    print('两台手机停在微信「我」，保持亮屏。请对准测试画面，留在现场监督。不会拨号或转账。')
    print('任何一轮未通过都会停止。按 Ctrl+C 可停止后续动作。已经发出的内容不会撤销。')
    demand(input('双方同意这三轮才输入 RUN 3，再按回车。其他输入取消。\n').strip()=='RUN 3','已取消。')
    ids=[]
    for index in range(3):
        print(f'开始第 {index+1} 轮。',flush=True)
        previous=one(pair,options,previous)
        ids.append(str(previous))
    rows=acceptance.runs(2)
    demand(acceptance.accepted(rows) and [r[0] for r in rows]==ids,'未确认连续三轮。')
    print('02 连续三轮均通过，报告编号','、'.join(ids))

if __name__=='__main__':
    try:batch()
    except (KeyboardInterrupt,RuntimeError,OSError,ValueError,EOFError):
        print('停止后续操作。请先核对最后一条消息和 Sonic 报告，勿重复运行。')
        raise SystemExit(1)
