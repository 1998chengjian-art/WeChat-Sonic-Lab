"""Require iOS discovery in this Agent process, beyond cached server device status."""
from lab import R
from wda_session import bound
import gzip, re, subprocess, time, sys

DEVICE=re.compile(r'iOS devices: ([a-f0-9-]+) (ONLINE|OFFLINE)!',re.I)

def observed(lines, pid, expected):
    known=set()
    for line in lines:
        if ' '+str(pid)+' --- ' not in line:
            continue
        if 'Starting AgentApplication' in line:
            known.clear()
        m=DEVICE.search(line)
        if not m:continue
        udid=m[1].lower().replace('-','')
        if m[2].upper()=='ONLINE':known.add(udid)
        else:known.discard(udid)
    return bool(expected) and set(expected)<=known

def _stdout_registration(path, pid, expected, retained):
    """Only lab.start's append-only stdout can recover an expired startup."""
    if path.parts[-3:]!=('agent','logs','sonic-agent.log') or not retained:
        return False
    log=path.parents[2]/'logs/agent.log'
    if log.is_symlink() or not log.is_file():
        return False
    marker=' '+str(pid)+' --- '
    current=False
    events=[]
    try:
        with log.open('rt',errors='ignore') as source:
            for line in source:
                if 'Starting AgentApplication' in line and ' --- ' in line:
                    current=marker in line
                    events.clear()
                elif current and marker in line and DEVICE.search(line):
                    events.append(line)
    except OSError:
        return False
    # Both appenders must agree on every retained discovery event, including
    # disconnects. Their local timestamps differ only in separator and zone.
    def key(line):
        when=re.match(r'(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d\.\d{3})',line)
        event=DEVICE.search(line)
        if when and event:
            return when.groups(),event[1].lower().replace('-',''),event[2].upper()
    tail=[key(line) for line in retained]
    return (current and None not in tail and len(events)>=len(tail)
            and [key(line) for line in events[-len(tail):]]==tail
            and observed(events,pid,expected))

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
    return _stdout_registration(path,pid,expected,events)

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
