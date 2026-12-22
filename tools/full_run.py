"""Sonic 05. Share the operator lock and gate each handoff on this report's real results."""
from contextlib import contextmanager
import fcntl
import json
import time

from lab import P, db
import message_suite as ms
from preview import Phone, demand
from paired_check import confirm_agent, require_clear, current_body
from suite_plan import ORDER
import roundtrip

def completed(rid,number=5):
    demand(rid.isdecimal(),'Invalid test report')
    rows=db(f"""select substring_index(c.name,' ',1), d.status from result_detail d
            join test_cases c on c.id=d.case_id where d.result_id={rid}
            and (d.status=4 or (d.des='' and d.log='')) order by d.id""").splitlines()
    result=[]
    for row in rows:
        code,status=row.split('\t')
        demand(status=='1',code+' 未通过，后续实发、拨号、复核全部停止。')
        result.append(code)
    demand(tuple(result)==ORDER[number][:len(result)],f'{number:02} 用例执行顺序与套件不符。')
    return result

def before(folder,code,number=5):
    """Wait for the immediately preceding case in this exact report.

    The server can persist its terminal row a little later than the Agent.
    We poll that read only. M01 is first in all three sending suites.
    """
    try:
        rid=(folder/'report').read_text()
        expected=ORDER[number].index(code)
        for _ in range(16):
            n=len(completed(rid,number))
            if n==expected:return
            if n>expected:break
            time.sleep(.25)
        raise RuntimeError(code+' 前置用例未通过或步骤已执行。')
    except Exception:
        (folder/'stopped').touch()
        raise

def folder_for(code):
    if code=='P01':
        confirm_agent(review=True)
    else:
        confirm_agent()
    folder,_=ms.authorize()
    number=json.loads(ms.ACTIVE.read_text())['number']
    demand(number==5 or (number==4 and code in ('L01','L02')),'套件不允许本步骤。')
    before(folder,code,number)
    count=sum(k in ms.MESSAGES for k in ORDER[number])
    demand(all((folder/f'{i}.ok').is_file() and (folder/f'{i}.attempt').is_file()
               for i in range(count)),'前序消息未确认送达。')
    if number==5:
        demand((folder/'forward-confirmed').is_file(),'缺少本轮转发回执。')
    return folder

def leave_chats(driver):
    a=Phone('A',session=driver.sid,endpoint=driver.host)
    b=Phone('B',new=True)
    for p in (a,b):
        require_clear(p)
        p.chat()
        demand(not roundtrip.value(p),'已有草稿，不离开会话。')
    ms.dual(a,b,lambda p:p.back())

@contextmanager
def receipt_context(stage,sid):
    if not ms.ACTIVE.exists():
        # A standalone 03 always takes the ordinary read-only lock. A lost
        # operator process must not turn a failed 05 into a standalone 03.
        demand(db('select count(*) from results where suite_id=5 and status=0')=='0','05 已失去本机确认。')
        with (P/'duo.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            yield
        return
    d=folder_for('P01')
    demand((d/'calls-restored').is_file() and current_body(P)==current_body(d),
           '未找到本轮通话对应的文字。')
    if stage=='start':ms.once(d/'review-session',sid)
    demand((d/'review-session').read_text()==sid,'复核会话已改变。')
    if stage=='restore':demand((d/'checked').is_file(),'缺少双端文字核对结果。')
    try:
        yield
        if stage in ('checked','restore'):ms.once(d/stage)
    except Exception:
        (d/'stopped').touch()
        raise
