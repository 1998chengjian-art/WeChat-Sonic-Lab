"""Local-only launch script. Place this repo at <root>/submission."""
from pathlib import Path
import os,json,secrets,sys,subprocess as sp,time,socket,signal,urllib.request,platform
os.umask(0o077)
B=Path(__file__).resolve().parents[2]
R=B/'lab'
P=B/'private'
def java17():
 homes=[Path(base)/'opt/openjdk@17' for base in ('/opt/homebrew','/usr/local')]
 if platform.machine()=='x86_64':homes.reverse()
 if os.environ.get('JAVA_HOME'):homes.append(Path(os.environ['JAVA_HOME']))
 for home in homes:
  if (home/'bin/java').is_file():return str(home/'bin/java')
 return 'java'
J=java17()
AGENT_JAR=R/'agent'/('sonic-agent-macosx-arm64.jar' if (R/'agent/sonic-agent-macosx-arm64.jar').is_file() else 'sonic-agent-macosx-x86_64.jar')
if R.is_dir():os.chdir(R)
def step_layout():
 page=R/'web/index.html'
 if not page.is_file():return
 css=Path(__file__).with_name('step-layout.css').read_text()
 target=R/'web/step-layout.css'
 if not target.is_file() or target.read_text()!=css:target.write_text(css)
 link='<link rel="stylesheet" href="/step-layout.css">'
 html=page.read_text()
 if link not in html and '</head>' in html:page.write_text(html.replace('</head>',link+'\n</head>',1))
def init():
 step_layout()
 if not (P/'settings.json').exists():
  if (R/'db/auto.cnf').exists() and (P/'admin.cnf').exists():raise RuntimeError('Existing MySQL without matching settings')
  app,admin=secrets.token_hex(18),secrets.token_hex(22)
  conf=dict(SONIC_SERVER_HOST='127.0.0.1',SONIC_SERVER_PORT='19840',SECRET_KEY=secrets.token_hex(36),
    REGISTER_ENABLE='true',NORMAL_USER_ENABLE='true',LDAP_USER_ENABLE='false',PERMISSION_SUPER_ADMIN='labdemo',
    MYSQL_HOST='127.0.0.1',MYSQL_PORT='19846',MYSQL_DATABASE='wechat_lab',MYSQL_USERNAME='wxlab',MYSQL_PASSWORD=app)
  (P/'settings.json').write_text(json.dumps(conf))
  (P/'login.txt').write_text('http://127.0.0.1:19840\nlabdemo\n'+secrets.token_hex(9)+'\n')
  (P/'admin.cnf').write_text(f"[client]\nprotocol=socket\nsocket={R}/db.sock\nuser=root\npassword={admin}\n")
  (P/'init.sql').write_text(f"""ALTER USER 'root'@'localhost' IDENTIFIED BY '{admin}';
CREATE DATABASE IF NOT EXISTS wechat_lab CHARACTER SET utf8mb4;
CREATE USER IF NOT EXISTS 'wxlab'@'127.0.0.1' IDENTIFIED WITH mysql_native_password BY '{app}';
GRANT ALL ON wechat_lab.* TO 'wxlab'@'127.0.0.1';
""")
 (R/'Caddyfile').write_text("""{
 admin off
 auto_https off
}
http://127.0.0.1:19840 {
 bind 127.0.0.1
 handle_path /server/* {
  @run path /api/controller/testSuites/runSuite
  reverse_proxy @run 127.0.0.1:19852
  reverse_proxy 127.0.0.1:19841
 }
 handle {
  root * ./web
  try_files {path} /index.html
  file_server
 }
}
""")
def state(s):
 f=R/'pids'/s
 if not f.exists():return None
 p=int(f.read_text())
 name=sp.run(['ps','-ww','-p',str(p),'-o','command='],capture_output=True,text=True).stdout
 key={'guard':B/'submission/tools/run_guard.py','web':B/'artifacts/caddy','mysql':R/'mysql/bin/mysqld','agent':AGENT_JAR}.get(s,R/f'jars/sonic-server-{s}.jar')
 return p if str(key) in name else None
def start(s,port,cmd,cwd=R,env=None):
 if state(s):return
 with socket.socket() as sock:
  sock.bind(('127.0.0.1',port))
 with (R/'logs'/f'{s}.log').open('ab') as out:
  proc=sp.Popen(cmd,cwd=cwd,env=env,stdin=sp.DEVNULL,stdout=out,stderr=out,start_new_session=True)
 (R/'pids'/s).write_text(str(proc.pid))
 print(s,'started',port,flush=True)
