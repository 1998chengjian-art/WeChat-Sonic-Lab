"""Require iOS discovery in this Agent process, beyond cached server device status."""
from lab import R
from wda_session import bound
import gzip, re, subprocess, time, sys

def observed(lines, pid, expected):
    known=set()
    for line in lines:
        if ' '+str(pid)+' --- ' not in line:
            continue
        if 'Starting AgentApplication' in line:
            known.clear()
        m=re.search(r'iOS devices: ([a-f0-9-]+) (ONLINE|OFFLINE)!',line,re.I)
        if not m:continue
        udid=m[1].lower().replace('-','')
        if m[2].upper()=='ONLINE':known.add(udid)
        else:known.discard(udid)
    return bool(expected) and set(expected)<=known

def registrations(path,pid,expected):
    """Follow this process back to its startup, including midnight log rotation."""
    archives=[]
    for candidate in path.parent.glob(path.name+'.*.gz'):
        match=re.fullmatch(re.escape(path.name)+r'\.(\d{4}-\d{2}-\d{2})\.(\d+)\.gz',candidate.name)
        if match and not candidate.is_symlink():
            archives.append((match[1],int(match[2]),candidate))
    marker=' '+str(pid)+' --- '
    events=[]
    for f in [path]+[x[2] for x in sorted(archives,reverse=True)]:
        opener=gzip.open if f.suffix=='.gz' else open
        with opener(f,'rt',errors='ignore') as source:
            recent=[line for line in source if marker in line and
                    ('Starting AgentApplication' in line or 'ios devices:' in line.lower())]
        events[:0]=recent
        if any('Starting AgentApplication' in line for line in recent):
            return observed(events,pid,expected)
    return False

def registered(roles):
    data=subprocess.run(['/usr/sbin/lsof','-nP','-t','-iTCP:19845','-sTCP:LISTEN'],
                        capture_output=True,text=True,timeout=6).stdout.strip()
    if not data.isdecimal():return False
    f=R/'agent/logs/sonic-agent.log'
    expected=[bound(r) for r in roles]
    for attempt in range(3):
        try:
            if registrations(f,data,expected):return True
        except (OSError,EOFError):
            # A compressed file may still be closing during rollover.
            pass
        if attempt<2:time.sleep(.35)
    return False

def wait(roles,timeout=95):
    end=time.monotonic()+timeout
    while not registered(roles):
        if time.monotonic()>end:raise RuntimeError('Agent 尚未完成设备识别，请先检查 USB 和本机 Agent 日志')
        time.sleep(1)

if __name__=='__main__':
    wait(sys.argv[1:] or ['A'])
    print('Local Agent confirmed iOS devices.')
