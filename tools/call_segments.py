"""L01 and L02 each have a native case, an independent attempt and a report result."""
import fcntl
import json
import calls
import message_suite as ms
import paired_live
import roundtrip
from call_result import read_receipt, matching_receipts
from full_run import folder_for,leave_chats
from paired_check import require_clear,verify_existing,review_body
from preview import Phone,demand

CODES={'voice':'L01','video':'L02'}
ORDER=('gate','dial','check')

def claim(d,action,sid):
    demand(action in ORDER and not (d/'stopped').exists(),'Closed or unexpected action')
    for i,stage in enumerate(ORDER):
        stamp=d/('ok-'+stage)
        demand((stamp.is_file() and stamp.read_text()==sid) if i<ORDER.index(action) else not stamp.exists(),
               'Incomplete earlier step, wrong session or duplicate action')
    ms.once(d/('claim-'+action),sid)

def segment(kind,stage,driver):
    code=CODES[kind]
    d=folder_for(code)
    number=json.loads(ms.ACTIVE.read_text())['number']
    ms.check_catalog(number)
    segment_folder=d/code
    segment_folder.mkdir(mode=0o700,exist_ok=True)
    with (d/'action.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            claim(segment_folder,stage,driver.sid)
            roundtrip.P=calls.P=d
            a=Phone('A',session=driver.sid,endpoint=driver.host)
            b=Phone('B',new=stage=='gate')
            def guard(*_):
                demand(folder_for(code)==d,'报告或联系人已变化。')
                require_clear(a)
                require_clear(b)
            guard()
            if stage=='gate':
                if kind=='video':
                    demand((d/'round-voice-done').exists() and (d/'L01/ok-check').is_file(),
                           '语音还未通过，停止。')
                def check(p):
                    verify_existing(p,review_body(d))
                    demand(read_receipt(p,kind)[0]=='missing','本轮已有该类型通话，禁止重拨。')
                ms.dual(a,b,check)
                print(code,'本轮文字和图片已收到，无重复通话。')
            elif stage=='dial':
                calls.run(kind,menu_open=True,phones=(a,b),
                          event=lambda *args:paired_live.display(kind,*args),before_dial=guard)
            else:
                demand((d/('round-'+kind+'-done')).is_file() and (d/('round-'+kind+'-answer')).is_file(),
                       '缺少自动接听或主动挂断结果。')
                receipts=ms.dual(a,b,lambda p:read_receipt(p,kind))
                demand(matching_receipts(*receipts),'通话时长或双方状态不一致。')
                print(code,'B 自动接听，A 主动挂断。两端记录',receipts[0][1],receipts[1][1],'秒。')
                if kind=='video':
                    leave_chats(driver)
                    ms.once(d/'calls-restored')
            ms.once(segment_folder/('ok-'+stage),driver.sid)
        except Exception:
            (d/'stopped').touch()
            raise