def stop(s):
 p=state(s)
 if not p:return
 os.kill(p,signal.SIGTERM)
 for _ in range(60):
  if not state(s):return
  time.sleep(.4)
 raise RuntimeError(s+' still stopping')
def clean_listener():
 # Only the exact orphaned bridge in this lab, never another Sonic installation.
 expected=str(R/'agent/plugins/sonic-ios-bridge')+' devices listen -d'
 rows=sp.check_output(['ps','-axww','-o','pid=,ppid=,command='],text=True,errors='ignore')
 for line in rows.splitlines():
  fields=line.strip().split(None,2)
  if len(fields)==3 and fields[1]=='1' and fields[2]==expected:
   try:os.kill(int(fields[0]),signal.SIGTERM)
   except ProcessLookupError:pass
def db(sql):
 return sp.check_output([R/'mysql/bin/mysql','--defaults-file='+str(P/'admin.cnf'),'--default-character-set=utf8mb4','-N','wechat_lab','-e',sql],stderr=sp.DEVNULL,text=True).strip()
def server():
 init()
 env=dict(os.environ,**json.loads((P/'settings.json').read_text()))
 init_file=P/'init.sql'
 start('mysql',19846,[R/'mysql/bin/mysqld','--no-defaults',f'--basedir={R}/mysql',f'--datadir={R}/db','--bind-address=127.0.0.1','--port=19846','--mysqlx=OFF',f'--socket={R}/db.sock',f'--pid-file={R}/mysql.pid','--innodb-buffer-pool-size=80M']+(['--init-file='+str(init_file)] if init_file.exists() else []))
 for _ in range(70):
  try:
   if db("select @@port")=='19846':break
  except sp.CalledProcessError:pass
  time.sleep(.5)
 else:raise RuntimeError('Check lab/logs/mysql.log')
 if init_file.exists():init_file.unlink()
 for s,port in [('controller',19843),('folder',19844),('gateway',19841)]:
  start(s,port,[J,'-XX:ActiveProcessorCount=2','-Xms48m','-Xmx290m','-jar',R/f'jars/sonic-server-{s}.jar','--server.address=127.0.0.1',f'--server.port={port}','--eureka.client.enabled=false','--spring.cloud.discovery.client.simple.instances.sonic-server-controller[0].uri=http://127.0.0.1:19843','--spring.cloud.discovery.client.simple.instances.sonic-server-folder[0].uri=http://127.0.0.1:19844'],env=env)
 start('guard',19852,[sys.executable,'-B',B/'submission/tools/run_guard.py'])
 start('web',19840,[B/'artifacts/caddy','run','--config',R/'Caddyfile','--adapter','caddyfile'])
 for _ in range(80):
  try:
   with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:19840/server/api/controller/users/loginConfig',timeout=3) as r:
    if json.load(r)['code']==2000: print('Sonic ready');return
  except Exception:pass
  time.sleep(1)
 raise RuntimeError('Check lab/logs')
def agent():
 if state('agent'):return
 for line in sp.check_output(['ps','-axww','-o','comm=,args='],text=True,errors='ignore').splitlines():
  if 'java ' in line and 'sonic-agent-' in line and '.jar' in line and ' -jar ' in line and 'bash' not in line:raise RuntimeError('Another Sonic Agent owns USB. Do not start a second listener.')
 if not (P/'agent-ready').exists():raise RuntimeError('Configure new Agent first')
 env=dict(os.environ,PATH=f'{R}/bin:{R}/ios/bin:/opt/homebrew/bin:/usr/local/bin:'+os.environ['PATH'],DEVELOPER_DIR='/Applications/Xcode.app/Contents/Developer')
 start('agent',19845,[J,'-XX:ActiveProcessorCount=2','-Xmx360m',f'-Duser.home={R}/home','-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:19849','-jar',AGENT_JAR,'--server.address=127.0.0.1','--server.port=19845'],R/'agent',env)
if __name__=='__main__':
 op=sys.argv[1]
 if op=='server':server()
 elif op=='agent':agent()
 elif op=='status':
  for s in ['web','guard','mysql','gateway','folder','controller','agent']:print(s,state(s))
 elif op in ['stop','stop-agent']:
  if state('mysql') and int(db('select count(*) from results where status=0')):raise SystemExit('Active test detected')
  if state('mysql') and int(db("select count(*) from devices where status not in ('ONLINE','DISCONNECTED','OFFLINE')")):raise SystemExit('Device in use')
  for s in (['agent'] if op=='stop-agent' else ['agent','web','guard','gateway','controller','folder','mysql']):
   stop(s)
   if s=='agent':clean_listener()
 else:raise SystemExit('server | agent | status | stop | stop-agent')
