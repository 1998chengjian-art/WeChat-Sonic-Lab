"""Read the latest independent runs in project 1. Never launch or modify a suite."""
from collections import Counter
from lab import db
from message_suite import TYPES,MESSAGE_ORDER,LABELS
from suite_plan import ORDER,FULL_ORDER

PAIRED={**ORDER,3:('P01',)}
NAMES={**dict(zip(MESSAGE_ORDER,LABELS)),'L01':'语音电话','L02':'视频电话',
       'P01':'双机核对'}
MARKERS={f'{code} {kind} PASS fresh outgoing + incoming':code
         for code,kind in zip(MESSAGE_ORDER,TYPES)}
MARKERS['M04 02 双机已回到微信「我」页']='restored'

def _markers(raw):
    """Sonic may split one stdout line across consecutive rows (report 42)."""
    hits=Counter()
    key=None
    stream=bytearray()
    def finish():
        for line in stream.decode('utf-8',errors='replace').splitlines():
            if line in MARKERS:
                hits[(*key,MARKERS[line])]+=1
        stream.clear()
    for row in raw.splitlines():
        report,case,chunk=row.split('\t')
        if key!=(report,case) or chunk=='-':
            finish()
        key=(report,case)
        if chunk!='-':
            if not chunk.startswith('x'):raise ValueError('Invalid stdout chunk')
            stream.extend(bytes.fromhex(chunk[1:]))
    finish()
    return hits

def message_markers(ids):
    ids=set(ids)
    if not ids:return Counter()
    if not all(r.isdecimal() for r in ids):raise ValueError('Invalid report ID')
    # Non-stdout events separate scripts. Hex keeps tabs and newlines intact
    # across the mysql client's line-oriented output. No chat labels are logged.
    return _markers(db(f"""select d.result_id,d.case_id,
             if(d.des='Script stdout' and d.status=1,concat('x',hex(d.log)),'-')
             from result_detail d join test_cases c on c.id=d.case_id
             where c.project_id=1 and left(c.name,1)='M'
             and d.result_id in ({','.join(sorted(ids))}) order by d.result_id,d.id"""))

def paired_history():
    """Keep receipts per report. Never combine different suites into a pass."""
    raw=db("""select r.id,r.suite_id,r.status,r.send_msg_count,
                    coalesce(c.id,0),coalesce(left(c.name,3),'-'),
                    sum(if(d.status=1 and d.des='' and d.log='',1,0)),
                    sum(if(d.status=4,1,0)),
                    sum(if(d.des='Script stdout' and case
                       when left(c.name,3) in ('L01','L02')
                            then d.log like concat(left(c.name,3),' B 自动接听，A 主动挂断。两端记录%')
                       when left(c.name,3)='P01' then d.log like '已核对 A、B 均回到微信%'
                       else 0 end,1,0))
              from results r left join result_detail d on d.result_id=r.id
              left join test_cases c on d.case_id=c.id and c.project_id=1
              where r.project_id=1 and r.suite_id in (2,3,4,5)
              group by r.id,r.suite_id,r.status,r.send_msg_count,c.id,c.name
              order by r.id,min(d.id)""")
    history={n:{} for n in PAIRED}
    last={}
    markers=message_markers(row.split()[0] for row in raw.splitlines())
    for row in raw.splitlines():
        rid,number,status,size,case,code,done,errors,receipt=row.split()
        if code in MESSAGE_ORDER:receipt=str(markers[rid,case,code])
        n=int(number)
        if int(size)!=len(PAIRED[n]) or status=='0':continue
        outcome=history[n].setdefault(rid,(status,set()))
        if code in PAIRED[n] and done==receipt=='1' and errors=='0':
            if code in outcome[1]:raise RuntimeError('同一报告中的用例编号重复。')
            outcome[1].add(code)
            last[code]=rid
    return history,last

def full_failures(report):
    """Only explicit guard failures count as blocked. Keep the original report intact."""
    if not report.isdecimal():raise ValueError('Invalid report ID')
    rows=db(f"""select left(c.name,3),timestampdiff(second,min(d.time),max(d.time)),
               max(d.des='Script stderr' and (d.log like '%RuntimeError: Closed attempt%'
                    or d.log like '%FileExistsError%/%.gate%'
                    or d.log like '%RuntimeError: 02 请先运行 15%'
                    or d.log like '%RuntimeError: 02 or 05 needs a fresh local confirmation%'
                    or d.log like '%RuntimeError: 05 已失去本机确认%'
                    or d.log like '%未通过，后续实发、拨号、%全部停止%')),
               sum(d.des='Script stdout' or (d.status=2 and d.des not in
                    ('连接 WebDriverAgent 成功','退出连接设备')))
             from result_detail d join test_cases c on c.id=d.case_id
             join results r on r.id=d.result_id and r.suite_id=5 and r.project_id=1
             where d.result_id={report} group by c.id having sum(d.status=4)>0 order by min(d.id)""")
    failed,blocked=[],[]
    for row in rows.splitlines():
        code,sec,guard,progress=row.split()
        if failed and guard=='1' and progress=='0':
            blocked.append(code)
        else:
            failed.append((code,int(sec)))
    return failed,blocked

