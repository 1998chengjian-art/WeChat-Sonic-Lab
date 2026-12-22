"""Deploy our portable case file into the dedicated local project using Sonic APIs."""
from platform_api import connect,api,db,R,P,B
import json,shutil
from wda_session import bound
from suite_plan import ordered_cases
repo=B/'submission'
def lookup(table,column,value):
 assert table in ('elements','public_steps','test_cases','test_suites')
 key=value.encode().hex()
 row=db(f"select id from {table} where project_id=1 and {column}=convert(0x{key} using utf8mb4)")
 return int(row) if row else None
def put(path,obj):
 return api(path,obj,'PUT')
def install(paired_only=False,live_only=False,only=None):
 connect()
 if db("select project_name from projects where id=1")!='WeChat iOS Lab':raise RuntimeError('wrong project')
 if db("select count(*) from results where status=0")!='0':raise RuntimeError('suite running')
 device=db("select id from devices where agent_id=1 and platform=2 and lower(replace(ud_id,'-',''))='"+bound("A")+"'")
 if not device.isdecimal():raise RuntimeError('Require exactly one lab iPhone')
 cfg=json.loads((repo/'cases/sonic.json').read_text())
 master=cfg
 ordered_cases(master,cfg['suites'][4])
 for group in cfg['suites']:
  for case in group['cases']:
   if max(len(case['name']),len(case['description']))>255:
    raise ValueError('Check Sonic 255 character limit for '+case['name'].split()[0])
 if live_only:only=[4]
 elif paired_only:only=[3]
 if only:
  cfg=dict(master,suites=[s for i,s in enumerate(master['suites'],1) if i in only])
  used={a[1] for s in cfg['suites'] for c in s['cases'] for a in c['steps'] if a[0]=='publicStep'}
  cfg['public']={k:v for k,v in cfg['public'].items() if k in used}
 params=dict(cfg.get('params',{}))
 if any('{{wxPeer}}' in str(v) for v in cfg['public'].values()):
  import re
  alias=(P/'preview-contact').read_text().strip()
  if not re.fullmatch(r'[\w .-]{1,48}',alias):raise RuntimeError('Check local contact alias')
  params['wxPeer']=alias
 for key,value in params.items():
  if key not in ('wxPeer','wxBundle'):raise ValueError('Unexpected parameter')
  ident=db(f"select id from global_params where project_id=1 and params_key='{key}'")
  put('globalParams',dict(id=int(ident) if ident else None,projectId=1,paramsKey=key,paramsValue=value))
 for f in [*(repo/'cases').glob('*.py'),repo/'cases/sonic.json']:
  shutil.copyfile(f,R/'agent'/f.name)
  (R/'agent'/f.name).chmod(0o600)
 elem={}; pub={}; base={'projectId':1,'platform':2}
 for name,loc in cfg['elements'].items():
  title=cfg.get('elementNames',{}).get(name,name)
  eid=lookup('elements','ele_name',title) or lookup('elements','ele_name',name)
  data=dict(id=eid,projectId=1,moduleId=0,eleName=title,eleType=loc[0],eleValue=loc[1])
  put('elements',data)
  data['id']=lookup('elements','ele_name',title)
  assert data['id']
  elem[name]=data
 def steps(case,arr,old):
  if len(old)>len(arr):raise RuntimeError('Review extra steps before edit: '+str(case))
  ids=[]
  for i,s in enumerate(arr):
   kind,content,text,*names=s
   meta=names.pop() if names and isinstance(names[-1],dict) else {}
   if kind=='publicStep':text=str(pub[content])
   sid,order=old[i] if i<len(old) else (None,0)
   obj=dict(base,id=sid,caseId=case,parentId=0,disabled=0,conditionType=0,sort=order,error=1 if meta.get('optional') else 3,stepType=kind,content=content,text=text,elements=[elem[n] for n in names])
   put('steps',obj)
   sid=sid or int(db(f'select max(id) from steps where project_id=1 and case_id={case}'))
   ids.append(dict(id=sid,stepType=kind,text=text))
  return ids
 def previous(where):
  return [tuple(map(int,l.split())) for l in db("select id,sort from steps where project_id=1 and "+where+" order by sort").splitlines()]
 for name,arr in cfg['public'].items():
  pid=lookup('public_steps','name',name)
  if not pid and name in cfg.get('publicAliases',{}):pid=lookup('public_steps','name',cfg['publicAliases'][name])
  old=previous(f'id in (select steps_id from public_steps_steps where public_steps_id={pid})') if pid else []
  children=steps(0,arr,old)
  put('publicSteps',dict(base,id=pid,name=name,steps=children))
  pub[name]=lookup('public_steps','name',name)
  assert pub[name]
 for suite in cfg['suites']:
  cases=[]
  for c in suite['cases']:
   name=c['name']
   cid=lookup('test_cases','name',name)
   if not cid:
    import re
    code=name.split()[0]
    if not re.fullmatch('[SMPLT][0-9]{2}',code):raise RuntimeError('Unknown lab case')
    row=db(f"select id from test_cases where project_id=1 and platform=2 and name like '{code} · %'")
    if row:cid=int(row)
   put('testCases',dict(base,id=cid,name=name,version='1.0',moduleId=0,des=c['description']))
   cid=lookup('test_cases','name',name)
   assert cid
   steps(cid,c['steps'],previous(f'case_id={cid}'))
   cases.append(dict(id=cid))
  if 'caseOrder' in suite:
   cases=[dict(id=lookup('test_cases','name',c['name'])) for c in ordered_cases(master,suite)]
   if not all(c['id'] for c in cases):raise RuntimeError('Install the original cases first')
  name=suite['name']
  sid=lookup('test_suites','name',name)
  if not sid and 'previousName' in suite:sid=lookup('test_suites','name',suite['previousName'])
  put('testSuites',dict(base,id=sid,name=name,cover=1,isOpenPerfmon=0,perfmonInterval=1000,devices=[dict(id=int(device))],testCases=cases,alertRobotIds=[]))
  print(name,len(cases),'cases')
 print('Installed',len(elem),'locators and',len(pub),'shared steps. No run started.')
if __name__=='__main__':install()
