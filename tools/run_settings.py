"""Run only fully provisioned read-only settings suites. Never replay a launch."""
import sys,time,urllib.request,json
import platform_api as svc
from lab import db
from wda_session import ready,device
def run():
    from sonic_catalog import verify
    verify(1)
    from registered import wait
    wait('A')
    svc.connect()
    device()
    assert ready(), 'No active WDA'
    assert db("select status from devices where id=1 and agent_id=1")=='ONLINE'
    assert db("select count(*) from results where status=0")=='0'
    assert db("select name from test_suites where id=1 and project_id=1")=='01 · 微信设置 | 只读'
    assert db('select group_concat(test_cases_id order by sort) from test_suites_test_cases where test_suites_id=1')=='1,2,3,4,5,6,7,8,9'
    assert db("select count(*) from steps where case_id between 1 and 9 and step_type='publicStep' and text='1'")=='9'
    request=urllib.request.Request(svc.base+'testSuites/runSuite?id=1',headers={'SonicToken':svc.token,'Accept-Language':'zh_CN'})
    with svc.op.open(request,timeout=65) as res:result=json.load(res)
    assert result['code']==2000, result.get('message',result['code'])
    i=int(result['data'])
    print('Settings report',i,flush=True)
    for n in range(240):
        s=db('select status from results where id='+str(i))
        if s!='0':
            print('report',i,'status',s,flush=True)
            return s=='1' and db('select receive_msg_count from results where id='+str(i))=='9'
        time.sleep(3)
    raise RuntimeError('Still running. Check this report before re-running.')
if __name__=='__main__':
    count=int(sys.argv[1]) if len(sys.argv)>1 else 1
    assert 0<count<=3
    for i in range(count):
        if i:time.sleep(6)
        if not run():raise SystemExit(2)
