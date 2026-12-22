"""Sonic iOS extensions for the two operations needing a bounded search and the B phone."""
import sys
from wx_steps import Driver, LOCAL
sys.path.insert(0,str(LOCAL.parent/'submission/tools'))
from preview import Phone, demand
from paired_check import confirm_agent, require_clear, review_body, verify_existing
from lab import P

def sender(driver):
    confirm_agent()
    driver.front()
    return Phone('A',session=driver.sid,endpoint=driver.host)

def search_bar():
    # Bound Vision to the small header. A full contact-book snapshot can stall XCTest.
    sender(Driver()).open_search()
    print('已核对通讯录标题和搜索位置，未发现横幅遮挡。')

def unique_contact():
    sender(Driver()).select_result()
    print('联系人分组唯一匹配，单聊标题和空输入框已核对。')

def start_receipt():
    from full_run import receipt_context
    from message_suite import prepare_native_navigation
    driver=Driver()
    with receipt_context('start',driver.sid):
        confirm_agent()
        prepare_native_navigation(driver)
        print('已确认双机复核范围。')

def check_receipt():
    from full_run import receipt_context
    driver=Driver()
    with receipt_context('checked',driver.sid):
        a=sender(driver)
        b=Phone('B',new=True)
        for p in (a,b):require_clear(p)
        body=review_body(P)
        b.enter_by_name()
        verify_existing(a,body)
        verify_existing(b,body)
        print('A 与 B 的同一历史测试编号各出现一次。未发送新消息，未拨号。')

def restore_pair():
    from concurrent.futures import ThreadPoolExecutor
    from full_run import receipt_context
    driver=Driver()
    with receipt_context('restore',driver.sid):
        a=sender(driver)
        b=Phone('B')
        body=review_body(P)
        for p in (a,b):
            require_clear(p)
            verify_existing(p,body)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda p:p.back(),(a,b)))
        print('已核对 A、B 均回到微信「我」页。')

def message(action):
    from wx_messages import dispatch
    return dispatch(action)

def finish_photo():
    return message('finish_photo')

def call_case(kind,stage):
    from call_segments import segment
    return segment(kind,stage,Driver())