def show_paired():
    history,last=paired_history()
    print(f'\n双机演示 · 共 {len(FULL_ORDER)} 条，真机有通过证据 {len(last)} 条，'
          f'待验证 {len(FULL_ORDER)-len(last)} 条。')
    print('编号   用例        最近一次通过的报告（仅代表该单项）')
    for code in FULL_ORDER:
        print(code,' ',NAMES[code],'  #'+last[code] if code in last else '  待验证')
    installed=db('select id from test_suites where project_id=1 order by id').splitlines()
    for number in (2,3,4,5):
        if str(number) not in installed:continue
        if number==2:
            rows=runs(2)
            print('\n套件 02  '+('连续三轮通过' if accepted(rows) else '尚未连续三轮通过'))
            for rid,count,passed in rows:
                print(f'  #{rid}  {count}/12  '+('通过并已回到我页' if passed else '未通过或证据不全'))
            if not rows:print('  暂无独立运行记录')
            continue
        recent=list(history[number].items())[-3:]
        ok=[status=='1' and codes==set(PAIRED[number]) for _,(status,codes) in recent]
        label=('连续三轮通过' if len(ok)==3 and all(ok) else '尚未连续三轮通过')
        print(f'\n套件 {number:02}  '+label)
        for (rid,(_,codes)),passed in zip(recent,ok):
            print(f'  #{rid}  {len(codes)}/{len(PAIRED[number])}  '+('通过' if passed else '未通过或证据不全'))
        if not recent:print('  当前编排尚无已结束的整套报告')
        if number==5 and recent:
            rid=recent[-1][0]
            failed,blocked=full_failures(rid)
            if failed:
                code,seconds=failed[0]
                print(f'  #{rid} 首个失败 {code} {NAMES.get(code,"")}，该项耗时 {seconds} 秒')
            if blocked:
                print(f'  其后 {len(blocked)} 项被前置检查拦截，未计为通过。', ' '.join(blocked))
            print(f'  http://127.0.0.1:19840/Home/1/ResultDetail/{rid}')

def delivery_matrix():
    """Case completion and two-device evidence are separate checks."""
    data=db("""select r.id,r.status,c.id,
               sum(if(d.status=1 and d.des='' and d.log='',1,0)),
               sum(if(d.status=4,1,0)),count(d.id),left(c.name,3),
               max(case when d.des='Script stderr' and (d.log like '%RuntimeError: Closed attempt%'
                            or d.log like '%RuntimeError: 02 请先运行 15 确认下一轮消息套件%') then 2
                        when d.des='Script stderr' and d.log like '%RuntimeError: Wait for both iOS registrations%' then 1
                        else 0 end)
               from (select id,status from results where suite_id=2 and project_id=1
                     order by id desc limit 3) r
               join test_suites_test_cases sc on sc.test_suites_id=2
               join test_cases c on c.id=sc.test_cases_id
               left join result_detail d on r.id=d.result_id and d.case_id=c.id
               group by r.id,r.status,c.id,sc.sort order by r.id,sc.sort""")
    seen={}
    markers=message_markers(row.split()[0] for row in data.splitlines())
    for row in data.splitlines():
        rid,status,case,done,errors,logs,code,blocked=row.split()
        proof=str(markers[rid,case,code])
        if code not in MESSAGE_ORDER or not rid.isdecimal():raise RuntimeError('Check message suite')
        seen.setdefault(rid,{})[code]=('已拦截' if blocked=='2' and proof=='0' else
            '设备未就绪' if blocked=='1' and proof=='0' else '失败' if int(errors)>0 else
            '通过' if done==proof=='1' else '运行中' if status=='0' and int(logs) else
            '待执行' if status=='0' else '缺证据' if int(logs) else '未执行')
    return seen

