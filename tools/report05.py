"""Summarize one local 05 report without touching a device or changing a verdict."""
from acceptance import FULL_ORDER, NAMES, db, full_failures, paired_history


def first_problem(report, code):
    if not report.isdecimal() or code not in FULL_ORDER:
        raise ValueError('Unknown report or case')
    # Keep personal data, XML, screenshots and the rest of the traceback out
    # of the terminal. A successful click and a delivery are different events.
    row = db(f"""select min(if(d.status=4,time(d.time),null)),
          max(d.status=4 and d.des like '判断控件 面板·位置%'),
          max(d.status=2 and d.des like '点击面板·位置%'),
          max(d.des='Script stderr' and d.log like '%DriverUnavailable%'),
          max(d.des='Script stderr' and d.log like '%/wda/locked%'),
          max(d.status=4 and d.des like '判断控件%'),
          max(d.des='Script stderr' and d.log like '%unlock first%'),
          max(d.des='Script stdout' and d.log like '%M09 地图已就绪%'),
          max(d.des='Script stderr' and d.log like '%No unobscured search bar%'),
          max(d.des in ('Script stdout','Script stderr') and d.log like '%timing-outside-target%')
       from result_detail d join test_cases c on c.id=d.case_id
       join results r on r.id=d.result_id and r.suite_id=5 and r.project_id=1
       where d.result_id={report} and left(c.name,3)='{code}'""")
    at, panel, opened, lost, lock_read, locator, locked, field, search, timing = row.split()
    if search=='1':
        reason = '未确认通讯录页标题与搜索框。查看 B 是否仍在微信列表或被通知遮挡。先单独预演按姓名搜索。'
    elif timing=='1':
        reason = '通话时长超出当时的验收范围。核对 B 接听、A 主动挂断及两端时长，不要直接重拨。'
    elif code == 'M09' and panel == '1':
        reason = '位置入口断言未通过。先看截图中附件面板在第几页，再核对控件树。'
    elif lost == '1':
        reason = ('读取锁屏状态失败。无法据此判断设备已经锁屏。' if lock_read == '1'
                  else '驱动请求没有正常完成。先查最后成功的动作及手机状态。')
    elif locked == '1':
        reason = '设备报告已锁屏。请本人解锁并核对当前页面。'
    elif locator == '1':
        reason = '控件检查失败。对照截图、当前页面、控件类型、名称及期望值。'
    else:
        reason = '展开首个出错用例。对照最后成功的步骤、首条红色记录和异常截图。'
    if code == 'M09' and opened == '1':
        reason = '已经点击「位置」。' + ('已识别搜索框。' if field == '1' else '') + reason
    return at, reason


def latest():
    row = db("""select id,status,receive_msg_count,send_msg_count from results
                where project_id=1 and suite_id=5 order by id desc limit 1""")
    if not row:
        print('暂无 05 报告。')
        return
    rid, status, count, total = row.split()
    if not rid.isdecimal():
        raise ValueError('Unknown report')
    print(f'05 双机全流程   报告 #{rid}')
    print(f'http://127.0.0.1:19840/Home/1/ResultDetail/{rid}')
    if status == '0':
        current = db(f"""select left(c.name,3) from result_detail d join test_cases c
                         on c.id=d.case_id where d.result_id={rid} order by d.id desc limit 1""")
        print(f'正在运行，收到 {count}/{total} 条结束记录。最后记录来自 {current or "准备阶段"}。')
        print('等待本轮结束，不要重复点击运行。')
        return
    history, _ = paired_history()
    codes = history[5].get(rid, (status, set()))[1]
    failed, blocked = full_failures(rid)
    print('通过' if status == '1' and codes == set(FULL_ORDER) and not failed else '未通过或证据不全')
    print(f'有完整通过证据 {len(codes)}/{len(FULL_ORDER)}', *(x for x in FULL_ORDER if x in codes))
    if failed:
        first, seconds = failed[0]
        at, reason = first_problem(rid, first)
        print(f'先查 {first} {NAMES[first]}，首条错误在 {at}，用例耗时 {seconds} 秒。')
        print(reason)
        if len(failed) > 1:
            print('其他需要逐条排查的失败', *(x for x, _ in failed[1:]))
    if blocked:
        print('被前置检查拦截', *blocked)
        print('这些用例没有进入实际操作。请先看前面的错误，保留原判。')
    unknown = set(FULL_ORDER) - codes - set(blocked) - {x for x, _ in failed}
    if unknown:
        print('未执行或缺少完整证据', *(x for x in FULL_ORDER if x in unknown))
    if status != '1' or codes != set(FULL_ORDER):
        print('重跑会从头发消息。先核对双端记录，发送或通话结果不明时不要补点。')


if __name__ == '__main__':
    latest()
