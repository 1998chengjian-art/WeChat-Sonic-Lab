"""Local provisioning only. No suite launch endpoint."""
from lab import R,P,B,db
import json,re,urllib.request,urllib.error,shutil,sys
base='http://127.0.0.1:19840/server/api/controller/'
op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
token=None
def api(path,payload=None,method=None):
 if 'runSuite' in path:raise ValueError('Provisioning cannot run tests')
 hdr={'Content-Type':'application/json','Accept-Language':'zh_CN'}
 if token:hdr['SonicToken']=token
 rq=urllib.request.Request(base+path,data=None if payload is None else json.dumps(payload).encode(),headers=hdr,method=method)
 with op.open(rq,timeout=12) as res:out=json.load(res)
 if out.get('code')!=2000:raise ValueError((path,out.get('code'),str(out.get('message'))[:85]))
 return out.get('data')
def connect():
 global token
 _,username,pw=(P/'login.txt').read_text().splitlines()
 data={'userName':username,'password':pw}
 if not int(db('select count(*) from users')):api('users/register',data)
 token=api('users/login',data)
def provision_project():
 connect()
 if not int(db('select count(*) from projects')):
  api('projects',dict(id=0,projectName='WeChat iOS Lab',projectDes='Settings and messaging • iOS',projectImg='',robotType=0,robotToken='',robotSecret='',globalRobot=False),'PUT')
 if db('select project_name from projects where id=1')!='WeChat iOS Lab':
  raise RuntimeError('Expected a dedicated WeChat iOS Lab installation')
if __name__=='__main__':
 if sys.argv[1:] not in ([],['--project-only']):raise SystemExit('Use --project-only or no arguments')
 provision_project()
 if sys.argv[1:]:sys.exit(0)
 bundle=(P/'bundle').read_text().strip()
 if not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',bundle):raise ValueError('Check private/bundle')
 if not int(db('select count(*) from agents')):
  api('agents/update',dict(id=0,name='iOS Lab',highTemp=48,highTempTime=10,robotType=0,robotToken='',alertRobotIds=[]),'PUT')
 a=api('agents/list')[0]
 key=a['secretKey']
 assert len(key)>20
 (R/'agent/config/application-sonic-agent.yml').write_text(f"""sonic:
  agent:
    host: 127.0.0.1
    port: 19845
    key: {key}
  server:
    host: 127.0.0.1
    port: 19840
modules:
  ios:
    wda-bundle-id: {bundle}
    wda-xcode-project-path: {B}/src/sonic-ios-wda/WebDriverAgent.xcodeproj
""")
 (P/'agent-ready').touch()
 print('Project',db('select id,project_name from projects'),'Agent',a['id'])