def show_matrix():
    data=delivery_matrix()
    if not data:return
    print('\n02 明细　每条都需有双机回执和用例结束标记')
    print('用例\t'+'\t'.join('#'+key for key in data)+'\t消息类型')
    for code,label in zip(MESSAGE_ORDER,LABELS):
        print(code+'\t'+'\t'.join(run.get(code,'未执行') for run in data.values())+'\t'+label)
    print('最新报告  http://127.0.0.1:19840/Home/1/ResultDetail/'+list(data)[-1])
    print('已拦截表示前一步中止后该项未发送。设备未就绪表示未通过双机注册检查。两者均不计入通过。')

def runs(suite):
    if suite not in (1,2):raise ValueError('Only the required suites')
    cases = db(f'select test_cases_id from test_suites_test_cases where test_suites_id={suite} order by sort').splitlines()
    if not cases and db(f'select count(*) from test_suites where id={suite} and project_id=1')=='0':
        return []
    if len(cases)!=(9 if suite==1 else 12) or len(set(cases))!=len(cases):
        raise RuntimeError('Check case definitions')
    sql=f"select id,status from results where suite_id={suite} and project_id=1 order by id desc limit 3"
    reports=[]
    rows=db(sql).splitlines()
    if suite==2:markers=message_markers(row.split()[0] for row in rows)
    for row in reversed(rows):
        rid,status=row.split()
        if not rid.isdecimal():raise RuntimeError('Invalid report ID')
        if suite==1:
            raw=db(f"""select case_id, sum(status=2 and des like '判断控件%'), sum(status=2 and des like '判断控件 我页·服务%')
                       from result_detail where result_id={rid} group by case_id""")
            confirmed={r[0] for r in map(str.split,raw.splitlines()) if int(r[1])>=1 and r[2]=='1'}
        else:
            finished=set(db(f"""select case_id from result_detail where result_id={rid}
                group by case_id having sum(status=1 and des='' and log='')=1
                and sum(status=4)=0""").splitlines())
            confirmed={case for case,code in zip(cases,MESSAGE_ORDER)
                       if case in finished and markers[rid,case,code]==1}
        passed=status=='1' and confirmed==set(cases)
        if passed and suite==2:
            passed=markers[rid,cases[-1],'restored']==1
        reports.append((rid,len(confirmed),passed))
    return reports

def accepted(rows):
    return len(rows)==3 and all(ok for _,_,ok in rows)

def readiness():
    """Keep live readiness separate from historical reports and import receipts."""
    from pair import check, online, paths, ready
    from three_messages import settings
    print('当前双机状态')
    connected=set()
    for role in 'AB':
        if not online(role):
            print(role,'Sonic 设备中心离线，请检查 USB 连接和 Agent。')
            continue
        if check(role):
            connected.add(role)
            continue
        if not ready(role):
            log=paths(role)[3]
            if log.is_file():
                with log.open('rb') as f:
                    f.seek(max(0,log.stat().st_size-32000))
                    if b'Timed out while enabling automation mode' in f.read():
                        print(role,'上次启动时启用 UI 自动化超时。请在该手机的「设置 → 开发者」确认启用 UI 自动化，回微信「我」后重开 13。')
    try:
        settings()
    except (OSError,ValueError,RuntimeError,KeyError):
        print('02、05 暂不可运行。请核对设备绑定，并用 20 配置已获授权的专用测试名片。')
    else:
        print('02、05 本机名片配置与收件人匹配。手机上的搜索结果仍需在用例中验证。')
    return connected

def assets(connected):
    from prepare_assets import check_device_assets,check_stickers,validate_assets
    validate_assets()
    print('Mac 测试色卡、视频和文档已校验。')
    if 'A' not in connected:
        print('A 未就绪，跳过手机素材检查。下方成绩只来自历史报告。')
        return
    for name,check in (('照片、视频和文档',check_device_assets),('贴纸和 GIF',check_stickers)):
        try:check()
        except (OSError,RuntimeError,ValueError):
            print(name,'尚未确认，请检查 A 机的导入回执。')
        else:print(name,'导入回执已确认，实际发送仍需通过双机断言。')

if __name__=='__main__':
    import sys
    if '--assets' in sys.argv:assets(readiness())
    elif '--precheck' in sys.argv:readiness()
    if '--settings' in sys.argv:
        rows=runs(1)
        print('套件 01  '+('连续三轮通过' if accepted(rows) else '尚未达到三轮通过'))
        for rid,n,ok in rows:
            print(f'  #{rid}  {n}/9  '+('通过' if ok else '未通过或证据不全'))
        if not rows: print('  暂无独立运行记录')
        sys.exit()
    show_paired()
    show_matrix()
    print('只读查询完成。单步调试、03、04 和 05 均不计入独立 02 的连续三轮。')
