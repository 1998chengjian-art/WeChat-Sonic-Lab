"""Read-only locator drill on WeChat Settings, separate from both suites."""
from platform_api import connect,api,db,R,P,B
from lab import state
from wda_session import device
import platform_api as svc
import websocket,json,time,sys,os,re
def put(path,obj):return api(path,obj,'PUT')
def provision():
    n='D01 · 调试练习 · 定位通知入口'
    current=db("select id from test_cases where name='"+n+"'")
    if current:return int(current)
    put('testCases',dict(projectId=1,platform=2,version='1.0',name=n,des='只读调试，独立于正式套件。只改 D01 的专用元素。',moduleId=0))
    return int(db("select id from test_cases where name='"+n+"'"))
def drill(broken=False):
    connect()
    from registered import wait
    wait('A')
    require_idle()
    cid=provision()
    assert db(f'select count(*) from test_suites_test_cases where test_cases_id={cid}')=='0'
    name='D01·通知定位练习'
    eid=db("select id from elements where ele_name='"+name+"'")
    title='新消息通知' if broken else '通知'
    el=dict(projectId=1,moduleId=0,id=int(eid) if eid else None,eleName=name,eleType='nsPredicate',eleValue=f"type == 'XCUIElementTypeCell' AND label == '{title}'")
    put('elements',el)
    el['id']=int(db("select id from elements where ele_name='"+name+"'"))
    if db('select count(*) from steps where case_id='+str(cid))=='0':
        pub=int(db("select id from public_steps where name like 'S · %'"))
        for typ,content,text,elements in [('publicStep','','%d'%pub,[]),('isExistEle','true','',[el]),('runScript',"import sys, os\nsys.path.insert(0, os.getcwd())\nimport wx_steps\nwx_steps.run('restore')",'Python',[])]:
            put('steps',dict(projectId=1,platform=2,caseId=cid,parentId=0,disabled=0,conditionType=0,sort=0,error=3,stepType=typ,content=content,text=text,elements=elements))
    require_idle()
    roles=api('agents/list')
    assert len(roles)==1 and roles[0]['port']==19845
    conn=websocket.create_connection('ws://127.0.0.1:19845/websockets/ios/'+roles[0]['secretKey']+'/'+device()+'/'+svc.token,timeout=80,http_no_proxy=['127.0.0.1'])
    try:
        log=['D01  label='+title]
        sent=False
        for _ in range(120):
            msg=json.loads(conn.recv())
            t=msg.get('msg')
            if t=='openDriver' and not sent:
                assert msg['status']=='success'
                conn.send(json.dumps(dict(type='debug',detail='runStep',caseId=cid)))
                sent=True
            if t=='step':
                d=msg.get('des','')
                print(msg.get('status'),d[:70],flush=True)
                log.append(str(msg.get('status'))+' '+d[:70])
                if '获取异常截图' in d:
                    url=str(msg.get('log',''))
                    (P/'drill-image.url').write_text(url)
            if t=='status':
                log.append('Final status '+str(msg['status']))
                print(log[-1])
                (B/'submission/docs'/('debug-failure.txt' if broken else 'debug-recovery.txt')).write_text('\n'.join(log)+'\n')
                return msg['status']
        raise RuntimeError('No terminal status')
    finally:conn.close()
def require_idle():
    assert db('select count(*) from results where status=0')=='0' and db('select status from devices where id=1')=='ONLINE'
if __name__=='__main__':
    os.environ['NO_PROXY']='127.0.0.1,localhost'
    drill('--fault' in sys.argv)
