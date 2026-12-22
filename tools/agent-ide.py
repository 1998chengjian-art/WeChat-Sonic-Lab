"""Generate an isolated Java debug workspace without projecting local paths into git."""
import json, os, pathlib, subprocess
from lab import R,B,J,AGENT_JAR

def home(version):
    override=os.environ.get("JDK"+version+"_HOME")
    if override:
        return override
    for root in ("/usr/local", "/opt/homebrew"):
        p=pathlib.Path(root)/("opt/openjdk@"+version+"/libexec/openjdk.jdk/Contents/Home")
        if (p/"bin/java").is_file():
            return str(p)
    return subprocess.check_output(["/usr/libexec/java_home","-v",version],text=True).strip()

src=B/'src/sonic-agent/src/main/java'
target=src/'org/cloud/sonic/agent/tests/handlers/IOSStepHandler.java'
ide=R/'ide'
if not target.is_file():
    raise SystemExit("Missing Agent Java source. Follow docs/DEBUG.md.")
if not AGENT_JAR.is_file():
    raise SystemExit("Missing Agent release. Run the lab setup first.")
ide.mkdir(parents=True,exist_ok=True)
java=home("21")
project={'folders':[{'name':'Sonic Agent 2.7.2','path':str(src)}],
'settings':{'java.jdt.ls.java.home':java,'java.project.sourcePaths':['.'],
'java.import.maven.enabled':False,'java.debug.settings.hotCodeReplace':'never',
'java.project.referencedLibraries':[str(R/'debug-libs/*.jar')],'telemetry.telemetryLevel':'off',
'java.configuration.runtimes':[{'name':'JavaSE-17','path':home("17"),'default':True}]},
'launch':{'version':'0.2.0','configurations':[{'name':'Attach · Sonic Lab','type':'java','request':'attach','hostName':'127.0.0.1','port':19849,'sourcePaths':[str(src)]}]}}
project['launch']['configurations'].append({
    'name':'Launch · Sonic Lab (stop the lab Agent first)','type':'java','request':'launch',
    'mainClass':'org.springframework.boot.loader.JarLauncher','javaExec':J,
    'classPaths':[str(AGENT_JAR)],
    'cwd':str(R/'agent'),'sourcePaths':[str(src)],'shortenCommandLine':'none',
    'vmArgs':['-XX:ActiveProcessorCount=2','-Xmx360m','-Duser.home='+str(R/'home')],
    'args':['--server.address=127.0.0.1','--server.port=19845'],
    'env':{'PATH':str(R/'bin')+':'+str(R/'ios/bin')+':/opt/homebrew/bin:/usr/local/bin:${env:PATH}',
           'DEVELOPER_DIR':'/Applications/Xcode.app/Contents/Developer'}})
(ide/'Lab.code-workspace').write_text(json.dumps(project,indent=2))
(ide/'handler').write_text(str(target))
