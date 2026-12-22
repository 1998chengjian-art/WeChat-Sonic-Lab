"""Launch only the bounded read-only 03 suite. Fail closed if its case has changed."""
import json
import time
import urllib.request
import platform_api as svc
from paired_check import TITLE, idle, demand, registered
from wda_session import bound, ready
from lab import db, R, B

def preflight():
    idle()
    demand(registered('AB') and all(ready(r) for r in 'AB'),'Check USB, Agent and both drivers')
    demand(db('select project_name from projects where id=1')=='WeChat iOS Lab','Wrong lab')
    uid=db("select id from test_suites where project_id=1 and name='"+TITLE+"'")
    demand(uid.isdecimal(),'Missing read-only suite')
    owner=db(f"select lower(replace(ud_id,'-','')) from devices join test_suites_devices on id=devices_id where test_suites_id={uid}")
    demand(owner==bound('A'),'Expected A as the only runner')
    cid=db('select test_cases_id from test_suites_test_cases where test_suites_id='+uid)
    demand(cid.isdecimal(),'Expected a single inspection case')
    from sonic_catalog import verify
    demand(uid=='3' and verify(3),'Check 03 and its shared steps')
    return uid

def run():
    uid=preflight()
    svc.connect()
    url=svc.base+'testSuites/runSuite?id='+uid
    req=urllib.request.Request(url,headers={'SonicToken':svc.token,'Accept-Language':'zh_CN'})
    with svc.op.open(req,timeout=12) as res:result=json.load(res)
    demand(result['code']==2000,result.get('message') or 'Check Results before running again.')
    rid=int(result['data'])
    print('Read-only Sonic report',rid,flush=True)
    for n in range(110):
        status=db('select status,receive_msg_count from results where suite_id='+uid+' and id='+str(rid))
        if status and status.split()[0]!='0':
            print('Report',rid,'status and case count',status,flush=True)
            demand(status.split()==['1','1'],'Check the failed step in Sonic')
            return
        time.sleep(2)
    raise RuntimeError('Still running. Inspect the active report.')

if __name__=='__main__':run()
